"""The texts that can be translated, collected from the source: of the windows (resources/lang) and of the results and
reports (resources/lang/report).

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


WINDOWS = (("tr", "N_", "E_"), "ntr")
REPORTS = (("rt", "R_", "E_"), "rnt")


def collect(functions=WINDOWS) -> dict[str, list[str]]:
    """{text or "one|many": [file:line, ...]}; raises when tr() gets something that is not a fixed text.
    functions: those of the windows, or those of the results and reports."""
    single, counted = functions
    found: dict[str, list[str]] = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "xmetrica", "**", "*.py"), recursive=True)):
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for n in ast.walk(tree):
            if not isinstance(n, ast.Call) or not isinstance(n.func, ast.Name) or not n.args:
                continue
            where = f"{os.path.relpath(path, ROOT).replace(os.sep, '/')}:{n.lineno}"
            if n.func.id in single:
                text = _literal(n.args[0])
                if text is None:
                    if isinstance(n.args[0], ast.JoinedStr):
                        raise ValueError(f"{where}: the text must be fixed, with its values passed by name")
                    continue                       # tr(title) of a text marked with N_()
                found.setdefault(text, []).append(where)
            elif n.func.id == counted:
                one, many = _literal(n.args[0]), _literal(n.args[1])
                if one is None or many is None:
                    raise ValueError(f"{where}: both forms must be fixed texts")
                found.setdefault(f"{one}|{many}", []).append(where)
    # titles are kept in the definitions of the analyses
    from xmetrica import analyses
    if functions == REPORTS:
        for a in analyses.all_analyses():
            found.setdefault(a.title, []).append("analyses")
        return found
    for title, sub in analyses.QUESTIONS.values():
        found.setdefault(title, []).append("analyses/base.py")
        found.setdefault(sub, []).append("analyses/base.py")
    for a in analyses.all_analyses():
        found.setdefault(a.title, []).append("analyses")
        for r in a.roles:
            found.setdefault(r.title, []).append("analyses")
    return found


def write(path: str, texts, head: dict) -> None:
    old = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    kept = {k: v for k, v in old.items() if k not in head and k != "texts"}          # "decimal", "symbols"
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({**head, **kept, "texts": {t: old.get("texts", {}).get(t, "") for t in sorted(texts)}}, f,
                  ensure_ascii=False, indent=1)
        f.write("\n")


def main(argv: list[str]) -> int:
    from xmetrica import i18n
    for what, functions, folder, languages in (
            ("windows", WINDOWS, i18n.folder(), i18n.available), ("results", REPORTS, i18n.report_folder(),
                                                                  i18n.report_languages)):
        texts = collect(functions)
        print(f"{what}: {len(texts)} texts, {sum(len(t.split()) for t in texts)} words")
        if argv[:1] == ["--write"]:
            code, name, plural = argv[1:4]
            head = {"language": name, "plural": plural}
            if functions == WINDOWS:
                write(os.path.join(folder, f"{code}.json"), texts, head)
            else:                                          # in two files, see i18n.report_texts
                write(os.path.join(folder, f"{code}.json"), [t for t in texts if "{" not in t], head)
                write(os.path.join(folder, f"{code}.values.json"), [t for t in texts if "{" in t], {"language": name})
        for code in languages():
            if code != "en":
                if functions == REPORTS:
                    have = i18n.report_texts(code)
                else:
                    with open(os.path.join(folder, f"{code}.json"), encoding="utf-8") as f:
                        have = json.load(f)["texts"]
                print(f"  {code}: {sum(not have.get(t) for t in texts)} not translated, "
                      f"{sum(t not in texts for t in have)} no longer used")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
