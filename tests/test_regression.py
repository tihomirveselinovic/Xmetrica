"""Tests for linear regression (blocks, dummy variables, HC3, diagnostics).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import contextlib
import io
import json
import math
import os
import runpy
import subprocess
import tempfile
from fractions import Fraction

import numpy as np
import pandas as pd

from test_core import EX, HAVE_R, _check_golden, _close  # noqa: E402
from xmetrica import analyses, engines, results  # noqa: E402
from xmetrica.core import Session  # noqa: E402
from xmetrica.data import Dataset  # noqa: E402
from xmetrica.verify import compare  # noqa: E402

ENGINES = ["python"] + (["r"] if HAVE_R else [])
REG = analyses.get("regression_linear")

# NIST StRD, Longley (1967): total employment and six predictors
LONGLEY = pd.DataFrame({
    "y": [60323, 61122, 60171, 61187, 63221, 63639, 64989, 63761, 66019, 67857, 68169, 66513, 68655, 69564, 69331, 70551],
    "x1": [83.0, 88.5, 88.2, 89.5, 96.2, 98.1, 99.0, 100.0, 101.2, 104.6, 108.4, 110.8, 112.6, 114.2, 115.7, 116.9],
    "x2": [234289, 259426, 258054, 284599, 328975, 346999, 365385, 363112, 397469, 419180, 442769, 444546, 482704,
           502601, 518173, 554894],
    "x3": [2356, 2325, 3682, 3351, 2099, 1932, 1870, 3578, 2904, 2822, 2936, 4681, 3813, 3931, 4806, 4007],
    "x4": [1590, 1456, 1616, 1650, 3099, 3594, 3547, 3350, 3048, 2857, 2798, 2637, 2552, 2514, 2572, 2827],
    "x5": [107608, 108632, 109773, 110929, 112075, 113270, 115094, 116219, 117388, 118734, 120445, 121950, 123366,
           125368, 127852, 130081],
    "x6": list(range(1947, 1963)),
}, dtype=float)
LONGLEY_B = [-3482258.63459582, 15.0618722713733, -0.358191792925910e-01, -2.02022980381683, -1.03322686717359,
             -0.511041056535807e-01, 1829.15146461355]
LONGLEY_SE = [890420.383607373, 84.9149257747669, 0.334910077722432e-01, 0.488399681651699, 0.214274163161675,
              0.226073200069370, 455.478499142212]

# Dobson (1983), plant growth (R's PlantGrowth): as a regression on two dummy variables
PLANT = [4.17, 5.58, 5.18, 6.11, 4.50, 4.61, 5.17, 4.53, 5.33, 5.14,
         4.81, 4.17, 4.41, 3.59, 5.87, 3.83, 6.03, 4.89, 4.32, 4.69,
         6.31, 5.12, 5.54, 5.50, 5.37, 5.29, 4.92, 6.15, 5.80, 5.26]


def _lre(got, want):
    return 15.0 if got == want else -math.log10(abs(got - want) / abs(want))


def _run(engine, df, outcome, predictors, measures=None, **opts):
    ds = Dataset(df, source={})
    for name, m in (measures or {}).items():
        ds.variable(name).measure = m
    s = Session(engine=engine)
    s.dataset = ds
    return s, s.add_and_run(REG.new_spec({"outcome": [outcome], "predictors": predictors}, opts)).result


def test_regression_nist_longley():
    """Certified values of the NIST StRD Longley data: at least 8 correct digits (LRE >= 8)."""
    for engine in ENGINES:
        _s, res = _run(engine, LONGLEY, "y", [f"x{i}" for i in range(1, 7)])
        b = res["raw"]["blocks"][0]
        for c, wb, wse in zip(b["coefficients"], LONGLEY_B, LONGLEY_SE):
            assert _lre(c["b"], wb) >= 8, (engine, c["term"], c["b"], wb)
            assert _lre(c["se"], wse) >= 8, (engine, c["term"], c["se"], wse)
        assert _lre(b["r2"], 0.995479004577296) >= 8
        assert _lre(b["se_estimate"], 304.854073561965) >= 8
        assert _lre(b["f"], 330.285339234588) >= 8


def test_regression_plant_growth_dummies():
    """With the group as dummy variables the regression is Dobson's one-way ANOVA: F(2, 27) = 4.846,
    R2 = 3.76634 / 14.25843; the coefficients are the published mean differences from the control group
    (trt1 -0.371, trt2 +0.494); with trt1 as the reference, trt2 - trt1 = 0.865."""
    df = pd.DataFrame({"w": PLANT, "g": ["ctrl"] * 10 + ["trt1"] * 10 + ["trt2"] * 10})
    for engine in ENGINES:
        _s, res = _run(engine, df, "w", ["g"])
        b = res["raw"]["blocks"][0]
        _close(b["f"], 4.846088, 5e-7, f"{engine} F")
        assert (b["df1"], b["df2"]) == (2, 27)
        _close(b["r2"], 3.76634 / 14.25843, 1e-6, f"{engine} R2")
        coef = {c["term"]: c for c in b["coefficients"]}
        _close(coef["(Intercept)"]["b"], 5.032, 1e-12, f"{engine} control mean")
        _close(coef["x1"]["b"], -0.371, 1e-12, f"{engine} trt1")
        _close(coef["x2"]["b"], 0.494, 1e-12, f"{engine} trt2")
        assert "Treatment: trt1 (vs ctrl)" not in results.render_text(res)
        assert "g: trt1 (vs ctrl)" in results.render_text(res)
        _s, res = _run(engine, df, "w", ["g"], reference={"g": "trt1"})
        coef = {c["term"]: c for c in res["raw"]["blocks"][0]["coefficients"]}
        _close(coef["x2"]["b"], 0.865, 1e-12, f"{engine} trt2 - trt1")


def test_regression_exact_fractions_and_blocks():
    """B, R2, F and the F of the change for two blocks in rational arithmetic (normal equations)."""
    x1 = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    x2 = [2, 1, 4, 3, 6, 5, 8, 9, 7, 10]
    x3 = [5, 3, 6, 2, 7, 1, 8, 4, 9, 2]
    y = [3, 4, 8, 6, 11, 9, 15, 14, 16, 18]

    def fit(cols):
        n = len(y)
        X = [[Fraction(1)] + [Fraction(c[i]) for c in cols] for i in range(n)]
        p = len(X[0])
        A = [[sum(X[i][a] * X[i][b] for i in range(n)) for b in range(p)] for a in range(p)]
        v = [sum(X[i][a] * y[i] for i in range(n)) for a in range(p)]
        for col in range(p):                      # Gauss-Jordan
            piv = next(r for r in range(col, p) if A[r][col] != 0)
            A[col], A[piv], v[col], v[piv] = A[piv], A[col], v[piv], v[col]
            for r in range(p):
                if r != col and A[r][col] != 0:
                    f = A[r][col] / A[col][col]
                    A[r] = [a - f * b for a, b in zip(A[r], A[col])]
                    v[r] -= f * v[col]
        b = [v[i] / A[i][i] for i in range(p)]
        e = [y[i] - sum(b[j] * X[i][j] for j in range(p)) for i in range(n)]
        my = Fraction(sum(y), n)
        r2 = 1 - sum(r * r for r in e) / sum((Fraction(t) - my) ** 2 for t in y)
        return b, r2
    b1, r2a = fit([x1])
    b2, r2b = fit([x1, x2, x3])
    n = 10
    f2 = (r2b / 3) / ((1 - r2b) / (n - 4))
    fch = ((r2b - r2a) / 2) / ((1 - r2b) / (n - 4))
    df = pd.DataFrame({"y": y, "x1": x1, "x2": x2, "x3": x3}, dtype=float)
    for engine in ENGINES:
        _s, res = _run(engine, df, "y", ["x1", "x2", "x3"], {n: "scale" for n in ("y", "x1", "x2", "x3")},
                       blocks=[["x1"], ["x2", "x3"]])
        m1, m2 = res["raw"]["blocks"]
        _close(m1["r2"], float(r2a), 1e-13, f"{engine} R2 block 1")
        _close(m2["r2"], float(r2b), 1e-13, f"{engine} R2 block 2")
        _close(m2["f"], float(f2), 1e-11 * float(f2), f"{engine} F")
        _close(m2["f_change"], float(fch), 1e-11 * float(fch), f"{engine} F change")
        assert (m2["df1_change"], m2["df2_change"]) == (2, 6)
        for c, want in zip(m2["coefficients"], b2):
            _close(c["b"], float(want), 1e-12 * max(1, abs(float(want))), f"{engine} B {c['term']}")
        _close(m1["coefficients"][1]["b"], float(b1[1]), 1e-12, f"{engine} B block 1")


def test_regression_hc3_and_diagnostics_by_hand():
    """HC3 standard errors, Breusch-Pagan (Koenker), Durbin-Watson and Cook's distance from their formulas."""
    rng = np.random.default_rng(11)
    n = 60
    x = rng.normal(size=(n, 2))
    y = 1 + x @ [0.5, -0.8] + rng.normal(size=n) * (1 + np.abs(x[:, 0]))
    df = pd.DataFrame({"y": y, "a": x[:, 0], "b": x[:, 1]})
    X = np.column_stack([np.ones(n), x])
    XtXi = np.linalg.inv(X.T @ X)
    bhat = XtXi @ X.T @ y
    e = y - X @ bhat
    h = np.einsum("ij,jk,ik->i", X, XtXi, X)
    se3 = np.sqrt(np.diag(XtXi @ (X.T * (e / (1 - h)) ** 2) @ X @ XtXi))
    e2 = e ** 2
    g = np.linalg.lstsq(X, e2, rcond=None)[0]
    r2a = 1 - ((e2 - X @ g) ** 2).sum() / ((e2 - e2.mean()) ** 2).sum()
    s2 = (e @ e) / (n - 3)
    r = e / np.sqrt(s2 * (1 - h))
    cooks = r ** 2 * h / (3 * (1 - h))
    for engine in ENGINES:
        _s, res = _run(engine, df, "y", ["a", "b"], robust=True)
        c = res["raw"]["blocks"][0]["coefficients"]
        for j in range(3):
            _close(c[j]["se_hc3"], se3[j], 1e-11, f"{engine} HC3 {j}")
        d = res["raw"]["diagnostics"]
        _close(d["bp_lm"], n * r2a, 1e-10, f"{engine} BP")
        _close(d["dw"], (np.diff(e) ** 2).sum() / (e @ e), 1e-12, f"{engine} DW")
        _close(d["cooks_max"], cooks.max(), 1e-12, f"{engine} Cook")
        assert d["n_cooks_large"] == int((cooks > 4 / n).sum())
        assert "HC3" in results.render_text(res)


