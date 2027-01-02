"""Both themes must be complete and easy to read. Nothing here needs a window."""
import re
from pathlib import Path

import pytest

from src.ui import palette as p

COLOUR = re.compile(r"#[0-9a-f]{6}")
AREAS = (p.BACKGROUND, p.SURFACE)
NOTICES = (p.GOOD_NOTICE, p.WARNING_NOTICE)
BUTTONS = (p.ACCENT, p.ACCENT_HOVER, p.ACCENT_PRESSED, p.SUCCESS, p.SUCCESS_HOVER,
           p.SUCCESS_PRESSED, p.DANGER, p.DANGER_HOVER, p.DANGER_PRESSED)

# (words, what they stand on)
TEXT_PAIRS = [
    *[(p.TEXT, area) for area in (*AREAS, *NOTICES, p.FIELD, p.TEST_BOX, p.SURFACE_HOVER, p.SURFACE_PRESSED,
                                  p.CHIP, p.CHIP_CHOSEN, p.ROW_SELECTED)],
    *[(p.MUTED, area) for area in (*AREAS, p.TABLE_HEADER)],
    *[(words, p.SURFACE) for words in (p.ACCENT_TEXT, p.SUCCESS_TEXT, p.DANGER_TEXT,
                                       p.WARNING_TEXT, p.NEUTRAL_TEXT, p.ROW_HUMAN,
                                       p.ROW_AUTOMATED)],
    *[(p.ON_COLOUR, button) for button in BUTTONS],
    *[(p.SIDEBAR_TEXT, area) for area in (p.SIDEBAR, p.SIDEBAR_HOVER)],
    (p.SIDEBAR_STRONG, p.SIDEBAR), (p.SIDEBAR_STRONG, p.SIDEBAR_ACTIVE),
    (p.SIDEBAR_MUTED, p.SIDEBAR),
]
# Signs and shapes, which WCAG lets be a little weaker
SHAPE_PAIRS = [
    *[(p.ON_COLOUR, shield) for shield in (p.ACCENT, p.SUCCESS, p.DANGER, p.WARNING, p.NEUTRAL)],
    (p.ACCENT_TEXT, p.FIELD),
]


def test_both_themes_have_every_name():
    names = {value for name, value in vars(p).items() if name.isupper() and type(value) is str}
    assert set(p.LIGHT) == set(p.DARK) == names
    for colours in p.THEMES.values():
        assert all(COLOUR.fullmatch(colour) for colour in colours.values())


def test_contrast_is_calculated_like_wcag():
    assert p.contrast("#000000", "#ffffff") == pytest.approx(21)
    assert p.contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)
    assert p.contrast("#123456", "#123456") == 1


@pytest.mark.parametrize("theme", p.THEMES)
@pytest.mark.parametrize("words, area", TEXT_PAIRS)
def test_text_is_easy_to_read(theme, words, area):
    colours = p.THEMES[theme]
    assert p.contrast(colours[words], colours[area]) >= 4.5


@pytest.mark.parametrize("theme", p.THEMES)
@pytest.mark.parametrize("shape, area", SHAPE_PAIRS)
def test_signs_are_easy_to_see(theme, shape, area):
    colours = p.THEMES[theme]
    assert p.contrast(colours[shape], colours[area]) >= 3


def test_no_colour_is_written_anywhere_else_in_the_window_code():
    for file in Path(p.__file__).parent.glob("*.py"):
        if file.name != "palette.py":
            found = re.findall(r"#[0-9a-fA-F]{3,8}\b|[\"'](?:white|black|red|green|blue|gr[ae]y)"
                               r"[\"']", file.read_text(encoding="utf-8"))
            assert not found, file.name
