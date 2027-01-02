"""Run built-in generated samples through the model to confirm it still works.

This checks the model and the feature code. It types nothing and does not use the
keyboard, so the buttons on the Test page are still the full test.
"""
from dataclasses import dataclass

import numpy as np

from src.monitor import is_detection, replay
from training.data_generator import VARIANTS, generate_demo_human, generate_window

SAMPLES = 20
SEED = 1  # the same samples every time, so a different result means something broke

# The share of samples that must raise a warning: (at least, at most).
# random-delay attacks are often missed by design, see Limitations in the README.
EXPECTED = {
    "demo-human": (0.0, 0.10),
    "fixed": (0.95, 1.0),
    "bursty": (0.95, 1.0),
    "random-delay": (0.40, 1.0),
}


@dataclass(frozen=True)
class SelfCheck:
    passed: bool
    lines: tuple

    @property
    def summary(self):
        return "PASS" if self.passed else "FAIL"


def run_self_check(classifier, min_confidence):
    rng, passed, lines = np.random.default_rng(SEED), True, []
    for kind in ("demo-human", *VARIANTS):
        alerts = 0
        for _ in range(SAMPLES):
            timings = (generate_demo_human(rng) if kind == "demo-human"
                       else generate_window(kind, rng))
            alerts += is_detection(classifier.classify(*replay(*timings)), min_confidence)
        low, high = EXPECTED[kind]
        good = low <= alerts / SAMPLES <= high
        passed = passed and good
        lines.append(f"{'PASS' if good else 'FAIL'}  {kind}: {alerts} of {SAMPLES} "
                     "samples raised a warning")
    return SelfCheck(passed, tuple(lines))
