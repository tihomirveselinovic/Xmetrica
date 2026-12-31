"""Tests of version 1.4: two-way and repeated-measures ANOVA, mediation, moderation, RESET and White, the overview of
missing values, the question about the measurement level, answers given as text, licences and the bill of materials.

Copyright (C) 2026 Tihomir Veselinovi\u0107 - GPL-3.0-or-later
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

from test_core import EX, HAVE_R, ROOT, _check_golden, _close  # noqa: E402
from xmetrica import analyses, transform, validation  # noqa: E402
from xmetrica.core import Session  # noqa: E402
from xmetrica.data import Dataset, Variable, read_data  # noqa: E402
from xmetrica.engines import EngineError, get_engine  # noqa: E402
from xmetrica.verify import compare  # noqa: E402

ENGINES = ["python"] + (["r"] if HAVE_R else [])
A = ["Uop\u0107e se ne sla\u017eem (1)", "Ne sla\u017eem se (2)", "Sla\u017eem se (4)", "U potpunosti se sla\u017eem (5)"]


def _data(n=150, seed=4) -> pd.DataFrame:
    r = np.random.default_rng(seed)
    f = pd.DataFrame({"g": r.integers(1, 4, n), "h": r.integers(1, 3, n), "x": r.normal(20, 4, n), "c": r.normal(size=n)})
    f["m"] = 0.6 * f.x + f.c + r.normal(0, 3, n)
    f["y"] = 0.5 * f.m + 0.2 * f.x + f.g + 0.15 * (f.x - 20) * (f.h == 2) + r.normal(0, 3, n)
    f["t1"], f["t2"], f["t3"], f["t4"] = f.x, f.x + r.normal(1, 2, n), f.x + r.normal(2, 5, n), r.normal(21, 4, n)
    f.loc[[3, 7], "y"] = np.nan
    f.loc[[5, 7], "m"] = np.nan
    f.loc[11, "t2"] = np.nan
    return f


def _session(df, engine="python", scale=("x", "c", "m", "y", "t1", "t2", "t3", "t4")) -> Session:
    s = Session(engine=engine)
    s.set_data(Dataset(df, [Variable(c, "numeric", "scale" if c in scale else "nominal") for c in df.columns], {}))
    return s


def _raw(df, aid, roles, engine="python", **options):
    s = _session(df, engine)
    return s.add_and_run(analyses.get(aid).new_spec(roles, options)).result["raw"]


SPECS = [("anova_twoway", {"outcome": ["y"], "factor_a": ["g"], "factor_b": ["h"]}, {}),
         ("anova_rm", {"measures": ["t1", "t2", "t3", "t4"]}, {}),
         ("mediation", {"outcome": ["y"], "predictor": ["x"], "mediator": ["m"], "covariates": ["g", "c"]}, {"samples": 1000}),
         ("mediation", {"outcome": ["y"], "predictor": ["h"], "mediator": ["m"], "covariates": []}, {"samples": 1000, "seed": 77}),
         ("moderation", {"outcome": ["y"], "predictor": ["x"], "moderator": ["m"], "covariates": ["g"]}, {}),
         ("moderation", {"outcome": ["y"], "predictor": ["x"], "moderator": ["h"], "covariates": []}, {}),
         ("moderation", {"outcome": ["y"], "predictor": ["h"], "moderator": ["x"], "covariates": []}, {"ci_level": 0.9}),
         ("missing_overview", {"variables": ["y", "m", "t2", "g"]}, {}),
         ("regression_linear", {"outcome": ["y"], "predictors": ["x", "g", "h"]}, {})]


def test_engines_agree_14():
    if not HAVE_R:
        return
    df = _data()
    for aid, roles, opts in SPECS:
        a = analyses.get(aid)
        one, two = (_raw(df, aid, roles, e, **opts) for e in ("python", "r"))
        two.pop("_engine", None)
        _worst, diffs = compare(one, two, tolerances=a.tolerances)
        assert not diffs, (aid, diffs[:5])


def test_twoway_type_three_as_statsmodels():
    import statsmodels.api as sm
    import statsmodels.formula.api as smf
    df = _data()
    raw = _raw(df, "anova_twoway", SPECS[0][1])
    tab = sm.stats.anova_lm(smf.ols("y ~ C(g, Sum) * C(h, Sum)", df).fit(), typ=3)
    for e, row in zip(raw["effects"], ("C(g, Sum)", "C(h, Sum)", "C(g, Sum):C(h, Sum)")):
        _close(e["ss"], tab.loc[row, "sum_sq"], 1e-8, row)
        _close(e["f"], tab.loc[row, "F"], 1e-8, row)
        _close(e["p"], tab.loc[row, "PR(>F)"], 1e-10, row)
    assert not raw["balanced"] and raw["n"] == 148 and raw["missing"] == 2
    means = df.groupby(["g", "h"]).y.mean().unstack()
    _close(raw["emm_a"][1]["mean"], means.loc[2].mean(), 1e-12, "marginal mean")


def test_rm_anova_two_measurements_is_the_paired_t_test():
    from scipy import stats
    df = _data()[["t1", "t2"]].dropna()
    raw = get_engine("python").run("anova_rm", df, {}, {"measures": ["t1", "t2"]})
    t = stats.ttest_rel(df.t1, df.t2)
    _close(raw["effect"]["f"], t.statistic ** 2, 1e-9, "F = t^2")
    _close(raw["effect"]["p"], t.pvalue, 1e-12, "p")
    assert raw["effect"]["gg"] == 1 and "mauchly" not in raw


def test_mauchly_p_and_the_slip_in_r():
    """R's mauchly.test takes p (6 measurements) instead of pp (5 contrasts) in 3p; with that slip we get its 0.04765."""
    from scipy import stats
    df = pd.DataFrame({f"t{i}": v for i, v in enumerate(validation.REACTION)})
    m = get_engine("python").run("anova_rm", df, {}, {"measures": list(df)})["mauchly"]
    pp, p, n = 5, 6, 9
    rho = 1 - (2 * pp ** 2 + pp + 2) / (6 * pp * n)

    def value(q):
        w2 = (pp + 2) * (pp - 1) * (pp - 2) * (2 * pp ** 3 + 6 * pp ** 2 + 3 * q + 2) / (288 * (n * pp * rho) ** 2)
        a, b = stats.chi2.sf(m["chi2"], 14), stats.chi2.sf(m["chi2"], 18)
        return a + w2 * (b - a)
    _close(m["p"], value(pp), 1e-14, "Anderson")
    _close(value(p), 0.04765, 5e-6, "R")


