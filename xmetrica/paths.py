"""Where the program and its bundled files are.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import sys

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))


def app_base_dir() -> str:
    """Folder of the installed program (or of the source tree)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(PACKAGE_DIR)


def resource_path(*parts: str) -> str:
    """A file bundled with the package (xmetrica/<parts>), also inside the PyInstaller build."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "xmetrica", *parts)
    return os.path.join(PACKAGE_DIR, *parts)


def examples_dir() -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "examples")
    return os.path.join(app_base_dir(), "examples")


def docs_dir() -> str:
    """The documentation (docs/, with the user guide in docs/guide); VALIDATION.md is next to it."""
    base = getattr(sys, "_MEIPASS", None)
    return os.path.join(base or app_base_dir(), "docs")


def is_inside(path: str, folder: str) -> bool:
    """True when path is the folder or somewhere below it."""
    try:
        a, b = (os.path.normcase(os.path.realpath(p)) for p in (path, folder))
        return os.path.commonpath([a, b]) == b
    except ValueError:                 # different drives
        return False
