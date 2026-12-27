"""Every menu command of the window runs without an error (file dialogs and message boxes answer
"cancel" at once, dialogs close at once). Catches mistakes such as a menu passing its "checked" flag
to a command that expects something else.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import sys
import traceback

from test_core import EX  # noqa: E402

SKIP = {"Exit", "Quit", "Validation report...", "Check engines (self-test)", "About Xmetrica"}


def test_every_menu_command(update=False):
    if not os.environ.get("DISPLAY") and sys.platform.startswith("linux"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox
    from xmetrica.gui import make_app
    from xmetrica.gui.main_window import MainWindow
    errors = []
    saved = {}

    def patch(obj, name, value):
        saved[(obj, name)] = getattr(obj, name)
        setattr(obj, name, value)
    old_hook = sys.excepthook
    sys.excepthook = lambda t, v, tb: errors.append("".join(traceback.format_exception(t, v, tb)))
    patch(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("", "")))
    patch(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    for n in ("information", "warning", "critical", "about"):
        patch(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.Ok))
    patch(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.No))
    patch(QDialog, "exec", lambda self: 0)
    chosen = []                       # a new language makes a new window; test_look.py tests that
    patch(MainWindow, "set_preference", lambda self, key, value: chosen.append((key, value)))
    make_app()
    from PySide6.QtCore import QSettings
    settings = QSettings("Xmetrica", "Xmetrica")
    before = {k: settings.value(k) for k in settings.allKeys()}   # the Settings menu changes them
    try:
        w = MainWindow()
        w.show()
        w.open_data(os.path.join(EX, "students.sav"))
        ran = []

        def walk(menu, path):
            for a in menu.actions():
                if a.menu():
                    walk(a.menu(), path + [a.text().replace("&", "")])
                elif not a.isSeparator() and a.isEnabled() and a.text() not in SKIP:
                    n = len(errors)
                    a.trigger()
                    QApplication.processEvents()
                    ran.append(" > ".join(path + [a.text()]))
                    assert len(errors) == n, f"{ran[-1]}:\n{errors[-1]}"
        for m in w.menuBar().actions():
            walk(m.menu(), [m.text().replace("&", "")])
        assert len(ran) > 30 and w._guide.isVisible()
        assert {("language", "en"), ("language", "bs"), ("theme", "dark"), ("theme", "system")} <= set(chosen)
        w.modified = False
        w.close()
    finally:
        settings.clear()
        for k, v in before.items():
            settings.setValue(k, v)
        settings.sync()
        sys.excepthook = old_hook
        for (obj, name), value in saved.items():
            setattr(obj, name, value)


def test_dialogs_and_folders(update=False):
    """Findings of the test on Windows: dialogs keep the choices on an error and show only the options a test
    uses; files are never offered to be saved in the program's folder."""
    if not os.environ.get("DISPLAY") and sys.platform.startswith("linux"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from xmetrica.data import read_data
    from xmetrica.gui import make_app
    from xmetrica.gui.compare import CompareDialog
    from xmetrica.gui.main_window import MainWindow
    from xmetrica.gui.predict import PredictDialog
    from xmetrica.paths import examples_dir
    make_app()
    ds = read_data(os.path.join(EX, "students.sav"))

    def tick(lw, name):
        for i in range(lw.count()):
            if lw.item(i).data(Qt.UserRole) == name:
                lw.item(i).setCheckState(Qt.Checked)
    d = PredictDialog(None, ds)
    for outcome, words in (("exam_score", "120 categories"), ("gender", "120 categories")):
        d.panel.outcome.setCurrentIndex(d.panel.outcome.findData(outcome))
        tick(d.panel.lists[0], "id")
        d._ok()
        assert d.result() == 0 and words in d.hint.text(), d.hint.text()
    for kind, one_sided, level in (("ttest_independent", True, True), ("mannwhitney", True, True),
                                   ("anova_oneway", False, True), ("kruskal", False, False),
                                   ("friedman", False, False)):
        p = CompareDialog(None, ds, kind).panel
        assert (not p.alternative.isHidden(), not p.level.isHidden()) == (one_sided, level), kind
    w = MainWindow()
    old = w.settings.value("last_dir")
    try:
        w.settings.setValue("last_dir", examples_dir())
        assert os.path.isdir(w._last_dir()) and w._last_dir() != examples_dir()
        w.settings.setValue("last_dir", os.path.dirname(os.path.abspath(__file__)))
        assert w._last_dir() == os.path.dirname(os.path.abspath(__file__))
    finally:
        w.settings.setValue("last_dir", old) if old is not None else w.settings.remove("last_dir")
        w.modified = False
        w.close()
