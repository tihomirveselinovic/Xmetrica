"""Tests for the Word (.docx) and Excel (.xlsx) reports.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

from test_core import EX  # noqa: E402
from xmetrica.core import Session  # noqa: E402

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _session():
    s = Session.load(os.path.join(EX, "students_analysis.xmetrica"))
    s.title = "Students & <results>"
    return s


def test_docx_report():
    s = _session()
    n_tables = sum(1 for i in s.plan if i.result for t in i.result["tables"] if t["rows"])
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "r.docx")
        fake_png = b"\x89PNG\r\n\x1a\n" + b"0" * 100
        out = s.report_docx(path, png=lambda c: fake_png)
        assert out["tables"] == n_tables and out["figures"] >= 10
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            for part in ("[Content_Types].xml", "_rels/.rels", "word/document.xml", "word/styles.xml",
                         "word/_rels/document.xml.rels", "docProps/core.xml"):
                assert part in names
                ET.fromstring(z.read(part))                     # well-formed XML
            doc = ET.fromstring(z.read("word/document.xml"))
            rels = ET.fromstring(z.read("word/_rels/document.xml.rels"))
            assert sum(1 for n in names if n.startswith("word/media/")) == out["figures"]
            assert len(rels) == out["figures"] + 1
        text = "".join(t.text or "" for t in doc.iter(W + "t"))
        assert "Students & <results>" in text and f"Table {n_tables}" in text and "Figure 1" in text
        assert "Statistical Analysis" in text and "Welch" in text and "Note. " in text
        assert len(list(doc.iter(W + "tbl"))) == n_tables
        # without a renderer: no figures
        out = s.report_docx(path)
        assert out["figures"] == 0


def test_xlsx_report():
    from openpyxl import load_workbook
    s = _session()
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "r.xlsx")
        out = s.report_xlsx(path)
        wb = load_workbook(path)
        assert len(wb.sheetnames) == out["sheets"] == sum(1 for i in s.plan if i.result)
        assert len(set(n.lower() for n in wb.sheetnames)) == len(wb.sheetnames) and all(len(n) <= 31 for n in wb.sheetnames)
        ws = wb[wb.sheetnames[0]]
        numbers = [c for row in ws.iter_rows() for c in row if isinstance(c.value, float)]
        assert numbers and all(c.number_format != "General" for c in numbers)
        ps = [c for row in ws.iter_rows() for c in row if c.number_format.startswith("[<0.001]")]
        anova = wb[[n for n in wb.sheetnames if n.startswith("One-way ANOVA")][0]]
        ps = [c for row in anova.iter_rows() for c in row if c.number_format.startswith("[<0.001]")]
        assert ps and all(isinstance(c.value, float) and 0 <= c.value <= 1 for c in ps)
        values = [c.value for row in ws.iter_rows() for c in row if isinstance(c.value, str)]
        assert any(v.startswith("Table 1") for v in values) and any(v.startswith("Data: students.sav") for v in values)


def test_results_name_their_data():
    """Found in the test on Windows: a result of one file was reported as computed from the file opened later."""
    import tempfile
    from xmetrica import analyses
    from xmetrica.core import Session
    with tempfile.TemporaryDirectory() as tmp:
        a, b = os.path.join(tmp, "first.csv"), os.path.join(tmp, "second.csv")
        x = list(range(1, 31))
        with open(a, "w") as f:
            f.write("x,y\n" + "".join(f"{v}.5,{(v * 7) % 11}.25\n" for v in x))
        with open(b, "w") as f:
            f.write("x,y\n" + "".join(f"{(v * 3) % 17}.5,{v}.25\n" for v in x + [31, 32]))
        s = Session(engine="python")
        s.open_data(a)
        spec = analyses.get("descriptives").new_spec({"variables": ["x", "y"]})
        one = s.add_and_run(spec)
        assert s.data_text() == "Data: first.csv; 30 cases." and s.is_current(one) and s.charts(one)
        # an unrelated transformation leaves the result current, a change of its variables does not
        s.add_step({"type": "compute", "target": "z", "expression": "x + y"})
        assert s.is_current(one)
        s.add_step({"type": "filter", "expression": "x > 10"})
        assert not s.is_current(one) and "30 cases" in s.data_text()
        s.remove_step(1)
        assert s.is_current(one)
        s.open_data(b)
        two = s.add_and_run(spec)
        assert not s.is_current(one) and not s.charts(one) and s.charts(two)
        assert "first.csv, 30 cases; second.csv, 32 cases" in s.data_text(), s.data_text()
        try:
            s.script(one)
        except analyses.SpecError as e:
            assert "first.csv, 30 cases" in str(e)
        else:
            raise AssertionError("a script of a result from other data")
        assert s.script(two)
        doc = os.path.join(tmp, "r.docx")
        s.report_docx(doc, png=lambda c: b"\x89PNG\r\n\x1a\n" + b"0" * 100)
        import zipfile
        xml = zipfile.ZipFile(doc).read("word/document.xml").decode("utf-8")
        assert "Data: first.csv, 30 cases." in xml and "Data: second.csv, 32 cases." in xml
        assert xml.count("its figures are left out") == 1 and "<w:drawing>" in xml
        book = os.path.join(tmp, "r.xlsx")
        s.report_xlsx(book)
        from openpyxl import load_workbook
        assert [ws["A3"].value for ws in load_workbook(book)] == ["Data: first.csv, 30 cases.", "Data: second.csv, 32 cases."]
        assert "first.csv, 30 cases" in s.report_html() and "Data: first.csv" in s.report_text()
        # kept in the project; a result of version 1.0 (without the record) is taken as current
        pr = os.path.join(tmp, "p.xmetrica")
        s.save(pr)
        t = Session.load(pr)
        assert [t.is_current(i) for i in t.plan] == [False, True]
        del t.plan[1].result["data"]
        assert t.is_current(t.plan[1])


def test_citation():
    """The program, CITATION.cff and the README give the same version, year and address."""
    import re
    from xmetrica import __version__, citation
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not re.search("dev|rc", __version__):
        cff = open(os.path.join(root, "CITATION.cff"), encoding="utf-8").read()
        assert f'version: "{__version__}"' in cff and f'date-released: "{citation.YEAR}-' in cff
        assert f"(Version {__version__})" in open(os.path.join(root, "README.md"), encoding="utf-8").read()
        assert citation.URL in cff and citation.DOI in cff
    assert citation.apa().startswith("Veselinović, T. (") and citation.bibtex().count("{") == citation.bibtex().count("}")
    if not os.environ.get("DISPLAY") and sys.platform.startswith("linux"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    from xmetrica.gui import make_app
    from xmetrica.gui.help import CitationDialog
    make_app()
    d = CitationDialog()
    d.texts["apa"][1].click()
    assert d.texts["apa"][1].text() == "Copied"
    if QGuiApplication.platformName() == "offscreen":        # leave the clipboard of a real computer alone
        assert QGuiApplication.clipboard().text() == citation.apa()
        assert "italic" in QGuiApplication.clipboard().mimeData().html()
