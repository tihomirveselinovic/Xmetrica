"""The language of the program's windows, and the language of the results and reports.

English is the language of the source: tr("Open data file...") returns the text itself, or its translation when
another language is chosen. Translations are files resources/lang/<code>.json:

    {"language": "Bosanski", "plural": "slavic", "texts": {"Open data file...": "...", "{n} case|{n} cases": [...]}}

Values go in by name, tr("Saved {path}", path=p), so a translation may move them. ntr() is for counted things; a
language has as many forms as its plural rule needs. A text without a translation is shown in English. The texts
are collected from the source with tools/collect_texts.py. No Qt here.

Results, reports, charts and the checks of step 4 have their own language (rt, rnt, R_, files in
resources/lang/report). It also says how numbers are written: "decimal": "," gives 0,05 and p = 0,032. A result
remembers the language it was written in, and "with report_in(...)" writes in that language for a moment.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import contextlib
import contextvars
import json
import os
import re
from dataclasses import dataclass, field

from .paths import resource_path


def _slavic(n: int) -> int:
    """1 slučaj, 2 slučaja, 5 slučajeva (Bosnian, Croatian, Serbian)."""
    if n % 10 == 1 and n % 100 != 11:
        return 0
    return 1 if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else 2


PLURALS = {"english": lambda n: 0 if n == 1 else 1, "slavic": _slavic}
PSEUDO = "xx"               # a made-up language: longer texts with accents, to test the windows
_language = "en"
_texts: dict = {}
_plural = PLURALS["english"]


def folder() -> str:
    return resource_path("resources", "lang")


def available() -> dict[str, str]:
    """{code: name} of the languages that can be chosen."""
    found = {"en": "English"}
    if os.path.isdir(folder()):
        for f in sorted(os.listdir(folder())):
            if f.endswith(".json"):
                with open(os.path.join(folder(), f), encoding="utf-8") as fh:
                    found[f[:-5]] = json.load(fh)["language"]
    return found


def language() -> str:
    return _language


def set_language(code: str) -> str:
    """Use a language; an unknown one means English. Returns the language in use. Windows made before keep theirs."""
    global _language, _texts, _plural
    _language, _texts, _plural = "en", {}, PLURALS["english"]
    path = os.path.join(folder(), f"{code}.json")
    if code == PSEUDO:
        _language = PSEUDO
    elif code != "en" and code.isalnum() and os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        _language, _texts, _plural = code, d["texts"], PLURALS[d.get("plural", "english")]
    return _language


def _pseudo(text: str) -> str:
    out, depth = [], 0
    for ch in text:
        depth += (ch == "{") - (ch == "}")
        out.append(ch if depth else {"a": "à", "e": "é", "i": "î", "o": "ö", "u": "ü"}.get(ch, ch))
    return f"[{''.join(out)}{'~' * (len(text) // 4)}]"


def _fill(text: str, values: dict) -> str:
    return text.format(**values) if values else text


def tr(text: str, **values) -> str:
    """The text in the language of the program, with its {values} filled in."""
    if _language == PSEUDO:
        return _fill(_pseudo(text), values)
    t = _texts.get(text)
    if t:
        try:
            return _fill(t, values)
        except (KeyError, IndexError, ValueError):      # a mistake in a translation must not stop the program
            pass
    return _fill(text, values)


def english(text: str, **values) -> str:
    """The text in English whatever the program speaks: for scripts and other files that are made in English."""
    return _fill(text, values)


def ntr(one: str, many: str, n: int, **values) -> str:
    """Counted things: ntr("{n} case", "{n} cases", 120)."""
    values = {"n": n, **values}
    if _language == PSEUDO:
        return _fill(_pseudo(one if n == 1 else many), values)
    forms = _texts.get(f"{one}|{many}")
    if forms:
        try:
            return _fill(forms[_plural(n)], values)
        except (KeyError, IndexError, ValueError):
            pass
    return _fill(one if n == 1 else many, values)


def N_(text: str) -> str:
    """Marks a text that is translated later, where it is shown (for lists made when the program starts)."""
    return text


def E_(text: str) -> str:
    """Marks a message of an engine: shown in the windows, and in the results when the second engine cannot run."""
    return text


# ================================================================== results and reports
@dataclass(frozen=True)
class Report:
    """One language of results: its texts and its way of writing numbers."""
    code: str = "en"
    decimal: str = "."
    texts: dict = field(default_factory=dict)
    plural: str = "english"
    symbols: dict = field(default_factory=dict)       # {"SD": "standard deviation"}: explained below tables


ENGLISH = Report()
_report = ENGLISH
_reports: dict[str, Report] = {"en": ENGLISH}
_for_now: contextvars.ContextVar = contextvars.ContextVar("report", default=None)      # per thread


def report_folder() -> str:
    return os.path.join(folder(), "report")


def report_languages() -> dict[str, str]:
    """{code: name} of the languages results can be written in."""
    found = {"en": "English"}
    if os.path.isdir(report_folder()):
        for f in sorted(os.listdir(report_folder())):
            if f.endswith(".json") and f.count(".") == 1:
                with open(os.path.join(report_folder(), f), encoding="utf-8") as fh:
                    found[f[:-5]] = json.load(fh)["language"]
    return found


def report_texts(code: str) -> dict:
    """The texts of a language: <code>.json has the fixed ones, <code>.values.json the sentences with {values}."""
    texts = {}
    for name in (f"{code}.json", f"{code}.values.json"):
        with open(os.path.join(report_folder(), name), encoding="utf-8") as fh:
            texts.update(json.load(fh)["texts"])
    return texts


def _load_report(code: str) -> Report:
    if code == PSEUDO:
        return Report(PSEUDO, ",")
    if code not in _reports:
        path = os.path.join(report_folder(), f"{code}.json")
        if not (code.isalnum() and os.path.isfile(path)):
            return ENGLISH
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        _reports[code] = Report(code, d.get("decimal", "."), report_texts(code), d.get("plural", "english"),
                                d.get("symbols", {}))
    return _reports[code]


def _now() -> Report:
    return _for_now.get() or _report


def report_language() -> str:
    return _now().code


def set_report_language(code: str) -> str:
    """The language of the results made from now on; an unknown one means English."""
    global _report
    _report = _load_report(code)
    return _report.code


@contextlib.contextmanager
def report_in(code: str | None):
    """Write in this language inside the with-block (in this thread only)."""
    token = _for_now.set(_load_report(code or "en"))
    try:
        yield
    finally:
        _for_now.reset(token)


def rt(text: str, **values) -> str:
    """tr() for results: checks, tables, sentences, charts, reports."""
    r = _now()
    if r.code == PSEUDO:
        return _fill(_pseudo(text), values)
    t = r.texts.get(text)
    if t:
        try:
            return _fill(t, values)
        except (KeyError, IndexError, ValueError):
            pass
    return _fill(text, values)


def rnt(one: str, many: str, n: int, **values) -> str:
    """ntr() for results."""
    r = _now()
    values = {"n": n, **values}
    if r.code == PSEUDO:
        return _fill(_pseudo(one if n == 1 else many), values)
    forms = r.texts.get(f"{one}|{many}")
    if forms:
        try:
            return _fill(forms[PLURALS[r.plural](n)], values)
        except (KeyError, IndexError, ValueError):
            pass
    return _fill(one if n == 1 else many, values)


def R_(text: str) -> str:
    """Marks a text of a result that is translated where it is used."""
    return text


def number(text: str) -> str:
    """A number written with a decimal point ("-0.20", "12.5%") as this language writes it."""
    d = _now().decimal
    return text if d == "." else text.replace(".", d)


def legend(labels: list[str], said: str = "") -> str:
    """Only the first word counts, so that a group called M is not taken for a mean.
    'M = aritmetička sredina; SD = ...' for the symbols in the headings of a table, if this language explains them.
    said: the notes the table has; what they explain is not explained again."""
    symbols = _now().symbols
    heads = [re.findall(r"\w+", lab) for lab in labels] if symbols else []
    words = {h[0] for h in heads if h} | ({"CI"} if any("CI" in h for h in heads) else set())
    return "; ".join(f"{s} = {meaning}" for s, meaning in symbols.items()
                     if s in words and f"{s} = " not in said)


def comma_decimals() -> bool:
    return _now().decimal != "."