def test_regression_engines_agree_and_edge_cases():
    rng = np.random.default_rng(5)
    n = 80
    df = pd.DataFrame({
        "y": rng.normal(50, 10, n),
        "a": rng.normal(size=n),
        "city": rng.choice(["Mostar", "Sarajevo", "Tuzla"], n),
        "code": rng.choice([1, 2, 3, 9], n).astype(float),        # 9 = user-missing
        "b": rng.normal(size=n),
    })
    df.loc[[2, 7, 30], "a"] = np.nan
    df.loc[5, "city"] = None
    raws = {}
    for engine in ENGINES:
        ds = Dataset(df, source={})
        ds.variable("code").measure = "nominal"
        ds.variable("code").missing_values = [9]
        ds.variable("code").value_labels = {1: "low", 2: "mid", 3: "high", 9: "no answer"}
        s = Session(engine=engine)
        s.dataset = ds
        for robust in (False, True):
            spec = REG.new_spec({"outcome": ["y"], "predictors": ["a", "city", "code", "b"]},
                                {"blocks": [["a"], ["city", "code"], ["b"]], "robust": robust,
                                 "reference": {"city": "Tuzla", "code": 2}, "ci_level": 0.9})
            res = s.add_and_run(spec).result
            raws[(engine, robust)] = res
            text = results.render_text(res)
            assert len(res["raw"]["blocks"]) == 3
            assert "city: Mostar (vs Tuzla)" in text and "code: low (vs mid)" in text
            assert "no answer" not in text
            assert res["raw"]["excluded"] == int((df["a"].isna() | df["city"].isna() | (df["code"] == 9)).sum())
            checks = s.check_assumptions(spec)
            assert any(c.title == "Multicollinearity" for c in checks)
    if len(ENGINES) == 2:
        for robust in (False, True):
            worst, diffs = compare(raws[("python", robust)]["raw"], raws[("r", robust)]["raw"], tolerances=REG.tolerances)
            assert not diffs, (robust, diffs[:5])