def test_mediation_paths_and_bootstrap():
    import statsmodels.formula.api as smf
    from xmetrica.engines.mediation import sample_counts
    df = _data()
    raw = _raw(df, "mediation", {"outcome": ["y"], "predictor": ["x"], "mediator": ["m"], "covariates": ["c"]}, samples=1000)
    d = df[["y", "x", "m", "c"]].dropna().reset_index(drop=True)
    a = smf.ols("m ~ x + c", d).fit()
    b = smf.ols("y ~ x + m + c", d).fit()
    c = smf.ols("y ~ x + c", d).fit()
    ind = raw["indirect"]
    _close(ind["effect"], a.params["x"] * b.params["m"], 1e-10, "ab")
    _close(c.params["x"], b.params["x"] + ind["effect"], 1e-10, "c = c' + ab")
    _close(raw["model_y"]["coefficients"][2]["se"], b.bse["m"], 1e-10, "SE of b")
    counts = sample_counts(len(d), 1000, 12345)
    assert (counts.sum(1) == len(d)).all() and abs(counts.var() - (1 - 1 / len(d))) < 0.02      # multinomial
    est = []
    for w in counts:                                                     # both models fitted again in every sample
        s = d.loc[np.repeat(np.arange(len(d)), w.astype(int))]
        X = np.column_stack([np.ones(len(s)), s.x, s.c])
        est.append(np.linalg.lstsq(X, s.m, rcond=None)[0][1]
                   * np.linalg.lstsq(np.column_stack([X, s.m]), s.y, rcond=None)[0][3])
    _close(ind["ci_low"], np.quantile(est, 0.025), 1e-9, "lower limit")
    _close(ind["ci_high"], np.quantile(est, 0.975), 1e-9, "upper limit")
    _close(ind["se"], np.std(est, ddof=1), 1e-9, "bootstrap SE")


