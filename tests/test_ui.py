"""The window code. The first tests use fakes, the last ones a real window if there is one."""
import queue
import sys
import tkinter as tk
import types

import pytest

import src.ui.app as app_module
from src.classifier import Classifier, Verdict
from src.service.guard import Guard, Status
from src.service.schedule import Schedule
from src.service.settings import Settings, SettingsStore
from src.service.typing_tests import TESTS, not_finished
from src.ui import icons, theme, warning
from src.ui.app import App
from src.ui.palette import DARK, LIGHT
from src.ui.theme import STATE_LOOK, Repeater
from src.ui.tray import Tray
from src.version import REPO_URL
from tests.test_guard import FakeSession, FakeWatcher, World

BOT = Verdict("AUTOMATED", 0.99, "keys released too quickly", [])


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
    assert [messages.get()[0] for _ in range(5)] == [
        "open", "unblock", "toggle", "pause", "quit"]


def test_tray_follows_the_status(pystray):
    tray = Tray(queue.SimpleQueue())
    _, unblock, start_stop, pause, *_ = tray.icon.menu
    tray.show(Status("on", "Protected", ""))
    assert start_stop.text(None) == "Stop protection" and pause.enabled(None)
    assert "Protected" in tray.icon.title
    tray.show(Status("schedule", "Paused by schedule", ""))
    assert start_stop.text(None) == "Start protection" and not pause.enabled(None)
    assert not unblock.enabled(None)
    tray.show(Status("blocked", "Keyboard blocked", ""))
    assert unblock.enabled(None) and not start_stop.enabled(None) and not pause.enabled(None)
    tray.notify("title", "text")
    assert tray.icon.notes == [("title", "text")]


def test_a_tray_that_refuses_a_message_does_no_harm(pystray):
    tray = Tray(queue.SimpleQueue())
    tray.icon.notify = lambda *_: 1 / 0
    tray.notify("title", "text")


def test_tray_shield_is_drawn_for_the_taskbar(pystray):
    tray = Tray(queue.SimpleQueue(), "dark")
    tray.show(Status("on", "Protected", ""))
    on_dark = tray.icon.icon
    tray.match_taskbar("light")
    on_light = tray.icon.icon
    assert on_dark.tobytes() != on_light.tobytes()
    edge = (32, 3)  # just below the top of the shield
    assert on_dark.getpixel(edge)[:3] == (255, 255, 255) != on_light.getpixel(edge)[:3]
    tray.match_taskbar("light")
    assert tray.icon.icon is on_light  # no needless drawing


def test_every_state_has_a_different_looking_shield():
    assert set(STATE_LOOK) == {"on", "blocked", "starting", "interrupted", "off",
                               "problem", "schedule", "paused"}
    pictures = {state: icons.shield(32, LIGHT[token], symbol).tobytes()
                for state, (token, symbol) in STATE_LOOK.items()}
    assert len({pictures[s] for s in ("on", "blocked", "starting", "off",
                                               "schedule")}) == 5


class Anything:
    """Accepts every call, like a widget that is never shown."""
    def __init__(self, *args, **options): self.options = dict(options)
    def __getattr__(self, name): return lambda *args, **options: None
    def __setitem__(self, name, value): self.options[name] = value


class FakeButton(Anything):
    shown = False

    def __init__(self, _parent, text, command, *_args):
        super().__init__(text=text)
        self.click = command

    def pack(self, **_options): self.shown = True
    def pack_forget(self): self.shown = False


@pytest.fixture
def popup(monkeypatch, tmp_path):
    """A warning window made of fakes, on a real guard with a fake keyboard."""
    monkeypatch.setattr(warning, "theme", types.SimpleNamespace(
        SURFACE="", DANGER="", DANGER_TEXT="", ON_COLOUR="", MUTED="", name="dark",
        button=FakeButton, label=Anything, frame=Anything, alarm=lambda *_: None,
        paint=lambda widget, **_tokens: widget))
    monkeypatch.setattr(warning, "tk", types.SimpleNamespace(Toplevel=Anything))
    locks = []
    monkeypatch.setattr(warning, "lock_workstation", lambda: locks.append(1) or True)

    def open_popup(**settings):
        world = World(tmp_path, **settings)
        world.guard.handle(BOT)
        (activity,) = world.events("alert")
        closed = []
        window = warning.WarningWindow(None, activity, world.guard, lambda: closed.append(1),
                                       lambda: closed.append("lock failed"))
        window.world, window.closed, window.locks = world, closed, locks
        return window
    return open_popup


@pytest.mark.parametrize("way", ["ignore", "x", "escape", "lock"])
def test_after_every_way_to_close_the_next_detection_warns_again(popup, way):
    window = popup(block_keyboard=False)
    # The X button and Escape are both connected to dismiss().
    close = {"ignore": window.ignore_button.click, "lock": window.lock_button.click,
             "x": window.dismiss, "escape": window.dismiss}[way]
    close()
    assert window.closed == [1] and len(window.locks) == (way == "lock")
    window.world.later(seconds=3)
    window.world.guard.handle(BOT)
    assert len(window.world.events("alert")) == 1


def test_a_tkinter_error_while_closing_still_resets_the_state(popup):
    window = popup(block_keyboard=False)

    def broken():
        raise tk.TclError("gone")

    window.window.destroy = broken
    with pytest.raises(tk.TclError):
        window.dismiss()
    assert window.closed == [1] and not window.world.guard.alerts.popup_open


def test_while_blocked_only_lock_is_offered_and_x_does_not_close(popup):
    window = popup(block_keyboard=True, response="popup")
    assert window.lock_button.shown and not window.ignore_button.shown
    window.dismiss()
    assert window.closed == [] and window.world.state == "blocked"
    assert "Lock this PC" in window.hint.options["text"]
    window.lock_button.click()
    assert window.locks == [1] and window.closed == []  # it closes after the unlock


