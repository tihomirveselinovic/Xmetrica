"""Lists and number fields that the mouse wheel does not change. With Qt's own ones, scrolling a page while the pointer
happens to be over a field changes the choice unnoticed, for example the measure of a variable. The names are those of Qt,
so the style sheet applies to them.

Copyright (C) 2026 Tihomir Veselinovi\u0107 - GPL-3.0-or-later
"""
from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from .. import i18n


class QComboBox(QtWidgets.QComboBox):
    def wheelEvent(self, event):
        event.ignore()                    # the page scrolls instead; the open list still follows the wheel


class QSpinBox(QtWidgets.QSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class QDoubleSpinBox(QtWidgets.QDoubleSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        lang = i18n.language()                       # the decimal comma or point of the language of the windows
        self.setLocale(QtCore.QLocale(lang if lang.isalpha() and len(lang) == 2 else "en"))

    def wheelEvent(self, event):
        event.ignore()
