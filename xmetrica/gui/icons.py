"""Icons of the windows, drawn from resources/icons.json (Tabler Icons, MIT) in the colours of the theme.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import functools
import json

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ..paths import resource_path
from .style import color


@functools.lru_cache(maxsize=1)
def _shapes() -> dict[str, str]:
    with open(resource_path("resources", "icons.json"), encoding="utf-8") as f:
        return json.load(f)["icons"]


def pixmap(name: str, colour: str = "soft", size: int = 18, ratio: float = 1.0, gap: int = 0,
           gap_side: str = "right") -> QPixmap:
    """An icon as a picture; colour is a name of the theme (see style.py); gap = empty space next to the text."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color(colour)}" '
           f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{_shapes()[name]}</svg>')
    pm = QPixmap(round((size + gap) * ratio), round(size * ratio))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(p, QRectF(gap * ratio if gap_side == "left" else 0, 0, pm.height(), pm.height()))
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name: str, colour: str = "soft", selected: str | None = None, size: int = 18, gap: int = 0,
         gap_side: str = "right") -> QIcon:
    """An icon for buttons and lists, sharp at every Windows scaling; selected = its colour in a selected row."""
    ic = QIcon()
    for ratio in (1.0, 1.25, 1.5, 2.0, 3.0):
        ic.addPixmap(pixmap(name, colour, size, ratio, gap, gap_side), QIcon.Normal)
        ic.addPixmap(pixmap(name, "faint", size, ratio, gap, gap_side), QIcon.Disabled)
        ic.addPixmap(pixmap(name, selected or colour, size, ratio, gap, gap_side), QIcon.Selected)
    return ic
