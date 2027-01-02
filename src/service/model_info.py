"""Facts about the model for the About page, read from results/report.txt."""
import re

from src.classifier import resource_path
from src.features import FEATURE_NAMES

FEATURES = {
    "mean_delay_ms": "average time between key presses",
    "std_delay_ms": "how much those times vary",
    "min_delay_ms": "shortest time between keys",
    "max_delay_ms": "longest time between keys",
    "mean_hold_ms": "average time a key is held down",
    "keys_per_second": "typing speed",
    "burst_length": "longest run of very fast keys",
    "delay_cv": "how uneven the rhythm is",
}


def tree_scores(path=None):
    """The decision tree's scores on people it never saw, the first block in the report."""
    text = (path or resource_path("results/report.txt")).read_text(encoding="utf-8")
    block = text.split("Decision Tree", 1)[1].split("KNN", 1)[0]
    scores = {name: float(re.search(rf"{name} (\d\.\d+)", block)[1])
              for name in ("accuracy", "precision", "recall", "F1")}
    correct, wrong = re.search(r"(\d+) correct, (\d+) false alarms", block).groups()
    scores["false alarms"] = int(wrong) / (int(correct) + int(wrong))
    return scores


def describe(path=None):
    """Lines for the About page. A missing or changed report must not stop the app."""
    lines = ["Decision tree (scikit-learn), tested on people it had never seen:"]
    try:
        scores = tree_scores(path)
        lines.append(", ".join(f"{name} {value:.1%}" for name, value in scores.items()) + ".")
    except (OSError, IndexError, TypeError, ValueError):
        lines.append("The report with the scores could not be read. See results/report.txt "
                     "in the repository.")
    return lines, [(name, FEATURES[name]) for name in FEATURE_NAMES]
