"""The language and the look of the windows (menu Settings), and the keyboard.

A new language or theme is used at once: the window is made again and takes over the project as it is.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QSettings, Qt, QTranslator
from PySide6.QtGui import QActionGroup, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QPushButton

from .. import i18n
from ..i18n import N_, ntr, tr
from . import style
from .widgets import SearchList

LANGUAGE, THEME, REPORT = "language", "theme", "report_language"
THEMES = {"light": N_("Light"), "dark": N_("Dark"), "system": N_("The same as in Windows")}
# buttons and menus that Qt makes itself; its own word -> ours
QT_TEXTS = {"Yes": N_("Yes"), "No": N_("No"), "OK": N_("OK"), "Save": N_("Save"), "Discard": N_("Do not save"),
            "Cancel": N_("Cancel"), "Close": N_("Close"), "Show Details...": N_("Show details..."),
            "Hide Details...": N_("Hide details..."), "Undo": N_("Undo"), "Redo": N_("Redo"), "Cut": N_("Cut"),
            "Copy": N_("Copy"), "Copy Link Location": N_("Copy the link"), "Paste": N_("Paste"),
            "Delete": N_("Delete"), "Select All": N_("Select all")}


class _QtTexts(QTranslator):
    def translate(self, _context, source, _disambiguation=None, _n=-1):
        text = QT_TEXTS.get((source or "").replace("&", ""))
        return tr(text) if text and i18n.language() != "en" else None

    def isEmpty(self):
        return False


def apply(app, language: str, theme: str, report: str = "en") -> None:
    """Use a language and a theme for the windows made from now on, and a language for the results."""
    i18n.set_language(language)
    i18n.set_report_language(report)
    if theme == "system":
        theme = "dark" if app.styleHints().colorScheme() == Qt.ColorScheme.Dark else "light"
    style.use(app, theme)
    if getattr(app, "_xmetrica_texts", None) is None:
        app._xmetrica_texts = _QtTexts(app)
    QCoreApplication.removeTranslator(app._xmetrica_texts)
    QCoreApplication.installTranslator(app._xmetrica_texts)


def saved() -> tuple[str, str, str]:
    s = QSettings("Xmetrica", "Xmetrica")
    theme = str(s.value(THEME) or "light")
    return str(s.value(LANGUAGE) or "en"), theme if theme in THEMES else "light", str(s.value(REPORT) or "en")


class Preferences:
    """The part of MainWindow with the menus Language and Appearance and the shortcuts."""

    def _preference_menus(self, menu):
        language, theme = i18n.language(), saved()[1]
        for title, choices, now, key in (
                (tr("Program language"), i18n.available(), language, LANGUAGE),
                (tr("Report language"), i18n.report_languages(), i18n.report_language(), REPORT),
                (tr("Appearance"), {k: tr(v) for k, v in THEMES.items()}, theme, THEME)):
            sub = menu.addMenu(title)
            group = QActionGroup(self)
            for code, name in choices.items():
                act = sub.addAction(name)
                act.setCheckable(True)
                act.setChecked(code == now)
                act.triggered.connect(lambda _=False, k=key, c=code: self.set_preference(k, c))
                group.addAction(act)

    def set_preference(self, key: str, value: str):
        if value == dict(zip((LANGUAGE, THEME, REPORT), saved()))[key]:
            return
        if not self.run_button.isEnabled():
            self.statusBar().showMessage(tr("Wait until the analysis is finished."), 4000)
            return
        self.settings.setValue(key, value)
        self.settings.sync()
        apply(QApplication.instance(), *saved())
        if key == REPORT:
            self._write_results_again()
        else:
            self.make_again()

    def _write_results_again(self):
        """The results in the new language, from the numbers they have: nothing is computed again."""
        stayed = self.session.rewrite()
        if any(item.result for item in self.session.plan):
            self.modified = True
            self._update_title()
        if self.shown_item is not None:
            self.show_item(self.shown_item)
        self._refresh_report()
        if self.stack.currentIndex() == 3:
            self.go(2)                                # the checks were written in the other language
        if stayed:
            self.statusBar().showMessage(ntr(
                "{n} result stays in its language because the data have changed. Run it again to change it.",
                "{n} results stay in their language because the data have changed. Run them again to change them.", stayed), 9000)

    def make_again(self):
        """A new window with the same project, in the same place."""
        new = type(self)()
        new.restoreGeometry(self.saveGeometry())
        new.session, new.modified = self.session, self.modified
        new._data_loaded()
        new._refresh_plan()
        new._update_engine_status()
        if self.shown_item in new.session.plan:
            new.show_item(self.shown_item)
        at = self.stack.currentIndex()
        new.go(at if at != 3 else 2)                 # step 4 needs the choices of step 3, which start anew
        new._update_title()
        app = QApplication.instance()
        app._xmetrica_window = new                   # keeps it alive
        new.show()
        self.modified = False
        self.close()
        self.deleteLater()
        return new

    # ---------------------------------------------------------------- keyboard
    def _shortcuts(self):
        for i in range(6):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, lambda i=i: self._to_step(i))
        for keys in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(keys), self, self._main_button)
        QShortcut(QKeySequence.Find, self, self._to_search)

    def _to_step(self, index: int):
        self.steps.setCurrentRow(index)               # refused there when no data are open

    def _main_button(self):
        """Ctrl+Enter: the filled button of the page."""
        for b in self.stack.currentWidget().findChildren(QPushButton):
            if b.objectName() == "primary" and b.isVisible() and b.isEnabled():
                b.click()
                return

    def _to_search(self):
        for box in self.stack.currentWidget().findChildren(SearchList):
            if box.field.isVisible():
                box.field.setFocus()
                box.field.selectAll()
                return
