"""The window interface (Qt).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import sys


def make_app(saved: bool = False):
    """saved: with the language and the look chosen in the settings (the tests use English and the light look)"""
    from PySide6.QtWidgets import QApplication
    from . import style
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Xmetrica")
    app.setOrganizationName("Xmetrica")
    app.setStyle("Fusion")
    style.use(app)
    if saved:
        from . import preferences
        preferences.apply(app, *preferences.saved())
    return app


def close_windows():
    """Delete all windows while Qt still runs. Left to Python's exit, a dialog that was used could be deleted
    after the application object, which crashed the program at the very end."""
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        return
    for w in app.topLevelWidgets():
        w.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def main(project_path: str | None = None) -> int:
    app = make_app(saved=True)
    from .main_window import MainWindow
    app._xmetrica_window = MainWindow(project_path)
    app._xmetrica_window.show()
    code = app.exec()
    close_windows()
    return code
