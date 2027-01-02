"""The window code. The first tests use fakes, the last ones a real window if there is one."""
import queue
import sys
import tkinter as tk
import types
from datetime import datetime

import pytest

import src.ui.app as app_module
from src.classifier import Classifier, Verdict
from src.service.guard import Activity, Guard, Status
from src.service.schedule import Schedule
from src.service.settings import Settings, SettingsStore
from src.service.typing_tests import TESTS, not_finished
from src.ui import icons, warning
from src.ui.app import App
from src.ui.theme import STATE_LOOK, Repeater
from src.ui.tray import Tray
from tests.test_guard import FakeWatcher

BOT = Verdict("AUTOMATED", 0.99, "keys released too quickly", [])
ACTIVITY = Activity(datetime(2027, 1, 4, 12), "AUTOMATED", 0.99, "keys released too quickly", True)


class FakeWidget:
    def __init__(self):
        self.timers, self.count = {}, 0

    def after(self, _milliseconds, function):
        self.count += 1
        self.timers[self.count] = function
        return self.count

    def after_cancel(self, timer):
        del self.timers[timer]

    def fire(self):
        timer = next(iter(self.timers))
        self.timers.pop(timer)()


def test_repeater_leaves_no_timer_behind():
    widget, calls = FakeWidget(), []
    repeater = Repeater(widget, 100, lambda: calls.append(1))
    widget.fire()
    widget.fire()
    assert len(calls) == 2 and len(widget.timers) == 1
    repeater.stop()
    repeater.stop()
    assert widget.timers == {}


def test_repeater_can_be_stopped_from_its_own_function():
    widget = FakeWidget()
    repeater = Repeater(widget, 100, lambda: repeater.stop())
    widget.fire()
    assert widget.timers == {}


