"""Tests for the SVG charts.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import xml.etree.ElementTree as ET

import numpy as np

from test_core import EX  # noqa: E402
from xmetrica import analyses, charts  # noqa: E402
from xmetrica.core import Session  # noqa: E402


def test_nice_ticks():
    assert charts.nice_ticks(0, 100) == [0, 20, 40, 60, 80, 100]
    t = charts.nice_ticks(0.013, 0.087)
    assert t[0] <= 0.013 and t[-1] >= 0.087 and len(t) <= 8
    assert charts.nice_ticks(5, 5)[0] < 5 < charts.nice_ticks(5, 5)[-1]
    assert charts._fmt_tick(-0.0, [-0.5, 0.0, 0.5]) == "0"


def test_chart_types_are_valid_svg():
    rng = np.random.default_rng(2)
    x = rng.normal(size=300)
    svgs = [charts.histogram(x, "H", "x"), charts.histogram([3.0] * 5, "constant", "x"), charts.histogram([], "empty", "x"),
            charts.bars(["a", "b"], [40.0, 60.0], "B"), charts.scatter(x, 2 * x + 1, "S", "x", "y", (1, 2)),
            charts.scatter(np.arange(7000.0), np.arange(7000.0), "big", "x", "y"),
            charts.means_ci(["a", "b"], [1.0, 2.0], [0.5, 1.5], [1.5, 2.5], "M", "y", ref=1.2, ref_label="mu"),
            charts.residuals_fitted(x, x), charts.qq(x), charts.cooks(np.abs(x) / 50, 2)]
    for s in svgs:
        root = ET.fromstring(s)
        assert root.tag.endswith("svg")
    assert "random 5000 shown" in svgs[5]
    assert svgs[0].count("<rect") > 5


def test_charts_for_every_analysis():
    s = Session.load(os.path.join(EX, "students_analysis.xmetrica"))
    s.add_and_run(analyses.get("regression_linear").new_spec({"outcome": ["exam_score"], "predictors": ["study_hours"]}))
    s.add_and_run(analyses.get("ttest_paired").new_spec({"first": ["study_hours"], "second": ["age"]}))
    expect = {"descriptives": "hist_", "frequencies": "bars_", "ttest_independent": "means_", "ttest_one": "means_one",
              "anova_oneway": "means_", "correlation": "scatter_", "regression_linear": "resid_fitted",
              "ttest_paired": "means_", "crosstab": None}
    for it in s.plan:
        cs = charts.charts_for(it.result, it.spec, s.dataset)
        want = expect[it.spec["analysis"]]
        if want is None:
            assert cs == []
            continue
        assert cs and any(c.id.startswith(want) for c in cs), (it.spec["analysis"], [c.id for c in cs])
        for c in cs:
            ET.fromstring(c.svg)
    reg = s.plan[-2]
    assert [c.id for c in charts.charts_for(reg.result, reg.spec, s.dataset)] == ["scatter", "resid_fitted", "qq", "cooks"]
    html = s.report_html()
    assert html.count("data:image/svg+xml;base64,") >= 10
    assert "data:image/svg" not in s.report_html(with_charts=False)
    assert charts.charts_for(reg.result, reg.spec, None) == []


def test_labels_of_an_axis_are_not_rounded():
    from xmetrica.charts import _fmt_tick, nice_ticks
    for lo, hi in ((58.2, 69.4), (0, 11), (0.01, 0.12), (3, 480), (-0.3, 0.9), (1000, 9000)):
        ticks = nice_ticks(lo, hi)
        assert all(abs(float(_fmt_tick(t, ticks)) - t) < 1e-9 for t in ticks), ticks
