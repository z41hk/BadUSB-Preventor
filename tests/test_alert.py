import tkinter as tk

import pytest

from src import alert
from src.classifier import Verdict


@pytest.fixture
def needs_screen():
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no screen to open a window on")


def find_button(widget, text):
    for child in widget.winfo_children():
        if isinstance(child, tk.Button) and child["text"] == text:
            return child
        found = find_button(child, text)
        if found:
            return found
    return None


@pytest.mark.parametrize("way", ["Ignore", "Lock this PC", "X"])
def test_closing_the_popup_leaves_no_timer_behind(needs_screen, monkeypatch, way):
    """A timer that outlives the window prints 'invalid command name'."""
    locks, ticks, timers_at_close = [], [], []
    monkeypatch.setattr(alert, "lock_workstation", lambda: locks.append(1))
    real_destroy = tk.Tk.destroy

    def destroy(root):
        timers_at_close.append(root.tk.call("after", "info"))
        real_destroy(root)

    monkeypatch.setattr(tk.Tk, "destroy", destroy)

    def close(root):
        if way == "X":
            root.tk.call(root.protocol("WM_DELETE_WINDOW"))
        else:
            find_button(root, way).invoke()

    def tick():
        ticks.append(1)
        if len(ticks) == 2:  # the timer has restarted itself at least once
            root = tk._default_root
            root.after_idle(close, root)

    alert.show_popup(Verdict("AUTOMATED", 1.0, "test", []), tick)

    assert len(ticks) == 2
    assert [len(timers) for timers in timers_at_close] == [0]
    assert len(locks) == (1 if way == "Lock this PC" else 0)