def test_repeater_goes_on_after_an_error():
    widget = FakeWidget()
    Repeater(widget, 100, lambda: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        widget.fire()
    assert len(widget.timers) == 1


@pytest.fixture
def pystray(monkeypatch):
    """A stand-in for the pystray module, which needs a real desktop."""
    class Icon:
        def __init__(self, name, icon, title, menu):
            self.icon, self.title, self.menu = icon, title, menu
            self.visible, self.notes = True, []

        def run_detached(self): pass
        def update_menu(self): pass
        def stop(self): self.visible = False
        def notify(self, text, title): self.notes.append((title, text))

    def item(text, action, default=False, enabled=True):
        return types.SimpleNamespace(text=text, action=action, enabled=enabled)

    module = types.SimpleNamespace(Icon=Icon, MenuItem=item,
                                   Menu=types.SimpleNamespace(SEPARATOR=None))
    monkeypatch.setitem(sys.modules, "pystray", module)
    return module


def test_tray_menu_only_sends_words(pystray):
    messages = queue.SimpleQueue()
    tray = Tray(messages)
    for item in tray.icon.menu:
        if item:
            item.action(tray.icon, item)
    assert [messages.get()[0] for _ in range(4)] == ["open", "toggle", "pause", "quit"]


def test_tray_follows_the_status(pystray):
    tray = Tray(queue.SimpleQueue())
    _, start_stop, pause, *_ = tray.icon.menu
    tray.show(Status("on", "Protected", ""))
    assert start_stop.text(None) == "Stop protection" and pause.enabled(None)
    assert "Protected" in tray.icon.title
    tray.show(Status("schedule", "Paused by schedule", ""))
    assert start_stop.text(None) == "Start protection" and not pause.enabled(None)
    tray.notify("title", "text")
    assert tray.icon.notes == [("title", "text")]


def test_a_tray_that_refuses_a_message_does_no_harm(pystray):
    tray = Tray(queue.SimpleQueue())
    tray.icon.notify = lambda *_: 1 / 0
    tray.notify("title", "text")


def test_every_state_has_a_different_looking_shield():
    assert set(STATE_LOOK) == {"on", "starting", "off", "problem", "schedule", "paused"}
    pictures = {state: icons.shield(32, *look).tobytes() for state, look in STATE_LOOK.items()}
    assert len({pictures[s] for s in ("on", "starting", "off", "schedule")}) == 4


@pytest.mark.parametrize("response, buttons", [
    ("popup", ["Close"]), ("popup_lock", ["Lock this PC", "Ignore"]), ("lock", ["Close"])])
def test_warning_buttons(monkeypatch, response, buttons):
    made, closed, locks = {}, [], []

    class Anything:
        """Accepts every call, like a widget that is never shown."""
        def __init__(self, *args, **options): pass
        def __getattr__(self, name): return lambda *args, **options: None

    def button(_parent, text, command, *_args):
        made[text] = command
        return Anything()

    fake_theme = types.SimpleNamespace(CARD="", RED="", MUTED="", button=button,
                                       label=Anything, shield=lambda *_: None)
    monkeypatch.setattr(warning, "theme", fake_theme)
    monkeypatch.setattr(warning, "tk", types.SimpleNamespace(
        Toplevel=Anything, Frame=Anything, Label=Anything))
    monkeypatch.setattr(warning, "lock_workstation", lambda: locks.append(1))
    warning.WarningWindow(None, ACTIVITY, response, lambda: closed.append(1),
                          lambda: closed.append("lock failed"))
    assert list(made) == buttons
    made[buttons[0]]()
    assert closed == (["lock failed", 1] if response == "popup_lock" else [1])
    assert len(locks) == (response == "popup_lock")


# --- with a real window, skipped on GitHub ------------------------------------------------

class FakeTray:
    def __init__(self, _messages):
        self.notes = []

    def works(self): return True
    def show(self, status): pass
    def notify(self, *note): self.notes.append(note)
    def stop(self): pass


class FakeInstance:
    def should_show(self): return False
    def close(self): pass


@pytest.fixture
def app(real_window, tmp_path):
    FakeWatcher.works, FakeWatcher.made = True, []
    store = SettingsStore(tmp_path / "data", tmp_path)
    store.save(Settings(schedule=Schedule("off")))
    return App(real_window, Guard(store, Classifier.load(), FakeWatcher), FakeInstance(), FakeTray)


def test_every_page_opens_and_start_stop_works(app):
    for title in app.pages:
        app.open_page(title)
        app.root.update()
    app.messages.put(("toggle", None))
    app.poll()
    assert app.guard.status().state == "on"
    app.pages["Dashboard"].toggle()
    assert app.guard.status().state == "off"


def test_a_detection_opens_one_warning_and_quit_leaves_no_timer(app, monkeypatch):
    app.guard.start()
    app.guard.handle(BOT)
    app.guard.handle(BOT)
    app.poll()
    assert len(app.pages["Dashboard"].feed.get_children()) == 2
    assert len(app.tray.notes) == 1
    app.root.update()
    timers, destroy = [], app.root.destroy
    monkeypatch.setattr(app.root, "destroy", lambda: (
        timers.extend(app.root.tk.splitlist(app.root.tk.call("after", "info"))), destroy()))
    app.warning.close()
    assert app.warning is None and not app.guard.warning_open
    app.quit()
    assert timers == []


def test_schedule_page_refuses_bad_times_and_saves_good_ones(app):
    page = app.pages["Schedule"]
    page.mode.set("windows")
    page.mode_chosen()
    page.start.set("25:00")
    page.add_window()
    assert "24-hour" in page.error["text"] and page.schedule.windows == []
    page.start.set("22:00")
    page.end.set("6:00")
    page.add_window()
    (window,) = page.schedule.windows
    assert window.end == "06:00"
    page.remove_window(window)
    assert page.schedule.windows == []


def test_test_page_shows_results_and_cancels_when_left(app):
    page = app.pages["Test"]
    app.open_page("Test")
    page.start(list(TESTS))
    assert page.run is not None
    app.open_page("Dashboard")
    assert page.run is None and page.waiting == []
    page.done(not_finished(TESTS[0], "why"))
    assert page.rows["fast"][1]["text"] == "NOT FINISHED"


def test_history_page_filters_and_clears(app, monkeypatch):
    app.guard.handle(BOT)
    page = app.pages["History"]
    app.open_page("History")
    assert len(page.tree.get_children()) == 1
    page.search.set("something else")
    page.load()
    assert page.shown_items == []
    monkeypatch.setattr(app, "ask", lambda *_: False)
    page.clear()
    assert len(app.guard.read_history()[0]) == 1
    monkeypatch.setattr(app, "ask", lambda *_: True)
    page.clear()
    assert app.guard.read_history() == ([], 0)


def test_closing_hides_or_quits(app):
    app.close_window()
    assert app.root.state() == "withdrawn" and len(app.tray.notes) == 1
    app.show_window()
    app.guard.update(close_to_tray=False)
    app.close_window()
    with pytest.raises(tk.TclError):
        app.root.state()


def test_an_error_becomes_a_message(app):
    app.unexpected(ValueError, ValueError("x"), None)
    assert "ValueError" in app.notice_text["text"]


def test_a_broken_start_shows_a_message_instead_of_a_traceback(monkeypatch):
    shown = []
    monkeypatch.setattr(app_module, "show_error", shown.append)
    monkeypatch.setattr(app_module, "SingleInstance",
                        lambda: types.SimpleNamespace(is_first=True))
    monkeypatch.setattr(app_module, "sharp_on_high_resolution", lambda: None)

    def no_tk():
        raise tk.TclError("no display")

    monkeypatch.setattr(app_module.tk, "Tk", no_tk)
    assert app_module.run() == 1
    assert "no display" in shown[0]


def test_a_second_start_asks_the_first_to_show(monkeypatch):
    asked = []
    monkeypatch.setattr(app_module, "SingleInstance", lambda: types.SimpleNamespace(
        is_first=False, ask_first_to_show=lambda: asked.append(1)))
    assert app_module.run() == 0
    assert asked == [1]
