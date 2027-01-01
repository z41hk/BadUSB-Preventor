"""Download the CMU keystroke dataset (the HUMAN class) into data/.

Source: https://www.cs.cmu.edu/~keystroke/
Also published by its author at
https://roymaxion.github.io/projects/keystroke-benchmark/benchmark-data-set.html

Run:  python -m training.download_data
"""
import hashlib
import sys
import urllib.request
from pathlib import Path

URLS = [
    "https://www.cs.cmu.edu/~keystroke/DSL-StrongPasswordData.csv",
    "https://roymaxion.github.io/projects/keystroke-benchmark/DSL-StrongPasswordData.csv",
    "https://raw.githubusercontent.com/roymaxion/roymaxion.github.io/HEAD/"
    "projects/keystroke-benchmark/DSL-StrongPasswordData.csv",
]
# The checksum printed on the author's page. It proves the file is the original.
MD5 = "470235f96568f28f9ea0da62234ec857"
OUTPUT = Path(__file__).resolve().parent.parent / "data" / "DSL-StrongPasswordData.csv"


def is_original(data):
    return hashlib.md5(data).hexdigest() == MD5


def main():
    if OUTPUT.exists() and is_original(OUTPUT.read_bytes()):
        print(f"Already downloaded: {OUTPUT.name}")
        return 0
    for url in URLS:
        print(f"Downloading {url}")
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                data = response.read()
        except OSError as error:
            print(f"  failed: {error}")
            continue
        if not is_original(data):
            print("  failed: the checksum does not match")
            continue
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_bytes(data)
        print(f"Saved {OUTPUT}")
        return 0
    print("Could not download the dataset. Download it in a browser from "
          f"https://www.cs.cmu.edu/~keystroke/ and save it as {OUTPUT}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