def test_regression_errors():
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.csv"))
    bad = [({"outcome": ["exam_score"], "predictors": []}, {}),
           ({"outcome": ["exam_score"], "predictors": ["exam_score"]}, {}),
           ({"outcome": ["exam_score"], "predictors": ["age", "age"]}, {}),
           ({"outcome": ["exam_score"], "predictors": ["age", "study_hours"]}, {"blocks": [["age"]]}),
           ({"outcome": ["exam_score"], "predictors": ["age"]}, {"blocks": [["age"], []]}),
           ({"outcome": ["exam_score"], "predictors": ["faculty"]}, {"reference": {"faculty": 9}}),
           ({"outcome": ["exam_score"], "predictors": ["age"]}, {"reference": {"faculty": 1}}),
           ({"outcome": ["faculty"], "predictors": ["age"]}, {})]
    for roles, opts in bad:
        try:
            REG.check_spec(REG.new_spec(roles, opts), s.dataset)
        except analyses.SpecError:
            continue
        raise AssertionError(f"accepted {roles} {opts}")
    df = pd.DataFrame({"y": [1.0, 2, 3, 4, 5, 7], "a": [1.0, 2, 3, 4, 5, 6], "b": [2.0, 4, 6, 8, 10, 12],
                       "c": [5.0] * 6})
    for engine in ENGINES:
        scale = {n: "scale" for n in df.columns}
        for preds, msg in ((["a", "b"], "collinear"), (["a", "c"], "collinear")):
            try:
                _run(engine, df, "y", preds, scale)
            except engines.EngineError as e:
                assert msg in str(e), str(e)
                continue
            raise AssertionError(f"{engine} accepted {preds}")
        try:
            _run(engine, df.iloc[:3], "y", ["a", "c"], scale)
        except engines.EngineError as e:
            assert "complete cases" in str(e), str(e)
        else:
            raise AssertionError(f"{engine} accepted 3 cases for 2 predictors")


