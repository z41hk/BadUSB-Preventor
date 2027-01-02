"""Fonts, pictures and the few widgets every page uses, and the switch to light or dark.

Widgets remember the names of their colours from palette.py (see paint). To switch the
theme, use_theme() goes through all widgets once and looks the names up again.
"""
import sys
import tkinter as tk
from tkinter import ttk

from src.ui import icons
from src.ui.palette import *  # noqa: F403  (the colour names)
from src.ui.palette import THEMES

# Colour and shield sign for each state in Status.state
STATE_LOOK = {
    "on": (SUCCESS, "check"), "starting": (NEUTRAL, "dots"), "off": (DANGER, "cross"),
    "blocked": (DANGER, "lock"), "interrupted": (WARNING, "dots"),
    "problem": (DANGER, "cross"), "schedule": (WARNING, "pause"), "paused": (WARNING, "pause"),
}
# The same colour in the shade that is easy to read as words
WORDS = {SUCCESS: SUCCESS_TEXT, DANGER: DANGER_TEXT, WARNING: WARNING_TEXT,
         NEUTRAL: NEUTRAL_TEXT, ACCENT: ACCENT_TEXT}
# Each kind of button: words, mouse on it, pressed, edge (None: no edge)
BUTTONS = {
    ACCENT: (ON_COLOUR, ACCENT_HOVER, ACCENT_PRESSED, None),
    SUCCESS: (ON_COLOUR, SUCCESS_HOVER, SUCCESS_PRESSED, None),
    DANGER: (ON_COLOUR, DANGER_HOVER, DANGER_PRESSED, None),
    SURFACE: (TEXT, SURFACE_HOVER, SURFACE_PRESSED, BORDER),
    SIDEBAR: (SIDEBAR_TEXT, SIDEBAR_HOVER, SIDEBAR_ACTIVE, None),
    SIDEBAR_ACTIVE: (SIDEBAR_STRONG, SIDEBAR_ACTIVE, SIDEBAR_ACTIVE, None),
}

FAMILY = "Segoe UI" if sys.platform == "win32" else "Open Sans"
pictures = {}   # key: (picture, how to draw it). Tk also forgets pictures without this.
scale = 1.0
name = "light"  # the theme in use


def colour(token):
    return THEMES[name][token]


def font(size=10, weight="normal"):
    return (FAMILY, size, weight)


def px(pixels):
    """Pixels on a normal screen, more on a high-resolution one."""
    return round(pixels * scale)


def picture(key, draw):
    """Make each picture only once. draw is called again when the theme changes."""
    if key not in pictures:
        pictures[key] = tk.PhotoImage(data=icons.png_data(draw())), draw
    return pictures[key][0]


def shield(size, state):
    token, symbol = STATE_LOOK[state]
    return picture(("shield", size, state),
                   lambda: icons.shield(px(size), colour(token), symbol))


def alarm(size):
    """The shield of the warning window: white, because it stands on red."""
    return picture(("alarm", size), lambda: icons.shield(
        px(size), colour(ON_COLOUR), "cross", sign=colour(DANGER)))


# --- colours that can change -------------------------------------------------------------

def paint(widget, **tokens):
    """Give a widget colours by name, such as bg=SURFACE, and remember the names."""
    widget.tokens = {**getattr(widget, "tokens", {}), **tokens}
    apply(widget, tokens)
    return widget


def apply(widget, tokens):
    for option, token in tokens.items():
        if str(widget[option]) != colour(token):  # no needless drawing
            widget[option] = colour(token)


def everything_in(widget):
    yield widget
    for child in list(widget.children.values()):
        yield from everything_in(child)


def set_up(root, theme):
    global scale, name
    pictures.clear()
    name = theme
    scale = max(root.winfo_fpixels("1i") / 96, 1.0)
    paint(root, bg=BACKGROUND)
    style = ttk.Style(root)
    style.theme_use("clam")  # the same on every Windows version, and it takes our colours
    for kind, widget in (("radio", "TRadiobutton"), ("switch", "TCheckbutton")):
        add_choice_style(style, kind, widget)
    style_ttk(root)


