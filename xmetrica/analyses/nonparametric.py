"""Rank-based (non-parametric) tests, all with the normal (chi-square) approximation, corrected for
ties and without a continuity correction:

  Mann-Whitney U: U1 = R1 - n1(n1 + 1)/2, z = (U1 - n1 n2/2) / sqrt(n1 n2/12 ((N + 1) - sum(t^3 - t)/(N(N - 1)))).
  Wilcoxon signed-rank (paired and one sample): zero differences are left out; W+ = sum of the positive
     ranks, z = (W+ - n(n + 1)/4) / sqrt(n(n + 1)(2n + 1)/24 - sum(t^3 - t)/48).
  Kruskal-Wallis: H = [12/(N(N + 1)) sum(R_i^2/n_i) - 3(N + 1)] / (1 - sum(t^3 - t)/(N^3 - N)), df = k - 1;
     Dunn's (1964) pairwise z tests with the tie correction, Holm-adjusted.
  Friedman: Q = [12/(n k(k + 1)) sum(R_j^2) - 3n(k + 1)] / (1 - sum(t^3 - t)/(n k(k^2 - 1))), df = k - 1.
Effect sizes: r = z / sqrt(N) (N = cases, or pairs with a non-zero difference), the rank-biserial
correlation with a Fisher-z interval (Kerby, 2014; standard errors as R's effectsize), epsilon squared
= H (N + 1)/(N^2 - 1) (Tomczak & Tomczak, 2014) and Kendall's W = Q / (n (k - 1)).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from ..i18n import R_, rt, tr
from ..results import new_result, table
from . import words
from .anova import OneWayAnova
from .base import AnalysisDef, Check, Meta, Role
from .ttests import (IndependentTTest, OneSampleTTest, PairedTTest, _list, _r_alt, _r_val, _rs, _rvec)
from .words import f1, f2, f3, p_text, r2

R_KEYS = ("rb_ci_low", "rb_ci_high")
REFS = ["Mann, H. B., & Whitney, D. R. (1947). Annals of Mathematical Statistics, 18, 50-60.",
        "Wilcoxon, F. (1945). Biometrics Bulletin, 1, 80-83.",
        "Kerby, D. S. (2014). The simple difference formula. Comprehensive Psychology, 3.",
        "Hollander, M., Wolfe, D. A., & Chicken, E. (2014). Nonparametric statistical methods (3rd ed.)."]


def r_label(r):
    """|r| < .1 negligible, < .3 small, < .5 medium, otherwise large (Cohen, 1988)."""
    if r is None:
        return ""
    a = abs(r)
    return "negligible" if a < 0.1 else "small" if a < 0.3 else "medium" if a < 0.5 else "large"


def _stats(t, level):
    """z, p, r and the rank-biserial correlation, the end of every sentence about ranks."""
    out = [f"z = {f2(t['z'])}", p_text(t["p"]), f"r = {r2(abs(t['r']))} ({rt(SIZES[r_label(t['r'])])})"]
    if t.get("rank_biserial") is not None:
        out.append(rt("rank-biserial r = {r}", r=r2(t["rank_biserial"])))
        if t.get("rb_ci_low") is not None:
            out.append(words.ci_text(level, t["rb_ci_low"], t["rb_ci_high"]))
    return words.series(out)


SIZES = {"negligible": R_("negligible"), "small": R_("small"), "medium": R_("medium"), "large": R_("large"), "": ""}


def _approximation(alt):
    base = rt("Normal approximation corrected for ties, without a continuity correction")
    return base + ("." if alt == "two-sided" else f" ({rt('one-sided')}, {words.alternative(alt)}).")


def _common_meta(purpose, hypotheses, statistics, effect, validation, extra_refs=()):
    return Meta(purpose=purpose, hypotheses=hypotheses,
                assumptions=["Independent observations (design, not checked).",
                             "An ordinal or numeric outcome; no normal distribution is needed. To compare medians "
                             "the distributions should have a similar shape; otherwise the test compares the "
                             "distributions (which group tends to have higher values)."],
                statistics=statistics, effect_size=effect,
                intervals="Confidence level 95% by default (option ci_level) for the rank-biserial correlation.",
                missing="Cases with a missing value in the variables of a test are left out, test by test.",
                interpretation=["Significant when p < .05 (normal or chi-square approximation, corrected for ties, "
                                "without a continuity correction).",
                                "r and the rank-biserial correlation: < .10 negligible, < .30 small, < .50 medium, "
                                "otherwise large."],
                validation=validation, references=list(REFS) + list(extra_refs))


# ====================================================================== Mann-Whitney U
class MannWhitney(IndependentTTest):
    NONPARAMETRIC = None
    needs_engine_for_checks = False

    def __init__(self):
        super().__init__()
        self.id, self.title, self.since = "mannwhitney", "Mann-Whitney U test", "0.7"
        self.tolerances = {k: 1e-9 for k in R_KEYS}
        self.meta = _common_meta(
            "Compares two independent groups when the outcome is ordinal or not normally distributed (the "
            "rank-based alternative to the independent-samples t-test).",
            ["H0: values in one group are not systematically higher than in the other.",
             "H1: one group tends to have higher values (two-sided), or group 1 higher / lower (one-sided)."],
            ["n, median and mean rank per group", "U, z, p", "r = z / sqrt(N)", "rank-biserial correlation with CI"],
            "r = z / sqrt(N) and the rank-biserial correlation (the difference between the share of pairs in which "
            "group 1 is higher and the share in which it is lower).",
            ["Hollander & Wolfe's example (R's wilcox.test help page): published U",
             "R's wilcox.test and SciPy's mannwhitneyu (normal approximation) reproduce z and p",
             "R = Python on ties, missing values, text groups, one-sided tests"])

    def _checks(self, spec, ds, raw=None):
        return [Check(rt("Independent observations"), "info",
                      rt("Each case should be in one group only (this follows from the design).")),
                Check(rt("Distributions"), "info",
                      rt("No normal distribution is needed. If the two distributions have a similar shape, the test "
                         "compares the medians; otherwise it shows which group tends to have higher values."))]

    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        lvl = words.percent(o["ci_level"])
        low, high = words.ci(o["ci_level"])
        l1, l2 = self.level_labels(spec, ds)
        res = new_result(self.id, rt(self.title), engine, raw)
        rows = [{"variable": self._name(t["name"], ds), **t} for t in raw["tests"]]
        res["tables"].append(table(
            "test", rt("{test}: {first} vs {second}", test=rt(self.title), first=l1, second=l2),
            [("variable", rt("Variable"), "text"), ("n1", f"n ({l1})", "int"), ("n2", f"n ({l2})", "int"),
             ("median1", f"Mdn ({l1})", "f2"), ("median2", f"Mdn ({l2})", "f2"), ("mean_rank1", rt("Mean rank ({group})", group=l1), "f2"),
             ("mean_rank2", rt("Mean rank ({group})", group=l2), "f2"), ("u", "U", "f1"), ("z", "z", "f2"), ("p", "p", "p"),
             ("r", "r", "r"), ("rank_biserial", rt("r (rank-biserial)"), "r"), ("rb_ci_low", low, "r"),
             ("rb_ci_high", high, "r")], rows,
            [rt("U is the Mann-Whitney statistic of {group}.", group=l1) + " " + _approximation(o["alternative"]) + " "
             + rt("Rank-biserial r > 0: higher values in {group}.", group=l1)]))
        for t in raw["tests"]:
            name = self._name(t["name"], ds)
            if t.get("z") is None:
                res["warnings"].append(rt("{variable}: the test needs values in both groups that are not all equal.",
                                          variable=name))
                continue
            sig = t["p"] < 0.05
            hi, lo = (l1, l2) if t["z"] > 0 else (l2, l1)
            mh, ml = (t["median1"], t["median2"]) if t["z"] > 0 else (t["median2"], t["median1"])
            stat = words.series([f"U = {f1(t['u'])}", _stats(t, o["ci_level"])])
            if sig:
                res["interpretation"].append(
                    rt("{variable}: {higher} (Mdn = {median1}) has significantly higher values than {lower} (Mdn = "
                       "{median2}), {stats}.", variable=name, higher=hi, lower=lo, median1=f2(mh), median2=f2(ml),
                       stats=stat))
            else:
                res["interpretation"].append(
                    rt("{variable}: no significant difference between {first} (Mdn = {median1}) and {second} (Mdn = "
                       "{median2}), {stats}.", variable=name, first=l1, second=l2, median1=f2(t["median1"]),
                       median2=f2(t["median2"]), stats=stat))
        names = [self._name(t["name"], ds) for t in raw["tests"]]
        res["methods"] = (
            rt("{variable} was compared between {first} and {second} with the Mann-Whitney U test (normal approximation with "
               "a correction for ties).", variable=names[0], first=l1, second=l2) if len(names) == 1 else
            rt("{variables} were compared between {first} and {second} with the Mann-Whitney U test (normal approximation "
               "with a correction for ties).", variables=_list(names), first=l1, second=l2)) + " " + rt(
            "Effect sizes are r = z / sqrt(N) and the rank-biserial correlation with a {level}% confidence interval.",
            level=lvl)
        return res

    def script_body(self, language, spec):
        o = self.options(spec)
        outs, g = spec["roles"]["outcomes"], spec["roles"]["group"][0]
        levels = o.get("groups")
        alt = o["alternative"]
        if language == "r":
            lv = ("c(" + ", ".join(_r_val(v) for v in levels) + ")") if levels else \
                f"sort(unique(na.omit(data[[{_rs(g)}]])))[1:2]"
            return f"""levels <- {lv}   # the two groups compared: group 1, group 2
