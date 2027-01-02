"""The controller of the desktop app: protection, schedule, tests and history.

The window calls the methods below and reads self.events. Two background
threads work here: the keyboard thread (keyboard.py) and a clock that checks the
schedule. Everything they share is protected by self.lock.
"""
import queue
import threading
import time
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from src.alert import lock_workstation, log_detection
from src.monitor import WindowCollector, is_detection
from src.service import history
from src.service.keyboard import KeyboardWatcher
from src.service.schedule import friendly_time
from src.service.self_check import run_self_check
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


@dataclass(frozen=True)
class Status:
    state: str      # "on", "starting", "off", "schedule", "paused" or "problem"
    title: str
    detail: str


class Guard:
    """Messages in self.events are (kind, value):

    ("activity", Activity)  a typing window was checked
    ("alert", Activity)     show a warning
    ("notice", text)        something the user should know
    ("self_check", result)  a self-check finished
    """

    def __init__(self, store, classifier, make_watcher=KeyboardWatcher, clock=datetime.now,
                 timer=time.monotonic, lock_pc=lock_workstation):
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

        self.watcher = None
        self.ready = False          # True once the keyboard is really being heard
        self.problem = ""
        self.retry_at = float("-inf")
        self.protecting = False
        self.recorder = None
        self.collector = None

        self.counts = {"HUMAN": 0, "AUTOMATED": 0}
        self.last_detection = self.find_last_detection()
        self.warning_open = False
        self.quiet_until = float("-inf")
        self.log_works = True
        self.report_notices()

    # --- starting and stopping -------------------------------------------------

    def run(self):
        """Start the clock thread."""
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
            self.paused_until = None
            self.retry_at = float("-inf")
            same = self.settings.schedule.wants_protection(now) == wanted
            self.manual = None if same else wanted
            self.manual_until = None if same else self.settings.schedule.next_change(now)
            self.tick()

    def pause(self, minutes=15):
        with self.lock:
            if self.wants_protection(self.clock()):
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

            wanted = self.wants_protection(now)
            if wanted and not self.protecting:
                self.collector = WindowCollector(self.settings.check_whole_burst)
            self.protecting = wanted
            needed = wanted or self.recorder is not None
            if needed and self.watcher is None and self.timer() >= self.retry_at:
                self.start_watcher()
            elif not needed:
                self.stop_watcher()
                self.problem = ""

    def start_watcher(self):
        watcher = self.make_watcher(
            self.on_event, lambda: self.on_ready(watcher),
            lambda message: self.on_failure(watcher, message))
        self.watcher, self.ready = watcher, False
        watcher.start()

    def stop_watcher(self):
        if self.watcher is not None:
            self.watcher.stop()
        self.watcher, self.ready = None, False

    def on_ready(self, watcher):
        with self.lock:
            if watcher is self.watcher:
                self.ready, self.problem = True, ""

    def on_failure(self, watcher, message):
        with self.lock:
            if watcher is not self.watcher:
                return
            self.watcher, self.ready = None, False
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
            if self.paused_until is not None and now < self.paused_until:
                return Status("paused", "Paused",
                              f"Protection comes back at {self.paused_until:%H:%M}.")
            if self.wants_protection(now):
                if self.problem:
                    return Status("problem", "Protection off", self.problem)
                if not self.ready:
                    return Status("starting", "Starting...", "Connecting to the keyboard.")
                if self.manual:
                    detail = ("Started by you. " + (f"The schedule takes over {until}." if until
                                                    else "It stays on until you stop it."))
                else:
                    detail = f"On by schedule until {until}." if until else "Always on."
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
                elif self.protecting and kind == "release":
                    self.collector.release(t)
                elif self.protecting:
                    window = self.collector.press(t)
                    if window is not None:
                        self.handle(self.classifier.classify(*window))
            except ValueError:  # timings the model cannot use, skip this window
                self.collector = WindowCollector(self.settings.check_whole_burst)

    def handle(self, verdict):
        """Count, log and answer one verdict, in the same way as src/monitor.py."""
        detected = is_detection(verdict, self.settings.min_confidence)
        activity = Activity(self.clock(), verdict.label, verdict.confidence,
                            verdict.reason, detected)
        self.counts[verdict.label] += 1
        if detected:
            self.last_detection = activity.time
        if detected or self.settings.log_human_verdicts:
            self.write_log(verdict)
        self.events.put(("activity", activity))

        response = self.settings.response
        if (not detected or response == "log_only" or self.warning_open
                or self.timer() < self.quiet_until):
            return
        self.warning_open = True
        if response == "lock" and not self.lock_pc():
            self.events.put(("notice", "Windows did not lock the PC."))
        self.events.put(("alert", activity))

    def write_log(self, verdict):
        try:
            self.store.folder.mkdir(parents=True, exist_ok=True)
            log_detection(self.store.log_path, verdict)
            self.log_works = True
        except OSError as error:  # a full disk must not stop the warning
            if self.log_works:
                self.events.put(("notice", "Detections could not be saved to History. "
                                           f"({error.strerror})"))
            self.log_works = False

    def warning_closed(self):
        with self.lock:
            self.warning_open = False
            self.quiet_until = self.timer() + self.settings.alert_cooldown_seconds

    # --- tests and self-check ------------------------------------------------------

    def begin_test(self, accepts):
        """Send typing in the test box to a test instead of the live protection, so a
        test can never lock the PC or appear in History. Typing anywhere else is still
        protected."""
        with self.lock:
            self.recorder = Recorder(self.classifier.classify, self.settings.min_confidence,
                                     self.settings.check_whole_burst, accepts)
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
