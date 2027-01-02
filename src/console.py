"""Give the exe a console for its command line modes.

The exe is built without a console window, so Windows starts it with nowhere to
print. --simulate prints into the terminal it was started from. --cli keeps running,
so it opens a console window of its own, where Ctrl+C works.
"""
import ctypes
import os
import sys

TH32CS_SNAPPROCESS = 2


class ProcessEntry(ctypes.Structure):
    """PROCESSENTRY32W from the Windows headers."""
    _fields_ = [
        ("dwSize", ctypes.c_ulong), ("cntUsage", ctypes.c_ulong),
        ("th32ProcessID", ctypes.c_ulong), ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", ctypes.c_ulong), ("cntThreads", ctypes.c_ulong),
        ("th32ParentProcessID", ctypes.c_ulong), ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", ctypes.c_ulong), ("szExeFile", ctypes.c_wchar * 260),
    ]


def parent_processes(kernel32):
    """Map every process id to the id of its parent."""
    kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    snapshot = ctypes.c_void_p(kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0))
    entry, parents = ProcessEntry(), {}
    entry.dwSize = ctypes.sizeof(entry)
    found = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
    while found:
        parents[entry.th32ProcessID] = entry.th32ParentProcessID
        found = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    kernel32.CloseHandle(snapshot)
    return parents


def attach_to_terminal(kernel32):
    """The terminal is a grandparent, because a one-file exe starts itself twice."""
    parents, process = parent_processes(kernel32), os.getpid()
    for _ in range(3):
        process = parents.get(process)
        if not process:
            return False
        if kernel32.AttachConsole(process):
            return True
    return False


def prepare_console(own_window):
    """Make print() work. Returns True if this opened a new console window."""
    if sys.platform != "win32" or sys.stdout is not None:
        return False  # there is a console, or the output goes to a file
    kernel32 = ctypes.windll.kernel32
    opened = own_window or not attach_to_terminal(kernel32)
    if opened:
        kernel32.AllocConsole()
        kernel32.SetConsoleTitleW("BadUSB Guard")
    sys.stdout = open("CONOUT$", "w", encoding="utf-8", buffering=1)
    sys.stderr = open("CONOUT$", "w", encoding="utf-8", buffering=1)
    sys.stdin = open("CONIN$", encoding="utf-8")
    return opened
