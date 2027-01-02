from datetime import datetime

import pytest

from src.alert import log_detection
from src.classifier import Verdict
from src.service.history import clear_log, export_csv, filter_detections, read_log

VERDICT = Verdict("AUTOMATED", 0.97, "keys released too quickly", [])
LINES = """timestamp,verdict,confidence,reason
2027-01-01T10:00:00,AUTOMATED,0.97
2027-01-03T10:00:00,AUTOMATED,1.00,keys released too quickly
2027-01-03T09:00:00,HUMAN,0.95,has long pauses
"""


@pytest.fixture
def log(tmp_path):
    path = tmp_path / "log.csv"
    path.write_text(LINES)
    return path


def test_missing_and_empty_logs_are_fine(tmp_path):
    assert read_log(tmp_path / "none.csv") == ([], 0)
    (tmp_path / "empty.csv").write_text("")
    assert read_log(tmp_path / "empty.csv") == ([], 0)


def test_newest_first_and_old_lines_without_a_reason(log):
    detections, skipped = read_log(log)
    assert [(d.time.day, d.reason) for d in detections] == [
        (3, "keys released too quickly"), (3, "has long pauses"), (1, "")]
    assert skipped == 0


def test_damaged_lines_are_skipped_and_counted(log):
    with log.open("ab") as file:
        file.write(b"half a li\n2027-01-03T10:00:00,ROBOT,0.5,x\nnever,HUMAN,0.5,x\n"
                   b"2027-01-03T10:00:00,HUMAN,nan,x\n2027-01-03T10:00:00+08:00,HUMAN,0.5,x\n"
                   b"\x00\x00\xff\n\n")
    detections, skipped = read_log(log)
    assert (len(detections), skipped) == (3, 6)


def test_filters(log):
    detections, _ = read_log(log)
    now = datetime(2027, 1, 3, 12)
    assert len(filter_detections(detections, now)) == 3
    assert len(filter_detections(detections, now, days=1)) == 2
    assert len(filter_detections(detections, now, days=2)) == 2
    assert len(filter_detections(detections, now, days=3)) == 3
    assert len(filter_detections(detections, now, days=1, verdict="HUMAN")) == 1
    assert len(filter_detections(detections, now, text=" RELEASED ")) == 1


def test_export_can_be_read_again_and_clear_removes_the_log(log, tmp_path):
    detections, _ = read_log(log)
    export_csv(tmp_path / "out.csv", detections)
    assert read_log(tmp_path / "out.csv") == (detections, 0)
    clear_log(log)
    clear_log(log)  # clearing twice is fine
    assert read_log(log) == ([], 0)


@pytest.mark.parametrize("header", ["timestamp,verdict,confidence",
                                    "timestamp,verdict,confidence,reason"])
def test_the_log_of_an_older_version_gets_the_new_columns(tmp_path, header):
    path = tmp_path / "log.csv"
    path.write_text(header + "\n2027-01-01T10:00:00,AUTOMATED,0.97\n")
    log_detection(path, VERDICT)
    log_detection(path, VERDICT, "keyboard blocked")
    lines = path.read_text().splitlines()
    assert lines[0] == "timestamp,verdict,confidence,reason,action"
    assert len(lines) == 4
    detections = read_log(path)[0]
    assert sorted(d.reason for d in detections) == ["", VERDICT.reason, VERDICT.reason]
    assert sorted(d.action for d in detections) == ["", "", "keyboard blocked"]
