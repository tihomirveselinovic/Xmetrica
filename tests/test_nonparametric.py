"""Tests for the rank-based tests: Mann-Whitney U, Wilcoxon signed-rank (paired and one sample),
Kruskal-Wallis with Dunn's test, Friedman.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from test_core import EX, HAVE_R, _check_golden, _close, _script_numbers  # noqa: E402
from xmetrica import analyses, results  # noqa: E402
from xmetrica.core import Session  # noqa: E402
from xmetrica.data import Dataset  # noqa: E402
from xmetrica.verify import compare  # noqa: E402

ENGINES = ["python"] + (["r"] if HAVE_R else [])

# Hollander & Wolfe's examples, as in the help pages of R's wilcox.test, kruskal.test and friedman.test
HW_X = [0.80, 0.83, 1.89, 1.04, 1.45, 1.38, 1.91, 1.64, 0.73, 1.46]
HW_Y = [1.15, 0.88, 0.90, 0.74, 1.21]
DEP_X = [1.83, 0.50, 1.62, 2.48, 1.68, 1.88, 1.55, 3.06, 1.30]
DEP_Y = [0.878, 0.647, 0.598, 2.05, 1.06, 1.29, 1.06, 3.14, 1.29]
KW = {1: [2.9, 3.0, 2.5, 2.6, 3.2], 2: [3.8, 2.7, 4.0, 2.4], 3: [2.8, 3.4, 3.7, 2.2, 2.0]}
ROUNDING = [[5.40, 5.50, 5.55], [5.85, 5.70, 5.75], [5.20, 5.60, 5.50], [5.55, 5.50, 5.40], [5.90, 5.85, 5.70],
            [5.45, 5.55, 5.60], [5.40, 5.40, 5.35], [5.45, 5.50, 5.35], [5.25, 5.15, 5.00], [5.85, 5.80, 5.70],
            [5.25, 5.20, 5.10], [5.65, 5.55, 5.45], [5.60, 5.35, 5.45], [5.05, 5.00, 4.95], [5.50, 5.50, 5.40],
            [5.45, 5.55, 5.50], [5.55, 5.55, 5.35], [5.45, 5.50, 5.55], [5.50, 5.45, 5.25], [5.65, 5.60, 5.40],
            [5.70, 5.65, 5.55], [6.30, 6.30, 6.25]]


def _run(engine, df, aid, roles, **opts):
    s = Session(engine=engine)
    s.dataset = Dataset(df, source={})
    for v in s.dataset.variables:
        if v.type == "numeric" and v.name not in ("g",):
            v.measure = "scale"
    spec = analyses.get(aid).new_spec(roles, opts)
    return s, spec, s.add_and_run(spec).result


def test_published_values():
    """U = 35 (H&W), V = W+ = 40, H = 0.7714 (df 2, p = .68), Friedman chi-square = 11.143 (df 2, p = .003805);
    normal-approximation p-values as R's wilcox.test(exact = FALSE, correct = FALSE)."""
    for engine in ENGINES:
        df = pd.DataFrame({"v": HW_X + HW_Y, "g": [1.0] * 10 + [2.0] * 5})
        _s, _sp, r = _run(engine, df, "mannwhitney", {"outcomes": ["v"], "group": ["g"]})
        t = r["raw"]["tests"][0]
        assert t["u"] == 35 and (t["n1"], t["n2"]) == (10, 5)
        _close(t["p"], 0.22067136192, 1e-10, f"{engine} MW p")
        _close(t["rank_biserial"], 2 * 35 / 50 - 1, 1e-12, f"{engine} MW rb")
        df = pd.DataFrame({"a": DEP_X, "b": DEP_Y})
        _s, _sp, r = _run(engine, df, "wilcoxon_paired", {"first": ["a"], "second": ["b"]})
        t = r["raw"]["tests"][0]
        assert t["w_plus"] == 40 and t["w_minus"] == 5
        _close(t["p"], 0.0381517101734, 1e-12, f"{engine} W p")
        _close(t["rank_biserial"], 35 / 45, 1e-12, f"{engine} W rb")
        df = pd.DataFrame({"v": sum(KW.values(), []), "g": [float(k) for k, v in KW.items() for _ in v]})
        _s, _sp, r = _run(engine, df, "kruskal", {"outcomes": ["v"], "group": ["g"]})
        t = r["raw"]["tests"][0]
        _close(t["h"], 0.771428571428571, 1e-12, f"{engine} H")
        assert t["df"] == 2
        _close(t["p"], np.exp(-t["h"] / 2), 1e-14, f"{engine} KW p")   # chi-square, df = 2
        _close(t["epsilon2"], t["h"] * 15 / (14 ** 2 - 1), 1e-14, f"{engine} eps2")
        df = pd.DataFrame(ROUNDING, columns=["round", "narrow", "wide"])
        _s, _sp, r = _run(engine, df, "friedman", {"measures": ["round", "narrow", "wide"]})
        raw = r["raw"]
        _close(raw["chi2"], 11.142857142857, 1e-10, f"{engine} Friedman")
        _close(raw["p"], 0.003805041, 1e-9, f"{engine} Friedman p")
        _close(raw["kendall_w"], raw["chi2"] / (22 * 2), 1e-14, f"{engine} W")


