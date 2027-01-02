"""Keyboard thread, autostart, single instance and start file, with fakes for Windows."""
import os
import sys
import threading

import pytest

import badusb_guard_app
from src.service import model_info, startup
from src.service.keyboard import KeyboardWatcher, make_listener
from src.service.single_instance import ERROR_ALREADY_EXISTS, SingleInstance


class FakeListener:
    def __init__(self, on_press, on_release):
        self.on_press, self.on_release = on_press, on_release
        self.alive, self.ident = True, 1

    def start(self): pass
    def wait(self): pass
    def is_alive(self): return self.alive
    def stop(self): self.alive = False


@pytest.fixture(autouse=True)
def hook_is_fine(monkeypatch):
    monkeypatch.setattr("src.service.keyboard.hook_is_missing", lambda listener: False)


def watch(make_listener):
    """Start a watcher and return it with its messages and a wait function."""
    messages, arrived = [], threading.Semaphore(0)

    def note(*message):
        messages.append(message)
        arrived.release()

    watcher = KeyboardWatcher(lambda kind, t: note(kind, t), lambda: note("ready"),
                              lambda text: note("failed", text), make_listener)
    watcher.start()
    return watcher, messages, lambda: arrived.acquire(timeout=5)


def test_keys_are_thrown_away_and_only_times_are_passed_on():
    listeners = []

    def make(*callbacks):
        listeners.append(FakeListener(*callbacks))
        return listeners[0]

    watcher, messages, wait = watch(make)
    assert wait()
    listeners[0].on_press("SECRET")
    listeners[0].on_release("SECRET")
    assert wait() and wait()
    watcher.stop()
    watcher.thread.join(5)
    assert [m[0] for m in messages] == ["ready", "press", "release"]
    assert all(isinstance(m[1], float) for m in messages[1:])
    assert not listeners[0].alive


def test_a_keyboard_that_cannot_start_or_stops_is_reported():
    def broken(*callbacks):
        raise RuntimeError("no hook")

    _, messages, wait = watch(broken)
    assert wait() and messages[0][0] == "failed"

    def dead(*callbacks):
        listener = FakeListener(*callbacks)
        listener.alive = False
        return listener

    _, messages, wait = watch(dead)
    assert wait() and wait() and messages[-1][0] == "failed"


def test_a_refused_hook_is_reported(monkeypatch):
    monkeypatch.setattr("src.service.keyboard.hook_is_missing", lambda listener: True)
    _, messages, wait = watch(FakeListener)
    assert wait() and messages[0][0] == "failed"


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
    assert capsys.readouterr().out.startswith("BadUSB Guard 1.")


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


@on_github_windows
def test_real_registry():
    startup.set_enabled(True)
    assert startup.is_enabled()
    startup.set_enabled(False)
    assert not startup.is_enabled()


@on_github_windows
def test_real_keyboard_hook_hears_a_key(monkeypatch):
    monkeypatch.undo()  # use the real hook_is_missing
    from pynput.keyboard import Controller, Key

    watcher, messages, wait = watch(make_listener)
    assert wait() and messages == [("ready",)]
    Controller().tap(Key.f24)  # a key that does nothing
    assert wait() and wait()
    watcher.stop()
    assert [m[0] for m in messages] == ["ready", "press", "release"]
