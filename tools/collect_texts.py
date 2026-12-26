"""The texts of the windows that can be translated, collected from the source.

    python tools/collect_texts.py            how many there are, and what each translation lacks
    python tools/collect_texts.py --write bs "Bosanski" slavic
                                             make or update resources/lang/bs.json (translations are kept,
                                             texts that are no longer used are dropped, new ones are empty)

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import ast
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _literal(node) -> str | None:
    try:
        v = ast.literal_eval(node)
    except ValueError:
        return None
    return v if isinstance(v, str) else None


def collect() -> dict[str, list[str]]:
    """{text or "one|many": [file:line, ...]}; raises when tr() gets something that is not a fixed text."""
    found: dict[str, list[str]] = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "xmetrica", "**", "*.py"), recursive=True)):
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for n in ast.walk(tree):
            if not isinstance(n, ast.Call) or not isinstance(n.func, ast.Name) or not n.args:
                continue
            where = f"{os.path.relpath(path, ROOT).replace(os.sep, '/')}:{n.lineno}"
            if n.func.id in ("tr", "N_"):
                text = _literal(n.args[0])
                if text is None:
                    if isinstance(n.args[0], ast.JoinedStr):
                        raise ValueError(f"{where}: the text must be fixed, with its values passed by name")
                    continue                       # tr(title) of a text marked with N_()
                found.setdefault(text, []).append(where)
            elif n.func.id == "ntr":
                one, many = _literal(n.args[0]), _literal(n.args[1])
                if one is None or many is None:
                    raise ValueError(f"{where}: both forms must be fixed texts")
                found.setdefault(f"{one}|{many}", []).append(where)
    # shown in the windows, made in the analyses
    from xmetrica import analyses
    for title, sub in analyses.QUESTIONS.values():
        found.setdefault(title, []).append("analyses/base.py")
        found.setdefault(sub, []).append("analyses/base.py")
    for a in analyses.all_analyses():
        found.setdefault(a.title, []).append("analyses")
    return found


def main(argv: list[str]) -> int:
    from xmetrica import i18n
    texts = collect()
    print(f"{len(texts)} texts, {sum(len(t.split()) for t in texts)} words")
    if argv[:1] == ["--write"]:
        code, name, plural = argv[1:4]
        path = os.path.join(i18n.folder(), f"{code}.json")
        old = {}
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                old = json.load(f)["texts"]
        os.makedirs(i18n.folder(), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"language": name, "plural": plural, "texts": {t: old.get(t, "") for t in sorted(texts)}}, f,
                      ensure_ascii=False, indent=1)
            f.write("\n")
    for code in i18n.available():
        if code != "en":
            with open(os.path.join(i18n.folder(), f"{code}.json"), encoding="utf-8") as f:
                have = json.load(f)["texts"]
            print(f"{code}: {sum(not have.get(t) for t in texts)} not translated, "
                  f"{sum(t not in texts for t in have)} no longer used")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
