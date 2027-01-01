import numpy as np
import pandas as pd
import pytest

from src.features import FEATURE_NAMES
from training.data_generator import VARIANTS
from training.train import cross_validate_by_person, split_by_person, split_random


@pytest.fixture
def data():
    """10 people with 20 windows each, and 50 scripts of each variant."""
    rows = [(f"s{person:03d}", "human", 0) for person in range(10) for _ in range(20)]
    rows += [(f"{variant}_{i}", variant, 1) for variant in VARIANTS for i in range(50)]
    data = pd.DataFrame(rows, columns=["subject", "variant", "label"])
    data[FEATURE_NAMES] = np.random.default_rng(1).random((len(data), len(FEATURE_NAMES)))
    return data


def test_split_by_person_never_shares_a_person(data):
    train, test = split_by_person(data)
    assert not set(train["subject"]) & set(test["subject"])
    assert len(train) + len(test) == len(data)
    assert test.loc[test["variant"] == "human", "subject"].nunique() == 3
    assert (test["variant"].value_counts()[list(VARIANTS)] == 15).all()


def test_random_split_does_share_people(data):
    """This is why the random-split score is optimistic."""
    train, test = split_random(data)
    people = set(test.loc[test["variant"] == "human", "subject"])
    assert people <= set(train["subject"])


def test_cross_validation_tests_every_window_once(data):
    for scores in cross_validate_by_person(data).values():
        assert np.sum(scores["confusion_matrix"]) == len(data)
        assert len(scores["group_accuracy"]) == 5
        assert set(scores["caught"]) == set(VARIANTS)
