"""Schedule page: when protection is on, and the daily self-check."""
import tkinter as tk
from dataclasses import replace
from datetime import datetime
from tkinter import ttk

from src.service.schedule import DAYS, TimeWindow, friendly_time, parse_time
from src.ui import theme
from src.ui.theme import px

MODE_TEXT = (
    ("always", "Always on", "Protection is on whenever BadUSB Guard is running."),
    ("windows", "Only at chosen times", "Protection turns on and off at the times below."),
    ("off", "Off", "No schedule. Only the Start and Stop buttons decide."),
)


class SchedulePage(theme.Page):
    title = "Schedule"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        box = theme.card(self.body, "Right now")
        self.now_title = theme.label(box, size=13, weight="bold")
        self.now_title.pack(fill="x")
        self.now_detail = theme.wrapped(box)
        self.now_detail.pack(fill="x")
        self.next_text = theme.wrapped(box)
        self.next_text.pack(fill="x")
        self.build_modes()
        self.build_self_check()
        self.show_windows()
        self.show_self_check()

    @property
    def schedule(self):
        return self.guard.settings.schedule

    def change(self, **changes):
        self.guard.update(schedule=replace(self.schedule, **changes))
        self.app.refresh()

    def build_modes(self):
        box = theme.card(self.body, "Protection times")
        self.mode = tk.StringVar(value=self.schedule.mode)
        for mode, name, about in MODE_TEXT:
            ttk.Radiobutton(box, text=f"  {name}", value=mode, variable=self.mode,
                            command=self.mode_chosen, takefocus=0).pack(anchor="w")
            theme.wrapped(box, about, 9).pack(fill="x", padx=(px(24), 0))
        self.times = theme.frame(box)
        self.rows = theme.frame(self.times)
        self.rows.pack(fill="x", pady=(px(10), 0))
        theme.label(self.times, "Add a time", 10, "bold").pack(fill="x", pady=(px(10), px(2)))
        form = theme.frame(self.times)
        form.pack(fill="x")
        self.days = []
        for number, day in enumerate(DAYS):
            chosen = tk.BooleanVar(value=number < 5)
            self.days.append(chosen)
            theme.paint(tk.Checkbutton(
                form, text=day, variable=chosen, indicatoron=False, font=theme.font(9),
                relief="flat", bd=0, offrelief="flat", padx=px(9), pady=px(5),
                highlightthickness=max(px(1), 1), cursor="hand2"),
                bg=theme.CHIP, fg=theme.TEXT, selectcolor=theme.CHIP_CHOSEN,
                activebackground=theme.ROW_SELECTED, activeforeground=theme.TEXT,
                highlightbackground=theme.SURFACE, highlightcolor=theme.TEXT,
                ).pack(side="left", padx=(0, px(4)))
        line = theme.frame(self.times)
        line.pack(fill="x", pady=(px(8), 0))
        self.start, self.end = tk.StringVar(value="09:00"), tk.StringVar(value="17:00")
        for name, variable in (("From", self.start), ("to", self.end)):
            theme.label(line, name).pack(side="left", padx=(0, px(6)))
            ttk.Entry(line, textvariable=variable, width=7).pack(side="left", padx=(0, px(8)))
        theme.button(line, "Add", self.add_window).pack(side="left", padx=px(6))
        self.error = theme.wrapped(self.times, "", 9, theme.DANGER_TEXT)
        self.error.pack(fill="x", pady=(px(4), 0))
        theme.wrapped(self.times, "Use 24-hour time. If the end is earlier than the start, such "
                                  "as 22:00 to 06:00, protection runs until the next "
                                  "morning.", 9).pack(fill="x")

    def mode_chosen(self):
        self.change(mode=self.mode.get())
        self.show_windows()

    def add_window(self):
        try:
            window = TimeWindow(tuple(i for i, day in enumerate(self.days) if day.get()),
                                self.start.get(), self.end.get())
        except ValueError as error:
            self.error["text"] = str(error)
            return
        self.error["text"] = ""
        if window not in self.schedule.windows:
            self.change(windows=[*self.schedule.windows, window])
            self.show_windows()

    def remove_window(self, window):
        self.change(windows=[w for w in self.schedule.windows if w != window])
        self.show_windows()

    def show_windows(self):
        if self.schedule.mode == "windows":
            self.times.pack(fill="x", padx=(px(24), 0))
        else:
            self.times.pack_forget()
        for old in self.rows.winfo_children():
            old.destroy()
        for window in self.schedule.windows:
            row = theme.frame(self.rows, theme.BACKGROUND)
            row.pack(fill="x", pady=(0, px(5)))
            theme.label(row, window.describe()).pack(side="left", padx=px(10), pady=px(5))
            theme.button(row, "Remove", lambda w=window: self.remove_window(w),
                         theme.SURFACE, 9
                         ).pack(side="right", padx=px(4), pady=px(3))
        if not self.schedule.windows:
            theme.label(self.rows, "No times yet.", colour=theme.MUTED).pack(fill="x")

    def build_self_check(self):
        box = theme.card(self.body, "Self-check")
        theme.wrapped(box, "Runs built-in generated samples through the model and reports PASS "
                           "or FAIL. BadUSB Guard watches typing live and has no files to scan, "
                           "so this takes the place of a scheduled scan. It checks the model "
                           "only. Use the Test page to check the keyboard as well."
                      ).pack(fill="x")
        line = theme.frame(box)
        line.pack(fill="x", pady=(px(8), 0))
        self.check_on = tk.BooleanVar(value=self.schedule.self_check_on)
        self.check_time = tk.StringVar(value=self.schedule.self_check_time)
        ttk.Checkbutton(line, text="  Every day at", variable=self.check_on, takefocus=0,
                        command=self.self_check_changed).pack(side="left")
        entry = ttk.Entry(line, textvariable=self.check_time, width=7)
        entry.pack(side="left", padx=px(8))
        entry.bind("<Return>", lambda _e: self.self_check_changed())
        entry.bind("<FocusOut>", lambda _e: self.self_check_changed())
        theme.button(line, "Run now", self.guard.self_check, theme.SURFACE, keyboard=True).pack(
            side="left", padx=px(6))
        self.check_error = theme.wrapped(box, "", 9, theme.DANGER_TEXT)
        self.check_error.pack(fill="x")
        self.check_result = theme.label(box, weight="bold")
        self.check_result.pack(fill="x")
        self.check_detail = theme.wrapped(box, "", 9)
        self.check_detail.pack(fill="x")

    def self_check_changed(self):
        try:
            clock = f"{parse_time(self.check_time.get()):%H:%M}"
        except ValueError as error:
            self.check_error["text"] = str(error)
            self.check_on.set(self.schedule.self_check_on)
            return
        self.check_error["text"] = ""
        self.check_time.set(clock)
        if (self.check_on.get(), clock) != (self.schedule.self_check_on,
                                            self.schedule.self_check_time):
            self.change(self_check_on=self.check_on.get(), self_check_time=clock)

    def show_self_check(self, result=None):
        settings = self.guard.settings
        last = settings.last_self_check_time()
        if last is None:
            self.check_result["text"] = "Not run yet."
            theme.paint(self.check_result, fg=theme.MUTED)
            return
        good = settings.last_self_check_result == "PASS"
        self.check_result["text"] = (f"Last check {friendly_time(last, datetime.now())}: "
                                     f"{settings.last_self_check_result}")
        theme.paint(self.check_result, fg=theme.SUCCESS_TEXT if good else theme.DANGER_TEXT)
        if result:
            self.check_detail["text"] = "\n".join(result.lines)

    def refresh(self, status):
        self.now_title["text"] = status.title
        theme.paint(self.now_title, fg=theme.WORDS[theme.STATE_LOOK[status.state][0]])
        self.now_detail["text"] = status.detail
        now = datetime.now()
        lines = [f"{'Next start' if starts else 'Next stop'}: {friendly_time(moment, now)}"
                 for moment, starts in self.schedule.next_changes(now)]
        check = self.schedule.next_self_check(now)
        if check:
            lines.append(f"Next self-check: {friendly_time(check, now)}")
        self.next_text["text"] = "\n".join(lines) or "No start, stop or self-check is planned."
