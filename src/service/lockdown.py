"""What happens after a detection, as a small state machine. No Windows calls here.

    MONITORING --detection--> ALERT_BLOCKED --unlocked, timeout or unblock now--> MONITORING
    MONITORING --detection, blocking is off--> ALERT --popup closed--> MONITORING

Every way out goes through release() or popup_closed(), so nothing can be left
switched on by one forgotten button.
"""
import time
from enum import Enum

POPUP_COOLDOWN_S = 3   # only after a popup without a block, and never hides a detection
UNTIL_UNLOCK = float("inf")
DEMO_SECONDS = 5


class State(Enum):
    MONITORING = "monitoring"
    ALERT = "alert"                  # popup only, typing still works
    ALERT_BLOCKED = "alert blocked"  # no key press reaches any program


class Gate:
    """Tells the keyboard hook whether to swallow key presses.

    The time limit is stored here and the hook compares it with the clock by
    itself. So the keyboard comes back on time even if the rest of the app hangs.
    """

    def __init__(self, clock=time.perf_counter):
        self.clock = clock
        self.until = 0.0
        self.swallowed = 0  # how many key presses were blocked, never which

    def close(self, seconds):
        self.swallowed = 0
        self.until = self.clock() + seconds

    def open(self):
        self.until = 0.0

    def is_closed(self):
        return self.until > 0 and self.clock() < self.until

    def seconds_left(self):
        return max(self.until - self.clock(), 0.0) if self.until else 0.0


class AlertMachine:
    def __init__(self, gate, clock=time.monotonic):
        self.gate, self.clock = gate, clock
        self.state = State.MONITORING
        self.demo = False
        self.pc_locked, self.locked_at = False, 0.0
        self.popup_open = False
        self.block_ends = 0.0
        self.cooldown_ends = float("-inf")
        self.waiting = None       # a detection that arrived during the cooldown

    @property
    def blocked(self):
        return self.state is State.ALERT_BLOCKED

    def detection(self, detection, block_seconds):
        """Returns "show" (open a popup now), "open" (one is open) or "later".

        block_seconds is None when blocking is off or not possible.
        """
        if block_seconds is not None and not self.blocked and not self.pc_locked:
            self.block(block_seconds)
        if self.popup_open:
            return "open"
        if not self.blocked and self.clock() < self.cooldown_ends:
            self.waiting = detection
            return "later"
        self.show_popup()
        return "show"

    def show_popup(self):
        self.popup_open, self.waiting = True, None
        if not self.blocked:
            self.state = State.ALERT

    def block(self, seconds, demo=False):
        self.state, self.demo = State.ALERT_BLOCKED, demo
        self.block_ends = self.clock() + seconds
        self.gate.close(seconds)

    def release(self):
        """End a block. Returns True if there was one. The popup closes with it, and the
        next detection may warn and block again at once."""
        self.gate.open()  # first and always, whatever the state says
        if not self.blocked:
            return False
        self.state, self.demo, self.popup_open = State.MONITORING, False, False
        return True

    def popup_closed(self):
        """Ignore, X, Lock or Escape closed a popup that had no block."""
        if self.blocked or not self.popup_open:
            return
        self.popup_open, self.state = False, State.MONITORING
        self.cooldown_ends = self.clock() + POPUP_COOLDOWN_S

    def popup_failed(self):
        """The popup could not be shown. A block stays, and the next detection tries again."""
        self.popup_open = False
        if not self.blocked:
            self.state = State.MONITORING

    def session_locked(self):
        """Typing must work on the Windows sign-in screen, whatever happens."""
        self.pc_locked, self.locked_at = True, self.clock()
        self.gate.open()

    def timed_out(self):
        return self.blocked and self.clock() >= self.block_ends

    def take_waiting(self):
        """The detection from the cooldown, once it is over."""
        if self.waiting is None or self.popup_open or self.clock() < self.cooldown_ends:
            return None
        detection = self.waiting
        self.show_popup()
        return detection

    def seconds_left(self):
        return max(self.block_ends - self.clock(), 0.0) if self.blocked else 0.0

    def cooldown_left(self):
        return max(self.cooldown_ends - self.clock(), 0.0)
