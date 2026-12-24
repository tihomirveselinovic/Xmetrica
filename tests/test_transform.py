"""Tests for data transformations (recode, reverse, compute, scale scores, select cases).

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
from fractions import Fraction

import numpy as np
import pandas as pd

from test_core import EX, HAVE_R, _close  # noqa: E402
from xmetrica import analyses, engines, transform as T  # noqa: E402
from xmetrica.core import Session  # noqa: E402
from xmetrica.data import Dataset  # noqa: E402

NAN = float("nan")


def _ds():
    df = pd.DataFrame({
        "a": [1.0, 2, 3, NAN, 5, 9],
        "b": [2.0, NAN, 6, 8, 10, 12],
        "city": ["Mostar", "Tuzla", None, "Mostar", "Sarajevo", "Tuzla"],
        "q1": [1.0, 2, 3, 4, 5, 9], "q2": [5.0, 4, NAN, 2, 1, 3], "q3": [2.0, 2, 3, NAN, NAN, 4],
    })
    ds = Dataset(df, source={})
    ds.variable("a").missing_values = [9]
    ds.variable("q1").missing_values = [9]
    return ds


def _eq(got, want):
    got, want = list(got), list(want)
    assert len(got) == len(want), (got, want)
    for g, w in zip(got, want):
        assert (np.isnan(g) and np.isnan(w)) or abs(g - w) < 1e-12, (got, want)


def test_expressions():
    ds = _ds()
    _eq(T.evaluate("(a + b) / 2", ds), [1.5, NAN, 4.5, NAN, 7.5, NAN])            # 9 is a missing code
    _eq(T.evaluate("a ^ 2 - -1", ds), [2, 5, 10, NAN, 26, NAN])
    _eq(T.evaluate("b / (a - 1)", ds), [NAN, NAN, 3, NAN, 2.5, NAN])               # division by 0: missing
    _eq(T.evaluate("mean(a, b)", ds), [1.5, NAN, 4.5, NAN, 7.5, NAN])
    _eq(T.evaluate("sum(a, b, 1)", ds), [4, NAN, 10, NAN, 16, NAN])
    _eq(T.evaluate("min(a, b)", ds), [1, NAN, 3, NAN, 5, NAN])
    _eq(T.evaluate("round(b / 4, 1)", ds), [0.5, NAN, 1.5, 2, 2.5, 3])
    _eq(T.evaluate("round(2.5) + round(-2.5)", ds), [0] * 6)                     # half away from zero
    _eq(T.evaluate("missing(a) + missing(city)", ds), [0, 0, 1, 1, 0, 1])
    _eq(T.evaluate('city == "Tuzla"', ds), [0, 1, NAN, 0, 0, 1])
    _eq(T.evaluate('v("city") != "Tuzla"', ds), [1, 0, NAN, 1, 1, 0])
    _eq(T.evaluate("1 < a <= 3", ds), [0, 1, 1, NAN, 0, NAN])
    _eq(T.evaluate("log(exp(b))", ds), [2, NAN, 6, 8, 10, 12])
    z = T.evaluate("z(b)", ds)
    bb = pd.Series([2.0, NAN, 6, 8, 10, 12])
    _eq(z, (bb - bb.mean()) / bb.std(ddof=1))
    # three-valued logic as in R: FALSE & NA = FALSE, TRUE | NA = TRUE
    _eq(T.evaluate("a > 2 and b > 5", ds), [0, 0, 1, NAN, 1, NAN])
    _eq(T.evaluate("a > 2 or b > 5", ds), [0, NAN, 1, 1, 1, 1])
    _eq(T.evaluate("not a > 2", ds), [1, 1, 0, NAN, 0, NAN])
    for bad in ["import os", "__import__('os')", "a.real", "open('x')", "x if a else b", "[a]", "a + 'x'",
                "city < 'b'", "nosuch * 2", "round(a, b)", "log(a, b)", "{a: 1}", "a @ b", "a // b", "a % b",
                "", 'v(city)', "True", "f'{a}'"]:
        try:
            T.evaluate(bad, ds)
        except T.TransformError:
            continue
        raise AssertionError(f"accepted: {bad!r}")
    assert T.variables_used('mean(a, v("q 1")) + missing(b)') == ["a", "q 1", "b"]


def test_steps():
    ds = _ds()
    r = T.apply_step({"type": "recode", "source": "q2", "target": "q2g", "else": "missing",
                      "rules": [{"old": {"range": [None, 2]}, "new": 1}, {"old": {"range": [3, 4]}, "new": 2},
                                {"old": {"missing": True}, "new": 0}]}, ds)
    _eq(r.numeric_column("q2g"), [NAN, 2, 0, 1, 1, 2])          # 5 is in no rule: missing
    r = T.apply_step({"type": "recode", "source": "q2", "target": "q2", "else": "copy",
                      "rules": [{"old": {"value": 5}, "new": None}, {"old": {"value": 5}, "new": 7}]}, ds)
    _eq(r.numeric_column("q2"), [NAN, 4, NAN, 2, 1, 3])         # the first rule that matches wins
    r = T.apply_step({"type": "recode", "source": "city", "target": "city_n", "else": "missing",
                      "rules": [{"old": {"value": "Mostar"}, "new": 1}, {"old": {"value": "Tuzla"}, "new": 2}]}, ds)
    _eq(r.numeric_column("city_n"), [1, 2, NAN, 1, NAN, 2])
    r = T.apply_step({"type": "reverse", "variables": ["q1", "q2"], "min": 1, "max": 5, "suffix": "_r"}, ds)
    _eq(r.numeric_column("q1_r"), [5, 4, 3, 2, 1, NAN])          # 9 is a missing code of q1
    _eq(r.numeric_column("q2_r"), [1, 2, NAN, 4, 5, 3])
    r = T.apply_step({"type": "reverse", "variables": ["q2"], "min": 1, "max": 5, "suffix": ""}, ds)
    _eq(r.numeric_column("q2"), [1, 2, NAN, 4, 5, 3])
    r = T.apply_step({"type": "scale", "target": "s", "items": ["q1", "q2", "q3"], "method": "mean", "min_items": 2}, ds)
    _eq(r.numeric_column("s"), [8 / 3, 8 / 3, 3, 3, 3, 3.5])
    r = T.apply_step({"type": "scale", "target": "s", "items": ["q1", "q2", "q3"], "method": "sum", "min_items": 3}, ds)
    _eq(r.numeric_column("s"), [8, 8, NAN, NAN, NAN, NAN])
    r = T.apply_step({"type": "filter", "expression": "b > 4"}, ds)
    assert r.n_cases == 4 and r.source["filters"] == ["b > 4"]
    errors = [{"type": "compute", "target": "a", "expression": "b"},           # exists
              {"type": "compute", "target": "1x", "expression": "b"},
              {"type": "compute", "target": "x", "expression": "b +"},
              {"type": "recode", "source": "a", "target": "x", "rules": []},
              {"type": "recode", "source": "a", "target": "x", "rules": [{"old": {"range": [5, 1]}, "new": 1}]},
              {"type": "reverse", "variables": ["q1"], "min": 5, "max": 1},
              {"type": "reverse", "variables": ["city"], "min": 1, "max": 5},
              {"type": "scale", "target": "s", "items": ["q1"]},
              {"type": "scale", "target": "s", "items": ["q1", "q2"], "min_items": 3},
              {"type": "filter", "expression": "nosuch > 1"},
              {"type": "nothing"}]
    for st in errors:
        try:
            T.apply_step(st, ds)
        except T.TransformError:
            continue
        raise AssertionError(f"accepted {st}")


def test_cronbach_alpha_exact():
    items = {"i1": [1, 2, 3, 4, 5, 3], "i2": [2, 2, 4, 4, 5, 2], "i3": [1, 3, 3, 5, 4, 3]}
    ds = Dataset(pd.DataFrame(items, dtype=float), source={})
    cols = [[Fraction(x) for x in v] for v in items.values()]
    n = 6

    def var(x):
        m = sum(x) / n
        return sum((v - m) ** 2 for v in x) / (n - 1)
    total = [sum(c[i] for c in cols) for i in range(n)]
    want = Fraction(3, 2) * (1 - sum(var(c) for c in cols) / var(total))
    alpha, used = T.cronbach_alpha(ds, ["i1", "i2", "i3"])
    _close(alpha, float(want), 1e-14, "alpha")
    assert used == 6


def test_session_steps_project_and_results():
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    n0 = s.dataset.n_cases
    s.add_step({"type": "compute", "target": "hours2", "expression": "study_hours * 2", "label": "Double hours"})
    s.add_step({"type": "filter", "expression": "faculty != 3"})
    assert s.dataset.n_cases < n0 and s.dataset.variable("hours2").label == "Double hours"
    try:
        s.remove_step(0)                       # the filter does not need it, so this works
    except T.TransformError:
        raise AssertionError("remove failed")
    s.add_step({"type": "compute", "target": "hours2", "expression": "study_hours * 2"})
    s.add_step({"type": "compute", "target": "hours4", "expression": "hours2 * 2"})
    try:
        s.remove_step(1)                       # hours4 needs hours2
    except T.TransformError as e:
        assert "hours2" in str(e)
    else:
        raise AssertionError("removing a needed step was accepted")
    var = s.dataset.variable("hours4")
    var.measure, var.label = "scale", "Four times"
    s.update_variable(var)
    item = s.add_and_run(analyses.get("descriptives").new_spec({"variables": ["hours4", "study_hours"]}))
    assert any("Selected cases: faculty != 3" in n for n in item.result["notes"])
    raw = item.result["raw"]
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "p.xmetrica")
        import shutil
        shutil.copy(os.path.join(EX, "students.sav"), tmp)
        s.dataset.source["file"] = s.base.source["file"] = os.path.join(tmp, "students.sav")
        s.save(path)
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        assert [st["type"] for st in d["data"]["steps"]] == ["filter", "compute", "compute"]
        s2 = Session.load(path)
        assert s2.dataset.variable("hours4").label == "Four times" and s2.dataset.n_cases == s.dataset.n_cases
        r2 = s2.run_spec(s2.plan[0].spec)["raw"]
        assert json.dumps(r2, sort_keys=True) == json.dumps(raw, sort_keys=True)
    # the cache of step 4 knows about the steps
    k1 = s._cache_key({"x": 1}, engines.get_engine("python"))
    s.add_step({"type": "filter", "expression": "age > 19"})
    assert s._cache_key({"x": 1}, engines.get_engine("python")) != k1


def _script_data(language, s, item, names):
    """Run an analysis script and return the named columns of its `data` after the transformations."""
    code = s.script(item, language)
    with tempfile.TemporaryDirectory() as tmp:
        if language == "python":
            p = os.path.join(tmp, "s.py")
            with open(p, "w", encoding="utf-8") as f:
                f.write(code)
            with contextlib.redirect_stdout(io.StringIO()):
                g = runpy.run_path(p)
            return {n: g["data"][n].astype(float).tolist() for n in names}
        p, out = os.path.join(tmp, "s.R"), os.path.join(tmp, "out.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write(code)
        cols = ", ".join(f'"{n}"' for n in names)
        subprocess.run([engines.get_engine("r").rscript(), "--vanilla", "-e",
                        f"invisible(capture.output(source('{p.replace(os.sep, '/')}'))); "
                        f"d <- lapply(data[, c({cols})], as.numeric); "
                        f"jsonlite::write_json(d, '{out.replace(os.sep, '/')}', digits = NA, na = 'null')"],
                       check=True, capture_output=True)
        with open(out, encoding="utf-8") as f:
            d = json.load(f)
        return {n: [NAN if v is None else v for v in d[n]] for n in names}


def test_transform_scripts_reproduce_data():
    """The R and Python scripts repeat the steps and get the same values, case by case."""
    s = Session(engine="python", verify=HAVE_R)
    s.open_data(os.path.join(EX, "students.sav"))
    steps = [{"type": "recode", "source": "satisfaction", "target": "sat3", "else": "missing",
              "rules": [{"old": {"range": [None, 2]}, "new": 1}, {"old": {"value": 3}, "new": 2},
                        {"old": {"range": [4, None]}, "new": 3}]},
             {"type": "reverse", "variables": ["satisfaction"], "min": 1, "max": 5, "suffix": "_r"},
             {"type": "compute", "target": "mix", "expression": "round(z(exam_score) + log(study_hours + 1) ^ 2 / 3, 2)"},
             {"type": "compute", "target": "flag", "expression": "exam_score > 60 and (gender == 1 or missing(study_hours))"},
             {"type": "scale", "target": "sc", "items": ["satisfaction_r", "sat3", "flag"], "method": "sum",
              "min_items": 2},
             {"type": "filter", "expression": "not missing(mix) and age >= 19"}]
    for st in steps:
        s.add_step(st)
    names = ["sat3", "satisfaction_r", "mix", "flag", "sc"]
    item = s.add_and_run(analyses.get("descriptives").new_spec({"variables": names}))
    want = {n: s.dataset.numeric_column(n).tolist() for n in names}
    for language in Session.script_languages(item):
        got = _script_data(language, s, item, names)
        for n in names:
            assert len(got[n]) == len(want[n]), (language, n, len(got[n]), len(want[n]))
            for g, w in zip(got[n], want[n]):
                assert (np.isnan(g) and np.isnan(w)) or abs(g - w) < 1e-9, (language, n, g, w)


def test_change_a_step_and_data_before_it():
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    s.add_step({"type": "compute", "target": "h2", "expression": "study_hours * 2", "label": "Twice"})
    s.add_step({"type": "compute", "target": "h4", "expression": "h2 * 2"})
    s.update_variable(_relabel(s.dataset.variable("h2"), "edited by hand"))
    assert "h2" not in s.dataset_before(0) and "h2" in s.dataset_before(1) and "h4" not in s.dataset_before(1)
    s.replace_step(0, {"type": "compute", "target": "h2", "expression": "study_hours * 3", "label": "Three times"})
    x, h4 = s.dataset.numeric_column("study_hours"), s.dataset.numeric_column("h4")
    assert np.allclose(h4.dropna(), (x * 6).dropna())
    assert s.dataset.variable("h2").label == "Three times"           # the new label, not the old hand edit
    try:                                                             # h4 needs h2: renaming it is refused
        s.replace_step(0, {"type": "compute", "target": "other", "expression": "study_hours"})
    except T.TransformError:
        pass
    else:
        raise AssertionError("a change that breaks a later step was accepted")
    assert s.steps[0]["target"] == "h2" and "h4" in s.dataset


def _relabel(var, label):
    import dataclasses
    return dataclasses.replace(var, label=label)


def test_save_data_csv_and_excel():
    from openpyxl import load_workbook
    from xmetrica.data import read_data
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    s.add_step({"type": "filter", "expression": "faculty != 3"})
    s.add_step({"type": "scale", "target": "sc", "items": ["age", "study_hours"], "method": "mean",
                "min_items": 2, "measure": "scale"})
    ds = s.dataset
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "d.csv")
        n = s.save_data(p)
        assert n == {"cases": ds.n_cases, "variables": len(ds.variables)}
        with open(p, "rb") as f:
            raw = f.read()
        assert raw.startswith(b"\xef\xbb\xbf") and b"\r" not in raw
        assert raw.splitlines()[1].split(b",")[1] in (b"1", b"2")          # whole numbers without ".0"
        back = read_data(p)
        assert back.n_cases == ds.n_cases and back.names == ds.names
        for v in ("exam_score", "sc", "satisfaction"):
            a, b = ds.numeric_column(v).to_numpy(), back.numeric_column(v).to_numpy()
            assert np.allclose(a, b, equal_nan=True), v
        assert 99 not in back.numeric_column("satisfaction").tolist()        # missing code -> empty cell
        p = os.path.join(tmp, "d.xlsx")
        s.save_data(p)
        back = read_data(p)
        assert back.n_cases == ds.n_cases and back.names == ds.names
        assert np.allclose(ds.numeric_column("sc"), back.numeric_column("sc"), equal_nan=True)
        wb = load_workbook(p)
        rows = {r[0]: r for r in wb["Variables"].iter_rows(min_row=2, values_only=True)}
        assert "Economics" in rows["faculty"][3] and rows["satisfaction"][4] == "99" and "1 = Economics" in rows["faculty"][3]
        try:
            s.save_data(os.path.join(tmp, "d.sav"))
        except Exception as e:
            assert "csv or .xlsx" in str(e)
        else:
            raise AssertionError("an unsupported format was written")