def test_moderation_slopes_and_johnson_neyman():
    import statsmodels.formula.api as smf
    df = _data()
    raw = _raw(df, "moderation", {"outcome": ["y"], "predictor": ["x"], "moderator": ["m"], "covariates": []})
    d = df[["y", "x", "m"]].dropna()

    def slope(at):
        fit = smf.ols("y ~ x * w", d.assign(w=d.m - at)).fit()          # the coefficient of x is its slope at w = 0
        return fit.params["x"], fit.bse["x"], fit.pvalues["x"]
    for s in raw["slopes"]:
        for k, v in zip(("b", "se", "p"), slope(s["at"])):
            _close(s[k], v, 1e-9, k)
    # a design with a region of significance inside the data
    r = np.random.default_rng(1)
    e = pd.DataFrame({"x": r.normal(size=300), "m": r.normal(size=300)})
    e["y"] = 0.4 * e.x * e.m + r.normal(size=300)
    d = e
    raw = _raw(e, "moderation", {"outcome": ["y"], "predictor": ["x"], "moderator": ["m"], "covariates": []})
    assert len(raw["jn"]) == 2
    for w in raw["jn"]:
        _close(slope(w)[2], 0.05, 1e-9, "p at the Johnson-Neyman limit")
    inside = [slope(w)[2] < 0.05 for w in e.m]
    _close(raw["jn_share"], np.mean(inside), 1e-12, "share")


def test_reset_and_white_as_statsmodels():
    import statsmodels.api as sm
    from statsmodels.stats.diagnostic import het_white, linear_reset
    df = _data()[["y", "x", "c"]].dropna()
    raw = _raw(df, "regression_linear", {"outcome": ["y"], "predictors": ["x", "c"]})["diagnostics"]
    X = sm.add_constant(df[["x", "c"]])
    fit = sm.OLS(df.y, X).fit()
    reset = linear_reset(fit, power=4, use_f=True)
    _close(raw["reset_f"], float(np.squeeze(reset.fvalue)), 1e-6, "RESET F")
    assert (raw["reset_df1"], raw["reset_df2"]) == (3, len(df) - 6)
    lm, p, _f, _fp = het_white(fit.resid, X)
    _close(raw["white_lm"], lm, 1e-8, "White")
    _close(raw["white_p"], p, 1e-10, "White p")
    assert raw["white_df"] == 5
    # a dummy variable has no square of its own; few cases: White's test is left out, not wrong
    raw = _raw(_data(), "regression_linear", {"outcome": ["y"], "predictors": ["x", "h"]})["diagnostics"]
    assert raw["white_df"] == 4
    small = _raw(_data(14).dropna(), "regression_linear", {"outcome": ["y"], "predictors": ["x", "c"]})
    assert small["diagnostics"]["white_lm"] is None


def test_words_for_one_predictor():
    df = _data()
    for preds, said in ((["x"], False), (["x", "c", "g"], True)):
        s = _session(df)
        r = s.add_and_run(analyses.get("regression_linear").new_spec({"outcome": ["y"], "predictors": preds})).result
        assert ("Holding the other predictors constant" in " ".join(r["interpretation"])) is said
        assert ("dummy coded" in r["methods"]) is said


def test_missing_overview_by_hand():
    df = pd.DataFrame({"a": [1, np.nan, 3, np.nan, 9], "b": ["x", None, "y", None, "z"], "c": [1.0, 2, np.nan, 4, 5]})
    s = Session(engine="python")
    s.set_data(Dataset(df, source={}))
    s.dataset.variable("a").missing_values = [9]                        # a missing-value code counts as missing
    r = s.add_and_run(analyses.get("missing_overview").new_spec({"variables": ["a", "b", "c"]})).result
    raw = r["raw"]
    assert [v["missing"] for v in raw["variables"]] == [3, 2, 1] and raw["complete"] == 1 and raw["cells_missing"] == 6
    assert {p["pattern"]: p["n"] for p in raw["patterns"]} == {"000": 1, "110": 2, "001": 1, "100": 1}
    assert "6 of 15 values are missing (40.0%)" in r["interpretation"][0]


