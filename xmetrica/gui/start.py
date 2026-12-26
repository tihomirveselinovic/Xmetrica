"""The first page before data are opened: the last projects and data files, one click away. The list of them is
kept in the settings of this computer only.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import json
import os

from PySide6.QtCore import QRect, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QStyle,
                               QStyledItemDelegate, QStyleOptionViewItem, QVBoxLayout, QWidget)

from ..i18n import tr
from ..paths import examples_dir, is_inside
from ..project import EXTENSION
from .icons import pixmap
from .style import color
from .widgets import action_button

KEY = "recent"
MOST = 8


def recent(settings: QSettings) -> list[str]:
    try:
        paths = json.loads(settings.value(KEY, "") or "[]")
    except (TypeError, ValueError):
        return []
    return [p for p in paths if isinstance(p, str)][:MOST] if isinstance(paths, list) else []


def _same(a: str, b: str) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def forget(settings: QSettings, path: str | None = None):
    """Take a file (None: all of them) off the list; the file itself is not touched."""
    settings.setValue(KEY, json.dumps([p for p in recent(settings) if path is not None and not _same(p, path)]))


def remember(settings: QSettings, path: str):
    path = os.path.abspath(path)
    if is_inside(path, examples_dir()):               # the example data have a button of their own
        return
    settings.setValue(KEY, json.dumps([path] + [p for p in recent(settings) if not _same(p, path)][:MOST - 1]))


class _TwoLines(QStyledItemDelegate):
    """An icon, the name of the file and, softer, its folder."""

    def sizeHint(self, option, index):
        return QSize(200, 2 * option.fontMetrics.height() + 18)

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        opt.widget.style().drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        path = index.data(Qt.UserRole)
        r, h = option.rect, option.fontMetrics.height()
        shape = "chart-dots" if path.lower().endswith(EXTENSION) else "table"
        painter.save()
        painter.drawPixmap(r.left() + 12, r.center().y() - 10,
                           pixmap(shape, "accent", 20, painter.device().devicePixelRatioF()))
        x, width = r.left() + 46, r.width() - 58
        strong = QFont(option.font)
        strong.setWeight(QFont.DemiBold)
        for text, y, font, ink in ((os.path.basename(path), r.top() + 8, strong, "text"),
                                   (os.path.dirname(path), r.top() + 10 + h, option.font, "soft")):
            painter.setFont(font)
            painter.setPen(QColor(color(ink)))
            painter.drawText(QRect(x, y, width, h), Qt.AlignVCenter | Qt.AlignLeft,
                             painter.fontMetrics().elidedText(text, Qt.ElideMiddle, width))
        painter.restore()


class StartPanel(QWidget):
    chosen = Signal(str)          # a file of the list
    cleared = Signal()
    guide = Signal()

    def __init__(self, settings: QSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 14, 0, 0)
        lay.setSpacing(8)
        self.box = QWidget()
        inner = QVBoxLayout(self.box)
        inner.setContentsMargins(0, 0, 0, 0)
        head = QHBoxLayout()
        lab = QLabel(tr("Continue where you left off"))
        lab.setObjectName("section")
        head.addWidget(lab)
        head.addStretch()
        clear = action_button(tr("Clear the list"), fn=self._clear, tip=tr("The files themselves stay where they are."))
        clear.setObjectName("quiet")
        head.addWidget(clear)
        inner.addLayout(head)
        self.files = QListWidget()
        self.files.setItemDelegate(_TwoLines(self.files))
        self.files.setSelectionMode(QAbstractItemView.SingleSelection)
        self.files.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.files.setCursor(Qt.PointingHandCursor)
        self.files.setAccessibleName(tr("Continue where you left off"))
        self.files.itemClicked.connect(self._open)
        inner.addWidget(self.files)
        lay.addWidget(self.box)
        self.first = QWidget()
        first = QVBoxLayout(self.first)
        first.setContentsMargins(0, 0, 0, 0)
        lab = QLabel(tr("First time here?"))
        lab.setObjectName("section")
        first.addWidget(lab)
        lab = QLabel(tr("Open the example data (120 students) and follow the steps on the left. The user guide explains "
                        "each of them."))
        lab.setObjectName("lead")
        lab.setWordWrap(True)
        first.addWidget(lab)
        row = QHBoxLayout()
        row.addWidget(action_button(tr("User guide"), "help-circle", self.guide.emit))
        row.addStretch()
        first.addLayout(row)
        lay.addWidget(self.first)
        lay.addStretch(1)
        self.refresh()

    def refresh(self):
        paths = recent(self.settings)
        self.files.clear()
        for p in paths:
            it = QListWidgetItem(os.path.basename(p))
            it.setData(Qt.UserRole, p)
            it.setToolTip(p)
            self.files.addItem(it)
        self.box.setVisible(bool(paths))
        self.first.setVisible(not paths)
        if paths:
            row = max(self.files.sizeHintForRow(0), 40)
            self.files.setFixedHeight(row * len(paths) + 12)

    def _open(self, item: QListWidgetItem):
        self.chosen.emit(item.data(Qt.UserRole))

    def _clear(self):
        forget(self.settings)
        self.refresh()
        self.cleared.emit()

    def keyPressEvent(self, e):
        it = self.files.currentItem()
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and self.files.hasFocus() and it is not None:
            self._open(it)
        else:
            super().keyPressEvent(e)
