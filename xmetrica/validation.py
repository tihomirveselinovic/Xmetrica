"""Validation report: every analysis against published reference values, computed now, in every
available engine, and R against Python on the example data.

    python -m xmetrica.validation [--md report.md] [--pdf report.pdf]

The same report is made in the program (Help > Validation report), so anyone can check the results
on their own computer. The complete test suite (tests/run_tests.py) goes further: exact and
high-precision computations, edge cases and the generated scripts; see VALIDATION.md.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import datetime
import os
import platform
import sys
from dataclasses import dataclass, field
from typing import Callable

import pandas as pd

from . import __version__, analyses, engines, verify
from .data import Dataset, read_data
from .paths import examples_dir
from .selftest import lre, nist_sets


@dataclass
class Value:
    label: str
    get: Callable[[dict], float]
    published: str            # as printed in the source; its last digit sets the tolerance
    lre_min: float | None = None   # certified data: required number of correct digits instead

    def tolerance(self) -> float:
        s = self.published.lower().lstrip("-")
        mant, _, exp = s.partition("e")
        decimals = len(mant.split(".")[1]) if "." in mant else 0
        return 0.5 * 10 ** (-decimals + (int(exp) if exp else 0))


@dataclass
class Reference:
    analysis: str
    title: str
    source: str
    data: Callable[[], Dataset]
    roles: dict
    options: dict = field(default_factory=dict)
    values: list[Value] = field(default_factory=list)


def _ds(frame: dict, scale: tuple = ()) -> Dataset:
    ds = Dataset(pd.DataFrame(frame, dtype=float))
    for n in scale:
        ds.variable(n).measure = "scale"
    return ds


def _table(table):
    rows = [(i + 1, j + 1) for i, r in enumerate(table) for j, n in enumerate(r) for _ in range(n)]
    return Dataset(pd.DataFrame(rows, columns=["a", "b"], dtype=float))


SLEEP1 = [0.7, -1.6, -0.2, -1.2, -0.1, 3.4, 3.7, 0.8, 0.0, 2.0]
SLEEP2 = [1.9, 0.8, 1.1, 0.1, -0.1, 4.4, 5.5, 1.6, 4.6, 3.4]
PLANT = [4.17, 5.58, 5.18, 6.11, 4.50, 4.61, 5.17, 4.53, 5.33, 5.14, 4.81, 4.17, 4.41, 3.59, 5.87, 3.83, 6.03,
         4.89, 4.32, 4.69, 6.31, 5.12, 5.54, 5.50, 5.37, 5.29, 4.92, 6.15, 5.80, 5.26]
LONGLEY = {
    "y": [60323, 61122, 60171, 61187, 63221, 63639, 64989, 63761, 66019, 67857, 68169, 66513, 68655, 69564, 69331,
          70551],
    "x1": [83.0, 88.5, 88.2, 89.5, 96.2, 98.1, 99.0, 100.0, 101.2, 104.6, 108.4, 110.8, 112.6, 114.2, 115.7, 116.9],
    "x2": [234289, 259426, 258054, 284599, 328975, 346999, 365385, 363112, 397469, 419180, 442769, 444546, 482704,
           502601, 518173, 554894],
    "x3": [2356, 2325, 3682, 3351, 2099, 1932, 1870, 3578, 2904, 2822, 2936, 4681, 3813, 3931, 4806, 4007],
    "x4": [1590, 1456, 1616, 1650, 3099, 3594, 3547, 3350, 3048, 2857, 2798, 2637, 2552, 2514, 2572, 2827],
    "x5": [107608, 108632, 109773, 110929, 112075, 113270, 115094, 116219, 117388, 118734, 120445, 121950, 123366,
           125368, 127852, 130081],
    "x6": list(range(1947, 1963))}
LONGLEY_B = ["-3482258.63459582", "15.0618722713733", "-0.0358191792925910", "-2.02022980381683",
             "-1.03322686717359", "-0.0511041056535807", "1829.15146461355"]
LONGLEY_SE = ["890420.383607373", "84.9149257747669", "0.0334910077722432", "0.488399681651699",
              "0.214274163161675", "0.226073200069370", "455.478499142212"]
ROUNDING = [[5.40, 5.50, 5.55], [5.85, 5.70, 5.75], [5.20, 5.60, 5.50], [5.55, 5.50, 5.40], [5.90, 5.85, 5.70],
            [5.45, 5.55, 5.60], [5.40, 5.40, 5.35], [5.45, 5.50, 5.35], [5.25, 5.15, 5.00], [5.85, 5.80, 5.70],
            [5.25, 5.20, 5.10], [5.65, 5.55, 5.45], [5.60, 5.35, 5.45], [5.05, 5.00, 4.95], [5.50, 5.50, 5.40],
            [5.45, 5.55, 5.50], [5.55, 5.55, 5.35], [5.45, 5.50, 5.55], [5.50, 5.45, 5.25], [5.65, 5.60, 5.40],
            [5.70, 5.65, 5.55], [6.30, 6.30, 6.25]]

# Chatterjee & Price (1977), 30 departments; the attitude data of R
ATTITUDE = {
    "rating": [43, 63, 71, 61, 81, 43, 58, 71, 72, 67, 64, 67, 69, 68, 77, 81, 74, 65, 65, 50, 50, 64, 53, 40, 63,
        66, 78, 48, 85, 82],
    "complaints": [51, 64, 70, 63, 78, 55, 67, 75, 82, 61, 53, 60, 62, 83, 77, 90, 85, 60, 70, 58, 40, 61, 66, 37,
        54, 77, 75, 57, 85, 82],
    "privileges": [30, 51, 68, 45, 56, 49, 42, 50, 72, 45, 53, 47, 57, 83, 54, 50, 64, 65, 46, 68, 33, 52, 52, 42,
        42, 66, 58, 44, 71, 39],
    "learning": [39, 54, 69, 47, 66, 44, 56, 55, 67, 47, 58, 39, 42, 45, 72, 72, 69, 75, 57, 54, 34, 62, 50, 58, 48,
        63, 74, 45, 71, 59],
    "raises": [61, 63, 76, 54, 71, 54, 66, 70, 71, 62, 58, 59, 55, 59, 79, 60, 79, 55, 75, 64, 43, 66, 63, 50, 66,
        88, 80, 51, 77, 64],
    "critical": [92, 73, 86, 84, 83, 49, 68, 66, 83, 80, 67, 74, 63, 77, 77, 54, 79, 80, 85, 78, 64, 80, 80, 57, 75,
        76, 78, 83, 74, 78],
    "advance": [45, 47, 48, 35, 47, 34, 35, 41, 31, 41, 34, 41, 25, 35, 46, 36, 63, 60, 46, 52, 33, 41, 37, 49, 33,
        72, 49, 38, 55, 39],
}


TOOTH = [4.2, 11.5, 7.3, 5.8, 6.4, 10.0, 11.2, 11.2, 5.2, 7.0, 16.5, 16.5, 15.2, 17.3, 22.5, 17.3, 13.6, 14.5, 18.8,
         15.5, 23.6, 18.5, 33.9, 25.5, 26.4, 32.5, 26.7, 21.5, 23.3, 29.5, 15.2, 21.5, 17.6, 9.7, 14.5, 10.0,
         8.2, 9.4, 16.5, 9.7, 19.7, 23.3, 23.6, 26.4, 20.0, 25.2, 25.8, 21.2, 14.5, 27.3, 25.5, 26.4, 22.4,
         24.5, 24.8, 30.9, 26.4, 27.3, 29.4, 23.0]
TOOTH_SUPPLEMENT = [2] * 30 + [1] * 30
TOOTH_DOSE = ([1] * 10 + [2] * 10 + [3] * 10) * 2
REACTION = [[420, 420, 480, 420, 540, 360, 480, 480, 540, 480],
            [420, 480, 480, 540, 660, 420, 480, 600, 600, 420],
            [480, 480, 540, 540, 540, 360, 600, 660, 540, 540],
            [480, 360, 660, 480, 480, 360, 540, 540, 480, 540],
            [600, 480, 780, 780, 660, 480, 720, 720, 720, 660],
            [780, 600, 780, 900, 720, 540, 840, 900, 780, 780]]


def references() -> list[Reference]:
    refs = []
    for name, (vals, mean, sd) in nist_sets().items():
        need = 8 if name == "NumAcc4" else 9
        refs.append(Reference(
            "descriptives", f"NIST StRD {name}", "NIST Statistical Reference Datasets, univariate summary statistics "
            "(certified values)", lambda v=vals: _ds({"x": v}, ("x",)), {"variables": ["x"]},
            values=[Value("mean", lambda r: r["variables"][0]["mean"], repr(mean), lre_min=9),
                    Value("SD", lambda r: r["variables"][0]["sd"], repr(sd), lre_min=need)]))
    refs.append(Reference(
        "ttest_independent", "Student's sleep data, Welch's t-test",
        "Student (1908), Biometrika 6, 1-25; values as in R's t.test help page",
        lambda: _ds({"extra": SLEEP1 + SLEEP2, "drug": [1] * 10 + [2] * 10}, ("extra",)),
        {"outcomes": ["extra"], "group": ["drug"]},
        values=[Value("t", lambda r: r["tests"][0]["welch"]["t"], "-1.8608"),
                Value("df", lambda r: r["tests"][0]["welch"]["df"], "17.776"),
                Value("p", lambda r: r["tests"][0]["welch"]["p"], "0.07939"),
                Value("95% CI, lower", lambda r: r["tests"][0]["welch"]["ci_low"], "-3.3654832"),
                Value("95% CI, upper", lambda r: r["tests"][0]["welch"]["ci_high"], "0.2054832")]))
    refs.append(Reference(
        "ttest_paired", "Student's sleep data, paired t-test", "Student (1908); values as in R's t.test help page",
        lambda: _ds({"d1": SLEEP1, "d2": SLEEP2}, ("d1", "d2")), {"first": ["d1"], "second": ["d2"]},
        values=[Value("t", lambda r: r["tests"][0]["t"], "-4.0621"),
                Value("p", lambda r: r["tests"][0]["p"], "0.002833"),
                Value("95% CI, lower", lambda r: r["tests"][0]["ci_low"], "-2.4598858"),
                Value("95% CI, upper", lambda r: r["tests"][0]["ci_high"], "-0.7001142")]))
    refs.append(Reference(
        "crosstab", "Gender and party identification", "Agresti (2007), An Introduction to Categorical Data "
        "Analysis, 2nd ed., Table 2.5", lambda: _table([[762, 327, 468], [484, 239, 477]]),
        {"rows": ["a"], "columns": ["b"]},
        values=[Value("chi-square", lambda r: r["tables"][0]["chi2"], "30.07"),
                Value("p", lambda r: r["tables"][0]["p"], "2.954e-07")]))
    refs.append(Reference(
        "crosstab", "Fisher's tea tasting", "Agresti (2007), Table 2.8", lambda: _table([[3, 1], [1, 3]]),
        {"rows": ["a"], "columns": ["b"]},
        values=[Value("Fisher's exact p, two-sided", lambda r: r["tables"][0]["fisher_p"], "0.4857")]))
    refs.append(Reference(
        "correlation", "Hollander & Wolfe, Pearson and Spearman",
        "Hollander & Wolfe (1973), p. 187; values as in R's cor.test help page",
        lambda: _ds({"x": [44.4, 45.9, 41.9, 53.3, 44.7, 44.1, 50.7, 45.2, 60.1],
                     "y": [2.6, 3.1, 2.5, 5.0, 3.6, 4.0, 5.2, 2.8, 3.8]}, ("x", "y")),
        {"variables": ["x", "y"]}, {"methods": ["pearson", "spearman"]},
        values=[Value("r", lambda r: r["pairs"][0]["r"], "0.5711816"),
                Value("p", lambda r: r["pairs"][0]["p"], "0.1082"),
                Value("95% CI, lower", lambda r: r["pairs"][0]["ci_low"], "-0.1497426"),
                Value("95% CI, upper", lambda r: r["pairs"][0]["ci_high"], "0.8955795"),
                Value("Spearman's rho", lambda r: r["pairs"][1]["r"], "0.6")]))
    refs.append(Reference(
        "anova_oneway", "Plant growth", "Dobson (1983); R's PlantGrowth data, values of oneway.test, aov and TukeyHSD",
        lambda: _ds({"w": PLANT, "g": [1] * 10 + [2] * 10 + [3] * 10}, ("w",)), {"outcomes": ["w"], "group": ["g"]},
        values=[Value("classic F", lambda r: r["tests"][0]["classic"]["f"], "4.846088"),
                Value("classic p", lambda r: r["tests"][0]["classic"]["p"], "0.01590996"),
                Value("Welch's F", lambda r: r["tests"][0]["welch"]["f"], "5.181"),
                Value("Welch's p", lambda r: r["tests"][0]["welch"]["p"], "0.01739"),
                Value("Tukey p, trt1 - trt2", lambda r: r["tests"][0]["tukey"][2]["p_adj"], "0.0120064")]))
    term = lambda r, t: next(e for e in r["effects"] if e["term"] == t)  # noqa: E731
    refs.append(Reference(
        "anova_twoway", "Tooth growth by supplement and dose", "Crampton (1947); R's ToothGrowth data, values of aov",
        lambda: _ds({"len": TOOTH, "supp": TOOTH_SUPPLEMENT, "dose": TOOTH_DOSE}, ("len",)),
        {"outcome": ["len"], "factor_a": ["supp"], "factor_b": ["dose"]},
        values=[Value("SS, supplement", lambda r: term(r, "a")["ss"], "205.4"),
                Value("SS, dose", lambda r: term(r, "b")["ss"], "2426.4"),
                Value("SS, interaction", lambda r: term(r, "ab")["ss"], "108.3"),
                Value("SS, error", lambda r: r["residual"]["ss"], "712.1"),
                Value("F, supplement", lambda r: term(r, "a")["f"], "15.572"),
                Value("p, supplement", lambda r: term(r, "a")["p"], "0.000231"),
                Value("F, dose", lambda r: term(r, "b")["f"], "92.000"),
                Value("F, interaction", lambda r: term(r, "ab")["f"], "4.107"),
                Value("p, interaction", lambda r: term(r, "ab")["p"], "0.02186")]))
    refs.append(Reference(
        "anova_rm", "Reaction times", "Maxwell & Delaney (1990); values as in R's mauchly.test and anova.mlm help pages",
        lambda: _ds({f"t{i}": v for i, v in enumerate(REACTION, 1)}, tuple(f"t{i}" for i in range(1, 7))),
        {"measures": [f"t{i}" for i in range(1, 7)]},
        values=[Value("Mauchly's W", lambda r: r["mauchly"]["w"], "0.031084"),
                Value("p of Mauchly's test", lambda r: r["mauchly"]["p"], "0.0476"),
                Value("F", lambda r: r["effect"]["f"], "38.028"),
                Value("Greenhouse-Geisser epsilon", lambda r: r["effect"]["gg"], "0.4855"),
                Value("Huynh-Feldt epsilon", lambda r: r["effect"]["hf"], "0.6778"),
                Value("p, Greenhouse-Geisser", lambda r: r["effect"]["gg_p"], "2.532e-08"),
                Value("p, Huynh-Feldt", lambda r: r["effect"]["hf_p"], "7.393e-11")]))
    refs.append(Reference(
        "regression_linear", "NIST StRD Longley", "NIST Statistical Reference Datasets, linear regression, Longley "
        "(1967), certified values", lambda: _ds(LONGLEY, tuple(LONGLEY)),
        {"outcome": ["y"], "predictors": [f"x{i}" for i in range(1, 7)]},
        values=[Value(f"B{i}", lambda r, i=i: r["blocks"][0]["coefficients"][i]["b"], b, lre_min=8)
                for i, b in enumerate(LONGLEY_B)]
        + [Value(f"SE{i}", lambda r, i=i: r["blocks"][0]["coefficients"][i]["se"], s, lre_min=8)
           for i, s in enumerate(LONGLEY_SE)]))
    refs.append(Reference(
        "regression_logistic", "Challenger O-rings", "Dalal, Fowlkes & Hoadley (1989), JASA 84, 945-957",
        lambda: _ds({"damage": [0, 1, 0, 0, 0, 0, 0, 0, 1, 1, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 1, 0, 1],
                     "temp": [66, 70, 69, 68, 67, 72, 73, 70, 57, 63, 70, 78, 67, 53, 67, 75, 70, 81, 76, 79, 75, 76,
                              58]}, ("temp",)), {"outcome": ["damage"], "predictors": ["temp"]},
        values=[Value("B, intercept", lambda r: r["blocks"][0]["coefficients"][0]["b"], "15.043"),
                Value("B, temperature", lambda r: r["blocks"][0]["coefficients"][1]["b"], "-0.2322"),
                Value("SE, intercept", lambda r: r["blocks"][0]["coefficients"][0]["se"], "7.379"),
                Value("SE, temperature", lambda r: r["blocks"][0]["coefficients"][1]["se"], "0.1082"),
                Value("deviance", lambda r: r["blocks"][0]["deviance"], "20.315"),
                Value("null deviance", lambda r: r["null_deviance"], "28.267")]))
    hw_x = [0.80, 0.83, 1.89, 1.04, 1.45, 1.38, 1.91, 1.64, 0.73, 1.46]
    hw_y = [1.15, 0.88, 0.90, 0.74, 1.21]
    refs.append(Reference(
        "mannwhitney", "Hollander & Wolfe, two samples", "Hollander & Wolfe (1973), p. 69; R's wilcox.test help page "
        "(exact = FALSE, correct = FALSE)", lambda: _ds({"v": hw_x + hw_y, "g": [1] * 10 + [2] * 5}, ("v",)),
        {"outcomes": ["v"], "group": ["g"]},
        values=[Value("U (R's W)", lambda r: r["tests"][0]["u"], "35"),
                Value("p", lambda r: r["tests"][0]["p"], "0.2207")]))
    dep_x = [1.83, 0.50, 1.62, 2.48, 1.68, 1.88, 1.55, 3.06, 1.30]
    dep_y = [0.878, 0.647, 0.598, 2.05, 1.06, 1.29, 1.06, 3.14, 1.29]
    refs.append(Reference(
        "wilcoxon_paired", "Hollander & Wolfe, depression scale", "Hollander & Wolfe (1973), p. 29; R's wilcox.test "
        "help page (exact = FALSE, correct = FALSE)", lambda: _ds({"a": dep_x, "b": dep_y}, ("a", "b")),
        {"first": ["a"], "second": ["b"]},
        values=[Value("V = W+", lambda r: r["tests"][0]["w_plus"], "40"),
                Value("p", lambda r: r["tests"][0]["p"], "0.03815")]))
    kw = {1: [2.9, 3.0, 2.5, 2.6, 3.2], 2: [3.8, 2.7, 4.0, 2.4], 3: [2.8, 3.4, 3.7, 2.2, 2.0]}
    refs.append(Reference(
        "kruskal", "Hollander & Wolfe, three groups", "Hollander & Wolfe (1973), p. 116; R's kruskal.test help page",
        lambda: _ds({"v": sum(kw.values(), []), "g": [k for k, v in kw.items() for _ in v]}, ("v",)),
        {"outcomes": ["v"], "group": ["g"]},
        values=[Value("H", lambda r: r["tests"][0]["h"], "0.7714"),
                Value("p", lambda r: r["tests"][0]["p"], "0.68")]))
    refs.append(Reference(
        "friedman", "Rounding first base", "Hollander & Wolfe (1973), p. 140; R's friedman.test help page",
        lambda: _ds({"round": [r[0] for r in ROUNDING], "narrow": [r[1] for r in ROUNDING],
                     "wide": [r[2] for r in ROUNDING]}, ("round", "narrow", "wide")),
        {"measures": ["round", "narrow", "wide"]},
        values=[Value("chi-square", lambda r: r["chi2"], "11.143"),
                Value("p", lambda r: r["p"], "0.003805")]))
    refs.append(Reference(
        "reliability", "Attitude survey of 30 departments", "Data: Chatterjee & Price (1977); alpha, Feldt's interval and "
        "item statistics of the psych package, omega from a one-factor model in lavaan",
        lambda: _ds(ATTITUDE, tuple(ATTITUDE)), {"items": list(ATTITUDE)},
        values=[Value("Cronbach's alpha", lambda r: r["alpha"], "0.8431427696"),
                Value("95% CI, lower", lambda r: r["alpha_ci_low"], "0.7393757"),
                Value("95% CI, upper", lambda r: r["alpha_ci_high"], "0.9157731"),
                Value("standardized alpha", lambda r: r["alpha_std"], "0.8390838030"),
                Value("McDonald's omega", lambda r: r["omega"], "0.8563268")]))
    refs.append(Reference(
        "factor", "Attitude survey of 30 departments, two factors", "Data: Chatterjee & Price (1977); maximum likelihood "
        "with factanal and varimax in R, KMO and Bartlett's test of the psych package",
        lambda: _ds(ATTITUDE, tuple(ATTITUDE)), {"items": list(ATTITUDE)},
        {"n_factors": 2, "extraction": "ml", "rotation": "varimax"},
        values=[Value("KMO", lambda r: r["kmo"], "0.7632754322"),
                Value("Bartlett's chi-square", lambda r: r["bartlett_chi2"], "98.75277866"),
                Value("chi-square of the solution", lambda r: r["chi2"], "5.474201194"),
                Value("p of the solution", lambda r: r["p"], "0.7058965799"),
                Value("loading of rating, factor 1", lambda r: r["items"][0]["loadings"][0], "0.88202715"),
                Value("loading of advance, factor 2", lambda r: r["items"][6]["loadings"][1], "0.98008537")]))
    refs.append(Reference(
        "factor", "The same survey, principal axis factoring", "fa(fm = \"pa\") of the psych package iterated to convergence, "
        "oblimin of the GPArotation package with Kaiser normalization",
        lambda: _ds(ATTITUDE, tuple(ATTITUDE)), {"items": list(ATTITUDE)}, {"n_factors": 2},
        values=[Value("loading of complaints, factor 1", lambda r: r["items"][1]["loadings"][0], "0.97803038"),
                Value("loading of advance, factor 2", lambda r: r["items"][6]["loadings"][1], "1.00588642"),
                Value("communality of rating", lambda r: r["items"][0]["h2"], "0.77988487"),
                Value("correlation of the factors", lambda r: r["phi"][0][1], "0.45113385")]))
    return refs


# R = Python on the example data: one specification of every analysis
EXAMPLE_SPECS = [
    ("descriptives", {"variables": ["age", "study_hours", "exam_score"]}, {}),
    ("frequencies", {"variables": ["faculty", "satisfaction"]}, {}),
    ("ttest_one", {"variables": ["exam_score"]}, {"test_value": 60}),
    ("ttest_independent", {"outcomes": ["exam_score", "study_hours"], "group": ["gender"]}, {}),
    ("ttest_paired", {"first": ["study_hours"], "second": ["satisfaction"]}, {}),
    ("anova_oneway", {"outcomes": ["exam_score"], "group": ["faculty"]}, {}),
    ("anova_twoway", {"outcome": ["exam_score"], "factor_a": ["faculty"], "factor_b": ["gender"]}, {}),
    ("anova_rm", {"measures": ["study_hours", "age", "exam_score"]}, {}),
    ("mannwhitney", {"outcomes": ["exam_score"], "group": ["gender"]}, {}),
    ("wilcoxon_paired", {"first": ["study_hours"], "second": ["satisfaction"]}, {}),
    ("wilcoxon_one", {"variables": ["exam_score"]}, {"test_value": 60}),
    ("kruskal", {"outcomes": ["exam_score"], "group": ["faculty"]}, {}),
    ("friedman", {"measures": ["study_hours", "age", "exam_score"]}, {}),
    ("crosstab", {"rows": ["faculty"], "columns": ["gender"]}, {}),
    ("correlation", {"variables": ["age", "study_hours", "exam_score"]}, {}),
    ("regression_linear", {"outcome": ["exam_score"], "predictors": ["study_hours", "age", "faculty"]}, {}),
    ("regression_logistic", {"outcome": ["gender"], "predictors": ["exam_score", "study_hours"]}, {}),
    ("mediation", {"outcome": ["exam_score"], "predictor": ["study_hours"], "mediator": ["age"], "covariates": ["faculty"]}, {}),
    ("moderation", {"outcome": ["exam_score"], "predictor": ["study_hours"], "moderator": ["age"], "covariates": ["faculty"]}, {}),
    ("missing_overview", {"variables": ["study_hours", "age", "exam_score", "faculty"]}, {}),
    ("reliability", {"items": ["study_hours", "exam_score", "satisfaction"]}, {}),
    ("factor", {"items": ["study_hours", "exam_score", "satisfaction", "age"]}, {}),
]


def _run(eng, a, spec, ds):
    f = a.frame(spec, ds)
    return eng.run(a.id, f, a.options(spec), a.roles_for_frame(spec, f))


def _fmt(x) -> str:
    if x is None:
        return "-"
    if x == 0 or 1e-4 <= abs(x) < 1e10:
        return f"{x:.10g}"
    return f"{x:.6e}"


def build_report(progress: Callable[[str], None] | None = None) -> tuple[bool, str]:
    """(all passed, the report as Markdown)."""
    names = [n for n, e in engines.ENGINES.items() if e.available()[0]]
    labels = {n: engines.ENGINE_LABELS[n] for n in names}
    out, ok, n_checks, n_failed = [], True, 0, 0
    sections = []
    for ref in references():
        a = analyses.get(ref.analysis)
        if progress:
            progress(f"{a.title}: {ref.title}")
        spec = a.new_spec(ref.roles, ref.options)
        ds = ref.data()
        raws = {}
        for n in names:
            eng = engines.get_engine(n)
            if not eng.supports(a.id):
                continue
            try:
                raws[n] = _run(eng, a, spec, ds)
            except Exception as e:  # reported, never hidden
                raws[n] = e
        head = "| Quantity | Published | " + " | ".join(labels[n] for n in raws) + " | |"
        rows = [head, "|---|---|" + "---|" * len(raws) + "---|"]
        for v in ref.values:
            cells, good = [], True
            for n, raw in raws.items():
                if isinstance(raw, Exception):
                    cells.append(f"error: {raw}")
                    good = False
                    continue
                x = v.get(raw)
                if v.lre_min is not None:
                    digits = min(lre(x, float(v.published)), 15.0)
                    good &= digits >= v.lre_min
                    cells.append(f"{x:.15g} ({digits:.1f} digits)")
                else:
                    good &= abs(x - float(v.published)) <= v.tolerance() * (1 + 1e-9)
                    cells.append(_fmt(x))
            need = f"at least {v.lre_min:g} correct digits" if v.lre_min is not None else "every published digit"
            n_checks += 1
            n_failed += not good
            ok &= good and bool(raws)
            rows.append(f"| {v.label} | {v.published} | " + " | ".join(cells)
                        + f" | {'agrees' if good else 'DIFFERS'} ({need}) |")
        sections.append((a.title, f"#### {ref.title}\n\nSource: {ref.source}.\n\n" + "\n".join(rows)))
    # R = Python on the example data
    agree_rows = ["| Analysis | Largest relative difference | Result |", "|---|---|---|"]
    path = os.path.join(examples_dir(), "students.sav")
    if len(names) > 1 and os.path.isfile(path):
        data = read_data(path)
        for aid, roles, opts in EXAMPLE_SPECS:
            a = analyses.get(aid)
            if progress:
                progress(f"R = Python: {a.title}")
            spec = a.new_spec(roles, opts)
            try:
                r1, r2 = (_run(engines.get_engine(n), a, spec, data) for n in names[:2])
                worst, diffs = verify.compare(r1, r2, tolerances=a.tolerances)
                good = not diffs
                agree_rows.append(f"| {a.title} | {worst:.1e} | {'agree' if good else 'DIFFER: ' + '; '.join(diffs[:3])} |")
            except Exception as e:
                good = False
                agree_rows.append(f"| {a.title} | - | error: {e} |")
            n_checks += 1
            n_failed += not good
            ok &= good
        agree = ("Each analysis of the example data (120 students) computed by both engines; numbers must agree "
                 f"to a relative difference of {verify.TOLERANCE:g} (a little more for confidence limits found by "
                 "root finding).\n\n" + "\n".join(agree_rows))
    else:
        agree = "Skipped: only one engine is available on this computer."
    # environment
    versions = {n: engines.get_engine(n).info().get("label", n) for n in names}
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    out.append(f"# Xmetrica validation report\n\nXmetrica {__version__}, made on {now} on {platform.system()} "
               f"{platform.release()} ({platform.machine()}).\n")
    status = ("**All checks passed**" if ok else f"**{n_failed} of {n_checks} checks failed**")
    out.append(f"{status}: {n_checks} checks.\n")
    out.append("Engines: " + "; ".join(versions[n] if versions[n].startswith(labels[n]) else
                                       f"{labels[n]}: {versions[n]}" for n in names) + ".\n")
    out.append("This report was computed by the program itself and can be repeated on any computer with "
               "**Help > Validation report** or `python -m xmetrica.validation`. A published value agrees when the "
               "result rounded to the published digits equals it; for certified data sets (NIST) the number of "
               "correct significant digits is given. The full test suite goes further (exact and high-precision "
               "computations, edge cases, the generated R and Python scripts); it is described in VALIDATION.md "
               "in the source code and runs on Windows and Linux for every change.\n")
    out.append("## 1. Published and certified reference values\n")
    last = None
    for title, text in sections:
        if title != last:
            out.append(f"### {title}\n")
            last = title
        out.append(text + "\n")
    out.append("## 2. R and Python give the same numbers\n")
    out.append(agree + "\n")
    return ok, "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="xmetrica.validation", description=__doc__.split("\n\n")[0])
    p.add_argument("--md", help="write the report as Markdown")
    p.add_argument("--pdf", help="write the report as PDF")
    args = p.parse_args(argv)
    ok, md = build_report(lambda s: print("  " + s, file=sys.stderr))
    if args.md:
        with open(args.md, "w", encoding="utf-8") as f:
            f.write(md)
    if args.pdf:
        from .manual import write_pdf
        write_pdf(args.pdf, md, title="Xmetrica validation report")
    if not args.md and not args.pdf:
        print(md)
    print("ALL CHECKS PASSED" if ok else "CHECKS FAILED", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
