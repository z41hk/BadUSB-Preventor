"""Hear when Windows is locked, unlocked or wakes up.

Windows tells only windows about this, so a hidden one is made on its own thread. It
has nothing to do with tkinter and is never shown.
"""
import ctypes
import sys
import threading

WM_WTSSESSION_CHANGE, WM_POWERBROADCAST, WM_CLOSE, WM_DESTROY = 0x02B1, 0x0218, 0x0010, 0x0002
SESSION_MESSAGES = {
    1: "connected",   # WTS_CONSOLE_CONNECT: back from another user account
    7: "locked",      # WTS_SESSION_LOCK
    8: "unlocked",    # WTS_SESSION_UNLOCK
}
POWER_MESSAGES = {7: "resumed", 18: "resumed"}  # awake again, with or without a user
CLASS_NAME = "BadUSBGuardSession"
RETRIES, RETRY_SECONDS = 30, 2


def meaning(message, wparam):
    """Turn a window message into one of our words, or None."""
    if message == WM_WTSSESSION_CHANGE:
        return SESSION_MESSAGES.get(wparam)
    if message == WM_POWERBROADCAST:
        return POWER_MESSAGES.get(wparam)
    return None


def pc_is_locked():
    """Ask Windows directly, in case a message was missed. None means it did not say."""
    if sys.platform != "win32":
        return None
    wtsapi32 = ctypes.WinDLL("wtsapi32")
    answer, size = ctypes.c_void_p(), ctypes.c_uint32()
    this_session, extended_info = ctypes.c_uint32(0xFFFFFFFF), 25
    if not wtsapi32.WTSQuerySessionInformationW(None, this_session, extended_info,
                                                ctypes.byref(answer), ctypes.byref(size)):
        return None
    try:
        # WTSINFOEXW: level, 4 unused bytes, session id, state, then the lock flag
        if size.value < 20:
            return None
        flag = ctypes.cast(answer, ctypes.POINTER(ctypes.c_int32))[4]
        return {0: True, 1: False}.get(flag)
    finally:
        wtsapi32.WTSFreeMemory(answer)


class SessionWatcher:
    """Calls on_change(word) on its own thread. works is True once Windows agreed."""

    def __init__(self, on_change):
        self.on_change = on_change
        self.works = False
        self.window = None
        self.made = threading.Event()
        self.closing = threading.Event()
        self.thread = threading.Thread(target=self.run, name="session", daemon=True)

    def start(self):
        if sys.platform == "win32":
            self.thread.start()

    def stop(self):
        self.closing.set()
        if self.window:
            ctypes.WinDLL("user32").PostMessageW(ctypes.c_void_p(self.window), WM_CLOSE, 0, 0)

    @staticmethod
    def is_locked():
        return pc_is_locked()

    def handle(self, message, wparam):
        word = meaning(message, wparam)
        if word:
            self.on_change(word)

    def run(self):
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32")
        procedure_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                            wintypes.WPARAM, wintypes.LPARAM)
        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                          wintypes.LPARAM]
        user32.DefWindowProcW.restype = ctypes.c_ssize_t

        def procedure(window, message, wparam, lparam):
            try:
                self.handle(message, wparam)
                if message == WM_CLOSE:
                    user32.DestroyWindow(wintypes.HWND(window))
                    return 0
                if message == WM_DESTROY:
                    user32.PostQuitMessage(0)
                    return 0
            except Exception:  # an error must not travel into Windows
                pass
            return user32.DefWindowProcW(window, message, wparam, lparam)

        class WindowClass(ctypes.Structure):
            _fields_ = [("style", wintypes.UINT), ("procedure", procedure_type),
                        ("class_extra", ctypes.c_int), ("window_extra", ctypes.c_int),
                        ("instance", wintypes.HINSTANCE), ("icon", wintypes.HANDLE),
                        ("cursor", wintypes.HANDLE), ("background", wintypes.HANDLE),
                        ("menu", wintypes.LPCWSTR), ("name", wintypes.LPCWSTR)]

        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        instance = kernel32.GetModuleHandleW(None)
        kept = procedure_type(procedure)  # Windows needs it to stay in memory
        window_class = WindowClass(procedure=kept, instance=instance, name=CLASS_NAME)
        user32.RegisterClassW(ctypes.byref(window_class))
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.CreateWindowExW.argtypes = [
            wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
            wintypes.HINSTANCE, wintypes.LPVOID]
        # A normal hidden window. "Message-only" windows do not hear about sleep.
        self.window = user32.CreateWindowExW(0, CLASS_NAME, CLASS_NAME, 0, 0, 0, 0, 0,
                                             None, None, instance, None)
        if self.window:
            self.register()
        self.made.set()
        message = wintypes.MSG()
        while self.window and user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.DispatchMessageW(ctypes.byref(message))

    def register(self):
        """Right after signing in, Windows may not be ready yet, so try for a minute."""
        wtsapi32 = ctypes.WinDLL("wtsapi32")
        window = ctypes.c_void_p(self.window)

        def attempt():
            self.works = bool(wtsapi32.WTSRegisterSessionNotification(window, 0))
            return self.works

        def keep_trying():
            for _ in range(RETRIES):
                if self.closing.wait(RETRY_SECONDS) or attempt():
                    return

        if not attempt():
            threading.Thread(target=keep_trying, name="session-retry", daemon=True).start()