def test_ignore_needs_a_second_click_while_blocked(popup):
    window = popup(block_keyboard=True, allow_ignore=True)
    window.ignore_button.click()
    assert window.world.state == "blocked"
    window.ignore_button.click()
    assert window.world.state == "on"


@pytest.mark.parametrize("response, lock", [("popup", False), ("popup_lock", True)])
def test_lock_button_follows_the_setting_without_a_block(popup, response, lock):
    window = popup(block_keyboard=False, response=response)
    assert window.lock_button.shown is lock and window.ignore_button.shown


def test_popup_gets_a_lock_button_when_a_block_starts_behind_it(popup):
    window = popup(block_keyboard=False, response="popup")
    window.world.guard.update(block_keyboard=True)
    window.world.guard.handle(BOT)
    window.refresh()
    assert window.lock_button.shown and not window.ignore_button.shown


# --- with a real window, skipped on GitHub ------------------------------------------------

class FakeTray:
    def __init__(self, _messages, _taskbar):
        self.notes = []

    def works(self): return True
    def show(self, status): pass
    def match_taskbar(self, taskbar): self.taskbar = taskbar
    def notify(self, *note): self.notes.append(note)
    def stop(self): pass


class FakeInstance:
    def should_show(self): return False
    def close(self): pass


@pytest.fixture
def app(real_window, tmp_path):
    FakeWatcher.works, FakeWatcher.made = True, []
    store = SettingsStore(tmp_path / "data", tmp_path)
    store.save(Settings(schedule=Schedule("off"), block_keyboard=False))
    guard = Guard(store, Classifier.load(), FakeWatcher, make_session=FakeSession)
    return App(real_window, guard, FakeInstance(), FakeTray)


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
    assert app.warning is None and not app.guard.alerts.popup_open
    app.quit()
    assert timers == []


def test_block_popup_dashboard_and_unlock(app):
    app.guard.update(block_keyboard=True)
    app.guard.start()
    for _ in range(3):
        app.guard.handle(BOT)
        app.poll()
        app.root.update()
        assert app.warning.window.winfo_exists()
        assert app.pages["Dashboard"].main_button["text"] == "Lock this PC"
        app.warning.dismiss()
        assert app.warning is not None
        app.guard.on_session("locked")
        app.guard.on_session("unlocked")
        app.poll()
        assert app.warning is None
        assert app.pages["Dashboard"].main_button["text"] == "Stop protection"


def test_a_popup_that_cannot_be_shown_is_told_in_other_ways(app, monkeypatch):
    def broken(*_):
        raise RuntimeError("no popup")

    monkeypatch.setattr(app_module, "WarningWindow", broken)
    app.guard.start()
    app.guard.handle(BOT)
    app.poll()
    assert "could not be" in app.notice_text["text"] and len(app.tray.notes) == 1
    monkeypatch.undo()
    app.guard.handle(BOT)
    app.poll()
    assert app.warning is not None


def test_demo_button_and_quit_while_blocked(app):
    page = app.pages["Test"]
    page.demo()
    assert "needs protection" in app.notice_text["text"]
    app.guard.start()
    page.demo()
    app.poll()
    assert app.guard.gate.is_closed() and app.warning is not None
    gate = app.guard.gate
    app.quit()
    assert not gate.is_closed()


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


def test_switching_the_theme_changes_every_widget_and_keeps_the_page(app, monkeypatch):
    app.guard.update(block_keyboard=True)
    app.guard.start()
    app.guard.handle(BOT)
    app.poll()
    app.open_page("Settings")
    page = app.pages["Settings"]
    for name, colours, other in (("dark", DARK, LIGHT), ("light", LIGHT, DARK)):
        page.theme.set(name)
        page.theme_chosen()
        assert app.guard.settings.theme == theme.name == name
        only_other = set(other.values()) - set(colours.values())
        for widget in theme.everything_in(app.root):  # also the open warning
            for option in widget.keys():
                assert str(widget[option]) not in only_other, (widget, option)
    assert app.page is page and app.warning is not None
    # "Use Windows setting" follows a change while the app is open
    page.theme.set("system")
    page.theme_chosen()
    windows = ["dark"]
    monkeypatch.setattr(app_module.appearance, "theme_for", lambda _choice: windows[0])
    for _ in range(20):
        app.poll()
    assert theme.name == "dark"


def test_a_fake_keyboard_cannot_reach_what_weakens_the_protection(app):
    allowed = {"Dashboard", "Schedule", "Test", "History", "Settings", "About", "Export",
               "Export report", "Run now", "Dismiss", "Light", "Dark", "Use Windows setting",
               "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun", REPO_URL}
    for widget in theme.everything_in(app.root):
        if "text" in widget.keys():
            focus = str(widget["takefocus"]) if "takefocus" in widget.keys() else "0"
            if widget.winfo_class() in ("Label", "Frame") and focus != "1":
                continue
            if focus != "0":
                assert widget["text"].strip() in allowed, widget["text"]
    block_time = [w for w in theme.everything_in(app.pages["Settings"])
                  if w.winfo_class() == "TCombobox"]
    assert [str(w["takefocus"]) for w in block_time] == ["0"]


def test_a_warning_takes_the_mouse_back_from_an_open_question(app):
    seen = []

    def detection():
        app.guard.handle(BOT)
        app.poll()
        seen.append((app.warning is not None, app.root.grab_current()))
        app.quit()  # also ends the question

    app.guard.start()
    app.root.after(200, detection)
    assert app.ask("Clear history", "Sure?", "Delete all") is False
    assert seen == [(True, None)]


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
