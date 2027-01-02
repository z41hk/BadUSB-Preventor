"""Colours, fonts and the few widgets every page uses."""
import sys
import tkinter as tk
from tkinter import ttk

from src.ui import icons

BACKGROUND, CARD, BORDER = "#f3f6fa", "#ffffff", "#d9e1ec"
TEXT, MUTED = "#1b2838", "#566579"
SIDEBAR, SIDEBAR_CHOSEN, SIDEBAR_TEXT = "#14243a", "#24405f", "#c9d6e6"
BLUE, GREEN, RED, AMBER = icons.BLUE, icons.GREEN, icons.RED, icons.AMBER
GREY = "#66758a"

# Colour and shield sign for each state in Status.state
STATE_LOOK = {
    "on": (GREEN, "check"), "starting": (GREY, "dots"), "off": (RED, "cross"),
    "blocked": (RED, "lock"), "interrupted": (AMBER, "dots"), "problem": (RED, "cross"), "schedule": (AMBER, "pause"), "paused": (AMBER, "pause"),
}

FAMILY = "Segoe UI" if sys.platform == "win32" else "Open Sans"
pictures = {}   # Tk forgets a picture unless Python keeps a reference to it
scale = 1.0


def font(size=10, weight="normal"):
    return (FAMILY, size, weight)


def px(pixels):
    """Pixels on a normal screen, more on a high-resolution one."""
    return round(pixels * scale)


def picture(key, draw):
    """Make each picture only once."""
    if key not in pictures:
        pictures[key] = tk.PhotoImage(data=icons.png_data(draw()))
    return pictures[key]


def shield(size, state):
    colour, symbol = STATE_LOOK[state]
    return picture(("shield", size, state), lambda: icons.shield(px(size), colour, symbol))


def set_up(root):
    global scale
    pictures.clear()
    scale = max(root.winfo_fpixels("1i") / 96, 1.0)
    root.configure(bg=BACKGROUND)
    style = ttk.Style(root)
    style.theme_use("clam")  # the same on every Windows version, and it takes our colours
    style.configure(".", background=CARD, foreground=TEXT, font=font(),
                    bordercolor=BORDER, lightcolor=CARD, darkcolor=CARD)
    style.configure("Treeview", rowheight=px(28), fieldbackground=CARD, background=CARD,
                    borderwidth=0)
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    style.configure("Treeview.Heading", background="#e9eef5", foreground=MUTED,
                    font=font(9, "bold"), relief="flat", padding=px(6))
    style.map("Treeview.Heading", background=[("active", "#e9eef5")])
    style.map("Treeview", background=[("selected", "#dbe8fd")], foreground=[("selected", TEXT)])
    style.configure("TEntry", padding=px(5), fieldbackground=CARD)
    style.configure("TCombobox", padding=px(5), arrowsize=px(14), background=CARD)
    style.map("TCombobox", fieldbackground=[("readonly", CARD)], foreground=[("readonly", TEXT)],
              selectbackground=[("readonly", CARD)], selectforeground=[("readonly", TEXT)])
    for name in ("TEntry", "TCombobox"):
        style.map(name, bordercolor=[("focus", BLUE)])
    style.configure("Vertical.TScrollbar", background="#c8d2df", troughcolor=BACKGROUND,
                    bordercolor=BACKGROUND, width=px(10), borderwidth=0, gripcount=0, gripsize=0)
    # Only a bar, without arrows. It disappears when there is nothing to scroll.
    style.layout("Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {
        "sticky": "ns", "children": [("Vertical.Scrollbar.thumb", {
            "expand": "1", "sticky": "nswe"})]})])
    style.map("Vertical.TScrollbar", background=[("disabled", BACKGROUND)],
              lightcolor=[("disabled", BACKGROUND)], darkcolor=[("disabled", BACKGROUND)])
    for kind, widget in (("radio", "TRadiobutton"), ("switch", "TCheckbutton")):
        add_choice_style(style, kind, widget)


def add_choice_style(style, kind, widget):
    """Replace the old-looking check and radio marks with our own pictures."""
    size = 18 if kind == "switch" else 16
    off, on = (picture((kind, chosen), lambda chosen=chosen: icons.choice_icon(
        kind, chosen, px(size), BLUE, "#a7b4c4")) for chosen in (False, True))
    if f"{kind}.mark" not in style.element_names():
        style.element_create(f"{kind}.mark", "image", off, ("selected", on))
    style.layout(widget, [(f"{widget[1:]}.padding", {"sticky": "nswe", "children": [
        (f"{kind}.mark", {"side": "left", "sticky": ""}),
        (f"{widget[1:]}.label", {"side": "left", "sticky": "nswe"})]})])
    style.configure(widget, background=CARD, padding=(0, px(4)))
    style.map(widget, background=[("active", CARD)])


