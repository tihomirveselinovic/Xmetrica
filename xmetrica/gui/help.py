"""Help > User guide: the Markdown pages of docs/guide shown in the program, without internet.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QTextDocument
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout

from ..paths import docs_dir


class GuideBrowser(QTextBrowser):
    """Opens local .md pages as Markdown; web links go to the system browser."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpenLinks(False)
        self.anchorClicked.connect(self._follow)

    def _follow(self, url: QUrl):
        if url.scheme() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)
            return
        if url.isRelative():
            url = self.source().resolved(url)
        if url.isLocalFile() and not os.path.isfile(url.toLocalFile()):
            return
        self.setSource(url, QTextDocument.MarkdownResource if url.path().endswith(".md")
                       else QTextDocument.UnknownResource)


class GuideDialog(QDialog):
    def __init__(self, parent=None, page: str = "index.md"):
        super().__init__(parent)
        self.setWindowTitle("Xmetrica user guide")
        self.resize(900, 720)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.back, self.fwd, home = QPushButton("<  Back"), QPushButton("Forward  >"), QPushButton("Contents")
        row.addWidget(self.back)
        row.addWidget(self.fwd)
        row.addWidget(home)
        row.addStretch()
        lay.addLayout(row)
        self.view = GuideBrowser()
        lay.addWidget(self.view, 1)
        self.missing = QLabel("")
        lay.addWidget(self.missing)
        self.back.clicked.connect(self.view.backward)
        self.fwd.clicked.connect(self.view.forward)
        home.clicked.connect(lambda: self.open_page("index.md"))
        self.view.backwardAvailable.connect(self.back.setEnabled)
        self.view.forwardAvailable.connect(self.fwd.setEnabled)
        self.back.setEnabled(False)
        self.fwd.setEnabled(False)
        self.open_page(page)

    def open_page(self, page: str):
        path = os.path.join(docs_dir(), "guide", page)
        if not os.path.isfile(path):
            self.missing.setText(f"The guide was not found ({path}). It is also on "
                                 "https://github.com/tihomirveselinovic/Xmetrica/tree/main/docs/guide")
            return
        self.view.setSource(QUrl.fromLocalFile(path), QTextDocument.MarkdownResource)
