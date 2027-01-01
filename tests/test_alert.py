import tkinter as tk

import pytest

from src import alert
from src.classifier import Verdict

CLOSE_WAYS = ["Ignore", "Lock this PC", "X"]
VERDICT = Verdict("AUTOMATED", 1.0, "test", [])


class FakeWindow:
    """Stands in for tk.Tk, so these tests need no screen and no real Tk."""

    def __init__(self):
        self.timers = {}
        self.timers_at_close = None
        self.x_button = None
        self.events = []

    def title(self, text): pass
    def attributes(self, *args): pass
    def resizable(self, *args): pass

    def protocol(self, name, command):
        assert name == "WM_DELETE_WINDOW"
        self.x_button = command

    def after(self, _milliseconds, function):
        timer = f"after#{len(self.events)}"
        self.events.append(timer)
        self.timers[timer] = function
        return timer

    def after_cancel(self, timer):
        del self.timers[timer]

    def destroy(self):
        assert self.timers_at_close is None, "the window was closed twice"
        self.timers_at_close = len(self.timers)

    def mainloop(self):
        """Run the timers, and let the user close the window after the second one."""
        for _ in range(2):
            timer = next(iter(self.timers))
            self.timers.pop(timer)()
        self.close_by_user()


class FakeWidget:
    def __init__(self, *args, **options):
        self.options = options

    def pack(self, **options): pass


@pytest.fixture
def locks(monkeypatch):
    calls = []
    monkeypatch.setattr(alert, "lock_workstation", lambda: calls.append("locked"))
    return calls


@pytest.mark.parametrize("way", CLOSE_WAYS)
def test_closing_the_popup_cancels_the_timer(monkeypatch, locks, way):
    """A timer that outlives the window prints 'invalid command name'."""
    window, buttons, ticks = FakeWindow(), {}, []

    def fake_button(*args, **options):
        buttons[options["text"]] = options
        return FakeWidget()

    monkeypatch.setattr(tk, "Tk", lambda: window)
    monkeypatch.setattr(tk, "Label", FakeWidget)
    monkeypatch.setattr(tk, "Frame", FakeWidget)
    monkeypatch.setattr(tk, "Button", fake_button)
    window.close_by_user = lambda: (window.x_button if way == "X" else buttons[way]["command"])()

    alert.show_popup(VERDICT, tick=lambda: ticks.append(1))

    assert len(ticks) == 2
    assert window.timers_at_close == 0
    assert locks == (["locked"] if way == "Lock this PC" else [])
    # The fake keyboard must not be able to press the buttons.
    assert all(options["takefocus"] == 0 for options in buttons.values())


@pytest.fixture
def real_window():
    """A real Tk window. Skips the test only where Tk itself cannot start.

    GitHub's Windows machine sometimes fails to read Tk's own files.
    """
    try:
        window = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"Tk cannot start here: {str(error).strip().splitlines()[0]}")
    return window


def find_button(widget, text):
    for child in widget.winfo_children():
        if isinstance(child, tk.Button) and child["text"] == text:
            return child
        found = find_button(child, text)
        if found:
            return found
    return None


@pytest.mark.parametrize("way", CLOSE_WAYS)
def test_closing_a_real_popup_leaves_no_timer(real_window, monkeypatch, locks, way):
    ticks, timers_at_close = [], []
    real_destroy = real_window.destroy

    def destroy():
        timers_at_close.append(len(real_window.tk.call("after", "info")))
        real_destroy()

    def close():
        if way == "X":
            real_window.tk.call(real_window.protocol("WM_DELETE_WINDOW"))
        else:
            find_button(real_window, way).invoke()

    def tick():
        ticks.append(1)
        if len(ticks) == 2:  # the timer has restarted itself at least once
            real_window.after_idle(close)

    monkeypatch.setattr(real_window, "destroy", destroy)
    # show_popup gets this window, so Tk does not have to start a second time.
    monkeypatch.setattr(tk, "Tk", lambda: real_window)
    alert.show_popup(VERDICT, tick)

    assert len(ticks) == 2
    assert timers_at_close == [0]
    assert locks == (["locked"] if way == "Lock this PC" else [])
