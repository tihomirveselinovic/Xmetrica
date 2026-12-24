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
    import shutil
    with tempfile.TemporaryDirectory() as tmp:
        # data and project on the same drive (on Windows a relative path across drives is impossible)
        data = os.path.join(tmp, "students.sav")
        shutil.copy(os.path.join(EX, "students.sav"), data)
        s = Session(engine="python")
        s.open_data(data)
        v = s.dataset.variable("age")
        v.label = "Age in years"
        s.update_variable(v)
        s.add_and_run(DESC.new_spec({"variables": ["age", "exam_score"]}))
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
def _round(x):
    """Floats to 8 significant digits: the layout check must not depend on the last bits, which
    differ between NumPy/SciPy versions and machines (the raw numbers are compared with a tolerance)."""
    if isinstance(x, float):
        return float(f"{x:.8g}")
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_round(v) for v in x]
    return x


def _stable(res):
    d = json.loads(json.dumps(res))
    d.pop("created", None)
    d.pop("engine", None)
    d.pop("data", None)           # which file it was computed from (its hash depends on the line endings)
    raw = d.pop("raw", None)
    d = _round(d)
    d["raw"] = raw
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
        text = results.render_text({k: v for k, v in item.result.items() if k != "data"})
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


# ================================================================ t-tests (0.2)
SLEEP1 = [0.7, -1.6, -0.2, -1.2, -0.1, 3.4, 3.7, 0.8, 0.0, 2.0]   # Student (1908), drug 1
SLEEP2 = [1.9, 0.8, 1.1, 0.1, -0.1, 4.4, 5.5, 1.6, 4.6, 3.4]     # drug 2, same 10 patients
ENGINES_TO_TEST = ["python"] + (["r"] if HAVE_R else [])


def _sleep_session(engine, long_format=True):
    s = Session(engine=engine)
    if long_format:
        frame = pd.DataFrame({"extra": SLEEP1 + SLEEP2, "drug": [1] * 10 + [2] * 10,
                              "label": ["A"] * 10 + ["B"] * 10})
    else:
        frame = pd.DataFrame({"drug1": SLEEP1, "drug2": SLEEP2})
    s.dataset = Dataset(frame, source={"file": "sleep", "format": "csv"})
    return s


def _close(a, b, tol, what):
    assert abs(a - b) <= tol, f"{what}: {a} vs {b}"


def test_ttest_published_values():
    """Student's sleep data: the values published with R's t.test documentation and in textbooks."""
    for eng in ENGINES_TO_TEST:
        s = _sleep_session(eng)
        t = s.add_and_run(analyses.get("ttest_independent").new_spec(
            {"outcomes": ["extra"], "group": ["drug"]})).result["raw"]["tests"][0]
        w = t["welch"]
        _close(w["t"], -1.8608, 5e-5, "Welch t")
        _close(w["df"], 17.776, 5e-4, "Welch df")
        _close(w["p"], 0.07939, 5e-6, "Welch p")
        _close(w["ci_low"], -3.3654832, 5e-8, "Welch CI low")
        _close(w["ci_high"], 0.2054832, 5e-8, "Welch CI high")
        _close(t["groups"][0]["mean"], 0.75, 1e-12, "mean 1")
        _close(t["groups"][1]["mean"], 2.33, 1e-12, "mean 2")
        s2 = _sleep_session(eng, long_format=False)
        p = s2.add_and_run(analyses.get("ttest_paired").new_spec(
            {"first": ["drug1"], "second": ["drug2"]})).result["raw"]["tests"][0]
        _close(p["t"], -4.0621, 5e-5, "paired t")
        _close(p["p"], 0.002833, 5e-7, "paired p")
        _close(p["ci_low"], -2.4598858, 5e-8, "paired CI low")
        _close(p["ci_high"], -0.7001142, 5e-8, "paired CI high")
        _close(p["mean_diff"], -1.58, 1e-12, "paired mean difference")