def use_theme(root, theme):
    """Change the whole app at once. Tk draws only when this is done, so nothing flickers."""
    global name
    name = theme
    for made, draw in pictures.values():
        made.configure(data=icons.png_data(draw()))
    style_ttk(root)
    for widget in everything_in(root):
        apply(widget, getattr(widget, "tokens", {}))
        if hasattr(widget, "on_theme"):
            widget.on_theme()


def style_ttk(root):
    """The colours of the ttk widgets, which share one style."""
    c, style = colour, ttk.Style(root)
    style.configure(".", background=c(SURFACE), foreground=c(TEXT), font=font(),
                    bordercolor=c(BORDER), lightcolor=c(SURFACE), darkcolor=c(SURFACE),
                    focuscolor=c(ACCENT_TEXT), troughcolor=c(BACKGROUND))
    style.configure("Treeview", rowheight=px(28), fieldbackground=c(SURFACE),
                    background=c(SURFACE), borderwidth=0)
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    style.configure("Treeview.Heading", background=c(TABLE_HEADER), foreground=c(MUTED),
                    font=font(9, "bold"), relief="flat", padding=px(6))
    style.map("Treeview.Heading", background=[("active", c(TABLE_HEADER))])
    style.map("Treeview", background=[("selected", c(ROW_SELECTED))],
              foreground=[("selected", c(TEXT))])
    for entry in ("TEntry", "TCombobox"):
        style.configure(entry, padding=px(5), fieldbackground=c(FIELD), foreground=c(TEXT),
                        insertcolor=c(TEXT), selectbackground=c(ROW_SELECTED),
                        selectforeground=c(TEXT), lightcolor=c(FIELD), darkcolor=c(FIELD))
        style.map(entry, bordercolor=[("focus", c(ACCENT_TEXT))],
                  lightcolor=[("focus", c(ACCENT_TEXT))])
    style.configure("TCombobox", arrowsize=px(14), background=c(SURFACE), arrowcolor=c(TEXT))
    style.map("TCombobox", fieldbackground=[("readonly", c(FIELD))],
              foreground=[("readonly", c(TEXT))], background=[("active", c(SURFACE_HOVER))],
              selectbackground=[("readonly", c(FIELD))],
              selectforeground=[("readonly", c(TEXT))])
    # The list that a combobox opens is an old kind of widget with its own colours.
    for option, token in LIST_COLOURS.items():
        root.option_add(f"*TCombobox*Listbox.{option}", c(token))
    root.option_add("*TCombobox*Listbox.font", font())
    style.configure("Vertical.TScrollbar", background=c(SCROLLBAR), troughcolor=c(BACKGROUND),
                    bordercolor=c(BACKGROUND), lightcolor=c(SCROLLBAR), darkcolor=c(SCROLLBAR),
                    width=px(10), borderwidth=0, gripcount=0, gripsize=0)
    # Only a bar, without arrows. It disappears when there is nothing to scroll.
    style.layout("Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {
        "sticky": "ns", "children": [("Vertical.Scrollbar.thumb", {
            "expand": "1", "sticky": "nswe"})]})])
    hidden = [("disabled", c(BACKGROUND))]
    style.map("Vertical.TScrollbar", background=hidden, lightcolor=hidden, darkcolor=hidden)
    in_card = {option: [("disabled", c(SURFACE))] for option in (
        "background", "lightcolor", "darkcolor")}
    style.configure("Card.Vertical.TScrollbar", troughcolor=c(SURFACE), bordercolor=c(SURFACE))
    style.map("Card.Vertical.TScrollbar", **in_card)
    for widget in ("TRadiobutton", "TCheckbutton"):
        style.configure(widget, background=c(SURFACE), padding=(0, px(4)))
        style.map(widget, background=[("active", c(SURFACE))], foreground=[
            ("active", c(ACCENT_TEXT))])


LIST_COLOURS = {"background": FIELD, "foreground": TEXT, "selectBackground": ROW_SELECTED,
                "selectForeground": TEXT}


