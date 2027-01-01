"""Start file for BadUSB Guard. PyInstaller turns this file into the .exe."""
import sys

from src.monitor import main

if __name__ == "__main__":
    sys.exit(main())