results <- do.call(rbind, lapply({_rvec(outs)}, function(v) {{
  x1 <- na.omit(data[[v]][data[[{_rs(g)}]] %in% levels[1]]); x2 <- na.omit(data[[v]][data[[{_rs(g)}]] %in% levels[2]])
  test <- wilcox.test(as.numeric(x1), as.numeric(x2), alternative = "{_r_alt(alt)}", exact = FALSE, correct = FALSE)
  n1 <- length(x1); n2 <- length(x2); u <- unname(test$statistic)
  data.frame(variable = v, n1 = n1, n2 = n2, u = u, p = test$p.value, rank_biserial = 2 * u / (n1 * n2) - 1)
}}))
print(results, digits = 6, row.names = FALSE)
"""
        lv = repr(levels) if levels else f"sorted(data[{g!r}].dropna().unique())[:2]"
        return f"""levels = {lv}   # the two groups compared: group 1, group 2
rows = []
for v in {outs!r}:
    y = pd.to_numeric(data[v], errors="coerce")
    x1 = y[(data[{g!r}] == levels[0]) & y.notna()]
    x2 = y[(data[{g!r}] == levels[1]) & y.notna()]
    test = stats.mannwhitneyu(x1, x2, alternative={alt!r}, use_continuity=False, method="asymptotic")
    rows.append({{"variable": v, "n1": len(x1), "n2": len(x2), "u": test.statistic, "p": test.pvalue,
                 "rank_biserial": 2 * test.statistic / (len(x1) * len(x2)) - 1}})
