import json
import threading
from datetime import datetime, timedelta

import pytest

from src.classifier import Classifier, Verdict
from src.service.guard import RETRY_SECONDS, Guard
from src.service.lockdown import Gate
from src.service.schedule import Schedule, TimeWindow
from src.service.settings import Settings, SettingsStore

BOT = Verdict("AUTOMATED", 0.99, "keys released too quickly", [])
MONDAY_NOON = datetime(2027, 1, 4, 12)
OFFICE = Schedule("windows", [TimeWindow((0, 1, 2, 3, 4), "09:00", "17:00")])


class FakeWatcher:
    """A keyboard that only does what the test says."""
    works = True
    can_block = True
    made = []

    def __init__(self, on_event, on_ready, on_interrupted, on_failure, gate):
        self.on_event, self.on_ready, self.on_failure = on_event, on_ready, on_failure
        self.on_interrupted, self.gate = on_interrupted, gate
        self.running, self.checks, self.pc_locked = False, 0, False
        FakeWatcher.made.append(self)

    def start(self):
        self.running = True
        self.on_ready(FakeWatcher.can_block) if FakeWatcher.works else self.on_failure("no keyboard")

    def stop(self):
        self.running = False

    def check(self):
        self.checks += 1

    def type(self, keys, delay=0.01, hold=0.002, start=0.0):
        for i in range(keys):
            self.on_event("press", start + i * delay)
            self.on_event("release", start + i * delay + hold)


class FakeSession:
    works, locked = True, None

    def __init__(self, on_change): pass
    def start(self): pass
    def stop(self): pass
    def is_locked(self): return self.locked


class World:
    """A guard with a made-up clock, keyboard and lock screen."""

    def __init__(self, folder, **settings):
        FakeWatcher.works, FakeWatcher.made = True, []
        settings = {"block_keyboard": False, **settings}  # test_lockdown.py switches it on
        self.now, self.seconds, self.locks = MONDAY_NOON, 0.0, 0
        self.store = SettingsStore(folder / "data", folder)
        self.store.save(Settings(**settings))
        self.guard = Guard(self.store, Classifier.load(), FakeWatcher, lambda: self.now,
                           lambda: self.seconds, self.lock_pc, FakeSession,
                           Gate(lambda: self.seconds + 1))
        self.gate, self.session = self.guard.gate, self.guard.session
        self.guard.tick()

    def lock_pc(self):
        self.locks += 1
        return True

    def later(self, **time):
        self.now += timedelta(**time)
        self.seconds += timedelta(**time).total_seconds()
        self.guard.tick()
        self.guard.self_check_if_due()

    @property
    def keyboard(self):
        return FakeWatcher.made[-1]

    @property
    def state(self):
        return self.guard.status().state

    def events(self, kind):
        found = []
        while not self.guard.events.empty():
            name, value = self.guard.events.get()
            if name == kind:
                found.append(value)
        return found


@pytest.fixture
def world(tmp_path):
    yield lambda **settings: World(tmp_path, **settings)
    FakeWatcher.can_block = True


def test_always_on_starts_protected_and_stop_stays_off(world):
    w = world()
    assert w.state == "on" and w.keyboard.running
    w.guard.stop()
    assert w.state == "off" and not w.keyboard.running
    w.later(days=2)
    assert w.state == "off"
    w.guard.start()
    assert w.state == "on"


def test_off_mode_leaves_it_to_the_button(world):
    w = world(schedule=Schedule("off"))
    assert w.state == "off" and FakeWatcher.made == []
    w.guard.start()
    w.later(days=2)
    assert w.state == "on"


def test_schedule_turns_protection_on_and_off(world):
    w = world(schedule=OFFICE)
    assert w.state == "on" and "today 17:00" in w.guard.status().detail
    w.later(hours=5)
    assert w.state == "schedule" and not w.keyboard.running
    assert "tomorrow 09:00" in w.guard.status().detail
    w.later(hours=16)
    assert w.state == "on"


def test_buttons_overrule_the_schedule_until_its_next_change(world):
    w = world(schedule=OFFICE)
    w.guard.stop()
    w.later(hours=4, minutes=59)
    assert w.state == "off"
    w.later(hours=16, minutes=1)        # Tuesday 09:00
    assert w.state == "on"
    w.later(hours=9)                    # Tuesday 18:00
    w.guard.start()
    assert w.state == "on" and "takes over tomorrow 09:00" in w.guard.status().detail
    w.guard.stop()
    assert w.state == "schedule"        # back to what the schedule wanted anyway


def test_pause_ends_by_itself_and_start_ends_it_early(world):
    w = world()
    w.guard.pause(15)
    assert w.state == "paused" and "12:15" in w.guard.status().detail
    w.later(minutes=14)
    assert w.state == "paused"
    w.later(minutes=1)
    assert w.state == "on"
    w.guard.pause()
    w.guard.start()
    assert w.state == "on"
    w.guard.stop()
    w.guard.pause()                     # nothing to pause
    assert w.state == "off"


def test_changing_the_schedule_takes_effect_at_once(world):
    w = world()
    w.guard.stop()
    w.guard.update(schedule=OFFICE)
    assert w.state == "on"
    w.guard.update(schedule=Schedule("windows"))
    assert w.state == "schedule" and "No protection times" in w.guard.status().detail
    assert SettingsStore(w.store.folder).load().schedule == Schedule("windows")
    with pytest.raises(ValueError):
        w.guard.update(response="explode")
    assert w.guard.settings.response == "popup_lock"