def test_one_sample_equals_paired_against_constant():
    rng = np.random.default_rng(3)
    x = np.round(rng.normal(5, 2, 30), 1)
    for engine in ENGINES:
        _s, _sp, r1 = _run(engine, pd.DataFrame({"x": x}), "wilcoxon_one", {"variables": ["x"]}, test_value=5,
                           alternative="less")
        _s, _sp, r2 = _run(engine, pd.DataFrame({"x": x, "c": np.full(30, 5.0)}), "wilcoxon_paired",
                           {"first": ["x"], "second": ["c"]}, alternative="less")
        a, b = r1["raw"]["tests"][0], r2["raw"]["tests"][0]
        for k in ("n_nonzero", "w_plus", "z", "p", "r", "rank_biserial", "rb_ci_low", "rb_ci_high"):
            _close(a[k], b[k], 1e-12, f"{engine} {k}")


def test_formulas_by_hand():
    """Tie-corrected z, the rank-biserial interval (Fisher z, effectsize's standard errors) and Dunn's z."""
    from scipy import stats
    x1 = [1, 2, 2, 3, 5, 5, 7]
    x2 = [2, 4, 5, 5, 6, 8, 8, 9]
    df = pd.DataFrame({"v": x1 + x2, "g": [1.0] * 7 + [2.0] * 8}, dtype=float)
    r = stats.rankdata(x1 + x2)
    n1, n2, n = 7, 8, 15
    u1 = r[:7].sum() - n1 * (n1 + 1) / 2
    _v, t = np.unique(r, return_counts=True)
    z = (u1 - n1 * n2 / 2) / np.sqrt(n1 * n2 / 12 * ((n + 1) - (t ** 3 - t).sum() / (n * (n - 1))))
    rb = 2 * u1 / (n1 * n2) - 1
    se = np.sqrt((n1 + n2 + 1) / (3 * n1 * n2))
    for engine in ENGINES:
        _s, _sp, res = _run(engine, df, "mannwhitney", {"outcomes": ["v"], "group": ["g"]}, ci_level=0.9)
        tt = res["raw"]["tests"][0]
        _close(tt["z"], z, 1e-12, f"{engine} z")
        _close(tt["r"], z / np.sqrt(n), 1e-12, f"{engine} r")
        q = stats.norm.ppf(0.95)
        _close(tt["rb_ci_low"], np.tanh(np.arctanh(rb) - q * se), 1e-12, f"{engine} rb low")
        _close(tt["rb_ci_high"], np.tanh(np.arctanh(rb) + q * se), 1e-12, f"{engine} rb high")
    # Dunn
    groups = {1: [1, 3, 3, 4], 2: [5, 6, 6, 7, 9], 3: [2, 3, 8, 9, 9, 10]}
    vals = sum(groups.values(), [])
    rr = stats.rankdata(vals)
    N = len(vals)
    _v, t = np.unique(rr, return_counts=True)
    s2 = N * (N + 1) / 12 - (t ** 3 - t).sum() / (12 * (N - 1))
    mr = {1: rr[:4].mean(), 2: rr[4:9].mean(), 3: rr[9:].mean()}
    zs = {(1, 2): (mr[2] - mr[1]) / np.sqrt(s2 * (1 / 4 + 1 / 5)), (1, 3): (mr[3] - mr[1]) / np.sqrt(s2 * (1 / 4 + 1 / 6)),
          (2, 3): (mr[3] - mr[2]) / np.sqrt(s2 * (1 / 5 + 1 / 6))}
    df = pd.DataFrame({"v": vals, "g": [float(k) for k, v in groups.items() for _ in v]}, dtype=float)
    for engine in ENGINES:
        _s, _sp, res = _run(engine, df, "kruskal", {"outcomes": ["v"], "group": ["g"]})
        dunn = {(d["g1"], d["g2"]): d for d in res["raw"]["tests"][0]["dunn"]}
        ps = sorted((2 * stats.norm.sf(abs(z)), k) for k, z in zs.items())
        holm, run = {}, 0
        for i, (p, k) in enumerate(ps):
            run = max(run, min(1, (3 - i) * p))
            holm[k] = run
        for k, z in zs.items():
            _close(dunn[k]["z"], z, 1e-12, f"{engine} Dunn z {k}")
            _close(dunn[k]["p_adj"], holm[k], 1e-12, f"{engine} Dunn Holm {k}")


