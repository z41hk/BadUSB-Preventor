"""Load and save the desktop app's settings in %APPDATA%\\BadUSBGuard.

A missing or damaged settings file never stops the app. It starts with safe
defaults and says so in the window.
"""
import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path

from src.config import app_folder, load_config
from src.service.appearance import CHOICES
from src.service.schedule import Schedule

SETTINGS_FILE = "settings.json"
LOG_FILE = "badusb_guard_log.csv"
ERROR_FILE = "errors.log"
MOST_ERROR_BYTES = 100_000

RESPONSES = {
    "popup": "Show a warning",
    "popup_lock": "Show a warning with a Lock button",
    "lock": "Lock the PC automatically",
    "log_only": "Only add it to History",
}

# The command line version has other names for the same choices. Its popup has
# always had a lock button.
OLD_RESPONSES = {"popup": "popup_lock", "lock": "lock",
                 "popup_and_lock": "lock", "log_only": "log_only"}

# The confidence a detection needs. These limits sit between the confidence
# values in the tree's final boxes (60%, 97% and more than 99%), so each level
# changes what is caught without training the model again.
SENSITIVITY = {"low": 0.99, "standard": 0.8, "high": 0.5}


def data_folder():
    """%APPDATA%\\BadUSBGuard on Windows, a hidden folder elsewhere (for development)."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming"
        return Path(base) / "BadUSBGuard"
    return Path.home() / ".badusbguard"


@dataclass
class Settings:
    response: str = "popup_lock"         # see RESPONSES
    min_confidence: float = 0.8          # ignore detections less certain than this
    check_whole_burst: bool = True       # False: only the first 21 keys of a burst
    block_keyboard: bool = True          # block key presses after a detection
    allow_ignore: bool = False           # True: Ignore in the popup also ends a block
    max_block_minutes: int = 10          # 1 to 60, or 0 for "until I unlock the PC"
    log_human_verdicts: bool = False     # True also logs normal typing verdicts
    start_minimised: bool = False
    close_to_tray: bool = True
    theme: str = "system"                # see CHOICES in appearance.py
    schedule: Schedule = field(default_factory=Schedule)
    last_self_check: str = ""            # when the last self-check ran, and how it went
    last_self_check_result: str = ""

    def __post_init__(self):
        if self.response not in RESPONSES:
            raise ValueError(f"response must be one of {', '.join(RESPONSES)}")
        if self.theme not in CHOICES:
            raise ValueError(f"theme must be one of {', '.join(CHOICES)}")
        if isinstance(self.min_confidence, bool) or not isinstance(
                self.min_confidence, (int, float)):
            raise ValueError("min_confidence must be a number")
        if not 0 <= self.min_confidence <= 1:
            raise ValueError("min_confidence must be between 0 and 1")
        if type(self.max_block_minutes) is not int or not 0 <= self.max_block_minutes <= 60:
            raise ValueError("max_block_minutes must be from 1 to 60, or 0")
        for name in ("check_whole_burst", "log_human_verdicts",
                     "start_minimised", "close_to_tray", "block_keyboard", "allow_ignore"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} must be true or false")
        if isinstance(self.schedule, dict):
            self.schedule = Schedule(**self.schedule)
        if not isinstance(self.schedule, Schedule):
            raise ValueError("schedule must be a group of settings")
        if not isinstance(self.last_self_check_result, str):
            raise ValueError("last_self_check_result must be text")
        moment = self.last_self_check_time()
        if moment is not None and moment.tzinfo is not None:
            raise ValueError("last_self_check must be a local time")

    def last_self_check_time(self):
        return datetime.fromisoformat(self.last_self_check) if self.last_self_check else None


class SettingsStore:
    """Reads and writes settings.json. Notes for the user collect in self.notices."""

    def __init__(self, folder=None, old_folder=None):
        self.folder = Path(folder or data_folder())
        self.old_folder = Path(old_folder or app_folder())
        self.path = self.folder / SETTINGS_FILE
        self.log_path = self.folder / LOG_FILE
        self.notices = []

    def load(self):
        if not self.path.exists():
            return self.migrate()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8-sig"))
            if not isinstance(data, dict):
                raise ValueError("not a group of settings")
        except OSError as error:
            self.notices.append(f"Your settings could not be read, so the defaults are used. "
                                f"({error.strerror})")
            return Settings()
        except ValueError:  # also covers broken JSON and broken text
            self.keep_copy()
            self.notices.append("The settings file was damaged, so the defaults are used. "
                                "Please check the Settings and Schedule pages.")
            return Settings()
        return self.repair(data)

    def repair(self, data):
        """Keep every good setting. Only the bad ones go back to their default."""
        good, bad = {}, []
        for name in (f.name for f in fields(Settings)):
            if name not in data:
                continue
            try:
                Settings(**{name: data[name]})
                good[name] = data[name]
            except (ValueError, TypeError):
                bad.append(name)
        if bad:
            self.keep_copy()
            self.notices.append("These settings were not valid and are back to their default: "
                                + ", ".join(bad) + ".")
        return Settings(**good)

    def log_error(self, where, error):
        """Note a program error: time, kind and place. Never anything about typing."""
        place = error.__traceback__
        while place is not None and place.tb_next is not None:
            place = place.tb_next
        line = f"{Path(place.tb_frame.f_code.co_filename).name}:{place.tb_lineno}" if place else ""
        path = self.folder / ERROR_FILE
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            full = path.exists() and path.stat().st_size > MOST_ERROR_BYTES
            with path.open("w" if full else "a", encoding="utf-8") as file:
                file.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {where}: "
                           f"{type(error).__name__}: {error}  {line}\n")
        except OSError:
            pass  # nothing more can be done with a full disk

    def keep_copy(self):
        try:
            shutil.copyfile(self.path, self.path.with_name("settings.damaged.json"))
        except OSError:
            pass  # the copy is only a courtesy

    def migrate(self):
        """First start: take over config.json and the log of the older version."""
        config_path = self.old_folder / "config.json"
        settings, old_log = Settings(), self.old_folder / LOG_FILE
        if config_path.exists():
            try:
                config = load_config(config_path)
                settings = Settings(
                    response=OLD_RESPONSES[config.response],
                    min_confidence=config.min_confidence,
                    check_whole_burst=config.check_whole_burst,
                    log_human_verdicts=config.log_human_verdicts)
                old_log = self.old_folder / config.log_file
            except (OSError, ValueError, TypeError):
                self.notices.append("The old config.json could not be read, "
                                    "so the defaults are used.")
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            if old_log.is_file() and not self.log_path.exists():
                shutil.copyfile(old_log, self.log_path)
        except OSError:
            self.notices.append("The old detection log could not be copied.")
        self.save(settings)
        return settings

    def save(self, settings):
        """Returns True if it worked. Writes a new file first, so a crash cannot
        leave half a settings file behind."""
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_name("settings.new.json")
            temporary.write_text(json.dumps(asdict(settings), indent=4), encoding="utf-8")
            os.replace(temporary, self.path)
            return True
        except OSError as error:
            self.notices.append("Your settings could not be saved, so they only last until "
                                f"you close the app. ({error.strerror})")
            return False
