"""Create synthetic AUTOMATED typing: timing numbers only, no commands.

Three kinds of typing script are imitated:
  fixed         the same tiny delay between all keys (about 3-30 ms)
  bursty        very fast runs of keys with pauses between them
  random-delay  a smart attacker who uses random delays near human speed

Every window draws its own speed, range, noise and pauses, so there is no single
limit, such as one longest delay, that the model could memorise.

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


def log_uniform(rng, low, high):
    """Random number that is as likely to be small as it is to be large."""
    return np.exp(rng.uniform(np.log(low), np.log(high)))


def device_holds(rng, longest_s=0.025):
    """A script usually releases each key within a few milliseconds.

    Now and then the computer is busy and a release is noticed late.
    """
    holds = rng.normal(rng.uniform(0.001, longest_s), 0.0005, N_HOLDS)
    late = rng.random(N_HOLDS) < rng.uniform(0, 0.1)
    return holds + late * rng.uniform(0.005, 0.030, N_HOLDS)


def human_like_holds(rng):
    """Key-hold times of an attacker who also fakes how long keys are held."""
    shortest = rng.uniform(0.03, 0.11)
    return rng.uniform(shortest, shortest + rng.uniform(0.01, 0.12), N_HOLDS)


def generate_window(variant, rng):
    """Return (delays, holds) in seconds for one automated typing window."""
    if variant == "fixed":
        delay = log_uniform(rng, 0.003, 0.030)
        # The small noise stands for USB and operating system timing.
        delays = rng.normal(delay, delay * rng.uniform(0, 0.1), N_DELAYS)
        holds = device_holds(rng, longest_s=delay)
    elif variant == "bursty":
        delay = log_uniform(rng, 0.002, 0.030)
        delays = rng.normal(delay, delay * rng.uniform(0, 0.3), N_DELAYS)
        holds = device_holds(rng, longest_s=delay)
        shortest_pause = rng.uniform(0.1, 0.6)
        longest_pause = shortest_pause + rng.uniform(0.05, 1.2)
        position = rng.integers(1, 12)
        while position < N_DELAYS:
            delays[position] = rng.uniform(shortest_pause, longest_pause)
            position += rng.integers(3, 14)
    elif variant == "random-delay":
        shortest = rng.uniform(0.02, 0.15)
        width = log_uniform(rng, 0.05, 0.9)
        if rng.random() < 0.5:  # every delay in the range is equally likely
            delays = rng.uniform(shortest, shortest + width, N_DELAYS)
        else:                   # delays in the middle of the range are more likely
            delays = rng.normal(shortest + width / 2, width / 5, N_DELAYS)
        # Half of these attackers also fake human-like key-hold times.
        holds = human_like_holds(rng) if rng.random() < 0.5 else device_holds(rng)
    else:
        raise ValueError(f"unknown variant: {variant}")
    # Stay below the 2-second pause that would end a typing burst.
    return np.clip(delays, 0.001, 1.9), np.clip(holds, 0.0002, None)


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
