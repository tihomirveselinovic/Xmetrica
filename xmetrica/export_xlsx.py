"""The report as an Excel workbook: one sheet per analysis, the tables one below the other, numbers
stored as numbers (with their number format), so they can be used in further calculations.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import math
import re

from .i18n import comma_decimals, report_in, rt
from .results import data_line, text_columns

NUMBER_FORMATS = {"int": "0", "df": "0.##", "f1": "0.0", "f2": "0.00", "f3": "0.000", "f4": "0.0000",
                  "p": '[<0.001]"<.001";.000', "r": ".00;-.00;.00"}
# with a decimal comma the zero is written; Excel itself shows a comma or a point, as the computer is set
WITH_ZERO = {"p": '[<0.001]"< 0,001";0.000', "r": "0.00"}


def _sheet_name(title: str, used: set) -> str:
    base = re.sub(r"[\[\]\*\?/\\:]", " ", title).strip()[:28] or rt("Analysis")
    name, k = base, 2
    while name.lower() in used:
        name = f"{base[:25]} ({k})"
        k += 1
    used.add(name.lower())
    return name


def build_xlsx(path: str, title: str, results: list[dict], data_text: str = "") -> dict:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    wb.remove(wb.active)
    thin = Side(style="thin", color="000000")
    used: set = set()
    formats = {**NUMBER_FORMATS, **WITH_ZERO} if comma_decimals() else NUMBER_FORMATS
    n_tables = 0
    for res in results:
        with report_in(res.get("language")):
            ws = wb.create_sheet(_sheet_name(res["title"], used))
            ws.sheet_view.showGridLines = False
            r = 1
            ws.cell(r, 1, res["title"]).font = Font(bold=True, size=13)
            r += 1
            eng = res.get("engine", {})
            if eng:
                ws.cell(r, 1, rt("Computed with {engine}", engine=eng.get("label", eng.get("name", "")))).font = Font(italic=True, color="666666")
                r += 1
            own = rt("Data: {data}.", data=data_line(res["data"])) if res.get("data") else data_text
            if own:
                ws.cell(r, 1, own).font = Font(italic=True, color="666666")
                r += 1
            widths: dict[int, int] = {}
            for tab in res["tables"]:
                if not tab["rows"]:
                    continue
                n_tables += 1
                r += 1
                ws.cell(r, 1, rt("Table {n}", n=n_tables)).font = Font(bold=True)
                r += 1
                ws.cell(r, 1, tab["title"]).font = Font(italic=True)
                r += 1
                words = text_columns(tab)
                for j, col in enumerate(tab["columns"], 1):
                    c = ws.cell(r, j, col["label"])
                    c.font = Font(bold=True)
                    c.border = Border(top=thin, bottom=thin)
                    c.alignment = Alignment(horizontal="left" if words[j - 1] else "center")
                    widths[j] = max(widths.get(j, 0), len(str(col["label"])))
                r += 1
                for i, row in enumerate(tab["rows"]):
                    last = i == len(tab["rows"]) - 1
                    for j, col in enumerate(tab["columns"], 1):
                        v = row.get(col["key"])
                        fmt = col["format"]
                        cell = ws.cell(r, j)
                        if v is None or (isinstance(v, float) and math.isnan(v)):
                            cell.value = None
                        elif fmt == "text" or isinstance(v, str):
                            cell.value = str(v)
                        else:
                            cell.value = float(v) if not isinstance(v, bool) else int(v)
                            cell.number_format = formats.get(fmt, "General")
                            cell.alignment = Alignment(horizontal="center")
                        if last:
                            cell.border = Border(bottom=thin)
                        shown = len(str(cell.value)) if fmt == "text" or isinstance(v, str) else 8
                        widths[j] = max(widths.get(j, 0), min(shown, 60))
                    r += 1
                for note in tab.get("footnotes", []):
                    ws.cell(r, 1, f"{rt('Note.')} {note}").font = Font(size=9, italic=False, color="444444")
                    r += 1
            extra = [(rt("In plain words"), res.get("interpretation", [])), (rt("Methods text"), [res["methods"]] if res.get("methods") else []),
                     (rt("Warnings"), res.get("warnings", [])), (rt("Notes"), res.get("notes", []))]
            ver = res.get("verification")
            if ver:
                extra.append((rt("Check with a second engine"), [ver["text"]]))
            for head, lines in extra:
                if not lines:
                    continue
                r += 1
                ws.cell(r, 1, head).font = Font(bold=True)
                r += 1
                for s in lines:
                    ws.cell(r, 1, s)
                    r += 1
            for j, w in widths.items():
                ws.column_dimensions[get_column_letter(j)].width = max(9, min(w + 2, 62))
    if not wb.sheetnames:
        wb.create_sheet(rt("Results"))
    wb.properties.title = title or rt("Results")
    tmp = path + ".tmp.xlsx"
    wb.save(tmp)
    import os
    os.replace(tmp, path)
    return {"sheets": len(wb.sheetnames), "tables": n_tables}
