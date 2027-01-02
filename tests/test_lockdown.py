"""Popup and keyboard block: the state machine, then the whole controller with fakes."""
import pytest

from src.classifier import Verdict
from src.service.lockdown import (
    DEMO_SECONDS, POPUP_COOLDOWN_S, UNTIL_UNLOCK, AlertMachine, Gate, State)
from src.service.schedule import Schedule
from tests.test_guard import BOT, FakeWatcher, world  # noqa: F401  (world is a fixture)


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def machine(clock):
    return AlertMachine(Gate(clock), clock)


# --- the state machine -----------------------------------------------------------------------

def test_every_detection_gets_a_popup_even_in_the_cooldown(machine, clock):
    """The bug of the first test build of the app: 10 silent seconds after every closed popup."""
    for number in range(5):
        assert machine.detection("first", None) == "show"
        assert machine.state is State.ALERT
        machine.popup_closed()
        assert machine.state is State.MONITORING
        assert machine.detection(f"second {number}", None) == "later"
        assert machine.take_waiting() is None
        clock.now += POPUP_COOLDOWN_S
        assert machine.take_waiting() == f"second {number}"
        assert machine.take_waiting() is None
        machine.popup_closed()
        clock.now += POPUP_COOLDOWN_S


def test_block_goes_on_and_off_and_can_come_back_at_once(machine, clock):
    for _ in range(5):
        assert machine.detection("x", 600) == "show"
        assert machine.state is State.ALERT_BLOCKED and machine.gate.is_closed()
        assert machine.detection("x", 600) == "open"
        assert machine.release()
        assert machine.state is State.MONITORING and not machine.gate.is_closed()
        assert not machine.release()


def test_closing_a_popup_cannot_end_a_block(machine):
    machine.detection("x", 600)
    machine.popup_closed()
    assert machine.blocked and machine.gate.is_closed()


def test_a_failed_popup_keeps_the_block_and_the_next_detection_tries_again(machine):
    machine.detection("x", 600)
    machine.popup_failed()
    assert machine.blocked
    assert machine.detection("y", 600) == "show"
    machine.release()
    assert machine.detection("x", None) == "show"
    machine.popup_failed()
    assert machine.detection("y", None) == "show"


def test_a_second_detection_can_block_behind_an_open_popup(machine):
    machine.detection("x", None)
    assert machine.detection("y", 600) == "open"
    assert machine.blocked


def test_a_locked_pc_is_never_blocked(machine):
    machine.detection("x", 600)
    machine.session_locked()
    assert machine.blocked and not machine.gate.is_closed()
    machine.release()
    machine.detection("x", 600)
    assert not machine.blocked and not machine.gate.is_closed()


def test_the_gate_opens_by_itself_when_the_time_is_over(clock):
    gate = Gate(clock)
    assert not gate.is_closed()
    gate.close(60)
    clock.now += 59.9
    assert gate.is_closed() and gate.seconds_left() == pytest.approx(0.1)
    clock.now += 0.2
    assert not gate.is_closed() and gate.seconds_left() == 0
    gate.close(UNTIL_UNLOCK)
    clock.now += 1e9
    assert gate.is_closed()
    gate.open()
    assert not gate.is_closed()


# --- with the controller ------------------------------------------------------------------------

def attack(w, start=0.0):
    w.keyboard.type(21, start=start)


def test_a_detection_blocks_warns_and_is_written_down(world):
    w = world(block_keyboard=True)
    attack(w)
    status = w.guard.status()
    assert (status.state, status.title) == ("blocked", "Keyboard blocked")
    assert "10:00" in status.detail and w.gate.is_closed()
    assert len(w.events("alert")) == 1
    assert w.guard.read_history()[0][0].action == "keyboard blocked"


def test_five_rounds_of_lock_and_unlock(world):
    w = world(block_keyboard=True)
    for number in range(5):
        attack(w, start=number * 10)
        assert w.state == "blocked"
        assert len(w.events("alert")) == 1
        w.guard.on_session("locked")
        assert not w.gate.is_closed()      # the password can be typed
        assert "is locked" in w.guard.status().detail
        w.guard.on_session("unlocked")
        assert w.state == "on" and len(w.events("released")) == 1
        assert w.keyboard.running and w.keyboard.checks == number + 1


def test_the_time_limit_releases_even_if_the_app_hangs(world):
    w = world(block_keyboard=True, max_block_minutes=1)
    attack(w)
    w.seconds += 61                        # nothing in the app runs
    assert not w.gate.is_closed()
    w.guard.tick()
    assert w.state == "on" and "maximum block time" in w.events("released")[0]
    attack(w, start=99)
    assert w.state == "blocked"


def test_the_time_limit_also_works_while_the_pc_is_locked(world):
    w = world(block_keyboard=True, max_block_minutes=1)
    attack(w)
    w.guard.on_session("locked")
    w.later(seconds=61)
    assert not w.guard.alerts.blocked


