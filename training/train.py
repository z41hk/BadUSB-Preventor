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
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, export_text, plot_tree

from src.classifier import AUTOMATED, HUMAN
from src.config import Config
from src.features import BURST_GAP_S, FEATURE_NAMES, WINDOW_KEYS, extract_features
from training.data_generator import DEFAULT_OUTPUT as AUTOMATED_CSV
from training.data_generator import VARIANTS, write_csv
from training.download_data import OUTPUT as HUMAN_CSV

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
MODEL = ROOT / "models" / "badusb_model.joblib"
SEED = 42
MAX_DEPTH = 4
PRUNING = 0.002     # removes tree branches that hardly change the answer
FASTEST_TYPISTS = 5
ALERT_CONFIDENCE = Config().min_confidence  # the live program's default


def load_windows(csv_path, label):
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
            features = extract_features(window_delays, holds[i:i + 2].ravel()[:WINDOW_KEYS])
            rows.append([subject, *features])
    windows = pd.DataFrame(rows, columns=["subject", *FEATURE_NAMES])
    windows["label"] = label
    return windows


def load_dataset():
    if not HUMAN_CSV.exists():
        sys.exit("The CMU dataset is missing. Run: python -m training.download_data")
    human = load_windows(HUMAN_CSV, HUMAN)
    human["variant"] = "human"
    # Same number of automated and human windows, split over the 3 variants.
    write_csv(AUTOMATED_CSV, len(human) // len(VARIANTS), SEED)
    automated = load_windows(AUTOMATED_CSV, AUTOMATED)
    automated["variant"] = automated["subject"].str.rsplit("_", n=1).str[0]
    return pd.concat([human, automated], ignore_index=True)


def train_models(train):
    """Fit both models. KNN measures distance, so it needs scaled features."""
    x, y = train[FEATURE_NAMES].to_numpy(), train["label"].to_numpy()
    tree = DecisionTreeClassifier(max_depth=MAX_DEPTH, min_samples_leaf=20,
                                  ccp_alpha=PRUNING, random_state=SEED)
    knn = make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=5))
    return {"Decision Tree": tree.fit(x, y), "KNN": knn.fit(x, y)}


def evaluate(model, test):
    y = test["label"].to_numpy()
    predicted = model.predict(test[FEATURE_NAMES].to_numpy())
    return {
        "accuracy": accuracy_score(y, predicted),
        "precision": precision_score(y, predicted, zero_division=0),
        "recall": recall_score(y, predicted, zero_division=0),
        "f1": f1_score(y, predicted, zero_division=0),
        "confusion_matrix": confusion_matrix(y, predicted, labels=[HUMAN, AUTOMATED]).tolist(),
    }


def split(data):
    """70% train, 30% test, with the same share of every variant in both."""
    return train_test_split(data, test_size=0.3, stratify=data["variant"], random_state=SEED)


def detection_by_variant(model, test):
    """Share of each automated variant that the model catches."""
    return {v: evaluate(model, test[test["variant"] == v])["recall"] for v in VARIANTS}


def alert_rate(model, windows):
    """Share of windows that are AUTOMATED and certain enough for a live alert."""
    share = model.predict_proba(windows[FEATURE_NAMES].to_numpy())[:, AUTOMATED]
    return float(np.mean(share >= ALERT_CONFIDENCE))


def hard_test_unseen_attack(train, test):
    """(a) Train without random-delay, then see if it is caught anyway."""
    models = train_models(train[train["variant"] != "random-delay"])
    subset = test[test["variant"].isin(["human", "random-delay"])]
    return {name: evaluate(model, subset) for name, model in models.items()}


def hard_test_fast_typists(data):
    """(b) False alarms on the fastest people, who are left out of training."""
    human = data[data["variant"] == "human"]
    speed = human.groupby("subject")["mean_delay_ms"].mean().sort_values()
    fastest = list(speed.index[:FASTEST_TYPISTS])
    is_fast = data["subject"].isin(fastest)
    others, _ = split(data[~is_fast])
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
    fig.suptitle("Confusion matrix on the 30% test set (typing windows)")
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


def format_report(report):
    lines = []
    for name, m in report["main_test"].items():
        (tn, fp), (fn, tp) = m["confusion_matrix"]
        lines += [
            f"{name} on the 30% test set",
            f"  accuracy {m['accuracy']:.4f}   precision {m['precision']:.4f}   "
            f"recall {m['recall']:.4f}   F1 {m['f1']:.4f}",
            f"  human windows:     {tn} correct, {fp} false alarms",
            f"  automated windows: {tp} caught, {fn} missed",
            "  caught by variant: " + ", ".join(
                f"{v} {r:.1%}" for v, r in report["detection_by_variant"][name].items()),
            "",
        ]
    lines.append("Hard test (a): trained without random-delay, then tested on it")
    lines += [f"  {name}: {m['recall']:.1%} of random-delay windows caught"
              for name, m in report["hard_test_unseen_attack"].items()]
    b = report["hard_test_fast_typists"]
    lines += ["", f"Hard test (b): the {len(b['typists'])} fastest typists "
                  f"({', '.join(b['typists'])}), left out of training, {b['windows']} windows"]
    lines += [f"  {name}: {b[name]:.1%} false alarms" for name in report["main_test"]]
    lines += ["", f"The live program (tree, alerts only from {ALERT_CONFIDENCE:.0%} confidence)"]
    lines += [f"  alert on {kind} windows: {rate:.1%}" for kind, rate in report["live_alerts"].items()]
    lines.append(f"  alert on the fastest typists: {b['live_alerts']:.1%}")
    return "\n".join(lines)


def main():
    data = load_dataset()
    print(data["variant"].value_counts().to_string(), "\n")
    train, test = split(data)
    models = train_models(train)
    report = {
        "main_test": {name: evaluate(m, test) for name, m in models.items()},
        "detection_by_variant": {n: detection_by_variant(m, test) for n, m in models.items()},
        "hard_test_unseen_attack": hard_test_unseen_attack(train, test),
        "hard_test_fast_typists": hard_test_fast_typists(data),
    }
    tree = models["Decision Tree"]
    report["live_alerts"] = {kind: alert_rate(tree, test[test["variant"] == kind])
                             for kind in ("human", *VARIANTS)}
    text = format_report(report)
    rules = export_text(tree, feature_names=FEATURE_NAMES, class_names=["HUMAN", "AUTOMATED"],
                        decimals=1)
    print(text, "\n\nThe rules of the tree:\n", rules, sep="")

    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "report.txt").write_text(f"{text}\n\nThe rules of the tree:\n{rules}",
                                        encoding="utf-8")
    (RESULTS / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    plot_confusion_matrices(report["main_test"], RESULTS / "confusion_matrix.png")
    plot_tree_diagram(tree, RESULTS / "decision_tree.png")
    MODEL.parent.mkdir(exist_ok=True)
    joblib.dump({"tree": tree, "feature_names": FEATURE_NAMES,
                 "sklearn_version": sklearn.__version__}, MODEL)
    print(f"Saved {MODEL.relative_to(ROOT)} and the charts in results/")


if __name__ == "__main__":
    main()
