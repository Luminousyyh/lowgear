"""No-console entry point for the portable desktop."""

import multiprocessing
import sys
import tempfile
import time
from pathlib import Path

from lowgear.app import LowgearApp, run_app


def self_test() -> None:
    """Open Tk off screen and exercise the real desk button without desktop hooks."""
    import tkinter as tk

    import keyring.backends.Windows
    import numpy
    import pyautogui
    import pynput.keyboard
    import pystray
    import sounddevice
    import uiautomation
    import websockets.sync.client
    from PIL import ImageTk

    with tempfile.TemporaryDirectory(prefix="Lowgear check ") as tmp:
        root = tk.Tk()
        root.withdraw()
        try:
            desk = LowgearApp(root, tk, ImageTk, integrations=False, out_dir=Path(tmp))
            from lowgear.panel import Pocket

            desk.panel = Pocket(desk)
            desk.panel.demo.invoke()
            deadline = time.monotonic() + 25
            while desk.running and time.monotonic() < deadline:
                root.update()
                time.sleep(.03)
            if desk.status_var.get() != "Demo complete" or not desk.last_report or not desk.last_report.is_file():
                raise RuntimeError("The desktop demo did not produce a report.")
            if desk.current_step != 4 or desk.preview_photo is None:
                raise RuntimeError("The Tk preview did not render four steps.")
            desk.panel.render()
            if not desk.panel.final or not desk.panel.photo:
                raise RuntimeError("The popover did not render the demo.")
        finally:
            root.destroy()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    if sys.argv[1:] == ["--self-test"]:
        try:
            self_test()
        except Exception:
            import traceback

            Path("desk-check-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
            sys.exit(1)
    else:
        try:
            sys.exit(run_app())
        except Exception as exc:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                0, f"Extract the entire Lowgear ZIP before starting.\n\n{exc}", "Lowgear", 16
            )
            sys.exit(1)