def test_ttest_exact_statistics():
    """t, df and p from exact rational arithmetic and the incomplete beta function (not the t distribution)."""
    from scipy.special import betainc
    x1, x2 = [Fraction(str(v)) for v in SLEEP1], [Fraction(str(v)) for v in SLEEP2]
    n1, n2 = len(x1), len(x2)
    m1, m2 = sum(x1) / n1, sum(x2) / n2
    v1 = sum((v - m1) ** 2 for v in x1) / (n1 - 1)
    v2 = sum((v - m2) ** 2 for v in x2) / (n2 - 1)
    a, b = v1 / n1, v2 / n2
    t_w = float(m1 - m2) / float(a + b) ** 0.5
    df_w = float((a + b) ** 2 / (a ** 2 / (n1 - 1) + b ** 2 / (n2 - 1)))
    sp2 = ((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2)
    t_s = float(m1 - m2) / float(sp2 * Fraction(1, n1) + sp2 * Fraction(1, n2)) ** 0.5

    def p_two(t, df):   # P(|T| > |t|) = I_{df/(df+t^2)}(df/2, 1/2)
        return betainc(df / 2, 0.5, df / (df + t * t))
    for eng in ENGINES_TO_TEST:
        s = _sleep_session(eng)
        t = s.add_and_run(analyses.get("ttest_independent").new_spec(
            {"outcomes": ["extra"], "group": ["drug"]})).result["raw"]["tests"][0]
        _close(t["welch"]["t"], t_w, 1e-12, "Welch t")
        _close(t["welch"]["df"], df_w, 1e-10, "Welch df")
        _close(t["welch"]["p"], p_two(t_w, df_w), 1e-12, "Welch p")
        _close(t["student"]["t"], t_s, 1e-12, "Student t")
        _close(t["student"]["p"], p_two(t_s, 18), 1e-12, "Student p")
        d = float(m1 - m2) / float(sp2) ** 0.5
        _close(t["d"], d, 1e-12, "Cohen d")


def test_effect_size_intervals_high_precision():
    """The confidence limits of d checked with the noncentral t distribution computed by mpmath
    (30 digits, direct integration) - a third, independent computation."""
    try:
        import mpmath as mp
    except ImportError:
        print("   (mpmath not installed - skipped)")
        return
    mp.mp.dps = 30

    def nct_cdf(t, df, ncp):
        f = lambda v: mp.ncdf(t * mp.sqrt(v / df) - ncp) * mp.exp(
            (df / 2 - 1) * mp.log(v) - v / 2 - (df / 2) * mp.log(2) - mp.loggamma(df / 2))
        return mp.quad(f, [0, df, 2 * df, 4 * df, mp.inf])
    cases = [("ttest_independent", {"outcomes": ["extra"], "group": ["drug"]}, False),
             ("ttest_paired", {"first": ["drug1"], "second": ["drug2"]}, True)]
    for eng in ENGINES_TO_TEST:
        for aid, roles, wide in cases:
            s = _sleep_session(eng, long_format=not wide)
            t = s.add_and_run(analyses.get(aid).new_spec(roles)).result["raw"]["tests"][0]
            if aid == "ttest_independent":
                tstat, df, k = t["student"]["t"], 18, (1 / 10 + 1 / 10) ** 0.5
            else:
                tstat, df, k = t["t"], 9, (1 / 10) ** 0.5
            _close(float(nct_cdf(tstat, df, t["d_ci_low"] / k)), 0.975, 1e-9, f"{eng} {aid} lower limit")
            _close(float(nct_cdf(tstat, df, t["d_ci_high"] / k)), 0.025, 1e-9, f"{eng} {aid} upper limit")
            j = mp.exp(mp.loggamma(df / 2) - mp.log(mp.sqrt(df / 2)) - mp.loggamma((df - 1) / 2))
            _close(t["g"], t["d"] * float(j), 1e-12, "Hedges g")


def test_levene_and_shapiro_against_scipy():
    from scipy import stats
    for eng in ENGINES_TO_TEST:
        t = _sleep_session(eng).add_and_run(analyses.get("ttest_independent").new_spec(
            {"outcomes": ["extra"], "group": ["drug"]})).result["raw"]["tests"][0]
        lev = stats.levene(SLEEP1, SLEEP2, center="mean")
        _close(t["levene_f"], lev.statistic, 1e-10, "Levene F")
        _close(t["levene_p"], lev.pvalue, 1e-10, "Levene p")
        sw = stats.shapiro(SLEEP1)
        _close(t["groups"][0]["shapiro_w"], sw.statistic, 1e-6, f"{eng} Shapiro W")
        _close(t["groups"][0]["shapiro_p"], sw.pvalue, 1e-5, f"{eng} Shapiro p")


def test_ttests_engines_agree_and_edge_cases():
    if not HAVE_R:
        print("   (R not available - skipped)")
        return
    from xmetrica.verify import compare
    rng = np.random.default_rng(7)
    frame = pd.DataFrame({
        "y": rng.normal(10, 2, 60), "z": rng.exponential(2, 60),
        "g": ["a"] * 25 + ["b"] * 30 + ["c"] * 5,              # text groups, three of them
        "num_g": [1] * 25 + [2] * 30 + [3] * 5,
        "const": [4.0] * 60, "pre": rng.normal(50, 5, 60)})
    frame["post"] = frame["pre"] + rng.normal(2, 3, 60)
    frame.loc[[3, 7, 40], "y"] = np.nan
    frame.loc[[5], "post"] = np.nan
    specs = [
        analyses.get("ttest_independent").new_spec({"outcomes": ["y", "z", "const"], "group": ["g"]},
                                                   {"groups": ["a", "b"]}),
        analyses.get("ttest_independent").new_spec({"outcomes": ["y"], "group": ["num_g"]},
                                                   {"groups": [2, 3], "alternative": "greater", "ci_level": 0.9}),
        analyses.get("ttest_one").new_spec({"variables": ["y", "const"]}, {"test_value": 10, "alternative": "less"}),
        analyses.get("ttest_paired").new_spec({"first": ["pre", "y"], "second": ["post", "z"]}),
    ]
    raws = {}
    for eng in ("python", "r"):
        s = Session(engine=eng)
        s.dataset = Dataset(frame.copy(), source={"file": "x", "format": "csv"})
        raws[eng] = [s.add_and_run(sp).result["raw"] for sp in specs]
    for sp, a, b in zip(specs, raws["python"], raws["r"]):
        worst, diffs = compare(a, b, tolerances=analyses.get(sp["analysis"]).tolerances)
        assert not diffs, (sp["analysis"], diffs[:5])
    ind = raws["python"][0]["tests"]
    assert ind[0]["groups"][0]["n"] == 23 and ind[0]["missing"] == 3       # NaN at rows 3, 7 (a) and 40 (b)
    assert "welch" not in ind[2] and ind[2].get("levene_f") is None        # constant outcome
    one_sided = raws["python"][1]["tests"][0]["welch"]
    assert one_sided["ci_high"] is None and one_sided["ci_low"] is not None
    assert raws["python"][2]["tests"][1].get("t") is None                   # constant variable


def test_ttest_spec_errors():
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    bad = [analyses.get("ttest_independent").new_spec({"outcomes": ["exam_score"], "group": ["faculty"]}),
           analyses.get("ttest_independent").new_spec({"outcomes": ["exam_score"], "group": ["faculty"]},
                                                      {"groups": [1, 1]}),
           analyses.get("ttest_independent").new_spec({"outcomes": ["exam_score"], "group": ["faculty"]},
                                                      {"groups": [1, 7]}),
           analyses.get("ttest_paired").new_spec({"first": ["age", "exam_score"], "second": ["age"]}),
           analyses.get("ttest_one").new_spec({"variables": ["age"]}, {"alternative": "sideways"})]
    for spec in bad:
        try:
            s.run_spec(spec)
        except analyses.SpecError:
            continue
        raise AssertionError(f"no error for {spec}")


def test_assumption_checks_reuse_numbers():
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    spec = analyses.get("ttest_independent").new_spec({"outcomes": ["exam_score"], "group": ["gender"]})
    checks = s.check_assumptions(spec)
    titles = [c.title for c in checks]
    assert any("Normality" in t for t in titles) and any("Equal variances" in t for t in titles)
    assert s._cache
    s.add_and_run(spec)
    assert not s._cache         # used by the run


def test_ttest_scripts_reproduce_results():
    """The scripts use R's t.test and SciPy's ttest functions - other code than the engines."""
    s = Session(engine="python", verify=HAVE_R)
    s.open_data(os.path.join(EX, "students.sav"))
    cases = [
        ("ttest_one", {"variables": ["exam_score", "age"]}, {"test_value": 60}, "variable",
         {"t": "t", "p": "p", "ci_low": "ci_low", "ci_high": "ci_high", "d": "d", "d_ci_low": "d_ci_low",
          "g_ci_high": "g_ci_high"}),
        ("ttest_independent", {"outcomes": ["exam_score", "study_hours"], "group": ["faculty"]},
         {"groups": [1, 3]}, "variable",
         {"welch.t": "welch_t", "welch.df": "welch_df", "welch.p": "welch_p", "welch.ci_low": "welch_ci_low",
          "student.t": "student_t", "student.p": "student_p", "levene_f": "levene_f", "levene_p": "levene_p",
          "d": "d", "d_ci_high": "d_ci_high", "g": "g"}),
        ("ttest_paired", {"first": ["exam_score"], "second": ["age"]}, {"alternative": "greater"}, "first",
         {"t": "t", "p": "p", "ci_low": "ci_low", "r": "r", "d": "d", "d_ci_low": "d_ci_low"}),
    ]
    for aid, roles, opts, _key, mapping in cases:
        item = s.add_and_run(analyses.get(aid).new_spec(roles, opts))
        tests = item.result["raw"]["tests"]
        for language in Session.script_languages(item):
            rows = _script_numbers(language, s, item)
            for t, row in zip(tests, rows):
                for ours, theirs in mapping.items():
                    v = t
                    for part in ours.split("."):
                        v = v[part]
                    _close(v, row[theirs], 1e-7 * max(1, abs(v)), f"{aid} {language} {ours}")


def test_ttest_golden(update=False):
    cases = {
        "ttest_independent_students": ("ttest_independent", {"outcomes": ["exam_score", "study_hours"],
                                                              "group": ["gender"]}, {}),
        "ttest_paired_sleep": ("ttest_paired", None, {}),
        "ttest_one_students": ("ttest_one", {"variables": ["satisfaction"]}, {"test_value": 3}),
    }
    for name, (aid, roles, opts) in cases.items():
        if roles is None:
            s = _sleep_session("python", long_format=False)
            roles = {"first": ["drug1"], "second": ["drug2"]}
        else:
            s = Session(engine="python")
            s.open_data(os.path.join(EX, "students.sav"))
        item = s.add_and_run(analyses.get(aid).new_spec(roles, opts))
        _check_golden(name, item.result, update)


def _check_golden(name, result, update, tolerances=None):
    got = _stable(result)
    text = results.render_text({k: v for k, v in result.items() if k != "data"}).split("\n", 3)[3]
    path, tpath = os.path.join(GOLDEN, name + ".json"), os.path.join(GOLDEN, name + ".txt")
    os.makedirs(GOLDEN, exist_ok=True)
    if update or not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(got, f, indent=1, ensure_ascii=False)
        with open(tpath, "w", encoding="utf-8") as f:
            f.write(text)
        return
    with open(path, encoding="utf-8") as f:
        want = json.load(f)
    from xmetrica.verify import compare
    tol = {k: 1e-9 for k in ("d_ci_low", "d_ci_high", "g_ci_low", "g_ci_high")}
    tol.update(tolerances or {})
    worst, diffs = compare(got["raw"], want["raw"], tolerances=tol)
    assert not diffs, (name, diffs[:5])
    got["raw"] = want["raw"] = None
    _same_but_last_digit(got, want, name)
    with open(tpath, encoding="utf-8") as f:
        assert text == f.read(), name


def _same_but_last_digit(a, b, where):
    """Equal, except that rounded numbers may differ in the 8th significant digit (SciPy versions differ
    around the 11th, which can tip the rounding)."""
    if isinstance(a, dict) and isinstance(b, dict):
        assert a.keys() == b.keys(), where
        for k in a:
            _same_but_last_digit(a[k], b[k], f"{where}.{k}")
    elif isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        assert len(a) == len(b), where
        for i, (x, y) in enumerate(zip(a, b)):
            _same_but_last_digit(x, y, f"{where}[{i}]")
    elif isinstance(a, float) and isinstance(b, float):
        assert a == b or abs(a - b) <= 2e-7 * max(abs(a), abs(b)), f"{where}: {a} vs {b}"
    else:
        assert a == b, f"{where}: {a!r} vs {b!r}"


def test_catalog_document_up_to_date():
    from xmetrica.catalog import DOC, capability_rows, markdown
    with open(DOC, encoding="utf-8") as f:
        assert f.read() == markdown(), "docs/analyses.md is out of date: run  python -m xmetrica.catalog"
    for r in capability_rows():
        assert r["r"] and r["python"] and r["validated"], r


# ---------------------------------------------------------------- reviews: tiny samples, true relative differences
def test_descriptives_tiny_samples_build_result():
    """n = 0, 1, 2, 3 must give a result with sensible text, not an error."""
    frame = pd.DataFrame({"none": [np.nan] * 4, "one": [5.0, np.nan, np.nan, np.nan],
                          "two": [1.0, 3.0, np.nan, np.nan], "three": [1.0, 2.0, 6.0, np.nan]})
    for eng in ENGINES_TO_TEST:
        s = Session(engine=eng)
        s.dataset = Dataset(frame, source={"file": "tiny", "format": "csv"})
        res = s.add_and_run(DESC.new_spec({"variables": ["none", "one", "two", "three"]})).result
        text, html = results.render_text(res), results.render_html(res)
        assert "only one valid value (5.00)" in text and "none: no valid values" in text, text
        assert "two: fewer than 3 values" in text and "one valid value" in html


def test_verify_uses_true_relative_difference():
    from xmetrica.verify import compare
    worst, diffs = compare({"p": 1e-20}, {"p": 3e-20})
    assert diffs and worst > 0.5, "a 3-fold difference of a tiny p value must be reported"
    worst, diffs = compare({"p": 1e-40}, {"p": 1e-40 * (1 + 1e-12)})
    assert not diffs and worst < 1e-11
    worst, diffs = compare({"mean": -2e-17}, {"mean": 3e-17})      # both practically zero
    assert not diffs


def test_tiny_p_values_agree_between_engines():
    if not HAVE_R:
        print("   (R not available - skipped)")
        return
    from xmetrica.verify import compare
    rng = np.random.default_rng(3)
    frame = pd.DataFrame({"x": rng.normal(10, 1, 60), "y": rng.normal(0, 1, 60), "g": [1] * 30 + [2] * 30})
    frame["post"] = frame["x"] + 3 + rng.normal(0, 0.5, 60)
    specs = [analyses.get("ttest_one").new_spec({"variables": ["x"]}, {"test_value": 0}),
             analyses.get("ttest_paired").new_spec({"first": ["x"], "second": ["post"]}),
             analyses.get("ttest_independent").new_spec({"outcomes": ["x"], "group": ["g"]})]
    out = {}
    for eng in ("python", "r"):
        s = Session(engine=eng)
        s.dataset = Dataset(frame.copy(), source={"file": "x", "format": "csv"})
        out[eng] = [s.add_and_run(sp).result["raw"] for sp in specs]
    assert out["python"][0]["tests"][0]["p"] < 1e-40           # a really tiny p value
    for sp, a, b in zip(specs, out["python"], out["r"]):
        worst, diffs = compare(a, b, tolerances=analyses.get(sp["analysis"]).tolerances)
        assert not diffs, (sp["analysis"], diffs[:5])
