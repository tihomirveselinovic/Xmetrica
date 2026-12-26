"""Check a scale: the items of a questionnaire scale and their reliability. The guided panel (step 3) and
the dialog of the Analyze menu.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QDoubleSpinBox, QHBoxLayout, QLabel, QVBoxLayout,
                               QWidget)

from .. import analyses
from ..data import Dataset
from .relate import _refill, category_list, checked
from ..i18n import ntr, tr
from .style import color
from .widgets import dress, ds_state, show_problem, spec_problem


MAX_ANSWERS = 11              # a 0-10 answer scale


def item_order(ds: Dataset, v) -> int:
    """Where a variable goes in the list of possible items: 0 = looks like answers to an item (whole numbers, 3 to
    11 different ones; read from a CSV file they are guessed as nominal), 1 = other numbers, 2 = labelled
    categories, 3 = unlikely (a case number, two categories): shown last and greyed."""
    x = ds.numeric_column(v.name).dropna()
    whole = len(x) > 0 and bool((x % 1 == 0).all())
    n = x.nunique()
    if v.measure != "ordinal" and whole and n == len(x) and n > MAX_ANSWERS and (
            x.is_monotonic_increasing or x.is_monotonic_decreasing):
        return 3                                            # 1, 2, 3, ...: numbers of the cases
    if whole and 3 <= n <= MAX_ANSWERS:
        return 2 if v.measure == "nominal" and v.value_labels else 0
    return 3 if v.measure == "nominal" else 1


def item_list(ds: Dataset):
    """All numeric variables, the ones that look like items first."""
    order = {v.name: item_order(ds, v) for v in ds.variables if v.type == "numeric"}
    lw = category_list(ds, ("nominal", "ordinal", "scale"), numeric_only=True)
    items = [lw.takeItem(0) for _ in range(lw.count())]
    for it in sorted(items, key=lambda it: order[it.data(Qt.UserRole)]):
        if order[it.data(Qt.UserRole)] == 3:
            it.setForeground(QColor(color("faint")))
        lw.addItem(it)
    return lw


class ScalePanel(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ds: Dataset | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel(tr("Items of one scale (tick at least two):")))
        self.items = category_list(None)
        self.items.setMaximumHeight(300)
        self.items.itemChanged.connect(lambda _: self.changed.emit())
        lay.addWidget(self.items, 1)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Confidence level:")))
        self.level = QDoubleSpinBox()
        self.level.setRange(50, 99.9)
        self.level.setDecimals(1)
        self.level.setValue(95)
        self.level.setSuffix(" %")
        self.level.valueChanged.connect(lambda _: self.changed.emit())
        row.addWidget(self.level)
        row.addStretch()
        lay.addLayout(row)

    def set_dataset(self, ds: Dataset | None):
        state = ds_state(ds)
        if state == getattr(self, "_state", None) and self.items.count():
            return
        old = set(checked(self.items))
        self.ds, self._state = ds, state
        _refill(self.items, item_list(ds) if ds is not None else category_list(None))
        for i in range(self.items.count()):
            it = self.items.item(i)
            if it.data(Qt.UserRole) in old:
                self.items.blockSignals(True)
                it.setCheckState(Qt.Checked)
                self.items.blockSignals(False)
        self.changed.emit()

    def spec(self) -> dict | None:
        names = checked(self.items)
        if self.ds is None or len(names) < 2:
            return None
        return analyses.get("reliability").new_spec({"items": names},
                                                    {"ci_level": round(self.level.value() / 100, 4)})

    def summary(self) -> tuple[str, str]:
        k = len(checked(self.items))
        if k < 2:
            return tr("Suggested: scale reliability"), tr("Tick the items of one scale, for example the answers to five " \
                   "statements about the same thing. Check each scale of a questionnaire separately.")
        what = (tr("Cronbach's alpha and the Spearman-Brown coefficient for two items.") if k == 2 else
                ntr("Cronbach's alpha with its confidence interval and McDonald's omega for {n} item.",
                    "Cronbach's alpha with its confidence interval and McDonald's omega for {n} items.", k))
        return tr("Suggested: scale reliability"), what + " " + tr(
            "You also see how well each item fits the scale. Step 4 points out items that must be reversed first.")


class ReliabilityDialog(QDialog):
    def __init__(self, parent, ds: Dataset):
        super().__init__(parent)
        self.setWindowTitle(tr("Scale reliability"))
        self.resize(620, 520)
        self.ds = ds
        lay = QVBoxLayout(self)
        self.panel = ScalePanel()
        self.panel.items.setMaximumHeight(16777215)
        self.panel.set_dataset(ds)
        lay.addWidget(self.panel, 1)
        self.hint = QLabel(self.panel.summary()[1])
        self.hint.setWordWrap(True)
        self.hint.setObjectName("small")
        lay.addWidget(self.hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        dress(bb, tr("Run"))
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.panel.changed.connect(lambda: self.hint.setText(self.panel.summary()[1]))

    def _ok(self):
        if self.panel.spec() is None:
            return
        problem = spec_problem(self.panel.spec(), self.ds)
        if problem:                          # say it here and keep the choices
            show_problem(self.hint, problem)
            return
        self.accept()
