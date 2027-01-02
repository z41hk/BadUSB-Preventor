"""Draw the shield and the small menu icons, so the repository needs no icon files.

Run  python -m src.ui.icons  to write assets/icon.ico and assets/icon.png again.
"""
import base64
import io
from pathlib import Path

from PIL import Image, ImageDraw

BLUE, GREEN, RED, AMBER = "#1f6feb", "#178a4c", "#c0392b", "#c77700"
SHARP = 4  # draw larger, then shrink, for smooth edges


def shield(size, colour, symbol="check"):
    """A shield with a white check, cross, pause, lock or dots sign."""
    s = size * SHARP
    image = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    def points(*pairs):
        return [(x * s, y * s) for x, y in pairs]

    # Curved lower sides: a few points along a curve from the shoulder to the tip.
    side = [(0.90 - 0.40 * t ** 2.2, 0.48 + 0.49 * t) for t in (i / 20 for i in range(21))]
    outline = [(0.50, 0.03), (0.66, 0.11), (0.90, 0.16), *side]
    outline += [(1 - x, y) for x, y in reversed(outline)]
    draw.polygon(points(*outline), fill=colour)

    width, white = round(s * 0.09), "white"
    if symbol == "check":
        draw.line(points((0.30, 0.50), (0.45, 0.65), (0.71, 0.36)), white, width, "curve")
    elif symbol == "cross":
        draw.line(points((0.35, 0.34), (0.65, 0.64)), white, width)
        draw.line(points((0.65, 0.34), (0.35, 0.64)), white, width)
    elif symbol == "pause":
        draw.rectangle(points((0.35, 0.32), (0.44, 0.66)), white)
        draw.rectangle(points((0.56, 0.32), (0.65, 0.66)), white)
    elif symbol == "lock":
        draw.rounded_rectangle(points((0.31, 0.46), (0.69, 0.72)), s * 0.04, white)
        draw.arc(points((0.37, 0.26), (0.63, 0.62)), 180, 360, white, round(s * 0.07))
    else:
        for x in (0.32, 0.50, 0.68):
            draw.ellipse(points((x - 0.05, 0.45), (x + 0.05, 0.55)), white)
    return image.resize((size, size), Image.LANCZOS)


def menu_icon(name, size, colour):
    s = size * SHARP
    image = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    width = round(s * 0.09)

    def line(*pairs):
        draw.line([(x * s, y * s) for x, y in pairs], colour, width, "curve")

    def circle(x, y, r, fill=None):
        draw.ellipse([(x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s], fill, colour, width)

    if name == "Dashboard":
        line((0.08, 0.50), (0.50, 0.12), (0.92, 0.50))
        line((0.22, 0.42), (0.22, 0.88), (0.78, 0.88), (0.78, 0.42))
    elif name == "Schedule":
        circle(0.5, 0.5, 0.42)
        line((0.50, 0.25), (0.50, 0.52), (0.68, 0.62))
    elif name == "Test":
        line((0.25, 0.12), (0.82, 0.50), (0.25, 0.88), (0.25, 0.10))
    elif name == "History":
        for y in (0.22, 0.50, 0.78):
            circle(0.13, y, 0.05, colour)
            line((0.32, y), (0.92, y))
    elif name == "Settings":
        for y, x in ((0.22, 0.65), (0.50, 0.32), (0.78, 0.58)):
            line((0.06, y), (0.94, y))
            circle(x, y, 0.10, colour)
    else:
        circle(0.5, 0.5, 0.42)
        line((0.50, 0.46), (0.50, 0.72))
        circle(0.5, 0.29, 0.03, colour)
    return image.resize((size, size), Image.LANCZOS)


def choice_icon(kind, chosen, size, on, off):
    """A radio button ("radio") or an on/off switch ("switch")."""
    s, wide = size * SHARP, size * SHARP * (1.8 if kind == "switch" else 1)
    image = Image.new("RGBA", (round(wide), s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    edge = s * 0.04
    if kind == "switch":
        draw.rounded_rectangle([0, edge, wide - 1, s - edge], s / 2, on if chosen else off)
        left = wide - s + 3 * edge if chosen else 3 * edge
        draw.ellipse([left, 3 * edge, left + s - 6 * edge, s - 3 * edge], "white")
    else:
        draw.ellipse([edge, edge, s - edge, s - edge], "white", on if chosen else off,
                     round(s * (0.3 if chosen else 0.11)))
    return image.resize((round(wide / SHARP), size), Image.LANCZOS)


def png_data(image):
    """The image in the form tk.PhotoImage(data=...) wants."""
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return base64.b64encode(buffer.getvalue())


def write_files(folder):
    folder.mkdir(exist_ok=True)
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    images = [shield(size, BLUE) for size in sizes]
    images[-1].save(folder / "icon.png")
    images[-1].save(folder / "icon.ico", sizes=[(n, n) for n in sizes], append_images=images[:-1])


if __name__ == "__main__":
    write_files(Path(__file__).resolve().parents[2] / "assets")
