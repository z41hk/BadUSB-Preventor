import csv
import types
from pathlib import Path

import pytest

from src.classifier import Classifier, Verdict
from src.features import WINDOW_KEYS
from src.service.typing_tests import (
    TESTS, TEXT, Recorder, TestRun, export_report, judge, type_sentence)

FAST, HARDER, HELD, HUMAN = TESTS
BOT = Verdict("AUTOMATED", 0.97, "rhythm too even for a human", [])
UNSURE = Verdict("AUTOMATED", 0.6, "rhythm too even for a human", [])
PERSON = Verdict("HUMAN", 0.95, "has long pauses", [])


def recorder_with(*verdicts, hold=0.0):
    recorder = Recorder(None, 0.8)
    recorder.verdicts, recorder.longest_hold = list(verdicts), hold
    return recorder


@pytest.mark.parametrize("test, recorder, outcome, verdict", [
    (FAST, recorder_with(BOT, BOT), "PASS", "AUTOMATED"),
    (FAST, recorder_with(PERSON, BOT), "PASS", "AUTOMATED"),   # one warning is enough
    (FAST, recorder_with(PERSON), "FAIL", "HUMAN"),
    (FAST, recorder_with(), "NOT FINISHED", "no verdict"),
    (HARDER, recorder_with(UNSURE), "FAIL", "AUTOMATED"),      # not sure enough to warn
    (HUMAN, recorder_with(PERSON, PERSON), "PASS", "HUMAN"),
    (HUMAN, recorder_with(UNSURE), "PASS", "AUTOMATED"),       # no warning, so no problem
    (HUMAN, recorder_with(PERSON, BOT), "FAIL", "AUTOMATED"),
    (HUMAN, recorder_with(), "NOT FINISHED", "no verdict"),
    (HELD, recorder_with(hold=5), "PASS", "no verdict"),
    (HELD, recorder_with(hold=2), "NOT FINISHED", "no verdict"),
    (HELD, recorder_with(BOT, hold=5), "FAIL", "AUTOMATED")])
def test_pass_fail_rules(test, recorder, outcome, verdict):
    result = judge(test, recorder)
    assert (result.outcome, result.verdict) == (outcome, verdict)
    assert result.detail


def test_details_explain_a_missed_attack():
    assert "below the 80%" in judge(HARDER, recorder_with(UNSURE)).detail
    assert "known limitation" in judge(HARDER, recorder_with(PERSON)).detail
    assert "known limitation" not in judge(FAST, recorder_with(PERSON)).detail


def test_details_say_what_would_have_been_blocked():
    recorder = recorder_with(BOT)
    assert "blocked" not in judge(FAST, recorder).detail
    recorder.would_block = True
    assert "would have been blocked" in judge(FAST, recorder).detail


def test_recorder_ignores_typing_outside_the_test_box():
    focused = [True]
    recorder = Recorder(Classifier.load().classify, 0.8, accepts=lambda: focused[0])
    for i in range(WINDOW_KEYS * 2):
        focused[0] = i < WINDOW_KEYS
        recorder.feed("press", i * 0.01)
        recorder.feed("release", i * 0.01 + 0.002)
    assert recorder.presses == WINDOW_KEYS
    assert [v.label for v in recorder.verdicts] == ["AUTOMATED"]


def test_recorder_measures_a_held_key():
    recorder = Recorder(Classifier.load().classify, 0.8)
    for i in range(160):  # Windows repeats the press about 30 times a second
        recorder.feed("press", i / 30)
    recorder.feed("release", 5.3)
    assert recorder.longest_hold == pytest.approx(5.3, abs=0.01)
    assert judge(HELD, recorder).outcome == "PASS"


class FakeKeyboard:
    def __init__(self, guard=None):
        self.guard, self.typed, self.down = guard, "", None

    def press(self, key):
        assert self.down is None
        self.down = key
        self.typed += key
        if self.guard:
            self.guard.send("press")

    def release(self, key):
        assert self.down == key
        self.down = None
        if self.guard:
            self.guard.send("release")


def test_typing_stops_when_the_box_loses_the_focus():
    keyboard = FakeKeyboard()
    done = type_sentence(keyboard, FAST.typing, lambda: len(keyboard.typed) < 5, lambda s: None)
    assert done is False
    assert keyboard.typed == TEXT[:5] and keyboard.down is None


def test_typing_uses_the_speed_of_the_test():
    pauses = []
    assert type_sentence(FakeKeyboard(), HARDER.typing, lambda: True, pauses.append,
                         lambda low, high: high)
    assert pauses[:2] == pytest.approx([0.070, 0.220])


def test_the_sentence_is_the_one_from_the_tools_folder():
    source = (Path(__file__).parent.parent / "tools" / "type_like_script.py").read_text()
    assert f'TEXT = "{TEXT}"' in source
    assert TEXT.replace(" ", "").isalpha()  # no Enter, no shortcuts


class FakeGuard:
    alerts = types.SimpleNamespace(blocked=False)

    """Delivers the keys of FakeKeyboard to the recorder, on a made-up clock."""

    def __init__(self, listening=True):
        self.listening, self.problem, self.recorder, self.ended = listening, "", None, False
        self.now = 0.0

    def begin_test(self, accepts):
        self.recorder = Recorder(Classifier.load().classify, 0.8, accepts=accepts)
        return self.recorder

    def end_test(self):
        self.ended = True

    def is_listening(self):
        return self.listening

    def send(self, kind):
        self.recorder.feed(kind, self.now)

    def sleep(self, seconds):
        self.now += seconds


def run(test, guard, can_type=lambda: True, before=lambda run: None):
    results = []
    test_run = TestRun(guard, test, can_type, results.append, lambda: FakeKeyboard(guard),
                       guard.sleep, lambda: guard.now)
    before(test_run)
    test_run.run()
    assert guard.ended
    return results[0]


def test_run_of_the_automated_test():
    result = run(FAST, FakeGuard())
    assert (result.outcome, result.confidence_text) == ("PASS", "100%")
    assert "2 of 2" in result.detail


def test_run_without_focus_types_nothing():
    guard = FakeGuard()
    result = run(FAST, guard, can_type=lambda: False)
    assert result.outcome == "NOT FINISHED"
    assert guard.recorder.presses == 0


def test_run_reports_a_keyboard_problem_and_a_crash():
    guard = FakeGuard(listening=False)
    guard.problem = "no hook"
    assert run(FAST, guard).detail == "no hook"
    guard = FakeGuard()
    guard.send = lambda kind: 1 / 0
    assert "ZeroDivisionError" in run(FAST, guard).detail


def test_run_can_be_cancelled_finished_and_times_out():
    assert run(HUMAN, FakeGuard(), before=lambda r: r.cancel.set()).detail == "Cancelled."
    assert "Only 0 key presses" in run(HUMAN, FakeGuard(), before=lambda r: r.finish.set()).detail
    assert run(HELD, FakeGuard()).outcome == "NOT FINISHED"


def test_reports(tmp_path):
    results = [judge(FAST, recorder_with(BOT)), judge(HELD, recorder_with(hold=5))]
    export_report(tmp_path / "report.txt", results, 0.8)
    text = (tmp_path / "report.txt").read_text()
    assert "[PASS] Automated typing" in text and "2 of 2 tests passed" in text
    export_report(tmp_path / "report.CSV", results, 0.8)
    rows = list(csv.DictReader((tmp_path / "report.CSV").open()))
    assert [(r["test"], r["confidence"], r["result"]) for r in rows] == [
        ("Automated typing", "97%", "PASS"), ("Held key", "-", "PASS")]
