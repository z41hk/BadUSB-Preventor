"""Train the Decision Tree and KNN, test them and save the results.

Run:  python -m training.download_data
      python -m training.train
"""
import json
import sys
from pathlib import Path

import joblib
import matplotlib
import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score,
                             precision_score, recall_score)
from sklearn.model_selection import StratifiedGroupKFold, train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, export_text, plot_tree

from src.classifier import AUTOMATED, HUMAN
from src.config import Config
from src.features import BURST_GAP_S, FEATURE_NAMES, WINDOW_DELAYS, extract_features
from training.data_generator import DEFAULT_OUTPUT as AUTOMATED_CSV
from training.data_generator import VARIANTS, write_csv
from training.download_data import OUTPUT as HUMAN_CSV

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
MODEL = ROOT / "models" / "badusb_model.joblib"
SEED = 42
MAX_DEPTH = 3       # chosen with training/compare_features.py
PRUNING = 0.002     # removes tree branches that hardly change the answer
FASTEST_TYPISTS = 5
TEST_SHARE = 0.3
ALERT_CONFIDENCE = Config().min_confidence  # the live program's default


def load_windows(csv_path, label, extract=extract_features, names=FEATURE_NAMES):
    """Join each pair of repetitions into one window and extract its features.

    The time between two repetitions is not in the file, so only the delays
    inside each repetition are used.
    """
    data = pd.read_csv(csv_path)
    delay_cols = [c for c in data if c.startswith("DD.")]
    hold_cols = [c for c in data if c.startswith("H.")]
    rows = []
    for (subject, _session), group in data.groupby(["subject", "sessionIndex"], sort=False):
        group = group.sort_values("rep")
        delays, holds = group[delay_cols].to_numpy(), group[hold_cols].to_numpy()
        for i in range(0, len(group) - 1, 2):
            window_delays = delays[i:i + 2].ravel()
            # A live burst ends at a pause this long, so such a window cannot happen.
            if window_delays.max() > BURST_GAP_S:
                continue
            # Live, the last key of a window is still down when the window is checked.
            features = extract(window_delays, holds[i:i + 2].ravel()[:WINDOW_DELAYS])
            rows.append([subject, *features])
    windows = pd.DataFrame(rows, columns=["subject", *names])
    windows["label"] = label
    return windows


def load_dataset(**options):
    if not HUMAN_CSV.exists():
        sys.exit("The CMU dataset is missing. Run: python -m training.download_data")
    human = load_windows(HUMAN_CSV, HUMAN, **options)
    human["variant"] = "human"
    # Same number of automated and human windows, split over the 3 variants.
    write_csv(AUTOMATED_CSV, len(human) // len(VARIANTS), SEED)
    automated = load_windows(AUTOMATED_CSV, AUTOMATED, **options)
    automated["variant"] = automated["subject"].str.rsplit("_", n=1).str[0]
    return pd.concat([human, automated], ignore_index=True)


def train_models(train, seed=SEED):
    """Fit both models. KNN measures distance, so it needs scaled features."""
    x, y = train[FEATURE_NAMES].to_numpy(), train["label"].to_numpy()
    tree = DecisionTreeClassifier(max_depth=MAX_DEPTH, min_samples_leaf=20,
                                  ccp_alpha=PRUNING, random_state=seed)
    knn = make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=5))
    return {"Decision Tree": tree.fit(x, y), "KNN": knn.fit(x, y)}


def score(test, predicted):
    """Compare the model's answers with the true labels."""
    y = test["label"].to_numpy()
    return {
        "accuracy": accuracy_score(y, predicted),
        "precision": precision_score(y, predicted, zero_division=0),
        "recall": recall_score(y, predicted, zero_division=0),
        "f1": f1_score(y, predicted, zero_division=0),
        "confusion_matrix": confusion_matrix(y, predicted, labels=[HUMAN, AUTOMATED]).tolist(),
        # Share of each automated variant that was called AUTOMATED.
        "caught": {variant: float(predicted[test["variant"] == variant].mean())
                   for variant in VARIANTS if (test["variant"] == variant).any()},
    }


def evaluate(model, test):
    return score(test, model.predict(test[FEATURE_NAMES].to_numpy()))


def split_random(data):
    """70% train, 30% test, with the same share of every variant in both.

    The same person's windows land in both parts, so the score is optimistic.
    """
    return train_test_split(data, test_size=TEST_SHARE, stratify=data["variant"],
                            random_state=SEED)