def test_new_errors_are_the_same_in_both_engines():
    empty = pd.DataFrame({"y": [1.0, 2, 3, 4, 5, 6], "a": [1.0, 1, 1, 2, 2, 2], "b": [1.0, 2, 2, 1, 1, 1]})
    single = pd.DataFrame({"y": [1.0, 2, 3, 4], "a": [1.0, 1, 2, 2], "b": [1.0, 2, 1, 2]})
    roles = {"outcome": ["y"], "factor_a": ["a"], "factor_b": ["b"]}
    same = pd.DataFrame({"p": [1.0, 2, 3, 4], "q": [2.0, 3, 4, 5], "r": [4.0, 5, 6, 7]})
    for aid, df, ro, what in (("anova_twoway", empty, roles, "has no cases"), ("anova_twoway", single, roles, "only one case"),
                              ("anova_rm", same, {"measures": ["p", "q", "r"]}, "exactly the same way"),
                              ("anova_rm", same.iloc[:1], {"measures": ["p", "q", "r"]}, "too few cases")):
        said = set()
        for name in ENGINES:
            try:
                get_engine(name).run(aid, df, {}, ro)
                raise AssertionError(f"{name}: {aid} should refuse")
            except EngineError as e:
                said.add(e.english.split(": ", 1)[1])
        assert len(said) == 1 and what in said.pop()


def test_scripts_reproduce_14():
    df = _data().round(6)
    df["g"], df["h"] = df.g.map({1: 1, 2: 2, 3: 3}), df.h
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "d.csv")
        df.to_csv(path, index=False)
        for name in ENGINES:
            s = Session(engine=name)
            s.open_data(path)
            for v in s.dataset.variables:
                v.measure = "nominal" if v.name in "gh" else "scale"
            for aid, roles, opts in SPECS[:6]:
                item = s.add_and_run(analyses.get(aid).new_spec(roles, opts))
                raw = item.result["raw"]
                file = os.path.join(tmp, "s.R" if name == "r" else "s.py")
                with open(file, "w", encoding="utf-8") as f:
                    f.write(s.script(item))
                p = subprocess.run([get_engine("r").rscript(), file] if name == "r"
                                   else [sys.executable, file], capture_output=True, text=True, encoding="utf-8")
                assert p.returncode == 0, (name, aid, p.stderr[-800:])
                numbers = [float(x) for x in re.findall(r"-?\d+\.?\d*(?:e[-+]?\d+)?", p.stdout)]
                want = {"anova_twoway": lambda: [e["f"] for e in raw["effects"]] + [raw["pairs_a"][0]["ci_low"], raw["simple"][0]["f"]],
                        "anova_rm": lambda: [raw["effect"][k] for k in ("f", "eta2g", "gg_p")] + [raw["pairs"][2]["dz"]],
                        "mediation": lambda: [raw["indirect"][k] for k in ("effect", "se", "ci_low", "ci_high")],
                        "moderation": lambda: [x[k] for x in raw["slopes"] for k in ("b", "se", "ci_high")] + list(raw["jn"])}[aid]()
                for v in want:
                    assert any(abs(v - x) <= max(1e-6, 2e-5 * abs(v)) for x in numbers), (name, aid, v)


def test_golden_14(update=False):
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    for name, aid, roles in (("twoway_students", "anova_twoway", {"outcome": ["exam_score"], "factor_a": ["faculty"], "factor_b": ["gender"]}),
                             ("rm_students", "anova_rm", {"measures": ["study_hours", "age", "exam_score"]}),
                             ("mediation_students", "mediation", {"outcome": ["exam_score"], "predictor": ["study_hours"],
                                                                  "mediator": ["age"], "covariates": ["faculty"]}),
                             ("moderation_students", "moderation", {"outcome": ["exam_score"], "predictor": ["study_hours"],
                                                                    "moderator": ["gender"], "covariates": []}),
                             ("missing_students", "missing_overview", {"variables": ["study_hours", "exam_score", "faculty"]})):
        a = analyses.get(aid)
        _check_golden(name, s.add_and_run(a.new_spec(roles)).result, update, a.tolerances)


