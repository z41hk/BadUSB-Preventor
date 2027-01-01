"""Create synthetic AUTOMATED typing: timing numbers only, no commands.

Three kinds of typing script are imitated:
  fixed         the same tiny delay between all keys (about 5-20 ms)
  bursty        very fast runs of keys with pauses between them
  random-delay  a smart attacker who uses random delays near human speed

The output CSV has the same H, DD and UD columns as the CMU dataset, so the
same code reads both files.

Run:  python -m training.data_generator
"""
import argparse
import csv
from pathlib import Path

import numpy as np

VARIANTS = ("fixed", "bursty", "random-delay")
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "data" / "automated.csv"

# The 11 keys of the CMU password, only used here to copy its column names.
KEYS = ["period", "t", "i", "e", "five", "Shift.r", "o", "a", "n", "l", "Return"]
DELAYS_PER_ROW = len(KEYS) - 1
ROWS_PER_WINDOW = 2
N_DELAYS = DELAYS_PER_ROW * ROWS_PER_WINDOW
N_HOLDS = len(KEYS) * ROWS_PER_WINDOW


def device_holds(rng):
    """A script usually releases each key within a few milliseconds."""
    return np.clip(rng.normal(rng.uniform(0.001, 0.010), 0.0005, N_HOLDS), 0.0002, None)


def generate_window(variant, rng):
    """Return (delays, holds) in seconds for one automated typing window."""
    holds = device_holds(rng)
    if variant == "fixed":
        # The small noise stands for USB and operating system timing.
        noise = rng.uniform(0, 0.001)
        delays = rng.normal(rng.uniform(0.005, 0.020), noise, N_DELAYS)
    elif variant == "bursty":
        delays = rng.normal(rng.uniform(0.003, 0.015), 0.001, N_DELAYS)
        position = rng.integers(3, 12)
        while position < N_DELAYS:
            delays[position] = rng.uniform(0.2, 1.5)
            position += rng.integers(4, 12)
    elif variant == "random-delay":
        delays = rng.uniform(rng.uniform(0.04, 0.12), rng.uniform(0.18, 0.45), N_DELAYS)
        # Half of these attackers also fake human-like key-hold times.
        if rng.random() < 0.5:
            holds = rng.uniform(rng.uniform(0.03, 0.07), rng.uniform(0.10, 0.16), N_HOLDS)
    else:
        raise ValueError(f"unknown variant: {variant}")
    return np.clip(delays, 0.001, None), holds


def generate_demo_human(rng):
    """Rough human-like timing for --simulate only. Never used in training."""
    delays = np.clip(rng.lognormal(np.log(rng.uniform(0.15, 0.22)), 0.6, N_DELAYS), 0.03, 1.5)
    holds = np.clip(rng.normal(0.09, 0.02, N_HOLDS), 0.03, None)
    return delays, holds


def csv_header():
    header = ["subject", "sessionIndex", "rep"]
    for i, key in enumerate(KEYS):
        header.append(f"H.{key}")
        if i < DELAYS_PER_ROW:
            header += [f"DD.{key}.{KEYS[i + 1]}", f"UD.{key}.{KEYS[i + 1]}"]
    return header


def write_csv(path, windows_per_variant, seed=42):
    """Write every window as two CMU-style rows."""
    rng = np.random.default_rng(seed)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(csv_header())
        for variant in VARIANTS:
            for number in range(windows_per_variant):
                delays, holds = generate_window(variant, rng)
                for rep in range(ROWS_PER_WINDOW):
                    d = delays[rep * DELAYS_PER_ROW:][:DELAYS_PER_ROW]
                    h = holds[rep * len(KEYS):][:len(KEYS)]
                    row = [f"{variant}_{number:05d}", 1, rep + 1]
                    for i in range(len(KEYS)):
                        row.append(f"{h[i]:.4f}")
                        if i < DELAYS_PER_ROW:
                            # UD = time from releasing one key to pressing the next
                            row += [f"{d[i]:.4f}", f"{d[i] - h[i]:.4f}"]
                    writer.writerow(row)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--windows", type=int, default=3400, help="windows per variant")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    write_csv(args.output, args.windows, args.seed)
    print(f"Saved {args.windows} windows of each variant to {args.output}")


if __name__ == "__main__":
    main()
