"""Listen to the keyboard on a background thread and pass on timestamps.

PRIVACY: on_press and on_release below throw away the key they are given and
keep only the time, exactly like src/monitor.py.
"""
import queue
import sys
import threading
import time

HOOK_PROBLEM = ("Windows did not let BadUSB Guard listen to the keyboard. Close other "
                "programs that control the keyboard, check your antivirus, then press Start.")


def make_listener(on_press, on_release):
    from pynput import keyboard  # imported here so a missing keyboard is a friendly error

    return keyboard.Listener(on_press=on_press, on_release=on_release)


def hook_is_missing(listener):
    """True if Windows refused the keyboard hook.

    pynput does not report this: its listener keeps "running" without a hook, so
    the app would say Protected while hearing nothing. This looks inside pynput,
    so if a later version changes its names we simply cannot tell.
    """
    if sys.platform != "win32":
        return False
    try:
        from pynput._util.win32 import SystemHook

        hooks = SystemHook._HOOKS
    except (ImportError, AttributeError):
        return False
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        hook = hooks.get(listener.ident)
        handle = getattr(hook, "_hook", None)
        if handle:
            return False
        time.sleep(0.02)
    return True


class KeyboardWatcher:
    """One listening session. Make a new one to start again.

    on_event(kind, time) gets "press" or "release", on this object's own thread.
    on_ready() is called once the keyboard is really being heard.
    on_failure(message) is called if that fails or stops by itself.
    """

    def __init__(self, on_event, on_ready, on_failure, make_listener=make_listener):
        self.on_event = on_event
        self.on_ready = on_ready
        self.on_failure = on_failure
        self.make_listener = make_listener
        self.queue = queue.SimpleQueue()
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self.run, name="keyboard", daemon=True)

    # pynput calls these two on its own thread, so they only queue a timestamp.
    def on_press(self, _key):
        self.queue.put(("press", time.perf_counter()))

    def on_release(self, _key):
        self.queue.put(("release", time.perf_counter()))

    def start(self):
        self.thread.start()

    def stop(self):
        """Ask the thread to end. Does not wait, so a window never freezes."""
        self.stopping.set()

    def run(self):
        listener = None
        try:
            listener = self.make_listener(self.on_press, self.on_release)
            listener.start()
            listener.wait()
            if hook_is_missing(listener):
                raise OSError("no keyboard hook")
            if not self.stopping.is_set():
                self.on_ready()
            self.pass_on_events(listener)
        except Exception as error:  # pynput raises many kinds, and none may end the app
            if not self.stopping.is_set():
                self.on_failure(f"{HOOK_PROBLEM} ({type(error).__name__})")
        finally:
            if listener is not None:
                listener.stop()

    def pass_on_events(self, listener):
        while not self.stopping.is_set():
            try:
                event = self.queue.get(timeout=0.1)
            except queue.Empty:
                if not listener.is_alive():
                    raise OSError("the keyboard listener stopped") from None
                continue
            self.on_event(*event)