# ---------------------------------------------------------------- the measurement level
def _levels_file(tmp, kind):
    n = 60
    f = pd.DataFrame({"education": np.arange(n) % 3 + 1, "rating": np.arange(n) % 5 + 1, "children": np.arange(n) % 4,
                      "sex": np.arange(n) % 2, "age": np.arange(n) + 18, "score": np.arange(n) * 0.37 % 7})
    path = os.path.join(tmp, "d." + kind)
    if kind == "dta":
        f.to_stata(path, write_index=False)
    elif kind == "sav":
        import pyreadstat
        pyreadstat.write_sav(f, path, variable_measure={"rating": "ordinal", "education": "nominal", "children": "scale"})
    elif kind == "xlsx":
        f.to_excel(path, index=False)
    else:
        f.to_csv(path, index=False)
    return path


def test_the_level_is_asked_when_the_file_does_not_say_it():
    with tempfile.TemporaryDirectory() as tmp:
        for kind in ("csv", "xlsx", "dta"):
            ds = read_data(_levels_file(tmp, kind))
            assert [v.name for v in ds.variables if v.guessed] == ["education", "rating", "children"], kind
        ds = read_data(_levels_file(tmp, "sav"))
        assert not any(ds.variable(n).guessed for n in ("education", "rating", "children"))
        assert ds.variable("rating").measure == "ordinal"
        # the analysis runs with the guess and says so, before and in the result
        s = Session(engine="python")
        s.open_data(_levels_file(tmp, "csv"))
        spec = analyses.get("regression_linear").new_spec({"outcome": ["score"], "predictors": ["education", "age"]})
        checks = s.check_assumptions(spec)
        assert checks[0].kind == "level" and checks[0].status == "warn" and "education (a category)" in checks[0].text
        item = s.add_and_run(spec)
        assert any("education (a category)" in w for w in item.result["warnings"])
        # the answer is kept in the project, and the warning is gone
        v = s.dataset.variable("education")
        v.measure, v.guessed = "scale", False
        s.update_variable(v)
        assert not s.add_and_run(spec).result["warnings"] and s.check_assumptions(spec)[0].kind != "level"
        path = os.path.join(tmp, "p.xmetrica")
        s.save(path)
        again = Session.load(path)
        assert not again.dataset.variable("education").guessed and again.dataset.variable("rating").guessed
        # grouping: a category in every case, nothing to ask
        spec = analyses.get("anova_oneway").new_spec({"outcomes": ["score"], "group": ["rating"]})
        assert all(c.kind != "level" for c in s.check_assumptions(spec))


def test_a_rating_as_predictor_is_explained():
    df = _data()
    s = _session(df)
    s.dataset.variable("g").measure = "ordinal"
    spec = analyses.get("regression_linear").new_spec({"outcome": ["y"], "predictors": ["g", "x"]})
    assert any(c.title == "Ratings used as numbers" for c in s.check_assumptions(spec))


# ---------------------------------------------------------------- answers given as text
def test_answer_numbers():
    N = transform.answer_number
    assert N("Agree (4)") == (4, "Agree") and N("(4) Agree") == (4, "Agree") and N("4 - Agree") == (4, "Agree")
    assert N("4. Agree") == (4, "Agree") and N("4") == (4, "") and N("Agree") == (None, "Agree")
    assert N("U potpunosti se sla\u017eem [5]") == (5, "U potpunosti se sla\u017eem") and N("2.5")[0] is None


def _answers():
    n = 40
    return pd.DataFrame({"Koliko ste zadovoljni \"uslugom\"?": [A[i % 4] if i % 9 else None for i in range(n)],
                         "Preporu\u010dili biste nas?": [A[(i * 3) % 4] + ("  " if i % 5 == 0 else "") for i in range(n)],
                         "often": [("Never", "Rarely", "Often")[i % 3] for i in range(n)],
                         "seldom": [("Rarely", "Often", "Never")[i % 3] for i in range(n)],
                         "name": [f"person {i}" for i in range(n)], "v": np.arange(n)})


