"""What happens after a detection: log it, show a popup, lock the PC."""
import csv
import ctypes
import sys
from datetime import datetime
from pathlib import Path

LOG_HEADER = ["timestamp", "verdict", "confidence", "reason", "action"]
OLD_HEADERS = ("timestamp,verdict,confidence",          # version 1.0.0
               "timestamp,verdict,confidence,reason")   # early test builds of version 2.0.0


def log_detection(path, verdict, action=""):
    """Append time, verdict, confidence, reason and what the program did about it.

    No timings or keys are written."""
    path = Path(path)
    is_new = not path.exists()
    if not is_new:
        add_new_columns(path)
    with path.open("a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        if is_new:
            writer.writerow(LOG_HEADER)
        writer.writerow([datetime.now().isoformat(timespec="seconds"),
                         verdict.label, f"{verdict.confidence:.2f}", verdict.reason, action])


def add_new_columns(path):
    """Give the log of an older version the new header. Its old lines stay as they are."""
    with path.open(encoding="utf-8", errors="replace") as file:
        if file.readline().strip() not in OLD_HEADERS:
            return
        rest = file.read()
    path.write_text(",".join(LOG_HEADER) + "\n" + rest, encoding="utf-8")


def lock_workstation():
    """Lock Windows, like pressing Win+L. Returns True if it worked."""
    if sys.platform != "win32":
        print("Lock is only available on Windows.")
        return False
    return bool(ctypes.windll.user32.LockWorkStation())


def show_popup(verdict, tick=None):
    """Show the warning window and wait until the user closes it.

    tick is called about 10 times a second while the window is open, so the
    monitor keeps checking new typing behind it.
    """
    import tkinter as tk

    root = tk.Tk()
    root.title("BadUSB Guard")
    root.attributes("-topmost", True)
    root.resizable(False, False)
    tk.Label(root, text="Warning: automated typing detected",
             font=("Segoe UI", 15, "bold"), fg="#b00020").pack(padx=28, pady=(22, 8))
    tk.Label(root, justify="left", wraplength=420, font=("Segoe UI", 10), text=(
        f"Reason: {verdict.reason}\n"
        f"Confidence: {verdict.confidence:.0%}\n\n"
        "A USB device may be pretending to be a keyboard. Unplug any USB device "
        "you do not trust, then check what was typed."
    )).pack(padx=28, pady=4)
    buttons = tk.Frame(root)
    buttons.pack(pady=(12, 22))

    timer = None

    def close():
        # Stop the timer first, or it fires after the window is gone.
        if timer is not None:
            root.after_cancel(timer)
        root.destroy()

    def lock_and_close():
        lock_workstation()
        close()

    # Mouse only: takefocus=0 stops the fake keyboard from pressing the buttons.
    tk.Button(buttons, text="Lock this PC", takefocus=0, width=16,
              command=lock_and_close).pack(side="left", padx=6)
    tk.Button(buttons, text="Ignore", takefocus=0, width=16,
              command=close).pack(side="left", padx=6)

    root.protocol("WM_DELETE_WINDOW", close)  # the X button

    def run_tick():
        nonlocal timer
        tick()
        timer = root.after(100, run_tick)

    if tick:
        timer = root.after(100, run_tick)
    root.mainloop()


def respond(verdict, response, tick=None):
    """Carry out the response chosen in config.json."""
    if response in ("lock", "popup_and_lock"):
        lock_workstation()
    if response in ("popup", "popup_and_lock"):
        show_popup(verdict, tick)
