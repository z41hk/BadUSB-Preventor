"""badusb-guard.exe --selftest: is everything inside the exe? Opens no window."""
from src.classifier import Classifier, resource_path
from src.config import Config
from src.service import model_info
from src.service.self_check import run_self_check

FILES = ("models/badusb_model.joblib", "results/report.txt", "assets/icon.ico")


def check_files():
    for name in FILES:
        if not resource_path(name).exists():
            raise FileNotFoundError(name)
    model_info.tree_scores()


def check_imports():
    """Importing these loads their files but creates no window and no tray icon."""
    import pystray  # noqa: F401
    from pynput import keyboard  # noqa: F401

    from src.ui import app  # noqa: F401  (imports tkinter and every page)


def check_model():
    result = run_self_check(Classifier.load(), Config().min_confidence)
    print("\n".join(f"  {line}" for line in result.lines))
    if not result.passed:
        raise ValueError("the model gave unexpected answers")


def run_selftest():
    failed = False
    for name, check in (("files", check_files), ("imports", check_imports),
                        ("model", check_model)):
        try:
            check()
            print(f"PASS  {name}")
        except Exception as error:  # report every problem, not only the first
            failed = True
            print(f"FAIL  {name}: {type(error).__name__}: {error}")
    print("Self-test", "FAILED" if failed else "passed", flush=True)
    return int(failed)
