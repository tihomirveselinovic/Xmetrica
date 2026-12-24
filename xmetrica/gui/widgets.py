"""Building blocks of the window: data table model, variable editor, background worker, dialogs.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import html
import threading

import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QObject, Qt, QThread, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout,
                               QHeaderView, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from .. import analyses
from ..data import MEASURES, Dataset, Variable


# ------------------------------------------------------------------ data view
class DataModel(QAbstractTableModel):
    """Read-only view of the data; value labels shown next to codes, missing codes in grey."""

    def __init__(self, ds: Dataset | None = None, parent=None):
        super().__init__(parent)
        self.ds = ds

    def set_dataset(self, ds: Dataset | None):
        self.beginResetModel()
        self.ds = ds
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if self.ds is None or parent.isValid() else self.ds.n_cases

    def columnCount(self, parent=QModelIndex()):
        return 0 if self.ds is None or parent.isValid() else len(self.ds.variables)

    def data(self, index, role=Qt.DisplayRole):
        if self.ds is None or not index.isValid():
            return None
        var = self.ds.variables[index.column()]
        value = self.ds.frame.iat[index.row(), index.column()]
        if role == Qt.DisplayRole:
            if pd.isna(value):
                return ""
            if isinstance(value, float) and value.is_integer():
                value = int(value)
            label = var.value_labels.get(value)
            return f"{value} ({label})" if label else str(value)
        if role == Qt.ForegroundRole and not pd.isna(value) and value in var.missing_values:
            return QColor("#a0a4aa")
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignRight | Qt.AlignVCenter) if var.type == "numeric" else int(Qt.AlignLeft | Qt.AlignVCenter)
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if self.ds is None or role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal:
            return self.ds.variables[section].name
        return str(section + 1)


# ------------------------------------------------------------------ variables editor
class VariablesTable(QTableWidget):
    """One row per variable: name, label, type, measure, value labels, missing codes."""
    changed = Signal(object)   # Variable
    COLS = ["Name", "Label", "Type", "Measure", "Value labels", "Missing codes"]

    def __init__(self, parent=None):
        super().__init__(0, len(self.COLS), parent)
        self.setHorizontalHeaderLabels(self.COLS)
        self.verticalHeader().setVisible(False)
        h = self.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Interactive)
        h.setStretchLastSection(True)
        for col, width in enumerate((110, 200, 75, 105, 200)):
            self.setColumnWidth(col, width)
        self.ds: Dataset | None = None
        self._loading = False
        self.itemChanged.connect(self._item_changed)

    def set_dataset(self, ds: Dataset | None):
        self._loading = True
        self.ds = ds
        self.clearContents()
        self.setRowCount(0 if ds is None else len(ds.variables))
        if ds is not None:
            for r, v in enumerate(ds.variables):
                self._fill_row(r, v)
        self._loading = False

    def _fill_row(self, r: int, v: Variable):
        def ro(text):
            it = QTableWidgetItem(text)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            return it
        self.setItem(r, 0, ro(v.name))
        self.setItem(r, 1, QTableWidgetItem(v.label))
        self.setItem(r, 2, ro(v.type))
        combo = QComboBox()
        combo.addItems(MEASURES)
        combo.setCurrentText(v.measure)
        combo.currentTextChanged.connect(lambda text, row=r: self._measure_changed(row, text))
        self.setCellWidget(r, 3, combo)
        labels = "; ".join(f"{_short(k)} = {lab}" for k, lab in v.value_labels.items())
        self.setItem(r, 4, ro(labels))
        self.setItem(r, 5, QTableWidgetItem(", ".join(_short(m) for m in v.missing_values)))

    def _measure_changed(self, row: int, text: str):
        if self._loading or self.ds is None:
            return
        v = self.ds.variables[row]
        v.measure = text
        self.changed.emit(v)

    def _item_changed(self, item: QTableWidgetItem):
        if self._loading or self.ds is None:
            return
        v = self.ds.variables[item.row()]
        if item.column() == 1:
            v.label = item.text().strip()
        elif item.column() == 5:
            codes = []
            for part in item.text().replace(";", ",").split(","):
                part = part.strip()
                if not part:
                    continue
                try:
                    num = float(part)
                    codes.append(int(num) if num.is_integer() else num)
                except ValueError:
                    codes.append(part)
            v.missing_values = codes
        else:
            return
        self.changed.emit(v)


def _short(x) -> str:
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)


# ------------------------------------------------------------------ background work
class Worker(QObject):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.cancel = threading.Event()

    def run(self):
        try:
            self.done.emit(self.fn(self.cancel))
        except Exception as e:  # shown to the user, logged by the caller
            self.failed.emit(str(e))


class _Relay(QObject):
    """Lives in the window's thread, so the callbacks run there (Qt queues the signal)."""

    def __init__(self, parent, on_done, on_failed):
        super().__init__(parent)
        self.on_done, self.on_failed = on_done, on_failed

    @Slot(object)
    def done(self, value):
        self.on_done(value)

    @Slot(str)
    def failed(self, msg):
        self.on_failed(msg)


