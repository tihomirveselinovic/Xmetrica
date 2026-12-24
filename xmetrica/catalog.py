"""What Xmetrica can do: the analyses, which engine runs each, how each was validated.
The same information is shown in Help > Analyses and engines and written to docs/analyses.md
(python -m xmetrica.catalog).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os

from . import analyses
from .analyses import QUESTIONS
from .engines.python_engine import ANALYSES as PY_ANALYSES
from .engines.r_engine import R_ANALYSES

DOC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "analyses.md")


def capability_rows() -> list[dict]:
    rows = []
    for a in analyses.all_analyses():
        rows.append({"id": a.id, "title": a.title, "question": QUESTIONS[a.question][0], "since": a.since,
                     "r": a.id in R_ANALYSES, "python": a.id in PY_ANALYSES,
                     "validated": bool(a.meta.validation)})
    return rows


def markdown(for_program: bool = False) -> str:
    """docs/analyses.md; for_program: as shown in the program, without the note for developers."""
    yes = lambda b: "yes" if b else "-"
    out = ["# Analyses in Xmetrica", "",
           "Written by `python -m xmetrica.catalog` from the definitions in the program; do not edit by hand.", "",
           "## Capabilities", "",
           "| Analysis | Question | R | Python | Validated | Since |", "|---|---|---|---|---|---|"]
    if for_program:
        del out[2:4]
    for r in capability_rows():
        out.append(f"| {r['title']} | {r['question']} | {yes(r['r'])} | {yes(r['python'])} | "
                   f"{yes(r['validated'])} | {r['since']} |")
    out.append("")
    for a in analyses.all_analyses():
        m = a.meta
        out += [f"## {a.title} (`{a.id}`)", ""]
        if m.purpose:
            out += [m.purpose, ""]
        for title, items in (("Hypotheses", m.hypotheses), ("Assumptions", m.assumptions),
                             ("Reported", m.statistics), ("Interpretation", m.interpretation),
                             ("Validation", m.validation), ("References", m.references)):
            if items:
                out += [f"**{title}**", ""] + [f"- {x}" for x in items] + [""]
        for title, text in (("Effect size", m.effect_size), ("Intervals", m.intervals), ("Missing values", m.missing)):
            if text:
                out += [f"**{title}:** {text}", ""]
        roles = ", ".join(f"`{r.name}` ({r.title})" for r in a.roles)
        opts = ", ".join(f"`{k}` = {v!r}" for k, v in a.defaults.items())
        out += [f"**Specification:** roles {roles}; options {opts or 'none'}.", ""]
    return "\n".join(out).rstrip() + "\n"


def write_doc(path: str = DOC) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(markdown())


if __name__ == "__main__":
    write_doc()
    print(f"written {DOC}")
