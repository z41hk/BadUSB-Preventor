"""The tests on the Test page: what they type, what they listen to, PASS or FAIL.

The automated tests press real keys, so they go the same way as a real attack:
Windows, keyboard hook, features, model. They type one harmless sentence and ask
can_type() before every key, so they stop as soon as the test box loses the focus.
"""
import csv
import random
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from src.features import WINDOW_KEYS
from src.monitor import WindowCollector, is_detection
from src.version import VERSION

# The same sentence as tools/type_like_script.py
TEXT = "this is a harmless typing speed test for badusb guard "

HOLD_SECONDS = 4.5     # a little under 5, because nobody counts exactly
HUMAN_WINDOWS = 3      # normal typing ends by itself after this many windows
HUMAN_LIMIT_S = 120
HELD_LIMIT_S = 20


@dataclass(frozen=True)
class TypingTest:
    key: str
    title: str
    expected: str       # "AUTOMATED", "HUMAN" or "NO WARNING"
    about: str
    instruction: str
    typing: dict = None  # the speed in milliseconds, for tests that type by themselves


TESTS = (
    TypingTest("fast", "Automated typing", "AUTOMATED",
               "Types a sentence at 10 ms per key, like a simple BadUSB script.",
               "Typing by itself. Please do not touch the keyboard or click elsewhere.",
               {"delay": 10, "jitter": 0, "hold": 2}),
    TypingTest("harder", "Harder attack", "AUTOMATED",
               "Human-like random delays and key holds. The model often misses this one.",
               "Typing by itself. Please do not touch the keyboard or click elsewhere.",
               {"delay": 90, "jitter": 200, "hold": 70}),
    TypingTest("held", "Held key", "NO WARNING",
               "You hold Backspace for 5 seconds. Holding a key is not typing.",
               "Hold Backspace in the box below for 5 seconds, then let go."),
    TypingTest("human", "Normal human typing", "HUMAN",
               "You type freely. Nothing you write is kept.",
               f"Type a few normal sentences in the box below without long breaks. At least "
               f"{WINDOW_KEYS} keys are needed, and more is better. Then press Finish."),
)


@dataclass(frozen=True)
class Result:
    test: TypingTest
    outcome: str        # "PASS", "FAIL" or "NOT FINISHED"
    verdict: str        # what the model said, or "no verdict"
    confidence: float   # None when the model was not asked
    detail: str
    time: datetime

    @property
    def confidence_text(self):
        return "-" if self.confidence is None else f"{self.confidence:.0%}"


class Recorder:
    """Collects the verdicts of one test. Gets timestamps only, never keys."""

    def __init__(self, classify, min_confidence, check_whole_burst=True, accepts=lambda: True,
                 would_block=False):
        self.classify = classify
        self.min_confidence = min_confidence
        self.would_block = would_block  # a real detection would block the keyboard
        self.accepts = accepts  # False while another window has the focus
        self.collector = WindowCollector(check_whole_burst)
        self.verdicts = []
        self.presses = 0
        self.held_since = None
        self.longest_hold = 0.0

    def feed(self, kind, t):
        if not self.accepts():
            return
        if kind == "release":
            self.held_since = None
            self.collector.release(t)
            return
        self.presses += 1
        if self.held_since is None:
            self.held_since = t
        self.longest_hold = max(self.longest_hold, t - self.held_since)
        window = self.collector.press(t)
        if window is not None:
            self.verdicts.append(self.classify(*window))

    def detections(self):
        return [v for v in self.verdicts if is_detection(v, self.min_confidence)]


def not_finished(test, detail):
    return Result(test, "NOT FINISHED", "no verdict", None, detail, datetime.now())


def judge(test, recorder):
    """Compare what happened with what should happen."""
    detections, verdicts = recorder.detections(), recorder.verdicts

    def result(outcome, detail):
        # Show the verdict that decided the test, or else the surest one.
        shown = max(detections or verdicts, key=lambda v: v.confidence, default=None)
        return Result(test, outcome, shown.label if shown else "no verdict",
                      shown.confidence if shown else None, detail, datetime.now())

    if test.expected == "NO WARNING":
        if detections:
            return result("FAIL", "Holding a key raised a warning.")
        if recorder.longest_hold < HOLD_SECONDS:
            return not_finished(test, f"The key was held for {recorder.longest_hold:.1f} seconds. "
                                      "Hold it for 5 seconds without letting go.")
        return result("PASS", f"The key was held for {recorder.longest_hold:.1f} seconds "
                              "and no warning was raised.")
    if not verdicts:
        return not_finished(test, f"Only {recorder.presses} key presses were heard. The model "
                                  f"needs {WINDOW_KEYS} without a break of 2 seconds.")
    checked = f"{len(detections)} of {len(verdicts)} typing windows raised a warning."
    if detections and recorder.would_block:
        checked += " Outside a test, the keyboard would have been blocked."
    if test.expected == "HUMAN":
        if detections:
            return result("FAIL", f"False alarm: {checked} Reason: {detections[0].reason}. "
                                  "Very fast, even typing can look automated.")
        return result("PASS", checked)
    if detections:
        return result("PASS", f"{checked} Reason: {detections[0].reason}.")
    unsure = [v for v in verdicts if v.label == "AUTOMATED"]
    why = (f"The model said AUTOMATED, but below the {recorder.min_confidence:.0%} your "
           "sensitivity asks for." if unsure else "The model took it for a human.")
    if test.key == "harder":
        why += " This is a known limitation: this attack copies human rhythm."
    return result("FAIL", f"Missed. {why}")