_RUNNING: set = set()   # keeps thread, worker and relay alive until the work is finished


def stop_all_workers(timeout_ms: int = 3000) -> None:
    """On exit: ask running work to stop and wait for the threads."""
    for thread, worker, _relay in list(_RUNNING):
        worker.cancel.set()
        thread.quit()
        thread.wait(timeout_ms)


def start_worker(parent, fn, on_done, on_failed) -> tuple[QThread, Worker]:
    """Run fn(cancel) in a background thread; on_done/on_failed are called in the window's thread.
    The Python objects are kept referenced until the thread ends - otherwise Python would delete
    the worker as soon as this function returns and the work would never run."""
    thread = QThread(parent)
    worker = Worker(fn)
    relay = _Relay(parent, on_done, on_failed)
    job = (thread, worker, relay)
    _RUNNING.add(job)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.done.connect(relay.done)
    worker.failed.connect(relay.failed)
    worker.done.connect(thread.quit)
    worker.failed.connect(thread.quit)
    thread.finished.connect(lambda: _RUNNING.discard(job))
    thread.start()
    return thread, worker


# ------------------------------------------------------------------ variable picker
class VariablePicker(QDialog):
    """Free mode (Analyze menu): choose variables for an analysis from two lists."""

    def __init__(self, parent, title: str, ds: Dataset, allowed_measures: tuple[str, ...],
                 preselected: list[str] | None = None, extra=None, include_text: bool = False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(620, 420)
        lay = QVBoxLayout(self)
        lists = QHBoxLayout()
        self.available = QListWidget()
        self.selected = QListWidget()
        for lw in (self.available, self.selected):
            lw.setSelectionMode(QAbstractItemView.ExtendedSelection)
        for v in ds.variables:
            if v.type != "numeric" and not include_text:
                continue
            it = QListWidgetItem(v.display_name())
            it.setData(Qt.UserRole, v.name)
            if v.measure not in allowed_measures:
                it.setForeground(QColor("#9a9da3"))
                it.setToolTip(f"{v.measure} variable")
            (self.selected if v.name in (preselected or []) else self.available).addItem(it)
        mid = QVBoxLayout()
        b_add, b_rem = QPushButton("Add  >"), QPushButton("<  Remove")
        b_add.clicked.connect(lambda: self._move(self.available, self.selected))
        b_rem.clicked.connect(lambda: self._move(self.selected, self.available))
        self.available.itemDoubleClicked.connect(lambda _: self._move(self.available, self.selected))
        self.selected.itemDoubleClicked.connect(lambda _: self._move(self.selected, self.available))
        mid.addStretch()
        mid.addWidget(b_add)
        mid.addWidget(b_rem)
        mid.addStretch()
        left, right = QVBoxLayout(), QVBoxLayout()
        left.addWidget(QLabel("Variables"))
        left.addWidget(self.available)
        right.addWidget(QLabel("Analyse"))
        right.addWidget(self.selected)
        lists.addLayout(left, 3)
        lists.addLayout(mid, 1)
        lists.addLayout(right, 3)
        lay.addLayout(lists)
        if extra is not None:
            lay.addWidget(extra)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Run")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    @staticmethod
    def _move(src: QListWidget, dst: QListWidget):
        for it in src.selectedItems():
            dst.addItem(src.takeItem(src.row(it)))

    def chosen(self) -> list[str]:
        return [self.selected.item(i).data(Qt.UserRole) for i in range(self.selected.count())]


def spec_problem(spec: dict | None, ds: Dataset) -> str:
    """Why an analysis chosen in a dialog cannot run ("" when it can), so the dialog can say so and stay open."""
    if spec is None:
        return ""
    try:
        analyses.get(spec["analysis"]).check_spec(spec, ds)
    except analyses.SpecError as e:
        return str(e)
    return ""


def show_problem(label, text: str) -> None:
    label.setText(f"<span style='color:#b3261e'>{html.escape(text)}</span>".replace("\n", "<br>"))


def ds_state(ds):
    """Changes when other data are opened and when a variable is described differently (level, label, codes), so
    that the panels of step 3 know when to fill their lists again."""
    return None if ds is None else (id(ds), tuple(repr(v.to_dict()) for v in ds.variables))
