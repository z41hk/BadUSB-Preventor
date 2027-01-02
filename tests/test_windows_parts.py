"""Keyboard thread, autostart, single instance and start file, with fakes for Windows."""
import os
import subprocess
import sys
import threading
import time

import pytest

import badusb_guard_app
from src.service import appearance, model_info, startup
from src.service.keyboard import KeyboardWatcher
from src.service.keyboard_hook import (
    DOWN, PROBE, UP, KeyDecision, KeyInfo, KeyInput, LastInput, WindowsHook, make_hook)
from src.service.lockdown import Gate
from src.service.session import SessionWatcher, meaning, pc_is_locked
from src.service.single_instance import ERROR_ALREADY_EXISTS, SingleInstance
from src.ui import title_bar
from src.version import VERSION


class FakeListener:
    can_block = True
    deaf = False

    def __init__(self, on_press, on_release, _gate=None):
        self.on_press, self.on_release = on_press, on_release
        self.alive = True

    def start(self): pass
    def wait(self): pass
    def is_alive(self): return self.alive
    def stop(self): self.alive = False
    def answers(self): return not self.deaf


def watch(make_listener):
    """Start a watcher and return it with its messages and a wait function."""
    messages, arrived = [], threading.Semaphore(0)

    def note(*message):
        messages.append(message)
        arrived.release()

    watcher = KeyboardWatcher(note, lambda can_block: note("ready"), lambda: note("interrupted"),
                              lambda text: note("failed", text), Gate(), make_listener)
    watcher.start()
    return watcher, messages, lambda: arrived.acquire(timeout=5)


def remember(listeners):
    def make(*arguments):
        listeners.append(FakeListener(*arguments))
        return listeners[-1]
    return make


def test_keys_are_thrown_away_and_only_times_are_passed_on():
    listeners = []
    watcher, messages, wait = watch(remember(listeners))
    assert wait()
    listeners[0].on_press("SECRET")
    listeners[0].on_release("SECRET")
    assert wait() and wait()
    watcher.stop()
    watcher.thread.join(5)
    assert [m[0] for m in messages] == ["ready", "press", "release"]
    assert all(isinstance(m[1], float) for m in messages[1:])
    assert not listeners[0].alive


def test_a_keyboard_that_cannot_start_is_reported():
    def broken(*arguments):
        raise RuntimeError("no hook")

    _, messages, wait = watch(broken)
    assert wait() and messages[0][0] == "failed"


def test_a_lost_hook_is_made_again():
    listeners = []
    watcher, messages, wait = watch(remember(listeners))
    assert wait()
    listeners[0].alive = False                 # the thread ended
    assert wait() and wait()
    listeners[1].deaf = True                   # Windows dropped it without a word
    watcher.check()
    assert wait() and wait()
    watcher.stop()
    assert [m[0] for m in messages] == ["ready", "interrupted"] * 2 + ["ready"]
    assert len(listeners) == 3 and not listeners[1].alive


def test_the_watchdog_does_not_ask_while_the_pc_is_locked():
    listeners = []
    watcher, messages, wait = watch(remember(listeners))
    assert wait()
    watcher.pc_locked, listeners[0].deaf = True, True
    watcher.check()
    watcher.thread.join(0.4)
    assert len(messages) == 1
    listeners[0].deaf = False
    watcher.pc_locked = False
    watcher.stop()


def test_if_the_test_key_never_works_the_hook_is_trusted(monkeypatch):
    monkeypatch.setattr(FakeListener, "deaf", True)
    listeners = []
    watcher, messages, wait = watch(remember(listeners))
    assert wait()
    watcher.check()
    assert wait() and wait()
    watcher.thread.join(0.5)
    watcher.stop()
    assert [m[0] for m in messages] == ["ready", "interrupted", "ready"]


def test_watchdog_asks_only_while_someone_uses_the_pc(monkeypatch):
    last = LastInput()
    monkeypatch.setattr(last, "tick", lambda: (1000, 2000))
    assert last.is_recent()
    last.probed()
    assert not last.is_recent()                # that was our own test key
    monkeypatch.setattr(last, "tick", lambda: (1000, 9000))
    last.after_probe = None
    assert not last.is_recent()


