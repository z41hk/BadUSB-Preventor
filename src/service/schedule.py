"""Decide when protection should be on. Only dates and times, no threads or timers.

The app asks "what now?" about twice a second and passes in the current time,
so every rule here can be tested with made-up dates.
"""
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")  # same order as weekday()
MODES = ("always", "windows", "off")


def parse_time(text):
    """Turn "9:05" or "09:05" into a time. Raises ValueError with a friendly text."""
    try:
        hour, minute = str(text).strip().split(":")
        if not (hour.isdecimal() and minute.isdecimal() and len(minute) == 2):
            raise ValueError
        return time(int(hour), int(minute))
    except ValueError:
        raise ValueError(f'"{text}" is not a time. Use 24-hour time such as 09:00 or 22:30.'
                         ) from None


@dataclass(frozen=True)
class TimeWindow:
    """One protection window, such as Mon to Fri, 09:00 to 17:00.

    If the end is not later than the start, the window runs past midnight and
    belongs to the day it starts on. The same start and end means 24 hours.
    """
    days: tuple
    start: str
    end: str

    def __post_init__(self):
        days = tuple(sorted(set(self.days)))
        if not days:
            raise ValueError("Choose at least one day.")
        if any(isinstance(day, bool) or day not in range(7) for day in days):
            raise ValueError("Days must be numbers from 0 (Monday) to 6 (Sunday).")
        object.__setattr__(self, "days", days)
        for name in ("start", "end"):  # store every time in the same HH:MM form
            object.__setattr__(self, name, f"{parse_time(getattr(self, name)):%H:%M}")

    def occurrence(self, date):
        """The start and end of this window if it starts on the given date."""
        start = datetime.combine(date, parse_time(self.start))
        end = datetime.combine(date, parse_time(self.end))
        return start, end if end > start else end + timedelta(days=1)

    def contains(self, now):
        # Yesterday's window may still be running after midnight.
        for date in (now.date(), now.date() - timedelta(days=1)):
            start, end = self.occurrence(date)
            if date.weekday() in self.days and start <= now < end:
                return True
        return False

    def describe(self):
        if len(self.days) == 7:
            days = "Every day"
        elif self.days == (0, 1, 2, 3, 4):
            days = "Mon to Fri"
        else:
            days = ", ".join(DAYS[day] for day in self.days)
        if self.start == self.end:
            return f"{days}, 24 hours from {self.start}"
        return f"{days}, {self.start} to {self.end}{' (next day)' if self.end < self.start else ''}"


@dataclass
class Schedule:
    mode: str = "always"            # see MODES
    windows: list = field(default_factory=list)
    self_check_on: bool = False
    self_check_time: str = "12:00"

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError(f"mode must be one of {', '.join(MODES)}")
        if not isinstance(self.self_check_on, bool):
            raise ValueError("self_check_on must be true or false")
        self.windows = [w if isinstance(w, TimeWindow) else TimeWindow(**w)
                        for w in self.windows]
        self.self_check_time = f"{parse_time(self.self_check_time):%H:%M}"

    def wants_protection(self, now):
        """What the schedule alone asks for. "off" leaves it to the Start button."""
        if self.mode == "windows":
            return any(window.contains(now) for window in self.windows)
        return self.mode == "always"

    def next_change(self, now):
        """The next moment the schedule turns protection on or off, or None.

        Windows that overlap or touch count as one, so only real changes are returned.
        """
        if self.mode != "windows":
            return None
        moments = set()
        # One day back for a window that is still running, 8 ahead for a full week.
        for offset in range(-1, 9):
            date = now.date() + timedelta(days=offset)
            for window in self.windows:
                if date.weekday() in window.days:
                    moments.update(window.occurrence(date))
        current = self.wants_protection(now)
        for moment in sorted(moments):
            if moment > now and self.wants_protection(moment) != current:
                return moment
        return None

    def next_changes(self, now):
        """The next two changes as (moment, True if protection starts then)."""
        changes, moment = [], self.next_change(now)
        while moment is not None and len(changes) < 2:
            changes.append((moment, self.wants_protection(moment)))
            moment = self.next_change(moment)
        return changes

    def self_check_due(self, now, last_run):
        """True once a day, at the chosen time or when the app opens later that day."""
        if not self.self_check_on:
            return False
        planned = datetime.combine(now.date(), parse_time(self.self_check_time))
        return now >= planned and (last_run is None or last_run < planned)

    def next_self_check(self, now):
        if not self.self_check_on:
            return None
        planned = datetime.combine(now.date(), parse_time(self.self_check_time))
        return planned if planned > now else planned + timedelta(days=1)


def friendly_time(moment, now):
    """ "today 17:00", "tomorrow 09:00" or "Mon 09:00" """
    days = (moment.date() - now.date()).days
    if days == 0:
        return f"today {moment:%H:%M}"
    if days == 1:
        return f"tomorrow {moment:%H:%M}"
    if 1 < days < 7:
        return f"{DAYS[moment.weekday()]} {moment:%H:%M}"
    return f"{DAYS[moment.weekday()]} {moment.day}/{moment.month} {moment:%H:%M}"
