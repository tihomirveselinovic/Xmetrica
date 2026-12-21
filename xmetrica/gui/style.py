"""Look of the program: one light, flat style sheet.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
ACCENT = "#2f6fdb"

STYLE = f"""
QWidget {{ font-family: 'Segoe UI', 'Noto Sans', Arial; font-size: 10pt; color: #1f1f1f; }}
QMainWindow, QWidget#page {{ background: #ffffff; }}
QListWidget#steps {{ background: #f6f7f9; border: none; border-right: 1px solid #e3e5e8; padding: 10px 6px; }}
QListWidget#steps::item {{ padding: 9px 10px; border-radius: 6px; margin: 1px 0; color: #5d6168; }}
QListWidget#steps::item:selected {{ background: #e5eefc; color: {ACCENT}; }}
QListWidget#steps::item:hover:!selected {{ background: #eceef1; }}
QWidget#plan {{ background: #fafbfc; border-left: 1px solid #e3e5e8; }}
QListWidget#planList {{ background: transparent; border: none; }}
QListWidget#planList::item {{ padding: 6px 4px; border-bottom: 1px solid #eceef1; }}
QListWidget#planList::item:selected {{ background: #e5eefc; color: #1f1f1f; }}
QLabel#h1 {{ font-size: 15pt; font-weight: 600; }}
QLabel#lead {{ color: #5d6168; }}
QLabel#small {{ color: #6b6f76; font-size: 9pt; }}
QLabel#section {{ color: #6b6f76; font-size: 9pt; font-weight: 600; text-transform: uppercase; }}
QFrame#suggest {{ background: #f2f5fa; border-radius: 8px; }}
QPushButton {{ background: #ffffff; border: 1px solid #c9cdd3; border-radius: 6px; padding: 6px 14px; }}
QPushButton:hover {{ background: #f1f3f5; }}
QPushButton:disabled {{ color: #a3a7ad; border-color: #e1e3e6; }}
QPushButton#primary {{ background: {ACCENT}; color: white; border: 1px solid {ACCENT}; }}
QPushButton#primary:hover {{ background: #2a63c4; }}
QPushButton#card {{ text-align: left; padding: 12px 14px; border-radius: 8px; border: 1px solid #d9dce0; }}
QPushButton#card:checked {{ border: 2px solid {ACCENT}; background: #f5f8fe; }}
QPushButton#card:disabled {{ background: #fafafa; }}
QTableView, QTableWidget, QListWidget, QTextBrowser, QTextEdit {{ border: 1px solid #e1e3e6; border-radius: 6px; }}
QHeaderView::section {{ background: #f6f7f9; border: none; border-bottom: 1px solid #e1e3e6;
                        border-right: 1px solid #eceef1; padding: 4px 6px; font-weight: 600; }}
QStatusBar {{ color: #5d6168; }}
"""
