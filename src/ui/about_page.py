"""About page: version, model, privacy, limitations and the repository."""
import tkinter as tk
import webbrowser

from src.service import model_info
from src.ui import theme
from src.ui.theme import px
from src.version import REPO_URL, VERSION

LIMITATIONS = (
    "It warns or locks the PC. It cannot block a USB device, because that needs a driver. The "
    "first 21 keys have already been typed when it notices.",
    "An attacker who copies human rhythm and key holds well can get past it.",
    "Very fast typists get more false alarms.",
    "The model learned from one password typed by 51 people and from simulated attacks. It has "
    "not been tested with a real BadUSB device.",
    "Password managers, text expanders and barcode scanners also type automatically and can "
    "cause a warning.",
    "It may not see typing into windows that run as administrator.",
)


class AboutPage(theme.Page):
    title = "About"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        box = theme.card(self.body)
        tk.Label(box, image=theme.picture("about", lambda: theme.icons.shield(
            px(64), theme.BLUE)), bg=theme.CARD).pack(side="left", padx=(0, px(18)))
        words = tk.Frame(box, bg=theme.CARD)
        words.pack(side="left", fill="x", expand=True)
        theme.label(words, f"BadUSB Guard {VERSION}", 15, "bold").pack(fill="x")
        theme.wrapped(words, "Detects USB devices that pretend to be a keyboard, by how they "
                             "type. University project for BAXI 1113 Artificial Intelligence, "
                             "Cluster 2: AI for Cybersecurity. MIT License.").pack(fill="x")
        link = theme.label(words, REPO_URL, colour=theme.BLUE, cursor="hand2")
        link.pack(anchor="w", pady=(px(4), 0))
        link.bind("<Button-1>", lambda _e: webbrowser.open(REPO_URL))

        box = theme.card(self.body, "The model")
        lines, features = model_info.describe()
        for line in lines:
            theme.wrapped(box, line).pack(fill="x")
        theme.label(box, f"The {len(features)} features", weight="bold").pack(
            fill="x", pady=(px(8), 0))
        grid = tk.Frame(box, bg=theme.CARD)
        grid.pack(fill="x")
        for row, (name, meaning) in enumerate(features):
            theme.label(grid, name, 9).grid(row=row, column=0, sticky="w")
            theme.label(grid, meaning, 9, colour=theme.MUTED).grid(
                row=row, column=1, sticky="w", padx=px(16))

        box = theme.card(self.body, "Privacy")
        theme.wrapped(box, "Only key timings are used, never which keys. Nothing you type is "
                           "stored or sent. History holds the time, verdict, confidence and "
                           "reason of each detection.").pack(fill="x")
        box = theme.card(self.body, "Limitations")
        for text in LIMITATIONS:
            theme.wrapped(box, f"\u2022 {text}").pack(fill="x", pady=(0, px(3)))
