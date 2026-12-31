"""Check a scale: the items of a questionnaire scale and their reliability. The guided panel (step 3) and
the dialog of the Analyze menu.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QGridLayout,
                               QLabel, QRadioButton, QVBoxLayout, QWidget)

from .. import analyses
from ..data import Dataset
from .quiet import QComboBox, QDoubleSpinBox, QSpinBox
from .relate import _refill, category_list, checked
from ..i18n import N_, ntr, tr
from .style import color
from .widgets import SearchList, side_by_side, stacked, dress, ds_state, show_problem, spec_problem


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


KINDS = [("reliability", N_("How reliable is one scale?"), N_("Cronbach's alpha and McDonald's omega")),
         ("factor", N_("Which items belong together?"), N_("exploratory factor analysis"))]


class ScalePanel(QWidget):
    """The items of a questionnaire: the reliability of one scale, or its factors. Both use the same list, so the
    ticks stay when the kind is changed."""
    changed = Signal()

    def __init__(self, parent=None, kind: str | None = None):
        """kind: only this analysis, without the choice (dialogs of the Analyze menu)"""
        super().__init__(parent)
        self.ds: Dataset | None = None
        self.kind = kind or "reliability"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.kinds = QWidget()
        kind_row = QGridLayout(self.kinds)
        kind_row.setContentsMargins(0, 0, 0, 2)
        kind_row.setHorizontalSpacing(24)
        kind_row.setVerticalSpacing(0)
        self.kind_group = QButtonGroup(self)
        self.kind_buttons = {}
        for i, (kid, title, hint) in enumerate(KINDS):
            rb = QRadioButton(tr(title))
            rb.setChecked(kid == self.kind)
            rb.toggled.connect(lambda on, k=kid: on and self._set_kind(k))
            small = QLabel(tr(hint))
            small.setObjectName("small")
            small.setContentsMargins(26, 0, 0, 4)
            self.kind_group.addButton(rb)
            self.kind_buttons[kid] = rb
            kind_row.addWidget(rb, 0, i)
            kind_row.addWidget(small, 1, i)
        self.kinds.setVisible(kind is None)
        lay.addWidget(self.kinds)
        self.items = category_list(None)
        self.items.itemChanged.connect(lambda _: self.changed.emit())
        # ---- the choices of each analysis
        self.level = QDoubleSpinBox()
        self.level.setRange(50, 99.9)
        self.level.setDecimals(1)
        self.level.setValue(95)
        self.level.setSuffix(" %")
        self.n_factors = QSpinBox()
        self.n_factors.setRange(0, 1)
        self.n_factors.setSpecialValueText(tr("suggested (parallel analysis)"))
        self.extraction, self.rotation, self.correlation = QComboBox(), QComboBox(), QComboBox()
        for box, choices in ((self.extraction, (("paf", tr("principal axis factoring (PAF)")), ("ml", tr("maximum likelihood (ML)")))),
                             (self.rotation, (("oblimin", tr("oblimin: factors may be related")),
                                              ("varimax", tr("varimax: unrelated factors")), ("none", tr("no rotation")))),
                             (self.correlation, (("pearson", tr("Pearson")),
                                                 ("polychoric", tr("polychoric (a few ordered answers)"))))):
            for key, text in choices:
                box.addItem(text, key)
            box.currentIndexChanged.connect(lambda _: self.changed.emit())
        self.cutoff = QDoubleSpinBox()
        self.cutoff.setRange(0, 0.9)
        self.cutoff.setSingleStep(0.05)
        self.cutoff.setValue(0.30)
        for box in (self.level, self.n_factors, self.cutoff):
            box.valueChanged.connect(lambda _: self.changed.emit())
        self.options = {"reliability": stacked(QLabel(tr("Confidence level:")), self.level),
                        "factor": stacked(QLabel(tr("Number of factors:")), self.n_factors, QLabel(tr("Extraction:")), self.extraction,
                                          QLabel(tr("Rotation:")), self.rotation, QLabel(tr("Correlations:")), self.correlation,
                                          QLabel(tr("Hide loadings below:")), self.cutoff)}
        self.title = QLabel()
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        column.addWidget(self.title)
        column.addWidget(SearchList(self.items), 1)
        lay.addWidget(side_by_side("", left, [("", w) for w in self.options.values()]), 1)
        self._show_kind()

    def _set_kind(self, kind: str):
        self.kind = kind
        self._show_kind()
        self.changed.emit()

    def _show_kind(self):
        for k, w in self.options.items():
            w.setVisible(k == self.kind)
        self.title.setText(tr("Items of one scale (tick at least two):") if self.kind == "reliability" else
                           tr("Items of the questionnaire (tick at least three):"))

    def set_dataset(self, ds: Dataset | None):
        state = ds_state(ds)
        if state == getattr(self, "_state", None) and self.items.count():
            return
        old = set(checked(self.items))
        self.ds, self._state = ds, state
        _refill(self.items, item_list(ds) if ds is not None else category_list(None))
        self.choose(old)

    def choose(self, names):
        """Tick these items."""
        self.items.blockSignals(True)
        for i in range(self.items.count()):
            it = self.items.item(i)
            it.setCheckState(Qt.Checked if it.data(Qt.UserRole) in names else Qt.Unchecked)
        self.items.blockSignals(False)
        self.changed.emit()

    def spec(self) -> dict | None:
        names = checked(self.items)
        self.n_factors.setMaximum(max(1, analyses.get("factor").most_factors(len(names))))
        if self.ds is None or len(names) < (2 if self.kind == "reliability" else 3):
            return None
        if self.kind == "reliability":
            return analyses.get("reliability").new_spec({"items": names},
                                                        {"ci_level": round(self.level.value() / 100, 4)})
        return analyses.get("factor").new_spec({"items": names}, {
            "n_factors": self.n_factors.value() or None, "extraction": self.extraction.currentData(),
            "rotation": self.rotation.currentData(), "correlation": self.correlation.currentData(),
            "cutoff": round(self.cutoff.value(), 2)})

    def summary(self) -> tuple[str, str]:
        k = len(checked(self.items))
        self.spec()                                  # the largest number of factors follows the number of items
        if self.kind == "factor":
            title = tr("Suggested: exploratory factor analysis")
            if k < 3:
                return title, tr("Tick all items of the questionnaire, or of the part you want to examine. The analysis "
                                 "shows how many different things they measure.")
            return title, ntr("KMO and Bartlett's test, the number of factors, rotated loadings and communalities for {n} item.",
                              "KMO and Bartlett's test, the number of factors, rotated loadings and communalities for {n} items.",
                              k) + " " + tr("Step 4 checks whether the items are suitable.")
        if k < 2:
            return tr("Suggested: scale reliability"), tr("Tick the items of one scale, for example the answers to five " \
                   "statements about the same thing. Check each scale of a questionnaire separately.")
        what = (tr("Cronbach's alpha and the Spearman-Brown coefficient for two items.") if k == 2 else
                ntr("Cronbach's alpha with its confidence interval and McDonald's omega for {n} item.",
                    "Cronbach's alpha with its confidence interval and McDonald's omega for {n} items.", k))
        return tr("Suggested: scale reliability"), what + " " + tr(
            "You also see how well each item fits the scale. Step 4 points out items that must be reversed first.")


class ReliabilityDialog(QDialog):
    """Analyze menu: scale reliability or factor analysis, chosen directly."""

    def __init__(self, parent, ds: Dataset, kind: str = "reliability", items=(), note: str = ""):
        super().__init__(parent)
        self.setWindowTitle(tr(analyses.get(kind).title))
        self.resize(680, 560)
        self.ds = ds
        lay = QVBoxLayout(self)
        if note:
            top = QLabel(note)
            top.setWordWrap(True)
            top.setObjectName("warn")
            lay.addWidget(top)
        self.panel = ScalePanel(kind=kind)
        self.panel.set_dataset(ds)
        if items:
            self.panel.choose(items)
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
