"""The icon in the system tray, next to the clock.

pystray runs its menu on its own thread and tkinter must only be used from the
main thread, so a click only puts a word in the app's queue.
"""
from src.ui import icons
from src.ui.palette import ON_COLOUR, THEMES
from src.ui.theme import STATE_LOOK


def harmless(method):
    """The tray is an extra. If Windows refuses a change to it, the app goes on."""
    def wrapper(*args):
        try:
            return method(*args)
        except Exception:  # pystray raises different kinds on different systems
            return None
    return wrapper


class Tray:
    def __init__(self, messages, taskbar="dark"):
        import pystray  # imported here, because it fails on a system without a tray

        self.messages, self.state, self.running = messages, None, False
        self.taskbar = taskbar  # "light" or "dark"
        item = pystray.MenuItem
        self.icon = pystray.Icon("badusb-guard", self.draw("starting"), "BadUSB Guard", (
            item("Open BadUSB Guard", self.send("open"), default=True),
            item("Unblock keyboard now", self.send("unblock"),
                 enabled=lambda _item: self.state == "blocked"),
            item(lambda _item: "Stop protection" if self.running else "Start protection",
                 self.send("toggle"), enabled=lambda _item: self.state != "blocked"),
            item("Pause for 15 minutes", self.send("pause"),
                 enabled=lambda _item: self.state == "on"),
            pystray.Menu.SEPARATOR,
            item("Quit", self.send("quit"))))
        self.icon.run_detached()

    def draw(self, state):
        """On a dark taskbar the shield gets a white edge, so it does not disappear."""
        colours, (token, symbol) = THEMES[self.taskbar], STATE_LOOK[state]
        return icons.shield(64, colours[token], symbol,
                            rim=colours[ON_COLOUR] if self.taskbar == "dark" else None)

    @harmless
    def match_taskbar(self, taskbar):
        if taskbar != self.taskbar:
            self.taskbar = taskbar
            self.icon.icon = self.draw(self.state or "starting")

    def send(self, word):
        return lambda _icon, _item: self.messages.put((word, None))

    def works(self):
        return bool(self.icon.visible)

    @harmless
    def show(self, status):
        """Match the picture, text and menu to the status."""
        if status.state == self.state:
            return
        self.state = status.state
        self.running = status.state in ("on", "starting", "interrupted", "problem", "blocked")
        self.icon.icon = self.draw(status.state)
        self.icon.title = f"BadUSB Guard: {status.title}"
        self.icon.update_menu()

    @harmless
    def notify(self, title, text):
        if self.works():
            self.icon.notify(text, title)

    @harmless
    def stop(self):
        self.icon.stop()