results = pd.DataFrame(rows)
print(results.to_string(index=False))
"""


# ====================================================================== Wilcoxon signed-rank
class WilcoxonPaired(PairedTTest):
    NONPARAMETRIC = None
    needs_engine_for_checks = False

    def __init__(self):
        super().__init__()
        self.id, self.title, self.since = "wilcoxon_paired", "Wilcoxon signed-rank test", "0.7"
        self.tolerances = {k: 1e-9 for k in R_KEYS}
        self.meta = _common_meta(
            "Compares two measurements of the same cases (e.g. before and after) when the differences are not "
            "normally distributed or the values are ordinal (the rank-based alternative to the paired t-test).",
            ["H0: positive and negative differences are equally likely and equally large.",
             "H1: one measurement tends to be higher (two-sided), or the first higher / lower (one-sided)."],
            ["n, medians, median of the differences", "W+ (sum of positive ranks), W-, z, p", "r = z / sqrt(n)",
             "rank-biserial correlation with CI"],
            "r = z / sqrt(n) (n = pairs with a non-zero difference) and the matched-pairs rank-biserial "
            "correlation (W+ - W-) / (W+ + W-).",
            ["Hollander & Wolfe's example (R's wilcox.test help page): published V = W+",
             "R's wilcox.test and SciPy's wilcoxon (normal approximation) reproduce z and p",
             "R = Python on ties, zero differences, missing values, one-sided tests"])

    def _checks(self, spec, ds, raw=None):
        return [Check(rt("Pairs"), "info",
                      rt("Both values of a pair must come from the same case (this follows from the design). Pairs with no "
                         "difference are left out, as usual for this test."))]

    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        lvl = words.percent(o["ci_level"])
        low, high = words.ci(o["ci_level"])
        res = new_result(self.id, rt(self.title), engine, raw)
        rows = [{"pair": f"{self._name(t['first'], ds)} - {self._name(t['second'], ds)}", **t} for t in raw["tests"]]
        res["tables"].append(table(
            "test", rt(self.title),
            [("pair", rt("Pair"), "text"), ("n", "n", "int"), ("median1", rt("Mdn (first)"), "f2"),
             ("median2", rt("Mdn (second)"), "f2"), ("median_diff", rt("Mdn of differences"), "f2"),
             ("n_nonzero", rt("n (non-zero)"), "int"), ("w_plus", "W+", "f1"), ("w_minus", "W-", "f1"), ("z", "z", "f2"),
             ("p", "p", "p"), ("r", "r", "r"), ("rank_biserial", rt("r (rank-biserial)"), "r"),
             ("rb_ci_low", low, "r"), ("rb_ci_high", high, "r")], rows,
            [rt("Differences = first - second; zero differences are left out.") + " " + _approximation(o["alternative"])]))
        for t in raw["tests"]:
            a, b = self._name(t["first"], ds), self._name(t["second"], ds)
            if t.get("z") is None:
                res["warnings"].append(rt("{pair}: the test needs non-zero differences.", pair=f"{a} - {b}"))
                continue
            hi, lo = (a, b) if t["z"] > 0 else (b, a)
            stat = words.series([f"W+ = {f1(t['w_plus'])}", _stats(t, o["ci_level"])])
            meds = f"{a}: Mdn = {f2(t['median1'])}; {b}: Mdn = {f2(t['median2'])}"
            if t["p"] < 0.05:
                res["interpretation"].append(rt("{higher} is significantly higher than {lower} ({medians}), {stats}.",
                                                higher=hi, lower=lo, medians=meds, stats=stat))
            else:
                res["interpretation"].append(rt("{first} and {second} do not differ significantly ({medians}), {stats}.",
                                                first=a, second=b, medians=meds, stats=stat))
        res["methods"] = rt("The paired measurements were compared with the Wilcoxon signed-rank test (normal "
                            "approximation with a correction for ties; zero differences excluded). Effect sizes are r = z / "
                            "sqrt(n) and the matched-pairs rank-biserial correlation with a {level}% confidence interval.",
                            level=lvl)
        return res

    def script_body(self, language, spec):
        o = self.options(spec)
        pairs = list(zip(spec["roles"]["first"], spec["roles"]["second"]))
        alt = o["alternative"]
        if language == "r":
            firsts, seconds = _rvec([a for a, _ in pairs]), _rvec([b for _, b in pairs])
            return f"""results <- do.call(rbind, mapply(function(a, b) {{
  ok <- complete.cases(data[, c(a, b)]); x <- as.numeric(data[[a]][ok]); y <- as.numeric(data[[b]][ok])
  test <- wilcox.test(x, y, paired = TRUE, alternative = "{_r_alt(alt)}", exact = FALSE, correct = FALSE)
  d <- x - y; d <- d[d != 0]; r <- rank(abs(d))
  data.frame(first = a, second = b, n = sum(ok), w_plus = unname(test$statistic), p = test$p.value,
             rank_biserial = (sum(r[d > 0]) - sum(r[d < 0])) / sum(r))
}}, {firsts}, {seconds}, SIMPLIFY = FALSE))
print(results, digits = 6, row.names = FALSE)
"""
        return f"""rows = []
