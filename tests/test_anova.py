"""Tests for the one-way ANOVA (Welch, classic, Levene, effect sizes, Games-Howell, Tukey).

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

from test_core import EX, HAVE_R, _check_golden, _close  # noqa: E402
from xmetrica import analyses, engines, results  # noqa: E402
from xmetrica.core import Session  # noqa: E402
from xmetrica.data import Dataset  # noqa: E402
from xmetrica.engines import python_engine  # noqa: E402
from xmetrica.verify import compare  # noqa: E402

ENGINES = ["python"] + (["r"] if HAVE_R else [])
AN = analyses.get("anova_oneway")

# Dobson (1983), plant growth: dried weight of plants, control and two treatments (R's PlantGrowth)
PLANT = [4.17, 5.58, 5.18, 6.11, 4.50, 4.61, 5.17, 4.53, 5.33, 5.14,
         4.81, 4.17, 4.41, 3.59, 5.87, 3.83, 6.03, 4.89, 4.32, 4.69,
         6.31, 5.12, 5.54, 5.50, 5.37, 5.29, 4.92, 6.15, 5.80, 5.26]
PLANT_GROUP = ["ctrl"] * 10 + ["trt1"] * 10 + ["trt2"] * 10


def _plant(engine, **opts):
    s = Session(engine=engine)
    s.dataset = Dataset(pd.DataFrame({"weight": PLANT, "group": PLANT_GROUP}), source={})
    return s.add_and_run(AN.new_spec({"outcomes": ["weight"], "group": ["group"]}, opts)).result


def test_anova_published_plant_growth():
    """Classic F(2, 27) = 4.846, p = .01591; Welch F = 5.181, df = (2, 17.128), p = .01739;
    Tukey (R's TukeyHSD): trt1-ctrl -0.371 [-1.0622161, 0.3202161] p = .3908711; trt2-ctrl 0.494 p = .1979960;
    trt2-trt1 0.865 [0.1737839, 1.5562161] p = .0120064; Games-Howell p = .475, .113, .0237."""
    for engine in ENGINES:
        t = _plant(engine)["raw"]["tests"][0]
        c, w = t["classic"], t["welch"]
        _close(c["f"], 4.846088, 5e-7, f"{engine} F")
        assert (c["df1"], c["df2"]) == (2, 27)
        _close(c["p"], 0.01590996, 5e-9, f"{engine} p")
        _close(c["ss_between"], 3.76634, 1e-12, f"{engine} SSb")
        _close(c["ss_within"], 10.49209, 1e-12, f"{engine} SSw")
        _close(w["f"], 5.181, 5e-4, f"{engine} Welch F")
        _close(w["df2"], 17.128, 5e-4, f"{engine} Welch df")
        _close(w["p"], 0.01739, 5e-6, f"{engine} Welch p")
        tk = {(r["g1"], r["g2"]): r for r in t["tukey"]}
        _close(tk[(1, 2)]["diff"], -0.371, 1e-12, f"{engine} diff")
        _close(tk[(1, 2)]["p_adj"], 0.3908711442, 5e-10, f"{engine} tukey p")
        _close(tk[(1, 3)]["p_adj"], 0.1979959913, 5e-10, f"{engine} tukey p")
        _close(tk[(2, 3)]["p_adj"], 0.0120064240, 5e-10, f"{engine} tukey p")
        _close(tk[(1, 2)]["ci_low"], -1.0622160514, 5e-9, f"{engine} tukey low")
        _close(tk[(2, 3)]["ci_high"], 1.5562160514, 5e-9, f"{engine} tukey high")
        gh = {(r["g1"], r["g2"]): r for r in t["games_howell"]}
        for pair, want in (((1, 2), 0.475), ((1, 3), 0.113), ((2, 3), 0.0237)):
            _close(gh[pair]["p_adj"], want, 5e-4 if want > 0.1 else 5e-5, f"{engine} games-howell {pair}")


def test_anova_exact_fractions():
    """Sums of squares, F, Welch's F and df in rational arithmetic (unequal groups)."""
    data = {1: [3, 5, 4, 6, 7], 2: [8, 9, 7, 12], 3: [2, 4, 3, 5, 1, 2], 4: [6, 6, 9]}
    xs = {g: [Fraction(v) for v in vals] for g, vals in data.items()}
    n = sum(len(v) for v in xs.values())
    k = len(xs)
    grand = sum(sum(v) for v in xs.values()) / n
    mean = {g: sum(v) / len(v) for g, v in xs.items()}
    var = {g: sum((x - mean[g]) ** 2 for x in v) / (len(v) - 1) for g, v in xs.items()}
    ssb = sum(len(v) * (mean[g] - grand) ** 2 for g, v in xs.items())
    ssw = sum(sum((x - mean[g]) ** 2 for x in v) for g, v in xs.items())
    f = (ssb / (k - 1)) / (ssw / (n - k))
    w = {g: len(xs[g]) / var[g] for g in xs}
    W = sum(w.values())
    mstar = sum(w[g] * mean[g] for g in xs) / W
    lam = sum((1 - w[g] / W) ** 2 / (len(xs[g]) - 1) for g in xs)
    fw = (sum(w[g] * (mean[g] - mstar) ** 2 for g in xs) / (k - 1)) / (1 + Fraction(2 * (k - 2), k * k - 1) * lam)
    df2 = Fraction(k * k - 1, 3) / lam
    eta2 = ssb / (ssb + ssw)
    omega2 = (ssb - (k - 1) * ssw / (n - k)) / (ssb + ssw + ssw / (n - k))
    df = pd.DataFrame({"y": [float(v) for g in data for v in data[g]], "g": [g for g in data for _ in data[g]]})
    for engine in ENGINES:
        s = Session(engine=engine)
        s.dataset = Dataset(df, source={})
        t = s.add_and_run(AN.new_spec({"outcomes": ["y"], "group": ["g"]})).result["raw"]["tests"][0]
        for got, want, what in ((t["classic"]["ss_between"], ssb, "SSb"), (t["classic"]["ss_within"], ssw, "SSw"),
                                (t["classic"]["f"], f, "F"), (t["welch"]["f"], fw, "Welch F"),
                                (t["welch"]["df2"], df2, "Welch df"), (t["eta2"], eta2, "eta2"),
                                (t["omega2"], omega2, "omega2")):
            _close(got, float(want), 1e-12 * abs(float(want)), f"{engine} {what}")


def test_effect_size_intervals_high_precision():
    """At the limits, the noncentral F distribution (40 digits, Poisson mixture of incomplete beta functions)
    of the observed F must give 0.975 and 0.025."""
    import mpmath as mp
    mp.mp.dps = 40

    def ncf_cdf(f, d1, d2, lam):
        x = mp.mpf(d1) * f / (mp.mpf(d1) * f + d2)
        return mp.nsum(lambda j: mp.exp(-mp.mpf(lam) / 2) * (mp.mpf(lam) / 2) ** j / mp.factorial(j)
                       * mp.betainc(mp.mpf(d1) / 2 + j, mp.mpf(d2) / 2, 0, x, regularized=True), [0, mp.inf])

    for engine in ENGINES:
        t = _plant(engine)["raw"]["tests"][0]
        f, d1, d2 = t["classic"]["f"], 2, 27
        for key, target in (("eta2_ci_low", 0.975), ("eta2_ci_high", 0.025)):
            lam = t[key] * d2 / (1 - t[key])                         # eta2 = lambda / (lambda + df2)
            _close(float(ncf_cdf(f, d1, d2, lam)), target, 1e-8, f"{engine} {key}")
        lam_hi = t["eta2_ci_high"] * d2 / (1 - t["eta2_ci_high"])
        _close(t["omega2_ci_high"], (lam_hi - d1) / (lam_hi + d2 + 1), 1e-12, f"{engine} omega2 high")
        assert t["omega2_ci_low"] == 0.0                              # lambda below df1


def test_studentized_range_tail():
    """For two means the studentized range is sqrt(2) |t|: P(Q >= q) = 2 P(T >= q / sqrt(2)), also far in the
    tail where 1 - cdf has no digits left; for more means the direct integral equals SciPy's value where that
    is accurate."""
    from scipy import stats
    for q, df in ((3.0, 10), (8.0, 20), (15.0, 40), (30.0, 100), (25.0, 1e8)):
        want = 2 * stats.t.sf(q / np.sqrt(2), df) if df < 1e7 else 2 * stats.norm.sf(q / np.sqrt(2))
        _close(python_engine._ptukey_direct(q, 2, df), want, 1e-9 * want, f"k=2 q={q} df={df}")
    for q, k, df in ((3.5, 3, 27), (4.4, 4, 60), (5.0, 6, 15)):
        want = float(stats.studentized_range.sf(q, k, df))
        _close(python_engine._ptukey_direct(q, k, df), want, 1e-9 * want, f"k={k} q={q}")
    if HAVE_R:
        df = pd.DataFrame({"y": np.r_[np.zeros(5), np.ones(5) * 4, np.ones(5) * 9] + np.tile([0, .3, -.2, .1, -.2], 3),
                           "g": [1.0] * 5 + [2.0] * 5 + [3.0] * 5})
        raws = [engines.get_engine(e).run("anova_oneway", df, {}, {"outcomes": ["y"], "group": ["g"]}) for e in ENGINES]
        for a, b in zip(raws[0]["tests"][0]["games_howell"] + raws[0]["tests"][0]["tukey"],
                        raws[1]["tests"][0]["games_howell"] + raws[1]["tests"][0]["tukey"]):
            assert a["p_adj"] < 1e-6
            _close(a["p_adj"], b["p_adj"], 1e-8 * a["p_adj"], "tiny post hoc p, R = Python")


def test_anova_engines_agree_and_edge_cases():
    rng = np.random.default_rng(3)
    df = pd.DataFrame({
        "y": np.r_[rng.normal(10, 2, 12), rng.normal(12, 4, 8), rng.normal(11, 1, 15), [7.0]],
        "z": np.r_[rng.normal(size=20), [np.nan] * 5, rng.normal(size=11)],
        "c": np.ones(36),
        "grp": ["a"] * 12 + ["b"] * 8 + ["c"] * 15 + ["d"],          # text groups; "d" has one case
    })
    raws = {}
    for engine in ENGINES:
        for groups in (None, ["a", "c", "b"]):
            s = Session(engine=engine)
            s.dataset = Dataset(df, source={})
            spec = AN.new_spec({"outcomes": ["y", "z", "c"], "group": ["grp"]}, {"groups": groups, "ci_level": 0.9})
            res = s.add_and_run(spec).result
            raws[(engine, str(groups))] = res
            text = results.render_text(res)
            y, z, c = res["raw"]["tests"]
            if groups is None:
                assert y["k"] == 4 and y.get("welch") is None and y["classic"]["f"] is not None   # one case in "d"
                assert any("Welch's F needs" in w for w in res["warnings"])
                assert len(y["tukey"]) == 6 and len(y["games_howell"]) == 3
                checks = s.check_assumptions(spec)
                assert any(ch.title.startswith("Group size") for ch in checks)
            else:
                assert y["k"] == 3 and y["welch"]["f"] is not None
                assert "c - a" in text and "b - c" in text              # order of the chosen groups: a, c, b
            assert z["missing"] == 5
            assert c["classic"].get("f") is None and c.get("eta2") is None   # constant outcome
    if len(ENGINES) == 2:
        for groups in ("None", str(["a", "c", "b"])):
            worst, diffs = compare(raws[("python", groups)]["raw"], raws[("r", groups)]["raw"], tolerances=AN.tolerances)
            assert not diffs, (groups, diffs[:5])


def test_anova_spec_errors():
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.csv"))
    for roles, opts in (({"outcomes": ["exam_score"], "group": []}, {}),
                        ({"outcomes": [], "group": ["faculty"]}, {}),
                        ({"outcomes": ["exam_score"], "group": ["faculty"]}, {"groups": [1]}),
                        ({"outcomes": ["exam_score"], "group": ["faculty"]}, {"groups": [1, 9]}),
                        ({"outcomes": ["exam_score"], "group": ["faculty"]}, {"groups": [1, 1]}),
                        ({"outcomes": ["exam_score"], "group": ["faculty"]}, {"ci_level": 2}),
                        ({"outcomes": ["exam_score"], "group": ["id"]}, {})):
        try:
            AN.check_spec(AN.new_spec(roles, opts), s.dataset)
        except analyses.SpecError:
            continue
        raise AssertionError(f"accepted {roles} {opts}")


def _script_frames(language, s, item):
    """results and posthoc from an ANOVA script."""
    code = s.script(item, language)
    with tempfile.TemporaryDirectory() as tmp:
        if language == "python":
            p = os.path.join(tmp, "s.py")
            with open(p, "w", encoding="utf-8") as f:
                f.write(code)
            with contextlib.redirect_stdout(io.StringIO()):
                g = runpy.run_path(p)
            return g["results"].to_dict("records"), g["posthoc"].to_dict("records")
        p, out = os.path.join(tmp, "s.R"), os.path.join(tmp, "out.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write(code)
        rs = engines.get_engine("r").rscript()
        subprocess.run([rs, "--vanilla", "-e",
                        f"source('{p.replace(os.sep, '/')}'); jsonlite::write_json(list(results = results, "
                        f"posthoc = posthoc), '{out.replace(os.sep, '/')}', digits = NA)"],
                       check=True, capture_output=True)
        with open(out, encoding="utf-8") as f:
            d = json.load(f)
        return d["results"], d["posthoc"]


def test_anova_scripts_reproduce_results():
    """The scripts use R's oneway.test / aov / TukeyHSD and SciPy's f_oneway / tukey_hsd."""
    s = Session(engine="python", verify=HAVE_R)
    s.open_data(os.path.join(EX, "students.sav"))
    item = s.add_and_run(AN.new_spec({"outcomes": ["exam_score", "study_hours"], "group": ["faculty"]}))
    tests = item.result["raw"]["tests"]
    for language in Session.script_languages(item):
        rows, post = _script_frames(language, s, item)
        for t, row in zip(tests, rows):
            for ours, theirs in (("welch.f", "welch_f"), ("welch.df2", "welch_df2"), ("welch.p", "welch_p"),
                                 ("classic.f", "f"), ("classic.p", "p"), ("eta2", "eta2")):
                v = t
                for part in ours.split("."):
                    v = v[part]
                _close(v, row[theirs], 1e-9 * max(1e-3, abs(v)), f"{language} {ours}")
        i = 0
        for t in tests:
            for test in ("tukey", "games_howell"):
                for r in t[test]:
                    row = next(x for x in post[i:] if x["test"] == test)
                    i = post.index(row) + 1
                    _close(r["diff"], row["diff"], 1e-12, f"{language} {test} diff")
                    _close(r["p_adj"], row["p"], 1e-7 * max(1e-3, r["p_adj"]), f"{language} {test} p")
                    # R's TukeyHSD uses qtukey(), exact to about 4 digits only
                    tol = 1e-3 if (language == "r" and test == "tukey") else 1e-7
                    _close(r["ci_low"], row["ci_low"], tol * max(1, abs(r["ci_low"])), f"{language} {test} low")


def test_anova_golden(update=False):
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    item = s.add_and_run(AN.new_spec({"outcomes": ["exam_score", "study_hours"], "group": ["faculty"]}))
    _check_golden("anova_students", item.result, update, AN.tolerances)
