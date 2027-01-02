"""Start file for the BadUSB Guard desktop app. PyInstaller turns this into the .exe.

badusb_guard_app.py               open the app
badusb_guard_app.py --minimized   open it in the system tray
badusb_guard_app.py --cli         the command line version, like badusb_guard.py
badusb_guard_app.py --simulate    the demo without hardware, like badusb_guard.py
badusb_guard_app.py --selftest    check the program files and the model, without a window
badusb_guard_app.py --version     print the version
"""
import os
import sys
import threading

from src.console import prepare_console
from src.version import VERSION


def command_line(args, opened_window):
    from src.monitor import main

    try:
        return main(args)
    finally:
        if opened_window:  # or the window would close before anyone can read it
            input("\nPress Enter to close this window.")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args in ([], ["--minimized"]):
        from src.ui.app import run

        return run(minimised=bool(args))
    opened_window = prepare_console(own_window="--cli" in args)
    if args == ["--version"]:
        print(f"BadUSB Guard {VERSION}")
        return 0
    if args == ["--selftest"]:
        from src.selftest import run_selftest

        return run_selftest()
    # Everything else, such as --simulate --seed 1, is for the command line version.
    return command_line([a for a in args if a != "--cli"], opened_window)


def end(code):
    """Really end, even if Windows never answers the tray icon's thread."""
    for thread in threading.enumerate():
        if thread is not threading.main_thread() and not thread.daemon:
            thread.join(2)
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            stream.flush()
    os._exit(code)


if __name__ == "__main__":
    try:
        result = main()
    except SystemExit as stop:  # argparse ends this way after --help or a wrong option
        result = stop.code
    end(result if isinstance(result, int) else 0 if result is None else 1)
