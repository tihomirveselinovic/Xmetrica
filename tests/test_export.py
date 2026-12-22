"""Tests for the Word (.docx) and Excel (.xlsx) reports.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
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