def label(parent, text="", size=10, weight="normal", colour=TEXT, **options):
    return tk.Label(parent, text=text, font=font(size, weight), fg=colour, bg=parent["bg"],
                    anchor="w", justify="left", **options)


def wrapped(parent, text="", size=10, colour=MUTED, weight="normal"):
    """A label that breaks its lines to fit the window."""
    widget = label(parent, text, size, weight, colour)
    widget.bind("<Configure>", lambda e: widget.configure(wraplength=max(e.width - 2, 50)))
    return widget


def button(parent, text, command, colour=BLUE, size=10, **options):
    """A flat button. Mouse only: takefocus=0 stops a fake keyboard from pressing it."""
    plain = colour is None
    widget = tk.Button(
        parent, text=text, command=command, font=font(size, "bold" if not plain else "normal"),
        bg=CARD if plain else colour, fg=TEXT if plain else "white",
        activebackground="#e9eef5" if plain else colour,
        activeforeground=TEXT if plain else "white", disabledforeground="#98a5b5",
        relief="flat", bd=0, highlightthickness=1,
        highlightbackground=BORDER if plain else colour, takefocus=0, cursor="hand2",
        padx=px(14), pady=px(6), **options)
    widget.colour = widget["bg"]
    return widget


def set_button(widget, enabled, text=None, colour=None):
    """Change a button only if needed, so it does not flicker."""
    if colour:
        widget.colour = colour
        widget["activebackground"] = colour
    fill = widget.colour if enabled else "#eef2f7"
    options = {"state": "normal" if enabled else "disabled", "bg": fill,
               "highlightbackground": BORDER if fill in (CARD, "#eef2f7") else fill}
    if text:
        options["text"] = text
    for name, value in options.items():
        if str(widget[name]) != value:
            widget[name] = value


def card(parent, title=None, **pack):
    """A white box with a thin border. Returns the frame to put things in."""
    outer = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER,
                     highlightcolor=BORDER)
    outer.pack(**{"fill": "x", "pady": (0, px(14)), **pack})
    inner = tk.Frame(outer, bg=CARD)
    inner.pack(fill="both", expand=True, padx=px(18), pady=px(14))
    if title:
        label(inner, title, 12, "bold").pack(fill="x", pady=(0, px(8)))
    return inner


def table(parent, columns, height=8):
    """A table with a scrollbar. columns: (id, title, width), and the last one stretches."""
    frame = tk.Frame(parent, bg=CARD)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", height=height,
                        selectmode="browse", takefocus=0)
    for name, title, width in columns:
        last = name == columns[-1][0]
        tree.heading(name, text=title, anchor="w")
        tree.column(name, width=px(width), minwidth=px(60), stretch=last, anchor="w")
    tree.tag_configure("AUTOMATED", foreground=RED)
    tree.tag_configure("HUMAN", foreground=GREEN)
    bar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)
    return frame, tree


class Page(tk.Frame):
    """One screen. Put widgets in self.body. Long pages scroll."""

    title = ""
    scrolls = True

    def __init__(self, parent, app):
        super().__init__(parent, bg=BACKGROUND)
        self.app, self.guard = app, app.guard
        heading = tk.Frame(self, bg=BACKGROUND)
        heading.pack(fill="x", padx=px(26), pady=(px(20), px(12)))
        label(heading, self.title, 18, "bold").pack(side="left")
        self.heading = heading
        if not self.scrolls:
            self.body = tk.Frame(self, bg=BACKGROUND)
            self.body.pack(fill="both", expand=True, padx=px(26), pady=(0, px(12)))
            return
        bar = ttk.Scrollbar(self, orient="vertical")
        bar.pack(side="right", fill="y")
        self.canvas = tk.Canvas(self, bg=BACKGROUND, highlightthickness=0,
                                yscrollcommand=bar.set)
        bar.configure(command=self.canvas.yview)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=BACKGROUND)
        inside = self.canvas.create_window(px(26), 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=(0, 0, e.width, e.height)))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(
            inside, width=e.width - px(26) - px(14)))

    def scroll(self, steps):
        if self.scrolls and self.canvas.yview() != (0.0, 1.0):
            self.canvas.yview_scroll(steps, "units")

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