for a, b in {pairs!r}:
    ok = data[[a, b]].apply(pd.to_numeric, errors="coerce").dropna()
    d = ok[a] - ok[b]
    test = stats.wilcoxon(ok[a], ok[b], zero_method="wilcox", correction=False, alternative={alt!r}, method="approx")
    dn = d[d != 0]; r = stats.rankdata(dn.abs())
    wp = r[dn.to_numpy() > 0].sum()
    rows.append({{"first": a, "second": b, "n": len(ok), "w_plus": wp, "p": test.pvalue,
                 "rank_biserial": (wp - r[dn.to_numpy() < 0].sum()) / r.sum()}})
results = pd.DataFrame(rows)
print(results.to_string(index=False))
"""


class WilcoxonOne(OneSampleTTest):
    NONPARAMETRIC = None
    needs_engine_for_checks = False

    def __init__(self):
        super().__init__()
        self.id, self.title, self.since = "wilcoxon_one", "One-sample Wilcoxon signed-rank test", "0.7"
        self.tolerances = {k: 1e-9 for k in R_KEYS}
        self.meta = _common_meta(
            "Tests whether the values of a variable tend to lie above or below a given value (the rank-based "
            "alternative to the one-sample t-test).",
            ["H0: values above and below the test value are equally likely and equally far.",
             "H1: the values tend to lie above or below it (two-sided), or above / below (one-sided)."],
            ["n, median", "W+, z, p", "r = z / sqrt(n)", "rank-biserial correlation with CI"],
            "r = z / sqrt(n) (n = values different from the test value) and the matched-pairs rank-biserial "
            "correlation.",
            ["equals the paired test of the values against a constant", "R's wilcox.test and SciPy's wilcoxon",
             "R = Python on ties, values equal to the test value, missing values"])

    def _checks(self, spec, ds, raw=None):
        return [Check(rt("Independent observations"), "info",
                      rt("Each value should come from a different person or unit (this follows from the design). Values equal "
                         "to the test value are left out, as usual for this test."))]

    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        lvl = words.percent(o["ci_level"])
        low, high = words.ci(o["ci_level"])
        mu = float(o["test_value"])
        res = new_result(self.id, rt(self.title), engine, raw)
        rows = [{"variable": self._name(t["name"], ds), **t} for t in raw["tests"]]
        res["tables"].append(table(
            "test", rt("{test} (test value {value})", test=rt(self.title), value=words.plain(mu)),
            [("variable", rt("Variable"), "text"), ("n", "n", "int"), ("median", "Mdn", "f2"),
             ("n_nonzero", rt("n (not equal)"), "int"), ("w_plus", "W+", "f1"), ("z", "z", "f2"), ("p", "p", "p"),
             ("r", "r", "r"), ("rank_biserial", rt("r (rank-biserial)"), "r"), ("rb_ci_low", low, "r"),
             ("rb_ci_high", high, "r")], rows,
            [_approximation(o["alternative"])]))
        for t in raw["tests"]:
            name = self._name(t["name"], ds)
            if t.get("z") is None:
                res["warnings"].append(rt("{variable}: all values equal the test value.", variable=name))
                continue
            stat = words.series([f"W+ = {f1(t['w_plus'])}", _stats(t, o["ci_level"])])
            if t["p"] < 0.05:
                res["interpretation"].append(
                    rt("{variable} (Mdn = {median}) lies significantly above {value}, {stats}.", variable=name,
                       median=f2(t["median"]), value=words.plain(mu), stats=stat) if t["z"] > 0 else
                    rt("{variable} (Mdn = {median}) lies significantly below {value}, {stats}.", variable=name,
                       median=f2(t["median"]), value=words.plain(mu), stats=stat))
            else:
                res["interpretation"].append(
                    rt("{variable} (Mdn = {median}) does not differ significantly from {value}, {stats}.", variable=name,
                       median=f2(t["median"]), value=words.plain(mu), stats=stat))
        res["methods"] = rt("The values were compared with {value} using the one-sample Wilcoxon signed-rank test (normal "
                            "approximation with a correction for ties). Effect sizes are r = z / sqrt(n) and the "
                            "rank-biserial correlation with a {level}% confidence interval.", value=words.plain(mu), level=lvl)
        return res

    def script_body(self, language, spec):
        o = self.options(spec)
        names, mu, alt = spec["roles"]["variables"], float(o["test_value"]), o["alternative"]
        if language == "r":
            return f"""results <- do.call(rbind, lapply({_rvec(names)}, function(v) {{
  x <- as.numeric(na.omit(data[[v]]))
  test <- wilcox.test(x, mu = {mu!r}, alternative = "{_r_alt(alt)}", exact = FALSE, correct = FALSE)
  data.frame(variable = v, n = length(x), w_plus = unname(test$statistic), p = test$p.value)
}}))
print(results, digits = 6, row.names = FALSE)
"""
        return f"""rows = []
