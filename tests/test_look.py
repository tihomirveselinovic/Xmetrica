"""Tests for the look and the language of the windows: themes, icons, texts that can be translated.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import ast
import glob
import json
import os
import re
import sys
import tempfile

from xmetrica import i18n

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUI = sorted(glob.glob(os.path.join(ROOT, "xmetrica", "gui", "*.py")))


def _offscreen():
    if not os.environ.get("DISPLAY") and sys.platform.startswith("linux"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _collect():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from collect_texts import collect
    return collect()


def test_translation():
    folder = i18n.folder
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, "bs.json"), "w", encoding="utf-8") as f:
            json.dump({"language": "Bosanski", "plural": "slavic", "texts": {
                "Saved {path}": "Snimljeno: {path}", "Added: {step}": "Dodano: {korak}", "Back": "",
                "{n} case|{n} cases": ["{n} slučaj", "{n} slučaja", "{n} slučajeva"]}}, f)
        try:
            i18n.folder = lambda: tmp
            assert i18n.available() == {"en": "English", "bs": "Bosanski"}
            assert i18n.set_language("bs") == "bs" and i18n.tr("Saved {path}", path="a{b}.csv") == "Snimljeno: a{b}.csv"
            assert i18n.tr("Added: {step}", step="x") == "Added: x"            # a mistake in the translation
            assert i18n.tr("Back") == "Back" and i18n.tr("100 % {of}") == "100 % {of}"     # empty, not in the list
            got = [i18n.ntr("{n} case", "{n} cases", n).split()[1] for n in (1, 2, 5, 11, 21, 22, 112, 0)]
            assert got == ["slučaj", "slučaja", "slučajeva", "slučajeva", "slučaj", "slučaja", "slučajeva", "slučajeva"], got
            assert i18n.set_language("../bs") == "en" and i18n.set_language("nope") == "en"
            assert i18n.ntr("{n} case", "{n} cases", 1) == "1 case" and i18n.ntr("{n} case", "{n} cases", 0) == "0 cases"
        finally:
            i18n.folder = folder
            i18n.set_language("en")


def test_texts_are_ready_for_translation():
    texts = _collect()                      # raises for tr(f"...")
    assert len(texts) > 300
    for t in texts:
        for part in t.split("|") if t.count("{n}") else [t]:
            re.sub(r"\{\w+\}", "", part)
            assert "{}" not in part, t
    # every translation fits the program: the same values, all plural forms
    for code in i18n.available():
        if code == "en":
            continue
        with open(os.path.join(i18n.folder(), f"{code}.json"), encoding="utf-8") as f:
            d = json.load(f)
        forms = {i18n.PLURALS[d["plural"]](n) for n in range(200)}
        for t, x in d["texts"].items():
            for one in ([x] if isinstance(x, str) else x):
                if one:
                    assert set(re.findall(r"\{\w+\}", one)) <= set(re.findall(r"\{\w+\}", t)), (code, t)
            assert isinstance(x, str) or len(x) == len(forms), (code, t)


def test_colours_and_icons():
    """Colours only in style.py, readable text, and every icon that is used exists."""
    from xmetrica.gui.style import THEMES, stylesheet
    from xmetrica.paths import resource_path

    def light(c):
        v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]

    def contrast(a, b):
        a, b = sorted((light(a), light(b)), reverse=True)
        return (a + 0.05) / (b + 0.05)
    names = set(THEMES["light"])
    for theme, c in THEMES.items():
        assert set(c) == names, theme
        for text, ground in (("text", "page"), ("text", "side"), ("text", "accent_soft"), ("soft", "page"), ("soft", "side"),
                             ("soft", "box"), ("soft", "accent_soft"), ("accent", "accent_soft"), ("on_accent", "accent"),
                             ("on_accent", "accent_dark"), ("ok", "page"), ("warn", "page"), ("error", "page")):
            assert contrast(c[text], c[ground]) >= 4.5, (theme, text, ground, contrast(c[text], c[ground]))
    for f in re.findall(r"url\(controls:([\w-]+\.svg)\)", stylesheet()):
        assert os.path.isfile(resource_path("resources", "controls", f)), f
    with open(resource_path("resources", "icons.json"), encoding="utf-8") as f:
        icons = set(json.load(f)["icons"])
    for path in GUI:
        with open(path, encoding="utf-8") as f:
            src = f.read()
        if not path.endswith("style.py"):
            assert not re.search(r"#[0-9a-fA-F]{6}\b", src), f"a colour outside style.py: {path}"
        for n in ast.walk(ast.parse(src)):
            if isinstance(n, ast.Call) and getattr(n.func, "id", "") in ("icon", "pixmap") and n.args \
                    and isinstance(n.args[0], ast.Constant):
                assert n.args[0].value in icons, (path, n.args[0].value)
            if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "action_button" and len(n.args) > 1 \
                    and isinstance(n.args[1], ast.Constant):
                assert n.args[1].value in icons, (path, n.args[1].value)
    from xmetrica.gui.main_window import QUESTION_ICONS, STEP_ICONS
    assert set(STEP_ICONS) | set(QUESTION_ICONS.values()) <= icons


def test_every_text_of_the_windows_is_translated():
    """With the made-up language every text of the windows must change; what does not was written without tr()."""
    _offscreen()
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import (QAbstractButton, QComboBox, QLabel, QListWidget, QTableWidget, QTextEdit, QWidget)
    from xmetrica.gui import compare, make_app, predict, relate, scale, transform_dialogs, widgets
    from xmetrica.gui.main_window import MainWindow
    from xmetrica.paths import examples_dir
    make_app()
    i18n.set_language(i18n.PSEUDO)
    left = {}
    w = MainWindow()
    try:
        w.session.open_data(os.path.join(examples_dir(), "students.sav"))
        w._data_loaded()
        ds = w.session.dataset
        data = {v.display_name() for v in ds.variables} | {"R", "Python"}
        names = {t for i in range(w.start.files.count()) for t in (w.start.files.item(i).text(),
                                                                   w.start.files.item(i).toolTip())}

        def check(where, text):
            if any(c.isalpha() for c in text) and "~" not in text and "[" not in text and text not in data | names:
                left.setdefault(text, where)

        def scan(root, where):
            for x in root.findChildren(QWidget) + [root]:
                if isinstance(x, (QLabel, QAbstractButton)) and x.objectName() != "problem":
                    check(where, x.text())
                if isinstance(x, QComboBox):
                    [check(where, x.itemText(i)) for i in range(x.count())]
                if isinstance(x, QListWidget):
                    [check(where, x.item(i).text()) for i in range(x.count())]
                if isinstance(x, QTableWidget):
                    [check(where, x.horizontalHeaderItem(i).text()) for i in range(x.columnCount()) if x.horizontalHeaderItem(i)]
                if not isinstance(x, QTextEdit):
                    check(where, x.toolTip())
            check(where, root.windowTitle() if root is not w else "")
        w.recent_menu.clear()                         # names of files
        for a in w.findChildren(QAction):
            check("menu", a.text())
        for q, card in w.q_cards.items():
            w.go(2)
            card.click()
            scan(w, q)
        for b in w.compare_panel.kind_buttons.values():
            b.setChecked(True)
            scan(w, "compare")
        dialogs = [d(w, ds) for d in transform_dialogs.DIALOGS.values()] + [
            compare.CompareDialog(w, ds, "ttest_one"), relate.RelateDialog(w, ds, "crosstab"), predict.PredictDialog(w, ds),
            scale.ReliabilityDialog(w, ds), widgets.VariablePicker(w, "[~]", ds, ("scale",))]
        for d in dialogs:
            scan(d, type(d).__name__)
        assert not left, left
    finally:
        i18n.set_language("en")
        w.modified = False
        w.close()
        w.deleteLater()


def test_main_buttons_and_steps():
    _offscreen()
    from xmetrica.gui import make_app
    from xmetrica.gui.main_window import MainWindow
    from xmetrica.gui.widgets import StepDelegate
    from xmetrica.paths import examples_dir
    make_app()
    w = MainWindow()
    try:
        assert w.open_button.objectName() == "primary" and w.next_from_data.objectName() == ""
        assert w.plan_box.isHidden() and not w.start.isHidden() and w.data_view.isHidden()
        w.session.open_data(os.path.join(examples_dir(), "students.sav"))
        w._data_loaded()
        assert w.open_button.objectName() == "" and w.next_from_data.objectName() == "primary"
        assert w.steps.item(0).data(StepDelegate.DONE) and not w.steps.item(4).data(StepDelegate.DONE)
        assert w.data_info.text() == "students.sav, 120 cases, 7 variables"
        assert w.start.isHidden() and not w.data_view.isHidden()
        from xmetrica import analyses
        items = [w.session.add_and_run(analyses.get("descriptives").new_spec({"variables": [v]}))
                 for v in ("age", "exam_score")]
        w._refresh_plan()
        assert not w.plan_box.isHidden() and w.plan_list.count() == 2
        w.show_item(items[0])
        assert w.plan_list.currentRow() == 0
        w.modified = False
        w.new_project()
        assert w.plan_box.isHidden() and not w.start.isHidden() and w.open_button.objectName() == "primary"
    finally:
        w.modified = False
        w.close()
        w.deleteLater()


def test_recent_files():
    """The list on the first page and in the File menu: newest first, no doubles, examples left out."""
    _offscreen()
    from PySide6.QtWidgets import QMessageBox
    from xmetrica.gui import make_app, start
    from xmetrica.gui.main_window import MainWindow
    from xmetrica.paths import examples_dir
    make_app()
    w = MainWindow()
    old = w.settings.value(start.KEY)
    said = []
    info = QMessageBox.information
    QMessageBox.information = staticmethod(lambda *a, **k: said.append(a[2]))
    try:
        w.settings.setValue(start.KEY, "not a list")
        assert start.recent(w.settings) == []
        w._refresh_recent()
        assert w.start.box.isHidden() and not w.start.first.isHidden() and not w.recent_menu.isEnabled()
        with tempfile.TemporaryDirectory() as tmp:
            data = [os.path.join(tmp, f"d{i}.csv") for i in range(start.MOST + 2)]
            for p in data:
                with open(p, "w") as f:
                    f.write("x,y\n1,2\n3,5\n4,4\n")
                w.modified = False
                w.open_data(p)
            w.open_data(os.path.join(examples_dir(), "students.sav"))
            w.open_data(data[5])
            got = start.recent(w.settings)
            assert got[0] == data[5] and len(got) == len(set(got)) == start.MOST and got[1] == data[-1], got
            project = os.path.join(tmp, "p.xmetrica")
            w._save(project)
            assert start.recent(w.settings)[0] == project
            w.new_project()
            assert w.start.files.count() == start.MOST == len(w.recent_menu.actions())
            w.start.files.itemClicked.emit(w.start.files.item(0))
            assert w.session.path == project and w.session.dataset.n_cases == 3
            w.modified = False
            w.new_project()
            os.remove(data[5])
            w.recent_menu.actions()[1].trigger()
            assert len(said) == 1 and "d5.csv" in said[0] and data[5] not in start.recent(w.settings)
            w.start._clear()
            assert start.recent(w.settings) == [] and w.start.box.isHidden() and os.path.isfile(data[0])
    finally:
        QMessageBox.information = info
        w.settings.setValue(start.KEY, old) if old is not None else w.settings.remove(start.KEY)
        w.modified = False
        w.close()
        w.deleteLater()


def test_fields_notice_and_new_data():
    """Numbers fit in their fields, messages do not move the page, and new data are shown when they are opened."""
    from PySide6.QtWidgets import QDoubleSpinBox, QLineEdit, QMessageBox, QSpinBox
    from xmetrica import analyses
    from xmetrica.paths import examples_dir
    from xmetrica.gui import make_app
    from xmetrica.gui.main_window import MainWindow
    app = make_app()
    for field, value in ((QDoubleSpinBox(), 95.0), (QSpinBox(), 12)):
        field.setValue(value)
        if isinstance(field, QDoubleSpinBox):
            field.setDecimals(1)
            field.setSuffix(" %")
        field.show()
        app.processEvents()
        edit = field.findChild(QLineEdit)
        assert edit.width() >= edit.fontMetrics().horizontalAdvance(field.text()) + 6, (edit.width(), field.text())
        field.close()
        field.deleteLater()
    w = MainWindow()
    question = QMessageBox.question
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
    try:
        w.resize(1200, 760)
        w.show()
        w.open_data(os.path.join(examples_dir(), "students.sav"))
        app.processEvents()
        size = w.centralWidget().size()
        w.statusBar().showMessage("Saved " + "a long name " * 40)
        app.processEvents()
        assert w.notice.isVisible() and w.centralWidget().size() == size
        assert w.rect().contains(w.notice.geometry()), w.notice.geometry()
        w.statusBar().clearMessage()
        assert not w.notice.isVisible()
        w.session.add(analyses.get("descriptives").new_spec({"variables": ["age"]}))
        w.go(5)
        w.open_data(os.path.join(examples_dir(), "students.sav"))
        assert w.stack.currentIndex() == 0
    finally:
        QMessageBox.question = question
        w.modified = False
        w.close()
        w.deleteLater()