def test_the_hook_swallows_presses_only_while_the_gate_is_closed():
    heard, gate = [], Gate()
    hook = KeyDecision(lambda _k: heard.append("press"), lambda _k: heard.append("release"), gate)
    assert not hook.swallow(DOWN[0], 0)
    gate.close(60)
    assert hook.swallow(DOWN[0], 0) and hook.swallow(DOWN[1], 0)
    assert not hook.swallow(UP[0], 0)          # or Shift could stay pressed for ever
    assert heard == ["press"] * 3 + ["release"]
    assert gate.swallowed == 2
    gate.open()
    assert not hook.swallow(DOWN[0], 0)
    assert hook.swallow(DOWN[0], PROBE) and hook.probe_heard.is_set()
    assert len(heard) == 5                     # the test key is not typing


def test_sizes_of_the_windows_structures():
    import ctypes
    if ctypes.sizeof(ctypes.c_void_p) == 8:
        assert ctypes.sizeof(KeyInput) == 40 and KeyInput.mark.offset == 24
        assert KeyInfo.mark.offset == 16


def test_session_messages():
    assert meaning(0x02B1, 7) == "locked" and meaning(0x02B1, 8) == "unlocked"
    assert meaning(0x0218, 18) == "resumed" and meaning(0x0218, 4) is None
    assert meaning(0x0001, 7) is None


class FakeRegistry:
    HKEY_CURRENT_USER, REG_SZ, KEY_SET_VALUE = "HKCU", 1, 2

    def __init__(self):
        self.values = {}

    def OpenKey(self, root, path, *_):
        assert (root, path) == ("HKCU", startup.RUN_KEY)
        return self

    CreateKey = OpenKey
    def __enter__(self): return self
    def __exit__(self, *_): pass
    def SetValueEx(self, key, name, _zero, _kind, value): self.values[name] = value

    def QueryValueEx(self, key, name):
        if name not in self.values:
            raise FileNotFoundError
        return self.values[name], 1

    def DeleteValue(self, key, name):
        if name not in self.values:
            raise FileNotFoundError
        del self.values[name]


def test_start_with_windows(monkeypatch):
    registry = FakeRegistry()
    assert not startup.is_enabled(registry)
    startup.set_enabled(True, registry)
    assert startup.is_enabled(registry)
    assert registry.values["BadUSBGuard"].endswith("--minimized")
    startup.set_enabled(False, registry)
    startup.set_enabled(False, registry)  # switching off twice is fine
    assert registry.values == {}


def test_a_moved_exe_repairs_its_own_entry_only_when_enabled(monkeypatch):
    registry = FakeRegistry()
    startup.repair(registry)
    assert registry.values == {}
    registry.values["BadUSBGuard"] = "old place"
    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys.executable", r"C:\My Tools\badusb-guard.exe")
    startup.repair(registry)
    assert registry.values["BadUSBGuard"] == r'"C:\My Tools\badusb-guard.exe" --minimized'


class FakeKernel:
    def __init__(self):
        self.exists, self.signalled, self.last_error = False, False, 0

    def CreateEventW(self, *_):
        self.last_error = ERROR_ALREADY_EXISTS if self.exists else 0
        self.exists = True
        return 7

    def SetEvent(self, _handle): self.signalled = True
    def CloseHandle(self, _handle): pass

    def WaitForSingleObject(self, _handle, _milliseconds):
        was, self.signalled = self.signalled, False
        return 0 if was else 258


def test_a_second_start_shows_the_first_window():
    kernel = FakeKernel()
    first, second = SingleInstance(kernel), SingleInstance(kernel)
    assert first.is_first and not second.is_first
    assert not first.should_show()
    second.ask_first_to_show()
    assert first.should_show() and not first.should_show()


def test_start_file_passes_the_old_options_on(monkeypatch):
    calls = []
    monkeypatch.setattr("src.monitor.main", lambda args: calls.append(args) or 0)
    assert badusb_guard_app.main(["--cli"]) == 0
    assert badusb_guard_app.main(["--simulate", "--seed", "1"]) == 0
    assert badusb_guard_app.main(["--cli", "--config", "x.json"]) == 0
    assert calls == [[], ["--simulate", "--seed", "1"], ["--config", "x.json"]]


def test_version(capsys):
    assert badusb_guard_app.main(["--version"]) == 0
    assert capsys.readouterr().out == f"BadUSB Guard {VERSION}\n"


def test_model_facts_come_from_the_report(tmp_path):
    scores = model_info.tree_scores()
    assert 0.9 < scores["accuracy"] < 1 and 0 < scores["false alarms"] < 0.1
    (tmp_path / "report.txt").write_text("something else")
    lines, features = model_info.describe(tmp_path / "report.txt")
    assert "could not be read" in lines[1] and len(features) == 8


# --- the real Windows parts, run by GitHub Actions ------------------------------------------