for v in {names!r}:
    x = pd.to_numeric(data[v], errors="coerce").dropna()
    test = stats.wilcoxon(x - {mu!r}, zero_method="wilcox", correction=False, alternative={alt!r}, method="approx")
    d = (x - {mu!r}); d = d[d != 0]; r = stats.rankdata(d.abs())
    rows.append({{"variable": v, "n": len(x), "w_plus": r[d.to_numpy() > 0].sum(), "p": test.pvalue}})
results = pd.DataFrame(rows)
print(results.to_string(index=False))
"""


# ====================================================================== Kruskal-Wallis
class KruskalWallis(OneWayAnova):
    NONPARAMETRIC = None
    needs_engine_for_checks = False

    def __init__(self):
        super().__init__()
        self.id, self.title, self.since = "kruskal", "Kruskal-Wallis test", "0.7"
        self.defaults = {"groups": None}
        self.tolerances = {}
        self.meta = _common_meta(
            "Compares two or more independent groups when the outcome is ordinal or not normally distributed (the "
            "rank-based alternative to the one-way ANOVA).",
            ["H0: the groups do not differ in their distributions.", "H1: at least one group tends to have higher or "
                                                                    "lower values."],
            ["n, median and mean rank per group", "H, df, p", "epsilon squared",
             "post hoc: Dunn's test with Holm-adjusted p-values"],
            "Epsilon squared = H (N + 1) / (N^2 - 1).",
            ["Hollander & Wolfe's example (R's kruskal.test help page): published H = 0.7714",
             "R's kruskal.test and SciPy's kruskal reproduce H and p", "Dunn's test recomputed from its formula",
             "R = Python on ties, text groups, chosen groups, a group with one case"],
            ["Kruskal, W. H., & Wallis, W. A. (1952). JASA, 47, 583-621.",
             "Dunn, O. J. (1964). Technometrics, 6, 241-252.",
             "Tomczak, M., & Tomczak, E. (2014). Trends in Sport Sciences, 1(21), 19-25."])

    def _checks(self, spec, ds, raw=None):
        return [Check(rt("Independent observations"), "info",
                      rt("Each case should be in one group only (this follows from the design).")),
                Check(rt("Distributions"), "info",
                      rt("No normal distribution is needed. With similar shapes the test compares the medians."))]

    def build_result(self, raw, spec, ds, engine):
        labels = self.level_labels(spec, ds)
        gname = self._name(spec["roles"]["group"][0], ds)
        res = new_result(self.id, rt(self.title), engine, raw)
        desc, tests, dunn = [], [], []
        for t in raw["tests"]:
            name = self._name(t["name"], ds)
            for i, gr in enumerate(t["groups"]):
                desc.append({"variable": name if i == 0 else "", "group": labels[gr["code"] - 1], **gr})
            tests.append({"variable": name, **t})
            for j, d in enumerate(t.get("dunn") or []):
                dunn.append({"variable": name if j == 0 else "",
                             "pair": f"{labels[d['g2'] - 1]} - {labels[d['g1'] - 1]}", **d})
        res["tables"].append(table("descriptives", rt("Groups of {variable}", variable=gname),
                                   [("variable", rt("Variable"), "text"), ("group", rt("Group"), "text"), ("n", "N", "int"),
                                    ("median", "Mdn", "f2"), ("mean_rank", rt("Mean rank"), "f2")], desc))
        res["tables"].append(table("test", rt(self.title),
                                   [("variable", rt("Variable"), "text"), ("h", "H", "f2"), ("df", "df", "int"),
                                    ("p", "p", "p"), ("epsilon2", "epsilon2", "f3")], tests,
                                   [rt("Chi-square approximation corrected for ties.")]))
        res["tables"].append(table("dunn", rt("Post hoc comparisons: Dunn's test"),
                                   [("variable", rt("Variable"), "text"), ("pair", rt("Comparison"), "text"),
                                    ("diff", rt("Mean rank diff."), "f2"), ("z", "z", "f2"), ("p", "p", "p"),
                                    ("p_adj", "p (Holm)", "p")], dunn,
                                   [rt("Corrected for ties; p-values adjusted for all comparisons with Holm's method.")]))
        for t in raw["tests"]:
            name = self._name(t["name"], ds)
            if t.get("h") is None:
                res["warnings"].append(rt("{variable}: the test needs at least two groups with values that are not all "
                                          "equal.", variable=name))
                continue
            stat = words.series([f"H({t['df']}) = {f2(t['h'])}", p_text(t["p"]), f"epsilon2 = {f3(t['epsilon2'])}"])
            if t["p"] >= 0.05:
                res["interpretation"].append(rt("{variable}: the groups of {grouping} do not differ significantly, "
                                                "{stats}.", variable=name, grouping=gname, stats=stat))
                continue
            res["interpretation"].append(rt("{variable}: the groups of {grouping} differ significantly, {stats}.",
                                            variable=name, grouping=gname, stats=stat))
            meds = {gr["code"]: gr.get("median") for gr in t["groups"]}
            diffs = [d for d in (t.get("dunn") or []) if d["p_adj"] < 0.05]
            if t["k"] > 2:
                if diffs:
                    parts = []
                    for d in diffs:
                        hi, lo = (d["g2"], d["g1"]) if d["diff"] > 0 else (d["g1"], d["g2"])
                        parts.append(rt("{higher} (Mdn = {median1}) higher than {lower} (Mdn = {median2}), {p}",
                                        higher=labels[hi - 1], median1=f2(meds[hi]), lower=labels[lo - 1],
                                        median2=f2(meds[lo]), p=p_text(d["p_adj"]).replace("p", "p (Holm)", 1)))
                    res["interpretation"].append("  " + rt("Dunn's test") + ": " + "; ".join(parts) + ".")
                else:
                    res["interpretation"].append("  " + rt("Dunn's test") + ": " + rt(
                        "no pair of groups differs significantly after the Holm adjustment."))
        names = [self._name(t["name"], ds) for t in raw["tests"]]
        res["methods"] = (
            rt("{variable} was compared between the groups of {grouping} ({groups}) with the Kruskal-Wallis test, followed by "
               "Dunn's post hoc tests with Holm-adjusted p-values; the effect size is epsilon squared.", variable=names[0],
               grouping=gname, groups=_list(labels)) if len(names) == 1 else
            rt("{variables} were compared between the groups of {grouping} ({groups}) with the Kruskal-Wallis test, followed "
               "by Dunn's post hoc tests with Holm-adjusted p-values; the effect size is epsilon squared.",
               variables=_list(names), grouping=gname, groups=_list(labels)))
        return res

    def script_body(self, language, spec):
        outs, g = spec["roles"]["outcomes"], spec["roles"]["group"][0]
        levels = self.options(spec).get("groups")
        if language == "r":
            lv = ("c(" + ", ".join(_r_val(v) for v in levels) + ")") if levels else \
                f"sort(unique(na.omit(data[[{_rs(g)}]])))"
            return f"""levels <- {lv}   # the groups compared
