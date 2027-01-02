"""The controller of the desktop app: protection, schedule, tests and history.

The window calls the methods below and reads self.events. Three background
threads work here: the keyboard thread (keyboard.py), one that hears when the PC is
locked (session.py) and a clock that checks the schedule. Everything they share is
protected by self.lock. What happens after a detection is decided in lockdown.py.
"""
import math
import queue
import threading
import time
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from src.alert import lock_workstation, log_detection
from src.monitor import WindowCollector, is_detection
from src.service import history
from src.service.keyboard import KeyboardWatcher
from src.service.lockdown import DEMO_SECONDS, UNTIL_UNLOCK, AlertMachine, Gate
from src.service.schedule import friendly_time
from src.service.self_check import run_self_check
from src.service.session import SessionWatcher
from src.service.typing_tests import Recorder

RETRY_SECONDS = 30  # how soon to try the keyboard again after a problem


@dataclass(frozen=True)
class Activity:
    """One line of the live feed."""
    time: datetime
    verdict: str
    confidence: float
    reason: str
    detected: bool
    action: str = ""  # what the app did, also written to History


@dataclass(frozen=True)
class Status:
    # "on", "blocked", "starting", "interrupted", "off", "schedule", "paused" or "problem"
    state: str
    title: str
    detail: str


