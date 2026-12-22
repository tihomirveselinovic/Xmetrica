"""Tests for binary logistic regression.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import runpy
import subprocess
import tempfile

import numpy as np
import pandas as pd

from test_core import EX, HAVE_R, _check_golden, _close  # noqa: E402
from xmetrica import analyses, engines, results  # noqa: E402
from xmetrica.core import Session  # noqa: E402
from xmetrica.data import Dataset  # noqa: E402
from xmetrica.verify import compare  # noqa: E402

ENGINES = ["python"] + (["r"] if HAVE_R else [])
LOG = analyses.get("regression_logistic")

# Space shuttle launches before Challenger: temperature (F) and O-ring damage (Dalal, Fowlkes & Hoadley, 1989)
TEMP = [66, 70, 69, 68, 67, 72, 73, 70, 57, 63, 70, 78, 67, 53, 67, 75, 70, 81, 76, 79, 75, 76, 58]
DAMAGE = [0, 1, 0, 0, 0, 0, 0, 0, 1, 1, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 1, 0, 1]


def _run(engine, df, outcome, predictors, measures=None, **opts):
    ds = Dataset(df, source={})
    for name, m in (measures or {}).items():
        ds.variable(name).measure = m
    s = Session(engine=engine)
    s.dataset = ds
    spec = LOG.new_spec({"outcome": [outcome], "predictors": predictors}, opts)
    return s, spec, s.add_and_run(spec).result


def _challenger():
    return pd.DataFrame({"damage": DAMAGE, "temp": TEMP}, dtype=float)


def test_logistic_published_challenger():
    """Dalal et al. (1989): log odds of damage = 15.043 - 0.2322 temperature (SE 7.379 and 0.1082);
    deviance 20.315 on 21 df, null deviance 28.267. The standard errors at the converged estimates are
    7.3786364 and 0.1082365 (R's glm with its default tolerance stops one step earlier: 7.3786301)."""
    for engine in ENGINES:
        _s, _spec, res = _run(engine, _challenger(), "damage", ["temp"], {"temp": "scale"})
        b = res["raw"]["blocks"][0]
        c = {x["term"]: x for x in b["coefficients"]}
        _close(c["(Intercept)"]["b"], 15.0429016477, 1e-8, f"{engine} b0")
        _close(c["x1"]["b"], -0.2321627442, 1e-9, f"{engine} b1")
        _close(c["(Intercept)"]["se"], 7.379, 5e-4, f"{engine} se0 (published)")
        _close(c["x1"]["se"], 0.1082, 5e-5, f"{engine} se1 (published)")
        _close(c["(Intercept)"]["se"], 7.37863638, 1e-7, f"{engine} se0")
        _close(c["x1"]["se"], 0.10823652, 1e-8, f"{engine} se1")
        _close(b["deviance"], 20.3151926879, 1e-9, f"{engine} deviance")
        _close(res["raw"]["null_deviance"], 28.2671527343, 1e-9, f"{engine} null")
        _close(c["x1"]["or"], np.exp(-0.2321627442), 1e-9, f"{engine} OR")
        assert res["raw"]["events"] == 7 and not b["separation"]


def test_logistic_mle_high_precision():
    """The likelihood equations X'(y - p) = 0 solved by Newton's method with 40 digits (mpmath)."""
    import mpmath as mp
    mp.mp.dps = 40
    rng = np.random.default_rng(4)
    n = 60
    x1 = np.round(rng.normal(size=n), 2)
    x2 = rng.integers(0, 2, n).astype(float)
    y = (rng.random(n) < 1 / (1 + np.exp(-(0.3 + 0.9 * x1 - 0.7 * x2)))).astype(float)
    X = [[mp.mpf(1), mp.mpf(str(a)), mp.mpf(str(b))] for a, b in zip(x1, x2)]
    beta = mp.matrix([0, 0, 0])
    for _ in range(40):
        p = [1 / (1 + mp.e ** (-(row[0] * beta[0] + row[1] * beta[1] + row[2] * beta[2]))) for row in X]
        g = mp.matrix([sum(X[i][j] * (y[i] - p[i]) for i in range(n)) for j in range(3)])
        H = mp.matrix(3, 3)
        for j in range(3):
            for k in range(3):
                H[j, k] = sum(X[i][j] * X[i][k] * p[i] * (1 - p[i]) for i in range(n))
        beta = beta + mp.lu_solve(H, g)
    se = [mp.sqrt(mp.inverse(H)[j, j]) for j in range(3)]
    df = pd.DataFrame({"y": y, "a": x1, "b": x2})
    for engine in ENGINES:
        _s, _spec, res = _run(engine, df, "y", ["a", "b"], {"a": "scale", "b": "scale"})
        for j, c in enumerate(res["raw"]["blocks"][0]["coefficients"]):
            _close(c["b"], float(beta[j]), 1e-9 * max(1, abs(float(beta[j]))), f"{engine} b{j}")
            _close(c["se"], float(se[j]), 1e-8 * float(se[j]), f"{engine} se{j}")


def test_logistic_fit_measures_by_hand():
    """Pseudo R2 from the deviances, Hosmer-Lemeshow (deciles, as ResourceSelection) and the classification table."""
    rng = np.random.default_rng(9)
    n = 150
    x = rng.normal(size=n)
    y = (rng.random(n) < 1 / (1 + np.exp(-(0.2 + 1.1 * x)))).astype(float)
    df = pd.DataFrame({"y": y, "x": x})
    for engine in ENGINES:
        _s, _spec, res = _run(engine, df, "y", ["x"], {"x": "scale"}, cutoff=0.4)
        raw = res["raw"]
        b = raw["blocks"][0]
        d0, d1 = raw["null_deviance"], b["deviance"]
        _close(b["chi2"], d0 - d1, 1e-12, f"{engine} chi2")
        _close(b["cox_snell_r2"], 1 - np.exp((d1 - d0) / n), 1e-12, f"{engine} CS")
        _close(b["nagelkerke_r2"], (1 - np.exp((d1 - d0) / n)) / (1 - np.exp(-d0 / n)), 1e-12, f"{engine} N")
        _close(b["mcfadden_r2"], 1 - d1 / d0, 1e-12, f"{engine} McF")
        c = b["coefficients"]
        p = 1 / (1 + np.exp(-(c[0]["b"] + c[1]["b"] * x)))
        br = np.unique(np.quantile(p, np.linspace(0, 1, 11)))
        grp = pd.cut(p, br, include_lowest=True, right=True)
        g = pd.DataFrame({"y": y, "p": p, "g": grp}).groupby("g", observed=True)
        o1, e1, m = g["y"].sum(), g["p"].sum(), g["y"].count()
        hl = (((o1 - e1) ** 2 / e1) + (((m - o1) - (m - e1)) ** 2 / (m - e1))).sum()
        _close(raw["hosmer_lemeshow"]["chi2"], hl, 1e-8, f"{engine} HL")
        assert raw["hosmer_lemeshow"]["df"] == len(m) - 2
        pred = p >= 0.4
        cl = raw["classification"]
        assert (cl["obs1_pred1"], cl["obs0_pred1"]) == (int((pred & (y == 1)).sum()), int((pred & (y == 0)).sum()))


def test_logistic_engines_agree_and_edge_cases():
    rng = np.random.default_rng(12)
    n = 120
    df = pd.DataFrame({
        "result": rng.choice(["fail", "pass"], n),
        "hours": rng.normal(10, 3, n),
        "city": rng.choice(["Mostar", "Sarajevo", "Tuzla"], n),
        "age": rng.normal(21, 2, n),
    })
    df.loc[[1, 5], "hours"] = np.nan
    df.loc[9, "result"] = None
    raws = {}
    for engine in ENGINES:
        s, spec, res = _run(engine, df, "result", ["hours", "city", "age"], {"hours": "scale", "age": "scale"},
                            blocks=[["hours"], ["city", "age"]], event="fail", reference={"city": "Tuzla"},
                            ci_level=0.9)
        raws[engine] = res
        text = results.render_text(res)
        assert "event = 'fail'" in text and "city: Mostar (vs Tuzla)" in text and "90% CI" in text
        assert len(res["raw"]["blocks"]) == 2 and res["raw"]["excluded"] == 3
        assert res["raw"]["events"] == int((df["result"] == "fail")[df["hours"].notna()].sum())
        checks = s.check_assumptions(spec)
        assert any(c.title == "Separation" and c.status == "ok" for c in checks)
    if len(ENGINES) == 2:
        worst, diffs = compare(raws["python"]["raw"], raws["r"]["raw"], tolerances=LOG.tolerances)
        assert not diffs, diffs[:5]


def test_logistic_separation():
    """A predictor that splits the outcome perfectly: detected, named, no coefficients."""
    df = pd.DataFrame({"y": [0, 0, 0, 0, 1, 1, 1, 1, 0, 1.0], "x": [1, 2, 3, 4, 5, 6, 7, 8, 2.5, 9.0],
                       "g": ["a", "a", "b", "b", "c", "c", "c", "c", "a", "c"]})
    for engine in ENGINES:
        for preds in (["x"], ["g"]):
            s, spec, res = _run(engine, df, "y", preds, {"x": "scale"})
            assert res["raw"]["blocks"][-1]["separation"]
            assert "coefficients" not in res["raw"]["blocks"][-1]
            assert any("separation" in w for w in res["warnings"]), res["warnings"]
            assert any(("x" in w if preds == ["x"] else "g: c" in w) for w in res["warnings"]), res["warnings"]
            assert not any(t["id"] == "coefficients" and t["rows"] for t in res["tables"])


def test_logistic_spec_errors():
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    for roles, opts in (({"outcome": ["faculty"], "predictors": ["age"]}, {}),            # three categories
                        ({"outcome": ["gender"], "predictors": ["age"]}, {"event": 7}),
                        ({"outcome": ["gender"], "predictors": ["age"]}, {"cutoff": 1.5}),
                        ({"outcome": ["gender"], "predictors": ["gender"]}, {}),
                        ({"outcome": ["gender"], "predictors": []}, {})):
        try:
            LOG.check_spec(LOG.new_spec(roles, opts), s.dataset)
        except analyses.SpecError:
            continue
        raise AssertionError(f"accepted {roles} {opts}")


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


def test_logistic_scripts_reproduce_results():
    """The scripts use R's glm and statsmodels' formula interface."""
    try:
        import statsmodels  # noqa: F401
    except ImportError:
        return
    s = Session(engine="python", verify=HAVE_R)
    s.open_data(os.path.join(EX, "students.sav"))
    item = s.add_and_run(LOG.new_spec({"outcome": ["gender"], "predictors": ["study_hours", "faculty", "exam_score"]},
                                      {"blocks": [["study_hours"], ["faculty", "exam_score"]],
                                       "reference": {"faculty": 3}, "event": 1}))
    last = item.result["raw"]["blocks"][-1]
    for language in Session.script_languages(item):
        rows = _script_results(language, s, item)
        assert len(rows) == len(last["coefficients"])
        for c in last["coefficients"]:
            row = min(rows, key=lambda r: abs(r["b"] - c["b"]))
            for k in ("b", "se", "p", "or", "or_ci_low", "or_ci_high"):
                _close(c[k], row[k], 1e-7 * max(1e-3, abs(c[k])), f"{language} {c['term']} {k}")
        _close(last["chi2"], rows[0]["chi2"], 1e-8, f"{language} chi2")
        _close(last["nagelkerke_r2"], rows[0]["nagelkerke_r2"], 1e-9, f"{language} Nagelkerke")


def test_logistic_golden(update=False):
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    item = s.add_and_run(LOG.new_spec({"outcome": ["gender"], "predictors": ["study_hours", "age", "faculty"]},
                                      {"blocks": [["study_hours", "age"], ["faculty"]]}))
    _check_golden("logistic_students", item.result, update, LOG.tolerances)
