"""The question about the measurement level of whole numbers with few different values: a category, a rating or a
number? The file does not say it, so the program guesses and asks.

Copyright (C) 2026 Tihomir Veselinovi\u0107 - GPL-3.0-or-later
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QRadioButton, QScrollArea, QVBoxLayout, QWidget)

from ..data import Dataset
from ..i18n import N_, tr
from .widgets import dress

ANSWERS = [("nominal", N_("Category")), ("ordinal", N_("Rating")), ("scale", N_("Number"))]


def values_text(ds: Dataset, name: str, most: int = 6) -> str:
    """'1, 2, 3' or '1 = women, 2 = men' (the first few)."""
    valid = ds.categories(name)[1]
    parts = [f"{v} = {ds.value_label(name, v)}" if ds.value_label(name, v) else str(v) for v in valid[:most]]
    return ", ".join(parts) + (" ..." if len(valid) > most else "")


class LevelDialog(QDialog):
    """answers(): {variable: level} for the variables that were answered; the others are asked again later."""

    def __init__(self, parent, ds: Dataset, names: list[str]):
        super().__init__(parent)
        self.setWindowTitle(tr("Category, rating or number?"))
        self.resize(720, 520)
        lay = QVBoxLayout(self)
        intro = QLabel(tr("These variables have few whole numbers, and the file does not say what they mean. The answer decides which "
                          "analyses fit and how a variable is used in them."))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        help_box = QGridLayout()
        help_box.setColumnStretch(1, 1)
        for i, (word, text) in enumerate((
                (tr("Category"), tr("the numbers are only names, e.g. 1 = economics, 2 = law; education in groups")),
                (tr("Rating"), tr("the numbers have an order, e.g. agreement from 1 to 5")),
                (tr("Number"), tr("the numbers count or measure, e.g. number of children, years")))):
            head, body = QLabel(word), QLabel(text)
            head.setObjectName("strong")
            body.setObjectName("small")
            body.setWordWrap(True)
            help_box.addWidget(head, i, 0)
            help_box.addWidget(body, i, 1)
        lay.addLayout(help_box)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        inside = QWidget()
        grid = QGridLayout(inside)
        grid.setContentsMargins(0, 6, 8, 6)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(0, 1)
        self.groups: dict[str, QButtonGroup] = {}
        for r, name in enumerate(names):
            v = ds.variable(name)
            words = QLabel(v.display_name() + "\n" + values_text(ds, name))
            words.setTextFormat(Qt.PlainText)
            words.setWordWrap(True)
            grid.addWidget(words, r, 0)
            group = QButtonGroup(inside)
            for c, (level, text) in enumerate(ANSWERS, 1):
                b = QRadioButton(tr(text))
                b.setProperty("level", level)
                b.setAccessibleName(f"{v.display_name()}: {tr(text)}")
                group.addButton(b)
                grid.addWidget(b, r, c)
            self.groups[name] = group
        grid.setRowStretch(len(names), 1)
        area.setWidget(inside)
        lay.addWidget(area, 1)
        if len(names) > 2:
            row = QHBoxLayout()
            row.addWidget(QLabel(tr("All that are not answered yet:")))
            for level, text in ANSWERS:
                b = QPushButton(tr(text))
                b.clicked.connect(lambda _=False, lv=level: self.fill(lv))
                row.addWidget(b)
            row.addStretch()
            lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        dress(bb, tr("Save the answers"))
        bb.button(QDialogButtonBox.Cancel).setText(tr("Later"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def choose(self, name: str, level: str):
        for b in self.groups[name].buttons():
            if b.property("level") == level:
                b.setChecked(True)

    def fill(self, level: str):
        for name, group in self.groups.items():
            if group.checkedButton() is None:
                self.choose(name, level)

    def answers(self) -> dict[str, str]:
        return {n: g.checkedButton().property("level") for n, g in self.groups.items() if g.checkedButton() is not None}
