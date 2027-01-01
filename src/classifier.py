"""Load the trained decision tree, classify a window and explain the answer."""
import sys
from dataclasses import dataclass
from pathlib import Path

import joblib
import sklearn
import sklearn.tree  # noqa: F401  (lets PyInstaller see what the saved model needs)

from src.features import FEATURE_NAMES, extract_features

HUMAN, AUTOMATED = 0, 1
LABELS = {HUMAN: "HUMAN", AUTOMATED: "AUTOMATED"}

# Plain words for "this feature was below / above the tree's limit".
PHRASES = {
    "mean_delay_ms": ("average delay between keys too short", "average delay between keys high"),
    "std_delay_ms": ("delay variation too low", "delay variation high"),
    "min_delay_ms": ("shortest delay very small", "no quick key pairs, unlike a human"),
    "max_delay_ms": ("no natural pauses between keys", "has long pauses"),
    "mean_hold_ms": ("keys released too quickly", "key-hold time looks human"),
    "keys_per_second": ("typing speed low", "typing speed too high"),
    "burst_length": ("no long fast runs", "too many keys in one fast run"),
    "delay_cv": ("rhythm too even for a human", "uneven rhythm, like a human"),
}


@dataclass
class Verdict:
    label: str          # "HUMAN" or "AUTOMATED"
    confidence: float   # share of training windows in the same leaf with this label
    reason: str         # the most important step, in plain words
    path: list          # every rule the tree followed, top to bottom


def resource_path(relative):
    """Find a bundled file, both from source and inside the PyInstaller exe."""
    base = getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)
    return Path(base) / relative


class Classifier:
    def __init__(self, tree):
        self.tree = tree

    @classmethod
    def load(cls, path=None):
        # joblib files can run code when opened, so only load a model you trust.
        bundle = joblib.load(path or resource_path("models/badusb_model.joblib"))
        if bundle["feature_names"] != FEATURE_NAMES:
            raise ValueError("The model was trained with different features. Train it again.")
        if bundle["sklearn_version"] != sklearn.__version__:
            print(f"Warning: model trained with scikit-learn {bundle['sklearn_version']}, "
                  f"but {sklearn.__version__} is installed.", file=sys.stderr)
        return cls(bundle["tree"])

    def classify(self, delays_s, holds_s):
        return self.classify_features(extract_features(delays_s, holds_s))

    def classify_features(self, features):
        """Walk down the tree one rule at a time, remembering each rule."""
        nodes = self.tree.tree_
        node, path, steps = 0, [], []
        while nodes.children_left[node] != -1:  # -1 marks a leaf
            index, limit = nodes.feature[node], nodes.threshold[node]
            # scikit-learn compares in 32-bit floats, so do the same here.
            went_left = features.astype("float32")[index] <= limit
            child = (nodes.children_left if went_left else nodes.children_right)[node]
            name = FEATURE_NAMES[index]
            sign = "<=" if went_left else ">"
            path.append(f"{name} = {features[index]:.2f} {sign} {limit:.2f}")
            steps.append((node, child, PHRASES[name][0 if went_left else 1]))
            node = child

        # In a scikit-learn classifier, value holds the class shares of a node.
        shares = nodes.value[:, 0, :]
        answer = int(shares[node].argmax())
        # The headline reason is the step that moved the tree furthest to its answer.
        reason = max(
            steps, key=lambda s: shares[s[1]][answer] - shares[s[0]][answer],
            default=(0, 0, "no rule used"),
        )[2]
        return Verdict(LABELS[answer], float(shares[node][answer]), reason, path)
