"""Tests for correlations (Pearson, Spearman, confidence intervals, Holm and Bonferroni).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import math
import os
from fractions import Fraction

import numpy as np
import pandas as pd

from test_core import EX, HAVE_R, _check_golden, _close, _script_numbers  # noqa: E402
from xmetrica import analyses, results  # noqa: E402
from xmetrica.core import Session  # noqa: E402
from xmetrica.data import Dataset  # noqa: E402
from xmetrica.engines import python_engine  # noqa: E402
from xmetrica.verify import compare  # noqa: E402

ENGINES = ["python"] + (["r"] if HAVE_R else [])
COR = analyses.get("correlation")

# Hollander & Wolfe (1973, p. 187), the example of R's cor.test help page
HW_X = [44.4, 45.9, 41.9, 53.3, 44.7, 44.1, 50.7, 45.2, 60.1]
HW_Y = [2.6, 3.1, 2.5, 5.0, 3.6, 4.0, 5.2, 2.8, 3.8]


def _run(engine, df, names=None, **opts):
    s = Session(engine=engine)
    s.dataset = Dataset(df, source={})
    item = s.add_and_run(COR.new_spec({"variables": names or list(df.columns)}, opts))
    return item.result


def _pair(res, method, x, y):
    return next(p for p in res["raw"]["pairs"] if p["method"] == method and p["x"] == x and p["y"] == y)


def test_correlation_published_values():
    """Pearson: r = .5711816, t = 1.8411, df = 7, p = .1082, 95% CI [-.1497426, .8955795];
    Spearman: rho = 0.6 (Hollander & Wolfe, 1973)."""
    df = pd.DataFrame({"x": HW_X, "y": HW_Y})
    for engine in ENGINES:
        res = _run(engine, df, methods=["pearson", "spearman"])
        p = _pair(res, "pearson", "x", "y")
        _close(p["r"], 0.5711816, 5e-8, f"{engine} r")
        _close(p["t"], 1.8411, 5e-5, f"{engine} t")
        assert p["df"] == 7
        _close(p["p"], 0.1082, 5e-5, f"{engine} p")
        _close(p["ci_low"], -0.1497426, 5e-8, f"{engine} ci low")
        _close(p["ci_high"], 0.8955795, 5e-8, f"{engine} ci high")
        s = _pair(res, "spearman", "x", "y")
        _close(s["r"], 0.6, 1e-12, f"{engine} rho")
        _close(s["p"], 0.0876228290414, 1e-11, f"{engine} spearman p (t approximation, R exact = FALSE)")
        assert p["p_adj"] == p["p"]           # one test per method: nothing to adjust


def test_correlation_exact_fractions():
    """r^2 = Sxy^2 / (Sxx Syy) and t^2 = r^2 (n - 2) / (1 - r^2) in rational arithmetic; Spearman with ties
    (mean ranks as fractions)."""
    x = [Fraction(v).limit_denominator(1000) for v in HW_X]
    y = [Fraction(v).limit_denominator(1000) for v in HW_Y]

    def r2(a, b):
        n = len(a)
        ma, mb = sum(a) / n, sum(b) / n
        sxy = sum((u - ma) * (v - mb) for u, v in zip(a, b))
        return sxy * sxy / (sum((u - ma) ** 2 for u in a) * sum((v - mb) ** 2 for v in b)), sxy

    def ranks(a):
        out = []
        for v in a:
            less = sum(w < v for w in a)
            ties = sum(w == v for w in a)
            out.append(Fraction(2 * less + ties + 1, 2))
        return out

    tied_x = [1, 2, 2, 3, 5, 5, 5, 8, 9, 10]
    tied_y = [2, 1, 4, 4, 3, 7, 6, 6, 9, 8]
    cases = [("pearson", x, y, HW_X, HW_Y),
             ("spearman", ranks([Fraction(v) for v in tied_x]), ranks([Fraction(v) for v in tied_y]), tied_x, tied_y)]
    for method, a, b, fa, fb in cases:
        want_r2, sxy = r2(a, b)
        n = len(a)
        want_t2 = want_r2 * (n - 2) / (1 - want_r2)
        for engine in ENGINES:
            p = _pair(_run(engine, pd.DataFrame({"x": fa, "y": fb}), methods=[method]), method, "x", "y")
            _close(p["r"] ** 2, float(want_r2), 1e-14, f"{engine} {method} r^2")
            assert (p["r"] > 0) == (sxy > 0)
            _close(p["t"] ** 2, float(want_t2), 1e-12 * float(want_t2), f"{engine} {method} t^2")


def test_correlation_intervals_by_hand():
    """Fisher z interval with SE 1/sqrt(n-3) (Pearson) and sqrt((1 + rho^2/2)/(n-3)) (Spearman), by hand."""
    df = pd.DataFrame({"x": HW_X, "y": HW_Y})
    from scipy import stats
    for engine in ENGINES:
        res = _run(engine, df, methods=["pearson", "spearman"], ci_level=0.9)
        for method in ("pearson", "spearman"):
            p = _pair(res, method, "x", "y")
            r, n = p["r"], 9
            se = math.sqrt((1 + r * r / 2) / (n - 3)) if method == "spearman" else 1 / math.sqrt(n - 3)
            q = stats.norm.ppf(0.95)
            _close(p["ci_low"], math.tanh(math.atanh(r) - q * se), 1e-12, f"{engine} {method} low")
            _close(p["ci_high"], math.tanh(math.atanh(r) + q * se), 1e-12, f"{engine} {method} high")


def test_holm_and_bonferroni_against_p_adjust():
    """R: p.adjust(c(.01, .04, .03, .005), "holm") = .03 .06 .06 .02; "bonferroni" = .04 .16 .12 .02; p.adjust(c(.5, NA, .9), "holm") = 1 NA 1."""
    p = [0.01, 0.04, 0.03, 0.005]
    for got, want in ((python_engine._adjust(p, "holm"), [0.03, 0.06, 0.06, 0.02]),
                      (python_engine._adjust(p, "bonferroni"), [0.04, 0.16, 0.12, 0.02]),
                      (python_engine._adjust([0.5, None, 0.9], "holm"), [1.0, None, 1.0])):
        for g, w in zip(got, want):
            assert (g is None and w is None) or abs(g - w) < 1e-15, (got, want)


def test_correlation_engines_agree_and_edge_cases():
    rng = np.random.default_rng(7)
    a = rng.normal(size=40)
    df = pd.DataFrame({
        "a": a, "b": 2 * a + 1,                          # perfect correlation
        "c": np.round(a + rng.normal(size=40), 0),         # many ties
        "d": np.r_[rng.normal(size=30), [np.nan] * 10],    # missing values
        "e": np.ones(40),                                  # constant
    })
    df.loc[[3, 8], "c"] = np.nan
    raws = {}
    for engine in ENGINES:
        for missing in ("pairwise", "listwise"):
            for adjust in ("holm", "bonferroni", "none"):
                res = _run(engine, df, methods=["pearson", "spearman"], missing=missing, adjust=adjust)
                raws[(engine, missing, adjust)] = res
                text = results.render_text(res)
                assert "not defined" in " ".join(res["warnings"])          # the constant variable
                ab = _pair(res, "pearson", "a", "b")
                assert abs(ab["r"] - 1) < 1e-12 and ab["p"] == 0 and ab["ci_low"] == ab["r"]
                ad = _pair(res, "pearson", "a", "d")
                assert ad["n"] == (30 if missing == "pairwise" else 28), ad["n"]
                assert "correlation matrix" in text
                if adjust == "none":
                    assert all(p.get("p_adj") == p.get("p") for p in res["raw"]["pairs"])
    if len(ENGINES) == 2:
        for missing in ("pairwise", "listwise"):
            for adjust in ("holm", "bonferroni", "none"):
                worst, diffs = compare(raws[("python", missing, adjust)]["raw"], raws[("r", missing, adjust)]["raw"],
                                       tolerances=COR.tolerances)
                assert not diffs, (missing, adjust, diffs[:5])


def test_correlation_spec_errors():
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.csv"))
    for roles, opts in (({"variables": ["age"]}, {}),
                        ({"variables": ["age", "age"]}, {}),
                        ({"variables": ["age", "exam_score"]}, {"methods": []}),
                        ({"variables": ["age", "exam_score"]}, {"methods": ["kendall"]}),
                        ({"variables": ["age", "exam_score"]}, {"adjust": "fdr"}),
                        ({"variables": ["age", "exam_score"]}, {"missing": "mean"})):
        try:
            COR.check_spec(COR.new_spec(roles, opts), s.dataset)
        except analyses.SpecError:
            continue
        raise AssertionError(f"accepted {roles} {opts}")


def test_correlation_assumption_checks():
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    checks = s.check_assumptions(COR.new_spec({"variables": ["study_hours", "exam_score", "satisfaction"]}))
    titles = {c.title: c.status for c in checks}
    assert titles["Measurement level"] == "warn"          # satisfaction is ordinal
    assert "Number of tests" in titles
    checks = s.check_assumptions(COR.new_spec({"variables": ["study_hours", "exam_score"]},
                                              {"methods": ["spearman"]}))
    assert "Measurement level" not in {c.title for c in checks}


def test_correlation_scripts_reproduce_results():
    """The scripts use R's cor.test / p.adjust and SciPy's pearsonr / spearmanr - other code than the engines."""
    s = Session(engine="python", verify=HAVE_R)
    s.open_data(os.path.join(EX, "students.sav"))
    for missing in ("pairwise", "listwise"):
        item = s.add_and_run(COR.new_spec({"variables": ["age", "study_hours", "exam_score", "satisfaction"]},
                                          {"methods": ["pearson", "spearman"], "missing": missing}))
        pairs = item.result["raw"]["pairs"]
        for language in Session.script_languages(item):
            rows = _script_numbers(language, s, item)
            assert len(rows) == len(pairs)
            for p, row in zip(pairs, rows):
                assert (p["method"], p["x"], p["y"], p["n"]) == (row["method"], row["x"], row["y"], row["n"])
                for k in ("r", "p", "p_adj", "ci_low", "ci_high"):
                    _close(p[k], row[k], 1e-9 * max(1e-3, abs(p[k])), f"{language} {missing} {k}")


def test_correlation_golden(update=False):
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    item = s.add_and_run(COR.new_spec({"variables": ["age", "study_hours", "exam_score", "satisfaction"]},
                                      {"methods": ["pearson", "spearman"]}))
    _check_golden("correlation_students", item.result, update)
