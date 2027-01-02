"""The desktop app: main window, menu, tray and everything that ties them together."""
import queue
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

from src.alert import lock_workstation
from src.classifier import Classifier, resource_path
from src.service import startup
from src.service.guard import Guard
from src.service.settings import SettingsStore
from src.service.single_instance import SingleInstance
from src.ui import theme
from src.ui.about_page import AboutPage
from src.ui.dashboard import DashboardPage
from src.ui.history_page import HistoryPage
from src.ui.schedule_page import SchedulePage
from src.ui.settings_page import SettingsPage
from src.ui.tests_page import TestsPage
from src.ui.theme import px
from src.ui.tray import Tray
from src.ui.warning import WarningWindow
from src.version import VERSION

PAGES = (DashboardPage, SchedulePage, TestsPage, HistoryPage, SettingsPage, AboutPage)


class App:
    def __init__(self, root, guard, instance, make_tray=Tray):
        self.root, self.guard, self.instance = root, guard, instance
        self.messages = queue.SimpleQueue()  # from the tray and the test thread
        self.warning, self.tray, self.page = None, None, None
        self.told_about_tray = False
        theme.set_up(root)
        root.title(f"BadUSB Guard {VERSION}")
        root.geometry(f"{px(1020)}x{px(720)}")
        root.minsize(px(820), px(560))
        root.iconphoto(True, theme.picture("app", lambda: theme.icons.shield(256, theme.BLUE)))
        root.protocol("WM_DELETE_WINDOW", self.close_window)
        root.report_callback_exception = self.unexpected
        self.build()
        try:
            self.tray = make_tray(self.messages)
        except Exception:  # without a tray the app is still useful
            self.notice("The tray icon could not be shown, so closing the window quits "
                        "BadUSB Guard.")
        root.bind_all("<MouseWheel>", lambda e: self.page.scroll(-1 if e.delta > 0 else 1))
        self.open_page("Dashboard")
        self.repeater = theme.Repeater(root, 100, self.poll)

    def build(self):
        side = tk.Frame(self.root, bg=theme.SIDEBAR, width=px(200))
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        name = tk.Frame(side, bg=theme.SIDEBAR)
        name.pack(fill="x", padx=px(16), pady=px(22))
        tk.Label(name, image=theme.picture("logo", lambda: theme.icons.shield(
            px(34), theme.BLUE)), bg=theme.SIDEBAR).pack(side="left", padx=(0, px(10)))
        theme.label(name, "BadUSB Guard", 12, "bold", "white").pack(side="left")
        main = tk.Frame(self.root, bg=theme.BACKGROUND)
        main.pack(side="left", fill="both", expand=True)

        self.notice_bar = tk.Frame(main, bg="#fff4d6")
        self.notice_text = theme.wrapped(self.notice_bar, "", 10, theme.TEXT)
        theme.button(self.notice_bar, "Dismiss", self.hide_notice, None, 9).pack(
            side="right", padx=px(12), pady=px(6))
        self.notice_text.pack(side="left", fill="x", expand=True, padx=px(16), pady=px(8))

        self.holder = tk.Frame(main, bg=theme.BACKGROUND)
        self.holder.pack(fill="both", expand=True)
        self.pages, self.menu = {}, {}
        for page_class in PAGES:
            title = page_class.title
            self.pages[title] = page_class(self.holder, self)
            self.menu[title] = tk.Button(
                side, text=f"   {title}", compound="left", anchor="w", font=theme.font(11),
                image=theme.picture(("menu", title), lambda t=title: theme.icons.menu_icon(
                    t, px(18), theme.SIDEBAR_TEXT)),
                bg=theme.SIDEBAR, fg=theme.SIDEBAR_TEXT, activeforeground="white",
                activebackground=theme.SIDEBAR_CHOSEN, relief="flat", bd=0, highlightthickness=0,
                padx=px(18), pady=px(10), takefocus=0, cursor="hand2",
                command=lambda t=title: self.open_page(t))
            self.menu[title].pack(fill="x")
        tk.Button(side, text="Quit", command=self.quit, font=theme.font(9), bg=theme.SIDEBAR,
                  fg=theme.SIDEBAR_TEXT, activebackground=theme.SIDEBAR_CHOSEN,
                  activeforeground="white", relief="flat", bd=0, highlightthickness=0,
                  takefocus=0, cursor="hand2").pack(side="bottom", pady=(0, px(14)))
        theme.label(side, f"Version {VERSION}", 9, colour="#8ea3bb").pack(side="bottom")

    # --- called by the pages -----------------------------------------------------------

    def open_page(self, title):
        if self.page is not None:
            if self.page is self.pages["Test"] and title != "Test":
                self.page.cancel()  # never type while the test box is hidden
            self.page.pack_forget()
        self.page = self.pages[title]
        self.page.pack(fill="both", expand=True)
        for name, button in self.menu.items():
            button["bg"] = theme.SIDEBAR_CHOSEN if name == title else theme.SIDEBAR
        self.page.shown()
        self.refresh()

    def pause(self):
        self.guard.pause()
        self.refresh()

    def lock_pc(self):
        if not lock_workstation():
            self.notice("Windows did not lock the PC.")

    def tray_works(self):
        return bool(self.tray and self.tray.works())

    def notice(self, text, good=False):
        colour = "#dff3e6" if good else "#fff4d6"
        self.notice_bar["bg"] = self.notice_text["bg"] = colour
        self.notice_text["text"] = text
        self.notice_bar.pack(fill="x", before=self.holder)

    def hide_notice(self):
        self.notice_bar.pack_forget()

    def attempt(self, problem, function, *args):
        """Run something that can fail on a full disk or a blocked file."""
        try:
            function(*args)
            return True
        except OSError as error:
            self.notice(f"{problem}. ({error.strerror or error})")
            return False

    def ask(self, title, question):
        return messagebox.askyesno(title, question, parent=self.root, default="no",
                                   icon="warning")

    def ask_save_path(self, name, kinds):
        return filedialog.asksaveasfilename(parent=self.root, initialfile=name, filetypes=kinds,
                                            defaultextension=kinds[0][1][1:])

    # --- ten times a second ---------------------------------------------------------------

    def poll(self):
        if self.instance.should_show():
            self.show_window()
        for waiting in (self.guard.events, self.messages):
            while not waiting.empty():
                kind, value = waiting.get()
                self.receive(kind, value)
                if self.repeater.stopped:
                    return  # that was Quit
        self.refresh()

    def receive(self, kind, value):
        if kind == "activity":
            self.pages["Dashboard"].add_activity(value)
            self.pages["History"].outdated = True
        elif kind == "alert":
            self.warn(value)
        elif kind == "released":
            self.released(value)
        elif kind == "unblock":
            self.guard.unblock_now()
        elif kind == "notice":
            self.notice(value)
        elif kind == "self_check":
            self.pages["Schedule"].show_self_check(value)
            if not value.passed:
                self.notice("The self-check FAILED. See the Schedule page.")
                self.notify("Self-check failed", "Open BadUSB Guard to see the details.")
        elif kind == "test":
            self.pages["Test"].done(value)
        elif kind == "open":
            self.show_window()
        elif kind == "toggle":
            self.pages["Dashboard"].toggle()
        elif kind == "pause":
            self.pause()
        elif kind == "quit":
            self.quit()

    def refresh(self):
        status = self.guard.status()
        self.page.refresh(status)
        if self.page is not self.pages["Dashboard"]:
            self.pages["Dashboard"].refresh(status)  # its button also serves the tray
        if self.warning:
            self.warning.refresh()
        if self.tray:
            self.tray.show(status)

    def notify(self, title, text):
        if self.tray:
            self.tray.notify(title, text)

    def warn(self, activity):
        """Show a fresh popup. If that fails, the tray and the main window still tell."""
        self.close_warning()
        demo, blocked = self.guard.alerts.demo, self.guard.alerts.blocked
        try:
            self.warning = WarningWindow(
                self.root, activity, self.guard, self.warning_closed,
                lambda: self.notice("Windows did not lock the PC."))
        except Exception as error:  # a detection must never pass in silence
            self.warning = None
            self.guard.popup_failed(error)
            self.notice("Automated typing was detected, but the warning window could not be "
                        "shown." + (" The keyboard is blocked. Lock the PC and unlock it "
                                    "again." if blocked else ""))
            self.show_window()
        if not demo:
            self.notify("Keyboard blocked" if blocked else "Automated typing detected",
                        f"{activity.reason.capitalize()} ({activity.confidence:.0%} confidence)."
                        + (" Lock the PC and unlock it again to type." if blocked else ""))

    def warning_closed(self):
        self.warning = None

    def close_warning(self):
        if self.warning is not None:
            window, self.warning = self.warning.window, None
            window.destroy()

    def released(self, text):
        self.close_warning()
        self.notice(text, good=True)
        self.notify("Keyboard unblocked", text)

    # --- window and tray ---------------------------------------------------------------------

    def show_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def start_minimised(self):
        """Hide, but come back if the tray icon does not appear within 5 seconds."""
        if self.tray:
            self.root.withdraw()
            self.root.after(5000, lambda: None if self.tray.works() else self.show_window())

    def close_window(self):
        if not (self.guard.settings.close_to_tray and self.tray_works()):
            self.quit()
            return
        self.pages["Test"].cancel()
        self.root.withdraw()
        if not self.told_about_tray:
            self.told_about_tray = True
            self.notify("BadUSB Guard is still running",
                        "Right-click the shield near the clock to quit.")

    def quit(self):
        self.guard.close()  # first, because it gives the keyboard back
        self.pages["Test"].cancel()
        self.repeater.stop()
        if self.tray:
            self.tray.stop()
        self.instance.close()
        for timer in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(timer)
        self.root.destroy()

    def unexpected(self, kind, error, trace):
        """Instead of a traceback nobody sees, because the exe has no console."""
        self.guard.store.log_error("The window had a problem", error)
        self.notice(f"Something went wrong ({kind.__name__}). If it happens again, please "
                    "restart BadUSB Guard.")


