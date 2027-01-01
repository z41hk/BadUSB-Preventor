import numpy as np
import pytest

from src.features import (BURST_GAP_S, FEATURE_NAMES, WINDOW_DELAYS, WINDOW_KEYS,
                          extract_features, longest_fast_run)
from training.data_generator import N_DELAYS, VARIANTS, generate_window, write_csv


def named(delays, holds):
    return dict(zip(FEATURE_NAMES, extract_features(delays, holds)))


def test_known_values():
    f = named([0.1, 0.2, 0.3], [0.05, 0.07])
    assert f["mean_delay_ms"] == pytest.approx(200)
    assert f["std_delay_ms"] == pytest.approx(81.65, abs=0.01)
    assert f["min_delay_ms"] == pytest.approx(100)
    assert f["max_delay_ms"] == pytest.approx(300)
    assert f["mean_hold_ms"] == pytest.approx(60)
    assert f["keys_per_second"] == pytest.approx(5)
    assert f["burst_length"] == 1
    assert f["delay_cv"] == pytest.approx(0.408, abs=0.001)


def test_delay_cv_does_not_depend_on_typing_speed():
    slow = named([0.1, 0.2, 0.3], [0.05])
    fast = named([0.05, 0.1, 0.15], [0.05])
    assert slow["delay_cv"] == pytest.approx(fast["delay_cv"])


def test_burst_length_counts_the_longest_fast_run():
    assert longest_fast_run([0.01, 0.01, 0.5, 0.01, 0.01, 0.01]) == 4
    assert longest_fast_run([0.5, 0.5]) == 1


def test_identical_timestamps_do_not_crash():
    assert np.isfinite(extract_features([0.0] * 20, [0.0] * 21)).all()


@pytest.mark.parametrize("delays, holds", [
    ([0.1], [0.1]), ([0.1, 0.2], []), ([0.1, -0.2], [0.1]), ([0.1, float("nan")], [0.1]),
])
def test_bad_input_is_rejected(delays, holds):
    with pytest.raises(ValueError):
        extract_features(delays, holds)


def test_training_and_live_windows_have_the_same_size():
    assert N_DELAYS == WINDOW_DELAYS == WINDOW_KEYS - 1


@pytest.mark.parametrize("variant", VARIANTS)
def test_generator_is_repeatable_and_positive(variant):
    delays, holds = generate_window(variant, np.random.default_rng(1))
    again, _ = generate_window(variant, np.random.default_rng(1))
    assert (delays > 0).all() and (holds > 0).all()
    assert np.array_equal(delays, again)


@pytest.mark.parametrize("variant", VARIANTS)
def test_generator_changes_its_settings_for_every_window(variant):
    """No single longest or shortest delay may be shared by all windows."""
    rng = np.random.default_rng(2)
    windows = [generate_window(variant, rng)[0] for _ in range(200)]
    for limit in (np.min, np.max):
        limits = [limit(delays) for delays in windows]
        assert np.percentile(limits, 90) > 1.5 * np.percentile(limits, 10)
    assert max(delays.max() for delays in windows) < BURST_GAP_S


def test_generator_rejects_unknown_variant():
    with pytest.raises(ValueError):
        generate_window("other", np.random.default_rng(1))


def test_csv_features_match_live_features(tmp_path):
    """The training path (CSV) and the live path (collector) must agree."""
    from src.monitor import replay
    from training.train import load_windows

    path = tmp_path / "automated.csv"
    write_csv(path, windows_per_variant=1, seed=5)
    from_csv = load_windows(path, 1)
    rng = np.random.default_rng(5)
    for i, variant in enumerate(VARIANTS):
        live = extract_features(*replay(*generate_window(variant, rng)))
        # Small differences are allowed because the CSV stores only 4 decimals.
        for name, a, b in zip(FEATURE_NAMES, from_csv.loc[i, FEATURE_NAMES], live):
            assert a == pytest.approx(b, rel=0.1, abs=0.2), (variant, name)
