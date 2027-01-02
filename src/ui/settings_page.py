"""Settings page. Every change is saved at once."""
import tkinter as tk
from tkinter import ttk

from src.service import startup
from src.service.appearance import CHOICES
from src.service.settings import RESPONSES, SENSITIVITY
from src.ui import theme
from src.ui.theme import px

# The numbers come from the saved model on the 15 people kept out of its training,
# see results/report.txt.
SENSITIVITY_TEXT = {
    "low": ("Low", "Warns from 99%. In our tests it caught 54% of random-delay attacks, with no "
                   "false alarms on human typing."),
    "standard": ("Standard (recommended)", "Warns from 80%. In our tests it caught 77% of "
                 "random-delay attacks, with a false alarm on 0.1% of human typing."),
    "high": ("High", "Warns from 50%. In our tests it caught 82% of random-delay attacks, with "
                     "a false alarm on 0.7% of human typing."),
}

PRIVACY = (
    ("Recorded in History", "The time, the verdict (HUMAN or AUTOMATED), the confidence, a short "
                            "reason such as \"keys released too quickly\", and what the app did."),
    ("Used, but never saved", "The moments at which keys go down and up. They stay in memory "
                              "until the window of 21 key presses has been checked."),
    ("Never recorded", "Which keys you press, what you type, and in which program. BadUSB Guard "
                       "throws the key away before it looks at the time."),
    ("Never sent", "Nothing leaves this PC. The app has no internet features."),
)


BLOCK_MINUTES = (1, 2, 3, 5, 10, 15, 20, 30, 45, 60)
UNTIL_UNLOCK_TEXT = "Until unlock"


def minutes_text(minutes):
    return f"{minutes} minute{'s' if minutes > 1 else ''}" if minutes else UNTIL_UNLOCK_TEXT


class SettingsPage(theme.Page):
    title = "Settings"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        settings = self.guard.settings
        box = theme.card(self.body, "When automated typing is detected")
        self.response = tk.StringVar(value=settings.response)
        for value, name in RESPONSES.items():
            ttk.Radiobutton(box, text=f"  {name}", value=value, variable=self.response,
                            takefocus=0, command=lambda: self.guard.update(
                                response=self.response.get())).pack(anchor="w")

        box = theme.card(self.body, "Keyboard block")
        self.setting_switch(box, "Block keyboard when automated typing is detected",
                            "block_keyboard")
        theme.wrapped(box, "No program gets any key press until you lock the PC and unlock it "
                           "again. The mouse keeps working. Not used with \"Only add it to "
                           "History\".", 9).pack(fill="x", padx=(px(42), 0))
        self.setting_switch(box, "Allow Ignore to release the block", "allow_ignore")
        line = theme.frame(box)
        line.pack(fill="x", pady=(px(6), 0))
        theme.label(line, "Maximum block time").pack(side="left", padx=(0, px(10)))
        self.minutes = tk.StringVar(value=minutes_text(settings.max_block_minutes))
        # takefocus=0 as for the other protection settings: not for a fake keyboard
        theme.combobox(line, self.minutes, [minutes_text(n) for n in (*BLOCK_MINUTES, 0)],
                       self.minutes_chosen, takefocus=0).pack(side="left")
        self.minutes_hint = theme.wrapped(box, "", 9, theme.WARNING_TEXT)
        self.minutes_hint.pack(fill="x")
        theme.wrapped(box, "Ways out with the mouse: lock and unlock the PC, or right-click the "
                           "shield near the clock and choose \"Unblock keyboard now\". "
                           "Ctrl+Alt+Delete always works, because no program can block it.",
                      9).pack(fill="x", pady=(px(6), 0))
        self.show_minutes_hint()

        box = theme.card(self.body, "Sensitivity")
        level = next((n for n, v in SENSITIVITY.items() if v == settings.min_confidence), "")
        self.level = tk.StringVar(value=level)
        for value, (name, about) in SENSITIVITY_TEXT.items():
            ttk.Radiobutton(box, text=f"  {name}", value=value, variable=self.level, takefocus=0,
                            command=self.sensitivity_chosen).pack(anchor="w")
            theme.wrapped(box, about, 9).pack(fill="x", padx=(px(24), 0))
        self.custom = theme.wrapped(box, "" if level else (
            f"Your old config.json set {settings.min_confidence:.0%}, which is still used. "
            "Choose a level to replace it."), 9, theme.WARNING_TEXT)
        self.custom.pack(fill="x")

        box = theme.card(self.body, "Starting and closing")
        self.autostart = tk.BooleanVar(value=startup.is_enabled())
        self.switch(box, "Start with Windows", self.autostart, self.autostart_changed)
        self.setting_switch(box, "Start minimised to the system tray", "start_minimised")
        self.setting_switch(box, "Keep running in the tray when the window is closed",
                            "close_to_tray")

        box = theme.card(self.body, "Appearance")
        self.theme = tk.StringVar(value=settings.theme)
        for value, text in CHOICES.items():
            ttk.Radiobutton(box, text=f"  {text}", value=value, variable=self.theme,
                            command=self.theme_chosen).pack(anchor="w")

        box = theme.card(self.body, "History")
        self.setting_switch(box, "Also keep normal (HUMAN) verdicts", "log_human_verdicts")

        box = theme.card(self.body, "Privacy")
        for name, about in PRIVACY:
            theme.label(box, name, weight="bold").pack(fill="x", pady=(px(4), 0))
            theme.wrapped(box, about).pack(fill="x")
        theme.wrapped(box, f"Settings and History are stored in {self.guard.store.folder}",
                      9).pack(fill="x", pady=(px(10), 0))

    def switch(self, box, text, variable, command):
        ttk.Checkbutton(box, text=f"  {text}", variable=variable, command=command,
                        takefocus=0).pack(anchor="w")

    def setting_switch(self, box, text, name):
        variable = tk.BooleanVar(value=getattr(self.guard.settings, name))
        setattr(self, name, variable)
        self.switch(box, text, variable, lambda: self.guard.update(**{name: variable.get()}))

    def minutes_chosen(self):
        text = self.minutes.get()
        self.guard.update(max_block_minutes=0 if text == UNTIL_UNLOCK_TEXT
                          else int(text.split()[0]))
        self.show_minutes_hint()

    def show_minutes_hint(self):
        self.minutes_hint["text"] = "" if self.guard.settings.max_block_minutes else (
            "There is no time limit now. Only unlocking, the tray menu or quitting ends a block.")

    def sensitivity_chosen(self):
        self.custom["text"] = ""
        self.guard.update(min_confidence=SENSITIVITY[self.level.get()])

    def theme_chosen(self):
        self.guard.update(theme=self.theme.get())
        self.app.match_theme()

    def autostart_changed(self):
        self.app.attempt("Start with Windows could not be changed", startup.set_enabled,
                         self.autostart.get())
        self.autostart.set(startup.is_enabled())
