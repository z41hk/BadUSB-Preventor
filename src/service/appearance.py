"""Light or dark? Combines the choice in Settings with what Windows uses."""
from src.service.startup import registry

KEY = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
APPS, TASKBAR = "AppsUseLightTheme", "SystemUsesLightTheme"

CHOICES = {"light": "Light", "dark": "Dark", "system": "Use Windows setting"}


def uses_light(name, winreg=None):
    """True or False as Windows says, or None if Windows does not say."""
    winreg = winreg or registry()
    if winreg is None:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            value = winreg.QueryValueEx(key, name)[0]
    except OSError:  # an older Windows does not have this value
        return None
    return value != 0 if isinstance(value, int) else None


def theme_for(choice, winreg=None):
    """"light" or "dark" for the window."""
    if choice in ("light", "dark"):
        return choice
    return "dark" if uses_light(APPS, winreg) is False else "light"


def taskbar_theme(winreg=None):
    """"light" or "dark" for the tray icon. Without a setting, Windows 10 has a dark taskbar."""
    return "light" if uses_light(TASKBAR, winreg) else "dark"
