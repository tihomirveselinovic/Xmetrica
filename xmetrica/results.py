"""The result format (independent of engine and of how it is shown) and its renderers.

A result is plain JSON-able data:
    {"schema": "xmetrica.result/1", "analysis": ..., "title": ..., "engine": {...},
     "tables": [{"id", "title", "columns": [{"key", "label", "format"}], "rows": [...], "footnotes": []}],
     "interpretation": [...], "methods": "...", "notes": [...], "warnings": [...], "raw": {...}}

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import html
import math
import re
from datetime import datetime, timezone

from .i18n import comma_decimals, legend, number, report_in, report_language, rnt, rt

SCHEMA = "xmetrica.result/1"
_NUMBER = re.compile(r"^[<>=\s]*[-+]?[\d.,]+\s*%?$")


def new_result(analysis: str, title: str, engine: dict, raw: dict) -> dict:
    return {"schema": SCHEMA, "analysis": analysis, "title": title, "engine": engine, "language": report_language(),
            "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tables": [], "interpretation": [], "methods": "", "notes": [], "warnings": [], "raw": raw}


def table(tid: str, title: str, columns: list[tuple[str, str, str]], rows: list[dict],
          footnotes: list[str] | None = None) -> dict:
    """columns: (key, label, format); format: text | int | df | f1 | f2 | f3 | f4 | p | r"""
    footnotes = list(footnotes or [])
    explained = legend([lab for _k, lab, _f in columns], " ".join(footnotes))
    if explained:                                   # one note, as APA has it
        footnotes[-1:] = [f"{footnotes[-1]} {explained}." if footnotes else f"{explained}."]
    return {"id": tid, "title": title,
            "columns": [{"key": k, "label": lab, "format": fmt} for k, lab, fmt in columns],
            "rows": rows, "footnotes": footnotes}


def data_line(d: dict | None) -> str:
    """'survey.csv, 120 cases' for result["data"] (which data a result was computed from)."""
    if not d:
        return ""
    if d.get("filters"):
        return rt("{file}, {n} of {total} cases", file=d["file"], n=d["n_cases"], total=d["n_total"])
    return f"{d['file']}, " + rnt("{n} case", "{n} cases", d["n_cases"])


# ---------------------------------------------------------------- formatting
def fmt_value(v, fmt: str) -> str:
    """A number as the language of the results writes it. With a decimal comma the zero before it is always
    written (p = 0,032); with a point p values and correlations have none (APA)."""
    if v is not None and fmt == "p" and comma_decimals():
        if isinstance(v, float) and math.isnan(v):
            return ""
        return number("< 0.001" if v < 0.001 else f"{v:.3f}")
    if fmt == "r" and comma_decimals():
        fmt = "f2"
    return _fmt(v, fmt) if fmt == "text" else number(_fmt(v, fmt))


def _fmt(v, fmt: str) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    if fmt == "text":
        return str(v)
    if fmt == "int":
        return f"{int(round(v)):d}"
    if fmt == "df":   # whole numbers without decimals (Student), others with two (Welch)
        return f"{int(round(v))}" if abs(v - round(v)) < 1e-9 else f"{v:.2f}"
    if fmt == "p":
        return "< .001" if v < 0.001 else f"{v:.3f}".replace("0.", ".", 1)
    if fmt == "r":    # values bounded by 1 (correlations): two decimals, no leading zero (APA)
        s = f"{v:.2f}"
        s = s.lstrip("-") if float(s) == 0 else s
        return s.replace("0.", ".", 1) if s.lstrip("-").startswith("0.") else s
    if fmt.startswith("f"):
        digits = int(fmt[1:])
        s = f"{v:.{digits}f}"
        return s.lstrip("-") if float(s) == 0 else s
    return str(v)


def _cells(tab: dict) -> tuple[list[str], list[list[str]]]:
    head = [c["label"] for c in tab["columns"]]
    body = [[fmt_value(r.get(c["key"]), c["format"]) for c in tab["columns"]] for r in tab["rows"]]
    return head, body


# ---------------------------------------------------------------- text
def render_text(result: dict) -> str:
    with report_in(result.get("language")):
        return _text(result)


def _text(result: dict) -> str:
    out = [result["title"], "=" * len(result["title"])]
    eng = result.get("engine", {})
    if eng:
        out.append(rt("Engine: {engine}", engine=eng.get("label", eng.get("name", ""))))
    if result.get("data"):
        out.append(rt("Data: {data}", data=data_line(result["data"])))
    out.append("")
    for tab in result["tables"]:
        head, body = _cells(tab)
        widths = [max(len(h), *(len(r[i]) for r in body)) if body else len(h) for i, h in enumerate(head)]
        line = "  ".join(h.ljust(w) if i == 0 else h.rjust(w) for i, (h, w) in enumerate(zip(head, widths)))
        out += [tab["title"], "-" * len(line), line, "-" * len(line)]
        for r in body:
            out.append("  ".join(c.ljust(w) if i == 0 else c.rjust(w) for i, (c, w) in enumerate(zip(r, widths))))
        out.append("-" * len(line))
        out += [f"{rt('Note.')} {f}" for f in tab.get("footnotes", [])]
        out.append("")
    for w in result.get("warnings", []):
        out.append(rt("Warning: {what}", what=w))
    for n in result.get("notes", []):
        out.append(rt("Note: {what}", what=n))
    if result.get("verification"):
        out += [result["verification"]["text"], ""]
    if result.get("interpretation"):
        out += [rt("In plain words") + ":"] + [f"  - {s}" for s in result["interpretation"]] + [""]
    if result.get("methods"):
        out += [rt("Methods text") + ":", "  " + result["methods"], ""]
    return "\n".join(out).rstrip() + "\n"


# ---------------------------------------------------------------- HTML (screen)
CSS = """
body { font-family: 'Segoe UI', Arial, sans-serif; font-size: 10pt; color: #1f1f1f; }
h2 { font-size: 13pt; font-weight: 600; margin: 4px 0 2px 0; }
.engine { color: #6b6b6b; font-size: 9pt; margin-bottom: 10px; }
table.apa { border-collapse: collapse; margin: 6px 0 2px 0; }
table.apa caption { text-align: left; font-style: italic; padding-bottom: 4px; }
table.apa th { border-top: 1px solid #333; border-bottom: 1px solid #333; padding: 3px 10px;
               font-weight: 600; text-align: right; white-space: nowrap; }
table.apa th.first, table.apa td.first { text-align: left; }
table.apa td { padding: 2px 10px; text-align: right; white-space: nowrap; }
table.apa tr.last td { border-bottom: 1px solid #333; }
.note { font-size: 9pt; color: #444; margin: 2px 0 10px 0; }
.warn { color: #9a5b00; }
.ok { color: #1d7a46; }
.box { background: #f2f5fa; border-left: 3px solid #4a7bd0; padding: 6px 10px; margin: 10px 0; }
.methods { background: #f6f6f4; padding: 6px 10px; margin: 8px 0; }
"""


def text_columns(tab: dict) -> list[bool]:
    """Which columns hold words: they are aligned left, numbers right. The first column always is."""
    _head, body = _cells(tab)

    def words(i, c):
        cells = [r[i] for r in body if r[i]]
        return c["format"] == "text" and bool(cells) and not all(_NUMBER.match(x) for x in cells)
    return [i == 0 or words(i, c) for i, c in enumerate(tab["columns"])]


def engine_html(result: dict) -> str:
    eng = result.get("engine", {})
    if not eng:
        return ""
    text = rt("Computed with {engine}", engine=eng.get("label", eng.get("name", "")))
    if result.get("data"):
        text += ". " + rt("Data: {data}", data=data_line(result["data"]))
    return f"<div class='engine'>{html.escape(text)}</div>"


def table_html(tab: dict, title_above: bool = False) -> str:
    """title_above: the title as a paragraph, because Qt gives captions no space above."""
    e = html.escape
    head, body = _cells(tab)
    cls = ["first" if t else "" for t in text_columns(tab)]
    rows = ["<tr>" + "".join(f"<th class='{c}'>{e(h)}</th>" for c, h in zip(cls, head)) + "</tr>"]
    for j, r in enumerate(body):
        last = " class='last'" if j == len(body) - 1 else ""
        rows.append(f"<tr{last}>" + "".join(f"<td class='{c}'>{e(x)}</td>" for c, x in zip(cls, r)) + "</tr>")
    start = (f"<p class='title'>{e(tab['title'])}</p><table class='apa' cellspacing='0'>" if title_above else
             f"<table class='apa' cellspacing='0'><caption>{e(tab['title'])}</caption>")
    return (start + "".join(rows) + "</table>"
            + "".join(f"<div class='note'><i>{e(rt('Note.'))}</i> {e(f)}</div>" for f in tab.get("footnotes", [])))


def chart_html(c: dict, save_text: str = "") -> str:
    e = html.escape
    link = f" <a href='{e(c['save'])}'>{e(save_text)}</a>" if c.get("save") else ""
    return (f"<p class='chart'><img src='{e(c['src'])}' width='{c['width']}' height='{c['height']}' "
            f"alt='{e(c['title'])}'><br><span class='note'>{e(c['title'])}.{link}</span></p>")


def verification_html(result: dict) -> str:
    ver = result.get("verification")
    if not ver:
        return ""
    cls = {"agree": "ok", "disagree": "warn"}.get(ver["status"], "note")
    mark = {"agree": "\u2713 ", "disagree": "! "}.get(ver["status"], "")
    return f"<p class='{cls}'>{mark}{html.escape(ver['text'])}</p>"


def render_html(result: dict, *, full_page: bool = True, charts: list | None = None) -> str:
    """charts: [{"src", "title", "width", "height", "save"}] shown after the tables; src is an image URL
    (a resource name in the window, a data: URL in a report); save: an optional link to save it."""
    with report_in(result.get("language")):
        return _html(result, full_page, charts)


def _html(result: dict, full_page: bool, charts: list | None) -> str:
    e = html.escape
    parts = [f"<h2>{e(result['title'])}</h2>"]
    parts.append(engine_html(result))
    parts += [table_html(tab) for tab in result["tables"]] + [chart_html(c) for c in charts or []]
    for w in result.get("warnings", []):
        parts.append(f"<p class='warn'>{e(rt('Warning: {what}', what=w))}</p>")
    for n in result.get("notes", []):
        parts.append(f"<p class='note'>{e(n)}</p>")
    parts.append(verification_html(result))
    if result.get("interpretation"):
        parts.append(f"<div class='box'><b>{e(rt('In plain words'))}</b><ul>"
                     + "".join(f"<li>{e(s)}</li>" for s in result["interpretation"]) + "</ul></div>")
    if result.get("methods"):
        parts.append(f"<div class='methods'><b>{e(rt('Methods text'))}</b><br>{e(result['methods'])}</div>")
    body_html = "\n".join(parts)
    if not full_page:
        return body_html
    return f"<html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{body_html}</body></html>"
