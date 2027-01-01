import numpy as np
import pytest

from src.classifier import Classifier
from src.features import FEATURE_NAMES, extract_features
from training.data_generator import VARIANTS, generate_window


@pytest.fixture(scope="module")
def classifier():
    return Classifier.load()


@pytest.mark.parametrize("variant", ["fixed", "bursty"])
def test_fast_scripts_are_detected(classifier, variant):
    rng = np.random.default_rng(7)
    for _ in range(50):
        verdict = classifier.classify(*generate_window(variant, rng))
        assert verdict.label == "AUTOMATED"
        assert verdict.confidence >= 0.8


def test_relaxed_human_like_typing_is_human(classifier):
    delays = [0.12, 0.35, 0.09, 0.61, 0.22, 0.18, 0.44, 0.15, 0.27, 0.08] * 2
    verdict = classifier.classify(delays, [0.09] * 21)
    assert verdict.label == "HUMAN"


def test_explanation_agrees_with_scikit_learn(classifier):
    """Our walk down the tree must give the same answer as predict_proba."""
    rng = np.random.default_rng(3)
    for i in range(300):
        features = extract_features(*generate_window(VARIANTS[i % 3], rng))
        verdict = classifier.classify_features(features)
        shares = classifier.tree.predict_proba([features])[0]
        assert verdict.label == ("AUTOMATED" if shares.argmax() == 1 else "HUMAN")
        assert verdict.confidence == pytest.approx(shares.max())
        assert verdict.reason and verdict.path


def test_tree_stays_explainable(classifier):
    assert classifier.tree.get_depth() <= 5
    assert classifier.tree.n_features_in_ == len(FEATURE_NAMES)
