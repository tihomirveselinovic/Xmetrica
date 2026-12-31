"""Help > User guide: the Markdown pages of docs/guide shown in the program, without internet.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QTextDocument
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QTextEdit, QVBoxLayout

from ..i18n import tr
from ..paths import app_base_dir, docs_dir
from .icons import icon
from .widgets import action_button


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


class CitationDialog(QDialog):
    """Help > How to cite: the reference with the version of this program, ready to copy."""

    def __init__(self, parent=None):
        super().__init__(parent)
        from .. import __version__, citation
        self.setWindowTitle(tr("How to cite Xmetrica"))
        self.resize(640, 420)
        lay = QVBoxLayout(self)
        lead = QLabel(tr("Name the program and its version in your paper, so that others can repeat the analyses."))
        lead.setWordWrap(True)
        lay.addWidget(lead)
        self.texts = {}
        for key, head, plain, rich in (
                ("apa", tr("Reference (APA 7)"), citation.apa(), citation.apa_html()),
                ("text", tr("Sentence for the methods section"), citation.sentence(), None),
                ("bibtex", "BibTeX", citation.bibtex(), None)):
            row = QHBoxLayout()
            lab = QLabel(head)
            lab.setObjectName("section")
            row.addWidget(lab)
            row.addStretch()
            b = QPushButton(tr("Copy"))
            b.setIcon(icon("copy"))
            b.setAccessibleName(f"Copy: {head}")
            b.clicked.connect(lambda _=False, p=plain, r=rich, b=b: self.copy(p, r, b))
            row.addWidget(b)
            lay.addLayout(row)
            t = QLabel(rich or plain)
            t.setTextFormat(Qt.RichText if rich else Qt.PlainText)
            t.setWordWrap(True)
            t.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
            if key == "bibtex":
                f = t.font()
                f.setFamilies(["Consolas", "Courier New", "monospace"])
                t.setFont(f)
            lay.addWidget(t)
            self.texts[key] = (plain, b)
        if "dev" in __version__ or "rc" in __version__:
            note = QLabel(tr("This is a test version ({version}). For a paper use a released version.", version=__version__))
            note.setWordWrap(True)
            note.setObjectName("small")
            lay.addWidget(note)
        lay.addStretch()
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(close)
        lay.addLayout(row)

    def copy(self, plain: str, rich: str | None, button: QPushButton):
        if rich:                       # keeps the italics in Word (Qt fills the clipboard itself)
            t = QTextEdit()
            t.setHtml(rich)
            t.selectAll()
            t.copy()
        else:
            QGuiApplication.clipboard().setText(plain)
        for _plain, b in self.texts.values():
            b.setText(tr("Copied") if b is button else tr("Copy"))


class GuideDialog(QDialog):
    def __init__(self, parent=None, page: str = "index.md"):
        super().__init__(parent)
        self.setWindowTitle(tr("Xmetrica user guide"))
        self.resize(900, 720)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.back, home = action_button(tr("Back"), "arrow-left"), QPushButton(tr("Contents"))
        self.fwd = action_button(tr("Forward"), "arrow-right", icon_right=True)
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
            self.missing.setText(tr("The guide was not found ({path}). It is also on https://github.com/tihomirveselinovic/Xmetrica/tree/main/docs/guide", path=path))
            return
        self.view.setSource(QUrl.fromLocalFile(path), QTextDocument.MarkdownResource)


class LicencesDialog(QDialog):
    """Help > Licences: every part of the installation with its licence; a click shows the full text."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Licences"))
        self.resize(900, 680)
        lay = QVBoxLayout(self)
        lead = QLabel(tr("Xmetrica is free software under the GNU General Public License v3 or later. It contains other free software; "
                         "each part stays under its own licence."))
        lead.setWordWrap(True)
        lay.addWidget(lead)
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.anchorClicked.connect(self._open)
        lay.addWidget(self.view, 1)
        row = QHBoxLayout()
        self.back = action_button(tr("Back"), "arrow-left", self.show_list)
        row.addWidget(self.back)
        row.addWidget(action_button(tr("Licence of Xmetrica (GPL)"), fn=lambda: self.show_text("LICENSE")))
        row.addStretch()
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.reject)
        row.addWidget(close)
        lay.addLayout(row)
        self.show_list()

    @staticmethod
    def _read(name: str) -> str | None:
        path = os.path.join(app_base_dir(), *name.split("/"))
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()

    def show_list(self):
        text = self._read("THIRD_PARTY_NOTICES.md")
        if text is None:
            self.view.setPlainText(tr("The list was not found. It is also on {address}",
                                      address="https://github.com/tihomirveselinovic/Xmetrica/blob/main/THIRD_PARTY_NOTICES.md"))
        else:
            self.view.setMarkdown(text)
        self.back.setEnabled(False)

    def show_text(self, name: str):
        self.view.setPlainText(self._read(name) or tr("The file {name} was not found.", name=name))
        self.back.setEnabled(True)

    def _open(self, url: QUrl):
        if url.scheme() in ("http", "https"):
            QDesktopServices.openUrl(url)
        elif ".." not in url.path():
            self.show_text(url.path())
