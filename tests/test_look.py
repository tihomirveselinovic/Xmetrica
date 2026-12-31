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
        assert set(d["texts"]) == set(texts), (code, set(texts) ^ set(d["texts"]))         # tools/collect_texts.py --write
        assert all(d["texts"].values()), (code, [t for t, x in d["texts"].items() if not x])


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
    from xmetrica.gui import style
    try:
        for theme in THEMES:
            style._theme = theme
            files = re.findall(r"url\(controls:([\w.-]+)\)", stylesheet())
            assert files and all(f.endswith("-dark.svg") == (theme == "dark") for f in files)
            for f in files:
                assert os.path.isfile(resource_path("resources", "controls", f)), f
    finally:
        style._theme = "light"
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
        data = {v.display_name() for v in ds.variables} | {"R", "Python"} | set(i18n.available().values())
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


def test_question_page_fits_and_search():
    """Step 3 needs no scrolling on a laptop; the search hides variables but never changes what is ticked."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QScrollArea
    from xmetrica.gui import make_app
    from xmetrica.gui.compare import checked
    from xmetrica.gui.main_window import MainWindow
    from xmetrica.gui.widgets import SearchList
    app = make_app()
    w = MainWindow()
    recent = w.settings.value("recent")
    try:
        w.showNormal()
        w.resize(1280, 720)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "many.csv")
            names = [f"item_{i}" for i in range(1, 31)] + ["income"]
            with open(path, "w") as f:
                f.write(",".join(names) + "\n")
                for r in range(12):
                    f.write(",".join(str((r * (i + 3)) % 7 + r / 10) for i in range(len(names))) + "\n")
            w.open_data(path)
        w.go(2)
        bar = w.stack.widget(2).findChild(QScrollArea).verticalScrollBar()
        for q, card in w.q_cards.items():
            card.click()
            for kind in list(getattr(w, f"{q}_panel").kind_buttons.values()) if q in ("compare", "relate", "predict", "scale") else [None]:
                if kind is not None:
                    kind.setChecked(True)
                for _ in range(5):
                    app.processEvents()
                assert bar.maximum() == 0, (q, kind and kind.text(), bar.maximum())
        lw = w.scale_panel.items
        box = lw.parentWidget()
        assert isinstance(box, SearchList) and not box.field.isHidden()
        lw.item(0).setCheckState(Qt.Checked)
        first = checked(lw)
        box.field.setText("INC")
        assert [lw.item(i).data(Qt.UserRole) for i in range(lw.count()) if not lw.item(i).isHidden()] == ["income"]
        assert checked(lw) == first and "1" in box.count.text()
        box.field.returnPressed.emit()
        assert set(checked(lw)) == set(first) | {"income"}
        box.field.setText("")
        assert not any(lw.item(i).isHidden() for i in range(lw.count()))
        w.modified = False
        w.new_project()
        assert w.q_detail.isHidden() and not w.q_cards["compare"].text_label.isHidden()
        w.open_data(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples", "students.sav"))
        w.go(2)
        w.q_cards["scale"].click()
        assert w.scale_panel.items.parentWidget().field.isHidden()            # seven variables: no search needed
    finally:
        w.settings.setValue("recent", recent) if recent is not None else w.settings.remove("recent")
        w.modified = False
        w.close()
        w.deleteLater()


def test_results_page_folds():
    """Findings first; the rest opens with a click, nothing is lost, exports are complete."""
    from PySide6.QtCore import QUrl
    from xmetrica import analyses, results
    from xmetrica.core import Session
    from xmetrica.gui import make_app
    from xmetrica.gui.main_window import MainWindow
    import pandas as pd
    from xmetrica.data import Dataset
    from xmetrica.validation import ATTITUDE
    from xmetrica.gui.results_page import MORE_CHARTS, MORE_TABLES, OPEN, screen_html
    from xmetrica.paths import examples_dir
    make_app()
    s = Session(engine="python")
    s.open_data(os.path.join(examples_dir(), "students.sav"))
    specs = [("descriptives", {"variables": ["age"]}), ("ttest_independent", {"outcomes": ["exam_score"], "group": ["gender"]}),
             ("anova_oneway", {"outcomes": ["exam_score"], "group": ["faculty"]}),
             ("regression_linear", {"outcome": ["exam_score"], "predictors": ["study_hours"]}),
             ("regression_logistic", {"outcome": ["gender"], "predictors": ["study_hours"]}),
             ("anova_twoway", {"outcome": ["exam_score"], "factor_a": ["faculty"], "factor_b": ["satisfaction"]}),
             ("anova_rm", {"measures": ["age", "exam_score", "study_hours"]}),
             ("mediation", {"outcome": ["exam_score"], "predictor": ["study_hours"], "mediator": ["age"], "covariates": []}),
             ("reliability", {"items": ["age", "exam_score", "study_hours"]}),
             ("factor", {"items": list(ATTITUDE)})]
    assert {a for a, _ in specs} == set(MORE_TABLES)
    for aid, roles in specs:
        if aid == "factor":                                          # these items have two factors
            students, s = s, Session(engine="python")
            s.set_data(Dataset(pd.DataFrame(ATTITUDE, dtype=float), source={}))
        item = s.add_and_run(analyses.get(aid).new_spec(roles, {"n_factors": 2} if aid == "factor" else None))
        res = item.result
        ids = {t["id"] for t in res["tables"]}
        assert MORE_TABLES[aid] < ids, (aid, ids)                              # the names are right, a main table is left
        charts = [{"id": c.id, "src": "x", "title": c.title, "width": 1, "height": 1} for c in s.charts(item)]
        assert MORE_CHARTS.get(aid, set()) <= {c["id"] for c in charts}
        closed, all_open = screen_html(res, charts), screen_html(res, charts, {"more", "methods", "findings"})
        for t in res["tables"]:
            mark = f"<p class='title'>{results.html.escape(t['title'])}</p>"
            assert mark in all_open and (mark in closed) == (t["id"] not in MORE_TABLES[aid]), (aid, t["id"])
        assert closed.index("In plain words") < closed.index("<p class='title'>")
        assert results.html.escape(res["methods"]) in all_open and results.html.escape(res["methods"]) not in closed
        assert all(results.html.escape(t["title"]) in results.render_html(res) for t in res["tables"])
    s = students
    w = MainWindow()
    old = w.settings.value(OPEN)
    try:
        w.session = s
        w.opened = set()
        w.show_item(s.plan[2])
        assert "Tukey-Kramer" in w.result_view.toPlainText() and "Total" not in w.result_view.toPlainText()
        w._result_link(QUrl("xmetrica:fold/more"))
        assert "Total" in w.result_view.toPlainText() and "more" in str(w.settings.value(OPEN))
        w._result_link(QUrl("xmetrica:fold/more"))
        s.plan[0].result, s.plan[0].error = None, "No data"
        w.go(5)
        text = w.report_view.toPlainText()
        assert "One-way ANOVA" in text and "No data" in text and "Games-Howell" not in text
        w._result_link(QUrl(f"xmetrica:item/{s.plan[3].id}"))
        assert w.shown_item is s.plan[3] and w.stack.currentIndex() == 4
    finally:
        w.settings.setValue(OPEN, old) if old is not None else w.settings.remove(OPEN)
        w.modified = False
        w.close()
        w.deleteLater()


def test_columns_of_words_and_numbers():
    from xmetrica import results
    t = results.table("t", "T", [("v", "V", "text"), ("g", "G", "text"), ("c", "C", "text"), ("n", "N", "int")],
                      [{"v": "a", "g": "Law", "c": "12", "n": 1}, {"v": "", "g": "Economics", "c": "36.7%", "n": 2}])
    assert results.text_columns(t) == [True, True, False, False]


def test_language_look_and_keyboard():
    """A new language or look: the same project in a new window. Shortcuts reach the steps, the button, the search."""
    import pandas as pd
    from PySide6.QtGui import QShortcut
    from PySide6.QtWidgets import QMessageBox
    from xmetrica import analyses
    from xmetrica.gui import make_app, preferences, style
    from xmetrica.gui.main_window import MainWindow
    app = make_app()
    w = MainWindow()
    keys = (preferences.LANGUAGE, preferences.THEME, preferences.REPORT, "recent")
    old = {k: w.settings.value(k) for k in keys}
    try:
        w.settings.remove(preferences.LANGUAGE)
        w.settings.setValue(preferences.THEME, "nonsense")
        assert preferences.saved() == ("en", "light", "en")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "many.csv")
            pd.DataFrame({f"q{i}": [(r * (i + 2)) % 5 + 1 for r in range(20)] for i in range(12)}).to_csv(path, index=False)
            w.open_data(path)
            w.session.engine_name = "python"
            item = w.session.add_and_run(analyses.get("descriptives").new_spec({"variables": ["q1"]}))
            w.show_item(item)
            w.go(4)
            w.show()
            session = w.session
            w.set_preference("language", "bs")
            w = app._xmetrica_window
            assert w.session is session and w.shown_item is item and w.stack.currentIndex() == 4 and w.modified
            assert w.steps.item(0).text() == "1  Podaci" and "Deskriptivna" in w.plan_list.item(0).text()
            assert [a.text() for a in w.menuBar().actions()][0] == "&Datoteka"
            assert "In plain words" in w.result_view.toPlainText()           # results have their own language
            box = QMessageBox(QMessageBox.Question, "x", "x", QMessageBox.Yes | QMessageBox.No)
            assert {b.text().replace("&", "") for b in box.buttons()} == {"Da", "Ne"}
            box.deleteLater()
            w.set_preference("theme", "dark")
            w = app._xmetrica_window
            assert style.theme() == "dark" and w.session is session and w.steps.item(0).text() == "1  Podaci"
            chart = session.charts(item)[0]
            assert 'fill="white"' in chart.svg and 'fill="white"' not in w._screen_svg(chart)
            # ---- keyboard
            assert {s.key().toString() for s in w.findChildren(QShortcut)} >= {"Ctrl+1", "Ctrl+6", "Ctrl+Return", "Ctrl+F"}
            w._to_step(2)
            assert w.stack.currentIndex() == 2
            w.q_cards["scale"].click()
            app.processEvents()
            w._to_search()
            assert w.scale_panel.items.parentWidget().field.hasFocus() or not app.focusWindow()
            w._to_step(1)
            app.processEvents()
            w._main_button()
            assert w.stack.currentIndex() == 2
    finally:
        for k, v in old.items():
            w.settings.setValue(k, v) if v is not None else w.settings.remove(k)
        preferences.apply(app, "en", "light")
        w.modified = False
        w.close()
        w.deleteLater()
        app._xmetrica_window = None


def test_messages_in_the_language_of_the_program_but_scripts_in_english():
    from xmetrica import transform as T
    from xmetrica.data import read_data
    from xmetrica.paths import examples_dir
    ds = read_data(os.path.join(examples_dir(), "students.sav"))
    step = {"type": "compute", "target": "x", "expression": "age * 2"}
    try:
        i18n.set_language("bs")
        assert T.describe(step) == "Izra\u010dunaj x = age * 2"
        try:
            T.apply_step({"type": "recode", "source": "age", "target": "y", "rules": []}, ds)
        except T.TransformError as e:
            assert "pravilo" in str(e)
        else:
            raise AssertionError("no rule is an error")
        for script in (T.script_r([step]), T.script_python([step])):
            assert "Compute x" in "\n".join(script if isinstance(script, list) else [script])
    finally:
        i18n.set_language("en")


def test_messages_of_analyses_and_engines_are_translated():
    """What the user reads when an analysis cannot run: no English in the Bosnian windows, from both engines."""
    import pandas as pd
    from xmetrica import analyses, engines
    from xmetrica.core import Session
    from xmetrica.data import read_data
    from xmetrica.engines.messages import MESSAGES, WITH_REASON
    from xmetrica.paths import examples_dir
    s = Session()
    s.dataset = ds = read_data(os.path.join(examples_dir(), "students.sav"))

    def why(analysis, roles, options=None):
        a = analyses.get(analysis)
        return "\n".join(a.validate(a.new_spec(roles, options), ds))

    cases = [("descriptives", {"variables": []}, {}, "izaberite najmanje 1 varijablu"),
             ("descriptives", {"variables": ["no"]}, {"percentile_method": "x"}, "ne postoji u podacima"),
             ("ttest_independent", {"outcomes": ["age"], "group": ["faculty"]}, {}, "izaberite dvije grupe"),
             ("ttest_independent", {"outcomes": ["age"], "group": ["gender"]}, {"groups": [1, 9]}, "Grupa 9 ne postoji"),
             ("ttest_paired", {"first": ["age"], "second": ["age"]}, {}, "razli\u010dite varijable"),
             ("ttest_one", {"variables": ["age"]}, {"test_value": "x", "ci_level": 2}, "mora biti broj"),
             ("anova_oneway", {"outcomes": ["age"], "group": ["faculty"]}, {"groups": [1]}, "najmanje dvije grupe"),
             ("crosstab", {"rows": ["gender"], "columns": ["gender"]}, {}, "i u redovima"),
             ("correlation", {"variables": ["age", "age"]}, {"methods": []}, "samo jednom"),
             ("regression_linear", {"outcome": ["faculty"], "predictors": ["faculty"]}, {}, "logisti\u010dku regresiju"),
             ("regression_logistic", {"outcome": ["age"], "predictors": ["gender"]}, {}, "dvije kategorije"),
             ("reliability", {"items": ["age"]}, {}, "izaberite najmanje 2 varijable"),
             ("factor", {"items": ["age", "study_hours", "exam_score"]}, {"n_factors": 5, "cutoff": 3}, "faktor")]
    english = re.compile(r"\b(the|is|has|must|choose|not|variable|needs|only|cases?|at least)\b", re.I)
    frame = pd.DataFrame({"y": [1.0, 2, 3, 4, 5, 7], "a": [1.0, 2, 3, 4, 5, 6], "b": [2.0, 4, 6, 8, 10, 12]})
    roles, options = {"outcome": ["y"], "blocks": [["a", "b"]]}, {"ci_level": 0.95}
    try:
        i18n.set_language("bs")
        for analysis, r, o, words in cases:
            text = why(analysis, r, o)
            assert words in text and not english.search(text), (analysis, text)
        for name, engine in engines.ENGINES.items():
            if not engine.available()[0]:
                continue
            for data, words, start in ((frame, "kolinearni", "collinear"), (frame[:3], "N = 3", "only 3 complete")):
                try:
                    engine.run("regression_linear", data, options, roles)
                except engines.EngineError as e:
                    assert words in str(e) and start in e.english, (name, str(e))
                else:
                    raise AssertionError(name)
        # every sentence is recognised with its values; an error of R itself stays as it is
        for t in WITH_REASON + MESSAGES:
            values = {v: "7" for v in re.findall(r"\{(\w+)\}", t)}
            said = engines.explain(t.format(**values))
            assert said == i18n.tr(t, **values) and (said != t.format(**values) or t == "R: {message}"), t
        assert engines.explain("R: object 'x' not found") == "R: object 'x' not found"
    finally:
        i18n.set_language("en")


def test_long_messages_of_step_4_stay_in_the_window():
    """Found in the check on Windows: the reason why an analysis cannot run went out of the window on the right."""
    _offscreen()
    from PySide6.QtWidgets import QApplication, QLabel
    from xmetrica import analyses
    from xmetrica.gui import make_app
    from xmetrica.gui.main_window import MainWindow
    from xmetrica.paths import examples_dir
    make_app()
    w = MainWindow()
    try:
        w.resize(1100, 700)
        w.show()
        w.session.open_data(os.path.join(examples_dir(), "students.sav"))
        w._data_loaded()
        spec = analyses.get("regression_linear").new_spec({"outcome": ["exam_score"], "predictors": ["id"]})
        w.current_specs = lambda: [spec]
        w.go(3)
        QApplication.processEvents()
        lab = next(x for x in w.findChildren(QLabel) if "120 categories" in x.text() and x.isVisible())
        assert lab.wordWrap() and lab.width() < w.width(), lab.width()
        assert lab.height() > 1.5 * lab.fontMetrics().height()
    finally:
        w.modified = False
        w.close()
        w.deleteLater()


def test_results_page_without_results():
    from PySide6.QtWidgets import QApplication
    from xmetrica import analyses
    from xmetrica.gui import make_app
    from xmetrica.gui.main_window import MainWindow
    from xmetrica.paths import examples_dir
    make_app()
    w = MainWindow()
    try:
        assert "no results yet" in w.result_view.toPlainText()
        w.steps.setCurrentRow(4)                        # no data: the first step stays marked
        for _ in range(3):
            QApplication.processEvents()
        assert w.steps.currentRow() == 0 and w.stack.currentIndex() == 0
        w.session.engine_name = "python"
        w.session.open_data(os.path.join(examples_dir(), "students.sav"))
        a, b = [w.session.add_and_run(analyses.get("descriptives").new_spec({"variables": [v]})) for v in ("age", "exam_score")]
        w.show_item(b)
        w._refresh_plan()
        w.remove_selected()                             # the shown one goes: the page shows the other one
        assert w.shown_item is a and w.plan_list.count() == 1
        w.plan_list.setCurrentRow(0)
        w.remove_selected()
        assert w.shown_item is None and "no results yet" in w.result_view.toPlainText()
    finally:
        w.modified = False
        w.close()
        w.deleteLater()


def test_every_page_fits_on_a_small_screen():
    """A window of 1093 x 580 (1366 x 768 at 125 %) with long labels: nothing is cut off at the right."""
    from PySide6.QtWidgets import QScrollArea
    from xmetrica.gui import make_app
    from xmetrica.gui.main_window import MainWindow
    from xmetrica.paths import examples_dir
    app = make_app()
    fm = app.fontMetrics()
    if fm.horizontalAdvance("iiii") == fm.horizontalAdvance("WWWW"):
        return                                          # no fonts (Windows without a screen): every letter is a wide box
    try:
        for language in ("en", "bs"):
            i18n.set_language(language)
            w = MainWindow()
            w.show()
            w.showNormal()
            w.open_data(os.path.join(examples_dir(), "students.sav"))
            for v in w.session.dataset.variables:
                v.label = "A question of a questionnaire with a very long wording " * 3
            w._data_loaded()
            w.resize(1093, 580)
            w.go(2)
            for name, card in w.q_cards.items():
                card.click()
                panel = getattr(w, name + "_panel", None)
                for kind, b in list(getattr(panel, "kind_buttons", {}).items()) or [("", None)]:
                    if b is not None:
                        b.setChecked(True)
                    for _ in range(5):
                        app.processEvents()
                    assert w.width() <= 1093, (language, name, kind, w.width())
                    for a in w.findChildren(QScrollArea):
                        if a.isVisible():
                            over = a.horizontalScrollBar().maximum()
                            assert over == 0, (language, name, kind, over, app.font().family())
            w.modified = False
            w.close()
            w.deleteLater()
    finally:
        i18n.set_language("en")
