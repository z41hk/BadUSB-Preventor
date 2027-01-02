"""Test page: run the typing tests inside the app and export a report."""
import sys
import tkinter as tk
from datetime import datetime

from src.service.lockdown import DEMO_SECONDS
from src.service.typing_tests import (
    HOLD_SECONDS, TESTS, TEXT, TestRun, count_outcomes, export_report)
from src.ui import theme
from src.ui.theme import px

OUTCOME_COLOURS = {"PASS": theme.SUCCESS_TEXT, "FAIL": theme.DANGER_TEXT,
                   "NOT FINISHED": theme.WARNING_TEXT}
IDLE = "Press Run next to a test. Typing in this box only counts while a test is running."


def window_in_front():
    """The number Windows gives to the window that receives typing now."""
    if sys.platform != "win32":
        return None
    import ctypes

    ctypes.windll.user32.GetForegroundWindow.restype = ctypes.c_void_p
    return ctypes.windll.user32.GetForegroundWindow()


class TestsPage(theme.Page):
    title = "Test"
    __test__ = False  # not a pytest class

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.run, self.waiting, self.results = None, [], {}
        self.box_has_focus, self.our_window = False, None
        self.export_button = theme.button(self.heading, "Export report", self.export,
                                          theme.SURFACE, keyboard=True)
        self.export_button.pack(side="right")
        self.all_button = theme.button(self.heading, "Run all tests",
                                       lambda: self.start(list(TESTS)))
        self.all_button.pack(side="right", padx=px(8))

        box = theme.card(self.body, "Test box")
        self.instruction = theme.wrapped(box, IDLE)
        self.instruction.pack(fill="x", pady=(0, px(6)))
        self.text = theme.paint(
            tk.Text(box, height=4, wrap="word", font=theme.font(11), relief="flat",
                    highlightthickness=2, padx=px(8), pady=px(6), undo=False),
            bg=theme.TEST_BOX, fg=theme.TEXT, insertbackground=theme.TEXT,
            selectbackground=theme.ROW_SELECTED, selectforeground=theme.TEXT,
            highlightbackground=theme.BORDER, highlightcolor=theme.ACCENT_TEXT)
        self.text.pack(fill="x")
        self.text.bind("<FocusIn>", lambda _e: self.set_focus(True))
        self.text.bind("<FocusOut>", lambda _e: self.set_focus(False))
        line = theme.frame(box)
        line.pack(fill="x", pady=(px(8), 0))
        self.finish_button = theme.button(line, "Finish", self.finish, theme.SUCCESS)
        self.finish_button.pack(side="left")
        self.cancel_button = theme.button(line, "Cancel", self.cancel, theme.SURFACE)
        self.cancel_button.pack(side="left", padx=px(8))
        self.progress = theme.label(line, colour=theme.MUTED)
        self.progress.pack(side="left", padx=px(6))

        self.rows = {test.key: self.build_row(test) for test in TESTS}
        self.build_demo()
        self.summary = theme.wrapped(self.body, "Tests never block the keyboard, never lock "
                                     "the PC and are not added to History. What you type here "
                                     "is not kept.", 9)
        self.summary.pack(fill="x", pady=(0, px(14)))
        self.show_buttons()

    def build_row(self, test):
        box = theme.card(self.body, pady=(0, px(10)))
        right = theme.frame(box)
        right.pack(side="right", padx=(px(12), 0))
        # Mouse only: live protection rests during a test, so a fake keyboard must not start one.
        run = theme.button(right, "Run", lambda: self.start([test]), width=7)
        run.pack(side="right")
        outcome = theme.label(right, "", 11, "bold")
        outcome.pack(side="right", padx=px(12))
        left = theme.frame(box)
        left.pack(side="left", fill="x", expand=True)
        theme.label(left, test.title, 11, "bold").pack(fill="x")
        theme.wrapped(left, f"{test.about} Expected: {test.expected}.", 9).pack(fill="x")
        detail = theme.wrapped(left, "", 9, theme.TEXT)
        return run, outcome, detail

    def build_demo(self):
        box = theme.card(self.body, pady=(0, px(10)))
        self.demo_button = theme.button(box, "Lockdown demo", self.demo, theme.DANGER)
        self.demo_button.pack(side="right", padx=(px(12), 0))
        theme.label(box, "Lockdown demo", 11, "bold").pack(fill="x")
        theme.wrapped(box, f"Really blocks the keyboard, but only for {DEMO_SECONDS} seconds. "
                           "The tests above never do that.", 9).pack(fill="x")

    def demo(self):
        if not self.guard.start_demo():
            self.app.notice("The demo needs protection to be on and no other warning to be "
                            "open. Start protection on the Dashboard first.")

    # --- running --------------------------------------------------------------------

    def start(self, tests):
        if self.run is not None or not tests:
            return
        test, self.waiting = tests[0], tests[1:]
        self.text.delete("1.0", "end")
        if test.expected == "NO WARNING":
            self.text.insert("1.0", TEXT * 4)  # something for Backspace to delete
        self.instruction["text"] = f"{test.title}: {test.instruction}"
        self.rows[test.key][1]["text"] = "Running"
        for words in (self.instruction, self.rows[test.key][1]):
            theme.paint(words, fg=theme.ACCENT_TEXT)
        self.canvas.yview_moveto(0)
        self.text.focus_force()
        self.text.update_idletasks()
        self.our_window = window_in_front()
        # The result arrives on the test's thread, so it goes through the app's queue.
        self.run = TestRun(self.guard, test, self.can_type,
                           lambda result: self.app.messages.put(("test", result)))
        self.show_buttons()
        self.run.timer = self.after(400, self.begin)  # give the box time to get the focus

    def begin(self):
        self.run.timer = None
        self.our_window = window_in_front()
        self.run.start()

    def can_type(self):
        """May the test press a key now? Called on the test's thread."""
        return self.box_has_focus and window_in_front() == self.our_window

    def set_focus(self, has_focus):
        self.box_has_focus = has_focus

    def finish(self):
        if self.run is not None:
            self.run.finish.set()

    def cancel(self):
        """Stop the running test and the ones after it."""
        self.waiting = []
        if self.run is None:
            return
        self.run.cancel.set()
        if self.run.timer is not None:  # it was cancelled before it began
            self.after_cancel(self.run.timer)
            self.run = None
            for _, outcome, _ in self.rows.values():
                if outcome["text"] == "Running":
                    outcome["text"] = ""
            self.reset_box()

    def done(self, result):
        self.run = None
        self.results[result.test.key] = result
        _, outcome, detail = self.rows[result.test.key]
        outcome["text"] = result.outcome
        theme.paint(outcome, fg=OUTCOME_COLOURS[result.outcome])
        said = ("" if result.confidence is None else
                f"The model said {result.verdict} with {result.confidence_text} confidence. ")
        detail["text"] = said + result.detail
        detail.pack(fill="x", pady=(px(3), 0))
        self.summary["text"] = f"{count_outcomes(self.ordered_results())}."
        self.reset_box()
        if self.waiting:
            self.start(self.waiting)

    def reset_box(self):
        self.text.delete("1.0", "end")  # do not keep what was typed
        self.instruction["text"] = IDLE
        theme.paint(self.instruction, fg=theme.MUTED)
        self.progress["text"] = ""
        self.show_buttons()

    def show_buttons(self):
        busy = self.run is not None
        for run, _, _ in self.rows.values():
            theme.set_button(run, not busy)
        theme.set_button(self.all_button, not busy)
        theme.set_button(self.demo_button, not busy)
        theme.set_button(self.export_button, not busy and bool(self.results))
        theme.set_button(self.cancel_button, busy)
        theme.set_button(self.finish_button, busy and self.run.test.expected == "HUMAN")

    def refresh(self, status):
        recorder = self.run and self.run.recorder
        if not recorder:
            return
        if self.run.test.expected == "NO WARNING":
            text = f"Held for {recorder.longest_hold:.1f} of {HOLD_SECONDS + 0.5:.0f} seconds"
        else:
            text = f"{recorder.presses} key presses, {len(recorder.verdicts)} windows checked"
        if not self.box_has_focus:
            text = "Click in the box to continue."
        self.progress["text"] = text

    # --- report ---------------------------------------------------------------------

    def ordered_results(self):
        return [self.results[test.key] for test in TESTS if test.key in self.results]

    def export(self):
        path = self.app.ask_save_path(f"badusb-guard-test-{datetime.now():%Y-%m-%d}.txt",
                                      (("Text file", "*.txt"), ("CSV file", "*.csv")))
        if path and self.app.attempt("The report could not be saved", export_report, path,
                                     self.ordered_results(),
                                     self.guard.settings.min_confidence):
            self.app.notice(f"Report saved to {path}", good=True)
