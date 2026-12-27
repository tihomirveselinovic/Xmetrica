"""Look of the program: every colour, size and control of the windows is defined here and nowhere else.

A theme is a set of named colours; color("ok") gives the one in use. The style sheet and the icons are made from
them, so another theme needs only another set of the same names.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from ..paths import resource_path

THEMES = {
    "light": {
        "page": "#ffffff",            # the page and the fields
        "side": "#f6f7f9",            # side columns, table headers
        "hover": "#eef1f5",
        "box": "#f3f6fb",             # a box that stands out quietly
        "line": "#e3e6eb",            # between things
        "field_line": "#c3c9d2",      # around things that can be used
        "text": "#1c2026",
        "soft": "#565d68",            # explanations
        "faint": "#8a909a",           # not a likely choice, disabled
        "accent": "#2460c4",
        "accent_dark": "#1c4fa5",
        "accent_soft": "#e8effb",
        "on_accent": "#ffffff",
        "ok": "#1d7a46",
        "warn": "#8f5400",
        "error": "#b3261e",
        "off": "#f2f3f5",             # disabled background
        "scroll": "#c9ced6",
        "scroll_hover": "#a8aeb8",
    },
    "dark": {
        "page": "#1c1f26",
        "side": "#16181e",
        "hover": "#2a2f39",
        "box": "#232936",
        "line": "#343a46",
        "field_line": "#596273",
        "text": "#e7e9ee",
        "soft": "#b0b7c3",
        "faint": "#7f8896",
        "accent": "#74a5f2",
        "accent_dark": "#92b9f6",
        "accent_soft": "#24334d",
        "on_accent": "#0d1420",
        "ok": "#6cc796",
        "warn": "#e2ad5c",
        "error": "#f28b82",
        "off": "#252a33",
        "scroll": "#454d5b",
        "scroll_hover": "#5b6474",
    },
}
_theme = "light"

FONTS = "'Segoe UI', 'Noto Sans', Arial"
SIZES = {"title": "17pt", "text": "10pt", "small": "9pt"}
GAP = 10                 # between neighbours
MARGIN = 28              # around a page


def theme() -> str:
    return _theme


def color(name: str) -> str:
    return THEMES[_theme][name]


def stylesheet() -> str:
    c = THEMES[_theme]
    img = "controls:"            # Qt search path, see use()
    end = "-dark.svg" if _theme == "dark" else ".svg"
    return f"""
QWidget {{ font-family: {FONTS}; font-size: {SIZES['text']}; color: {c['text']}; }}
QMainWindow, QDialog, QMessageBox, QWidget#page {{ background: {c['page']}; }}
QToolTip {{ background: {c['text']}; color: {c['page']}; border: none; padding: 5px 8px; }}

QMenuBar {{ background: {c['page']}; border-bottom: 1px solid {c['line']}; padding: 2px 6px; }}
QMenuBar::item {{ padding: 5px 10px; border-radius: 6px; background: transparent; }}
QMenuBar::item:selected {{ background: {c['hover']}; }}
QMenu {{ background: {c['page']}; border: 1px solid {c['field_line']}; padding: 5px; }}
QMenu::item {{ padding: 6px 28px 6px 26px; border-radius: 5px; }}
QMenu::item:selected {{ background: {c['accent_soft']}; color: {c['text']}; }}
QMenu::item:disabled {{ color: {c['faint']}; }}
QMenu::separator {{ height: 1px; background: {c['line']}; margin: 5px 8px; }}
QMenu::indicator {{ width: 14px; height: 14px; left: 6px; border: 1px solid {c['field_line']}; border-radius: 4px; }}
QMenu::indicator:exclusive {{ border-radius: 7px; }}
QMenu::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; image: url({img}check{end}); }}

QWidget#side {{ background: {c['side']}; border-right: 1px solid {c['line']}; }}
QWidget#side QLabel {{ background: transparent; }}
QListWidget#steps {{ background: transparent; border: none; border-radius: 0; padding: 12px 8px; outline: none; }}
QListWidget#steps::item {{ padding: 9px 10px; border-radius: 8px; margin: 1px 0; color: {c['soft']}; }}
QListWidget#steps::item:selected {{ background: {c['accent_soft']}; color: {c['accent']}; }}
QListWidget#steps::item:hover:!selected {{ background: {c['hover']}; }}
QListWidget#planList {{ background: transparent; border: none; outline: none; }}
QListWidget#planList::item {{ padding: 8px; border-radius: 8px; margin: 1px 0; }}
QListWidget#planList::item:hover:!selected {{ background: {c['hover']}; }}
QListWidget#planList::item:selected {{ background: {c['accent_soft']}; color: {c['text']}; }}
QSplitter::handle {{ background: transparent; width: 1px; }}