def test_answers_become_numbers():
    df = _answers()
    q1, q2 = list(df)[:2]
    with tempfile.TemporaryDirectory() as tmp:
        for ext in ("csv", "xlsx"):
            path = os.path.join(tmp, "a." + ext)
            df.to_csv(path, index=False) if ext == "csv" else df.to_excel(path, index=False)
            s = Session(engine="python")
            s.open_data(path)
            assert transform.answer_groups(s.dataset) == [[q1, q2], ["often", "seldom"]]
            assert transform.likely_answers(s.dataset) == [q1, q2]
            codes = [[t, transform.answer_number(t)[0]] for t in transform.answers_of(s.dataset, [q1, q2])]
            assert [c for _t, c in codes] == [1, 2, 4, 5]
            s.add_step({"type": "answers", "variables": [q1, q2], "targets": ["q1", "q2"], "codes": codes, "measure": "ordinal"})
            assert transform.likely_answers(s.dataset) == ["often", "seldom"]
            v = s.dataset.variable("q1")
            assert (v.label, v.measure) == (q1, "ordinal") and v.value_labels[4] == "Sla\u017eem se" and not v.guessed
            assert s.dataset.frame.q1.isna().sum() == df[q1].isna().sum() and s.dataset.frame.q2.isna().sum() == 0
            assert s.dataset.frame.q2[5] == {0: 1, 1: 2, 2: 4, 3: 5}[15 % 4]
            assert list(s.dataset.frame[q1].dropna()) == list(df[q1].dropna())        # the text stays
            s.add_step({"type": "answers", "variables": ["often", "seldom"], "targets": ["f1", "f2"],
                        "codes": [["Never", 1], ["Rarely", 2], ["Often", None]]})
            assert s.dataset.frame.f1.isna().sum() == (df.often == "Often").sum()
            project = os.path.join(tmp, "p.xmetrica")
            s.save(project)
            assert Session.load(project).dataset.frame.q2.equals(s.dataset.frame.q2)
            if ext == "csv":
                for lang in ENGINES:
                    s.engine_name = lang
                    item = s.add_and_run(analyses.get("descriptives").new_spec({"variables": ["q1", "q2", "f1"]}))
                    file = os.path.join(tmp, "s.R" if lang == "r" else "s.py")
                    with open(file, "w", encoding="utf-8") as f:
                        f.write(s.script(item))
                    cmd = [sys.executable, file] if lang == "python" else [get_engine("r").rscript(), "--encoding=UTF-8", file]
                    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
                    assert p.returncode == 0, p.stderr[-500:]
                    for x in item.result["raw"]["variables"]:
                        assert any(abs(float(t) - x["mean"]) < 1e-4 for t in re.findall(r"\d+\.\d+", p.stdout)), (lang, x["mean"])
            s.remove_step(1)
            assert "f1" not in s.dataset
    for bad in ({"targets": ["q1", "q1"]}, {"targets": ["1q", "q2"]}, {"targets": ["v", "q2"]}, {"codes": [["Agree", None]]}):
        try:
            transform.apply_step({"type": "answers", "variables": ["often", "seldom"], "targets": ["q1", "q2"], "codes": [["Never", 1]],
                                  **bad}, Dataset(df, source={}))
            raise AssertionError(bad)
        except transform.TransformError:
            pass


# ---------------------------------------------------------------- windows
def test_windows_14():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QUrl
    from xmetrica.gui import make_app
    from xmetrica.gui.help import LicencesDialog
    from xmetrica.gui.levels import LevelDialog
    from xmetrica.gui.main_window import MainWindow
    from xmetrica.gui.transform_dialogs import AnswersDialog
    make_app()
    with tempfile.TemporaryDirectory() as tmp:
        w = MainWindow()
        w.open_data(_levels_file(tmp, "csv"))
        assert not w.level_box.isHidden() and "education" in w.level_text.text() and w.answers_box.isHidden()
        d = LevelDialog(w, w.session.dataset, ["education", "rating", "children"])
        d.choose("education", "nominal")
        assert d.answers() == {"education": "nominal"}
        d.fill("scale")
        w.apply_levels(d.answers())
        assert w.level_box.isHidden() and w.session.dataset.variable("children").measure == "scale"
        assert w.session.dataset.variable("education").measure == "nominal"
        path = os.path.join(tmp, "a.xlsx")
        _answers().to_excel(path, index=False)
        w2 = MainWindow()
        w2.open_data(path)
        assert not w2.answers_box.isHidden()
        d = AnswersDialog(w2, w2.session.dataset)
        st = d.step()
        assert st["targets"] == ["q1", "q2"] and [c for _t, c in st["codes"]] == [1, 2, 4, 5]
        w2.session.add_step(st)
        d = AnswersDialog(w2, w2.session.dataset)
        assert d.step()["targets"] == ["q3", "q4"]
        d.number()
        assert [c for _t, c in d.step()["codes"]] == [1, 2, 3]
        d = AnswersDialog(w2, w2.session.dataset_before(0))
        d.edit(st)
        assert d.step() == st
    lic = LicencesDialog()
    assert "SciPy" in lic.view.toPlainText()
    lic._open(QUrl("licences/texts/OpenSSL.txt"))
    assert "Apache License" in lic.view.toPlainText()


