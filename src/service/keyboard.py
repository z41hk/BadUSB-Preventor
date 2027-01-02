"""Listen to the keyboard on a background thread, pass on timestamps, and keep it alive.

PRIVACY: on_press and on_release below throw away the key they are given and
keep only the time, exactly like src/monitor.py.
"""
import queue
import threading
import time

from src.service.keyboard_hook import LastInput, make_hook

HOOK_PROBLEM = ("Windows did not let BadUSB Guard listen to the keyboard. Close other "
                "programs that control the keyboard, check your antivirus, then press Start.")
WATCHDOG_SECONDS = 30


class HookLost(Exception):
    """Windows removed the hook, or it no longer hears anything."""


class KeyboardWatcher:
    """One listening session. Make a new one to start again.

    on_event(kind, time) gets "press" or "release", on this object's own thread.
    on_ready(can_block) is called each time the keyboard is really being heard.
    on_interrupted() is called when the hook was lost and is being made again.
    on_failure(message) is called if that does not work.
    """

    def __init__(self, on_event, on_ready, on_interrupted, on_failure, gate,
                 make_listener=make_hook, last_input=None):
        self.on_event, self.on_ready = on_event, on_ready
        self.on_interrupted, self.on_failure = on_interrupted, on_failure
        self.gate, self.make_listener = gate, make_listener
        self.last_input = last_input or LastInput()
        self.queue = queue.SimpleQueue()
        self.stopping = threading.Event()
        self.check_wanted = threading.Event()
        self.pc_locked = False      # the test key does not work on the sign-in screen
        self.can_ask = True
        self.thread = threading.Thread(target=self.run, name="keyboard", daemon=True)

    # The hook calls these two on its own thread, so they only queue a timestamp.
    def on_press(self, _key):
        self.queue.put(("press", time.perf_counter()))

    def on_release(self, _key):
        self.queue.put(("release", time.perf_counter()))

    def start(self):
        self.thread.start()

    def stop(self):
        """Ask the thread to end. Does not wait, so a window never freezes."""
        self.stopping.set()

    def check(self):
        """Something happened that can cost us the hook, such as unlocking the PC."""
        self.can_ask = True
        self.check_wanted.set()

    def run(self):
        restarted = False
        while not self.stopping.is_set():
            listener = None
            try:
                listener = self.make_listener(self.on_press, self.on_release, self.gate)
                listener.start()
                listener.wait()
                if restarted and not listener.answers():
                    # A brand new hook is silent as well, so the test key itself does not
                    # work here. Windows did accept the hook, so stop asking.
                    self.can_ask = False
                if not self.stopping.is_set():
                    self.on_ready(listener.can_block)
                self.pass_on_events(listener)
            except HookLost:
                self.on_interrupted()
                if restarted:
                    self.stopping.wait(1)  # it keeps failing, so do not spin
                restarted = True
            except Exception as error:  # many kinds, and none may end the app
                if not self.stopping.is_set():
                    self.on_failure(f"{HOOK_PROBLEM} ({type(error).__name__})")
                return
            finally:
                if listener is not None:
                    listener.stop()

    def pass_on_events(self, listener):
        next_check = time.monotonic() + WATCHDOG_SECONDS
        while not self.stopping.is_set():
            try:
                event = self.queue.get(timeout=0.1)
            except queue.Empty:
                if not listener.is_alive():
                    raise HookLost from None
                due = time.monotonic() >= next_check and self.last_input.is_recent()
                if (due or self.check_wanted.is_set()) and self.can_ask and not self.pc_locked:
                    self.check_wanted.clear()
                    heard = listener.answers()
                    self.last_input.probed()
                    next_check = time.monotonic() + WATCHDOG_SECONDS
                    if not heard and self.queue.empty():
                        raise HookLost from None
                continue
            next_check = time.monotonic() + WATCHDOG_SECONDS  # a real key is proof enough
            self.on_event(*event)
