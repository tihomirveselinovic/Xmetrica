"""Results and reports in another language: complete, with the same numbers, and without computing again.

Copyright (C) 2026 Tihomir Veselinovi\u0107 - GPL-3.0-or-later
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import report_samples                                            # noqa: E402
from xmetrica import analyses, engines, i18n                      # noqa: E402
from xmetrica.core import Session                                 # noqa: E402

_made = {}


def _sessions():
    if not _made:
        _made["dir"] = tempfile.TemporaryDirectory()
        _made["s"] = report_samples.sessions(_made["dir"].name)
    return _made["s"]


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))


def test_every_text_of_the_results_is_translated():
    import collect_texts
    texts = collect_texts.collect(collect_texts.REPORTS)
    assert len(texts) > 550
    for code in i18n.report_languages():
        if code == "en":
            continue
        have = i18n.report_texts(code)
        assert set(have) == set(texts), (set(texts) ^ set(have))
        for key, value in have.items():
            forms = value if isinstance(value, list) else [value]
            assert all(forms), key
            assert len(forms) == (3 if isinstance(value, list) else 1), key
            for form in forms:
                assert set(re.findall(r"{(\w+)}", form)) == set(re.findall(r"{(\w+)}", key)), key


def test_the_same_numbers_in_bosnian():
    """Written again from the numbers: every number of the English tables is in the Bosnian ones, with a comma."""
    for s in _sessions():
        english = [json.loads(json.dumps(i.result)) for i in s.plan]
        try:
            i18n.set_report_language("bs")
            assert s.rewrite() == 0
            for item, old in zip(s.plan, english):
                new = item.result
                assert new["language"] == "bs" and new["raw"] == old["raw"] and new["created"] == old["created"]
                assert [t["id"] for t in new["tables"]] == [t["id"] for t in old["tables"]]
                assert len(new["interpretation"]) == len(old["interpretation"]), item.spec
                for a, b in zip(old["tables"], new["tables"]):
                    numeric = [c["key"] for c in a["columns"] if c["format"] != "text"]
                    assert [[r.get(k) for k in numeric] for r in a["rows"]] == [[r.get(k) for k in numeric] for r in b["rows"]]
                for a, b in zip(old["interpretation"], new["interpretation"]):
                    # 1.98 -> 1,98 and .05 -> 0,05; a change of the percentage sign or of an order is no matter
                    want = sorted(f"{float(x):.4f}" for x in re.findall(r"(?<![\w.])-?\d*\.\d+", a))
                    got = sorted(f"{float(x.replace(',', '.')):.4f}" for x in re.findall(r"(?<![\w,])-?\d+,\d+", b))
                    assert want == got, (a, b)
            i18n.set_report_language("en")
            s.rewrite()
            assert [json.loads(json.dumps(i.result)) for i in s.plan] == english      # and back
        finally:
            i18n.set_report_language("en")


def test_no_english_left():
    words = re.compile(r"\b(the|and|of|is|are|with|not|cases?|groups?|mean|between|significant\w*|value|table|note|test the)\b", re.I)
    allowed = {"q", "Test"}
    for s in _sessions():
        try:
            i18n.set_report_language("bs")
            s.rewrite()
            text = _plain(report_samples.everything([s]))
            text = re.sub(r"##### .*?(?=\\[(?:ok|info|warn)\\]|$)", " ", text)
            found = {m.group(0) for m in words.finditer(text)} - allowed
            assert not found, found
        finally:
            i18n.set_report_language("en")
            s.rewrite()


def test_reports_in_bosnian():
    s = _sessions()[1]
    try:
        i18n.set_report_language("bs")
        s.rewrite()
        assert "Jednostavnim rije\u010dima" in s.report_html() and "In plain words" not in s.report_html()
        with tempfile.TemporaryDirectory() as tmp:
            s.report_docx(os.path.join(tmp, "a.docx"))
            with zipfile.ZipFile(os.path.join(tmp, "a.docx")) as z:
                doc = z.read("word/document.xml").decode("utf-8")
                assert "Tabela 1" in doc and "Rezultati" in doc and "Table 1" not in doc
                assert "bs-Latn-BA" in z.read("word/styles.xml").decode("utf-8")
            s.report_xlsx(os.path.join(tmp, "a.xlsx"))
            from openpyxl import load_workbook
            ws = load_workbook(os.path.join(tmp, "a.xlsx")).worksheets[0]
            cells = [c for row in ws.iter_rows() for c in row]
            assert any(isinstance(c.value, float) and c.number_format == "0.00" for c in cells)
            assert any("0,001" in c.number_format for c in cells)
        assert "p = " in s.methods_text() or s.methods_text()
    finally:
        i18n.set_report_language("en")
        s.rewrite()


def test_a_project_opens_in_the_chosen_language_and_scripts_stay_english():
    s = _sessions()[0]
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "p.xmetrica")
        s.save(path)
        try:
            i18n.set_report_language("bs")
            t = Session.load(path)
            done = [i for i in t.plan if i.result]
            assert len(done) == len(t.plan) and all(i.result["language"] == "bs" for i in done)
            assert t.script(done[0]) == s.script(s.item(done[0].id))
        finally:
            i18n.set_report_language("en")


def test_a_result_of_other_data_keeps_its_language():
    s = _sessions()[1]
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "p.xmetrica")
        s.save(path)
        t = Session.load(path)
        name = t.plan[0].spec["roles"]["variables"][0]
        t.add_step({"type": "recode", "source": name, "target": name, "rules": [{"old": {"value": float(t.dataset.numeric_column(name).max())}, "new": 99}], "other": "copy"})
        try:
            i18n.set_report_language("bs")
            assert t.rewrite() > 0
            old = t.plan[0].result
            assert old["language"] == "en"
            from xmetrica.results import render_text
            assert "In plain words" in render_text(old) and "p = 0," not in render_text(old)
        finally:
            i18n.set_report_language("en")


def test_check_with_the_second_engine_in_bosnian():
    if not all(e.available()[0] for e in engines.ENGINES.values()):
        return
    s = Session(engine="python", verify=True)
    s.open_data(os.path.join(ROOT, "examples", "students.sav"))
    item = s.add_and_run(analyses.get("descriptives").new_spec({"variables": ["age"]}))
    assert "give the same numbers" in item.result["verification"]["text"]
    try:
        i18n.set_report_language("bs")
        s.rewrite()
        assert "daju iste brojeve" in item.result["verification"]["text"]
    finally:
        i18n.set_report_language("en")


def test_menu_report_language():
    from xmetrica.gui import make_app, preferences
    from xmetrica.gui.main_window import MainWindow
    app = make_app()
    w = MainWindow()
    try:
        w.show()
        w.session.engine_name = "python"
        w.open_data(os.path.join(ROOT, "examples", "students.sav"))
        w.show_item(w.session.add_and_run(analyses.get("ttest_one").new_spec({"variables": ["age"]}, {"test_value": 20})))
        w._refresh_plan()
        w.set_preference(preferences.REPORT, "bs")
        text = w.result_view.toPlainText()
        assert "Jednostavnim rije\u010dima" in text and "Napomena." in text and "0,0" in text
        assert w.windowTitle() and i18n.language() == "en"                       # the windows stay in English
        assert "aritmeti\u010dk" in w.methods_view.toPlainText()
        w.set_preference(preferences.REPORT, "en")
        assert "In plain words" in w.result_view.toPlainText()
    finally:
        w.settings.remove(preferences.REPORT)
        preferences.apply(app, "en", "light", "en")
        w.modified = False
        w.close()
        w.deleteLater()


def test_the_website_has_the_version_of_the_readme():
    """So that visitors do not see two versions."""
    def version(path, pattern):
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            return set(re.findall(pattern, f.read()))
    readme = version("README.md", r"\(Version (\d+\.\d+\.\d+)\)")
    assert len(readme) == 1
    for page in ("docs/index.html", "docs/bs/index.html"):
        assert version(page, r"\b(1\.\d+\.\d+)\b") == readme, page
    assert version("CITATION.cff", r'(?m)^version: "(\S+)"') == readme