def split_by_person(data):
    """Keep 30% of the people, and 30% of the scripts of each variant, for testing.

    Every automated window comes from its own script, so it has its own subject
    name. No person or script is ever in both parts.
    """
    rng = np.random.default_rng(SEED)
    test_subjects = []
    for _variant, group in data.groupby("variant"):
        subjects = rng.permutation(np.sort(group["subject"].unique()))
        test_subjects.extend(subjects[:round(len(subjects) * TEST_SHARE)])
    in_test = data["subject"].isin(test_subjects)
    return data[~in_test], data[in_test]


def cross_validate_by_person(data, folds=5):
    """Test everyone once, always with a model that never saw that person.

    The data is cut into 5 groups of people. Each group is tested with models
    trained on the other 4 groups, then all the answers are scored together.
    """
    splitter = StratifiedGroupKFold(folds, shuffle=True, random_state=SEED)
    answers, per_group = {}, {}
    for train_rows, test_rows in splitter.split(data, data["variant"], data["subject"]):
        test = data.iloc[test_rows]
        for name, model in train_models(data.iloc[train_rows]).items():
            predicted = model.predict(test[FEATURE_NAMES].to_numpy())
            answers.setdefault(name, np.zeros(len(data), dtype=int))[test_rows] = predicted
            per_group.setdefault(name, []).append(float(np.mean(predicted == test["label"])))
    return {name: {**score(data, predicted), "group_accuracy": per_group[name]}
            for name, predicted in answers.items()}


def alert_rate(model, windows):
    """Share of windows that are AUTOMATED and certain enough for a live alert."""
    share = model.predict_proba(windows[FEATURE_NAMES].to_numpy())[:, AUTOMATED]
    return float(np.mean(share >= ALERT_CONFIDENCE))


def hard_test_unseen_attack(train, test):
    """(a) Train without random-delay, then see if it is caught anyway.

    Several first questions separate the simple scripts perfectly, and the seed
    decides which one the tree picks. So the tree is also tried with 10 seeds.
    """
    train = train[train["variant"] != "random-delay"]
    models = train_models(train)
    subset = test[test["variant"].isin(["human", "random-delay"])]
    results = {name: evaluate(model, subset) for name, model in models.items()}
    results["Decision Tree"]["caught_with_10_seeds"] = [
        evaluate(train_models(train, seed)["Decision Tree"], subset)["recall"]
        for seed in range(10)]
    return results


def hard_test_fast_typists(data):
    """(b) False alarms on the fastest people, who are left out of training."""
    human = data[data["variant"] == "human"]
    speed = human.groupby("subject")["mean_delay_ms"].mean().sort_values()
    fastest = list(speed.index[:FASTEST_TYPISTS])
    is_fast = data["subject"].isin(fastest)
    others, _ = split_by_person(data[~is_fast])
    result = {"typists": fastest, "windows": int(is_fast.sum())}
    for name, model in train_models(others).items():
        predicted = model.predict(data.loc[is_fast, FEATURE_NAMES].to_numpy())
        result[name] = float(np.mean(predicted == AUTOMATED))
        if name == "Decision Tree":
            result["live_alerts"] = alert_rate(model, data[is_fast])
    return result