QLabel#h1 {{ font-size: {SIZES['title']}; font-weight: 600; }}
QLabel#lead {{ color: {c['soft']}; }}
QLabel#small {{ color: {c['soft']}; font-size: {SIZES['small']}; }}
QLabel#section {{ color: {c['soft']}; font-weight: 600; }}
QLabel#strong {{ font-weight: 600; }}
QLabel#ok {{ color: {c['ok']}; font-weight: 600; }}
QLabel#warn {{ color: {c['warn']}; font-weight: 600; }}
QLabel#info {{ color: {c['accent']}; font-weight: 600; }}
QLabel#problem {{ color: {c['error']}; font-size: {SIZES['small']}; }}
QFrame#suggest {{ background: {c['box']}; border-radius: 10px; }}

QPushButton {{ background: {c['page']}; border: 1px solid {c['field_line']}; border-radius: 8px; padding: 7px 15px; }}
QPushButton:hover {{ background: {c['hover']}; }}
QPushButton:pressed {{ background: {c['line']}; }}
QPushButton:focus {{ border-color: {c['accent']}; }}
QPushButton:disabled {{ color: {c['faint']}; background: {c['off']}; border-color: {c['line']}; }}
QPushButton::menu-indicator {{ image: url({img}chevron-down{end}); width: 14px; height: 14px;
                               subcontrol-origin: padding; subcontrol-position: center right; right: 9px; }}
QPushButton#menu {{ padding-right: 32px; }}
QPushButton#primary {{ background: {c['accent']}; color: {c['on_accent']}; border: 1px solid {c['accent']}; }}
QPushButton#primary:hover, QPushButton#primary:pressed {{ background: {c['accent_dark']}; border-color: {c['accent_dark']}; }}
QPushButton#primary:focus {{ border-color: {c['text']}; }}
QPushButton#primary:disabled {{ color: {c['faint']}; background: {c['off']}; border-color: {c['line']}; }}
QPushButton#quiet {{ background: transparent; border: 1px solid transparent; padding: 4px 8px; color: {c['soft']};
                     font-size: {SIZES['small']}; }}
QPushButton#quiet:hover {{ background: {c['hover']}; }}
QPushButton#quiet:focus {{ border-color: {c['accent']}; }}
QPushButton#card {{ text-align: left; padding: 0; border-radius: 10px; border: 1px solid {c['line']}; }}
QPushButton#card:hover {{ background: {c['page']}; border-color: {c['field_line']}; }}
QPushButton#card:focus {{ border-color: {c['accent']}; }}
QPushButton#card:checked {{ border: 2px solid {c['accent']}; background: {c['accent_soft']}; }}
QPushButton#card QLabel {{ background: transparent; }}

QLineEdit, QTextEdit, QPlainTextEdit, QTextBrowser, QTableView, QListView, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {c['page']}; border: 1px solid {c['line']}; border-radius: 8px;
    selection-background-color: {c['accent_soft']}; selection-color: {c['text']}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{ border-color: {c['field_line']}; padding: 6px 9px; min-height: 18px; }}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border-color: {c['accent']}; }}
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{
    background: {c['off']}; color: {c['faint']}; border-color: {c['line']}; }}
QComboBox {{ padding-right: 28px; combobox-popup: 0; }}
QComboBoxPrivateContainer {{ background: {c['page']}; border: none; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url({img}chevron-down{end}); width: 15px; height: 15px; }}
QComboBox QAbstractItemView {{ border: 1px solid {c['field_line']}; border-radius: 0; padding: 4px; outline: none; }}
QComboBox QAbstractItemView::item {{ min-height: 26px; padding: 2px 6px; }}
QComboBox#cell {{ border: none; border-radius: 0; background: transparent; padding: 2px 18px 2px 6px; }}
QComboBox#cell:hover, QComboBox#cell:focus {{ background: {c['hover']}; }}
QSpinBox, QDoubleSpinBox {{ padding-right: 0; min-width: 88px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-position: top right; width: 22px; border: none; margin: 2px 2px 0 0; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-position: bottom right; width: 22px; border: none; margin: 0 2px 2px 0; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({img}chevron-up{end}); width: 12px; height: 12px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({img}chevron-down{end}); width: 12px; height: 12px; }}
QAbstractSpinBox QLineEdit {{ border: none; background: transparent; padding: 0 0 0 4px; min-height: 0; }}
QTextEdit, QTextBrowser {{ padding: 4px; }}

