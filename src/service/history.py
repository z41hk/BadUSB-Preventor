"""Read, filter, export and clear the detection log."""
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from src.alert import LOG_HEADER


@dataclass(frozen=True)
class Detection:
    time: datetime
    verdict: str
    confidence: float
    reason: str       # empty for detections logged before version 2.0.0
    action: str = ""  # such as "keyboard blocked"


def read_log(path):
    """Return (detections, number of unreadable lines), newest first."""
    path, detections, skipped = Path(path), [], 0
    if not path.exists():
        return [], 0
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as file:
        # Without the null characters a power cut can leave behind.
        rows = csv.reader(line.replace("\0", "") for line in file)
        while True:
            try:
                row = next(rows)
            except StopIteration:
                break
            except csv.Error:
                skipped += 1
                continue
            if not row or row[0] == LOG_HEADER[0]:
                continue
            try:
                moment, verdict, confidence = row[:3]
                moment, confidence = datetime.fromisoformat(moment), float(confidence)
                if (verdict not in ("HUMAN", "AUTOMATED") or not 0 <= confidence <= 1
                        or moment.tzinfo is not None):
                    raise ValueError
                detections.append(Detection(moment, verdict, confidence,
                                            *(row[3:5] + ["", ""])[:2]))
            except ValueError:
                skipped += 1
    detections.sort(key=lambda d: d.time, reverse=True)
    return detections, skipped


def filter_detections(detections, now, days=None, verdict=None, text=""):
    """days=1 means today, 7 means today and the 6 days before. None means all."""
    first_day = now.date() - timedelta(days=days - 1) if days else None
    text = text.strip().lower()
    return [d for d in detections
            if (first_day is None or d.time.date() >= first_day)
            and (verdict is None or d.verdict == verdict)
            and (text in d.reason.lower() or text in d.action.lower())]


def export_csv(path, detections):
    with Path(path).open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(LOG_HEADER)
        for d in detections:
            writer.writerow([d.time.isoformat(timespec="seconds"), d.verdict,
                             f"{d.confidence:.2f}", d.reason, d.action])


def clear_log(path):
    Path(path).unlink(missing_ok=True)
