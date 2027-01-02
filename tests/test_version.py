"""Every file that names the current version must name the same one."""
import re
from pathlib import Path

from src.version import VERSION

ROOT = Path(__file__).parent.parent


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_version_is_the_same_everywhere():
    assert read("packaging/HOW TO RUN.txt").startswith(f"BadUSB Guard {VERSION}:")
    assert read("RELEASE_NOTES.md").startswith(f"# BadUSB Guard {VERSION}\n")
    assert re.search(r"^## v(\S+)", read("CHANGELOG.md"), re.M)[1] == VERSION
    assert f"Version {VERSION} is" in read("README.md")


def test_exe_details_match_the_version():
    details = read("packaging/version_info.txt")
    numbers = ", ".join(VERSION.split(".")) + ", 0"
    assert f"filevers=({numbers}), prodvers=({numbers})" in details
    assert re.findall(r'(?:File|Product)Version", "([^"]+)"', details) == [VERSION, VERSION]


def score(report, part, name):
    """One number from results/report.txt, as a percentage."""
    section = report.split(part, 1)[1].split("Decision Tree", 1)[1]
    return f"{float(re.search(name + r' (\d\.\d+)', section)[1]):.1%}"


def test_documents_use_the_scores_of_the_report():
    report = read("results/report.txt")
    accuracy = score(report, "TEST BY PERSON", "accuracy")
    assert accuracy == "95.3%"
    for name in ("README.md", "RELEASE_NOTES.md", "CHANGELOG.md"):
        assert accuracy in read(name), name