class Guard:
    """Messages in self.events are (kind, value):

    ("activity", Activity)  a typing window was checked
    ("alert", Activity)     show a warning, and call popup_failed() if that is impossible
    ("released", text)      the keyboard works again, close the warning
    ("notice", text)        something the user should know
    ("self_check", result)  a self-check finished
    """

    def __init__(self, store, classifier, make_watcher=KeyboardWatcher, clock=datetime.now,
                 timer=time.monotonic, lock_pc=lock_workstation, make_session=SessionWatcher,
                 gate=None):
        self.store, self.classifier = store, classifier
        self.make_watcher, self.clock, self.timer = make_watcher, clock, timer
        self.lock_pc = lock_pc
        self.settings = store.load()
        self.events = queue.SimpleQueue()
        self.lock = threading.RLock()
        self.closing = threading.Event()

        self.manual = None          # True or False while a button overrules the schedule
        self.manual_until = None    # when the schedule takes over again, None means never
        self.paused_until = None
        self.self_check_from = None  # a new check time that has passed today waits a day

        self.gate = gate or Gate()
        self.alerts = AlertMachine(self.gate, timer)
        self.session = make_session(self.on_session)

        self.watcher = None
        self.can_block = False
        self.interrupted = False    # the hook was lost and is being made again
        self.ready = False          # True once the keyboard is really being heard
        self.problem = ""
        self.retry_at = float("-inf")
        self.protecting = False
        self.recorder = None
        self.collector = None

        self.counts = {"HUMAN": 0, "AUTOMATED": 0}
        self.last_detection = self.find_last_detection()
        self.log_works = True
        self.report_notices()

    # --- starting and stopping -------------------------------------------------

    def run(self):
        """Start the clock and listen for locking and unlocking."""
        self.session.start()
        threading.Thread(target=self.run_clock, name="schedule", daemon=True).start()

    def run_clock(self):
        while not self.closing.is_set():
            try:
                self.tick()
                self.self_check_if_due()
            except Exception as error:  # the schedule must go on after any surprise
                self.events.put(("notice", f"The schedule had a problem and will try again. "
                                           f"({type(error).__name__})"))
                self.closing.wait(RETRY_SECONDS)
            self.closing.wait(0.5)

    def close(self):
        self.closing.set()
        self.gate.open()  # first of all, and without waiting for anything
        self.session.stop()
        with self.lock:
            self.recorder, self.protecting = None, False
            self.stop_watcher()

    def start(self):
        self.overrule(True)

    def stop(self):
        self.overrule(False)

    def overrule(self, wanted):
        """Start or Stop was pressed. It counts until the schedule's next change."""
        with self.lock:
            now = self.clock()
            if not wanted:
                self.release("Protection was stopped.")
            self.paused_until = None
            self.retry_at = float("-inf")
            same = self.settings.schedule.wants_protection(now) == wanted
            self.manual = None if same else wanted
            self.manual_until = None if same else self.settings.schedule.next_change(now)
            self.tick()

    def pause(self, minutes=15):
        with self.lock:
            if self.wants_protection(self.clock()) and not self.alerts.blocked:
                self.paused_until = self.clock() + timedelta(minutes=minutes)
                self.tick()

    def wants_protection(self, now):
        if self.paused_until is not None and now < self.paused_until:
            return False
        if self.manual is not None:
            return self.manual
        return self.settings.schedule.wants_protection(now)

    def tick(self):
        """Look at the clock and make the keyboard thread match what is wanted."""
        with self.lock:
            if self.closing.is_set():
                return
            now = self.clock()
            if self.paused_until is not None and now >= self.paused_until:
                self.paused_until = None
            if self.manual_until is not None and now >= self.manual_until:
                self.manual = self.manual_until = None
            self.watch_block()

            wanted = self.wants_protection(now)
            if wanted and not self.protecting:
                self.collector = WindowCollector(self.settings.check_whole_burst)
            self.protecting = wanted
            # A schedule that ends must not end a block, so the hook stays for that too.
            needed = wanted or self.recorder is not None or self.alerts.blocked
            if needed and self.watcher is None and self.timer() >= self.retry_at:
                self.start_watcher()
            elif not needed:
                self.stop_watcher()
                self.problem = ""

    def start_watcher(self):
        watcher = self.make_watcher(
            self.on_event, lambda can_block: self.on_ready(watcher, can_block),
            lambda: self.on_interrupted(watcher),
            lambda message: self.on_failure(watcher, message), self.gate)
        watcher.pc_locked = self.alerts.pc_locked
        self.watcher, self.ready, self.interrupted = watcher, False, False
        watcher.start()

    def stop_watcher(self):
        if self.watcher is not None:
            self.watcher.stop()
        self.watcher, self.ready = None, False

    def on_ready(self, watcher, can_block):
        with self.lock:
            if watcher is self.watcher:
                self.ready, self.can_block = True, can_block
                self.interrupted, self.problem = False, ""

    def on_interrupted(self, watcher):
        with self.lock:
            if watcher is self.watcher:
                self.ready, self.interrupted = False, True

    def on_failure(self, watcher, message):
        with self.lock:
            if watcher is not self.watcher:
                return
            self.watcher, self.ready, self.interrupted = None, False, False
            self.retry_at = self.timer() + RETRY_SECONDS
            is_new, self.problem = not self.problem, message
        if is_new:
            self.events.put(("notice", message))

    def is_listening(self):
        return self.ready

    # --- what the window shows ---------------------------------------------------

    def status(self):
        with self.lock:
            now, schedule = self.clock(), self.settings.schedule
            change = schedule.next_change(now)
            until = friendly_time(change, now) if change else None
            if self.alerts.blocked and self.ready:
                return Status("blocked", "Keyboard blocked", self.block_text())
            if self.paused_until is not None and now < self.paused_until:
                return Status("paused", "Paused",
                              f"Protection comes back at {self.paused_until:%H:%M}.")
            if self.wants_protection(now):
                if self.problem:
                    return Status("problem", "Protection off", self.problem)
                if self.interrupted:
                    return Status("interrupted", "Protection interrupted, restarting...",
                                  "Windows dropped the keyboard connection. It is being "
                                  "made again.")
                if not self.ready:
                    return Status("starting", "Starting...", "Connecting to the keyboard.")
                if self.manual:
                    detail = ("Started by you. " + (f"The schedule takes over {until}." if until
                                                    else "It stays on until you stop it."))
                else:
                    detail = f"On by schedule until {until}." if until else "Always on."
                wait = self.alerts.cooldown_left()
                if wait:
                    detail += f" The next warning can appear in {math.ceil(wait)} s."
                return Status("on", "Protected", detail)
            if self.manual is False:
                return Status("off", "Protection off", "Stopped by you. " + (
                    f"The schedule takes over {until}." if until
                    else "Press Start to turn it on."))
            if schedule.mode == "windows":
                return Status("schedule", "Paused by schedule",
                              f"Next start: {until}." if until
                              else "No protection times are set. Add one on the Schedule page.")
            return Status("off", "Protection off", "Press Start to turn it on.")

    def block_text(self):
        """How the block ends, with the time that is left."""
        if self.alerts.demo:
            return f"Demo. The keyboard works again in {self.countdown()}."
        if self.alerts.pc_locked:
            return "The PC is locked. The keyboard works again after you unlock it."
        how = "Lock the PC and unlock it again to use the keyboard."
        if self.alerts.block_ends == UNTIL_UNLOCK:
            return how
        return f"{how} It is released by itself in {self.countdown()}."

    def countdown(self):
        seconds = math.ceil(self.alerts.seconds_left())
        return f"{seconds // 60}:{seconds % 60:02}" if seconds >= 60 else f"{seconds} s"

    def find_last_detection(self):
        try:
            detections, _ = history.read_log(self.store.log_path)
        except OSError:
            return None
        return next((d.time for d in detections if d.verdict == "AUTOMATED"), None)

    def report_notices(self):
        while self.store.notices:
            self.events.put(("notice", self.store.notices.pop(0)))

    # --- typing ------------------------------------------------------------------

    def on_event(self, kind, t):
        """A press or release. Called on the keyboard thread."""
        with self.lock:
            try:
                if self.recorder is not None and self.recorder.accepts():
                    self.recorder.feed(kind, t)
                elif self.alerts.demo:
                    pass  # trying out the demo is not an attack
                elif self.protecting and kind == "release":
                    self.collector.release(t)
                elif self.protecting:
                    window = self.collector.press(t)
                    if window is not None:
                        self.handle(self.classifier.classify(*window))
            except ValueError:  # timings the model cannot use, skip this window
                self.collector = WindowCollector(self.settings.check_whole_burst)

    def handle(self, verdict):
        """Answer, count and log one verdict. Blocking comes first, because every
        millisecond lets more keys through."""
        detected = is_detection(verdict, self.settings.min_confidence)
        activity = Activity(self.clock(), verdict.label, verdict.confidence,
                            verdict.reason, detected)
        show = False
        if detected:
            show, action = self.respond(activity)
            activity = replace(activity, action=action)
            self.last_detection = activity.time
        self.counts[verdict.label] += 1
        if detected or self.settings.log_human_verdicts:
            self.write_log(verdict, activity.action)
        self.events.put(("activity", activity))
        if show:
            self.events.put(("alert", activity))

    def respond(self, activity):
        """Returns (open a popup now, what was done in a few words)."""
        if self.settings.response == "log_only":
            return False, "history only"
        answer = self.alerts.detection(activity, self.block_seconds())
        if self.alerts.blocked:
            action = "keyboard blocked"
        else:
            action = {"show": "warning", "open": "warning already open",
                      "later": "warning after a short wait"}[answer]
        if answer == "show" and self.settings.response == "lock":
            if self.lock_pc():
                action += ", PC locked"
            else:
                self.events.put(("notice", "Windows did not lock the PC."))
        return answer == "show", action

    def block_seconds(self):
        """How long a block may last, or None if this PC or the settings do not allow one."""
        if not (self.settings.block_keyboard and self.can_block and self.ready):
            return None
        if self.settings.max_block_minutes:
            return self.settings.max_block_minutes * 60
        # "Until unlock" is only safe if Windows tells us about the unlocking.
        return UNTIL_UNLOCK if self.session.works else 10 * 60

    def would_block(self):
        return self.settings.block_keyboard and self.settings.response != "log_only"

    def write_log(self, verdict, action):
        try:
            self.store.folder.mkdir(parents=True, exist_ok=True)
            log_detection(self.store.log_path, verdict, action)
            self.log_works = True
        except OSError as error:  # a full disk must not stop the warning
            if self.log_works:
                self.events.put(("notice", "Detections could not be saved to History. "
                                           f"({error.strerror})"))
            self.log_works = False

    def popup_closed(self):
        """A popup without a block was closed, by whichever button."""
        with self.lock:
            self.alerts.popup_closed()

    def popup_failed(self, error):
        """The popup could not be shown. The tray and the main window tell the user."""
        self.store.log_error("The warning could not be shown", error)
        with self.lock:
            self.alerts.popup_failed()

    # --- keyboard block ------------------------------------------------------------

    def release(self, why):
        """End a block for any reason. Returns True if there was one."""
        self.gate.open()  # before waiting for the lock, so this always works at once
        with self.lock:
            if not self.alerts.release():
                return False
            # Keys pressed during the block must not cause the next one.
            self.collector = WindowCollector(self.settings.check_whole_burst)
            self.events.put(("released", f"The keyboard works again. {why}"))
            return True

    def unblock_now(self):
        """From the tray menu."""
        self.release("You unblocked it.")
        self.tick()

    def ignore_block(self):
        """From the popup, only if the settings allow it."""
        if self.settings.allow_ignore or self.alerts.demo:
            self.release("You ended the block.")

    def start_demo(self):
        """Block the keyboard for a few seconds to show what it does. Returns True if it
        started. It needs a running hook, so protection must be on."""
        with self.lock:
            if not (self.ready and self.can_block and not self.alerts.blocked
                    and not self.alerts.popup_open and self.recorder is None):
                return False
            self.alerts.block(DEMO_SECONDS, demo=True)
            self.alerts.popup_open = True
            self.events.put(("alert", Activity(self.clock(), "DEMO", 1.0, "lockdown demo", False)))
            return True

    def watch_block(self):
        """Called twice a second: the time limit, and messages Windows did not deliver."""
        if self.alerts.timed_out():
            self.release("The demo is over." if self.alerts.demo
                         else "The maximum block time was reached.")
        # Give Windows a moment after the message, so its answer is not an old one.
        settled = not self.alerts.pc_locked or self.timer() > self.alerts.locked_at + 3
        if (self.alerts.blocked or self.alerts.pc_locked) and settled:
            locked = self.session.is_locked()
            if locked is not None and locked != self.alerts.pc_locked:
                self.on_session("locked" if locked else "unlocked")
        waiting = self.alerts.take_waiting()
        if waiting is not None:
            self.events.put(("alert", waiting))

    def on_session(self, word):
        """"locked", "unlocked", "connected" or "resumed". Called on the session thread."""
        if word == "locked":
            self.gate.open()
        with self.lock:
            if word == "locked":
                self.alerts.session_locked()
            elif word == "unlocked":
                self.alerts.pc_locked = False
                self.release("You unlocked the PC.")
                self.collector = WindowCollector(self.settings.check_whole_burst)
            if self.watcher is not None:
                self.watcher.pc_locked = self.alerts.pc_locked
                if word != "locked":
                    self.watcher.check()

    # --- tests and self-check ------------------------------------------------------

    def begin_test(self, accepts):
        """Send typing in the test box to a test instead of the live protection, so a
        test can never lock the PC or appear in History. Typing anywhere else is still
        protected."""
        with self.lock:
            self.recorder = Recorder(self.classifier.classify, self.settings.min_confidence,
                                     self.settings.check_whole_burst, accepts,
                                     self.would_block())
            self.retry_at = float("-inf")
            self.tick()
            return self.recorder

    def end_test(self):
        with self.lock:
            self.recorder = None
            self.collector = WindowCollector(self.settings.check_whole_burst)
            self.tick()

    def last_self_check(self):
        times = (self.settings.last_self_check_time(), self.self_check_from)
        return max((t for t in times if t is not None), default=None)

    def self_check_if_due(self):
        if self.settings.schedule.self_check_due(self.clock(), self.last_self_check()):
            self.self_check()

    def self_check(self):
        result = run_self_check(self.classifier, self.settings.min_confidence)
        self.update(last_self_check=self.clock().isoformat(timespec="seconds"),
                    last_self_check_result=result.summary)
        self.self_check_from = self.clock()  # also counts when saving failed
        self.events.put(("self_check", result))
        return result

    # --- settings and history --------------------------------------------------------

    def update(self, **changes):
        """Change and save settings. Raises ValueError if one is not valid."""
        with self.lock:
            settings = replace(self.settings, **changes)
            if "schedule" in changes:
                old, new = self.settings.schedule, settings.schedule
                if (old.mode, old.windows) != (new.mode, new.windows):
                    self.manual = self.manual_until = None  # the new schedule starts now
                if (old.self_check_on, old.self_check_time) != (
                        new.self_check_on, new.self_check_time):
                    self.self_check_from = self.clock()
            self.settings = settings
            saved = self.store.save(settings)
            self.report_notices()
            self.tick()
            return saved

    def read_history(self):
        with self.lock:
            return history.read_log(self.store.log_path)

    def clear_history(self):
        with self.lock:
            history.clear_log(self.store.log_path)
            self.last_detection = None
