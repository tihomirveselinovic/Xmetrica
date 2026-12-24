"""The user guide as one PDF, made from the Markdown pages in docs/guide with Qt (no other tools).

    python -m xmetrica.manual Xmetrica-manual.pdf

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import re
import sys

from . import __version__
from .paths import docs_dir

GUIDE_PAGES = ["01-installation.md", "02-data.md", "03-transformations.md", "04-analyses.md",
               "05-analysis-reference.md", "06-results-reports.md", "07-engines-scripts.md", "08-projects-cli.md"]


def _plain_links(md: str) -> str:
    """Links to other pages become their text (a PDF is one document); web links stay."""
    return re.sub(r"\[([^\]]+)\]\((?!https?://)[^)]+\)", r"\1", md)


def manual_markdown(with_reference: bool = True) -> str:
    """The whole guide as one Markdown text: title page, the chapters, the list of analyses."""
    guide = os.path.join(docs_dir(), "guide")
    parts = [f"# Xmetrica {__version__.split('.dev')[0].split('rc')[0]}\n\n"
             f"**User guide** - version {__version__}\n\n"
             "Free statistics with R and Python engines. Copyright (C) 2026 Tihomir Veselinović; "
             "free software under the GNU General Public License, version 3 or later.\n\n"
             "https://github.com/tihomirveselinovic/Xmetrica\n"]
    for name in GUIDE_PAGES:
        with open(os.path.join(guide, name), encoding="utf-8") as f:
            parts.append(_plain_links(f.read()))
    if with_reference:
        with open(os.path.join(docs_dir(), "analyses.md"), encoding="utf-8") as f:
            ref = f.read()
        ref = re.sub(r"^# Analyses in Xmetrica\n+.*?\n", "# Appendix: the analyses in detail\n", ref, count=1,
                     flags=re.S)
        parts.append(_plain_links(ref))
    return "\n\n".join(parts)


def write_pdf(path: str, markdown: str | None = None, title: str = "Xmetrica user guide") -> int:
    """Write the PDF; returns the number of pages. Needs a QGuiApplication (made if missing)."""
    from PySide6.QtCore import QMarginsF, QSizeF
    from PySide6.QtGui import QFont, QGuiApplication, QPageLayout, QPageSize, QPdfWriter, QTextDocument
    if QGuiApplication.instance() is None:
        if not os.environ.get("DISPLAY") and sys.platform.startswith("linux"):
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication   # a full application, so the window can start later
        write_pdf._app = QApplication([])          # kept alive while printing
    doc = QTextDocument()
    doc.setDefaultFont(QFont("Segoe UI" if sys.platform == "win32" else "DejaVu Sans", 10))
    doc.setDefaultStyleSheet("h1 { font-size: 20pt; } h2 { font-size: 14pt; } h3 { font-size: 12pt; } "
                             "table { border-collapse: collapse; } th, td { padding: 3px; } code { font-size: 9pt; }")
    doc.setMarkdown(markdown if markdown is not None else manual_markdown())
    # chapters start on a new page
    from PySide6.QtGui import QTextBlockFormat, QTextCursor
    block = doc.begin().next()
    while block.isValid():
        if block.blockFormat().headingLevel() == 1:
            cur = QTextCursor(block)
            fmt = block.blockFormat()
            fmt.setPageBreakPolicy(QTextBlockFormat.PageBreak_AlwaysBefore)
            cur.setBlockFormat(fmt)
        block = block.next()
    writer = QPdfWriter(path)
    writer.setTitle(title)
    writer.setCreator(f"Xmetrica {__version__}")
    writer.setResolution(96)           # the document lays out in screen units; PDF text stays vector
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(20, 20, 20, 20),
                                     QPageLayout.Millimeter))
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QPainter
    footer = 28                                        # room for the page number
    w, h = writer.width(), writer.height()
    doc.setPageSize(QSizeF(w, h - footer))
    pages = doc.pageCount()
    painter = QPainter(writer)
    painter.setFont(QFont(doc.defaultFont().family(), 8))
    for i in range(pages):
        if i:
            writer.newPage()
        painter.save()
        painter.translate(0, -i * (h - footer))
        clip = QRectF(0, i * (h - footer), w, h - footer)
        painter.setClipRect(clip)
        doc.drawContents(painter, clip)
        painter.restore()
        if i:                                          # no number on the title page
            painter.drawText(QRectF(0, h - footer + 8, w, footer - 8), Qt.AlignHCenter | Qt.AlignTop,
                             f"{title} - {i + 1}")
    painter.end()
    return pages


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = argv[0] if argv else "Xmetrica-manual.pdf"
    n = write_pdf(out)
    print(f"{out}: {n} pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
