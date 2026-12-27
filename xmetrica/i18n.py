"""The language of the program's windows.

English is the language of the source: tr("Open data file...") returns the text itself, or its translation when
another language is chosen. Translations are files resources/lang/<code>.json:

    {"language": "Bosanski", "plural": "slavic", "texts": {"Open data file...": "...", "{n} case|{n} cases": [...]}}

Values go in by name, tr("Saved {path}", path=p), so a translation may move them. ntr() is for counted things; a
language has as many forms as its plural rule needs. A text without a translation is shown in English. The texts
are collected from the source with tools/collect_texts.py. No Qt here.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import json
import os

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
