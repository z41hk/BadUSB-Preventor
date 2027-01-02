"""History page: past detections with filters, export and clear."""
import tkinter as tk
from datetime import datetime
from tkinter import ttk

from src.service.history import export_csv, filter_detections
from src.ui import theme
from src.ui.theme import px

PERIODS = {"All time": None, "Today": 1, "Last 7 days": 7, "Last 30 days": 30}
VERDICTS = {"All verdicts": None, "Automated": "AUTOMATED", "Human": "HUMAN"}
MOST_ROWS = 2000  # a table with more rows gets slow, and the export still has them all


class HistoryPage(theme.Page):
    title = "History"
    scrolls = False

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.shown_items, self.outdated = [], False
        theme.button(self.heading, "Clear history", self.clear, None).pack(side="right")
        theme.button(self.heading, "Export", self.export).pack(side="right", padx=px(8))
        box = theme.card(self.body, fill="both", expand=True, pady=(0, 0))
        line = tk.Frame(box, bg=theme.CARD)
        line.pack(fill="x", pady=(0, px(10)))
        self.period, self.verdict = tk.StringVar(value="All time"), tk.StringVar(
            value="All verdicts")
        for variable, choices in ((self.period, PERIODS), (self.verdict, VERDICTS)):
            menu = ttk.Combobox(line, textvariable=variable, values=list(choices), width=14,
                                state="readonly")
            menu.pack(side="left", padx=(0, px(8)))
            menu.bind("<<ComboboxSelected>>", lambda _e: self.load())
        theme.label(line, "Reason or action", 9, colour=theme.MUTED).pack(
            side="left", padx=(px(6), px(6)))
        self.search = tk.StringVar()
        entry = ttk.Entry(line, textvariable=self.search, width=22)
        entry.pack(side="left")
        entry.bind("<KeyRelease>", lambda _e: self.load())
        self.footer = theme.wrapped(box, "", 9)
        self.footer.pack(side="bottom", fill="x", pady=(px(8), 0))
        frame, self.tree = theme.table(box, (
            ("time", "Time", 145), ("verdict", "Verdict", 100),
            ("confidence", "Confidence", 85), ("action", "Action", 180),
            ("reason", "Reason", 200)), height=6)
        frame.pack(fill="both", expand=True)

    def shown(self):
        self.load()

    def refresh(self, status):
        if self.outdated:
            self.load()

    def load(self):
        self.outdated = False
        try:
            detections, skipped = self.guard.read_history()
        except OSError as error:
            self.tree.delete(*self.tree.get_children())
            self.shown_items = []
            self.footer["text"] = f"The history could not be read. ({error.strerror})"
            return
        self.shown_items = filter_detections(
            detections, datetime.now(), PERIODS[self.period.get()],
            VERDICTS[self.verdict.get()], self.search.get())
        self.tree.delete(*self.tree.get_children())
        for d in self.shown_items[:MOST_ROWS]:
            self.tree.insert("", "end", tags=(d.verdict,), values=(
                f"{d.time:%Y-%m-%d %H:%M:%S}", d.verdict, f"{d.confidence:.0%}",
                d.action or "-", d.reason or "(not recorded by the older version)"))
        text = f"{len(self.shown_items)} of {len(detections)} entries."
        if len(self.shown_items) > MOST_ROWS:
            text += f" The newest {MOST_ROWS} are shown, and Export includes them all."
        if skipped:
            text += f" {skipped} damaged lines in the log were skipped."
        self.footer["text"] = (
            text + " Only time, verdict, confidence, reason and action are stored.")

    def export(self):
        if not self.shown_items:
            self.app.notice("There is nothing to export.")
            return
        path = self.app.ask_save_path(f"badusb-guard-history-{datetime.now():%Y-%m-%d}.csv",
                                      (("CSV file", "*.csv"),))
        if path and self.app.attempt("The history could not be saved", export_csv, path,
                                     self.shown_items):
            self.app.notice(f"{len(self.shown_items)} entries saved to {path}", good=True)

    def clear(self):
        if self.app.ask("Clear history", "Delete all past detections from this PC? "
                                         "This cannot be undone."):
            self.app.attempt("The history could not be cleared", self.guard.clear_history)
            self.load()
