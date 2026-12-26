"""Relationships: correlations of numeric or ordinal variables and cross tables of categories.
The guided panel (step 3, "Relationship") and the dialogs of the Analyze menu.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QRadioButton, QStackedWidget,
                               QVBoxLayout, QWidget)

from .. import analyses
from ..data import Dataset
from ..i18n import N_, ntr, tr
from .style import color
from .widgets import dress, ds_state, variable_text, show_problem, spec_problem

CATEGORICAL = ("nominal", "ordinal")
KINDS = [("correlation", N_("Numeric or ordinal variables"), N_("correlation, e.g. study hours and exam score")),
         ("crosstab", N_("Categories"), N_("cross table, e.g. faculty and gender"))]


def category_list(ds: Dataset | None, measures=CATEGORICAL, numeric_only=False) -> QListWidget:
    """Checkable list of variables; the ones that fit come first, the others greyed."""
    lw = QListWidget()
    lw.setMinimumHeight(90)
    lw.setMaximumHeight(200)
    if ds is None:
        return lw
    for v in sorted(ds.variables, key=lambda v: v.measure not in measures):
        if numeric_only and v.type != "numeric":
            continue
        it = QListWidgetItem(variable_text(v))
        it.setData(Qt.UserRole, v.name)
        it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
        it.setCheckState(Qt.Unchecked)
        if v.measure not in measures:
            it.setForeground(QColor(color("faint")))
        lw.addItem(it)
    return lw


def checked(lw: QListWidget) -> list[str]:
    return [lw.item(i).data(Qt.UserRole) for i in range(lw.count()) if lw.item(i).checkState() == Qt.Checked]


def _refill(target: QListWidget, fresh: QListWidget):
    target.blockSignals(True)
    target.clear()
    while fresh.count():
        target.addItem(fresh.takeItem(0))
    target.blockSignals(False)


class RelatePanel(QWidget):
    changed = Signal()

    def __init__(self, parent=None, kinds=None):
        super().__init__(parent)
        self.ds: Dataset | None = None
        self.kind = None
        kinds = kinds or [k for k, _, _ in KINDS]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.kind_group = QButtonGroup(self)
        self.kind_buttons = {}
        for kid, title, hint in KINDS:
            if kid not in kinds:
                continue
            rb = QRadioButton(f"{tr(title)}  ({tr(hint)})")
            self.kind_group.addButton(rb)
            self.kind_buttons[kid] = rb
            rb.toggled.connect(lambda on, k=kid: on and self._set_kind(k))
            rb.setVisible(len(kinds) > 1)
            lay.addWidget(rb)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack)
        self.pages = {}
        # ---- correlation
        w = QWidget()
        f = QFormLayout(w)
        f.setContentsMargins(0, 6, 0, 0)
        self.cor_vars = category_list(None, ("scale", "ordinal"), numeric_only=True)
        self.cor_vars.itemChanged.connect(self._cor_vars_changed)
        f.addRow(tr("Variables:"), self.cor_vars)
        mrow = QHBoxLayout()
        self.methods = {}
        for key, text in (("pearson", tr("Pearson's r")), ("spearman", tr("Spearman's rho"))):
            cb = QCheckBox(text)
            cb.setChecked(key == "pearson")
            cb.toggled.connect(self._method_touched)
            self.methods[key] = cb
            mrow.addWidget(cb)
        mrow.addStretch()
        f.addRow(tr("Coefficient:"), mrow)
        self._methods_touched = False
        orow = QHBoxLayout()
        self.adjust = QComboBox()
        self.adjust.addItem(tr("Holm"), "holm")
        self.adjust.addItem(tr("Bonferroni"), "bonferroni")
        self.adjust.addItem(tr("none"), "none")
        self.adjust.currentIndexChanged.connect(self.changed)
        orow.addWidget(QLabel(tr("Adjust p for several tests:")))
        orow.addWidget(self.adjust)
        self.missing = QComboBox()
        self.missing.addItem(tr("pairwise"), "pairwise")
        self.missing.addItem(tr("listwise"), "listwise")
        self.missing.currentIndexChanged.connect(self.changed)
        orow.addWidget(QLabel(tr("Missing values:")))
        orow.addWidget(self.missing)
        orow.addStretch()
        f.addRow(tr("Options:"), orow)
        self.stack.addWidget(w)
        self.pages["correlation"] = w
        # ---- cross table
        w = QWidget()
        f = QFormLayout(w)
        f.setContentsMargins(0, 6, 0, 0)
        self.rows = category_list(None)
        self.rows.itemChanged.connect(lambda _: self.changed.emit())
        f.addRow(tr("Rows:"), self.rows)
        self.col = QComboBox()
        self.col.currentIndexChanged.connect(lambda _: self.changed.emit())
        f.addRow(tr("Columns:"), self.col)
        opts = QHBoxLayout()
        self.pct = {}
        for key, text in (("row", tr("row %")), ("column", tr("column %")), ("total", tr("total %"))):
            cb = QCheckBox(text)
            cb.setChecked(key == "row")
            cb.toggled.connect(self.changed)
            self.pct[key] = cb
            opts.addWidget(cb)
        self.expected = QCheckBox(tr("expected counts"))
        self.expected.toggled.connect(self.changed)
        opts.addWidget(self.expected)
        opts.addStretch()
        f.addRow(tr("Show:"), opts)
        self.stack.addWidget(w)
        self.pages["crosstab"] = w
        self.kind_buttons[kinds[0]].setChecked(True)
        self._fill()

    # ---- state
    def _set_kind(self, k):
        self.kind = k
        self.stack.setCurrentWidget(self.pages[k])
        self.changed.emit()

    def _method_touched(self):
        if not self._filling:
            self._methods_touched = True
        self.changed.emit()

    def _cor_vars_changed(self, _item=None):
        """Spearman is suggested as soon as an ordinal variable is chosen (until the user sets the methods)."""
        if not self._methods_touched and self.ds is not None:
            ordinal = any(self.ds.variable(n).measure == "ordinal" for n in checked(self.cor_vars))
            self._filling = True
            self.methods["spearman"].setChecked(ordinal)
            self.methods["pearson"].setChecked(not ordinal)
            self._filling = False
        self.changed.emit()

    _filling = False

    def set_dataset(self, ds: Dataset | None):
        state = ds_state(ds)
        if state == getattr(self, "_state", None) and self.col.count():
            return
        self.ds, self._state = ds, state
        self._fill()

    def _fill(self):
        _refill(self.cor_vars, category_list(self.ds, ("scale", "ordinal"), numeric_only=True))
        _refill(self.rows, category_list(self.ds))
        self.col.blockSignals(True)
        self.col.clear()
        self.col.addItem(tr("choose..."), None)
        for v in (self.ds.variables if self.ds else []):
            self.col.addItem(variable_text(v), v.name)
        self.col.blockSignals(False)
        self.changed.emit()

    # ---- result
    def spec(self) -> dict | None:
        if self.ds is None:
            return None
        if self.kind == "correlation":
            names = checked(self.cor_vars)
            methods = [k for k, cb in self.methods.items() if cb.isChecked()]
            if len(names) < 2 or not methods:
                return None
            return analyses.get("correlation").new_spec(
                {"variables": names},
                {"methods": methods, "adjust": self.adjust.currentData(), "missing": self.missing.currentData()})
        rows, col = checked(self.rows), self.col.currentData()
        rows = [r for r in rows if r != col]
        if not rows or not col:
            return None
        return analyses.get("crosstab").new_spec(
            {"rows": rows, "columns": [col]},
            {"percentages": [k for k, cb in self.pct.items() if cb.isChecked()],
             "expected": self.expected.isChecked()})

    def summary(self) -> tuple[str, str]:
        if self.kind == "correlation":
            n = len(checked(self.cor_vars))
            if n < 2:
                return (tr("Suggested: correlations"),
                        tr("Tick two or more numeric or ordinal variables; every pair is correlated."))
            m = n * (n - 1) // 2
            meth = " + ".join(cb.text() for cb in self.methods.values() if cb.isChecked()) or tr("no coefficient")
            return (tr("Suggested: correlations"),
                    ntr("{n} correlation ({method}): N, confidence interval, p and the p adjusted for several tests, a "
                        "correlation matrix and a sentence for the pair.",
                        "{n} correlations ({method}): N, confidence interval, p and the p adjusted for several tests, a "
                        "correlation matrix and a sentence for each pair.", m, method=meth))
        if self.spec() is None:
            return (tr("Suggested: cross table and chi-square test"),
                    tr("Tick the row variable(s) and choose the column variable - both should be categories "
                    "(nominal or ordinal)."))
        return (tr("Suggested: cross table and chi-square test"),
                tr("Counts and percentages, Pearson's chi-square (Fisher's exact test when expected counts are "
                "small) and Cramer's V with its confidence interval. Step 4 checks the expected counts."))


class RelateDialog(QDialog):
    def __init__(self, parent, ds: Dataset, kind: str = "crosstab"):
        super().__init__(parent)
        self.setWindowTitle(dict(correlation=tr("Correlations"), crosstab=tr("Cross table and chi-square test"))[kind])
        self.resize(640, 480)
        lay = QVBoxLayout(self)
        self.ds = ds
        self.panel = RelatePanel(kinds=[kind])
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