def test_engines_agree_and_edge_cases():
    rng = np.random.default_rng(8)
    n = 60
    df = pd.DataFrame({
        "score": np.round(rng.normal(10, 3, n)),                # many ties
        "after": np.round(rng.normal(11, 3, n)),
        "third": np.round(rng.normal(12, 3, n)),
        "group": rng.choice(["a", "b", "c"], n),
    })
    df.loc[[2, 9], "score"] = np.nan
    df.loc[5, "group"] = None
    df.loc[[11, 12, 13], "after"] = df.loc[[11, 12, 13], "score"]     # zero differences
    cases = [("mannwhitney", {"outcomes": ["score", "after"], "group": ["group"]}, {"groups": ["c", "a"],
                                                                                    "alternative": "greater"}),
             ("wilcoxon_paired", {"first": ["score"], "second": ["after"]}, {"alternative": "less", "ci_level": 0.9}),
             ("wilcoxon_one", {"variables": ["score", "after"]}, {"test_value": 10}),
             ("kruskal", {"outcomes": ["score"], "group": ["group"]}, {"groups": ["b", "c", "a"]}),
             ("friedman", {"measures": ["score", "after", "third"]}, {})]
    for aid, roles, opts in cases:
        raws = {}
        for engine in ENGINES:
            s, spec, res = _run(engine, df, aid, roles, **opts)
            raws[engine] = res
            text = results.render_text(res)
            assert "In plain words" in text, aid
            assert s.check_assumptions(spec)
        if aid == "wilcoxon_paired":
            t = raws["python"]["raw"]["tests"][0]
            assert t["n"] - t["n_nonzero"] >= 3
        if len(ENGINES) == 2:
            worst, diffs = compare(raws["python"]["raw"], raws["r"]["raw"], tolerances=analyses.get(aid).tolerances)
            assert not diffs, (aid, diffs[:5])