def test_until_unlock_needs_working_session_messages(world):
    w = world(block_keyboard=True, max_block_minutes=0)
    w.session.works = False
    attack(w)
    w.later(minutes=11)
    assert w.state == "on"
    w.session.works = True
    attack(w, start=99)
    w.later(hours=5)
    assert w.state == "blocked" and "released by itself" not in w.guard.status().detail
    w.guard.on_session("unlocked")
    assert w.state == "on"


def test_missed_lock_and_unlock_messages_are_noticed(world):
    w = world(block_keyboard=True)
    attack(w)
    w.session.locked = True
    w.later(seconds=1)
    assert w.guard.alerts.pc_locked and not w.gate.is_closed()
    w.session.locked = False
    w.later(seconds=5)
    assert w.state == "on"


def test_unblock_now_stop_and_quit_release(world):
    w = world(block_keyboard=True)
    for release in (w.guard.unblock_now, w.guard.stop, w.guard.close):
        w.guard.start()
        w.keyboard.type(21)
        assert w.gate.is_closed()
        release()
        assert not w.gate.is_closed()


def test_ignore_only_works_if_allowed(world):
    w = world(block_keyboard=True)
    attack(w)
    w.guard.ignore_block()
    w.guard.popup_closed()
    assert w.state == "blocked"
    w.guard.update(allow_ignore=True)
    w.guard.ignore_block()
    assert w.state == "on"


def test_schedule_and_pause_cannot_end_a_block(world):
    w = world(block_keyboard=True)
    attack(w)
    w.guard.pause()
    assert w.guard.paused_until is None
    w.guard.update(schedule=Schedule("off"))
    assert w.state == "blocked" and w.keyboard.running
    w.guard.unblock_now()
    assert w.state == "off" and not w.keyboard.running


def test_typing_is_still_seen_while_blocked_but_does_not_block_again_later(world):
    w = world(block_keyboard=True)
    w.keyboard.type(41)                    # 21 keys block, 20 more wait for a verdict
    assert len(w.events("activity")) == 1
    w.keyboard.type(1, start=0.41)
    assert w.guard.counts["AUTOMATED"] == 2
    w.keyboard.type(20, start=0.42)
    w.guard.unblock_now()
    w.keyboard.type(1, start=0.62)
    assert w.state == "on"


@pytest.mark.parametrize("settings, can_block", [
    ({"block_keyboard": False}, True), ({"block_keyboard": True}, False),
    ({"block_keyboard": True, "response": "log_only"}, True)])
def test_no_block_when_it_is_off_or_impossible(world, settings, can_block):
    FakeWatcher.can_block = can_block
    w = world(**settings)
    attack(w)
    assert w.state == "on" and not w.gate.is_closed()


def test_a_test_never_blocks_but_says_it_would_have(world):
    w = world(block_keyboard=True)
    recorder = w.guard.begin_test(lambda: True)
    w.keyboard.type(42)
    assert recorder.would_block and len(recorder.detections()) == 2
    assert not w.gate.is_closed() and w.events("alert") == []


def test_demo_blocks_for_five_seconds_and_is_not_an_attack(world):
    w = world(block_keyboard=True)
    assert w.guard.start_demo()
    assert not w.guard.start_demo()
    assert w.state == "blocked" and "Demo" in w.guard.status().detail
    attack(w)
    assert w.guard.counts["AUTOMATED"] == 0 and w.guard.read_history() == ([], 0)
    w.later(seconds=DEMO_SECONDS)
    assert w.state == "on" and "demo is over" in w.events("released")[0]
    w.guard.stop()
    assert not w.guard.start_demo()


def test_a_popup_problem_is_logged_and_the_next_detection_tries_again(world):
    w = world(block_keyboard=True)
    attack(w)
    w.guard.popup_failed(RuntimeError("no window"))
    assert "RuntimeError: no window" in (w.store.folder / "errors.log").read_text()
    w.events("alert")
    attack(w, start=9)
    assert len(w.events("alert")) == 1


def test_status_is_honest_while_the_hook_is_lost(world):
    w = world()
    w.keyboard.on_interrupted()
    assert w.state == "interrupted" and "restarting" in w.guard.status().title
    w.keyboard.on_ready(True)
    assert w.state == "on"


def test_waking_up_asks_the_hook(world):
    w = world()
    w.guard.on_session("resumed")
    w.guard.on_session("connected")
    assert w.keyboard.checks == 2


def test_lock_response_blocks_and_locks(world):
    w = world(block_keyboard=True, response="lock")
    w.guard.handle(Verdict("AUTOMATED", 0.99, "", []))
    assert w.locks == 1
    assert w.guard.read_history()[0][0].action == "keyboard blocked, PC locked"


def test_without_a_block_the_second_popup_waits_visibly(world):
    w = world()
    w.guard.handle(BOT)
    w.guard.popup_closed()
    w.guard.handle(BOT)
    assert len(w.events("alert")) == 1
    assert "next warning can appear in 3 s" in w.guard.status().detail
    w.later(seconds=3)
    assert len(w.events("alert")) == 1