def add_choice_style(style, kind, widget):
    """Replace the old-looking check and radio marks with our own pictures."""
    size = 18 if kind == "switch" else 16
    off, on = (picture((kind, chosen), lambda chosen=chosen: icons.choice_icon(
        kind, chosen, px(size), colour(ACCENT), colour(SWITCH_OFF), colour(SURFACE)))
        for chosen in (False, True))
    if f"{kind}.mark" not in style.element_names():
        style.element_create(f"{kind}.mark", "image", off, ("selected", on))
    short = widget[1:]
    style.layout(widget, [(f"{short}.padding", {"sticky": "nswe", "children": [
        (f"{kind}.mark", {"side": "left", "sticky": ""}),
        (f"{short}.focus", {"side": "left", "sticky": "", "children": [
            (f"{short}.label", {"sticky": "nswe"})]})]})])


# --- widgets -------------------------------------------------------------------------------

def frame(parent, bg=SURFACE, **options):
    return paint(tk.Frame(parent, **options), bg=bg)


def label(parent, text="", size=10, weight="normal", colour=TEXT, **options):
    """Words, or a picture, on the background of the parent."""
    widget = tk.Label(parent, text=text, font=font(size, weight), anchor="w", justify="left",
                      **options)
    return paint(widget, bg=parent.tokens["bg"], fg=colour)


def wrapped(parent, text="", size=10, colour=MUTED, weight="normal"):
    """A label that breaks its lines to fit the window."""
    widget = label(parent, text, size, weight, colour)
    widget.bind("<Configure>", lambda e: widget.configure(wraplength=max(e.width - 2, 50)))
    return widget


def button(parent, text, command, fill=ACCENT, size=10, keyboard=False, **options):
    """A flat button. fill is one of BUTTONS.

    Mouse only, unless keyboard=True: then Tab reaches it, and Space or Enter presses it.
    A fake keyboard could do that too, so never use it for a button that stops, pauses
    or weakens the protection."""
    plain = fill == SURFACE
    options = {"font": font(size, "normal" if plain else "bold"), "padx": px(14),
               "pady": px(6), "highlightthickness": max(px(1), 1), **options}
    widget = tk.Button(parent, text=text, command=command, relief="flat", bd=0,
                       takefocus=int(keyboard), cursor="hand2", **options)
    widget.fill, widget.pointed = fill, False

    def point(at_it):
        widget.pointed = at_it
        dress(widget)

    for event, at_it in (("<Enter>", True), ("<Leave>", False), ("<FocusIn>", True),
                         ("<FocusOut>", False)):
        widget.bind(event, lambda _e, at_it=at_it: point(at_it), add="+")
    if keyboard:
        widget.bind("<Return>", lambda _e: widget.invoke())
    dress(widget)
    return widget


def dress(widget):
    """The colours of a button: normal, mouse on it, pressed, or disabled."""
    words, hover, pressed, edge = BUTTONS[widget.fill]
    if str(widget["state"]) == "disabled":
        bg, edge = DISABLED, BORDER
    else:
        bg = hover if widget.pointed else widget.fill
    paint(widget, bg=bg, fg=words, activebackground=pressed, activeforeground=words,
          disabledforeground=DISABLED_TEXT, highlightbackground=edge or bg,
          highlightcolor=SIDEBAR_STRONG if widget.fill in (SIDEBAR, SIDEBAR_ACTIVE) else TEXT)


def set_button(widget, enabled, text=None, fill=None):
    """Change a button only if needed, so it does not flicker."""
    if enabled == (str(widget["state"]) == "disabled"):
        widget["state"] = "normal" if enabled else "disabled"
    if text and widget["text"] != text:
        widget["text"] = text
    widget.fill = fill or widget.fill
    dress(widget)


def combobox(parent, variable, choices, command, **options):
    """A list to choose from."""
    widget = ttk.Combobox(parent, textvariable=variable, values=choices, width=14,
                          state="readonly", **options)
    widget.bind("<<ComboboxSelected>>", lambda _e: command())

    def on_theme():
        """Also colour the list itself, if it has been opened before."""
        opened = widget.tk.eval(f"ttk::combobox::PopdownWindow {widget}") + ".f.l"
        for option, token in LIST_COLOURS.items():
            widget.tk.call(opened, "configure", f"-{option.lower()}", colour(token))

    widget.on_theme = on_theme
    return widget


