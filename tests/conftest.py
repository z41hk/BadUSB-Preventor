"""Shared by the tests: a real window where that is possible, never on GitHub."""
import os
import tkinter as tk

import pytest


@pytest.fixture
def real_window():
    """A real Tk window. GitHub's Windows machine cannot start Tk reliably."""
    if os.environ.get("CI"):
        pytest.skip("No real windows on GitHub Actions")
    try:
        window = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"Tk cannot start here: {str(error).strip().splitlines()[0]}")
    yield window
    try:
        window.destroy()
    except tk.TclError:
        pass  # the test closed it
