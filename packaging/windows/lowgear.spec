# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs, copy_metadata
from lowgear.tray import tray_icon_image

here = Path(SPECPATH)
icon = Path(workpath) / "lowgear.ico"
tray_icon_image(256).save(icon)
analysis = Analysis(
    [str(here / "desk_entry.py"), str(here / "cli_entry.py")],
    binaries=[b for b in collect_dynamic_libs("uiautomation") if "X64" in b[0]] + collect_dynamic_libs("vosk") + collect_dynamic_libs("llama_cpp"),
    datas=copy_metadata("keyring"),
    hiddenimports=[
        "_cffi_backend", "llama_cpp", "vosk", "jinja2.ext",
        "pynput.keyboard._win32", "pynput.mouse._win32", "pynput._util.win32",
        "pystray._win32", "pyautogui._pyautogui_win", "comtypes.stream",
        "comtypes.client._generate", "comtypes.gen", "keyring.backends.Windows",
        "win32ctypes.core.ctypes", "win32ctypes.pywin32.win32cred",
    ],
    excludes=["pytest", "setuptools._vendor.autocommand", "IPython"],
)
archive = PYZ(analysis.pure)


def executable(entry, name, console):
    scripts = [s for s in analysis.scripts if s[0] not in ("desk_entry", "cli_entry") or s[0] == entry]
    assert scripts[-1][0] == entry
    return EXE(archive, scripts, [], name=name, console=console, icon=str(icon),
               exclude_binaries=True, strip=False, upx=False)


portable = COLLECT(
    executable("desk_entry", "Lowgear", False),
    executable("cli_entry", "lowgear-cli", True),
    analysis.binaries, analysis.datas,
    name="Lowgear", strip=False, upx=False,
)
