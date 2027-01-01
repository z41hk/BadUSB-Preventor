"""Read config.json. Missing settings use the defaults below."""
import json
import sys
from dataclasses import dataclass, fields
from pathlib import Path

RESPONSES = ("popup", "lock", "popup_and_lock", "log_only")


@dataclass
class Config:
    response: str = "popup"              # what to do on a detection, see RESPONSES
    min_confidence: float = 0.8          # ignore detections less certain than this
    check_whole_burst: bool = True       # False: only the first 21 keys of a burst
    alert_cooldown_seconds: float = 10   # do not repeat the response within this time
    log_file: str = "badusb_guard_log.csv"
    log_human_verdicts: bool = False     # True also logs normal typing verdicts

    def __post_init__(self):
        if self.response not in RESPONSES:
            raise ValueError(f"response must be one of {', '.join(RESPONSES)}")
        for name in ("min_confidence", "alert_cooldown_seconds"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} must be a number")
        if not 0 <= self.min_confidence <= 1:
            raise ValueError("min_confidence must be between 0 and 1")
        if self.alert_cooldown_seconds < 0:
            raise ValueError("alert_cooldown_seconds cannot be negative")
        for name in ("check_whole_burst", "log_human_verdicts"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} must be true or false")
        if not isinstance(self.log_file, str) or not self.log_file:
            raise ValueError("log_file must be a file name")


def app_folder():
    """The folder of the .exe, or the repository folder when run from source."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def load_config(path=None):
    """Load settings. A missing default config.json simply means all defaults."""
    if path is None:
        path = app_folder() / "config.json"
        if not path.exists():
            return Config()
    # utf-8-sig also accepts files saved by Windows Notepad with a BOM.
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("the config file must contain one JSON object")
    unknown = set(data) - {f.name for f in fields(Config)}
    if unknown:
        raise ValueError(f"unknown settings: {', '.join(sorted(unknown))}")
    return Config(**data)
