"""A yes or no question in the colours of the app. The one of Windows is always light."""
import tkinter as tk

from src.ui import theme, title_bar
from src.ui.theme import px


def ask(root, title, question, yes):
    """Wait for an answer. Only a click on the red button is a yes."""
    answer = []
    window = theme.paint(tk.Toplevel(root), bg=theme.SURFACE)
    window.withdraw()  # no flash of an empty window
    window.title(title)
    window.resizable(False, False)
    window.transient(root)
    theme.label(window, title, 13, "bold").pack(anchor="w", padx=px(24), pady=(px(20), px(6)))
    theme.label(window, question, wraplength=px(360)).pack(anchor="w", padx=px(24))
    buttons = theme.frame(window)
    buttons.pack(anchor="e", padx=px(24), pady=px(20))

    def choose():
        answer.append(True)
        window.destroy()

    theme.button(buttons, yes, choose, theme.DANGER).pack(side="right")
    cancel = theme.button(buttons, "Cancel", window.destroy, theme.SURFACE, keyboard=True)
    cancel.pack(side="right", padx=px(8))
    window.bind("<Escape>", lambda _e: window.destroy())
    title_bar.match(window, theme.name == "dark")
    window.geometry(f"+{root.winfo_rootx() + px(260)}+{root.winfo_rooty() + px(160)}")
    window.deiconify()
    window.grab_set()
    cancel.focus_set()
    try:
        root.wait_window(window)
    except tk.TclError:
        pass  # the app was closed from the tray
    return bool(answer)
