"""Relationship between categorical variables: the guided panel (step 3) and the Analyze dialog.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QVBoxLayout, QWidget)

from .. import analyses
from ..data import Dataset

CATEGORICAL = ("nominal", "ordinal")


def category_list(ds: Dataset | None, measures=CATEGORICAL) -> QListWidget:
    """Checkable list of all variables (numbers and text); categorical ones first."""
    lw = QListWidget()
    lw.setMinimumHeight(90)
    lw.setMaximumHeight(200)
    if ds is None:
        return lw
    for v in sorted(ds.variables, key=lambda v: v.measure not in measures):
        it = QListWidgetItem(f"{v.display_name()}   [{v.measure}]")
        it.setData(Qt.UserRole, v.name)
        it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
        it.setCheckState(Qt.Unchecked)
        if v.measure not in measures:
            it.setForeground(QColor("#9a9da3"))
        lw.addItem(it)
    return lw


def checked(lw: QListWidget) -> list[str]:
    return [lw.item(i).data(Qt.UserRole) for i in range(lw.count()) if lw.item(i).checkState() == Qt.Checked]


class RelatePanel(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ds: Dataset | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        f = QFormLayout()
        f.setContentsMargins(0, 0, 0, 0)
        self.rows = category_list(None)
        self.rows.itemChanged.connect(lambda _: self.changed.emit())
        f.addRow("Rows:", self.rows)
        self.col = QComboBox()
        self.col.currentIndexChanged.connect(lambda _: self.changed.emit())
        f.addRow("Columns:", self.col)
        opts = QHBoxLayout()
        self.pct = {}
        for key, text in (("row", "row %"), ("column", "column %"), ("total", "total %")):
            cb = QCheckBox(text)
            cb.setChecked(key == "row")
            cb.toggled.connect(self.changed)
            self.pct[key] = cb
            opts.addWidget(cb)
        self.expected = QCheckBox("expected counts")
        self.expected.toggled.connect(self.changed)
        opts.addWidget(self.expected)
        opts.addStretch()
        f.addRow("Show:", opts)
        lay.addLayout(f)
        self._fill()

    def set_dataset(self, ds: Dataset | None):
        if ds is self.ds and self.col.count():
            return
        self.ds = ds
        self._fill()

    def _fill(self):
        self.rows.blockSignals(True)
        self.rows.clear()
        fresh = category_list(self.ds)
        while fresh.count():
            self.rows.addItem(fresh.takeItem(0))
        self.rows.blockSignals(False)
        self.col.blockSignals(True)
        self.col.clear()
        self.col.addItem("choose...", None)
        for v in (self.ds.variables if self.ds else []):
            self.col.addItem(f"{v.display_name()}   [{v.measure}]", v.name)
        self.col.blockSignals(False)
        self.changed.emit()

    def spec(self) -> dict | None:
        if self.ds is None:
            return None
        rows, col = checked(self.rows), self.col.currentData()
        rows = [r for r in rows if r != col]
        if not rows or not col:
            return None
        return analyses.get("crosstab").new_spec(
            {"rows": rows, "columns": [col]},
            {"percentages": [k for k, cb in self.pct.items() if cb.isChecked()],
             "expected": self.expected.isChecked()})

    def summary(self) -> tuple[str, str]:
        if self.spec() is None:
            return ("Suggested: cross table and chi-square test",
                    "Tick the row variable(s) and choose the column variable - both should be categories "
                    "(nominal or ordinal). Correlations of numeric variables come in 0.3.")
        return ("Suggested: cross table and chi-square test",
                "Counts and percentages, Pearson's chi-square (Fisher's exact test when expected counts are "
                "small) and Cramer's V with its confidence interval. Step 4 checks the expected counts.")


class RelateDialog(QDialog):
    def __init__(self, parent, ds: Dataset):
        super().__init__(parent)
        self.setWindowTitle("Cross table and chi-square test")
        self.resize(640, 480)
        lay = QVBoxLayout(self)
        self.panel = RelatePanel()
        self.panel.set_dataset(ds)
        lay.addWidget(self.panel, 1)
        self.hint = QLabel(self.panel.summary()[1])
        self.hint.setWordWrap(True)
        self.hint.setObjectName("small")
        lay.addWidget(self.hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Run")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.panel.changed.connect(lambda: self.hint.setText(self.panel.summary()[1]))

    def _ok(self):
        if self.panel.spec() is None:
            return
        self.accept()