def test_never_says_protected_without_a_keyboard(world):
    w = world(schedule=Schedule("off"))
    FakeWatcher.works = False
    w.guard.start()
    assert w.state == "problem" and w.guard.status().title == "Protection off"
    assert w.events("notice") == ["no keyboard"]
    w.later(seconds=1)
    assert len(FakeWatcher.made) == 1   # not again at once
    w.later(seconds=RETRY_SECONDS)
    assert len(FakeWatcher.made) == 2 and w.events("notice") == []  # told only once
    FakeWatcher.works = True
    w.guard.start()
    assert w.state == "on"


def test_a_keyboard_that_dies_is_noticed(world):
    w = world()
    w.keyboard.on_failure("gone")
    assert w.state == "problem"
    w.later(seconds=RETRY_SECONDS)
    assert w.state == "on"
    FakeWatcher.made[0].on_failure("late news from the old one")
    assert w.state == "on"


def test_detection_is_counted_logged_and_warned_once(world):
    w = world()
    w.keyboard.type(63)
    assert w.guard.counts == {"HUMAN": 0, "AUTOMATED": 3}
    assert w.guard.last_detection == w.now
    assert len(w.guard.read_history()[0]) == 3
    assert len(w.events("alert")) == 1 and w.locks == 0
    w.guard.popup_closed()
    w.keyboard.type(21, start=10)
    assert w.events("alert") == []      # within 3 seconds of closing the warning
    w.later(seconds=3)
    assert len(w.events("alert")) == 1  # it was not forgotten


def test_human_typing_is_counted_and_only_logged_when_asked(world):
    w = world()
    human = Verdict("HUMAN", 0.95, "has long pauses", [])
    w.guard.handle(human)
    assert w.guard.counts["HUMAN"] == 1 and w.guard.read_history() == ([], 0)
    w.guard.update(log_human_verdicts=True)
    w.guard.handle(human)
    assert len(w.guard.read_history()[0]) == 1
    assert w.events("alert") == []


@pytest.mark.parametrize("response, alerts, locks", [
    ("popup", 1, 0), ("popup_lock", 1, 0), ("lock", 1, 1), ("log_only", 0, 0)])
def test_responses(world, response, alerts, locks):
    w = world(response=response)
    w.guard.handle(BOT)
    assert (len(w.events("alert")), w.locks) == (alerts, locks)
    assert len(w.guard.read_history()[0]) == 1


def test_sensitivity_decides_what_is_a_detection(world):
    w = world()
    unsure = Verdict("AUTOMATED", 0.6, "", [])
    w.guard.handle(unsure)
    assert w.events("alert") == []
    w.guard.update(min_confidence=0.5)
    w.guard.handle(unsure)
    assert len(w.events("alert")) == 1


def test_a_log_problem_is_told_once_and_the_warning_still_appears(world):
    w = world()
    w.store.log_path.mkdir(parents=True)  # a folder where the file should be
    w.guard.handle(BOT)
    w.guard.handle(BOT)
    messages = []
    while not w.guard.events.empty():
        messages.append(w.guard.events.get()[0])
    assert messages.count("notice") == 1 and messages.count("alert") == 1


def test_a_test_never_locks_the_pc_or_enters_history(world):
    w = world(response="lock", schedule=Schedule("off"))
    recorder = w.guard.begin_test(lambda: True)
    assert w.guard.is_listening() and w.state == "off"
    w.keyboard.type(42)
    w.guard.end_test()
    assert [v.label for v in recorder.verdicts] == ["AUTOMATED"] * 2
    assert w.locks == 0 and w.guard.read_history() == ([], 0)
    assert w.guard.counts["AUTOMATED"] == 0
    assert not w.keyboard.running       # protection was off before the test


def test_typing_outside_the_test_box_is_still_protected(world):
    w = world()
    recorder = w.guard.begin_test(lambda: False)
    w.keyboard.type(21)
    assert recorder.presses == 0 and len(w.events("alert")) == 1


def test_scheduled_self_check(world):
    w = world()
    w.guard.update(schedule=Schedule(self_check_on=True, self_check_time="11:00"))
    w.later(minutes=1)
    assert w.events("self_check") == []  # 11:00 had passed when it was chosen
    w.later(hours=23)
    (result,) = w.events("self_check")
    assert result.passed and len(result.lines) == 4
    assert w.guard.settings.last_self_check_result == "PASS"
    w.later(minutes=1)
    assert w.events("self_check") == []


def test_self_check_fails_when_the_model_cannot_warn(world):
    w = world()
    w.guard.classifier.classify = lambda *window: Verdict("HUMAN", 1.0, "", [])
    assert not w.guard.self_check().passed


def test_clear_history(world):
    w = world()
    w.guard.handle(BOT)
    w.guard.clear_history()
    assert w.guard.read_history() == ([], 0) and w.guard.last_detection is None


def test_nothing_about_keys_or_timing_is_stored(world):
    w = world(log_human_verdicts=True)
    w.keyboard.type(21)
    assert w.store.log_path.read_text().splitlines()[0] == "timestamp,verdict,confidence,reason,action"
    assert {p.name for p in w.store.folder.iterdir()} == {"settings.json", "badusb_guard_log.csv"}
    assert "schedule" in json.loads(w.store.path.read_text())


def test_the_clock_thread_ends_and_close_stops_the_keyboard(world):
    w = world()
    w.guard.run()
    w.guard.close()
    for thread in threading.enumerate():
        if thread.name == "schedule":
            thread.join(2)
            assert not thread.is_alive()
    assert not w.keyboard.running
