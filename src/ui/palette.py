"""Every colour of the app, once for light and once for dark. No window code here.

The rest of the app only uses the names, such as DANGER, and src/ui/theme.py looks
the colour up. tests/test_palette.py checks that both themes have every name and
that text is easy to read (WCAG AA).

Names that end in _TEXT are for words on a normal background. The same name without
it is for filled things with white words on them, such as buttons and shields.
"""
BACKGROUND, SURFACE, BORDER = "background", "surface", "border"
SURFACE_HOVER, SURFACE_PRESSED = "surface hover", "surface pressed"
FIELD, TEST_BOX, TEXT, MUTED = "field", "test box", "text", "muted"
SIDEBAR, SIDEBAR_HOVER, SIDEBAR_ACTIVE = "sidebar", "sidebar hover", "sidebar active"
SIDEBAR_TEXT, SIDEBAR_STRONG, SIDEBAR_MUTED = "sidebar text", "sidebar strong", "sidebar muted"
ACCENT, ACCENT_HOVER, ACCENT_PRESSED = "accent", "accent hover", "accent pressed"
SUCCESS, SUCCESS_HOVER, SUCCESS_PRESSED = "success", "success hover", "success pressed"
DANGER, DANGER_HOVER, DANGER_PRESSED = "danger", "danger hover", "danger pressed"
WARNING, NEUTRAL, ON_COLOUR = "warning", "neutral", "on colour"
ACCENT_TEXT, SUCCESS_TEXT, DANGER_TEXT = "accent text", "success text", "danger text"
WARNING_TEXT, NEUTRAL_TEXT = "warning text", "neutral text"
DISABLED, DISABLED_TEXT = "disabled", "disabled text"
TABLE_HEADER, ROW_SELECTED = "table header", "row selected"
ROW_HUMAN, ROW_AUTOMATED = "row human", "row automated"
CHIP, CHIP_CHOSEN, SCROLLBAR, SWITCH_OFF = "chip", "chip chosen", "scrollbar", "switch off"
GOOD_NOTICE, WARNING_NOTICE = "good notice", "warning notice"

LIGHT = {
    BACKGROUND: "#f3f6fa", SURFACE: "#ffffff", BORDER: "#d9e1ec",
    SURFACE_HOVER: "#f0f4f9", SURFACE_PRESSED: "#e1e8f1",
    FIELD: "#ffffff", TEST_BOX: "#f8fafd", TEXT: "#1b2838", MUTED: "#566579",
    SIDEBAR: "#14243a", SIDEBAR_HOVER: "#1c3250", SIDEBAR_ACTIVE: "#24405f",
    SIDEBAR_TEXT: "#c9d6e6", SIDEBAR_STRONG: "#ffffff", SIDEBAR_MUTED: "#8ea3bb",
    ACCENT: "#1f6feb", ACCENT_HOVER: "#1a61d0", ACCENT_PRESSED: "#1553b5",
    SUCCESS: "#16854a", SUCCESS_HOVER: "#137841", SUCCESS_PRESSED: "#0f6636",
    DANGER: "#c0392b", DANGER_HOVER: "#a93226", DANGER_PRESSED: "#922b20",
    WARNING: "#c77700", NEUTRAL: "#66758a", ON_COLOUR: "#ffffff",
    ACCENT_TEXT: "#1f6feb", SUCCESS_TEXT: "#16854a", DANGER_TEXT: "#c0392b",
    WARNING_TEXT: "#a86400", NEUTRAL_TEXT: "#66758a",
    DISABLED: "#eef2f7", DISABLED_TEXT: "#98a5b5",
    TABLE_HEADER: "#e9eef5", ROW_SELECTED: "#dbe8fd",
    ROW_HUMAN: "#16854a", ROW_AUTOMATED: "#c0392b",
    CHIP: "#e9eef5", CHIP_CHOSEN: "#bcd5fb", SCROLLBAR: "#c8d2df", SWITCH_OFF: "#a7b4c4",
    GOOD_NOTICE: "#dff3e6", WARNING_NOTICE: "#fff4d6",
}

DARK = {
    BACKGROUND: "#1b222c", SURFACE: "#252e3a", BORDER: "#3a4656",
    SURFACE_HOVER: "#303b4a", SURFACE_PRESSED: "#3b485a",
    FIELD: "#1e2630", TEST_BOX: "#1e2630", TEXT: "#e6eaf0", MUTED: "#a9b5c4",
    SIDEBAR: "#131920", SIDEBAR_HOVER: "#1d2631", SIDEBAR_ACTIVE: "#2b3d54",
    SIDEBAR_TEXT: "#c3cedb", SIDEBAR_STRONG: "#ffffff", SIDEBAR_MUTED: "#8c9bad",
    ACCENT: "#2f6fd6", ACCENT_HOVER: "#2a63c0", ACCENT_PRESSED: "#2456a8",
    SUCCESS: "#237d4e", SUCCESS_HOVER: "#1f6f45", SUCCESS_PRESSED: "#1a603b",
    DANGER: "#bd4539", DANGER_HOVER: "#a93d32", DANGER_PRESSED: "#94352b",
    WARNING: "#b87416", NEUTRAL: "#66758a", ON_COLOUR: "#ffffff",
    ACCENT_TEXT: "#82b1ff", SUCCESS_TEXT: "#63cc92", DANGER_TEXT: "#ff9488",
    WARNING_TEXT: "#f2b75c", NEUTRAL_TEXT: "#a9b5c4",
    DISABLED: "#2b3542", DISABLED_TEXT: "#75849a",
    TABLE_HEADER: "#2f3a49", ROW_SELECTED: "#344a68",
    ROW_HUMAN: "#63cc92", ROW_AUTOMATED: "#ff9488",
    CHIP: "#303b4a", CHIP_CHOSEN: "#365a8c", SCROLLBAR: "#55657a", SWITCH_OFF: "#66758a",
    GOOD_NOTICE: "#1f4232", WARNING_NOTICE: "#4a3b1c",
}

THEMES = {"light": LIGHT, "dark": DARK}


def brightness(colour):
    """Relative luminance, as WCAG defines it: 0 is black and 1 is white."""
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4
                        for p in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(one, other):
    """From 1 (the same colour) to 21 (black on white). Normal text needs 4.5."""
    light, dark = sorted((brightness(one), brightness(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)
