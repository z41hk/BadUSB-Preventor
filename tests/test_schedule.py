from datetime import datetime, timedelta

import pytest

from src.service.schedule import Schedule, TimeWindow, friendly_time, parse_time

MON = datetime(2027, 1, 4)  # a Monday
WEEK = tuple(range(7))


def at(day, clock):
    """at(0, "09:00") is Monday 09:00, at(7, ...) is the Monday after."""
    return datetime.combine(MON + timedelta(days=day), parse_time(clock))


def windows(*items):
    return Schedule("windows", [TimeWindow(*item) for item in items])


@pytest.mark.parametrize("now, expected", [
    (at(0, "08:59"), False), (at(0, "09:00"), True), (at(0, "16:59"), True),
    (at(0, "17:00"), False), (at(5, "10:00"), False)])
def test_daytime_window(now, expected):
    schedule = windows(((0, 1, 2, 3, 4), "09:00", "17:00"))
    assert schedule.wants_protection(now) is expected


@pytest.mark.parametrize("now, expected", [
    (at(4, "21:59"), False), (at(4, "22:00"), True), (at(5, "00:00"), True),
    (at(5, "05:59"), True), (at(5, "06:00"), False),
    (at(4, "03:00"), False),   # early Friday belongs to Thursday, which is not chosen
    (at(5, "22:30"), False)])
def test_window_across_midnight_belongs_to_the_day_it_starts(now, expected):
    assert windows(((4,), "22:00", "06:00")).wants_protection(now) is expected


def test_sunday_night_runs_into_monday():
    schedule = windows(((6,), "23:00", "01:00"))
    assert schedule.wants_protection(at(7, "00:30"))
    assert schedule.next_change(at(7, "00:30")) == at(7, "01:00")


def test_window_ending_at_midnight():
    schedule = windows(((0,), "20:00", "00:00"))
    assert schedule.wants_protection(at(0, "23:59"))
    assert not schedule.wants_protection(at(1, "00:00"))


def test_same_start_and_end_means_24_hours():
    schedule = windows(((0,), "08:00", "08:00"))
    assert schedule.wants_protection(at(1, "07:59"))
    assert schedule.next_change(at(0, "12:00")) == at(1, "08:00")


def test_next_change_goes_to_start_then_end_then_next_week():
    schedule = windows(((0,), "09:00", "17:00"))
    assert schedule.next_change(at(0, "08:00")) == at(0, "09:00")
    assert schedule.next_change(at(0, "09:00")) == at(0, "17:00")
    assert schedule.next_change(at(0, "17:00")) == at(7, "09:00")


def test_next_changes_shows_a_stop_and_a_start():
    schedule = windows(((0,), "09:00", "17:00"))
    assert schedule.next_changes(at(0, "10:00")) == [(at(0, "17:00"), False),
                                                     (at(7, "09:00"), True)]
    assert Schedule().next_changes(at(0, "10:00")) == []


def test_touching_and_overlapping_windows_count_as_one():
    schedule = windows(((0,), "09:00", "12:00"), ((0,), "12:00", "14:00"),
                       ((0,), "13:00", "18:00"))
    assert schedule.next_change(at(0, "10:00")) == at(0, "18:00")


def test_schedules_without_any_change():
    now = at(0, "10:00")
    assert Schedule("always").wants_protection(now)
    assert not Schedule("off").wants_protection(now)
    assert not windows().wants_protection(now)
    all_week = windows((WEEK, "00:00", "00:00"))
    assert all_week.wants_protection(now)
    for schedule in (Schedule("always"), Schedule("off"), windows(), all_week):
        assert schedule.next_change(now) is None


@pytest.mark.parametrize("bad", ["", "9", "24:00", "12:60", "ab:cd", "9:5", "-1:00", None])
def test_bad_times_give_a_friendly_error(bad):
    with pytest.raises(ValueError, match="24-hour time"):
        parse_time(bad)


@pytest.mark.parametrize("days", [(), (7,), (-1,), (True,)])
def test_bad_days_are_refused(days):
    with pytest.raises(ValueError):
        TimeWindow(days, "09:00", "10:00")


def test_times_are_stored_in_one_form_and_described():
    assert TimeWindow((1, 0, 1), "9:00", "17:00") == TimeWindow((0, 1), "09:00", "17:00")
    assert TimeWindow((0, 1, 2, 3, 4), "9:00", "17:00").describe() == "Mon to Fri, 09:00 to 17:00"
    assert TimeWindow(WEEK, "22:00", "6:00").describe() == "Every day, 22:00 to 06:00 (next day)"


def test_self_check_runs_once_a_day_and_catches_up():
    schedule = Schedule(self_check_on=True, self_check_time="12:00")
    assert not schedule.self_check_due(at(0, "11:59"), None)
    assert schedule.self_check_due(at(0, "12:00"), None)
    assert schedule.self_check_due(at(0, "18:00"), at(-1, "12:00"))  # app was closed at 12:00
    assert not schedule.self_check_due(at(0, "18:00"), at(0, "12:00"))
    assert not Schedule().self_check_due(at(0, "18:00"), None)
    assert schedule.next_self_check(at(0, "11:00")) == at(0, "12:00")
    assert schedule.next_self_check(at(0, "12:00")) == at(1, "12:00")


def test_friendly_time():
    now = at(0, "10:00")
    assert friendly_time(at(0, "17:00"), now) == "today 17:00"
    assert friendly_time(at(1, "09:00"), now) == "tomorrow 09:00"
    assert friendly_time(at(4, "09:00"), now) == "Fri 09:00"
    assert friendly_time(at(7, "09:00"), now) == "Mon 11/1 09:00"
