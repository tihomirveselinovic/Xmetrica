"""Building blocks of the window: data table model, variable editor, background worker, dialogs.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import html
import threading

import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QEvent, QObject, QSize, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout,
                               QHeaderView, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QStyledItemDelegate, QTableWidget, QTableWidgetItem, QVBoxLayout)

from .. import analyses
from ..data import MEASURES, Dataset, Variable
from ..i18n import N_, tr
from .icons import icon, pixmap
from .style import color


class Notice(QLabel):
    """A short message over the bottom of the window, used like a status bar. It takes no place in the layout,
    so the page does not move when it comes and goes."""

    def __init__(self, window):
        super().__init__(window)
        self.setObjectName("notice")
        self.setTextFormat(Qt.PlainText)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.clearMessage)
        window.installEventFilter(self)
        self.hide()

    def showMessage(self, text: str, ms: int = 0):
        self.timer.stop()
        if not text:
            return self.clearMessage()
        self.setText(text)
        self._place()
        self.show()
        self.raise_()
        if ms:
            self.timer.start(ms)

    def clearMessage(self):
        self.timer.stop()
        self.clear()
        self.hide()

    def currentMessage(self) -> str:
        return self.text()

    def _place(self):
        window = self.parentWidget()
        most = max(240, window.width() - 80)
        self.setWordWrap(False)
        size = self.sizeHint()
        if size.width() > most:
            self.setWordWrap(True)
            size = QSize(most, self.heightForWidth(most))
        self.resize(size)
        self.move((window.width() - size.width()) // 2, window.height() - size.height() - 24)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize and self.isVisible():
            self._place()
        return False


def measure_name(measure: str) -> str:
    return {"nominal": tr("nominal"), "ordinal": tr("ordinal"), "scale": tr("scale")}.get(measure, measure)


def variable_text(v: Variable) -> str:
    """How a variable is shown in the lists: 'Exam score (exam_score)   [scale]'."""
    return f"{v.display_name()}   [{measure_name(v.measure)}]"


def make_primary(button: QPushButton, on: bool = True) -> QPushButton:
    """The one button of a page that leads on is filled with the accent colour."""
    name = "primary" if on else ""
    if button.objectName() != name:
        button.setObjectName(name)
        button.style().unpolish(button)
        button.style().polish(button)
    shape = button.property("shape")
    if shape:
        side = "left" if button.layoutDirection() == Qt.RightToLeft else "right"
        button.setIconSize(QSize(23, 18))
        button.setIcon(icon(shape, "on_accent" if on else "soft", gap=5, gap_side=side))
    return button


def action_button(text: str, shape: str = "", fn=None, tip: str = "", primary: bool = False,
                  icon_right: bool = False) -> QPushButton:
    b = QPushButton(text)
    if shape:
        b.setProperty("shape", shape)
    if icon_right:
        b.setLayoutDirection(Qt.RightToLeft)
    if tip:
        b.setToolTip(tip)
    if fn is not None:
        b.clicked.connect(lambda _=False: fn())
    return make_primary(b, primary)


def dress(box: QDialogButtonBox, ok_text: str = "") -> QDialogButtonBox:
    """The buttons of a dialog: the first one is the main one; the texts are in the language of the program."""
    ok = box.button(QDialogButtonBox.Ok)
    if ok is not None:
        if ok_text:
            ok.setText(ok_text)
        make_primary(ok)
    for which, text in ((QDialogButtonBox.Cancel, tr("Cancel")), (QDialogButtonBox.Close, tr("Close"))):
        if box.button(which) is not None:
            box.button(which).setText(text)
    for b in box.buttons():
        b.setIcon(QIcon())                      # no icons of the system's own style
    return box


class Card(QPushButton):
    """A choice with an icon, a title and a line of explanation."""

    def __init__(self, title: str, text: str, shape: str, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setCheckable(True)
        self.setAccessibleName(title)
        self.setAccessibleDescription(text)
        self.setToolTip(f"{title}: {text}")
        self.shape = shape
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(12)
        self.picture = QLabel()
        self.picture.setFixedSize(24, 24)
        words = QVBoxLayout()
        words.setSpacing(1)
        self.title, self.text_label = QLabel(title), QLabel(text)
        self.title.setObjectName("strong")
        self.text_label.setObjectName("small")
        self.text_label.setWordWrap(True)
        words.addStretch()
        words.addWidget(self.title)
        words.addWidget(self.text_label)
        words.addStretch()
        row.addWidget(self.picture)
        row.addLayout(words, 1)
        for w in (self.picture, self.title, self.text_label):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.toggled.connect(self._draw)
        self._draw(False)

    def _draw(self, on: bool):
        self.picture.setPixmap(pixmap(self.shape, "accent" if on else "soft", 24, max(1.0, self.devicePixelRatioF())))

    def sizeHint(self):
        return self.layout().sizeHint()

    def minimumSizeHint(self):
        return self.layout().minimumSize()


class StepDelegate(QStyledItemDelegate):
    """A step on the left; a finished one has a check mark at the right end."""
    DONE = Qt.UserRole + 1

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if index.data(self.DONE):
            size = 16
            r = option.rect
            pm = pixmap("check", "ok", size, painter.device().devicePixelRatioF())
            painter.drawPixmap(r.right() - size - 8, r.center().y() - size // 2 + 1, pm)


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
            return QColor(color("faint"))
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
    COLS = [N_("Name"), N_("Label"), N_("Type"), N_("Measure"), N_("Value labels"), N_("Missing codes")]

    def __init__(self, parent=None):
        super().__init__(0, len(self.COLS), parent)
        self.setHorizontalHeaderLabels([tr(c) for c in self.COLS])
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(34)
        self.setWordWrap(False)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        h = self.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Interactive)
        h.setStretchLastSection(True)
        for col, width in enumerate((110, 200, 80, 115, 200)):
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
        self.setItem(r, 2, ro(tr("numeric") if v.type == "numeric" else tr("text")))
        combo = QComboBox()
        combo.setObjectName("cell")
        for m in MEASURES:
            combo.addItem(measure_name(m), m)
        combo.setCurrentIndex(combo.findData(v.measure))
        combo.currentIndexChanged.connect(lambda _, row=r, cb=combo: self._measure_changed(row, cb.currentData()))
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
                it.setForeground(QColor(color("faint")))
                it.setToolTip(tr("Measured as: {measure}", measure=measure_name(v.measure)))
            (self.selected if v.name in (preselected or []) else self.available).addItem(it)
        mid = QVBoxLayout()
        b_add, b_rem = QPushButton(tr("Add")), QPushButton(tr("Remove"))
        b_add.setIcon(icon("arrow-right"))
        b_rem.setIcon(icon("arrow-left"))
        b_add.clicked.connect(lambda: self._move(self.available, self.selected))
        b_rem.clicked.connect(lambda: self._move(self.selected, self.available))
        self.available.itemDoubleClicked.connect(lambda _: self._move(self.available, self.selected))
        self.selected.itemDoubleClicked.connect(lambda _: self._move(self.selected, self.available))
        mid.addStretch()
        mid.addWidget(b_add)
        mid.addWidget(b_rem)
        mid.addStretch()
        left, right = QVBoxLayout(), QVBoxLayout()
        left.addWidget(QLabel(tr("Variables")))
        left.addWidget(self.available)
        right.addWidget(QLabel(tr("Analyse")))
        right.addWidget(self.selected)
        lists.addLayout(left, 3)
        lists.addLayout(mid, 1)
        lists.addLayout(right, 3)
        lay.addLayout(lists)
        if extra is not None:
            lay.addWidget(extra)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        dress(bb, tr("Run"))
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
    label.setText(f"<span style='color:{color("error")}'>{html.escape(text)}</span>".replace("\n", "<br>"))


def ds_state(ds):
    """Changes when other data are opened and when a variable is described differently (level, label, codes), so
    that the panels of step 3 know when to fill their lists again."""
    return None if ds is None else (id(ds), tuple(repr(v.to_dict()) for v in ds.variables))