def test_the_mouse_wheel_changes_no_field():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QAbstractSpinBox, QApplication, QComboBox
    from xmetrica.gui import make_app
    from xmetrica.gui.main_window import MainWindow
    from xmetrica.gui.transform_dialogs import DIALOGS
    make_app()
    w = MainWindow()
    w.open_data(os.path.join(EX, "students.sav"))
    dialogs = [w] + [d(w, w.session.dataset) for k, d in DIALOGS.items() if k != "scores"]
    fields = [f for d in dialogs for kind in (QComboBox, QAbstractSpinBox) for f in d.findChildren(kind)]
    assert len(fields) > 25
    for f in fields:
        old = f.currentIndex() if isinstance(f, QComboBox) else f.text()
        for by in (120, -120):
            QApplication.sendEvent(f, QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, by), Qt.NoButton, Qt.NoModifier,
                                                  Qt.NoScrollPhase, False))
        QApplication.sendEvent(f, QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, -120), Qt.NoButton, Qt.NoModifier,
                                              Qt.NoScrollPhase, False))
        assert (f.currentIndex() if isinstance(f, QComboBox) else f.text()) == old, f.accessibleName()


# ---------------------------------------------------------------- licences
def test_licences_and_sbom():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import licences
    assert licences.problems() == []
    with open(licences.NOTICES, encoding="utf-8") as f:
        assert f.read() == licences.notices(), "run  python tools/licences.py"
    bom = json.loads(json.dumps(licences.sbom()))
    names = {c["name"] for c in bom["components"]}
    assert bom["bomFormat"] == "CycloneDX" and {"R", "Python", "Qt", "jsonlite", "OpenBLAS (with LAPACK)"} <= names
    refs = [c["bom-ref"] for c in bom["components"]]
    assert len(refs) == len(set(refs)) and all(c["version"] and c["licenses"] for c in bom["components"])


# ---------------------------------------------------------------- what real surveys showed
def test_reference_category_with_few_cases():
    r = np.random.default_rng(3)
    f = pd.DataFrame({"g": [1] * 3 + [2] * 60 + [3] * 60, "x": r.normal(size=123), "y": r.normal(size=123)})
    s = Session(engine="python")
    s.set_data(Dataset(f, source={}))
    s.dataset.variable("g").measure = "nominal"
    a = analyses.get("regression_linear")
    roles = {"outcome": ["y"], "predictors": ["g", "x"]}
    few = {c.title: c for c in s.check_assumptions(a.new_spec(roles))}
    assert "only 3 cases" in few["Reference category"].text and few["Multicollinearity"].status == "ok"
    assert "Reference category" not in {c.title for c in s.check_assumptions(a.new_spec(roles, {"reference": {"g": 3}}))}


def test_a_new_project_starts_without_old_choices():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from xmetrica.gui import make_app
    from xmetrica.gui.main_window import MainWindow
    from xmetrica.gui.widgets import SearchList
    make_app()
    w = MainWindow()
    w.open_data(os.path.join(EX, "students.sav"))
    w.predict_panel.kind_buttons["mediation"].setChecked(True)
    for part in w.q_detail.findChildren(SearchList):
        part.field.setText("no such variable")
    w.modified = False
    w.new_project()
    assert w.predict_panel.kind == "regression" and w.compare_panel.kind is None
    assert not any(part.field.text() for part in w.q_detail.findChildren(SearchList))
    w.open_data(os.path.join(EX, "students.sav"))
    assert w.predict_panel.panels["regression"].outcome.count() > 2


def test_whole_questions_as_names():
    from xmetrica.gui.widgets import short_name
    q = "On a scale from 1 (never) to 5 (always), how often did you use the shared board?"
    assert len(short_name(q)) <= 40 and short_name("age") == "age"
    assert short_name(q + " [Shared board]") == "Shared board"
    assert Variable("age", label="age").display_name() == "age"
