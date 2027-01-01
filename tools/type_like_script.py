"""Type harmless text at machine speed, to test BadUSB Guard on your own PC.

1. Start BadUSB Guard.
2. Run:  python tools/type_like_script.py
3. Click inside an empty Notepad window before the countdown ends.

It only types the sentence below. It opens nothing and runs nothing.
"""
import argparse
import random
import time

from pynput.keyboard import Controller

TEXT = "this is a harmless typing speed test for badusb guard "


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--delay-ms", type=float, default=10, help="time between key presses")
    parser.add_argument("--jitter-ms", type=float, default=0,
                        help="add a random extra delay from 0 up to this value")
    parser.add_argument("--hold-ms", type=float, default=2, help="how long each key is held")
    parser.add_argument("--countdown", type=int, default=5)
    args = parser.parse_args()

    for second in range(args.countdown, 0, -1):
        print(f"Click inside Notepad. Typing starts in {second}...")
        time.sleep(1)
    keyboard = Controller()
    for character in TEXT:
        keyboard.press(character)
        time.sleep(args.hold_ms / 1000)
        keyboard.release(character)
        gap = args.delay_ms - args.hold_ms + random.uniform(0, args.jitter_ms)
        time.sleep(max(gap, 0) / 1000)
    print("Done.")


if __name__ == "__main__":
    main()