QCheckBox, QRadioButton {{ spacing: 8px; padding: 2px 0; }}
QCheckBox::indicator, QListView::indicator {{ width: 16px; height: 16px; border: 1px solid {c['field_line']};
                                              border-radius: 5px; background: {c['page']}; }}
QCheckBox::indicator:hover, QListView::indicator:hover {{ border-color: {c['accent']}; }}
QCheckBox::indicator:checked, QListView::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']};
                                                              image: url({img}check{end}); }}
QCheckBox::indicator:disabled {{ background: {c['off']}; border-color: {c['line']}; }}
QCheckBox::indicator:checked:disabled {{ image: url({img}check-disabled{end}); }}
QRadioButton::indicator {{ width: 16px; height: 16px; border: 1px solid {c['field_line']}; border-radius: 8px; }}
QRadioButton::indicator:hover {{ border-color: {c['accent']}; }}
QRadioButton::indicator:checked {{ width: 8px; height: 8px; border: 5px solid {c['accent']}; border-radius: 9px; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {c['faint']}; }}

QListView {{ outline: none; padding: 4px; }}
QListView::item {{ padding: 4px 6px; border-radius: 6px; }}
QListView::item:hover {{ background: {c['hover']}; }}
QListView::item:selected {{ background: {c['accent_soft']}; color: {c['text']}; }}
QTableView {{ gridline-color: {c['line']}; alternate-background-color: {c['page']}; outline: none; }}
QTableView::item {{ padding: 2px 6px; }}
QTableView::item:selected {{ background: {c['accent_soft']}; color: {c['text']}; }}
QHeaderView {{ background: {c['side']}; border: none; }}
QHeaderView::section {{ background: {c['side']}; border: none; border-bottom: 1px solid {c['line']};
                        border-right: 1px solid {c['line']}; padding: 6px 8px; font-weight: 600; }}
QHeaderView::section:vertical {{ font-weight: 400; color: {c['soft']}; }}
QTableCornerButton::section {{ background: {c['side']}; border: none; border-bottom: 1px solid {c['line']};
                               border-right: 1px solid {c['line']}; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0; }}
QScrollBar::handle {{ background: {c['scroll']}; border-radius: 4px; margin: 2px; }}
QScrollBar::handle:vertical {{ min-height: 30px; }}
QScrollBar::handle:horizontal {{ min-width: 30px; }}
QScrollBar::handle:hover {{ background: {c['scroll_hover']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QLabel#notice {{ background: {c['text']}; color: {c['page']}; border-radius: 8px; padding: 8px 14px; }}
"""


def use(app, theme: str = "light"):
    """Give the application a theme."""
    global _theme
    from PySide6.QtCore import QDir
    from PySide6.QtGui import QColor, QPalette
    _theme = theme if theme in THEMES else "light"
    QDir.setSearchPaths("controls", [resource_path("resources", "controls")])
    c = THEMES[_theme]
    p = QPalette()
    for role, name in ((QPalette.Window, "page"), (QPalette.Base, "page"), (QPalette.AlternateBase, "side"),
                       (QPalette.Button, "page"), (QPalette.Text, "text"), (QPalette.WindowText, "text"),
                       (QPalette.ButtonText, "text"), (QPalette.Highlight, "accent"),
                       (QPalette.HighlightedText, "on_accent"), (QPalette.Link, "accent"),
                       (QPalette.PlaceholderText, "faint")):
        p.setColor(role, QColor(c[name]))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(c["faint"]))
    app.setPalette(p)
    if hasattr(app.styleHints(), "setColorScheme"):          # the title bar and the file dialogs of Windows
        from PySide6.QtCore import Qt
        app.styleHints().setColorScheme(Qt.ColorScheme.Dark if _theme == "dark" else Qt.ColorScheme.Unknown)
    app.setStyleSheet(stylesheet())
