"""Allow only one BadUSB Guard window app at a time.

The first one owns a named Windows object. A second one finds it, asks the first to
show its window, and ends. Windows removes the object when the app ends, even after
a crash, so the app can never lock itself out.
"""
import ctypes
import sys

NAME = "Local\\BadUSBGuard.ShowWindow"
ERROR_ALREADY_EXISTS = 183


class SingleInstance:
    def __init__(self, kernel32=None):
        self.handle, self.is_first = None, True
        if kernel32 is None:
            if sys.platform != "win32":
                self.kernel32 = None
                return
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            # Handles are 64-bit, but ctypes assumes 32 unless told.
            kernel32.CreateEventW.restype = ctypes.c_void_p
            kernel32.CreateEventW.argtypes = [
                ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
            kernel32.SetEvent.argtypes = [ctypes.c_void_p]
            kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        self.kernel32 = kernel32
        # An "event" that switches itself off again after it was noticed once.
        self.handle = kernel32.CreateEventW(None, False, False, NAME)
        self.is_first = get_last_error(kernel32) != ERROR_ALREADY_EXISTS

    def ask_first_to_show(self):
        if self.handle:
            self.kernel32.SetEvent(self.handle)

    def should_show(self):
        """True once after another start asked for the window. Never waits."""
        return bool(self.handle) and self.kernel32.WaitForSingleObject(self.handle, 0) == 0

    def close(self):
        if self.handle:
            self.kernel32.CloseHandle(self.handle)
            self.handle = None


def get_last_error(kernel32):
    # Tests pass their own kernel32 with its own error number.
    return kernel32.last_error if hasattr(kernel32, "last_error") else ctypes.get_last_error()
