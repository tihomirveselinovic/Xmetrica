"""The commands of the Help menu of the main window.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFileDialog, QMessageBox, QTextBrowser, QVBoxLayout

from .. import APP_NAME, __version__
from ..i18n import tr
from .widgets import dress


class HelpCommands:
    """Part of MainWindow (it uses the status bar and the last folder of the window)."""

    def show_guide(self, page: str = "index.md"):
        from .help import GuideDialog
        if getattr(self, "_guide", None) is None:
            self._guide = GuideDialog(self, page)
        else:
            self._guide.open_page(page)
        self._guide.show()
        self._guide.raise_()

    def save_manual_pdf(self):
        from ..manual import write_pdf
        path, _ = QFileDialog.getSaveFileName(self, tr("Save the user guide as PDF"),
                                              os.path.join(self._last_dir(), "Xmetrica-user-guide.pdf"), "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            n = write_pdf(path)
        except (OSError, FileNotFoundError) as e:
            QMessageBox.warning(self, APP_NAME, tr("Could not write {path}: {e}", path=path, e=e))
            return
        self.statusBar().showMessage(tr("User guide saved to {path} ({n} pages)", path=path, n=n), 8000)

    def show_catalog(self):
        from PySide6.QtWidgets import QDialog, QDialogButtonBox
        from ..catalog import markdown
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Analyses and engines"))
        dlg.resize(820, 640)
        lay = QVBoxLayout(dlg)
        view = QTextBrowser()
        view.setOpenExternalLinks(True)
        view.setMarkdown(markdown(for_program=True))
        lay.addWidget(view)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        dress(bb)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.exec()

    def validation_report(self):
        """Published reference values and R = Python, computed now on this computer, saved as PDF."""
        path, _ = QFileDialog.getSaveFileName(self, tr("Validation report"),
                                              os.path.join(self._last_dir(), "Xmetrica-validation-report.pdf"),
                                              "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        from ..manual import write_pdf
        from ..validation import build_report

        def progress(text):
            self.statusBar().showMessage(tr("Validation report: {what}...", what=text))
            QGuiApplication.processEvents()
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok, md = build_report(progress)
            write_pdf(path, md, title=tr("Xmetrica validation report"))
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, tr("Could not write {path}: {e}", path=path, e=e))
            return
        finally:
            QGuiApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
        QMessageBox.information(self, APP_NAME, (tr("All checks passed.") if ok else tr("Some checks FAILED - see the report.")) + " "
                                + tr("The report is in {path}.", path=path))

    def run_selftest(self):
        from ..selftest import run_selftest
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok, report = run_selftest()
        finally:
            QGuiApplication.restoreOverrideCursor()
        box = QMessageBox(self)
        box.setWindowTitle(tr("Self-test"))
        box.setIcon(QMessageBox.Information if ok else QMessageBox.Warning)
        box.setText(tr("All checks passed.") if ok else tr("Some checks failed."))
        box.setDetailedText(report)
        box.exec()

    def how_to_cite(self):
        from .help import CitationDialog
        dlg = CitationDialog(self)
        dlg.exec()
        dlg.deleteLater()

    def show_licences(self):
        from .help import LicencesDialog
        dlg = LicencesDialog(self)
        dlg.exec()
        dlg.deleteLater()

    def about(self):
        QMessageBox.about(self, tr("About {program}", program=APP_NAME),
                          "<br>".join([
                              f"<b>{APP_NAME} {__version__}</b>",
                              tr("Statistics for students and researchers, with R and Python engines."), "",
                              "Copyright &copy; 2026 Tihomir Veselinović",
                              tr("Free software under the GNU General Public License v3."),
                              tr("Engines: R (R Core Team) and Python (NumPy, SciPy, statsmodels)."),
                              tr("The licences of all parts: Help > Licences.")]))