def sharp_on_high_resolution():
    """Without this, Windows enlarges the window and the text looks blurry."""
    if sys.platform == "win32":
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            # Own taskbar icon and notifications, also when run from source
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BadUSBGuard.App")
        except (AttributeError, OSError):
            pass


def show_error(text):
    """A message that works even when tkinter does not."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, "BadUSB Guard", 0x10)
    else:
        print(text, file=sys.stderr)


def run(minimised=False):
    instance = SingleInstance()
    if not instance.is_first:
        instance.ask_first_to_show()
        return 0
    guard = None
    try:
        sharp_on_high_resolution()
        root = tk.Tk()
        root.withdraw()  # no half-drawn window while everything loads
        guard = Guard(SettingsStore(), Classifier.load())
        startup.repair()
        app = App(root, guard, instance)
        if sys.platform == "win32":
            root.iconbitmap(default=str(resource_path("assets/icon.ico")))
        guard.run()
        root.deiconify()
        if minimised or guard.settings.start_minimised:
            app.start_minimised()
    except Exception as error:  # the last place to tell the user anything
        if guard:
            guard.close()
        show_error(f"BadUSB Guard could not start.\n\n{type(error).__name__}: {error}\n\n"
                   "Try downloading it again, or check if your antivirus removed a file.")
        return 1
    root.mainloop()
    return 0
