"""Turn key timings into the 8 numbers the AI model looks at.

Training and live monitoring both call extract_features(), so they can never
calculate a feature in two different ways.

Input is timing only. Nothing in this file knows which keys were pressed.
"""
import numpy as np

# One typing window is 21 key presses, which gives 20 delays between them.
# Two repetitions of the 10-delay CMU password also give exactly 20 delays.
WINDOW_KEYS = 21
WINDOW_DELAYS = WINDOW_KEYS - 1

# A pause longer than this ends a typing burst, both live and in training.
BURST_GAP_S = 2.0

# Keys closer together than this count as one unbroken fast run.
FAST_DELAY_S = 0.05

FEATURE_NAMES = [
    "mean_delay_ms",
    "std_delay_ms",
    "min_delay_ms",
    "max_delay_ms",
    "mean_hold_ms",
    "keys_per_second",
    "burst_length",
    "delay_cv",
]


def longest_fast_run(delays_s):
    """Most keys typed in a row with less than FAST_DELAY_S between them."""
    longest = current = 1
    for delay in delays_s:
        current = current + 1 if delay < FAST_DELAY_S else 1
        longest = max(longest, current)
    return longest


def extract_features(delays_s, holds_s):
    """Return the features of one window, in the order of FEATURE_NAMES.

    delays_s: seconds from each key press to the next key press
              (the DD columns of the CMU dataset)
    holds_s:  seconds each key was held down (the H columns)
    """
    delays = np.asarray(delays_s, dtype=float)
    holds = np.asarray(holds_s, dtype=float)
    if delays.size < 2 or holds.size < 1:
        raise ValueError("need at least 2 delays and 1 hold time")
    if not (np.isfinite(delays).all() and np.isfinite(holds).all()):
        raise ValueError("timings must be finite numbers")
    if (delays < 0).any():
        raise ValueError("press-to-press delays cannot be negative")

    # The floor avoids dividing by zero if every timestamp is identical.
    total_s = max(delays.sum(), 1e-6)
    return np.array([
        delays.mean() * 1000,
        delays.std() * 1000,
        delays.min() * 1000,
        delays.max() * 1000,
        holds.mean() * 1000,
        delays.size / total_s,
        longest_fast_run(delays),
        # Coefficient of variation: variation compared with the average delay.
        # It asks "how uneven is the rhythm?", whatever the typing speed is.
        delays.std() / max(delays.mean(), 1e-6),
    ])
