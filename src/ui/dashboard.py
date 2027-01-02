"""Home page: status, Start and Stop, counters and the live feed."""
import tkinter as tk
from datetime import datetime

from src.service.schedule import friendly_time
from src.ui import theme
from src.ui.theme import px

FEED_LENGTH = 100


RUNNING = ("on", "starting", "interrupted", "problem")


class DashboardPage(theme.Page):
    title = "Dashboard"
    scrolls = False

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.state = None
        self.build_status()
        self.build_counters()
        box = theme.card(self.body, "Live activity", fill="both", expand=True, pady=(0, 0))
        self.empty = theme.wrapped(box, "Nothing yet. A verdict appears after every 21 key "
                                        "presses. Only the rhythm is used, never the keys.")
        self.empty.pack(fill="x")
        self.feed_frame, self.feed = theme.table(box, (
            ("time", "Time", 90), ("verdict", "Verdict", 120),
            ("confidence", "Confidence", 100), ("reason", "Reason", 320)), height=4)

    def build_status(self):
        outer = theme.paint(theme.frame(self.body, highlightthickness=1),
                            highlightbackground=theme.BORDER)
        outer.pack(fill="x", pady=(0, px(14)))
        self.stripe = theme.frame(outer, theme.NEUTRAL, width=px(8))
        self.stripe.pack(side="left", fill="y")
        self.shield = theme.label(outer)
        self.shield.pack(side="left", padx=px(22), pady=px(20))
        buttons = theme.frame(outer)
        buttons.pack(side="right", padx=px(22))
        self.main_button = theme.button(buttons, "Start protection", self.toggle, size=13,
                                        width=16)
        self.main_button.pack(fill="x", ipady=px(6))
        self.pause_button = theme.button(buttons, "Pause for 15 minutes", self.pause_or_unblock,
                                         theme.SURFACE, 9)
        self.pause_button.pack(fill="x", pady=(px(8), 0))
        words = theme.frame(outer)
        words.pack(side="left", fill="x", expand=True)
        self.status_title = theme.label(words, size=20, weight="bold")
        self.status_title.pack(fill="x")
        self.status_detail = theme.wrapped(words)
        self.status_detail.pack(fill="x")

    def build_counters(self):
        row = theme.frame(self.body, theme.BACKGROUND)
        row.pack(fill="x")
        self.values = {}
        tiles = (("total", "Windows analysed", theme.TEXT), ("HUMAN", "Human", theme.SUCCESS_TEXT),
                 ("AUTOMATED", "Automated", theme.DANGER_TEXT), ("last", "Last detection", theme.TEXT))
        for column, (key, name, colour) in enumerate(tiles):
            cell = theme.frame(row, theme.BACKGROUND)
            cell.grid(row=0, column=column, sticky="nsew",
                      padx=(0, px(12) if column < len(tiles) - 1 else 0))
            row.columnconfigure(column, weight=1, uniform="tiles")
            box = theme.card(cell)
            theme.label(box, name, 9, colour=theme.MUTED).pack(fill="x")
            self.values[key] = theme.label(box, "0", 15, "bold", colour)
            self.values[key].pack(fill="x")

    def toggle(self):
        if self.guard.alerts.blocked:
            self.app.lock_pc()
        elif self.state in RUNNING:
            self.guard.stop()
        else:
            self.guard.start()
        self.app.refresh()

    def pause_or_unblock(self):
        if self.guard.alerts.blocked:
            self.guard.unblock_now()
        else:
            self.app.pause()

    def refresh(self, status):
        if status.state != self.state:
            self.state = status.state
            colour = theme.STATE_LOOK[status.state][0]
            theme.paint(self.stripe, bg=colour)
            theme.paint(self.status_title, fg=theme.WORDS[colour])
            self.shield["image"] = theme.shield(76, status.state)
            blocked, running = status.state == "blocked", status.state in RUNNING
            theme.set_button(self.main_button, True,
                             "Lock this PC" if blocked else
                             "Stop protection" if running else "Start protection",
                             theme.DANGER if running or blocked else theme.SUCCESS)
            # Unblocking belongs to the tray menu. It is only here if there is no tray.
            unblock = blocked and not self.app.tray_works()
            theme.set_button(self.pause_button, status.state == "on" or unblock,
                             "Unblock keyboard now" if unblock else "Pause for 15 minutes")
        self.status_title["text"] = status.title
        self.status_detail["text"] = status.detail
        counts, last = self.guard.counts, self.guard.last_detection
        for key, value in (
                ("total", sum(counts.values())), ("HUMAN", counts["HUMAN"]),
                ("AUTOMATED", counts["AUTOMATED"]),
                ("last", friendly_time(last, datetime.now()).capitalize() if last else "None")):
            self.values[key]["text"] = value

    def add_activity(self, activity):
        if not self.feed_frame.winfo_manager():
            self.empty.pack_forget()
            self.feed_frame.pack(fill="both", expand=True)
        reason = activity.reason
        if activity.verdict == "AUTOMATED" and not activity.detected:
            reason += " (below the warning limit, so no warning)"
        if activity.action:
            reason += f" ({activity.action})"
        self.feed.insert("", 0, tags=(activity.verdict,), values=(
            f"{activity.time:%H:%M:%S}", activity.verdict, f"{activity.confidence:.0%}", reason))
        for old in self.feed.get_children()[FEED_LENGTH:]:
            self.feed.delete(old)