def card(parent, title=None, **pack):
    """A box with a thin border. Returns the frame to put things in."""
    outer = paint(frame(parent, highlightthickness=1), highlightbackground=BORDER,
                  highlightcolor=BORDER)
    outer.pack(**{"fill": "x", "pady": (0, px(14)), **pack})
    inner = frame(outer)
    inner.pack(fill="both", expand=True, padx=px(18), pady=px(14))
    if title:
        label(inner, title, 12, "bold").pack(fill="x", pady=(0, px(8)))
    return inner


def table(parent, columns, height=8):
    """A table with a scrollbar. columns: (id, title, width), and the last one stretches."""
    box = frame(parent)
    tree = ttk.Treeview(box, columns=[c[0] for c in columns], show="headings", height=height,
                        selectmode="browse", takefocus=0)
    for column, title, width in columns:
        last = column == columns[-1][0]
        tree.heading(column, text=title, anchor="w")
        tree.column(column, width=px(width), minwidth=px(60), stretch=last, anchor="w")

    def on_theme():
        tree.tag_configure("AUTOMATED", foreground=colour(ROW_AUTOMATED))
        tree.tag_configure("HUMAN", foreground=colour(ROW_HUMAN))

    tree.on_theme = on_theme
    on_theme()
    bar = ttk.Scrollbar(box, orient="vertical", command=tree.yview,
                        style="Card.Vertical.TScrollbar")
    tree.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)
    return box, tree


class Page(tk.Frame):
    """One screen. Put widgets in self.body. Long pages scroll."""

    title = ""
    scrolls = True

    def __init__(self, parent, app):
        super().__init__(parent)
        paint(self, bg=BACKGROUND)
        self.app, self.guard = app, app.guard
        heading = frame(self, BACKGROUND)
        heading.pack(fill="x", padx=px(26), pady=(px(20), px(12)))
        label(heading, self.title, 18, "bold").pack(side="left")
        self.heading = heading
        if not self.scrolls:
            self.body = frame(self, BACKGROUND)
            self.body.pack(fill="both", expand=True, padx=px(26), pady=(0, px(12)))
            return
        bar = ttk.Scrollbar(self, orient="vertical")
        bar.pack(side="right", fill="y")
        self.canvas = paint(tk.Canvas(self, highlightthickness=0, takefocus=0,
                                      yscrollcommand=bar.set), bg=BACKGROUND)
        bar.configure(command=self.canvas.yview)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = frame(self.canvas, BACKGROUND)
        inside = self.canvas.create_window(px(26), 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=(0, 0, e.width, e.height)))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(
            inside, width=e.width - px(26) - px(14)))

    def scroll(self, steps):
        if self.scrolls and self.canvas.yview() != (0.0, 1.0):
            self.canvas.yview_scroll(steps, "units")

    def reveal(self, widget):
        """Scroll until the widget that got the keyboard can be seen."""
        if not self.scrolls or not str(widget).startswith(f"{self.body}."):
            return
        top = widget.winfo_rooty() - self.canvas.winfo_rooty()
        bottom, height = top + widget.winfo_height(), self.canvas.winfo_height()
        if top < 0 or bottom > height:
            move = top - px(20) if top < 0 else bottom - height + px(20)
            self.canvas.yview_moveto(
                (self.canvas.canvasy(0) + move) / max(self.body.winfo_height(), 1))

    def shown(self):
        """Called when the user opens this page."""

    def refresh(self, status):
        """Called a few times a second while this page is open."""


class Repeater:
    """Calls a function again and again, and can really be stopped.

    Every repeating timer of the app goes through here. A timer that outlives its
    window prints "invalid command name" in the console.
    """

    def __init__(self, widget, milliseconds, function):
        self.widget, self.milliseconds, self.function = widget, milliseconds, function
        self.stopped = False
        self.timer = widget.after(milliseconds, self.run)

    def run(self):
        self.timer = None
        try:
            self.function()
        finally:  # one failed call must not stop all later ones
            if not self.stopped:
                self.timer = self.widget.after(self.milliseconds, self.run)

    def stop(self):
        self.stopped = True
        if self.timer is not None:
            self.widget.after_cancel(self.timer)
            self.timer = None
