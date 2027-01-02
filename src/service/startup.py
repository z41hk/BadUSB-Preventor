"""Start with Windows, using the Run key of the current user. Needs no admin rights."""
import subprocess
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "BadUSBGuard"


def start_command():
    """What Windows should run at sign-in. The app then starts in the tray."""
    if getattr(sys, "frozen", False):
        parts = [sys.executable]
    else:
        python = Path(sys.executable)
        windowed = python.with_name("pythonw.exe")  # Python without a console window
        script = Path(__file__).resolve().parents[2] / "badusb_guard_app.py"
        parts = [str(windowed if windowed.exists() else python), str(script)]
    return subprocess.list2cmdline([*parts, "--minimized"])


def registry():
    """The Windows registry module, or None on other systems."""
    try:
        import winreg
    except ImportError:
        return None
    return winreg


def read_command(winreg):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, NAME)[0]
    except FileNotFoundError:
        return None


def is_enabled(winreg=None):
    winreg = winreg or registry()
    try:
        return winreg is not None and read_command(winreg) is not None
    except OSError:
        return False


def set_enabled(enabled, winreg=None):
    """Raises OSError with a friendly text if Windows refuses."""
    winreg = winreg or registry()
    if winreg is None:
        raise OSError("Starting with Windows only works on Windows.")
    if enabled:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, start_command())
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, NAME)
    except FileNotFoundError:
        pass  # it was off already


def repair(winreg=None):
    """If the exe was moved, point the existing entry to its new place."""
    winreg = winreg or registry()
    try:
        if winreg and read_command(winreg) not in (None, start_command()):
            set_enabled(True, winreg)
    except OSError:
        pass