on_windows = pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")
on_github_windows = pytest.mark.skipif(
    sys.platform != "win32" or not os.environ.get("GITHUB_ACTIONS"),
    reason="changes the registry or presses keys, so only on GitHub's Windows machine")


@on_windows
def test_real_single_instance(monkeypatch):
    monkeypatch.setattr("src.service.single_instance.NAME", "Local\\BadUSBGuard.Test")
    first, second = SingleInstance(), SingleInstance()
    assert first.is_first and not second.is_first
    second.ask_first_to_show()
    assert first.should_show() and not first.should_show()
    first.close()
    second.close()


@on_windows
def test_real_theme_settings_can_be_read():
    assert appearance.uses_light(appearance.APPS) in (True, False, None)
    assert appearance.theme_for("system") in ("light", "dark")
    assert appearance.taskbar_theme() in ("light", "dark")


@on_github_windows
def test_real_title_bar_can_be_dark():
    import ctypes

    user32 = ctypes.WinDLL("user32")  # a hidden window, without tkinter
    user32.CreateWindowExW.restype = ctypes.c_void_p
    window = user32.CreateWindowExW(0, "Static", "test", 0x00CF0000, 0, 0, 200, 100,
                                    None, None, None, None)
    assert window
    assert title_bar.set_dark(window, True) and title_bar.set_dark(window, False)
    user32.DestroyWindow(ctypes.c_void_p(window))


@on_github_windows
def test_real_registry():
    startup.set_enabled(True)
    assert startup.is_enabled()
    startup.set_enabled(False)
    assert not startup.is_enabled()


def is_down(key):
    """Does Windows think this key is pressed? A blocked press never gets this far."""
    import ctypes
    time.sleep(0.1)
    return bool(ctypes.windll.user32.GetAsyncKeyState(key) & 0x8000)


F24 = 0x87  # a key that does nothing


def press_f24_and_look():
    import ctypes

    from src.service.keyboard_hook import load_user32

    def send(flags):
        event = KeyInput(type=1, key=F24, flags=flags)
        load_user32().SendInput(1, ctypes.byref(event), ctypes.sizeof(event))

    send(0)
    went_through = is_down(F24)
    send(2)
    return went_through


@on_github_windows
def test_real_hook_hears_blocks_and_answers():
    heard, gate = [], Gate()
    hook = WindowsHook(lambda _k: heard.append("press"), lambda _k: heard.append("release"), gate)
    hook.start()
    hook.wait()
    assert hook.answers() and heard == []
    assert press_f24_and_look() and heard == ["press", "release"]
    gate.close(60)
    assert not press_f24_and_look()
    assert len(heard) == 4 and gate.swallowed == 1
    gate.close(0.01)                            # the time limit works inside the hook
    time.sleep(0.05)
    assert press_f24_and_look()
    gate.close(60)
    hook.stop()                                 # no hook, no block
    hook.thread.join(5)
    assert press_f24_and_look()
    assert not hook.answers()


@on_github_windows
def test_killing_the_app_gives_the_keyboard_back():
    code = ("import time\nfrom src.service.keyboard_hook import WindowsHook\n"
            "from src.service.lockdown import Gate\ngate = Gate()\n"
            "hook = WindowsHook(lambda k: None, lambda k: None, gate)\nhook.start()\n"
            "hook.wait()\ngate.close(600)\nprint('blocking', flush=True)\ntime.sleep(60)\n")
    app = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    try:
        assert app.stdout.readline().strip() == "blocking"
        assert not press_f24_and_look()
    finally:
        app.kill()
        app.wait()
    assert press_f24_and_look()


@on_github_windows
def test_real_watcher_starts():
    watcher, messages, wait = watch(make_hook)
    assert wait() and messages == [("ready",)]
    press_f24_and_look()
    assert wait() and wait()
    watcher.stop()
    assert [m[0] for m in messages] == ["ready", "press", "release"]


@on_windows
def test_real_session_window():
    import ctypes

    words, arrived = [], threading.Semaphore(0)
    session = SessionWatcher(lambda word: (words.append(word), arrived.release()))
    session.start()
    assert session.made.wait(5) and session.window
    for number in (7, 8):  # only a copy of the message, the PC is not locked
        ctypes.windll.user32.PostMessageW(ctypes.c_void_p(session.window), 0x02B1, number, 0)
        assert arrived.acquire(timeout=5)
    assert words == ["locked", "unlocked"]
    assert session.works
    assert pc_is_locked() is not True
    session.stop()
    session.thread.join(5)
    assert not session.thread.is_alive()
