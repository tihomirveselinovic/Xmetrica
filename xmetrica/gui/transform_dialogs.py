"""Dialogs for the data transformations: recode, reverse items, compute, scale score, select cases.
Each dialog returns a step (see xmetrica/transform.py); the session applies it.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import re

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from .. import transform as T
from ..data import Dataset
from ..i18n import N_, ntr, tr
from .quiet import QComboBox, QDoubleSpinBox, QSpinBox
from .widgets import dress, measure_name, variable_list, variable_text

MEASURES = ("scale", "ordinal", "nominal")


def _measure_combo(default="scale"):
    cb = QComboBox()
    for key in MEASURES:
        cb.addItem(measure_name(key), key)
    cb.setCurrentIndex(max(0, cb.findData(default)))
    return cb


def _var_list(ds: Dataset, numeric_only=True, checkable=True):
    lw = QListWidget()
    lw.setMinimumHeight(120)
    for v in ds.variables:
        if numeric_only and v.type != "numeric":
            continue
        it = QListWidgetItem(variable_text(v))
        it.setData(Qt.UserRole, v.name)
        if checkable:
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
        lw.addItem(it)
    return lw


def _checked(lw):
    return [lw.item(i).data(Qt.UserRole) for i in range(lw.count()) if lw.item(i).checkState() == Qt.Checked]


def _check(lw, names):
    for i in range(lw.count()):
        it = lw.item(i)
        it.setCheckState(Qt.Checked if it.data(Qt.UserRole) in names else Qt.Unchecked)


def _old_text(old: dict) -> str:
    if old.get("missing"):
        return "missing"
    if "range" in old:
        lo, hi = old["range"]
        return f"{'lowest' if lo is None else _fmt(lo)} to {'highest' if hi is None else _fmt(hi)}"
    return _fmt(old.get("value"))


def _number(text):
    try:
        f = float(text.replace(",", "."))
        return int(f) if f.is_integer() else f
    except ValueError:
        return None


def _fmt(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "missing"
    return f"{v:g}" if isinstance(v, (int, float)) else str(v)


class _StepDialog(QDialog):
    """Common frame: a form, an error/preview line and OK/Cancel. Subclasses build step()."""
    title = ""

    def __init__(self, parent, ds: Dataset, help_text: str = ""):
        super().__init__(parent)
        self.ds = ds
        self.setWindowTitle(tr(self.title))
        self.resize(560, 520)
        self.lay = QVBoxLayout(self)
        if help_text:
            h = QLabel(help_text)
            h.setWordWrap(True)
            h.setObjectName("small")
            self.lay.addWidget(h)
        self.form = QFormLayout()
        self.lay.addLayout(self.form)
        self.preview = QLabel("")
        self.preview.setWordWrap(True)
        self.preview.setObjectName("small")
        self.bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        dress(self.bb, tr("Add"))
        self.bb.accepted.connect(self._ok)
        self.bb.rejected.connect(self.reject)
        self.result_step: dict | None = None

    def finish(self):
        self.lay.addWidget(self.preview)
        self.lay.addWidget(self.bb)
        self.update_preview()

    def step(self) -> dict:
        raise NotImplementedError

    def edit(self, step: dict):
        """Fill the dialog with an existing step, to change it."""
        self.setWindowTitle(tr("Change: {title}", title=tr(self.title)))
        self.bb.button(QDialogButtonBox.Ok).setText(tr("Save changes"))
        self.load(step)
        self.update_preview()

    def load(self, step: dict):
        raise NotImplementedError

    def _set_text_fields(self, step: dict):
        for key in ("target", "label"):
            w = getattr(self, key, None)
            if isinstance(w, QLineEdit) and step.get(key) is not None:
                w.setText(str(step[key]))
        if hasattr(self, "measure") and step.get("measure"):
            self.measure.setCurrentIndex(max(0, self.measure.findData(step["measure"])))

    def update_preview(self, *_):
        try:
            st = self.step()
            new = T.apply_step(st, self.ds)
            self._preview_look("small")
            self.preview.setText(self.describe(st, new))
            self.bb.button(QDialogButtonBox.Ok).setEnabled(True)
        except T.TransformError as e:
            self._preview_look("problem")
            self.preview.setText(str(e))
            self.bb.button(QDialogButtonBox.Ok).setEnabled(False)

    def _preview_look(self, name: str):
        if self.preview.objectName() != name:
            self.preview.setObjectName(name)
            self.preview.style().unpolish(self.preview)
            self.preview.style().polish(self.preview)

    def describe(self, st, new: Dataset) -> str:
        names = T.made_by(st)
        if not names:
            return ""
        parts = []
        for n in names[:3]:
            x = new.numeric_column(n)
            vals = ", ".join(_fmt(v) for v in x.head(6).tolist())
            parts.append(tr("{variable}: {valid} valid of {cases}; first cases: {values}", variable=n,
                            valid=int(x.notna().sum()), cases=len(x), values=vals))
        return tr("Preview:") + " " + " | ".join(parts)

    def _ok(self):
        try:
            st = self.step()
            T.apply_step(st, self.ds)
        except T.TransformError as e:
            self.preview.setText(str(e))
            return
        self.result_step = st
        self.accept()


class RecodeDialog(_StepDialog):
    title = N_("Recode values")

    def __init__(self, parent, ds):
        super().__init__(parent, ds, tr("Old values: a value (3 or Mostar), a range (1 to 2, lowest to 2, 4 to highest) or "
                                     "missing. New values: a number or missing. The first rule that fits is used."))
        self.source = variable_list()
        for v in ds.variables:
            self.source.addItem(v.display_name(), v.name)
        self.source.currentIndexChanged.connect(self._source_changed)
        self.form.addRow(tr("Variable:"), self.source)
        self.same = QCheckBox(tr("Change this variable itself"))
        self.same.toggled.connect(self._same_toggled)
        self.form.addRow("", self.same)
        self.target = QLineEdit()
        self.target.textChanged.connect(self.update_preview)
        self.form.addRow(tr("New variable:"), self.target)
        self.rules = QTableWidget(8, 2)
        self.rules.setHorizontalHeaderLabels([tr("Old value(s)"), tr("New value")])
        self.rules.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.rules.itemChanged.connect(self.update_preview)
        self.form.addRow(tr("Rules:"), self.rules)
        self.other = QComboBox()
        self.other.addItem(tr("keep them as they are"), "copy")
        self.other.addItem(tr("set them to missing"), "missing")
        self.other.currentIndexChanged.connect(self.update_preview)
        self.form.addRow(tr("Other values:"), self.other)
        self.label = QLineEdit()
        self.label.textChanged.connect(self.update_preview)
        self.form.addRow(tr("Label:"), self.label)
        self.measure = _measure_combo("ordinal")
        self.form.addRow(tr("Measured as:"), self.measure)
        self._source_changed()
        self.finish()

    def _source_changed(self, *_):
        name = self.source.currentData()
        if name and not self.same.isChecked():
            self.target.setText(f"{name}_rec")
        if name:
            self.measure.setCurrentIndex(max(0, self.measure.findData(self.ds.variable(name).measure)))
        self.update_preview()

    def _same_toggled(self, on):
        self.target.setEnabled(not on)
        self.target.setText(self.source.currentData() if on else f"{self.source.currentData()}_rec")

    def load(self, step):
        self.source.setCurrentIndex(max(0, self.source.findData(step.get("source"))))
        self.same.setChecked(step.get("target") == step.get("source"))
        self.rules.blockSignals(True)
        self.rules.clearContents()
        rules = step.get("rules", [])
        self.rules.setRowCount(max(8, len(rules) + 2))
        for r, rule in enumerate(rules):
            self.rules.setItem(r, 0, QTableWidgetItem(_old_text(rule["old"])))
            self.rules.setItem(r, 1, QTableWidgetItem(_fmt(rule.get("new"))))
        self.rules.blockSignals(False)
        self.other.setCurrentIndex(max(0, self.other.findData(step.get("else", "copy"))))
        self._set_text_fields(step)

    def _parse_old(self, text):
        t = text.strip()
        if not t:
            return None
        if t.lower() in ("missing", "sysmis", "na"):
            return {"missing": True}
        m = re.match(r"^\s*(lowest|lo|-?[\d.,]+)\s+(?:to|thru|-)\s+(highest|hi|-?[\d.,]+)\s*$", t, re.I)
        if m:
            lo = None if m.group(1).lower() in ("lowest", "lo") else _number(m.group(1))
            hi = None if m.group(2).lower() in ("highest", "hi") else _number(m.group(2))
            if (lo is None and m.group(1).lower() not in ("lowest", "lo")) or \
                    (hi is None and m.group(2).lower() not in ("highest", "hi")):
                raise T.TransformError(tr("'{t}' is not a range of numbers.", t=t))
            return {"range": [lo, hi]}
        n = _number(t)
        return {"value": n if n is not None else t}

    def step(self):
        rules = []
        for r in range(self.rules.rowCount()):
            old_item, new_item = self.rules.item(r, 0), self.rules.item(r, 1)
            old = self._parse_old(old_item.text() if old_item else "")
            if old is None:
                continue
            nt = (new_item.text().strip() if new_item else "")
            if nt.lower() in ("missing", "sysmis", "na"):
                new = None
            else:
                new = _number(nt)
                if new is None:
                    raise T.TransformError(tr("Rule {number}: the new value must be a number or 'missing'.", number=r + 1))
            rules.append({"old": old, "new": new})
        st = {"type": "recode", "source": self.source.currentData(), "target": self.target.text().strip(),
              "rules": rules, "else": self.other.currentData(), "measure": self.measure.currentData()}
        if self.label.text().strip():
            st["label"] = self.label.text().strip()
        return st


class ReverseDialog(_StepDialog):
    title = N_("Reverse items")

    def __init__(self, parent, ds):
        super().__init__(parent, ds, tr("For negatively worded items: new value = lowest + highest - old value "
                                     "(on a 1-5 scale 1 becomes 5, 2 becomes 4)."))
        self.items = _var_list(ds)
        self.items.itemChanged.connect(self._items_changed)
        self.form.addRow(tr("Items:"), self.items)
        row = QHBoxLayout()
        self.lo, self.hi = QDoubleSpinBox(), QDoubleSpinBox()
        for sb, v in ((self.lo, 1), (self.hi, 5)):
            sb.setRange(-1e6, 1e6)
            sb.setDecimals(0)
            sb.setValue(v)
            sb.valueChanged.connect(self.update_preview)
        row.addWidget(QLabel(tr("lowest")))
        row.addWidget(self.lo)
        row.addWidget(QLabel(tr("highest")))
        row.addWidget(self.hi)
        row.addStretch()
        self.form.addRow(tr("Possible values:"), row)
        self.suffix = QLineEdit("_r")
        self.suffix.textChanged.connect(self.update_preview)
        self.form.addRow(tr("New names end with:"), self.suffix)
        self.replace = QCheckBox(tr("Change the items themselves (no new variables)"))
        self.replace.toggled.connect(lambda on: (self.suffix.setEnabled(not on), self.update_preview()))
        self.form.addRow("", self.replace)
        self.finish()

    def load(self, step):
        self.items.blockSignals(True)
        _check(self.items, step.get("variables", []))
        self.items.blockSignals(False)
        self.lo.setValue(float(step.get("min", 1)))
        self.hi.setValue(float(step.get("max", 5)))
        self.replace.setChecked(step.get("suffix", "_r") == "")
        if step.get("suffix"):
            self.suffix.setText(step["suffix"])

    def _items_changed(self, *_):
        names = _checked(self.items)
        if names:
            vals = np.concatenate([self.ds.numeric_column(n).dropna().to_numpy() for n in names])
            if len(vals):
                self.lo.setValue(float(np.min(vals)))
                self.hi.setValue(float(np.max(vals)))
        self.update_preview()

    def step(self):
        return {"type": "reverse", "variables": _checked(self.items), "min": _number(str(self.lo.value())),
                "max": _number(str(self.hi.value())), "suffix": "" if self.replace.isChecked() else self.suffix.text().strip()}


class ComputeDialog(_StepDialog):
    title = N_("Compute a variable")

    def __init__(self, parent, ds):
        super().__init__(parent, ds, tr("Write a formula with variable names, numbers, + - * / ^, comparisons "
                                     "(== != < <= > >=, and, or, not) and the functions abs, sqrt, exp, log, log10, "
                                     "round(x, digits), min, max, mean, sum (across values of a case), z (standard "
                                     "scores) and missing(x). Double-click a variable to insert it. A missing value "
                                     "gives a missing result."))
        self.target = QLineEdit()
        self.target.textChanged.connect(self.update_preview)
        self.form.addRow(tr("New variable:"), self.target)
        self.expr = QLineEdit()
        self.expr.setPlaceholderText("e.g. (q1 + q2 + q3) / 3")
        self.expr.textChanged.connect(self.update_preview)
        self.form.addRow(tr("Formula:"), self.expr)
        self.vars = _var_list(ds, numeric_only=False, checkable=False)
        self.vars.itemDoubleClicked.connect(self._insert)
        self.form.addRow(tr("Variables:"), self.vars)
        self.label = QLineEdit()
        self.form.addRow(tr("Label:"), self.label)
        self.measure = _measure_combo("scale")
        self.form.addRow(tr("Measured as:"), self.measure)
        self.finish()

    def load(self, step):
        self.expr.setText(step.get("expression", ""))
        self._set_text_fields(step)

    def _insert(self, item):
        name = item.data(Qt.UserRole)
        token = name if T.NAME_RE.match(name) else f'v("{name}")'
        self.expr.insert(token)
        self.expr.setFocus()

    def step(self):
        st = {"type": "compute", "target": self.target.text().strip(), "expression": self.expr.text().strip(),
              "measure": self.measure.currentData()}
        if self.label.text().strip():
            st["label"] = self.label.text().strip()
        return st


class ScaleDialog(_StepDialog):
    title = N_("Scale score")

    def __init__(self, parent, ds):
        super().__init__(parent, ds, tr("The score of each case is the mean of the items it answered, if it answered "
                                     "at least the given number of items; the sum is that mean times the number of "
                                     "items. Reverse negatively worded items first."))
        self.target = QLineEdit()
        self.target.textChanged.connect(self.update_preview)
        self.form.addRow(tr("New variable:"), self.target)
        self.items = _var_list(ds)
        self.items.itemChanged.connect(self._items_changed)
        self.form.addRow(tr("Items:"), self.items)
        self.method = QComboBox()
        self.method.addItem(tr("mean of the items"), "mean")
        self.method.addItem(tr("sum of the items"), "sum")
        self.method.currentIndexChanged.connect(self.update_preview)
        self.form.addRow(tr("Score:"), self.method)
        self.min_items = QSpinBox()
        self.min_items.setRange(1, 1)
        self.min_items.valueChanged.connect(self.update_preview)
        self.form.addRow(tr("At least answered:"), self.min_items)
        self.label = QLineEdit()
        self.form.addRow(tr("Label:"), self.label)
        self.alpha = QLabel("")
        self.form.addRow(tr("Reliability:"), self.alpha)
        self.finish()

    def choose(self, items: list[str]):
        """Start with these items (after a reliability analysis)."""
        _check(self.items, items)

    def load(self, step):
        _check(self.items, step.get("items", []))          # also sets the range of "at least answered"
        self.method.setCurrentIndex(max(0, self.method.findData(step.get("method", "mean"))))
        self.min_items.setValue(int(step.get("min_items", 1)))
        self._set_text_fields(step)

    def _items_changed(self, *_):
        k = len(_checked(self.items))
        old_max = self.min_items.maximum()
        self.min_items.setRange(1, max(1, k))
        if self.min_items.value() == old_max or self.min_items.value() > k:
            self.min_items.setValue(max(1, k))
        a, n = T.cronbach_alpha(self.ds, _checked(self.items)) if k >= 2 else (None, 0)
        self.alpha.setText(tr("Cronbach's alpha = {alpha} (N = {n} cases with all items)", alpha=f"{a:.3f}", n=n) if a is not None
                           else tr("Cronbach's alpha needs at least two items with values."))
        self.update_preview()

    def step(self):
        st = {"type": "scale", "target": self.target.text().strip(), "items": _checked(self.items),
              "method": self.method.currentData(), "min_items": self.min_items.value(), "measure": "scale"}
        if self.label.text().strip():
            st["label"] = self.label.text().strip()
        return st


class ScoresDialog(_StepDialog):
    """Factor scores: the weights come from a factor analysis, only the names can be changed."""
    title = N_("Factor scores")

    def __init__(self, parent, ds):
        super().__init__(parent, ds, tr("A new variable for each factor, with mean 0: how much of the factor a case has, "
                                     "from all its answers. Cases with a missing answer get no score. The weights are kept "
                                     "in the project; they do not change when the factor analysis is run again."))
        self.start: dict = {}
        self.names: list[QLineEdit] = []

    def load(self, step):
        self.start = dict(step)
        for i, target in enumerate(step["targets"], 1):
            field = QLineEdit(target)
            field.textChanged.connect(self.update_preview)
            self.form.addRow(tr("Name for factor {n}:", n=i), field)
            self.names.append(field)
        self.lay.addStretch(1)
        self.finish()

    def step(self):
        return {**self.start, "targets": [f.text().strip() for f in self.names]}


class AnswersDialog(_StepDialog):
    """Answers of a questionnaire given as text: one number for each answer, the same for all chosen questions."""
    title = N_("Text answers to numbers")

    def __init__(self, parent, ds):
        super().__init__(parent, ds, tr("Turns answers such as \"Agree (4)\" or \"Agree\" into numbers that can be analysed. Tick the "
                                     "questions with the same answers. The text variables stay as they are."))
        self.resize(700, 660)
        self.vars = QListWidget()
        self.vars.setMinimumHeight(130)
        groups = T.answer_groups(ds)
        ticked = T.likely_answers(ds)
        for n in [n for g in groups for n in g]:
            it = QListWidgetItem(ds.variable(n).display_name())
            it.setData(Qt.UserRole, n)
            it.setToolTip(ds.variable(n).display_name())
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if n in ticked else Qt.Unchecked)
            self.vars.addItem(it)
        self.vars.itemChanged.connect(lambda _: self._fill())
        self.form.addRow(tr("Questions:"), self.vars)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels([tr("Answer"), tr("Number")])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(170)
        self.table.itemChanged.connect(self.update_preview)
        self.form.addRow(tr("Answers:"), self.table)
        row = QHBoxLayout()
        for text, by in ((tr("Move up"), -1), (tr("Move down"), 1)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, d=by: self._move(d))
            row.addWidget(b)
        b = QPushButton(tr("Number them 1, 2, 3 ... from the top"))
        b.clicked.connect(lambda _=False: self.number())
        row.addWidget(b)
        row.addStretch()
        self.form.addRow("", row)
        self.prefix = QLineEdit("q")
        self.prefix.setMaximumWidth(140)
        self.prefix.textChanged.connect(self.update_preview)
        self.form.addRow(tr("Names of the new variables start with:"), self.prefix)
        self.measure = _measure_combo("ordinal")
        self.measure.currentIndexChanged.connect(self.update_preview)
        self.form.addRow(tr("Measure:"), self.measure)
        self.targets: list[str] | None = None            # the names of a step that is being changed
        self.finish()
        self._fill()

    def _rows(self) -> list[tuple[str, str]]:
        return [(self.table.item(r, 0).text(), self.table.item(r, 1).text().strip()) for r in range(self.table.rowCount())]

    def _show(self, rows):
        self.table.blockSignals(True)
        self.table.setRowCount(len(rows))
        for r, (text, number) in enumerate(rows):
            it = QTableWidgetItem(text)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, 0, it)
            self.table.setItem(r, 1, QTableWidgetItem(number))
        self.table.blockSignals(False)
        self.update_preview()

    def _fill(self):
        """The answers of the ticked questions; numbers that are there already are kept."""
        found = T.answers_of(self.ds, _checked(self.vars))
        have = [r for r in self._rows() if r[0] in found]
        new = [(t, "" if T.answer_number(t)[0] is None else str(T.answer_number(t)[0])) for t in found
               if t not in {r[0] for r in have}]
        rows = have + new
        if all(T.answer_number(t)[0] is not None for t in found):
            rows.sort(key=lambda r: found.index(r[0]))
        self._show(rows)

    def _move(self, by: int):
        r, rows = self.table.currentRow(), self._rows()
        if 0 <= r < len(rows) and 0 <= r + by < len(rows):
            rows[r], rows[r + by] = rows[r + by], rows[r]
            self._show(rows)
            self.table.setCurrentCell(r + by, 0)

    def number(self):
        self._show([(t, str(i)) for i, (t, _n) in enumerate(self._rows(), 1)])

    def choose(self, items):
        _check(self.vars, items)

    def step(self):
        names, start = _checked(self.vars), self.prefix.text().strip()
        targets, i = [], 0
        for _n in names:
            i += 1
            while f"{start}{i}" in self.ds:
                i += 1
            targets.append(f"{start}{i}")
        if self.targets is not None and len(self.targets) == len(names) and start == self._start:
            targets = self.targets
        codes = []
        for text, number in self._rows():
            x = _number(number)
            if number and x is None:
                raise T.TransformError(tr("'{value}' is not a number.", value=number))
            codes.append([text, x])
        return {"type": "answers", "variables": names, "targets": targets, "codes": codes, "measure": self.measure.currentData()}

    def load(self, step):
        self.targets = list(step["targets"])
        self._start = self.targets[0].rstrip("0123456789")
        self.prefix.setText(self._start)
        _check(self.vars, step["variables"])
        self._show([(a, "" if x is None else _fmt(x)) for a, x in step["codes"]])
        self.measure.setCurrentIndex(max(0, self.measure.findData(step.get("measure", "ordinal"))))

    def describe(self, st, new):
        left = sum(x is None for _t, x in st["codes"])
        text = tr("New variables: {names}.", names=", ".join(st["targets"][:6]) + (" ..." if len(st["targets"]) > 6 else ""))
        return text + (" " + ntr("{n} answer has no number and becomes missing.", "{n} answers have no number and become missing.", left)
                       if left else "")


class SelectDialog(_StepDialog):
    title = N_("Select cases")

    def __init__(self, parent, ds):
        super().__init__(parent, ds, tr("Only the cases for which the condition is true are used, from now on "
                                     "(cases where it is missing are left out). Examples: faculty == 2,  "
                                     "age >= 20 and gender == 1,  city != \"Mostar\". The results say which "
                                     "cases were selected."))
        self.expr = QLineEdit()
        self.expr.textChanged.connect(self.update_preview)
        self.form.addRow(tr("Condition:"), self.expr)
        self.vars = _var_list(ds, numeric_only=False, checkable=False)
        self.vars.itemDoubleClicked.connect(
            lambda it: (self.expr.insert(it.data(Qt.UserRole) if T.NAME_RE.match(it.data(Qt.UserRole))
                                         else f'v("{it.data(Qt.UserRole)}")'), self.expr.setFocus()))
        self.form.addRow(tr("Variables:"), self.vars)
        self.finish()

    def step(self):
        return {"type": "filter", "expression": self.expr.text().strip()}

    def load(self, step):
        self.expr.setText(step.get("expression", ""))

    def describe(self, st, new):
        return tr("{selected} of {cases} cases are selected.", selected=new.n_cases, cases=self.ds.n_cases)


DIALOGS = {"recode": RecodeDialog, "reverse": ReverseDialog, "compute": ComputeDialog, "scale": ScaleDialog,
           "scores": ScoresDialog, "answers": AnswersDialog, "filter": SelectDialog}
TITLES = {"answers": N_("Text answers to numbers..."), "recode": N_("Recode values..."), "reverse": N_("Reverse items..."), "compute": N_("Compute a variable..."),
          "scale": N_("Scale score..."), "filter": N_("Select cases...")}
