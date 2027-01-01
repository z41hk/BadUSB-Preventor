"""Try extra features and tree depths, and show which ones are worth keeping.

Only the training people are used here. The people kept out for the final test
of the saved model play no part in the choice.

Run:  python -m training.compare_features
"""
import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.tree import DecisionTreeClassifier

from src.features import FEATURE_NAMES, extract_features
from training.data_generator import N_DELAYS, human_like_holds
from training.train import PRUNING, RESULTS, SEED, load_dataset, score, split_by_person

# delay_cv was the winner, so it is now a normal feature in src/features.py.
ORIGINAL = [name for name in FEATURE_NAMES if name != "delay_cv"]
CANDIDATES = ["hold_std_ms", "delay_autocorrelation", "delay_skew"]
FEATURE_SETS = {
    "original 7 features": ORIGINAL,
    "+ delay_cv": [*ORIGINAL, "delay_cv"],
    "+ hold_std_ms": [*ORIGINAL, "hold_std_ms"],
    "+ delay_autocorrelation": [*ORIGINAL, "delay_autocorrelation"],
    "+ delay_skew": [*ORIGINAL, "delay_skew"],
    "+ delay_cv, hold_std_ms": [*ORIGINAL, "delay_cv", "hold_std_ms"],
    "+ delay_cv, delay_skew": [*ORIGINAL, "delay_cv", "delay_skew"],
    "+ all four": [*ORIGINAL, "delay_cv", *CANDIDATES],
}
DEPTHS = (3, 4, 5)


def autocorrelation(delays):
    """Does a slow delay tend to be followed by another slow one? (-1 to 1)"""
    distance = delays - delays.mean()
    return (distance[1:] * distance[:-1]).sum() / max((distance ** 2).sum(), 1e-12)


def extract_candidates(delays_s, holds_s):
    """The normal features, plus the ones that are only being tried out."""
    delays, holds = np.asarray(delays_s), np.asarray(holds_s)
    skew = ((delays - delays.mean()) ** 3).mean() / max(delays.std() ** 3, 1e-12)
    return np.array([*extract_features(delays, holds),
                     holds.std() * 1000, autocorrelation(delays), skew])


def make_tree(train, features, depth):
    tree = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=20,
                                  ccp_alpha=PRUNING, random_state=SEED)
    return tree.fit(train[features].to_numpy(), train["label"].to_numpy())


def evaluate_design(data, features, depth):
    """Scores of one tree design, where no person is in training and test."""
    predicted = np.zeros(len(data), dtype=int)
    splitter = StratifiedGroupKFold(5, shuffle=True, random_state=SEED)
    for train_rows, test_rows in splitter.split(data, data["variant"], data["subject"]):
        tree = make_tree(data.iloc[train_rows], features, depth)
        predicted[test_rows] = tree.predict(data.iloc[test_rows][features].to_numpy())
    return score(data, predicted)


def shuffled_order_check(data):
    """Autocorrelation of human windows, as typed and with the order shuffled."""
    human = data.loc[data["variant"] == "human", "delay_autocorrelation"]
    rng = np.random.default_rng(SEED)
    shuffled = load_dataset(
        extract=lambda delays, _holds: [autocorrelation(rng.permutation(delays))],
        names=["delay_autocorrelation"])
    shuffled = shuffled.loc[shuffled["variant"] == "human", "delay_autocorrelation"]
    return human.median(), shuffled.median()


def new_attacker_check(train, windows=3000):
    """Share caught of an attacker whose delays have a shape the generator never makes.

    The generator's random delays are symmetric: as many long as short ones.
    Human delays lean to the short side with a few long ones. This attacker
    does the same, and also fakes key-hold times.
    """
    rng = np.random.default_rng(SEED)
    attacks = []
    for _ in range(windows):
        delays = rng.uniform(0.03, 0.15) + rng.exponential(rng.uniform(0.02, 0.2), N_DELAYS)
        attacks.append(extract_candidates(np.clip(delays, 0.001, 1.9),
                                          human_like_holds(rng)[:N_DELAYS]))
    attacks = pd.DataFrame(attacks, columns=[*FEATURE_NAMES, *CANDIDATES])
    return {name: float(make_tree(train, FEATURE_SETS[name], 3)
                        .predict(attacks[FEATURE_SETS[name]].to_numpy()).mean())
            for name in ("original 7 features", "+ delay_cv", "+ delay_cv, delay_skew")}


def main():
    data = load_dataset(extract=extract_candidates, names=[*FEATURE_NAMES, *CANDIDATES])
    train, _kept_for_final_test = split_by_person(data)
    lines = ["Decision tree designs, tested by person on the training people only", "",
             f"{'features':<28}{'depth':>5}{'accuracy':>10}{'false alarms':>14}"
             f"{'random-delay caught':>21}"]
    for name, features in FEATURE_SETS.items():
        for depth in DEPTHS:
            m = evaluate_design(train, features, depth)
            (correct, wrong), _ = m["confusion_matrix"]
            lines.append(f"{name:<28}{depth:>5}{m['accuracy']:>10.1%}"
                         f"{wrong / (correct + wrong):>14.1%}"
                         f"{m['caught']['random-delay']:>21.1%}")
    typed, shuffled = shuffled_order_check(data)
    lines += ["", "Why delay_autocorrelation is not used: the human value is "
                  f"{typed:.2f} as typed,", f"but {shuffled:.2f} when the same delays are "
                  "shuffled. It measures the order of the keys", "in the CMU password, "
                  "not something that people do in all typing."]
    lines += ["", "Why delay_skew is not used: it mostly recognises our own generator. Share caught",
              "of a new attacker whose delays lean to the short side, like human ones (depth 3):"]
    lines += [f"  {name:<26}{caught:.1%}" for name, caught in new_attacker_check(train).items()]
    text = "\n".join(lines)
    print(text)
    (RESULTS / "feature_comparison.txt").write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