def type_sentence(keyboard, typing, can_type, sleep=time.sleep, uniform=random.uniform):
    """Type TEXT like tools/type_like_script.py. Returns False if it had to stop."""
    for character in TEXT:
        if not can_type():
            return False
        keyboard.press(character)
        try:
            sleep(typing["hold"] / 1000)
        finally:
            keyboard.release(character)  # never leave a key pressed
        gap = typing["delay"] - typing["hold"] + uniform(0, typing["jitter"])
        sleep(max(gap, 0) / 1000)
    return True


def make_keyboard():
    from pynput.keyboard import Controller

    return Controller()


class TestRun:
    """Runs one test on its own thread and hands the Result to on_done."""

    __test__ = False  # the name starts with Test, but this is not a pytest class

    def __init__(self, guard, test, can_type, on_done, make_keyboard=make_keyboard,
                 sleep=time.sleep, clock=time.monotonic):
        self.guard, self.test = guard, test
        self.can_type, self.on_done = can_type, on_done
        self.make_keyboard, self.sleep, self.clock = make_keyboard, sleep, clock
        self.recorder = None              # the page shows its progress
        self.finish = threading.Event()   # the user is done typing
        self.cancel = threading.Event()   # the user pressed Cancel or left the page
        self.thread = threading.Thread(target=self.run, name="typing-test", daemon=True)

    def start(self):
        self.thread.start()

    def run(self):
        try:
            result = self.record()
        except Exception as error:  # show it in the window instead of a traceback
            result = not_finished(self.test, f"The test could not run ({type(error).__name__}).")
        self.on_done(result)

    def record(self):
        if self.guard.alerts.blocked:
            return not_finished(self.test, "The keyboard is blocked now. Release it first.")
        recorder = self.recorder = self.guard.begin_test(self.can_type)
        try:
            if not self.wait_until(self.guard.is_listening, 5):
                return not_finished(self.test, self.guard.problem
                                    or "The keyboard could not be heard.")
            if self.test.typing:
                allowed = lambda: self.can_type() and not self.cancel.is_set()  # noqa: E731
                if not type_sentence(self.make_keyboard(), self.test.typing, allowed, self.sleep):
                    return not_finished(self.test, "Stopped, because the test box was no longer "
                                                   "selected. Nothing was typed anywhere else.")
                # The last key presses may still be on their way through Windows.
                self.wait_until(lambda: recorder.presses >= len(TEXT), 2)
            elif self.test.expected == "NO WARNING":
                self.wait_until(lambda: self.finish.is_set() or (
                    recorder.longest_hold >= HOLD_SECONDS and recorder.held_since is None),
                    HELD_LIMIT_S)
            else:
                self.wait_until(lambda: self.finish.is_set()
                                or len(recorder.verdicts) >= HUMAN_WINDOWS, HUMAN_LIMIT_S)
            if self.cancel.is_set():
                return not_finished(self.test, "Cancelled.")
            return judge(self.test, recorder)
        finally:
            self.guard.end_test()

    def wait_until(self, ready, seconds):
        deadline = self.clock() + seconds
        while not ready():
            if self.cancel.is_set() or self.clock() > deadline:
                return ready()
            self.sleep(0.05)
        return True


def count_outcomes(results):
    passed = sum(r.outcome == "PASS" for r in results)
    return f"{passed} of {len(results)} tests passed"


def export_report(path, results, sensitivity):
    """Write the results as CSV if the name ends in .csv, or else as text."""
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["time", "test", "expected", "model said", "confidence",
                             "result", "detail"])
            for r in results:
                writer.writerow([r.time.isoformat(timespec="seconds"), r.test.title,
                                 r.test.expected, r.verdict, r.confidence_text,
                                 r.outcome, r.detail])
        return
    lines = ["BadUSB Guard test report", f"Version: {VERSION}",
             f"Written: {datetime.now():%Y-%m-%d %H:%M}",
             f"Warnings need a confidence of: {sensitivity:.0%}",
             f"Summary: {count_outcomes(results)}", ""]
    for r in results:
        speed = ("{delay} ms delay, up to {jitter} ms extra, keys held {hold} ms".format(
            **r.test.typing) if r.test.typing else "done by a person")
        lines += [f"[{r.outcome}] {r.test.title}", f"  Time:       {r.time:%Y-%m-%d %H:%M:%S}",
                  f"  Typing:     {speed}", f"  Expected:   {r.test.expected}",
                  f"  Model said: {r.verdict}", f"  Confidence: {r.confidence_text}",
                  f"  Detail:     {r.detail}", ""]
    lines.append("Only key timing was used. The typed text is not recorded.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
