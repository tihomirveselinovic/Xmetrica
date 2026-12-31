"""The validation report and the user guide (PDF) are made without errors.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import tempfile

from test_core import HAVE_R  # noqa: E402
from xmetrica import analyses, manual, validation  # noqa: E402
from xmetrica.paths import docs_dir  # noqa: E402


def test_published_digits_set_the_tolerance():
    V = validation.Value
    assert V("t", None, "-1.8608").tolerance() == 0.5e-4
    assert V("p", None, "2.954e-07").tolerance() == 0.5e-10
    assert V("U", None, "35").tolerance() == 0.5


def test_validation_report():
    ok, md = validation.build_report()
    assert ok, [line for line in md.splitlines() if "DIFFER" in line or "error" in line]
    covered = {r.analysis for r in validation.references()}
    assert covered >= {a.id for a in analyses.all_analyses()} - {
        "frequencies", "ttest_one", "wilcoxon_one",
        "mediation", "moderation", "missing_overview"}      # checked against independent computations in test_new_14.py
    assert {aid for aid, _r, _o in validation.EXAMPLE_SPECS} == {a.id for a in analyses.all_analyses()}
    if HAVE_R:
        assert "2. R and Python give the same numbers" in md and "Skipped" not in md


def test_user_guide_pages_and_pdf():
    guide = os.path.join(docs_dir(), "guide")
    for name in manual.GUIDE_PAGES + ["index.md"]:
        assert os.path.isfile(os.path.join(guide, name)), name
    md = manual.manual_markdown()
    assert "](" not in md.replace("](http", "")          # links to other pages were turned into text
    with tempfile.TemporaryDirectory() as tmp:
        assert manual.write_pdf(os.path.join(tmp, "g.pdf")) > 10


def test_guide_links_resolve():
    import re
    for folder, _dirs, files in os.walk(docs_dir()):
        for name in files:
            if not name.endswith(".md"):
                continue
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                text = f.read()
            for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", text):
                if not target.startswith(("http://", "https://", "mailto:")):
                    assert os.path.isfile(os.path.normpath(os.path.join(folder, target))), f"{name}: {target}"
