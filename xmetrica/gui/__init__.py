"""The window interface (Qt).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import sys


def make_app():
    from PySide6.QtWidgets import QApplication
    from .style import STYLE
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Xmetrica")
    app.setOrganizationName("Xmetrica")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    return app


def main(project_path: str | None = None) -> int:
    app = make_app()
    from .main_window import MainWindow
    w = MainWindow(project_path)
    w.show()
    return app.exec()
