"""Tests for frequencies and cross tables (chi-square, Fisher's exact test, Cramer's V).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import math
import os
from fractions import Fraction
from itertools import product

import numpy as np
import pandas as pd

from test_core import EX, HAVE_R, _check_golden, _close, _script_numbers  # noqa: E402
from xmetrica import analyses, results  # noqa: E402
from xmetrica.core import Session  # noqa: E402
from xmetrica.data import Dataset  # noqa: E402
from xmetrica.engines import python_engine  # noqa: E402
from xmetrica.verify import compare  # noqa: E402

ENGINES = ["python"] + (["r"] if HAVE_R else [])
FREQ, CROSS = analyses.get("frequencies"), analyses.get("crosstab")


def _table_dataset(table, row_name="a", col_name="b") -> Dataset:
    """A data set with one case per count of the table (codes 1..r and 1..c)."""
    rows = [(i + 1, j + 1) for i, r in enumerate(table) for j, n in enumerate(r) for _ in range(n)]
    return Dataset(pd.DataFrame(rows, columns=[row_name, col_name], dtype=float), source={})


def _crosstab_raw(engine, table, **opts):
    s = Session(engine=engine)
    s.dataset = (_table_dataset(table))
    item = s.add_and_run(CROSS.new_spec({"rows": ["a"], "columns": ["b"]}, opts))
    return item.result["raw"]["tables"][0], item.result


# ---------------------------------------------------------------- published values
def test_chi_square_published_agresti():
    """Agresti (2007), An Introduction to Categorical Data Analysis, Table 2.5 (gender x party ID):
    X^2 = 30.07, df = 2, P < 0.001 (R chisq.test: p = 2.954e-07)."""
    for engine in ENGINES:
        t, _ = _crosstab_raw(engine, [[762, 327, 468], [484, 239, 477]])
        _close(t["chi2"], 30.0701, 1e-4, f"{engine} chi2")
        assert t["df"] == 2
        _close(t["p"], 2.953589e-07, 1e-12, f"{engine} p")
        assert not t["fisher_needed"]


def test_fisher_published():
    """Fisher's tea tasting (Agresti 2007, Table 2.8): two-sided P = 0.486; R's fisher.test 'Job satisfaction'
    4x4 example: p = 0.7827."""
    tea = [[3, 1], [1, 3]]
    job = [[1, 2, 1, 0], [3, 3, 6, 1], [10, 10, 14, 9], [6, 7, 12, 11]]
    for engine in ENGINES:
        t, _ = _crosstab_raw(engine, tea)
        assert t["fisher_needed"]
        _close(t["fisher_p"], 0.4857142857142857, 1e-9, f"{engine} tea")
        t, _ = _crosstab_raw(engine, job)
        assert t["fisher_needed"]
        _close(t["fisher_p"], 0.7826849389656, 1e-8, f"{engine} job")


# ---------------------------------------------------------------- exact checks
def _fisher_by_enumeration(table):
    """All tables with the same margins, probabilities as exact fractions."""
    rows, cols = [sum(r) for r in table], [sum(c) for c in zip(*table)]
    n = sum(rows)

    def prob(t):
        num = math.prod(math.factorial(x) for x in rows + cols)
        den = math.factorial(n) * math.prod(math.factorial(x) for r in t for x in r)
        return Fraction(num, den)

    nr, nc = len(rows), len(cols)
    tables = []
    for free in product(*(range(min(rows[i], cols[j]) + 1) for i in range(nr - 1) for j in range(nc - 1))):
        t = [list(free[i * (nc - 1):(i + 1) * (nc - 1)]) for i in range(nr - 1)]
        if any(sum(r) > rows[i] for i, r in enumerate(t)):
            continue
        t = [r + [rows[i] - sum(r)] for i, r in enumerate(t)]
        last = [cols[j] - sum(t[i][j] for i in range(nr - 1)) for j in range(nc)]
        if min(last) < 0 or min(r[-1] for r in t) < 0:
            continue
        tables.append(t + [last])
    p_obs = prob(table)
    return float(sum(p for p in map(prob, tables) if p <= p_obs * Fraction(10**7 + 1, 10**7)))


def test_fisher_against_exact_enumeration():
    cases = [[[3, 1, 2], [1, 4, 5], [2, 2, 0]], [[0, 5], [5, 0]], [[2, 0, 1], [0, 3, 1]],
             [[4, 1], [2, 2], [0, 3]], [[1, 1, 1], [1, 1, 1], [1, 1, 2]], [[5, 0, 0, 1], [0, 4, 1, 0]]]
    for table in cases:
        want = _fisher_by_enumeration(table)
        got = python_engine._fisher_exact(table)
        _close(got, want, 1e-9 * want, f"python {table}")
        for engine in ENGINES:
            t, _ = _crosstab_raw(engine, table)
            if t.get("fisher_p") is not None:
                _close(t["fisher_p"], want, 1e-9 * want, f"{engine} {table}")


def test_chi_square_exact_fractions():
    table = [[12, 5, 7], [3, 9, 4]]
    rows, cols = [sum(r) for r in table], [sum(c) for c in zip(*table)]
    n = sum(rows)
    chi2 = sum((Fraction(table[i][j]) - Fraction(rows[i] * cols[j], n)) ** 2 / Fraction(rows[i] * cols[j], n)
               for i in range(2) for j in range(3))
    for engine in ENGINES:
        t, _ = _crosstab_raw(engine, table)
        _close(t["chi2"], float(chi2), 1e-12 * float(chi2), f"{engine} chi2")
        _close(t["cramers_v"], math.sqrt(float(chi2) / n), 1e-12, f"{engine} V")


def test_cramers_v_interval_high_precision():
    """The limits are the noncentrality values whose noncentral chi-square CDF at the observed statistic is
    0.975 and 0.025, recomputed with mpmath (series of Poisson-weighted central chi-square CDFs)."""
    import mpmath as mp
    mp.mp.dps = 40
    table = [[762, 327, 468], [484, 239, 477]]

    def cdf(x, df, lam):
        x, lam = mp.mpf(x), mp.mpf(lam)
        return mp.nsum(lambda i: mp.exp(-lam / 2) * (lam / 2) ** i / mp.factorial(i)
                       * mp.gammainc(df / mp.mpf(2) + i, 0, x / 2, regularized=True), [0, mp.inf])

    for engine in ENGINES:
        t, _ = _crosstab_raw(engine, table)
        n, k = t["n"], 2
        for key, target in (("v_ci_low", 0.975), ("v_ci_high", 0.025)):
            lam = t[key] ** 2 * n * (k - 1)
            _close(float(cdf(t["chi2"], t["df"], lam)), target, 1e-7, f"{engine} {key}")


# ---------------------------------------------------------------- engines agree, edge cases
def test_categorical_engines_agree_and_edge_cases():
    df = pd.DataFrame({
        "city": ["Sarajevo", "Mostar", "Sarajevo", None, "Tuzla", "Mostar", "Sarajevo", "Tuzla", "Tuzla", "Mostar"],
        "code": [1, 2, 9, 1, 2, 2, 1, 9, 1, 2],
        "flag": [1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    })
    ds = Dataset(df, source={})
    ds.variable("code").missing_values = [9]
    ds.variable("code").value_labels = {1: "yes", 2: "no", 9: "no answer"}
    raws = {}
    for engine in ENGINES:
        s = Session(engine=engine)
        s.dataset = (ds)
        f = s.add_and_run(FREQ.new_spec({"variables": ["city", "code", "flag"]}))
        c = s.add_and_run(CROSS.new_spec({"rows": ["city", "flag"], "columns": ["code"]},
                                         {"percentages": ["row", "column", "total"], "expected": True}))
        raws[engine] = (f.result, c.result)
        text = results.render_text(f.result) + results.render_text(c.result)
        assert "no answer" in text and "Sarajevo" in text
        tabs = c.result["raw"]["tables"]
        assert tabs[0]["n"] == 7 and tabs[0]["missing"] == 3          # code 9 is user-missing, city None
        assert tabs[1].get("chi2") is None                             # one row only: no test
        assert any("at least two rows" in w for w in c.result["warnings"])
    if len(ENGINES) == 2:
        for i in range(2):
            worst, diffs = compare(raws["python"][i]["raw"], raws["r"][i]["raw"], tolerances=CROSS.tolerances)
            assert not diffs, diffs[:5]


def test_crosstab_spec_errors():
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.csv"))
    for roles in ({"rows": [], "columns": ["gender"]}, {"rows": ["faculty"], "columns": []},
                  {"rows": ["faculty"], "columns": ["faculty"]}):
        try:
            CROSS.check_spec(CROSS.new_spec(roles), s.dataset)
        except analyses.SpecError:
            continue
        raise AssertionError(f"accepted {roles}")


def test_crosstab_assumption_check():
    s = Session(engine="python")
    s.dataset = (_table_dataset([[3, 1], [1, 3]]))
    checks = s.check_assumptions(CROSS.new_spec({"rows": ["a"], "columns": ["b"]}))
    assert any(c.status == "warn" and "Fisher" in c.text for c in checks), [c.text for c in checks]
    s.dataset = (_table_dataset([[30, 10], [10, 30]]))
    checks = s.check_assumptions(CROSS.new_spec({"rows": ["a"], "columns": ["b"]}))
    assert all(c.status != "warn" for c in checks)


def test_categorical_scripts_reproduce_results():
    """The scripts use R's table/chisq.test/fisher.test and pandas/SciPy - other code than the engines."""
    s = Session(engine="python", verify=HAVE_R)
    s.open_data(os.path.join(EX, "students.sav"))
    f = s.add_and_run(FREQ.new_spec({"variables": ["faculty", "satisfaction"]}))
    c = s.add_and_run(CROSS.new_spec({"rows": ["faculty", "satisfaction"], "columns": ["gender"]}))
    for language in Session.script_languages(f):
        rows = _script_numbers(language, s, f)
        engine = [(v["name"], float(s.dataset.categories(v["name"])[1][x["code"] - 1]), x["n"])
                  for v in f.result["raw"]["variables"] for x in v["counts"]
                  if x["code"] <= len(s.dataset.categories(v["name"])[1])]
        script = [(r["variable"], float(r["value"]), r["n"]) for r in rows]
        assert engine == script, (language, engine, script)
    for language in Session.script_languages(c):
        rows = _script_numbers(language, s, c)
        for t, row in zip(c.result["raw"]["tables"], rows):
            for k in ("chi2", "df", "p", "cramers_v"):
                _close(t[k], row[k], 1e-9 * max(1, abs(t[k])), f"{language} {k}")


def test_categorical_golden(update=False):
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    f = s.add_and_run(FREQ.new_spec({"variables": ["faculty", "satisfaction", "gender"]}))
    _check_golden("frequencies_students", f.result, update)
    c = s.add_and_run(CROSS.new_spec({"rows": ["faculty", "satisfaction"], "columns": ["gender"]},
                                     {"percentages": ["row", "column"], "expected": True}))
    _check_golden("crosstab_students", c.result, update)


def test_fisher_limit_gives_none_not_a_wrong_value():
    big = np.full((6, 6), 40).tolist()
    old = python_engine.FISHER_LIMIT
    python_engine.FISHER_LIMIT = 50
    try:
        assert python_engine._fisher_exact(big) is None
    finally:
        python_engine.FISHER_LIMIT = old
