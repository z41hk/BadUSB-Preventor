"""The desktop app's own Windows keyboard hook. It hears times and can block key presses.

Why not pynput here? Its callback also works out which key it was, it cannot be asked
whether the hook is still alive, and it hides a failed hook. This one does the least
possible work, which matters: Windows drops a hook that answers too slowly.

PRIVACY: the callback never reads the field that says which key it was.

SAFETY: a program like this cannot block Ctrl+Alt+Delete. Windows handles that key
combination itself, before any hook, and shows its own secure screen where this hook
does not work either. It is the guaranteed way out. Windows also removes the hook at
once when this process ends, even if it crashes or is killed.
"""
import ctypes
import sys
import threading
import time

WH_KEYBOARD_LL = 13
WM_QUIT = 0x0012
DOWN, UP = (0x0100, 0x0104), (0x0101, 0x0105)  # normal and with Alt held
PROBE = 0x42414455      # marks our own test key, "BADU"
UNUSED_KEY = 0xE8       # a key code no keyboard has and no program uses
ANSWER_SECONDS = 1.0


class KeyDecision:
    """The part of the callback that needs no Windows, so it can be tested anywhere."""

    def __init__(self, on_press, on_release, gate):
        self.on_press, self.on_release, self.gate = on_press, on_release, gate
        self.probe_heard = threading.Event()

    def swallow(self, message, mark):
        """Pass on the time. Returns True if Windows must not deliver this event.

        Releases are always delivered. A key that went down before the block, such
        as Shift, would otherwise stay pressed for every other program.
        """
        if mark == PROBE:
            self.probe_heard.set()
            return True
        if message in DOWN:
            self.on_press(None)
            if self.gate.is_closed():
                self.gate.swallowed += 1
                return True
        elif message in UP:
            self.on_release(None)
        return False


class WindowsHook(KeyDecision):
    """Same methods as a pynput listener: start, wait, is_alive and stop."""

    can_block = True

    def __init__(self, on_press, on_release, gate):
        super().__init__(on_press, on_release, gate)
        self.handle = None
        self.error = 0
        self.thread_id = None
        self.ready = threading.Event()
        self.thread = threading.Thread(target=self.run, name="keyboard-hook", daemon=True)

    def start(self):
        self.thread.start()

    def wait(self):
        if not self.ready.wait(5) or not self.handle:
            raise OSError(f"Windows refused the keyboard hook ({self.error})")

    def is_alive(self):
        return self.thread.is_alive()

    def stop(self):
        if self.thread_id:
            load_user32().PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)

    def run(self):
        from ctypes import wintypes

        user32, kernel32 = load_user32(), ctypes.WinDLL("kernel32")
        mark_type = ctypes.POINTER(KeyInfo)

        def callback(code, message, data):
            # Must be quick and must never raise: every key press in Windows waits for it.
            try:
                if code == 0:
                    mark = ctypes.cast(data, mark_type).contents.mark
                    if self.swallow(message, mark):
                        return 1
            except Exception:  # when in doubt, let the key through
                pass
            return user32.CallNextHookEx(None, code, message, data)

        self.procedure = user32.hook_type(callback)  # Windows needs it to stay in memory
        self.thread_id = kernel32.GetCurrentThreadId()
        kernel32.GetCurrentThread.restype = ctypes.c_void_p
        kernel32.SetThreadPriority(ctypes.c_void_p(kernel32.GetCurrentThread()), 2)
        message = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # makes the message queue
        self.handle = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self.procedure, None, 0)
        self.error = ctypes.get_last_error()
        self.ready.set()
        if not self.handle:
            return
        try:
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                pass  # Windows calls the callback while this waits
        finally:
            user32.UnhookWindowsHookEx(self.handle)

    def answers(self):
        """Press a key that does not exist and see whether the hook hears it.

        Windows removes a slow hook without telling anyone, so asking is the only way
        to know. The hook swallows this key, so no program ever gets it.
        """
        self.probe_heard.clear()
        send_probe()
        return self.probe_heard.wait(ANSWER_SECONDS)


class KeyInfo(ctypes.Structure):
    """KBDLLHOOKSTRUCT. Its first two fields say which key it was. We never read them."""
    _fields_ = [("_never_read", ctypes.c_uint32 * 2), ("flags", ctypes.c_uint32),
                ("time", ctypes.c_uint32), ("mark", ctypes.c_size_t)]


class KeyInput(ctypes.Structure):
    """INPUT with a KEYBDINPUT inside, padded to the size Windows expects."""
    _fields_ = [("type", ctypes.c_uint32), ("_align", ctypes.c_uint32 * (
                    1 if ctypes.sizeof(ctypes.c_void_p) == 8 else 0)),
                ("key", ctypes.c_uint16), ("scan", ctypes.c_uint16),
                ("flags", ctypes.c_uint32), ("time", ctypes.c_uint32),
                ("mark", ctypes.c_size_t), ("_padding", ctypes.c_uint32 * 2)]


def load_user32():
    """Our own copy of user32, so our argument types cannot disturb pynput's."""
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.hook_type = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    user32.SetWindowsHookExW.argtypes = [
        ctypes.c_int, ctypes.c_void_p, wintypes.HINSTANCE, wintypes.DWORD]
    user32.SetWindowsHookExW.restype = ctypes.c_void_p
    user32.CallNextHookEx.argtypes = [
        ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
    user32.CallNextHookEx.restype = ctypes.c_ssize_t
    user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
    user32.PostThreadMessageW.argtypes = [
        wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.c_void_p, ctypes.c_int]
    return user32


def send_key(key, mark=0):
    """Press and release one key."""
    events = (KeyInput * 2)()
    for event, flags in zip(events, (0, 2)):  # 2 means release
        event.type, event.key, event.flags, event.mark = 1, key, flags, mark
    return load_user32().SendInput(2, ctypes.byref(events), ctypes.sizeof(KeyInput))


def send_probe():
    send_key(UNUSED_KEY, PROBE)


class OtherSystemListener:
    """pynput, for developing on Linux. It hears times but cannot block."""

    can_block = False

    def __init__(self, on_press, on_release, _gate):
        from pynput import keyboard

        self.listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        for name in ("start", "wait", "is_alive", "stop"):
            setattr(self, name, getattr(self.listener, name))

    def answers(self):
        return True


def make_hook(on_press, on_release, gate):
    kind = WindowsHook if sys.platform == "win32" else OtherSystemListener
    return kind(on_press, on_release, gate)


class LastInput:
    """Was the mouse or keyboard used lately, without us?

    Our test key counts as input for Windows. Asking without a reason would keep the
    screen saver away, so the watchdog only asks while someone uses the PC anyway.
    """

    RECENT_MS = 5000

    def __init__(self):
        self.after_probe = None

    @staticmethod
    def tick():
        """When Windows last saw any input, and the time now, in milliseconds."""
        if sys.platform != "win32":
            return 0, LastInput.RECENT_MS + 1
        info = (ctypes.c_uint32 * 2)(8, 0)
        ctypes.WinDLL("user32").GetLastInputInfo(ctypes.byref(info))
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetTickCount.restype = ctypes.c_uint32
        return info[1], kernel32.GetTickCount()

    def is_recent(self):
        last, now = self.tick()
        # The counter starts again at 0 after 49 days, which the mask takes care of.
        return last != self.after_probe and (now - last) & 0xFFFFFFFF < self.RECENT_MS

    def probed(self):
        time.sleep(0.02)
        self.after_probe = self.tick()[0]
