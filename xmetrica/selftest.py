"""Self-test of an installed Xmetrica: known values (NIST) and R = Python on the example data.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import math
import os

import pandas as pd

from . import __version__, analyses, engines
from .data import Dataset, read_data
from .paths import examples_dir

# NIST StRD univariate summary statistics, certified values (mean, standard deviation).
# The data sets are built exactly as NIST defines them. Required number of correct digits (LRE):
# NumAcc4 is stored with 9 significant digits in front of the decimal part, so a double precision
# number holds its deviations to about 8 digits - no program can do better from double input.
MIN_LRE = {"NumAcc1": 9, "NumAcc2": 9, "NumAcc3": 9, "NumAcc4": 8}


def nist_sets() -> dict[str, tuple[list[float], float, float]]:
    def alternating(first: float, low: float, high: float) -> list[float]:
        return [first] + [low, high] * 500
    return {
        "NumAcc1": ([10000001.0, 10000003.0, 10000002.0], 10000002.0, 1.0),
        "NumAcc2": (alternating(1.2, 1.1, 1.3), 1.2, 0.1),
        "NumAcc3": (alternating(1000000.2, 1000000.1, 1000000.3), 1000000.2, 0.1),
        "NumAcc4": (alternating(10000000.2, 10000000.1, 10000000.3), 10000000.2, 0.1),
    }


def lre(value: float, certified: float) -> float:
    """Log relative error (number of correct significant digits), as used by NIST."""
    if value == certified:
        return 15.0
    return -math.log10(abs(value - certified) / abs(certified))


def compare_raw(a, b, tol=1e-9, path="") -> list[str]:
    """Differences between two raw results (relative tolerance)."""
    diffs = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            diffs += compare_raw(a.get(k), b.get(k), tol, f"{path}.{k}")
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} vs {len(b)}"]
        for i, (x, y) in enumerate(zip(a, b)):
            diffs += compare_raw(x, y, tol, f"{path}[{i}]")
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        # true relative difference; numbers that are both practically zero are equal (not p values)
        from .verify import ABS_FLOOR, is_probability
        floor = 1e-300 if is_probability(path.rsplit(".", 1)[-1].split("[")[0]) else ABS_FLOOR
        if abs(a - b) > max(tol * max(abs(a), abs(b)), floor):
            diffs.append(f"{path}: {a!r} vs {b!r}")
    elif a != b:
        diffs.append(f"{path}: {a!r} vs {b!r}")
    return diffs


def run_selftest() -> tuple[bool, str]:
    lines = [f"Xmetrica {__version__} self-test"]
    ok = True
    a = analyses.get("descriptives")
    names = [n for n, e in engines.ENGINES.items() if e.available()[0]]
    lines.append("Engines available: " + ", ".join(names))
    if "r" not in names:
        lines.append("  (R not found: " + engines.get_engine("r").available()[1] + ")")
    # 1. NIST certified values
    for set_name, (values, mean, sd) in nist_sets().items():
        ds = Dataset(pd.DataFrame({"x": values}))
        spec = a.new_spec({"variables": ["x"]})
        for en in names:
            raw = engines.get_engine(en).run("descriptives", ds.analysis_frame(["x"]), a.options(spec), spec["roles"])
            item = raw["variables"][0]
            l_mean, l_sd = lre(item["mean"], mean), lre(item["sd"], sd)
            good = l_mean >= 9 and l_sd >= MIN_LRE[set_name]
            ok &= good
            lines.append(f"  NIST {set_name:8s} {en:6s} mean LRE {min(l_mean, 15):4.1f}, SD LRE {min(l_sd, 15):4.1f}  "
                         f"{'ok' if good else 'FAILED'}")
    # 2. R and Python give the same numbers on the example data
    path = os.path.join(examples_dir(), "students.csv")
    if os.path.isfile(path) and len(names) > 1:
        ds = read_data(path)
        cols = ["age", "study_hours", "exam_score", "satisfaction"]
        for method in ("weighted", "linear"):
            spec = a.new_spec({"variables": cols}, {"percentile_method": method})
            raws = [engines.get_engine(en).run("descriptives", ds.analysis_frame(cols), a.options(spec), spec["roles"])
                    for en in names]
            diffs = compare_raw(raws[0], raws[1])
            ok &= not diffs
            lines.append(f"  R = Python, descriptives ({method} percentiles): "
                         + ("ok" if not diffs else "FAILED " + "; ".join(diffs[:5])))
    elif len(names) < 2:
        lines.append("  R = Python comparison skipped (only one engine available)")
    # 3. t-tests on Student's (1908) sleep data against published values
    sleep1 = [0.7, -1.6, -0.2, -1.2, -0.1, 3.4, 3.7, 0.8, 0.0, 2.0]
    sleep2 = [1.9, 0.8, 1.1, 0.1, -0.1, 4.4, 5.5, 1.6, 4.6, 3.4]
    long = pd.DataFrame({"extra": sleep1 + sleep2, "drug": [1] * 10 + [2] * 10})
    wide = pd.DataFrame({"d1": sleep1, "d2": sleep2})
    ind = analyses.get("ttest_independent").new_spec({"outcomes": ["extra"], "group": ["drug"]})
    par = analyses.get("ttest_paired").new_spec({"first": ["d1"], "second": ["d2"]})
    for en in names:
        eng = engines.get_engine(en)
        a1 = analyses.get("ttest_independent")
        w = eng.run(a1.id, a1.frame(ind, Dataset(long)), a1.options(ind), a1.engine_roles(ind))["tests"][0]["welch"]
        a2 = analyses.get("ttest_paired")
        p = eng.run(a2.id, a2.frame(par, Dataset(wide)), a2.options(par), a2.engine_roles(par))["tests"][0]
        good = (abs(w["t"] + 1.8608) < 5e-5 and abs(w["df"] - 17.776) < 5e-4 and abs(w["p"] - 0.07939) < 5e-6
                and abs(p["t"] + 4.0621) < 5e-5 and abs(p["p"] - 0.002833) < 5e-7)
        ok &= good
        lines.append(f"  t-tests, Student's sleep data (published values) {en:6s} {'ok' if good else 'FAILED'}")
    # 4. chi-square and Fisher's exact test against published values (Agresti 2007, Tables 2.5 and 2.8)
    def from_table(table):
        rows = [(i + 1, j + 1) for i, r in enumerate(table) for j, n in enumerate(r) for _ in range(n)]
        return Dataset(pd.DataFrame(rows, columns=["a", "b"], dtype=float))
    ct = analyses.get("crosstab")
    spec = ct.new_spec({"rows": ["a"], "columns": ["b"]})
    for en in names:
        eng = engines.get_engine(en)
        party = from_table([[762, 327, 468], [484, 239, 477]])
        tea = from_table([[3, 1], [1, 3]])
        t1 = eng.run(ct.id, ct.frame(spec, party), ct.options(spec), ct.engine_roles(spec))["tables"][0]
        t2 = eng.run(ct.id, ct.frame(spec, tea), ct.options(spec), ct.engine_roles(spec))["tables"][0]
        good = (abs(t1["chi2"] - 30.0701) < 5e-5 and t1["df"] == 2 and abs(t1["p"] - 2.9536e-07) < 5e-11
                and abs(t2["fisher_p"] - 0.485714) < 5e-7)
        ok &= good
        lines.append(f"  chi-square and Fisher's exact test (published values) {en:6s} {'ok' if good else 'FAILED'}")
    # 5. correlations: Hollander & Wolfe (1973), the example of R's cor.test help page
    hw = Dataset(pd.DataFrame({"x": [44.4, 45.9, 41.9, 53.3, 44.7, 44.1, 50.7, 45.2, 60.1],
                               "y": [2.6, 3.1, 2.5, 5.0, 3.6, 4.0, 5.2, 2.8, 3.8]}))
    co = analyses.get("correlation")
    spec = co.new_spec({"variables": ["x", "y"]}, {"methods": ["pearson", "spearman"]})
    for en in names:
        pr, sp = engines.get_engine(en).run(co.id, co.frame(spec, hw), co.options(spec), co.engine_roles(spec))["pairs"]
        good = (abs(pr["r"] - 0.5711816) < 5e-8 and abs(pr["p"] - 0.1082) < 5e-5
                and abs(pr["ci_low"] + 0.1497426) < 5e-8 and abs(pr["ci_high"] - 0.8955795) < 5e-8
                and abs(sp["r"] - 0.6) < 1e-12)
        ok &= good
        lines.append(f"  correlations, Hollander & Wolfe (published values) {en:6s} {'ok' if good else 'FAILED'}")
    # 6. one-way ANOVA: Dobson's (1983) plant growth data (R's PlantGrowth)
    plant = Dataset(pd.DataFrame({"w": [4.17, 5.58, 5.18, 6.11, 4.50, 4.61, 5.17, 4.53, 5.33, 5.14,
                                        4.81, 4.17, 4.41, 3.59, 5.87, 3.83, 6.03, 4.89, 4.32, 4.69,
                                        6.31, 5.12, 5.54, 5.50, 5.37, 5.29, 4.92, 6.15, 5.80, 5.26],
                                  "g": [1] * 10 + [2] * 10 + [3] * 10}))
    an = analyses.get("anova_oneway")
    spec = an.new_spec({"outcomes": ["w"], "group": ["g"]})
    for en in names:
        t = engines.get_engine(en).run(an.id, an.frame(spec, plant), an.options(spec), an.engine_roles(spec))["tests"][0]
        good = (abs(t["classic"]["f"] - 4.846088) < 5e-7 and abs(t["classic"]["p"] - 0.01590996) < 5e-9
                and abs(t["welch"]["f"] - 5.181) < 5e-4 and abs(t["welch"]["p"] - 0.01739) < 5e-6
                and abs(t["tukey"][2]["p_adj"] - 0.0120064240) < 5e-10)
        ok &= good
        lines.append(f"  one-way ANOVA, plant growth (published values) {en:6s} {'ok' if good else 'FAILED'}")
    # 7. linear regression: NIST StRD Longley, certified values (at least 8 correct digits)
    longley = Dataset(pd.DataFrame({
        "y": [60323, 61122, 60171, 61187, 63221, 63639, 64989, 63761, 66019, 67857, 68169, 66513, 68655, 69564,
              69331, 70551],
        "x1": [83.0, 88.5, 88.2, 89.5, 96.2, 98.1, 99.0, 100.0, 101.2, 104.6, 108.4, 110.8, 112.6, 114.2, 115.7, 116.9],
        "x2": [234289, 259426, 258054, 284599, 328975, 346999, 365385, 363112, 397469, 419180, 442769, 444546,
               482704, 502601, 518173, 554894],
        "x3": [2356, 2325, 3682, 3351, 2099, 1932, 1870, 3578, 2904, 2822, 2936, 4681, 3813, 3931, 4806, 4007],
        "x4": [1590, 1456, 1616, 1650, 3099, 3594, 3547, 3350, 3048, 2857, 2798, 2637, 2552, 2514, 2572, 2827],
        "x5": [107608, 108632, 109773, 110929, 112075, 113270, 115094, 116219, 117388, 118734, 120445, 121950,
               123366, 125368, 127852, 130081],
        "x6": list(range(1947, 1963))}, dtype=float))
    certified = [-3482258.63459582, 15.0618722713733, -0.358191792925910e-01, -2.02022980381683,
                 -1.03322686717359, -0.511041056535807e-01, 1829.15146461355]
    rg = analyses.get("regression_linear")
    spec = rg.new_spec({"outcome": ["y"], "predictors": [f"x{i}" for i in range(1, 7)]})
    for en in names:
        eng = engines.get_engine(en)
        if not eng.supports(rg.id):
            lines.append(f"  linear regression, NIST Longley                     {en:6s} skipped (statsmodels missing)")
            continue
        f = rg.frame(spec, longley)
        b = eng.run(rg.id, f, rg.options(spec), rg.roles_for_frame(spec, f))["blocks"][0]
        lre_min = min(lre(c["b"], w) for c, w in zip(b["coefficients"], certified))
        good = lre_min >= 8
        ok &= good
        lines.append(f"  linear regression, NIST Longley (LRE {lre_min:4.1f})            {en:6s} {'ok' if good else 'FAILED'}")
    # 8. logistic regression: the Challenger O-ring data (Dalal, Fowlkes & Hoadley, 1989)
    ch = Dataset(pd.DataFrame({"damage": [0, 1, 0, 0, 0, 0, 0, 0, 1, 1, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 1, 0, 1],
                               "temp": [66, 70, 69, 68, 67, 72, 73, 70, 57, 63, 70, 78, 67, 53, 67, 75, 70, 81, 76,
                                        79, 75, 76, 58]}, dtype=float))
    ch.variable("temp").measure = "scale"
    lg = analyses.get("regression_logistic")
    spec = lg.new_spec({"outcome": ["damage"], "predictors": ["temp"]})
    for en in names:
        eng = engines.get_engine(en)
        if not eng.supports(lg.id):
            lines.append(f"  logistic regression, Challenger                   {en:6s} skipped (statsmodels missing)")
            continue
        f = lg.frame(spec, ch)
        c = eng.run(lg.id, f, lg.options(spec), lg.roles_for_frame(spec, f))["blocks"][0]["coefficients"]
        good = abs(c[0]["b"] - 15.0429016) < 1e-6 and abs(c[1]["b"] + 0.23216274) < 1e-7
        ok &= good
        lines.append(f"  logistic regression, Challenger (published)         {en:6s} {'ok' if good else 'FAILED'}")
    # 9. rank-based tests: Hollander & Wolfe's examples (as in R's wilcox.test, kruskal.test help pages)
    hw = Dataset(pd.DataFrame({"v": [0.80, 0.83, 1.89, 1.04, 1.45, 1.38, 1.91, 1.64, 0.73, 1.46,
                                     1.15, 0.88, 0.90, 0.74, 1.21],
                               "g": [1.0] * 10 + [2.0] * 5}))
    hw.variable("v").measure = "scale"
    kw = Dataset(pd.DataFrame({"v": [2.9, 3.0, 2.5, 2.6, 3.2, 3.8, 2.7, 4.0, 2.4, 2.8, 3.4, 3.7, 2.2, 2.0],
                               "g": [1.0] * 5 + [2.0] * 4 + [3.0] * 5}))
    kw.variable("v").measure = "scale"
    mw, kr = analyses.get("mannwhitney"), analyses.get("kruskal")
    s1 = mw.new_spec({"outcomes": ["v"], "group": ["g"]})
    s2 = kr.new_spec({"outcomes": ["v"], "group": ["g"]})
    for en in names:
        eng = engines.get_engine(en)
        f = mw.frame(s1, hw)
        t = eng.run(mw.id, f, mw.options(s1), mw.roles_for_frame(s1, f))["tests"][0]
        f = kr.frame(s2, kw)
        h = eng.run(kr.id, f, kr.options(s2), kr.roles_for_frame(s2, f))["tests"][0]
        good = t["u"] == 35 and abs(t["p"] - 0.22067136192) < 1e-10 and abs(h["h"] - 0.771428571428571) < 1e-12
        ok &= good
        lines.append(f"  Mann-Whitney U and Kruskal-Wallis (published)       {en:6s} {'ok' if good else 'FAILED'}")
    # 10. scale reliability: alpha of the attitude data (psych package) and omega (lavaan)
    from .validation import ATTITUDE
    rel = analyses.get("reliability")
    att = Dataset(pd.DataFrame(ATTITUDE, dtype=float))
    spec = rel.new_spec({"items": list(ATTITUDE)})
    for en in names:
        t = engines.get_engine(en).run(rel.id, rel.frame(spec, att), rel.options(spec), rel.engine_roles(spec))
        good = abs(t["alpha"] - 0.8431427696) < 1e-9 and abs(t["omega"] - 0.8563268) < 1e-6
        ok &= good
        lines.append(f"  Cronbach's alpha and McDonald's omega (attitude)    {en:6s} {'ok' if good else 'FAILED'}")
    # 11. factor analysis of the same data (factanal and varimax of R)
    fac = analyses.get("factor")
    spec = fac.new_spec({"items": list(ATTITUDE)}, {"n_factors": 2, "extraction": "ml", "rotation": "varimax"})
    for en in names:
        t = engines.get_engine(en).run(fac.id, fac.frame(spec, att), fac.options(spec), fac.engine_roles(spec))
        good = (t["status"] == "ok" and abs(t["kmo"] - 0.763275432159) < 1e-9 and abs(t["chi2"] - 5.47420119401) < 1e-7
                and abs(t["items"][0]["loadings"][0] - 0.88202714699) < 1e-7)
        ok &= good
        lines.append(f"  Factor analysis (attitude)                          {en:6s} {'ok' if good else 'FAILED'}")
    lines.append("SELFTEST PASSED" if ok else "SELFTEST FAILED")
    return ok, "\n".join(lines)
