"""Light or dark: what Windows says, the title bar and the switch. No window needed."""
import types

import pytest

from src.service import appearance
from src.service.appearance import APPS, TASKBAR, taskbar_theme, theme_for, uses_light
from src.ui import theme, title_bar
from src.ui.palette import BACKGROUND, DARK, LIGHT, SURFACE, TEXT


class FakeRegistry:
    HKEY_CURRENT_USER = "HKCU"

    def __init__(self, **values):
        self.values, self.opened = values, []

    def OpenKey(self, root, path):
        self.opened.append((root, path))
        return self

    def __enter__(self): return self
    def __exit__(self, *_): pass

    def QueryValueEx(self, _key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], 4


@pytest.mark.parametrize("value, expected", [
    (1, True), (0, False), ("odd", None), (None, None)])
def test_reading_the_windows_setting(value, expected):
    registry = FakeRegistry(AppsUseLightTheme=value)
    assert uses_light(APPS, registry) is expected
    assert registry.opened == [("HKCU", appearance.KEY)]


def test_a_missing_or_refused_setting_is_not_an_error(monkeypatch):
    registry = FakeRegistry()
    assert uses_light(APPS, registry) is None
    registry.OpenKey = lambda *_: (_ for _ in ()).throw(PermissionError("no"))
    assert uses_light(APPS, registry) is None
    monkeypatch.setattr(appearance, "registry", lambda: None)  # not Windows
    assert uses_light(APPS) is None and theme_for("system") == "light"


@pytest.mark.parametrize("choice, windows, expected", [
    ("light", 0, "light"), ("dark", 1, "dark"),
    ("system", 1, "light"), ("system", 0, "dark"), ("system", None, "light")])
def test_the_theme_follows_the_choice_and_then_windows(choice, windows, expected):
    values = {} if windows is None else {APPS: windows}
    assert theme_for(choice, FakeRegistry(**values)) == expected


def test_the_taskbar_has_its_own_setting():
    assert taskbar_theme(FakeRegistry(AppsUseLightTheme=1, SystemUsesLightTheme=0)) == "dark"
    assert taskbar_theme(FakeRegistry(AppsUseLightTheme=0, SystemUsesLightTheme=1)) == "light"
    assert taskbar_theme(FakeRegistry()) == "dark"
    assert TASKBAR == "SystemUsesLightTheme"


# --- title bar ------------------------------------------------------------------------------

class Function:
    """Like a Windows function: it can be called and can be told its result type."""
    def __init__(self, answer): self.answer, self.calls = answer, []

    def __call__(self, *args):
        self.calls.append(args)
        return self.answer(*args) if callable(self.answer) else self.answer


def fake_windows(accepted):
    return types.SimpleNamespace(
        dwmapi=types.SimpleNamespace(DwmSetWindowAttribute=Function(
            lambda _w, attribute, *_: 0 if attribute in accepted else -1)),
        user32=types.SimpleNamespace(SetWindowPos=Function(1), GetForegroundWindow=Function(5),
                                     SendMessageW=Function(1)))


@pytest.mark.parametrize("accepted, tried", [((20, 19), [20]), ((19,), [20, 19])])
def test_title_bar_uses_the_new_or_the_old_number(accepted, tried):
    windows = fake_windows(accepted)
    assert title_bar.set_dark(5, True, windows)
    assert [call[1] for call in windows.dwmapi.DwmSetWindowAttribute.calls] == tried
    last = windows.user32.SendMessageW.calls[-1]
    assert last[2].value == 1  # the window in front still looks active


def test_title_bar_of_an_old_windows_stays_as_it_is():
    windows = fake_windows(())
    assert not title_bar.set_dark(5, True, windows)
    assert windows.user32.SetWindowPos.calls == []
    assert not title_bar.set_dark(5, True, types.SimpleNamespace())  # no dwmapi at all


def test_a_title_bar_problem_never_reaches_the_warning(monkeypatch):
    monkeypatch.setattr("sys.platform", "win32")
    assert title_bar.match(types.SimpleNamespace(), True) is False


# --- the switch, with fake widgets ------------------------------------------------------------

class FakeWidget(dict):
    def __init__(self, *children):
        super().__init__(bg="", fg="")
        self.children = {str(i): child for i, child in enumerate(children)}
        self.changes = 0

    def __setitem__(self, name, value):
        self.changes += 1
        super().__setitem__(name, value)


def test_one_switch_changes_every_widget_and_no_more_than_needed(monkeypatch):
    monkeypatch.setattr(theme, "name", "light")
    monkeypatch.setattr(theme, "pictures", {})
    monkeypatch.setattr(theme, "style_ttk", lambda _root: None)
    words = theme.paint(FakeWidget(), bg=SURFACE, fg=TEXT)
    root = theme.paint(FakeWidget(FakeWidget(words)), bg=BACKGROUND)
    assert words == {"bg": LIGHT[SURFACE], "fg": LIGHT[TEXT]}
    told = []
    words.on_theme = lambda: told.append(theme.name)
    theme.use_theme(root, "dark")
    assert words == {"bg": DARK[SURFACE], "fg": DARK[TEXT]} and root["bg"] == DARK[BACKGROUND]
    assert told == ["dark"]
    before = words.changes
    theme.paint(words, fg=TEXT)
    assert words.changes == before
