"""Make the title bar of a window light or dark. Windows draws it, not tkinter."""
import sys

DARK_MODE, DARK_MODE_OLD = 20, 19  # DWMWA_USE_IMMERSIVE_DARK_MODE, and before Windows 10 2004
REDRAW_FRAME = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020  # same place, size, order and focus
WM_NCACTIVATE = 0x0086


def set_dark(handle, dark, windll=None):
    """True if Windows accepted it. Older versions cannot do it, and that is fine."""
    import ctypes

    try:
        windll = windll or ctypes.windll
        window, value = ctypes.c_void_p(handle), ctypes.c_int(dark)
        for attribute in (DARK_MODE, DARK_MODE_OLD):
            if windll.dwmapi.DwmSetWindowAttribute(
                    window, attribute, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                break
        else:
            return False
        # Windows 10 only draws the new colour when the title bar changes in some way.
        user32 = windll.user32
        user32.SetWindowPos(window, None, 0, 0, 0, 0, REDRAW_FRAME)
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        in_front = user32.GetForegroundWindow() == handle
        for active in (not in_front, in_front):
            user32.SendMessageW(window, WM_NCACTIVATE, ctypes.c_void_p(active), None)
        return True
    except (AttributeError, OSError, ctypes.ArgumentError):
        return False


def match(window, dark):
    """Colour the title bar of a tkinter window. Only for the look, so it never raises."""
    if sys.platform != "win32":
        return False
    try:
        window.update_idletasks()  # the title bar exists only after this
        return set_dark(int(window.wm_frame(), 16), dark)
    except Exception:  # a warning must appear whatever Windows thinks of its title bar
        return False
