"""The warning window of the desktop app."""
import tkinter as tk

from src.alert import lock_workstation
from src.ui import theme
from src.ui.theme import px


class WarningWindow:
    """Shows one detection. on_close is called once, however the window is closed.

    It has no timer. Typing is still checked while it is open, because that
    happens on the keyboard thread.
    """

    def __init__(self, root, activity, response, on_close, on_lock_failed):
        self.on_close, self.on_lock_failed = on_close, on_lock_failed
        self.window = window = tk.Toplevel(root, bg=theme.CARD)
        window.title("BadUSB Guard")
        window.attributes("-topmost", True)
        window.resizable(False, False)
        window.protocol("WM_DELETE_WINDOW", self.close)  # the X button
        tk.Frame(window, bg=theme.RED, height=px(6)).pack(fill="x")
        body = tk.Frame(window, bg=theme.CARD)
        body.pack(padx=px(26), pady=px(20))
        tk.Label(body, image=theme.shield(56, "problem"), bg=theme.CARD).pack(
            side="left", anchor="n", padx=(0, px(18)))
        words = tk.Frame(body, bg=theme.CARD)
        words.pack(side="left")
        theme.label(words, "Automated typing detected", 15, "bold", theme.RED).pack(anchor="w")
        locked = ("The PC was locked to stop the typing.\n" if response == "lock" else "")
        theme.label(words, f"{locked}Time: {activity.time:%H:%M:%S}\nReason: {activity.reason}\n"
                           f"Confidence: {activity.confidence:.0%}").pack(anchor="w", pady=px(8))
        theme.label(words, "A USB device may be pretending to be a keyboard. Unplug any USB "
                           "device you do not trust, then check what was typed.",
                    colour=theme.MUTED, wraplength=px(380)).pack(anchor="w")
        buttons = tk.Frame(words, bg=theme.CARD)
        buttons.pack(anchor="w", pady=(px(16), 0))
        # theme.button is mouse only, so the fake keyboard cannot press these.
        if response == "popup_lock":
            theme.button(buttons, "Lock this PC", self.lock_and_close, theme.RED).pack(
                side="left", padx=(0, px(8)))
        theme.button(buttons, "Ignore" if response == "popup_lock" else "Close", self.close,
                     None).pack(side="left")

    def lock_and_close(self):
        if not lock_workstation():
            self.on_lock_failed()
        self.close()

    def close(self):
        self.window.destroy()
        self.on_close()
