"""Tests of the core, the engines and the scripts.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
import tempfile
from fractions import Fraction

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from xmetrica import analyses, engines, results  # noqa: E402
from xmetrica.cli import main as cli_main  # noqa: E402
from xmetrica.core import Session  # noqa: E402
from xmetrica.data import Dataset, read_data  # noqa: E402
from xmetrica.selftest import compare_raw, run_selftest  # noqa: E402

EX = os.path.join(ROOT, "examples")
GOLDEN = os.path.join(ROOT, "tests", "golden")
DESC = analyses.get("descriptives")
HAVE_R = engines.get_engine("r").available()[0]


def _raw(engine, frame, cols, **opts):
    spec = DESC.new_spec({"variables": cols}, opts)
    return engines.get_engine(engine).run("descriptives", frame, DESC.options(spec), spec["roles"])


# ---------------------------------------------------------------- accuracy
def test_selftest():
    ok, report = run_selftest()
    assert ok, report


def test_against_exact_fractions():
    """A third, independent computation in exact rational arithmetic."""
    x = [2, 4, 4, 4, 5, 5, 7, 9, 12, 1.5]
    n = len(x)
    fx = [Fraction(v) for v in x]
    mean = sum(fx) / n
    dev = [v - mean for v in fx]
    m2 = sum(d ** 2 for d in dev) / n
    m3 = sum(d ** 3 for d in dev) / n
    m4 = sum(d ** 4 for d in dev) / n
    var = sum(d ** 2 for d in dev) / (n - 1)
    g1 = float(m3) / float(m2) ** 1.5
    skew = np.sqrt(n * (n - 1)) / (n - 2) * g1
    kurt = ((n + 1) * float(m4 / m2 ** 2 - 3) + 6) * (n - 1) / ((n - 2) * (n - 3))
    frame = pd.DataFrame({"x": x})
    for eng in ["python"] + (["r"] if HAVE_R else []):
        item = _raw(eng, frame, ["x"])["variables"][0]
        assert abs(item["mean"] - float(mean)) < 1e-14, (eng, item["mean"])
        assert abs(item["variance"] - float(var)) < 1e-12, (eng, item["variance"])
        assert abs(item["skewness"] - skew) < 1e-12, (eng, item["skewness"])
        assert abs(item["kurtosis"] - kurt) < 1e-12, (eng, item["kurtosis"])
        # sorted: 1.5 2 4 4 4 5 5 7 9 12 ; type 6: position (n+1)p = 2.75 -> 2 + .75*(4-2) = 3.5
        assert abs(item["p25"] - 3.5) < 1e-12, (eng, item["p25"])
        # type 7: position 1+(n-1)p = 3.25 -> 4
        item7 = _raw(eng, frame, ["x"], percentile_method="linear")["variables"][0]
        assert abs(item7["p25"] - 4.0) < 1e-12, (eng, item7["p25"])


def test_engines_agree_edge_cases():
    if not HAVE_R:
        print("   (R not available - skipped)")
        return
    rng = np.random.default_rng(1)
    frame = pd.DataFrame({
        "normal": rng.normal(50, 10, 200),
        "skewed": rng.exponential(3, 200),
        "negative": rng.normal(-1e6, 0.5, 200),
        "with_missing": np.where(rng.random(200) < 0.2, np.nan, rng.integers(1, 6, 200)),
        "constant": np.full(200, 7.0),
        "one_value": [3.0] + [np.nan] * 199,
        "two_values": [3.0, 5.0] + [np.nan] * 198,
        "three_values": [3.0, 5.0, 11.0] + [np.nan] * 197,
        "empty": [np.nan] * 200,
    })
    cols = list(frame.columns)
    for method in ("weighted", "linear"):
        a, b = _raw("python", frame, cols, percentile_method=method), _raw("r", frame, cols, percentile_method=method)
        diffs = compare_raw(a, b, tol=1e-10)
        assert not diffs, diffs[:10]
    one = frame[["with_missing"]]   # a one-column data file writes missing values as ""
    assert not compare_raw(_raw("python", one, ["with_missing"]), _raw("r", one, ["with_missing"]), tol=1e-10)
    const = _raw("python", frame, ["constant"])["variables"][0]
    assert const["sd"] == 0 and const["skewness"] is None
    empty = _raw("python", frame, ["empty"])["variables"][0]
    assert empty["n"] == 0 and empty["missing"] == 200 and "mean" not in empty


# ---------------------------------------------------------------- data
def test_read_csv_semicolon_decimal_comma():
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "d.csv")
        with open(p, "w", encoding="cp1250") as f:
            f.write("ime;visina;težina\nŠemsa;1,72;61,5\nĐorđe;1,85;\nČedo;1,79;80\n")
        ds = read_data(p)
        assert ds.source["options"]["sep"] == ";" and ds.source["options"]["decimal"] == ","
        assert ds.source["options"]["encoding"] == "cp1250"
        assert ds.names == ["ime", "visina", "težina"]
        assert ds.variable("ime").type == "string"
        assert abs(ds.numeric_column("visina").mean() - (1.72 + 1.85 + 1.79) / 3) < 1e-12
        assert ds.numeric_column("težina").isna().sum() == 1


def test_read_spss_user_missing_and_labels():
    ds = read_data(os.path.join(EX, "students.sav"))
    v = ds.variable("satisfaction")
    assert v.measure == "ordinal" and v.label.startswith("Satisfaction") and 99 in v.missing_values
    assert ds.numeric_column("satisfaction").max() == 5
    assert ds.variable("faculty").value_labels[1] == "Economics"


def test_read_excel_matches_csv():
    csv = read_data(os.path.join(EX, "students.csv"))
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "s.xlsx")
        csv.frame.to_excel(p, index=False)
        xl = read_data(p)
        pd.testing.assert_frame_equal(csv.frame, xl.frame, check_dtype=False)


def test_measure_guess():
    ds = Dataset(pd.DataFrame({"g": [1, 2, 1, 2], "x": [1.5, 2.2, 3.1, 4.0], "s": list("abab")}))
    assert [v.measure for v in ds.variables] == ["nominal", "scale", "nominal"]


# ---------------------------------------------------------------- session, project, scripts
def test_project_roundtrip():
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    v = s.dataset.variable("age")
    v.label = "Age in years"
    s.update_variable(v)
    s.add_and_run(DESC.new_spec({"variables": ["age", "exam_score"]}))
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "sub", "p.xmetrica")
        os.makedirs(os.path.dirname(p))
        s.save(p)
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        assert not os.path.isabs(d["data"]["file"])
        s2 = Session.load(p)
        assert s2.dataset.variable("age").label == "Age in years"
        assert 99 in s2.dataset.variable("satisfaction").missing_values
        assert len(s2.plan) == 1 and s2.plan[0].result["raw"] == s.plan[0].result["raw"]
        s2.run_all()
        assert not compare_raw(s2.plan[0].result["raw"], s.plan[0].result["raw"])


def test_engine_fallback_note():
    class NoR(engines.REngine):
        def available(self):
            return False, "R was not found."
    saved = engines.ENGINES["r"]
    engines.ENGINES["r"] = NoR()
    try:
        s = Session(engine="r")
        s.open_data(os.path.join(EX, "students.csv"))
        item = s.add_and_run(DESC.new_spec({"variables": ["age"]}))
        assert item.result["engine"]["name"] == "python"
        assert "Python was used instead" in item.result["notes"][0]
    finally:
        engines.ENGINES["r"] = saved


def test_spec_errors():
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.csv"))
    for spec in (DESC.new_spec({"variables": []}), DESC.new_spec({"variables": ["nope"]}),
                 DESC.new_spec({"variables": ["age"]}, {"percentile_method": "x"})):
        try:
            s.run_spec(spec)
        except analyses.SpecError:
            continue
        raise AssertionError(f"no error for {spec}")


def _script_numbers(language, s, item):
    code = s.script(item, language)
    with tempfile.TemporaryDirectory() as tmp:
        if language == "python":
            p = os.path.join(tmp, "s.py")
            with open(p, "w", encoding="utf-8") as f:
                f.write(code)
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                g = runpy.run_path(p)
            return g["results"].to_dict("records")
        p = os.path.join(tmp, "s.R")
        out = os.path.join(tmp, "out.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write(code)
        rs = engines.get_engine("r").rscript()
        subprocess.run([rs, "--vanilla", "-e",
                        f"source('{p.replace(os.sep, '/')}'); jsonlite::write_json(results, '{out.replace(os.sep, '/')}', digits = NA)"],
                       check=True, capture_output=True)
        with open(out, encoding="utf-8") as f:
            return json.load(f)


def test_script_only_for_engine_used():
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.csv"))
    item = s.add_and_run(DESC.new_spec({"variables": ["age"]}))
    assert Session.script_languages(item) == ["python"]
    assert "import pandas" in s.script(item)
    try:
        s.script(item, "r")
    except analyses.SpecError as e:
        assert "computed with Python" in str(e)
    else:
        raise AssertionError("an R script was made for a Python result")


def test_scripts_reproduce_results():
    for data in ("students.sav", "students.csv"):
        s = Session(engine="python", verify=HAVE_R)
        s.open_data(os.path.join(EX, data))
        for method in ("weighted", "linear"):
            item = s.add_and_run(DESC.new_spec({"variables": ["age", "study_hours", "exam_score", "satisfaction"]},
                                               {"percentile_method": method}))
            engine_rows = item.result["raw"]["variables"]
            for language in ["python"] + (["r"] if HAVE_R else []):
                rows = _script_numbers(language, s, item)
                for e, r in zip(engine_rows, rows):
                    for k in ("n", "missing", "mean", "sd", "median", "p25", "p75", "skewness", "kurtosis",
                              "se_skewness", "se_kurtosis", "min", "max", "sum"):
                        assert abs(e[k] - r[k]) <= 1e-9 * max(1, abs(e[k])), (data, method, language, e["name"], k, e[k], r[k])


def test_cli():
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "r.json")
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli_main(["describe", os.path.join(EX, "students.csv"), "age", "--engine", "python", "--json"])
        assert code == 0
        res = json.loads(buf.getvalue())
        assert res["raw"]["variables"][0]["n"] == 120
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert cli_main(["describe", os.path.join(EX, "students.csv"), "nope", "--engine", "python"]) == 2
        assert "nope" in err.getvalue()


# ---------------------------------------------------------------- golden results (layout and numbers)
def _stable(res):
    d = json.loads(json.dumps(res))
    d.pop("created", None)
    d.pop("engine", None)
    return d


def test_golden(update=False):
    cases = {
        "descriptives_students_sav_weighted": ("students.sav", ["age", "study_hours", "exam_score", "satisfaction"], "weighted"),
        "descriptives_students_csv_linear": ("students.csv", ["age", "study_hours", "exam_score"], "linear"),
    }
    for name, (data, cols, method) in cases.items():
        s = Session(engine="python")
        s.open_data(os.path.join(EX, data))
        item = s.add_and_run(DESC.new_spec({"variables": cols}, {"percentile_method": method}))
        got = _stable(item.result)
        text = results.render_text(item.result)
        path = os.path.join(GOLDEN, name + ".json")
        tpath = os.path.join(GOLDEN, name + ".txt")
        os.makedirs(GOLDEN, exist_ok=True)
        if update or not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(got, f, indent=1, ensure_ascii=False)
            with open(tpath, "w", encoding="utf-8") as f:
                f.write(text.split("\n", 3)[3])   # without the engine line
            continue
        with open(path, encoding="utf-8") as f:
            want = json.load(f)
        diffs = compare_raw(got["raw"], want["raw"], tol=1e-12)
        assert not diffs, (name, diffs[:5])
        got["raw"] = want["raw"] = None
        assert got == want, name
        with open(tpath, encoding="utf-8") as f:
            assert text.split("\n", 3)[3] == f.read(), name


# ---------------------------------------------------------------- checking with the second engine
def test_verify_with_second_engine():
    s = Session(engine="python", verify=True)
    s.open_data(os.path.join(EX, "students.sav"))
    item = s.add_and_run(DESC.new_spec({"variables": ["age", "exam_score"]}))
    ver = item.result["verification"]
    if HAVE_R:
        assert ver["status"] == "agree", ver
        assert ver["max_relative_difference"] < 1e-12
        assert "give the same numbers" in results.render_text(item.result)
    else:
        assert ver["status"] == "skipped"
    # a wrong number in one engine must be caught
    from xmetrica.engines import python_engine
    original = python_engine.ANALYSES["descriptives"]

    def wrong(frame, options, roles):
        raw = original(frame, options, roles)
        raw["variables"][0]["sd"] *= 1.001
        return raw
    if HAVE_R:
        s2 = Session(engine="r", verify=True)
        s2.open_data(os.path.join(EX, "students.sav"))
        python_engine.ANALYSES["descriptives"] = wrong
        try:
            ver = s2.add_and_run(DESC.new_spec({"variables": ["age"]})).result["verification"]
        finally:
            python_engine.ANALYSES["descriptives"] = original
        assert ver["status"] == "disagree" and "sd" in ver["differences"][0], ver
    # scripts only for the engines that computed the result
    assert Session.script_languages(item) == (["python", "r"] if HAVE_R else ["python"])
    # without the option nothing is checked
    s3 = Session(engine="python")
    s3.open_data(os.path.join(EX, "students.csv"))
    assert "verification" not in s3.add_and_run(DESC.new_spec({"variables": ["age"]})).result


# ---------------------------------------------------------------- data file changed or moved
def test_data_file_changed_or_moved():
    import shutil
    from xmetrica.project import DataFileMissing
    with tempfile.TemporaryDirectory() as tmp:
        data = os.path.join(tmp, "d.csv")
        shutil.copy(os.path.join(EX, "students.csv"), data)
        s = Session(engine="python")
        s.open_data(data)
        s.add_and_run(DESC.new_spec({"variables": ["age"]}))
        p = os.path.join(tmp, "p.xmetrica")
        s.save(p)
        assert Session.load(p).data_warning is None
        # the data change: the project says so
        with open(data, "a", encoding="utf-8") as f:
            f.write("121,1,1,30,5.0,50,3\n")
        s2 = Session.load(p)
        assert "has changed" in s2.data_warning
        # the data are moved: the project cannot find them, then they are located
        moved = os.path.join(tmp, "elsewhere.csv")
        shutil.move(data, moved)
        try:
            Session.load(p)
        except DataFileMissing as e:
            assert e.path.endswith("d.csv")
        else:
            raise AssertionError("missing data file not reported")
        s3 = Session.load(p, data_file=moved)
        assert "new place" in s3.data_warning and s3.dataset.n_cases == 121
        s3.save(p)
        assert Session.load(p).dataset.source["file"] == moved
