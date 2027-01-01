"""Watch keyboard timing and warn when the typing looks automated.

PRIVACY: on_press and on_release below throw away the key they are given and
keep only the time. Timings stay in memory and are never written to disk.
"""
import argparse
import queue
import sys
import time
from collections import deque
from pathlib import Path

import numpy as np

from src.alert import log_detection, respond
from src.classifier import Classifier
from src.config import app_folder, load_config
from src.features import BURST_GAP_S, WINDOW_DELAYS, WINDOW_KEYS
from training.data_generator import VARIANTS, generate_demo_human, generate_window

# Holding a key makes Windows repeat "press" with no "release" in between.
# This many unreleased presses means a held key, not typing.
MAX_UNRELEASED = 6


class WindowCollector:
    """Group press and release times into windows of WINDOW_KEYS presses.

    Keys are never identified. Each release is matched to the oldest press
    that is still open. When two keys overlap this can swap their hold times,
    but the average hold time, which is all the model uses, stays the same.
    """

    def __init__(self, check_whole_burst=True):
        self.check_whole_burst = check_whole_burst
        self.last_press = None
        self.start_burst()

    def start_burst(self):
        self.burst_checked = False
        self.key_is_held = False
        self.held_releases = 0
        self.open_presses = deque()
        self.start_window()

    def start_window(self):
        self.presses = []
        self.holds = []

    def press(self, t):
        """Add a press. Returns (delays, holds) when a window is complete."""
        if self.last_press is not None and t - self.last_press > BURST_GAP_S:
            self.start_burst()
        self.last_press = t
        if self.key_is_held or (self.burst_checked and not self.check_whole_burst):
            return None

        self.open_presses.append(t)
        if len(self.open_presses) > MAX_UNRELEASED:
            self.open_presses.clear()
            self.start_window()
            self.key_is_held, self.held_releases = True, 0
            return None

        self.presses.append(t)
        if len(self.presses) < WINDOW_KEYS:
            return None
        window = (np.diff(self.presses), np.array(self.holds))
        self.start_window()
        self.burst_checked = True
        return window if len(window[1]) else None

    def release(self, t):
        if self.key_is_held:
            # The first release is the held key. A second one means typing again.
            self.held_releases += 1
            if self.held_releases >= 2:
                self.key_is_held = False
        elif self.open_presses:
            self.holds.append(t - self.open_presses.popleft())


def is_detection(verdict, min_confidence):
    return verdict.label == "AUTOMATED" and verdict.confidence >= min_confidence


class Monitor:
    def __init__(self, classifier, config):
        self.classifier = classifier
        self.config = config
        self.collector = WindowCollector(config.check_whole_burst)
        self.events = queue.SimpleQueue()
        self.log_path = app_folder() / config.log_file
        self.popup_open = False
        self.quiet_until = float("-inf")

    # pynput calls these two on its own thread, so they only queue a timestamp.
    def on_press(self, _key):
        self.events.put(("press", time.perf_counter()))

    def on_release(self, _key):
        self.events.put(("release", time.perf_counter()))

    def process_events(self):
        """Handle everything waiting in the queue."""
        while not self.events.empty():
            kind, t = self.events.get()
            if kind == "release":
                self.collector.release(t)
                continue
            window = self.collector.press(t)
            if window is not None:
                self.handle(self.classifier.classify(*window))

    def handle(self, verdict):
        print(f"{time.strftime('%H:%M:%S')}  {verdict.label:<9}  "
              f"{verdict.confidence:.0%}  {verdict.reason}", flush=True)
        detected = is_detection(verdict, self.config.min_confidence)
        if detected or self.config.log_human_verdicts:
            try:
                log_detection(self.log_path, verdict)
            except OSError as error:  # a full or read-only disk must not stop the alert
                print(f"Could not write the log: {error}", file=sys.stderr)
        if not detected or self.popup_open or time.monotonic() < self.quiet_until:
            return
        self.popup_open = True
        try:
            respond(verdict, self.config.response, tick=self.process_events)
        finally:
            self.popup_open = False
            self.quiet_until = time.monotonic() + self.config.alert_cooldown_seconds

    def run(self):
        from pynput import keyboard  # imported here so --simulate never needs it

        print(f"BadUSB Guard is running. Response: {self.config.response}. "
              "Press Ctrl+C here to stop.")
        print("Only key timing is used. The keys you press are never recorded.", flush=True)
        with keyboard.Listener(on_press=self.on_press, on_release=self.on_release) as listener:
            try:
                while listener.running:
                    self.process_events()
                    time.sleep(0.05)
            except KeyboardInterrupt:
                print("Stopped.")
                return
            listener.join()  # shows the error if the keyboard hook failed


def replay(delays, holds):
    """Send generated timings through the same collector as real typing."""
    presses = np.concatenate([[0.0], np.cumsum(delays[:WINDOW_DELAYS])])
    events = [(t, "press") for t in presses]
    events += [(t + hold, "release") for t, hold in zip(presses, holds)]
    collector, window = WindowCollector(), None
    for t, kind in sorted(events):
        if kind == "release":
            collector.release(t)
        else:
            window = collector.press(t) or window
    return window


def simulate(classifier, samples, seed, min_confidence):
    """Classify generated typing, so the program can be shown without hardware."""
    rng = np.random.default_rng(seed)
    print("SIMULATION: every sample below is generated, none is real typing.\n")
    print(f"{'generated as':<14}{'verdict':<11}{'confidence':<12}{'alert':<7}reason")
    example = None
    for kind in ("demo-human", *VARIANTS):
        for _ in range(samples):
            timings = (generate_demo_human(rng) if kind == "demo-human"
                       else generate_window(kind, rng))
            verdict = classifier.classify(*replay(*timings))
            print(f"{kind:<14}{verdict.label:<11}{verdict.confidence:<12.0%}"
                  f"{'yes' if is_detection(verdict, min_confidence) else 'no':<7}{verdict.reason}")
            if example is None and is_detection(verdict, min_confidence):
                example = verdict
    if example:
        print("\nHow the tree decided on the first sample that caused an alert:")
        for rule in example.path:
            print(f"  {rule}")
    return example


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="badusb-guard", description="Detect BadUSB devices by how they type.")
    parser.add_argument("--simulate", action="store_true",
                        help="classify generated samples instead of watching the keyboard")
    parser.add_argument("--samples", type=int, default=3,
                        help="samples of each kind in --simulate (default 3)")
    parser.add_argument("--seed", type=int, default=None,
                        help="give --simulate the same samples every time")
    parser.add_argument("--popup", action="store_true",
                        help="with --simulate, also show the warning window once")
    parser.add_argument("--config", type=Path, help="use another config file")
    args = parser.parse_args(argv)
    if args.samples < 1:
        parser.error("--samples must be at least 1")

    try:
        config = load_config(args.config)
    except (OSError, ValueError, TypeError) as error:
        print(f"Problem with the config file: {error}", file=sys.stderr)
        return 2
    classifier = Classifier.load()
    if args.simulate:
        example = simulate(classifier, args.samples, args.seed, config.min_confidence)
        if args.popup and example:
            respond(example, "popup")
    else:
        Monitor(classifier, config).run()
    return 0
