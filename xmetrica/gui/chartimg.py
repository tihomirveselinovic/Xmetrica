"""SVG charts as images: for the result view and for saving as PNG (300 dpi).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

DPI = 300


def svg_to_image(svg: str, width: float, height: float, ratio: float = 1.0) -> QImage:
    img = QImage(int(round(width)), int(round(height)), QImage.Format_ARGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(p, QRectF(0, 0, width, height))
    p.end()
    img.setDevicePixelRatio(ratio)
    return img


def png_bytes(chart, dpi: int = DPI) -> bytes:
    """A chart (charts.Chart) as PNG bytes at the given resolution, for reports."""
    from PySide6.QtCore import QBuffer, QIODevice
    scale = dpi / 96
    img = svg_to_image(chart.svg, chart.width * scale, chart.height * scale)
    dpm = int(round(dpi / 0.0254))
    img.setDotsPerMeterX(dpm)
    img.setDotsPerMeterY(dpm)
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


def save_png(svg: str, width_px: int, height_px: int, path: str, dpi: int = DPI) -> bool:
    """The chart at its size in inches (pixels / 96) and the given resolution."""
    scale = dpi / 96
    img = svg_to_image(svg, width_px * scale, height_px * scale)
    dpm = int(round(dpi / 0.0254))
    img.setDotsPerMeterX(dpm)
    img.setDotsPerMeterY(dpm)
    return img.save(path, "PNG")
