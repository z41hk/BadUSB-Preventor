import csv
import json

import pytest

from src import monitor
from src.classifier import Classifier, Verdict
from src.config import Config, load_config
from src.features import BURST_GAP_S, WINDOW_KEYS
from src.monitor import Monitor, WindowCollector, main


def type_keys(collector, n, start=0.0, delay=0.1, hold=0.05):
    """Type n keys one after another and return all completed windows."""
    windows = []
    for i in range(n):
        t = start + i * delay
        windows.append(collector.press(t))
        collector.release(t + hold)
    return [w for w in windows if w is not None]


def test_window_is_complete_after_21_presses():
    assert type_keys(WindowCollector(), WINDOW_KEYS - 1) == []
    (delays, holds), = type_keys(WindowCollector(), WINDOW_KEYS)
    assert delays == pytest.approx([0.1] * 20)
    assert holds == pytest.approx([0.05] * 20)


def test_long_pause_starts_a_new_burst():
    collector = WindowCollector()
    assert type_keys(collector, 15) == []
    assert type_keys(collector, 15, start=1.4 + BURST_GAP_S + 0.1) == []


def test_rest_of_a_burst_is_checked_only_when_configured():
    assert len(type_keys(WindowCollector(True), WINDOW_KEYS * 3)) == 3
    assert len(type_keys(WindowCollector(False), WINDOW_KEYS * 3)) == 1


def test_overlapping_keys_keep_the_correct_mean_hold():
    """Key A is held 0.30 s, key B 0.05 s, with B pressed and released inside A."""
    collector = WindowCollector()
    collector.press(0.0)
    collector.press(0.1)
    collector.release(0.15)
    collector.release(0.30)
    assert sum(collector.holds) / 2 == pytest.approx((0.30 + 0.05) / 2)


def test_held_key_is_not_an_attack_and_typing_works_afterwards():
    collector = WindowCollector()
    assert [w for i in range(200) if (w := collector.press(0.5 + i * 0.033))] == []
    collector.release(7.2)
    assert len(type_keys(collector, WINDOW_KEYS + 2, start=7.3)) == 1


@pytest.fixture
def guard(tmp_path, monkeypatch):
    responses = []
    monkeypatch.setattr(monitor, "respond", lambda *a, **k: responses.append(a))
    guard = Monitor(Classifier.load(), Config())
    guard.log_path = tmp_path / "log.csv"
    guard.responses = responses
    return guard


def test_detection_is_logged_without_timings_and_alerts_once(guard):
    guard.handle(Verdict("AUTOMATED", 0.99, "delay variation too low", []))
    guard.handle(Verdict("AUTOMATED", 0.99, "delay variation too low", []))
    rows = list(csv.reader(guard.log_path.open()))
    assert rows[0] == ["timestamp", "verdict", "confidence", "reason", "action"]
    assert len(rows) == 3
    assert len(guard.responses) == 1  # the second one is within the cooldown


def test_alert_still_appears_when_the_log_cannot_be_written(guard, tmp_path):
    guard.log_path = tmp_path / "missing_folder" / "log.csv"
    guard.handle(Verdict("AUTOMATED", 0.99, "", []))
    assert len(guard.responses) == 1


def test_human_and_uncertain_verdicts_do_nothing(guard):
    guard.handle(Verdict("HUMAN", 0.99, "", []))
    guard.handle(Verdict("AUTOMATED", 0.6, "", []))
    assert guard.responses == []
    assert not guard.log_path.exists()


def test_key_identity_is_never_stored(guard):
    guard.on_press("SECRET")
    guard.on_release("SECRET")
    events = [guard.events.get(), guard.events.get()]
    assert [kind for kind, _ in events] == ["press", "release"]
    assert all(isinstance(t, float) for _, t in events)


def test_config(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"response": "log_only"}))
    assert load_config(path).response == "log_only"
    for bad in ({"response": "explode"}, {"min_confidence": 2}, {"typo": 1},
                {"check_whole_burst": "false"}):
        path.write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            load_config(path)


def test_shipped_config_matches_the_defaults():
    assert load_config() == Config()


def test_simulate_mode_runs(capsys):
    assert main(["--simulate", "--samples", "1", "--seed", "1"]) == 0
    output = capsys.readouterr().out
    assert "AUTOMATED" in output and "random-delay" in output