results <- NULL
for (v in {_rvec(outs)}) {{
  ok <- !is.na(data[[v]]) & data[[{_rs(g)}]] %in% levels
  y <- as.numeric(data[[v]][ok]); grp <- droplevels(factor(data[[{_rs(g)}]][ok], levels = levels))
  test <- kruskal.test(y, grp); n <- length(y); h <- unname(test$statistic)
  results <- rbind(results, data.frame(variable = v, h = h, df = unname(test$parameter), p = test$p.value,
                                       epsilon2 = h * (n + 1) / (n^2 - 1)))
  # Dunn's test (Holm), as Xmetrica computes it
  r <- rank(y); tt <- table(r); s2 <- n * (n + 1) / 12 - sum(tt^3 - tt) / (12 * (n - 1))
  mr <- tapply(r, grp, mean); ng <- table(grp); pr <- combn(levels(grp), 2)
  z <- apply(pr, 2, function(p) (mr[p[2]] - mr[p[1]]) / sqrt(s2 * (1 / ng[p[1]] + 1 / ng[p[2]])))
  print(data.frame(comparison = paste(pr[2, ], pr[1, ], sep = " - "), z = z,
                   p_holm = p.adjust(2 * pnorm(-abs(z)), "holm")), row.names = FALSE)
}}
print(results, digits = 6, row.names = FALSE)
"""
        lv = repr(levels) if levels else f"sorted(data[{g!r}].dropna().unique())"
        return f"""levels = {lv}   # the groups compared
