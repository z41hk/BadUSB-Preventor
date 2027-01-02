"""The warning window of the desktop app."""
import tkinter as tk

from src.alert import lock_workstation
from src.ui import theme, title_bar
from src.ui.theme import px

UNPLUG = ("A USB device may be pretending to be a keyboard. Unplug any USB device you do not "
          "trust, then check what was typed.")
MUST_LOCK = "The keyboard stays blocked. Click \"Lock this PC\", then sign in again."


class WarningWindow:
    """Shows one detection. The app calls refresh() while it is open, so it needs no timer.

    Every way to close it (Ignore, the X and Escape) goes through dismiss(). While the
    keyboard is blocked it stays open, and the app closes it when the block ends.
    """

    def __init__(self, root, activity, guard, on_closed, on_lock_failed):
        self.guard, self.on_closed, self.on_lock_failed = guard, on_closed, on_lock_failed
        self.sure = False    # Ignore needs a second click while the keyboard is blocked
        demo = guard.alerts.demo
        self.window = window = theme.paint(tk.Toplevel(root), bg=theme.SURFACE)
        window.title("BadUSB Guard")
        window.attributes("-topmost", True)
        window.resizable(False, False)
        window.protocol("WM_DELETE_WINDOW", self.dismiss)  # the X button
        window.bind("<Escape>", lambda _e: self.dismiss())
        header = theme.frame(window, theme.DANGER)
        header.pack(fill="x")
        theme.label(header, image=theme.alarm(34)).pack(
            side="left", padx=(px(24), px(12)), pady=px(14))
        theme.label(header, "Lockdown demo" if demo else "Automated typing detected", 16, "bold",
                    theme.ON_COLOUR).pack(side="left", padx=(0, px(24)))
        words = theme.frame(window)
        words.pack(anchor="w", padx=px(24), pady=(px(14), px(16)))
        facts = ("This is what happens after a real detection. Try to type somewhere." if demo
                 else f"Time: {activity.time:%H:%M:%S}\nReason: {activity.reason}\n"
                      f"Confidence: {activity.confidence:.0%}")
        self.facts = theme.label(words, facts, wraplength=px(430))
        self.facts.pack(anchor="w", pady=px(8))
        self.block_line = theme.label(words, "", 11, "bold", theme.DANGER_TEXT, wraplength=px(430))
        theme.label(words, "" if demo else UNPLUG, colour=theme.MUTED,
                    wraplength=px(430)).pack(anchor="w", pady=(px(6), 0))
        self.buttons = theme.frame(words)
        self.buttons.pack(anchor="w", pady=(px(14), 0))
        # theme.button is mouse only, so the fake keyboard cannot press these.
        self.lock_button = theme.button(self.buttons, "Lock this PC", self.lock, theme.DANGER, 11)
        self.ignore_button = theme.button(self.buttons, "Ignore", self.dismiss, theme.SURFACE,
                                          11)
        self.hint = theme.label(words, "", 9, colour=theme.MUTED, wraplength=px(430))
        self.hint.pack(anchor="w", pady=(px(6), 0))
        self.look = None
        self.refresh()
        title_bar.match(window, theme.name == "dark")

    def refresh(self):
        """Match the buttons and the countdown to the block."""
        alerts, settings = self.guard.alerts, self.guard.settings
        blocked, demo = alerts.blocked, alerts.demo
        self.block_line["text"] = (
            f"Keyboard blocked. {self.guard.block_text()} Key presses stopped: "
            f"{self.guard.gate.swallowed}." if blocked else "")
        if blocked:
            self.block_line.pack(anchor="w", after=self.facts)
        else:
            self.block_line.pack_forget()  # no empty line
        look = (not demo and (blocked or settings.response == "popup_lock"),
                not blocked or demo or settings.allow_ignore)
        if look == self.look:
            return
        self.look = look
        for button, wanted in zip((self.lock_button, self.ignore_button), look):
            button.pack_forget()
            if wanted:
                button.pack(side="left", padx=(0, px(8)))
        self.ignore_button["text"] = "End the demo" if demo else "Ignore"

    def lock(self):
        if not lock_workstation():
            self.on_lock_failed()
        if self.guard.alerts.blocked:
            self.hint["text"] = MUST_LOCK  # it closes when the PC is unlocked
        else:
            self.close()

    def dismiss(self):
        alerts = self.guard.alerts
        if not alerts.blocked:
            self.close()
        elif alerts.demo or (self.guard.settings.allow_ignore and self.sure):
            self.guard.ignore_block()  # the app then closes this window
        elif self.guard.settings.allow_ignore:
            self.sure = True
            self.ignore_button["text"] = "Yes, unblock the keyboard"
            self.hint["text"] = ("If a BadUSB device is still plugged in, it can type again. "
                                 "Click once more if you are sure.")
        else:
            self.hint["text"] = MUST_LOCK

    def close(self):
        """Closed by the user. The state is reset even if tkinter has a problem."""
        try:
            self.window.destroy()
        finally:
            self.guard.popup_closed()
            self.on_closed()