def _script_results(language, s, item):
    code = s.script(item, language)
    with tempfile.TemporaryDirectory() as tmp:
        if language == "python":
            p = os.path.join(tmp, "s.py")
            with open(p, "w", encoding="utf-8") as f:
                f.write(code)
            with contextlib.redirect_stdout(io.StringIO()):
                g = runpy.run_path(p)
            return g["results"].to_dict("records")
        p, out = os.path.join(tmp, "s.R"), os.path.join(tmp, "out.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write(code)
        subprocess.run([engines.get_engine("r").rscript(), "--vanilla", "-e",
                        f"invisible(capture.output(source('{p.replace(os.sep, '/')}'))); "
                        f"jsonlite::write_json(results, '{out.replace(os.sep, '/')}', digits = NA)"],
                       check=True, capture_output=True)
        with open(out, encoding="utf-8") as f:
            return json.load(f)


def test_regression_scripts_reproduce_results():
    """The scripts use R's lm / anova / confint and statsmodels' formula interface."""
    try:
        import statsmodels  # noqa: F401
    except ImportError:
        return
    s = Session(engine="python", verify=HAVE_R)
    s.open_data(os.path.join(EX, "students.sav"))
    item = s.add_and_run(REG.new_spec({"outcome": ["exam_score"], "predictors": ["study_hours", "faculty", "age"]},
                                      {"blocks": [["study_hours"], ["faculty", "age"]], "reference": {"faculty": 2},
                                       "robust": True}))
    last = item.result["raw"]["blocks"][-1]
    for language in Session.script_languages(item):
        rows = _script_results(language, s, item)
        # the scripts order dummies with the factor's other terms; match the engine's terms by their B
        assert len(rows) == len(last["coefficients"])
        for c in last["coefficients"]:
            row = min(rows, key=lambda r: abs(r["b"] - c["b"]))
            for k in ("b", "se", "p", "ci_low", "ci_high", "se_hc3", "p_hc3"):
                tol = 1e-9 * max(1e-3, abs(c[k]), abs(c["b"]) if k.startswith("ci_") else 0)   # a limit near 0
                _close(c[k], row[k], tol, f"{language} {c['term']} {k}")
        _close(last["r2"], rows[0]["r2"], 1e-12, f"{language} R2")
        _close(last["f"], rows[0]["f"], 1e-10 * last["f"], f"{language} F")


def test_regression_golden(update=False):
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    item = s.add_and_run(REG.new_spec({"outcome": ["exam_score"], "predictors": ["study_hours", "age", "faculty", "gender"]},
                                      {"blocks": [["study_hours", "age"], ["faculty", "gender"]], "robust": True}))
    item.result["raw"].pop("cases")       # per-case values: checked by the other tests
    _check_golden("regression_students", item.result, update, REG.tolerances)


def test_predictors_with_many_categories():
    """An identifier is refused in both regressions; many or thin categories give a warning in step 4."""
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    for aid, y in (("regression_linear", "exam_score"), ("regression_logistic", "gender")):
        a = analyses.get(aid)
        try:
            s.check_assumptions(a.new_spec({"outcome": [y], "predictors": ["study_hours", "id"]}))
        except analyses.SpecError as e:
            assert "120 categories" in str(e) and "119 dummy" in str(e)
        else:
            raise AssertionError(f"{aid}: an ID was accepted as a predictor")
        checks = s.check_assumptions(a.new_spec({"outcome": [y], "predictors": ["study_hours", "faculty"]}))
        assert not [c for c in checks if c.title == "Many categories"]
    rng = np.random.default_rng(4)
    for n, k, warned in ((400, 25, True), (400, 20, False), (15, 8, True), (16, 8, False)):
        df = pd.DataFrame({"y": rng.normal(size=n), "e": np.arange(n) // 2 % 2 * 1.0,
                           "c": [f"c{i % k:02d}" for i in range(n)]})
        s.dataset = Dataset(df, source={})
        s.dataset.variable("y").measure = "scale"
        for aid, y in (("regression_linear", "y"), ("regression_logistic", "e")):
            checks = s.check_assumptions(analyses.get(aid).new_spec({"outcome": [y], "predictors": ["c"]}))
            assert bool([c for c in checks if c.title == "Many categories"]) == warned, (aid, n, k)


def test_a_case_alone_in_its_category():
    """Leverage 1: the standardized residual and Cook's distance are 0/0 and are left empty (not rounding noise),
    in both engines; HC3 is refused with an explanation; charts and the report still work."""
    from xmetrica import charts
    rng = np.random.default_rng(4)
    df = pd.DataFrame({"y": rng.normal(size=15), "c": [f"c{i % 8:02d}" for i in range(15)]})      # c07 once
    a = analyses.get("regression_linear")
    raws = []
    for engine in ["python"] + (["r"] if HAVE_R else []):
        s = Session(engine=engine)
        s.dataset = Dataset(df, source={})
        s.dataset.variable("y").measure = "scale"
        spec = a.new_spec({"outcome": ["y"], "predictors": ["c"]})
        assert [c for c in s.check_assumptions(spec) if c.title == "Cases fitted exactly"]
        item = s.add_and_run(spec)
        raw = item.result["raw"]
        raws.append(raw)
        assert raw["diagnostics"]["n_exact"] == 1 and raw["cases"]["leverage"][7] == 1
        assert raw["cases"]["cooks"][7] is None and raw["cases"]["std_resid"][7] is None
        assert raw["diagnostics"]["cooks_max"] > 0
        shown = charts.charts_for(item.result, spec, s.dataset)
        assert len(shown) >= 3 and not any("nan" in c.svg for c in shown)
        assert "nan" not in results.render_text(item.result)
        try:
            s.check_assumptions(a.new_spec({"outcome": ["y"], "predictors": ["c"]}, {"robust": True}))
        except engines.EngineError as e:
            assert "HC3" in str(e) and "alone in its category" in str(e)
        else:
            raise AssertionError("HC3 with leverage 1 was accepted")
    if len(raws) == 2:
        _worst, diffs = compare(raws[0], raws[1], tolerances=a.tolerances)
        assert not diffs, diffs[:5]