def test_rank_based_alternative_is_suggested():
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    checks = s.check_assumptions(analyses.get("ttest_independent").new_spec(
        {"outcomes": ["satisfaction"], "group": ["gender"]}, {"alternative": "less"}))
    sug = [c for c in checks if c.suggest]
    assert sug and sug[0].suggest["analysis"] == "mannwhitney"
    assert sug[0].suggest["options"]["alternative"] == "less"
    rng = np.random.default_rng(1)
    skew = pd.DataFrame({"y": np.r_[rng.exponential(1, 12) ** 3, rng.exponential(2, 12) ** 3, rng.exponential(1, 12) ** 3],
                         "g": [1.0] * 12 + [2.0] * 12 + [3.0] * 12})
    s.dataset = Dataset(skew, source={})
    s.dataset.variable("y").measure = "scale"
    checks = s.check_assumptions(analyses.get("anova_oneway").new_spec({"outcomes": ["y"], "group": ["g"]}))
    sug = [c for c in checks if c.suggest]
    assert sug and sug[0].suggest["analysis"] == "kruskal"
    analyses.get("kruskal").check_spec(sug[0].suggest, s.dataset)
    # a small, clearly skewed sample: suggested; the same shape with 36 cases is left to the t-test
    s.dataset = Dataset(skew.iloc[:15].copy(), source={})
    s.dataset.variable("y").measure = "scale"
    checks = s.check_assumptions(analyses.get("ttest_one").new_spec({"variables": ["y"]}, {"test_value": 1}))
    assert [c.suggest["analysis"] for c in checks if c.suggest] == ["wilcoxon_one"]
    s.dataset = Dataset(skew, source={})
    s.dataset.variable("y").measure = "scale"
    checks = s.check_assumptions(analyses.get("ttest_one").new_spec({"variables": ["y"]}, {"test_value": 1}))
    assert not [c for c in checks if c.suggest]


def test_scripts_reproduce_results():
    """The scripts use R's wilcox.test / kruskal.test / friedman.test and SciPy's mannwhitneyu / wilcoxon /
    kruskal / friedmanchisquare."""
    s = Session(engine="python", verify=HAVE_R)
    s.open_data(os.path.join(EX, "students.sav"))
    cases = [("mannwhitney", {"outcomes": ["exam_score", "satisfaction"], "group": ["gender"]}, {"alternative": "less"},
              ("u", "p", "rank_biserial")),
             ("wilcoxon_paired", {"first": ["study_hours"], "second": ["satisfaction"]}, {}, ("w_plus", "p")),
             ("wilcoxon_one", {"variables": ["exam_score"]}, {"test_value": 62}, ("w_plus", "p")),
             ("kruskal", {"outcomes": ["exam_score", "study_hours"], "group": ["faculty"]}, {}, ("h", "p", "epsilon2"))]
    for aid, roles, opts, keys in cases:
        item = s.add_and_run(analyses.get(aid).new_spec(roles, opts))
        for language in Session.script_languages(item):
            rows = _script_numbers(language, s, item)
            for t, row in zip(item.result["raw"]["tests"], rows):
                for k in keys:
                    _close(t[k], row[k], 1e-9 * max(1e-3, abs(t[k])), f"{aid} {language} {k}")
    item = s.add_and_run(analyses.get("friedman").new_spec({"measures": ["study_hours", "age", "exam_score"]}))
    for language in Session.script_languages(item):
        row = _script_numbers(language, s, item)[0]
        for k in ("chi2", "p", "kendall_w"):
            _close(item.result["raw"][k], row[k], 1e-9 * max(1e-3, abs(item.result["raw"][k])), f"friedman {language} {k}")


def test_nonparametric_golden(update=False):
    s = Session(engine="python")
    s.open_data(os.path.join(EX, "students.sav"))
    item = s.add_and_run(analyses.get("mannwhitney").new_spec({"outcomes": ["exam_score", "satisfaction"],
                                                               "group": ["gender"]}))
    _check_golden("mannwhitney_students", item.result, update, analyses.get("mannwhitney").tolerances)
    item = s.add_and_run(analyses.get("kruskal").new_spec({"outcomes": ["exam_score"], "group": ["faculty"]}))
    _check_golden("kruskal_students", item.result, update)
