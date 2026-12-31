"""Predict an outcome: regression with blocks of predictors, mediation and moderation. The guided panel (step 3)
and the dialogs of the Analyze menu.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout,
                               QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QRadioButton, QSizePolicy,
                               QStackedWidget, QVBoxLayout, QWidget)

from .. import analyses
from ..data import Dataset
from ..i18n import N_, ntr, tr
from .compare import checked, group_values
from .quiet import QComboBox
from .widgets import SearchList, dress, ds_state, side_by_side, variable_list, variable_text, show_problem, spec_problem

MAX_BLOCKS = 6


class RegressionPanel(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ds: Dataset | None = None
        self.reg = analyses.get("regression_linear")
        self.logit = analyses.get("regression_logistic")
        columns = QHBoxLayout(self)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(24)
        lay, right = QVBoxLayout(), QVBoxLayout()
        columns.addLayout(lay, 4)
        columns.addLayout(right, 5)
        lay.setSpacing(6)
        right.setSpacing(6)
        self.outcome = variable_list()
        self.outcome.currentIndexChanged.connect(self._outcome_changed)
        lay.addWidget(QLabel(tr("Outcome:")))
        lay.addWidget(self.outcome)
        self.event = QComboBox()
        self.event.currentIndexChanged.connect(self.changed)
        self.event_label = QLabel(tr("Event (coded 1):"))
        lay.addWidget(self.event_label)
        lay.addWidget(self.event)
        self.blocks_box = QVBoxLayout()
        right.addLayout(self.blocks_box, 1)
        brow = QHBoxLayout()
        self.add_block = QPushButton(tr("Add a block"))
        self.add_block.setToolTip(tr("Hierarchical regression: the next block shows what its predictors add"))
        self.add_block.clicked.connect(lambda: self._add_block())
        self.remove_block = QPushButton(tr("Remove the last block"))
        self.remove_block.clicked.connect(lambda: self._remove_block())
        brow.addWidget(self.add_block)
        brow.addWidget(self.remove_block)
        brow.addStretch()
        right.addLayout(brow)
        self.ref_form = QFormLayout()
        self.ref_form.setContentsMargins(0, 0, 0, 0)
        self.ref_form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        lay.addLayout(self.ref_form)
        self.refs: dict[str, QComboBox] = {}
        self.robust = QCheckBox(tr("HC3 robust standard errors"))
        self.robust.setToolTip(tr("For when the spread of the residuals is not constant (step 4 checks it)"))
        self.robust.toggled.connect(self.changed)
        lay.addWidget(self.robust)
        lay.addStretch(1)
        self.lists: list[QListWidget] = []
        self.labels: list[QLabel] = []
        self._busy = False
        self._fill()

    # ---- data
    def set_dataset(self, ds: Dataset | None):
        state = ds_state(ds)
        if state == getattr(self, "_state", None) and self.outcome.count():
            return
        self.ds, self._state = ds, state
        self._fill()

    def _fill(self):
        old = self.outcome.currentData()
        self.outcome.blockSignals(True)
        self.outcome.clear()
        self.outcome.addItem(tr("choose..."), None)
        for v in (self.ds.variables if self.ds else []):
            if v.type == "numeric" and v.measure == "scale":
                self.outcome.addItem(f"{v.display_name()}   [" + tr("linear regression") + "]", v.name)
            elif len(self.ds.categories(v.name)[1]) == 2:
                self.outcome.addItem(f"{v.display_name()}   [" + tr("logistic regression") + "]", v.name)
        i = self.outcome.findData(old)
        self.outcome.setCurrentIndex(max(0, i))
        self.outcome.blockSignals(False)
        self._outcome_changed()

    def _candidates(self):
        y = self.outcome.currentData()
        vs = [v for v in (self.ds.variables if self.ds else []) if v.name != y]
        return sorted(vs, key=lambda v: self.reg.is_categorical(self.ds, v.name))   # numeric predictors first

    def _make_list(self) -> QListWidget:
        lw = QListWidget()
        lw.setMinimumHeight(80)
        for v in self._candidates():
            cat = self.reg.is_categorical(self.ds, v.name)
            it = QListWidgetItem(variable_text(v) + ("  -  " + tr("dummy variables") if cat else "  -  " + tr("used as a number")
                                                       if v.measure == "ordinal" else ""))
            it.setData(Qt.UserRole, v.name)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            lw.addItem(it)
        lw.itemChanged.connect(lambda item, lw=lw: self._item_changed(lw, item))
        return lw

    def _add_block(self):
        if len(self.lists) >= MAX_BLOCKS:
            return
        lab = QLabel(tr("Block {n}:", n=len(self.lists) + 1) if self.lists else tr("Predictors (block 1):"))
        lab.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        lw = self._make_list()
        box = SearchList(lw)
        self.blocks_box.addWidget(lab)
        self.blocks_box.addWidget(box, 1)
        self.labels.append(lab)
        self.lists.append(lw)
        self._update_block_labels()
        self.changed.emit()

    def _remove_block(self, force=False):
        if len(self.lists) <= (0 if force else 1):
            return
        lw, lab = self.lists.pop(), self.labels.pop()
        for wdg in (lw.parentWidget(), lab):
            self.blocks_box.removeWidget(wdg)
            wdg.hide()
            wdg.deleteLater()
        self._update_block_labels()
        self._refresh_refs()
        self.changed.emit()

    def _update_block_labels(self):
        many = len(self.lists) > 1
        for i, lab in enumerate(self.labels):
            lab.setText(tr("Block {n}:", n=i + 1) if many else tr("Predictors:"))
        self.remove_block.setEnabled(many)
        self.add_block.setEnabled(len(self.lists) < MAX_BLOCKS)

    def is_logistic(self) -> bool:
        y = self.outcome.currentData()
        if not y or self.ds is None:
            return False
        v = self.ds.variable(y)
        return not (v.type == "numeric" and v.measure == "scale")

    def _outcome_changed(self):
        logistic = self.is_logistic()
        self.event.blockSignals(True)
        self.event.clear()
        if logistic:
            y = self.outcome.currentData()
            for val in self.ds.categories(y)[1]:
                self.event.addItem(self.ds.value_label(y, val) or str(val), val)
            self.event.setCurrentIndex(self.event.count() - 1)
        self.event.blockSignals(False)
        self.event.setVisible(logistic)
        self.event_label.setVisible(logistic)
        self.robust.setVisible(not logistic)
        while self.lists:
            self._remove_block(force=True)
        self._add_block()
        self._refresh_refs()

    def _item_changed(self, lw, item):
        """A predictor belongs to one block: ticking it in one block unticks it in the others."""
        if self._busy:
            return
        self._busy = True
        if item.checkState() == Qt.Checked:
            name = item.data(Qt.UserRole)
            for other in self.lists:
                if other is lw:
                    continue
                for i in range(other.count()):
                    if other.item(i).data(Qt.UserRole) == name:
                        other.item(i).setCheckState(Qt.Unchecked)
        self._busy = False
        self._refresh_refs()
        self.changed.emit()

    def _refresh_refs(self):
        keep = {n: cb.currentData() for n, cb in self.refs.items()}
        while self.ref_form.rowCount():
            self.ref_form.removeRow(0)
        self.refs = {}
        for name in self.blocks_flat():
            if not self.reg.is_categorical(self.ds, name):
                continue
            cb = variable_list()
            for v, lab in group_values(self.ds, name):
                if self.ds.variable(name).missing_values and v in self.ds.variable(name).missing_values:
                    continue
                cb.addItem(lab, v)
            if name in keep:
                cb.setCurrentIndex(max(0, cb.findData(keep[name])))
            cb.currentIndexChanged.connect(self.changed)
            self.refs[name] = cb
            self.ref_form.addRow(tr("Reference category of {variable}:", variable=self.ds.variable(name).display_name()), cb)

    # ---- result
    def blocks(self) -> list[list[str]]:
        out = []
        for lw in self.lists:
            out.append([lw.item(i).data(Qt.UserRole) for i in range(lw.count())
                        if lw.item(i).checkState() == Qt.Checked])
        return out

    def blocks_flat(self) -> list[str]:
        return [n for b in self.blocks() for n in b]

    def spec(self) -> dict | None:
        if self.ds is None or not self.outcome.currentData():
            return None
        blocks = [b for b in self.blocks() if b]
        if not blocks:
            return None
        preds = [n for b in blocks for n in b]
        logistic = self.is_logistic()
        opts = {"event": self.event.currentData()} if logistic else {"robust": self.robust.isChecked()}
        if len(blocks) > 1:
            opts["blocks"] = blocks
        refs = {n: cb.currentData() for n, cb in self.refs.items() if cb.currentIndex() > 0}
        if refs:
            opts["reference"] = refs
        a = self.logit if logistic else self.reg
        return a.new_spec({"outcome": [self.outcome.currentData()], "predictors": preds}, opts)

    def summary(self) -> tuple[str, str]:
        logistic = self.is_logistic()
        title = tr("Suggested: logistic regression") if logistic else tr("Suggested: linear regression")
        if not self.outcome.currentData():
            return (tr("Suggested: regression"), tr("Choose the outcome - a numeric variable (linear regression) or one "
                    "with two categories (logistic regression) - and tick the predictors."))
        blocks = [b for b in self.blocks() if b]
        if not blocks:
            return title, tr("Tick one or more predictors. Categories (e.g. faculty) become dummy variables.")
        n = sum(len(b) for b in blocks)
        parts = [ntr("{n} predictor.", "{n} predictors.", n)]
        if any(self.ds.variable(p).measure == "ordinal" and p not in self.refs for b in blocks for p in b):
            parts.append(tr("Ratings (ordinal) are used as numbers; measured as nominal, they would become dummy variables."))
        if logistic:
            if len(blocks) > 1:
                parts.append(ntr("{n} block, with the chi-square change of each block.",
                                 "{n} blocks, with the chi-square change of each block.", len(blocks)))
            parts.append(tr("You get odds ratios with confidence intervals, likelihood-ratio tests, Nagelkerke R2, the "
                            "Hosmer-Lemeshow test and a classification table. Step 4 checks events per predictor and "
                            "separation."))
        else:
            if len(blocks) > 1:
                parts.append(ntr("{n} block (hierarchical regression), with the R2 change of each block.",
                                 "{n} blocks (hierarchical regression), with the R2 change of each block.", len(blocks)))
            parts.append(tr("You get R2, F, B, beta, confidence intervals and VIF. Step 4 checks the residuals (normality, "
                            "constant variance), multicollinearity and unusual cases."))
        return title, " ".join(parts)


class PathsPanel(QWidget):
    """Mediation (X acts on Y through M) or moderation (the effect of X on Y depends on W)."""
    changed = Signal()

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind, self.ds = kind, None
        self.analysis = analyses.get(kind)
        self.third_role = "mediator" if kind == "mediation" else "moderator"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.combos = {}
        left = QWidget()
        col = QVBoxLayout(left)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(6)
        third = tr("Mediator (M): what X acts through") if kind == "mediation" else tr("Moderator (W): what the effect depends on")
        for role, text in (("predictor", tr("Predictor (X):")), (self.third_role, third), ("outcome", tr("Outcome (Y):"))):
            cb = variable_list()
            cb.currentIndexChanged.connect(lambda _: self.changed.emit())
            self.combos[role] = cb
            col.addWidget(QLabel(text))
            col.addWidget(cb)
            col.addSpacing(4)
        self.samples = QComboBox()
        for n in (5000, 1000, 10000):
            self.samples.addItem(tr("{n} bootstrap samples", n=n), n)
        self.samples.setVisible(kind == "mediation")
        self.samples.currentIndexChanged.connect(lambda _: self.changed.emit())
        col.addWidget(self.samples)
        col.addStretch(1)
        self.covariates = QListWidget()
        self.covariates.setMinimumHeight(90)
        self.covariates.itemChanged.connect(lambda _: self.changed.emit())
        lay.addWidget(side_by_side("", left, [(tr("Covariates (held constant, optional):"), SearchList(self.covariates))],
                                   wide_right=True))

    def set_dataset(self, ds: Dataset | None):
        state = ds_state(ds)
        if state == getattr(self, "_state", None):
            return
        self.ds, self._state = ds, state
        for role, cb in self.combos.items():
            old = cb.currentData()
            cb.blockSignals(True)
            cb.clear()
            cb.addItem(tr("choose..."), None)
            for v in ds.variables if ds else []:
                if self._fits(v, role):
                    cb.addItem(variable_text(v), v.name)
            cb.setCurrentIndex(max(0, cb.findData(old)))
            cb.blockSignals(False)
        ticked = set(checked(self.covariates))
        self.covariates.blockSignals(True)
        self.covariates.clear()
        for v in ds.variables if ds else []:
            it = QListWidgetItem(variable_text(v))
            it.setData(Qt.UserRole, v.name)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if v.name in ticked else Qt.Unchecked)
            self.covariates.addItem(it)
        self.covariates.blockSignals(False)
        self.changed.emit()

    def _fits(self, v, role) -> bool:
        """Numbers; as predictor or moderator also variables with two categories."""
        if not self.analysis.is_categorical(self.ds, v.name):
            return True
        return role in self.analysis.TWO_LEVELS and len(self.ds.categories(v.name)[1]) == 2

    def spec(self) -> dict | None:
        names = {role: cb.currentData() for role, cb in self.combos.items()}
        if self.ds is None or None in names.values() or len(set(names.values())) < 3:
            return None
        cov = [n for n in checked(self.covariates) if n not in names.values()]
        return self.analysis.new_spec({**{r: [n] for r, n in names.items()}, "covariates": cov},
                                      {"samples": self.samples.currentData()} if self.kind == "mediation" else {})

    def summary(self) -> tuple[str, str]:
        title = tr("Suggested: {title}", title=tr(self.analysis.title))
        if self.spec() is None:
            return title, (tr("Choose three different variables: the predictor, the mediator and the outcome.") if self.kind == "mediation"
                           else tr("Choose three different variables: the predictor, the moderator and the outcome."))
        return title, (tr("The indirect effect with a bootstrap confidence interval, the direct and the total effect, and a diagram of "
                          "the paths.") if self.kind == "mediation" else
                       tr("The interaction, the slope of the predictor at several values of the moderator, and a chart."))


KINDS = [("regression", N_("Regression"), N_("which variables explain an outcome")),
         ("mediation", N_("Mediation"), N_("X acts on Y through a third variable")),
         ("moderation", N_("Moderation"), N_("the effect of X depends on a third variable"))]


class PredictPanel(QWidget):
    """The guided form of "Predict an outcome": regression, mediation or moderation."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        row = QGridLayout()
        row.setContentsMargins(0, 0, 0, 4)
        row.setHorizontalSpacing(24)
        row.setVerticalSpacing(0)
        self.regression = RegressionPanel()
        self.panels = {"regression": self.regression, "mediation": PathsPanel("mediation"), "moderation": PathsPanel("moderation")}
        self.stack = QStackedWidget()
        self.kind_group = QButtonGroup(self)
        self.kind_buttons = {}
        for i, (kid, title, hint) in enumerate(KINDS):
            b = QRadioButton(tr(title))
            b.setAccessibleDescription(tr(hint))
            small = QLabel(tr(hint))
            small.setObjectName("small")
            small.setWordWrap(True)
            small.setContentsMargins(26, 0, 0, 2)
            row.addWidget(b, 0, i)
            row.addWidget(small, 1, i, Qt.AlignTop)
            row.setColumnStretch(i, 1)
            self.kind_group.addButton(b)
            self.kind_buttons[kid] = b
            self.stack.addWidget(self.panels[kid])
            self.panels[kid].changed.connect(self.changed)
            b.toggled.connect(lambda on, k=kid: on and self._kind(k))
        lay.addLayout(row)
        lay.addWidget(self.stack, 1)
        self.kind = "regression"
        self.kind_buttons["regression"].setChecked(True)

    def _kind(self, kid: str):
        self.kind = kid
        self.stack.setCurrentWidget(self.panels[kid])
        self.changed.emit()

    def set_dataset(self, ds: Dataset | None):
        for p in self.panels.values():
            p.set_dataset(ds)

    def spec(self) -> dict | None:
        return self.panels[self.kind].spec()

    def summary(self) -> tuple[str, str]:
        return self.panels[self.kind].summary()


class PredictDialog(QDialog):
    def __init__(self, parent, ds: Dataset, kind: str = "regression"):
        super().__init__(parent)
        self.setWindowTitle(tr("Linear or logistic regression") if kind == "regression" else tr(analyses.get(kind).title))
        self.resize(680, 620)
        lay = QVBoxLayout(self)
        self.ds = ds
        self.panel = RegressionPanel() if kind == "regression" else PathsPanel(kind)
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

