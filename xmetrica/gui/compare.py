"""Comparing means: the guided panel (step 3, "Compare groups") and the dialog of the Analyze menu.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QGridLayout,
                               QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QRadioButton,
                               QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from .. import analyses
from ..data import Dataset
from ..i18n import N_, tr
from .quiet import QComboBox, QDoubleSpinBox
from .style import color
from .widgets import SearchList, dress, ds_state, side_by_side, stacked, variable_list, variable_text, show_problem, spec_problem

KINDS = [("ttest_independent", N_("Two groups of cases"), N_("e.g. women and men, two faculties")),
         ("anova_oneway", N_("Three or more groups of cases"), N_("e.g. three faculties")),
         ("ttest_paired", N_("The same cases measured twice"), N_("e.g. before and after, two conditions")),
         ("ttest_one", N_("One group against a fixed value"), N_("e.g. the scale midpoint, a norm")),
         ("anova_rm", N_("The same cases measured three or more times"), N_("e.g. before, after and follow-up")),
         ("anova_twoway", N_("Groups by two variables at once"), N_("e.g. faculty and gender; does one depend on the other?"))]
RANK_BASED = {"ttest_independent": "mannwhitney", "anova_oneway": "kruskal", "ttest_paired": "wilcoxon_paired",
              "ttest_one": "wilcoxon_one", "anova_rm": "friedman"}
SEVERAL = ("anova_oneway", "anova_rm", "anova_twoway")          # tests of three or more means: never one-sided
BASE_OF = {v: k for k, v in RANK_BASED.items()}


def _short(v):
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def group_values(ds: Dataset, name: str) -> list[tuple[object, str]]:
    """(value, label) of every group a variable has, value labels shown."""
    var = ds.variable(name)
    vals = pd.unique(ds.column(name).dropna())
    try:
        vals = sorted(vals, key=float)
    except (TypeError, ValueError):
        vals = sorted(vals, key=str)
    out = []
    for v in vals:
        v = _short(v)
        lab = next((t for k, t in var.value_labels.items() if _eq(k, v)), None)
        out.append((v, f"{v} ({lab})" if lab else str(v)))
    return out


def _eq(a, b):
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return str(a) == str(b)


def checklist(ds: Dataset, measures=("scale", "ordinal")) -> QListWidget:
    lw = QListWidget()
    lw.setMinimumHeight(90)
    for v in ds.variables if ds else []:
        if v.type != "numeric":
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


def var_combo(ds: Dataset, measures=None, numeric_only=True, empty: str | None = None) -> QComboBox:
    cb = variable_list()
    if empty:
        cb.addItem(empty, None)
    for v in ds.variables if ds else []:
        if numeric_only and v.type != "numeric":
            continue
        if measures and v.measure not in measures:
            continue
        cb.addItem(v.display_name(), v.name)
    return cb


class ComparePanel(QWidget):
    """The guided form for comparing means; emits changed whenever the specification changes."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ds: Dataset | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.kinds = QWidget()
        kind_row = QGridLayout(self.kinds)
        kind_row.setContentsMargins(0, 0, 0, 4)
        kind_row.setHorizontalSpacing(24)
        kind_row.setVerticalSpacing(2)
        self.kind_hints = []
        self.kind_group = QButtonGroup(self)
        self.kind_buttons = {}
        for i, (kid, title, hint) in enumerate(KINDS):
            rb = QRadioButton(tr(title))
            rb.setToolTip(tr(hint))
            rb.setAccessibleDescription(tr(hint))
            small = QLabel(tr(hint))
            small.setObjectName("small")
            small.setContentsMargins(26, 0, 0, 6)
            self.kind_hints.append(small)
            self.kind_group.addButton(rb)
            self.kind_buttons[kid] = rb
            rb.toggled.connect(lambda on, k=kid: on and self._kind(k))
            kind_row.addWidget(rb, i // 2 * 2, i % 2)
            kind_row.addWidget(small, i // 2 * 2 + 1, i % 2)
        lay.addWidget(self.kinds)
        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {}
        lay.addWidget(self.stack, 1)
        self.stack.setVisible(False)                # nothing to fill in before the kind is chosen
        self.options = QWidget()
        opts = QHBoxLayout(self.options)
        opts.setContentsMargins(0, 0, 0, 0)
        self.options.setVisible(False)
        self.alternative_label = QLabel(tr("Test:"))
        opts.addWidget(self.alternative_label)
        self.alternative = QComboBox()
        self.alternative.addItem(tr("two-sided (any difference)"), "two-sided")
        self.alternative.addItem(tr("one-sided: first is greater"), "greater")
        self.alternative.addItem(tr("one-sided: first is smaller"), "less")
        self.alternative.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.alternative.setMinimumContentsLength(6)          # as wide as its texts when there is room
        self.alternative.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.alternative.setMaximumWidth(300)
        self.alternative.currentIndexChanged.connect(self.changed)
        opts.addWidget(self.alternative, 1)
        self.level_label = QLabel(tr("Confidence level:"))
        opts.addWidget(self.level_label)
        self.level = QDoubleSpinBox()
        self.level.setRange(50, 99.9)
        self.level.setDecimals(1)
        self.level.setValue(95)
        self.level.setSuffix(" %")
        self.level.valueChanged.connect(self.changed)
        opts.addWidget(self.level)
        self.ranks = QCheckBox(tr("Rank-based (non-parametric) test"))
        self.ranks.setToolTip(tr("Mann-Whitney U, Wilcoxon, Kruskal-Wallis or Friedman: for ordinal values or "
                              "values that are not normally distributed"))
        self.ranks.toggled.connect(self.changed)
        self.changed.connect(self._show_options)
        opts.addWidget(self.ranks)
        opts.addStretch()
        lay.addWidget(self.options)
        self.space = QWidget()
        lay.addWidget(self.space, 1)
        self.kind = None

    # ---------------------------------------------------------------- data
    def set_dataset(self, ds: Dataset | None):
        state = ds_state(ds)
        if state == getattr(self, "_state", None) and self.pages:
            return
        self.ds, self._state = ds, state
        while self.stack.count():
            w = self.stack.widget(0)
            self.stack.removeWidget(w)
            w.deleteLater()
        self.pages = {"ttest_independent": self._page_independent(), "anova_oneway": self._page_anova(),
                      "ttest_paired": self._page_paired(), "ttest_one": self._page_one(),
                      "anova_rm": self._page_repeated(), "anova_twoway": self._page_twoway()}
        for p in self.pages.values():
            self.stack.addWidget(p)
        if self.kind:
            self.stack.setCurrentWidget(self.pages[self.kind])

    def _kind(self, kid):
        self.kind = kid
        for h in self.kind_hints:                   # the examples help to choose; then the room goes to the variables
            h.setVisible(False)
        self.stack.setVisible(True)
        self.space.setVisible(False)
        self.options.setVisible(True)
        one_sided = kid not in SEVERAL
        self.alternative.setEnabled(one_sided)
        if not one_sided:
            self.alternative.setCurrentIndex(0)
        if kid in self.pages:
            self.stack.setCurrentWidget(self.pages[kid])
        self.changed.emit()

    # ---------------------------------------------------------------- pages
    def _page_independent(self):
        self.ind_outcomes = checklist(self.ds)
        self.ind_outcomes.itemChanged.connect(lambda _: self.changed.emit())
        self.ind_group = var_combo(self.ds, ("nominal", "ordinal"), numeric_only=False, empty=tr("choose..."))
        self.ind_group.currentIndexChanged.connect(self._group_changed)
        self.ind_a, self.ind_b = variable_list(), variable_list()
        for cb in (self.ind_a, self.ind_b):
            cb.currentIndexChanged.connect(lambda _: self.changed.emit())
        return side_by_side(tr("Outcomes:"), SearchList(self.ind_outcomes), [
            (tr("Groups from:"), self.ind_group),
            (tr("Compare:"), stacked(self.ind_a, QLabel(tr("vs")), self.ind_b))])

    def _group_changed(self):
        name = self.ind_group.currentData()
        for cb in (self.ind_a, self.ind_b):
            cb.blockSignals(True)
            cb.clear()
        if name and self.ds is not None:
            vals = group_values(self.ds, name)
            for v, lab in vals:
                self.ind_a.addItem(lab, v)
                self.ind_b.addItem(lab, v)
            if len(vals) > 1:
                self.ind_b.setCurrentIndex(1)
        for cb in (self.ind_a, self.ind_b):
            cb.blockSignals(False)
        self.changed.emit()

    def _page_anova(self):
        self.an_outcomes = checklist(self.ds)
        self.an_outcomes.itemChanged.connect(lambda _: self.changed.emit())
        self.an_group = var_combo(self.ds, ("nominal", "ordinal"), numeric_only=False, empty=tr("choose..."))
        self.an_group.currentIndexChanged.connect(self._an_group_changed)
        self.an_levels = QListWidget()
        self.an_levels.setMinimumHeight(70)
        self.an_levels.itemChanged.connect(lambda _: self.changed.emit())
        return side_by_side(tr("Outcomes:"), SearchList(self.an_outcomes), [
            (tr("Groups from:"), self.an_group), (tr("Groups compared:"), self.an_levels)])

    def _an_group_changed(self):
        name = self.an_group.currentData()
        self.an_levels.blockSignals(True)
        self.an_levels.clear()
        if name and self.ds is not None:
            for v, lab in group_values(self.ds, name):
                it = QListWidgetItem(lab)
                it.setData(Qt.UserRole, v)
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked)
                self.an_levels.addItem(it)
        self.an_levels.blockSignals(False)
        self.changed.emit()

    def _page_paired(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.pair_a = var_combo(self.ds, ("scale", "ordinal"))
        self.pair_b = var_combo(self.ds, ("scale", "ordinal"))
        if self.pair_b.count() > 1:
            self.pair_b.setCurrentIndex(1)
        add = QPushButton(tr("Add pair"))
        add.clicked.connect(self._add_pair)
        row.addWidget(QLabel(tr("First:")))
        row.addWidget(self.pair_a, 1)
        row.addWidget(QLabel(tr("Second:")))
        row.addWidget(self.pair_b, 1)
        row.addWidget(add)
        v.addLayout(row)
        self.pairs = QListWidget()
        v.addWidget(self.pairs, 1)
        rem = QPushButton(tr("Remove pair"))
        rem.clicked.connect(self._remove_pair)
        r2 = QHBoxLayout()
        r2.addWidget(rem)
        r2.addStretch()
        v.addLayout(r2)
        return w

    def _add_pair(self):
        a, b = self.pair_a.currentData(), self.pair_b.currentData()
        if not a or not b or a == b:
            return
        it = QListWidgetItem(f"{a}  -  {b}")
        it.setData(Qt.UserRole, (a, b))
        self.pairs.addItem(it)
        self.changed.emit()

    def _remove_pair(self):
        for it in self.pairs.selectedItems():
            self.pairs.takeItem(self.pairs.row(it))
        self.changed.emit()

    def _page_one(self):
        self.one_vars = checklist(self.ds)
        self.one_vars.itemChanged.connect(lambda _: self.changed.emit())
        self.one_value = QDoubleSpinBox()
        self.one_value.setRange(-1e9, 1e9)
        self.one_value.setDecimals(3)
        self.one_value.valueChanged.connect(self.changed)
        return side_by_side(tr("Variables:"), SearchList(self.one_vars), [(tr("Test value:"), self.one_value)])

    def _page_twoway(self):
        self.tw_outcome = var_combo(self.ds, ("scale", "ordinal"), empty=tr("choose..."))
        self.tw_a = var_combo(self.ds, ("nominal", "ordinal"), numeric_only=False, empty=tr("choose..."))
        self.tw_b = var_combo(self.ds, ("nominal", "ordinal"), numeric_only=False, empty=tr("choose..."))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        for text, cb in ((tr("Outcome:"), self.tw_outcome), (tr("First grouping variable:"), self.tw_a),
                         (tr("Second grouping variable:"), self.tw_b)):
            cb.currentIndexChanged.connect(lambda _: self.changed.emit())
            cb.setMaximumWidth(460)
            lay.addWidget(QLabel(text))
            lay.addWidget(cb)
            lay.addSpacing(6)
        lay.addStretch(1)
        return w

    def _page_repeated(self):
        self.fr_measures = checklist(self.ds)
        self.fr_measures.itemChanged.connect(lambda _: self.changed.emit())
        return side_by_side(tr("Measurements:"), SearchList(self.fr_measures), [])

    # ---------------------------------------------------------------- result
    def _show_options(self):
        """Only the options the chosen test uses: the tests of several means have no one-sided version, their rank-based
        ones report no confidence interval, and the two-way ANOVA has no rank-based version here."""
        kind = next((k for k, b in self.kind_buttons.items() if b.isChecked()), None)
        several = kind in SEVERAL
        if self.kinds.isVisibleTo(self):
            self.ranks.setVisible(kind != "anova_twoway")
        for w in (self.alternative_label, self.alternative):
            w.setVisible(not several)
        for w in (self.level_label, self.level):
            w.setVisible(not several or kind == "anova_twoway" or not self.ranks.isChecked())

    def _options(self):
        return {"alternative": self.alternative.currentData(), "ci_level": round(self.level.value() / 100, 4)}

    def spec(self) -> dict | None:
        s = self._base_spec()
        if s is None or not self._ranked():
            return s
        return analyses.get(s["analysis"]).nonparametric_spec(s)

    def _ranked(self) -> bool:
        return self.ranks.isChecked() and self.kind in RANK_BASED

    def _base_spec(self) -> dict | None:
        if self.ds is None or self.kind is None:
            return None
        o = self._options()
        if self.kind == "anova_rm":
            names = checked(self.fr_measures)
            return analyses.get(self.kind).new_spec({"measures": names}, {"ci_level": o["ci_level"]}) if len(names) >= 3 else None
        if self.kind == "anova_twoway":
            names = [cb.currentData() for cb in (self.tw_outcome, self.tw_a, self.tw_b)]
            if None in names or len(set(names)) < 3:
                return None
            return analyses.get(self.kind).new_spec({"outcome": names[:1], "factor_a": names[1:2], "factor_b": names[2:]},
                                                    {"ci_level": o["ci_level"]})
        if self.kind == "ttest_independent":
            outs, g = checked(self.ind_outcomes), self.ind_group.currentData()
            a, b = self.ind_a.currentData(), self.ind_b.currentData()
            if not outs or not g or a is None or b is None or _eq(a, b):
                return None
            return analyses.get(self.kind).new_spec({"outcomes": outs, "group": [g]}, {**o, "groups": [a, b]})
        if self.kind == "anova_oneway":
            outs, g = checked(self.an_outcomes), self.an_group.currentData()
            levels = [self.an_levels.item(i).data(Qt.UserRole) for i in range(self.an_levels.count())
                      if self.an_levels.item(i).checkState() == Qt.Checked]
            if not outs or not g or len(levels) < 2:
                return None
            groups = None if len(levels) == self.an_levels.count() else levels
            return analyses.get(self.kind).new_spec({"outcomes": outs, "group": [g]},
                                                    {"ci_level": o["ci_level"], "groups": groups})
        if self.kind == "ttest_paired":
            pairs = [self.pairs.item(i).data(Qt.UserRole) for i in range(self.pairs.count())]
            if not pairs:
                return None
            return analyses.get(self.kind).new_spec({"first": [p[0] for p in pairs], "second": [p[1] for p in pairs]}, o)
        names = checked(self.one_vars)
        if not names:
            return None
        return analyses.get(self.kind).new_spec({"variables": names}, {**o, "test_value": self.one_value.value()})

    def summary(self) -> tuple[str, str]:
        if self.kind is None:
            return (tr("Choose what you compare"),
                    tr("Two groups, three or more groups, the same cases twice, or one group against a value."))
        ranks = self._ranked()
        suggested = tr("Suggested: {title}", title=tr(analyses.get(RANK_BASED[self.kind] if ranks else self.kind).title))
        if self.spec() is None:
            need = {"ttest_independent": tr("Tick the outcomes, choose the grouping variable and two different groups."),
                    "anova_oneway": tr("Tick the outcomes, choose the grouping variable and at least two groups."),
                    "ttest_paired": tr("Add at least one pair of variables (first and second measurement)."),
                    "ttest_one": tr("Tick at least one variable and set the test value."),
                    "anova_rm": tr("Tick three or more measurements of the same cases."),
                    "anova_twoway": tr("Choose the outcome and two different grouping variables.")}[self.kind]
            return suggested, need
        if ranks:
            extra = {"ttest_independent": tr("Compares the ranks of two groups: U, z, p, medians, r and the rank-biserial "
                                          "correlation with its confidence interval."),
                     "anova_oneway": tr("Compares the ranks of the groups: H, p, epsilon squared and Dunn's post hoc "
                                     "tests (Holm)."),
                     "ttest_paired": tr("Signed ranks of the differences: W+, z, p, medians, r and the rank-biserial "
                                     "correlation."),
                     "ttest_one": tr("Signed ranks of the differences from the test value: W+, z, p, r and the "
                                  "rank-biserial correlation."),
                     "anova_rm": tr("Ranks within each case: chi-square, p, mean ranks and Kendall's W.")}[self.kind]
            return suggested, extra + " " + tr("No normal distribution is needed.")
        extra = {"anova_rm": tr("F with the Greenhouse-Geisser correction (does not assume sphericity), Mauchly's test, partial and "
                                "generalized eta squared and paired comparisons (Holm)."),
                 "anova_twoway": tr("Both groupings and their interaction (Type III), partial eta squared, comparisons of the groups "
                                    "(Tukey) and the differences within each group."),
                 "ttest_independent": tr("Welch's t-test (does not assume equal variances), with Student's t, "
                                      "Levene's test, Cohen's d and Hedges' g."),
                 "anova_oneway": tr("Welch's F (does not assume equal variances) with the classic F, Levene's test, "
                                 "eta squared and omega squared, and Games-Howell and Tukey post hoc comparisons."),
                 "ttest_paired": tr("Paired t-test on the differences, with Cohen's d_z and Hedges' g_z."),
                 "ttest_one": tr("t-test of the mean against the test value, with Cohen's d and Hedges' g.")}[self.kind]
        return suggested, extra + " " + tr("Step 4 checks normality first.")


class CompareDialog(QDialog):
    """Analyze menu: a t-test chosen directly, with the same form as the guided panel."""

    def __init__(self, parent, ds: Dataset, kind: str):
        super().__init__(parent)
        self.setWindowTitle(tr(analyses.get(kind).title))
        ranks = kind in BASE_OF
        kind = BASE_OF.get(kind, kind)
        self.resize(680, 520)
        lay = QVBoxLayout(self)
        self.ds = ds
        self.panel = ComparePanel()
        self.panel.set_dataset(ds)
        self.panel.kinds.setVisible(False)
        self.panel.kind_buttons[kind].setChecked(True)
        self.panel.ranks.setChecked(ranks)
        self.panel.ranks.setVisible(False)
        lay.addWidget(self.panel, 1)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setObjectName("small")
        lay.addWidget(self.hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        dress(bb, tr("Run"))
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.panel.changed.connect(lambda: self.hint.setText(self.panel.summary()[1]))
        self.hint.setText(self.panel.summary()[1])

    def _ok(self):
        if self.panel.spec() is None:
            self.hint.setText(self.panel.summary()[1])
            return
        problem = spec_problem(self.panel.spec(), self.ds)
        if problem:                          # say it here and keep the choices
            show_problem(self.hint, problem)
            return
        self.accept()