def plot_confusion_matrices(results, path):
    names = ["HUMAN", "AUTOMATED"]
    fig, axes = plt.subplots(1, len(results), figsize=(5 * len(results), 4.4))
    for ax, (model, metrics) in zip(np.atleast_1d(axes), results.items()):
        matrix = np.array(metrics["confusion_matrix"])
        ax.imshow(matrix, cmap="Blues", vmin=0, vmax=matrix.sum(axis=1).max())
        for (row, col), count in np.ndenumerate(matrix):
            dark = count > matrix.max() / 2
            ax.text(col, row, f"{count:,}", ha="center", va="center", fontsize=16,
                    color="white" if dark else "#191919")
        ax.set_xticks([0, 1], names)
        ax.set_yticks([0, 1], names, rotation=90, va="center")
        ax.set(xlabel="Model's answer", ylabel="True class", title=model)
        ax.tick_params(length=0)
        ax.spines[:].set_visible(False)
    fig.suptitle("Confusion matrix when every person is new to the model (typing windows)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    return fig


def plot_tree_diagram(tree, path):
    fig, ax = plt.subplots(figsize=(22, 10))
    plot_tree(tree, feature_names=FEATURE_NAMES, class_names=["HUMAN", "AUTOMATED"],
              filled=True, rounded=True, impurity=False, proportion=True,
              precision=2, fontsize=9, ax=ax)
    ax.set_title("Decision tree: go left when the rule in the box is true", fontsize=14)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    return fig


def format_scores(results):
    lines = []
    for name, m in results.items():
        (tn, fp), (fn, tp) = m["confusion_matrix"]
        lines += [
            name,
            f"  accuracy {m['accuracy']:.4f}   precision {m['precision']:.4f}   "
            f"recall {m['recall']:.4f}   F1 {m['f1']:.4f}",
            f"  human windows:     {tn} correct, {fp} false alarms",
            f"  automated windows: {tp} caught, {fn} missed",
            "  caught by variant: " + ", ".join(f"{v} {r:.1%}" for v, r in m["caught"].items()),
        ]
        if "group_accuracy" in m:
            lines.append("  accuracy of each group of people: "
                         + ", ".join(f"{a:.1%}" for a in m["group_accuracy"]))
        lines.append("")
    return lines


def format_report(report):
    lines = ["TEST BY PERSON, 5 groups: all people, each tested by a model that never saw them", ""]
    lines += format_scores(report["by_person"])
    people = report["unseen_people"]
    lines += [f"THE SAVED MODEL on the {len(people)} people kept out of its training", ""]
    lines += format_scores(report["unseen_test"])
    lines += ["RANDOM SPLIT, for comparison: the same people are in training and test", ""]
    lines += format_scores(report["random_split"])
    lines.append("Hard test (a): trained without random-delay, then tested on it")
    lines += [f"  {name}: {m['recall']:.1%} of random-delay windows caught"
              for name, m in report["hard_test_unseen_attack"].items()]
    seeds = report["hard_test_unseen_attack"]["Decision Tree"]["caught_with_10_seeds"]
    lines.append(f"  The tree with 10 other random seeds: from {min(seeds):.1%} to {max(seeds):.1%}")
    b = report["hard_test_fast_typists"]
    lines += ["", f"Hard test (b): the {len(b['typists'])} fastest typists "
                  f"({', '.join(b['typists'])}), left out of training, {b['windows']} windows"]
    lines += [f"  {name}: {b[name]:.1%} false alarms" for name in report["by_person"]]
    lines += ["", f"The live program (tree, alerts only from {ALERT_CONFIDENCE:.0%} confidence)"]
    lines += [f"  alert on {kind} windows: {rate:.1%}" for kind, rate in report["live_alerts"].items()]
    lines.append(f"  alert on the fastest typists: {b['live_alerts']:.1%}")
    return "\n".join(lines)


def main():
    data = load_dataset()
    print(data["variant"].value_counts().to_string(), "\n")
    train, test = split_by_person(data)
    models = train_models(train)
    random_train, random_test = split_random(data)
    report = {
        "by_person": cross_validate_by_person(data),
        "unseen_people": sorted(test.loc[test["variant"] == "human", "subject"].unique()),
        "unseen_test": {name: evaluate(m, test) for name, m in models.items()},
        "random_split": {name: evaluate(m, random_test)
                         for name, m in train_models(random_train).items()},
        "hard_test_unseen_attack": hard_test_unseen_attack(train, test),
        "hard_test_fast_typists": hard_test_fast_typists(data),
    }
    tree = models["Decision Tree"]
    report["live_alerts"] = {kind: alert_rate(tree, test[test["variant"] == kind])
                             for kind in ("human", *VARIANTS)}
    text = format_report(report)
    rules = export_text(tree, feature_names=FEATURE_NAMES, class_names=["HUMAN", "AUTOMATED"],
                        decimals=2)
    print(text, "\n\nThe rules of the tree:\n", rules, sep="")

    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "report.txt").write_text(f"{text}\n\nThe rules of the tree:\n{rules}",
                                        encoding="utf-8")
    (RESULTS / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    plot_confusion_matrices(report["by_person"], RESULTS / "confusion_matrix.png")
    plot_tree_diagram(tree, RESULTS / "decision_tree.png")
    MODEL.parent.mkdir(exist_ok=True)
    joblib.dump({"tree": tree, "feature_names": FEATURE_NAMES,
                 "sklearn_version": sklearn.__version__}, MODEL)
    print(f"Saved {MODEL.relative_to(ROOT)} and the charts in results/")


if __name__ == "__main__":
    main()