rows = []
for v in {outs!r}:
    y = pd.to_numeric(data[v], errors="coerce")
    groups = [y[(data[{g!r}] == lv) & y.notna()] for lv in levels]
    groups = [x for x in groups if len(x)]
    h, p = stats.kruskal(*groups)
    n = sum(len(x) for x in groups)
    rows.append({{"variable": v, "h": h, "df": len(groups) - 1, "p": p, "epsilon2": h * (n + 1) / (n ** 2 - 1)}})
results = pd.DataFrame(rows)
print(results.to_string(index=False))
"""


# ====================================================================== Friedman
class Friedman(AnalysisDef):
    def __init__(self):
        super().__init__(
            id="friedman", title="Friedman test", question="compare", version=1, since="0.7",
            roles=[Role("measures", "Repeated measurements", ("scale", "ordinal"), 3, None,
                        "Three or more measurements of the same cases (e.g. before, after, follow-up)")],
            defaults={}, tolerances={},
            meta=_common_meta(
                "Compares three or more measurements of the same cases when the values are ordinal or not normally "
                "distributed (the rank-based alternative to the repeated-measures ANOVA).",
                ["H0: the measurements do not differ (within each case every order of values is equally likely).",
                 "H1: at least one measurement tends to be higher or lower."],
                ["n, median and mean rank of each measurement", "chi-square, df, p", "Kendall's W"],
                "Kendall's W = chi-square / (n (k - 1)) (0 = no agreement in the order, 1 = complete).",
                ["Hollander & Wolfe's rounding times (R's friedman.test help page): published chi-square 11.143",
                 "R's friedman.test and SciPy's friedmanchisquare reproduce chi-square and p",
                 "R = Python on ties within cases and missing values"],
                ["Friedman, M. (1937). JASA, 32, 675-701."]))

    def validate(self, spec, ds):
        errors = super().validate(spec, ds)
        names = spec.get("roles", {}).get("measures", [])
        if len(set(names)) != len(names):
            errors.append(tr("Each measurement can be chosen once."))
        return errors

    def assumptions(self, spec, ds, raw=None):
        return [Check(rt("Same cases"), "info",
                      rt("All measurements must come from the same cases (this follows from the design). Cases with a missing "
                         "measurement are left out."))]

    def build_result(self, raw, spec, ds, engine):
        name = lambda n: ds.variable(n).label or n if n in ds else n  # noqa: E731
        res = new_result(self.id, rt(self.title), engine, raw)
        res["tables"].append(table("measures", rt("Measurements"),
                                   [("variable", rt("Measurement"), "text"), ("median", "Mdn", "f2"),
                                    ("mean_rank", rt("Mean rank"), "f2")],
                                   [{"variable": name(m["name"]), **m} for m in raw["measures"]],
                                   [rt("N = {n} cases with all measurements", n=raw["n"])
                                    + (f"; {rt('{n} left out', n=raw['missing'])}." if raw.get("missing") else ".")]))
        res["tables"].append(table("test", rt(self.title), [("chi2", "chi2", "f2"), ("df", "df", "int"), ("p", "p", "p"),
                                                        ("kendall_w", rt("Kendall's W"), "f3")],
                                   [raw] if raw.get("chi2") is not None else [],
                                   [rt("Chi-square approximation corrected for ties.")]))
        if raw.get("chi2") is None:
            res["warnings"].append(rt("The test needs cases whose measurements are not all equal."))
        else:
            stat = words.series([f"chi2({raw['df']}) = {f2(raw['chi2'])}", p_text(raw["p"]),
                                 rt("Kendall's W") + f" = {f3(raw['kendall_w'])}"])
            ms = _list([name(m["name"]) for m in raw["measures"]])
            res["interpretation"].append(
                rt("The measurements ({measurements}) differ significantly, {stats}.", measurements=ms, stats=stat)
                if raw["p"] < 0.05 else
                rt("The measurements ({measurements}) do not differ significantly, {stats}.", measurements=ms, stats=stat))
        res["methods"] = rt("The repeated measurements were compared with the Friedman test (chi-square approximation with a "
                            "correction for ties); the effect size is Kendall's W.")
        return res

    def script_body(self, language, spec):
        names = spec["roles"]["measures"]
        if language == "r":
            return f"""m <- as.matrix(na.omit(data[, {_rvec(names)}]))
test <- friedman.test(m); n <- nrow(m); k <- ncol(m)
results <- data.frame(n = n, chi2 = unname(test$statistic), df = unname(test$parameter), p = test$p.value,
                      kendall_w = unname(test$statistic) / (n * (k - 1)))
print(results, digits = 6, row.names = FALSE)
"""
        return f"""m = data[{names!r}].apply(pd.to_numeric, errors="coerce").dropna()
chi2, p = stats.friedmanchisquare(*[m[c] for c in m.columns])
n, k = m.shape
results = pd.DataFrame([{{"n": n, "chi2": chi2, "df": k - 1, "p": p, "kendall_w": chi2 / (n * (k - 1))}}])
print(results.to_string(index=False))
"""
