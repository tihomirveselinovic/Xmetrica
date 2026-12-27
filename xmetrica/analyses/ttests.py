"""t-tests: one sample, independent samples (Welch by default, Student and Levene shown) and
paired samples, with Cohen's d and Hedges' g and their confidence intervals.

Effect sizes
  one sample:  d = (M - test value) / SD
  independent: d = (M1 - M2) / pooled SD   (the d of the Student test; also shown with Welch)
  paired:      d_z = mean difference / SD of the differences
  g = d * J, J = Gamma(df/2) / (sqrt(df/2) Gamma((df-1)/2))  (exact small-sample correction)
  95% CI of d: inverting the noncentral t distribution (Steiger & Fouladi, 1997); CI of g = CI of d * J.
Levene's test uses deviations from the group means (Levene, 1960). Shapiro-Wilk: Royston (1995).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import math

import pandas as pd

from ..data import Dataset
from ..i18n import R_, ntr, rt, tr
from ..results import new_result, table
from . import words
from .base import AnalysisDef, Check, Meta, Role, SpecError
from .words import df_text, effect, f2, f3, p_text

ALTERNATIVES = ("two-sided", "greater", "less")
CI_KEYS = ("d_ci_low", "d_ci_high", "g_ci_low", "g_ci_high")
SMALL_SAMPLE = 30   # below this per group, normality matters for the t-test


def effect_label(d: float | None) -> str:
    if d is None:
        return ""
    a = abs(d)
    return ("negligible" if a < 0.2 else "small" if a < 0.5 else "medium" if a < 0.8 else "large")


def _alt_note(alt: str, what: str) -> str:
    return {"two-sided": rt("Two-sided test."),
            "greater": rt("One-sided test: {what} greater.", what=what),
            "less": rt("One-sided test: {what} smaller.", what=what)}[alt]


class _TTestBase(AnalysisDef):
    needs_engine_for_checks = True

    def _common_validate(self, spec):
        o = self.options(spec)
        errors = []
        if o.get("alternative") not in ALTERNATIVES:
            errors.append(tr("Alternative must be two-sided, greater or less."))
        if not (0.5 < float(o.get("ci_level", 0.95)) < 1):
            errors.append(tr("Confidence level must be between 0.5 and 1 (e.g. 0.95)."))
        return errors

    def _name(self, n, ds):
        return ds.variable(n).label or n if n in ds else n

    NONPARAMETRIC: tuple[str, str] | None = None     # (analysis id, title) of the rank-based alternative

    def assumptions(self, spec, ds, raw=None):
        checks = self._checks(spec, ds, raw)
        return checks + self._alternative(spec, ds, checks, raw)

    def nonparametric_spec(self, spec) -> dict | None:
        """The same question asked with the rank-based test."""
        if not self.NONPARAMETRIC:
            return None
        from . import get
        alt = get(self.NONPARAMETRIC[0])
        o = self.options(spec)
        opts = {k: o[k] for k in ("groups", "alternative", "ci_level", "test_value") if k in o and k in alt.defaults}
        return alt.new_spec(dict(spec["roles"]), opts)

    def _alternative(self, spec, ds, checks, raw) -> list[Check]:
        """Suggest the rank-based test when normality is doubtful in a small sample or an outcome is ordinal."""
        if raw is None or not self.NONPARAMETRIC:
            return []
        names = [n for r in self.roles if r.name in ("outcomes", "variables", "first", "second")
                 for n in spec["roles"].get(r.name, [])]
        ordinal = [self._name(n, ds) for n in names if n in ds and ds.variable(n).measure == "ordinal"]
        bad = [c for c in checks if c.kind == "normality" and c.status == "warn"]
        if not ordinal and not bad:
            return []
        why = [rt("the values are not normally distributed in a small sample")] if bad else []
        if ordinal:
            why.append(rt("{variables} is ordinal", variables=ordinal[0]) if len(ordinal) == 1 else
                       rt("{variables} are ordinal", variables=_list(ordinal)))
        return [Check(rt("Rank-based alternative"), "info",
                      rt("Because {why}, the {test} may be the better choice: it compares ranks and does not assume "
                         "normal distributions.", why=_list(why), test=rt(self.NONPARAMETRIC[1])),
                      suggest=self.nonparametric_spec(spec))]

    def _normality_checks(self, cells, test_name: str) -> list[Check]:
        """cells: [(label, n, W, p)] -> checks with advice."""
        checks = []
        for label, n, w, p in cells:
            title = rt("Normality: {what}", what=label)
            if p is None:
                checks.append(Check(title, "info", rt("Shapiro-Wilk is not computed for n = {n} (needs 3 to 5000 "
                                                      "values).", n=n), "normality"))
                continue
            ok = p >= 0.05
            text = rt("Shapiro-Wilk W = {w}, {p}, n = {n}.", w=f3(w), p=p_text(p), n=n) + " "
            if ok:
                text += rt("No evidence against a normal distribution.")
            elif n >= SMALL_SAMPLE:
                text += rt("The values are not normally distributed, but with {n} cases the {test} is robust to this "
                           "(central limit theorem).", n=n, test=rt(test_name))
            else:
                text += rt("The values are not normally distributed and the sample is small, so the {test} may be "
                           "inaccurate. A rank-based test is suggested below.", test=rt(test_name))
            checks.append(Check(title, "ok" if ok or n >= SMALL_SAMPLE else "warn", text, "normality"))
        return checks


# ====================================================================== one sample
class OneSampleTTest(_TTestBase):
    NONPARAMETRIC = ("wilcoxon_one", R_("one-sample Wilcoxon signed-rank test"))

    def __init__(self):
        super().__init__(
            id="ttest_one", title="One-sample t-test", question="compare", version=1, since="0.2",
            roles=[Role("variables", "Test variables", ("scale", "ordinal"), 1, None,
                        "Is the mean of each variable different from a given value?")],
            defaults={"test_value": 0.0, "alternative": "two-sided", "ci_level": 0.95},
            tolerances={k: 1e-6 for k in CI_KEYS},
            meta=Meta(
                purpose="Compares the mean of a variable with a fixed value (a norm, a scale midpoint, a target).",
                hypotheses=["H0: the population mean equals the test value.",
                            "H1: it differs (two-sided), or is greater / smaller (one-sided)."],
                assumptions=["Independent observations (design, not checked).",
                             "Approximately normal values; checked with Shapiro-Wilk. With 30 or more cases "
                             "the test is robust to non-normality."],
                statistics=["M, SD, SE", "t, df, p", "mean difference with confidence interval"],
                effect_size="Cohen's d = (M - test value) / SD and Hedges' g (small-sample corrected), "
                            "with confidence intervals from the noncentral t distribution.",
                intervals="Confidence level 95% by default (option ci_level).",
                missing="Cases with a missing value are left out, variable by variable.",
                interpretation=["Significant when p < .05.",
                                "|d| < 0.2 negligible, < 0.5 small, < 0.8 medium, otherwise large (Cohen, 1988)."],
                validation=["Student's (1908) sleep data: published t, df, p and confidence interval",
                            "exact rational arithmetic for t and df; p from the incomplete beta function",
                            "effect-size limits checked with a 30-digit noncentral t (mpmath)",
                            "Levene against SciPy; Shapiro-Wilk R = SciPy",
                            "R = Python on edge cases (missing values, constant variables, text groups, "
                            "one-sided tests)",
                            "scripts using R's t.test and SciPy's ttest reproduce the numbers"],
                references=["Cohen, J. (1988). Statistical power analysis for the behavioral sciences (2nd ed.).",
                            "Steiger, J. H., & Fouladi, R. T. (1997). Noncentrality interval estimation.",
                            "Royston, P. (1995). Remark AS R94. Applied Statistics, 44, 547-551."]))

    def validate(self, spec, ds):
        errors = super().validate(spec, ds) + self._common_validate(spec)
        try:
            float(self.options(spec).get("test_value"))
        except (TypeError, ValueError):
            errors.append(tr("Test value must be a number."))
        return errors

    def _checks(self, spec, ds, raw=None):
        if raw is None:
            return [Check(rt("Normality"), "info", words.later())]
        cells = [(self._name(t["name"], ds), t["n"], t.get("shapiro_w"), t.get("shapiro_p")) for t in raw["tests"]]
        return ([Check(rt("Independent observations"), "info", rt(
                    "Each value should come from a different person or unit (this follows from the design)."))]
                + self._normality_checks(cells, R_("t-test")))

    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        lvl = words.percent(o["ci_level"])
        low, high = words.ci(o["ci_level"])
        res = new_result(self.id, rt(self.title), engine, raw)
        rows = []
        for t in raw["tests"]:
            rows.append({"variable": self._name(t["name"], ds), **t})
        res["tables"].append(table("descriptives", rt("Descriptive statistics"),
                                   [("variable", rt("Variable"), "text"), ("n", "N", "int"), ("mean", "M", "f2"),
                                    ("sd", "SD", "f2"), ("se", "SE", "f2")], rows))
        res["tables"].append(table(
            "test", rt("Test against {value}", value=words.plain(o["test_value"])),
            [("variable", rt("Variable"), "text"), ("t", "t", "f2"), ("df", "df", "int"), ("p", "p", "p"),
             ("mean_diff", rt("M diff."), "f2"), ("ci_low", low, "f2"),
             ("ci_high", high, "f2")],
            rows, [_alt_note(o["alternative"], rt("mean"))]))
        res["tables"].append(table(
            "effect", rt("Effect size"),
            [("variable", rt("Variable"), "text"), ("d", rt("Cohen's d"), "f2"), ("d_ci_low", low, "f2"),
             ("d_ci_high", high, "f2"), ("g", rt("Hedges' g"), "f2"),
             ("g_ci_low", low, "f2"), ("g_ci_high", high, "f2")], rows))
        for t in raw["tests"]:
            name = self._name(t["name"], ds)
            if t.get("t") is None:
                res["warnings"].append(rt("{variable}: not enough values for a t-test.", variable=name))
                continue
            sig = t["p"] < 0.05
            say = {"variable": name, "mean": f2(t["mean"]), "value": words.plain(o["test_value"]),
                   "stats": rt("t({df}) = {t}, {p}, d = {d} ({effect})", df=df_text(t["df"]), t=f2(t["t"]),
                               p=p_text(t["p"]), d=f2(t["d"]), effect=effect(effect_label(t["d"])))}
            res["interpretation"].append(
                rt("{variable}: the mean ({mean}) does not differ significantly from {value}, {stats}.", **say) if not sig
                else rt("{variable}: the mean ({mean}) is significantly higher than {value}, {stats}.", **say)
                if t["mean_diff"] > 0 else
                rt("{variable}: the mean ({mean}) is significantly lower than {value}, {stats}.", **say))
        names = [self._name(t["name"], ds) for t in raw["tests"]]
        res["methods"] = rt("One-sample t-tests compared the means of {variables} with {value} ({alternative}). Effect sizes "
                            "are Cohen's d and Hedges' g with {level}% confidence intervals; normality was checked with "
                            "the Shapiro-Wilk test.", variables=_list(names), value=words.plain(o["test_value"]),
                            alternative=words.alternative(o["alternative"]), level=lvl)
        return res

    def script_body(self, language, spec):
        o = self.options(spec)
        cols = self.columns(spec)
        if language == "r":
            return R_HELPERS + f"""
results <- do.call(rbind, lapply({_rvec(cols)}, function(v) {{
  x <- as.numeric(data[[v]]); x <- x[!is.na(x)]; n <- length(x)
  tt <- t.test(x, mu = {float(o['test_value'])!r}, alternative = "{_r_alt(o['alternative'])}", conf.level = {o['ci_level']})
  es <- d_ci(unname(tt$statistic), n - 1, sqrt(1 / n), {o['ci_level']})
  data.frame(variable = v, n = n, mean = mean(x), sd = sd(x), t = unname(tt$statistic),
             df = unname(tt$parameter), p = tt$p.value,
             ci_low = tt$conf.int[1] - {float(o['test_value'])!r}, ci_high = tt$conf.int[2] - {float(o['test_value'])!r},
             d = es$d, d_ci_low = es$low, d_ci_high = es$high, g = es$g, g_ci_low = es$g_low,
             g_ci_high = es$g_high, shapiro_p = if (n >= 3 && n <= 5000) shapiro.test(x)$p.value else NA)
}}))
print(results, digits = 6, row.names = FALSE)
"""
        return PY_HELPERS + f"""
rows = []
for v in {cols!r}:
    x = pd.to_numeric(data[v], errors="coerce").dropna().to_numpy(dtype=float)
    n = len(x)
    tt = stats.ttest_1samp(x, {float(o['test_value'])!r}, alternative="{o['alternative']}")
    ci = tt.confidence_interval({o['ci_level']})
    es = d_ci(tt.statistic, n - 1, np.sqrt(1 / n), {o['ci_level']})
    rows.append({{"variable": v, "n": n, "mean": x.mean(), "sd": x.std(ddof=1), "t": tt.statistic,
                 "df": n - 1, "p": tt.pvalue, "ci_low": ci.low - {float(o['test_value'])!r},
                 "ci_high": ci.high - {float(o['test_value'])!r}, **es,
                 "shapiro_p": stats.shapiro(x).pvalue if 3 <= n <= 5000 else np.nan}})
results = pd.DataFrame(rows)
with pd.option_context("display.max_columns", None, "display.width", 200):
    print(results.to_string(index=False))
"""


# ====================================================================== independent samples
class IndependentTTest(_TTestBase):
    NONPARAMETRIC = ("mannwhitney", R_("Mann-Whitney U test"))

    def __init__(self):
        super().__init__(
            id="ttest_independent", title="Independent-samples t-test", question="compare", version=1,
            since="0.2",
            roles=[Role("outcomes", "Outcome variables", ("scale", "ordinal"), 1, None, "What is compared"),
                   Role("group", "Grouping variable", ("nominal", "ordinal"), 1, 1, "Which group each case is in")],
            defaults={"groups": None, "alternative": "two-sided", "ci_level": 0.95},
            tolerances={k: 1e-6 for k in CI_KEYS},
            meta=Meta(
                purpose="Compares the means of two independent groups (e.g. women and men).",
                hypotheses=["H0: the two population means are equal.",
                            "H1: they differ (two-sided), or group 1 is greater / smaller (one-sided)."],
                assumptions=["Independent observations within and between groups (design, not checked).",
                             "Approximately normal values in each group; checked with Shapiro-Wilk per group. "
                             "With 30 or more cases per group the test is robust to non-normality.",
                             "Equal variances only for Student's t; Welch's t (the default) does not need it. "
                             "Levene's test is shown for information."],
                statistics=["n, M, SD, SE per group", "Welch's t (default) and Student's t: t, df, p",
                            "mean difference with confidence interval", "Levene's test"],
                effect_size="Cohen's d with the pooled standard deviation and Hedges' g, with confidence "
                            "intervals from the noncentral t distribution.",
                intervals="Confidence level 95% by default (option ci_level).",
                missing="Cases with a missing outcome or group are left out, outcome by outcome.",
                interpretation=["The Welch result is used in the plain-words text and the methods text.",
                                "Significant when p < .05.",
                                "|d| < 0.2 negligible, < 0.5 small, < 0.8 medium, otherwise large (Cohen, 1988)."],
                validation=["Student's (1908) sleep data: published t, df, p and confidence interval",
                            "exact rational arithmetic for t and df; p from the incomplete beta function",
                            "effect-size limits checked with a 30-digit noncentral t (mpmath)",
                            "Levene against SciPy; Shapiro-Wilk R = SciPy",
                            "R = Python on edge cases (missing values, constant variables, text groups, "
                            "one-sided tests)",
                            "scripts using R's t.test and SciPy's ttest reproduce the numbers"],
                references=["Welch, B. L. (1947). Biometrika, 34, 28-35.",
                            "Delacre, M., Lakens, D., & Leys, C. (2017). Why psychologists should by default "
                            "use Welch's t-test. International Review of Social Psychology, 30, 92-101.",
                            "Levene, H. (1960). In Contributions to Probability and Statistics.",
                            "Hedges, L. V. (1981). Journal of Educational Statistics, 6, 107-128."]))

    # ---- which two groups
    def group_levels(self, spec, ds) -> list:
        o = self.options(spec)
        g = spec.get("roles", {}).get("group", [])
        if not g or g[0] not in ds:
            raise SpecError(tr("Choose a grouping variable."))
        values = sorted(pd.unique(ds.column(g[0]).dropna()), key=_sort_key)
        if o.get("groups"):
            levels = list(o["groups"])
            if len(levels) != 2 or levels[0] == levels[1]:
                raise SpecError(tr("Choose two different groups."))
            for lv in levels:
                if not any(_same(lv, v) for v in values):
                    raise SpecError(tr("Group {group} does not occur in {variable}.", group=repr(lv), variable=g[0]))
            return levels
        if len(values) != 2:
            shown = ", ".join(_short(v) for v in values[:10])
            raise SpecError(ntr("{variable} has {n} group ({groups}); choose the two groups to compare.",
                                "{variable} has {n} groups ({groups}); choose the two groups to compare.",
                                len(values), variable=g[0], groups=shown))
        return [_plain(v) for v in values]

    def validate(self, spec, ds):
        errors = super().validate(spec, ds) + self._common_validate(spec)
        if not errors:
            try:
                self.group_levels(spec, ds)
            except SpecError as e:
                errors.append(str(e))
        return errors

    def frame(self, spec, ds):
        """Outcomes as numbers; the group coded 1 and 2 (others missing), for both engines."""
        levels = self.group_levels(spec, ds)
        g = spec["roles"]["group"][0]
        col = ds.column(g)
        code = pd.Series(float("nan"), index=col.index)
        for i, lv in enumerate(levels, 1):
            code[col.map(lambda v, lv=lv: _same(lv, v))] = float(i)
        f = ds.analysis_frame(spec["roles"]["outcomes"])
        f["__group__"] = code
        return f

    def engine_roles(self, spec):
        return {"outcomes": spec["roles"]["outcomes"], "group": ["__group__"]}

    def level_labels(self, spec, ds):
        g = spec["roles"]["group"][0]
        var = ds.variable(g)
        out = []
        for lv in self.group_levels(spec, ds):
            lab = next((t for k, t in var.value_labels.items() if _same(k, lv)), None)
            out.append(lab or _short(lv))
        return out

    def _checks(self, spec, ds, raw=None):
        if raw is None:
            return [Check(rt("Normality and variances"), "info", words.later())]
        labels = self.level_labels(spec, ds)
        checks = [Check(rt("Independent observations"), "info",
                        rt("Each case should be in one group only, and cases should not influence each other "
                           "(this follows from the design)."))]
        for t in raw["tests"]:
            name = self._name(t["name"], ds)
            cells = [(f"{name}, {labels[i]}", gr["n"], gr.get("shapiro_w"), gr.get("shapiro_p"))
                     for i, gr in enumerate(t["groups"])]
            checks += self._normality_checks(cells, R_("t-test"))
            if t.get("levene_p") is not None:
                eq = t["levene_p"] >= 0.05
                checks.append(Check(
                    rt("Equal variances: {what}", what=name), "ok",
                    rt("Levene F({df1}, {df2}) = {f}, {p}.", df1=t["levene_df1"], df2=t["levene_df2"],
                       f=f2(t["levene_f"]), p=p_text(t["levene_p"])) + " "
                    + (rt("Variances look equal.") if eq else rt("Variances differ.")) + " "
                    + rt("Welch's t-test, used by default, does not assume equal variances.")))
        return checks

    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        lvl = words.percent(o["ci_level"])
        low, high = words.ci(o["ci_level"])
        labels = self.level_labels(spec, ds)
        gname = self._name(spec["roles"]["group"][0], ds)
        res = new_result(self.id, rt(self.title), engine, raw)
        desc, tests, eff = [], [], []
        for t in raw["tests"]:
            name = self._name(t["name"], ds)
            for i, gr in enumerate(t["groups"]):
                desc.append({"variable": name if i == 0 else "", "group": labels[i], **gr})
            for kind, label in (("welch", rt("Welch (default)")), ("student", rt("Student (equal variances)"))):
                r = t.get(kind) or {}
                tests.append({"variable": name if kind == "welch" else "", "test": label, **r})
            eff.append({"variable": name, **{k: v for k, v in t.items() if k not in ("groups", "welch", "student")}})
        res["tables"].append(table("descriptives", rt("Groups of {variable}", variable=gname),
                                   [("variable", rt("Variable"), "text"), ("group", rt("Group"), "text"), ("n", "N", "int"),
                                    ("mean", "M", "f2"), ("sd", "SD", "f2"), ("se", "SE", "f2")], desc))
        res["tables"].append(table(
            "test", rt("t-test: {first} vs {second}", first=labels[0], second=labels[1]),
            [("variable", rt("Variable"), "text"), ("test", rt("Test"), "text"), ("t", "t", "f2"), ("df", "df", "df"),
             ("p", "p", "p"), ("mean_diff", rt("M diff."), "f2"), ("se_diff", rt("SE diff."), "f2"),
             ("ci_low", low, "f2"), ("ci_high", high, "f2")],
            tests, [rt("Mean difference = {first} - {second}.", first=labels[0], second=labels[1]) + " "
                    + _alt_note(o["alternative"], labels[0])]))
        res["tables"].append(table(
            "levene", rt("Levene's test of equal variances"),
            [("variable", rt("Variable"), "text"), ("levene_f", "F", "f2"), ("levene_df1", "df1", "int"),
             ("levene_df2", "df2", "int"), ("levene_p", "p", "p")], eff,
            [rt("Deviations from the group means. Shown for information: Welch's t does not assume equal variances.")]))
        res["tables"].append(table(
            "effect", rt("Effect size"),
            [("variable", rt("Variable"), "text"), ("d", rt("Cohen's d"), "f2"), ("d_ci_low", low, "f2"),
             ("d_ci_high", high, "f2"), ("g", rt("Hedges' g"), "f2"),
             ("g_ci_low", low, "f2"), ("g_ci_high", high, "f2")], eff,
            [rt("d uses the pooled standard deviation.")]))
        for t in raw["tests"]:
            name = self._name(t["name"], ds)
            w = t.get("welch") or {}
            if w.get("t") is None:
                res["warnings"].append(rt("{variable}: each group needs at least two values with some spread.",
                                          variable=name))
                continue
            g1, g2 = t["groups"]
            sig = w["p"] < 0.05
            order = (0, 1) if g1["mean"] > g2["mean"] else (1, 0)
            higher, lower = (rt("{group} (M = {mean}, SD = {sd})", group=labels[i], mean=f2(t["groups"][i]["mean"]),
                                sd=f2(t["groups"][i]["sd"])) for i in order)
            say = {"variable": name, "higher": higher, "lower": lower,
                   "stats": rt("Welch's t({df}) = {t}, {p}, d = {d} ({effect})", df=df_text(w["df"]), t=f2(w["t"]),
                               p=p_text(w["p"]), d=f2(t["d"]), effect=effect(effect_label(t["d"])))}
            res["interpretation"].append(
                rt("{variable}: {higher} scored significantly higher than {lower}, {stats}.", **say) if sig else
                rt("{variable}: {higher} did not differ significantly from {lower}, {stats}.", **say))
        names = [self._name(t["name"], ds) for t in raw["tests"]]
        res["methods"] = rt(
            "Welch's independent-samples t-tests (which do not assume equal variances) compared {variables} between "
            "{first} and {second} ({grouping}; {alternative}). Effect sizes are Cohen's d (pooled SD) and Hedges' g with "
            "{level}% confidence intervals; normality was checked with the Shapiro-Wilk test in each group and the "
            "equality of variances with Levene's test.", variables=_list(names), first=labels[0], second=labels[1],
            grouping=gname, alternative=words.alternative(o["alternative"]), level=lvl)
        return res

    def script_body(self, language, spec):
        o = self.options(spec)
        outs = spec["roles"]["outcomes"]
        g = spec["roles"]["group"][0]
        levels = o.get("groups")
        if language == "r":
            lv = ("c(" + ", ".join(_r_val(v) for v in levels) + ")") if levels else f"sort(unique(na.omit(data[[{_rs(g)}]])))"
            return R_HELPERS + f"""
levels <- {lv}   # the two groups compared (first minus second)
results <- do.call(rbind, lapply({_rvec(outs)}, function(v) {{
  y <- as.numeric(data[[v]]); grp <- data[[{_rs(g)}]]
  x1 <- y[!is.na(y) & grp %in% levels[1]]; x2 <- y[!is.na(y) & grp %in% levels[2]]
  n1 <- length(x1); n2 <- length(x2)
  welch <- t.test(x1, x2, var.equal = FALSE, alternative = "{_r_alt(o['alternative'])}", conf.level = {o['ci_level']})
  student <- t.test(x1, x2, var.equal = TRUE, alternative = "{_r_alt(o['alternative'])}", conf.level = {o['ci_level']})
  z <- c(abs(x1 - mean(x1)), abs(x2 - mean(x2))); f <- factor(rep(1:2, c(n1, n2)))
  lev <- anova(lm(z ~ f))
  es <- d_ci(unname(student$statistic), n1 + n2 - 2, sqrt(1 / n1 + 1 / n2), {o['ci_level']})
  data.frame(variable = v, n1 = n1, n2 = n2, mean1 = mean(x1), mean2 = mean(x2), sd1 = sd(x1), sd2 = sd(x2),
             welch_t = unname(welch$statistic), welch_df = unname(welch$parameter), welch_p = welch$p.value,
             welch_ci_low = welch$conf.int[1], welch_ci_high = welch$conf.int[2],
             student_t = unname(student$statistic), student_df = unname(student$parameter),
             student_p = student$p.value, levene_f = lev[1, "F value"], levene_p = lev[1, "Pr(>F)"],
             d = es$d, d_ci_low = es$low, d_ci_high = es$high, g = es$g, g_ci_low = es$g_low, g_ci_high = es$g_high)
}}))
print(results, digits = 6, row.names = FALSE)
"""
        lv = repr(levels) if levels else f"sorted(data[{g!r}].dropna().unique())"
        return PY_HELPERS + f"""
levels = {lv}   # the two groups compared (first minus second)
rows = []
for v in {outs!r}:
    y = pd.to_numeric(data[v], errors="coerce")
    x1 = y[(data[{g!r}] == levels[0]) & y.notna()].to_numpy(dtype=float)
    x2 = y[(data[{g!r}] == levels[1]) & y.notna()].to_numpy(dtype=float)
    n1, n2 = len(x1), len(x2)
    welch = stats.ttest_ind(x1, x2, equal_var=False, alternative="{o['alternative']}")
    student = stats.ttest_ind(x1, x2, equal_var=True, alternative="{o['alternative']}")
    wci = welch.confidence_interval({o['ci_level']})
    lev = stats.levene(x1, x2, center="mean")
    es = d_ci(student.statistic, n1 + n2 - 2, np.sqrt(1 / n1 + 1 / n2), {o['ci_level']})
    rows.append({{"variable": v, "n1": n1, "n2": n2, "mean1": x1.mean(), "mean2": x2.mean(),
                 "sd1": x1.std(ddof=1), "sd2": x2.std(ddof=1), "welch_t": welch.statistic, "welch_df": welch.df,
                 "welch_p": welch.pvalue, "welch_ci_low": wci.low + 0, "welch_ci_high": wci.high + 0,
                 "student_t": student.statistic, "student_df": student.df, "student_p": student.pvalue,
                 "levene_f": lev.statistic, "levene_p": lev.pvalue, **es}})
results = pd.DataFrame(rows)
with pd.option_context("display.max_columns", None, "display.width", 250):
    print(results.to_string(index=False))
"""


# ====================================================================== paired samples
class PairedTTest(_TTestBase):
    NONPARAMETRIC = ("wilcoxon_paired", R_("Wilcoxon signed-rank test"))

    def __init__(self):
        super().__init__(
            id="ttest_paired", title="Paired-samples t-test", question="compare", version=1, since="0.2",
            roles=[Role("first", "First measurement", ("scale", "ordinal"), 1, None, "e.g. before"),
                   Role("second", "Second measurement", ("scale", "ordinal"), 1, None,
                        "e.g. after - paired with the first list by position")],
            defaults={"alternative": "two-sided", "ci_level": 0.95},
            tolerances={k: 1e-6 for k in CI_KEYS},
            meta=Meta(
                purpose="Compares two measurements of the same cases (before and after, two conditions).",
                hypotheses=["H0: the mean difference (first - second) is zero.",
                            "H1: it is not zero (two-sided), or greater / smaller than zero (one-sided)."],
                assumptions=["Pairs are independent of each other (design, not checked).",
                             "Approximately normal differences; checked with Shapiro-Wilk on the differences. "
                             "With 30 or more pairs the test is robust to non-normality."],
                statistics=["n, M, SD of both measurements and of the differences", "correlation of the pair",
                            "t, df, p", "mean difference with confidence interval"],
                effect_size="Cohen's d_z = mean difference / SD of the differences and Hedges' g_z, with "
                            "confidence intervals from the noncentral t distribution.",
                intervals="Confidence level 95% by default (option ci_level).",
                missing="Pairs with a missing value in either measurement are left out, pair by pair.",
                interpretation=["Significant when p < .05.",
                                "|d_z| < 0.2 negligible, < 0.5 small, < 0.8 medium, otherwise large."],
                validation=["Student's (1908) sleep data: published t, df, p and confidence interval",
                            "exact rational arithmetic for t and df; p from the incomplete beta function",
                            "effect-size limits checked with a 30-digit noncentral t (mpmath)",
                            "Levene against SciPy; Shapiro-Wilk R = SciPy",
                            "R = Python on edge cases (missing values, constant variables, text groups, "
                            "one-sided tests)",
                            "scripts using R's t.test and SciPy's ttest reproduce the numbers"],
                references=["Lakens, D. (2013). Calculating and reporting effect sizes. Frontiers in "
                            "Psychology, 4, 863.", "Student (1908). The probable error of a mean. Biometrika, 6, 1-25."]))

    def validate(self, spec, ds):
        errors = super().validate(spec, ds) + self._common_validate(spec)
        r = spec.get("roles", {})
        if len(r.get("first", [])) != len(r.get("second", [])):
            errors.append(tr("Each first measurement needs a second measurement (the two lists must be equally long)."))
        for a, b in zip(r.get("first", []), r.get("second", [])):
            if a == b:
                errors.append(tr("A pair needs two different variables ({name}).", name=a))
        return errors

    def columns(self, spec):
        r = spec.get("roles", {})
        cols = []
        for a, b in zip(r.get("first", []), r.get("second", [])):
            for c in (a, b):
                if c not in cols:
                    cols.append(c)
        return cols

    def _checks(self, spec, ds, raw=None):
        if raw is None:
            return [Check(rt("Normality of the differences"), "info", words.later())]
        cells = [(f"{self._name(t['first'], ds)} - {self._name(t['second'], ds)}", t["n"], t.get("shapiro_w"),
                  t.get("shapiro_p")) for t in raw["tests"]]
        return ([Check(rt("Pairs"), "info", rt("Both values of a pair must come from the same case (this follows from the "
                                               "design)."))]
                + self._normality_checks(cells, R_("paired t-test")))

    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        lvl = words.percent(o["ci_level"])
        low, high = words.ci(o["ci_level"])
        res = new_result(self.id, rt(self.title), engine, raw)
        desc, rows = [], []
        for t in raw["tests"]:
            a, b = self._name(t["first"], ds), self._name(t["second"], ds)
            pair = f"{a} - {b}"
            desc.append({"pair": pair, "variable": a, "n": t["n"], "mean": t["mean1"], "sd": t["sd1"]})
            desc.append({"pair": "", "variable": b, "n": t["n"], "mean": t["mean2"], "sd": t["sd2"]})
            rows.append({"pair": pair, **t})
        res["tables"].append(table("descriptives", rt("Paired measurements"),
                                   [("pair", rt("Pair"), "text"), ("variable", rt("Variable"), "text"), ("n", "N", "int"),
                                    ("mean", "M", "f2"), ("sd", "SD", "f2")], desc))
        res["tables"].append(table(
            "test", rt("Paired t-test"),
            [("pair", rt("Pair"), "text"), ("mean_diff", rt("M diff."), "f2"), ("sd_diff", rt("SD diff."), "f2"),
             ("t", "t", "f2"), ("df", "df", "int"), ("p", "p", "p"), ("ci_low", low, "f2"),
             ("ci_high", high, "f2"), ("r", "r", "f2")],
            rows, [rt("Difference = first - second; r = correlation of the pair.") + " "
                   + _alt_note(o["alternative"], rt("difference"))]))
        res["tables"].append(table(
            "effect", rt("Effect size"),
            [("pair", rt("Pair"), "text"), ("d", rt("Cohen's d_z"), "f2"), ("d_ci_low", low, "f2"),
             ("d_ci_high", high, "f2"), ("g", rt("Hedges' g_z"), "f2"),
             ("g_ci_low", low, "f2"), ("g_ci_high", high, "f2")], rows))
        for t in raw["tests"]:
            a, b = self._name(t["first"], ds), self._name(t["second"], ds)
            if t.get("t") is None:
                res["warnings"].append(rt("{pair}: at least two pairs with different differences are needed.",
                                          pair=f"{a} - {b}"))
                continue
            sig = t["p"] < 0.05
            say = {"first": f"{a} (M = {f2(t['mean1'])})", "second": f"{b} (M = {f2(t['mean2'])})",
                   "stats": rt("t({df}) = {t}, {p}, d_z = {d} ({effect})", df=df_text(t["df"]), t=f2(t["t"]),
                               p=p_text(t["p"]), d=f2(t["d"]), effect=effect(effect_label(t["d"])))}
            res["interpretation"].append(
                rt("{first} did not differ significantly from {second}, {stats}.", **say) if not sig else
                rt("{first} was significantly higher than {second}, {stats}.", **say) if t["mean_diff"] > 0 else
                rt("{first} was significantly lower than {second}, {stats}.", **say))
        pairs = [f"{self._name(t['first'], ds)} {rt('and')} {self._name(t['second'], ds)}" for t in raw["tests"]]
        res["methods"] = rt("Paired-samples t-tests compared {pairs} ({alternative}). Effect sizes are Cohen's d_z and "
                            "Hedges' g_z with {level}% confidence intervals; normality of the differences was checked with "
                            "the Shapiro-Wilk test.", pairs=_list(pairs),
                            alternative=words.alternative(o["alternative"]), level=lvl)
        return res

    def script_body(self, language, spec):
        o = self.options(spec)
        pairs = list(zip(spec["roles"]["first"], spec["roles"]["second"]))
        if language == "r":
            plist = "list(" + ", ".join(f"c({_rs(a)}, {_rs(b)})" for a, b in pairs) + ")"
            return R_HELPERS + f"""
results <- do.call(rbind, lapply({plist}, function(pr) {{
  x <- as.numeric(data[[pr[1]]]); y <- as.numeric(data[[pr[2]]]); ok <- !is.na(x) & !is.na(y)
  x <- x[ok]; y <- y[ok]; n <- length(x)
  tt <- t.test(x, y, paired = TRUE, alternative = "{_r_alt(o['alternative'])}", conf.level = {o['ci_level']})
  es <- d_ci(unname(tt$statistic), n - 1, sqrt(1 / n), {o['ci_level']})
  data.frame(first = pr[1], second = pr[2], n = n, mean_diff = mean(x - y), sd_diff = sd(x - y),
             t = unname(tt$statistic), df = unname(tt$parameter), p = tt$p.value, ci_low = tt$conf.int[1],
             ci_high = tt$conf.int[2], r = cor(x, y), d = es$d, d_ci_low = es$low, d_ci_high = es$high,
             g = es$g, g_ci_low = es$g_low, g_ci_high = es$g_high,
             shapiro_p = if (n >= 3 && n <= 5000) shapiro.test(x - y)$p.value else NA)
}}))
print(results, digits = 6, row.names = FALSE)
"""
        return PY_HELPERS + f"""
rows = []
for a, b in {pairs!r}:
    x = pd.to_numeric(data[a], errors="coerce"); y = pd.to_numeric(data[b], errors="coerce")
    ok = x.notna() & y.notna()
    x = x[ok].to_numpy(dtype=float); y = y[ok].to_numpy(dtype=float); n = len(x)
    tt = stats.ttest_rel(x, y, alternative="{o['alternative']}")
    ci = tt.confidence_interval({o['ci_level']})
    es = d_ci(tt.statistic, n - 1, np.sqrt(1 / n), {o['ci_level']})
    rows.append({{"first": a, "second": b, "n": n, "mean_diff": (x - y).mean(), "sd_diff": (x - y).std(ddof=1),
                 "t": tt.statistic, "df": n - 1, "p": tt.pvalue, "ci_low": ci.low + 0, "ci_high": ci.high + 0,
                 "r": np.corrcoef(x, y)[0, 1], **es,
                 "shapiro_p": stats.shapiro(x - y).pvalue if 3 <= n <= 5000 else np.nan}})
results = pd.DataFrame(rows)
with pd.option_context("display.max_columns", None, "display.width", 250):
    print(results.to_string(index=False))
"""


# ====================================================================== shared script code
R_HELPERS = """# Noncentral t distribution function (R's pt() is exact only for |ncp| <= 37.62)
pt_nc <- function(t, df, ncp) {
  if (abs(ncp) <= 37.62) return(pt(t, df, ncp))
  f <- function(v) pnorm(t * sqrt(v / df) - ncp) * dchisq(v, df)
  integrate(f, max(0, df - 40 * sqrt(2 * df)), df + 40 * sqrt(2 * df), rel.tol = 1e-13, abs.tol = 0,
            subdivisions = 2000L)$value
}

# Cohen's d / Hedges' g with a confidence interval from the noncentral t distribution
d_ci <- function(t, df, k, level) {
  a <- (1 - level) / 2
  f <- function(p) uniroot(function(l) pt_nc(t, df, l) - p, c(t - 50, t + 50), tol = 1e-12)$root
  j <- exp(lgamma(df / 2) - log(sqrt(df / 2)) - lgamma((df - 1) / 2))
  lo <- f(1 - a) * k; hi <- f(a) * k
  list(d = t * k, low = lo, high = hi, g = t * k * j, g_low = lo * j, g_high = hi * j)
}
"""

PY_HELPERS = """from scipy import integrate
from scipy.optimize import brentq
from scipy.special import gammaln


def nct_cdf(t, df, ncp):
    \"\"\"Noncentral t distribution function; direct integration where SciPy returns NaN.\"\"\"
    p = stats.nct.cdf(t, df, ncp)
    if np.isfinite(p):
        return p
    f = lambda v: stats.norm.cdf(t * np.sqrt(v / df) - ncp) * stats.chi2.pdf(v, df)
    s = np.sqrt(2 * df)
    return integrate.quad(f, max(0.0, df - 40 * s), df + 40 * s, epsabs=0, epsrel=1e-13, limit=2000)[0]


def d_ci(t, df, k, level):
    \"\"\"Cohen's d / Hedges' g with a confidence interval from the noncentral t distribution.\"\"\"
    a = (1 - level) / 2

    def ncp(p):
        lo, hi = t - 10, t + 10
        while nct_cdf(t, df, lo) < p:
            lo -= 10
        while nct_cdf(t, df, hi) > p:
            hi += 10
        return brentq(lambda l: nct_cdf(t, df, l) - p, lo, hi, xtol=1e-14)
    j = np.exp(gammaln(df / 2) - np.log(np.sqrt(df / 2)) - gammaln((df - 1) / 2))
    lo, hi = ncp(1 - a) * k, ncp(a) * k
    return {"d": t * k, "d_ci_low": lo, "d_ci_high": hi, "g": t * k * j, "g_ci_low": lo * j, "g_ci_high": hi * j}
"""


# ====================================================================== helpers
_list = words.listed


def _rs(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _rvec(cols):
    return "c(" + ", ".join(_rs(c) for c in cols) + ")"


def _r_val(v):
    return _rs(v) if isinstance(v, str) else repr(v)


def _r_alt(a):
    return {"two-sided": "two.sided", "greater": "greater", "less": "less"}[a]


def _plain(v):
    """numpy value -> plain JSON value (whole floats become ints)."""
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def _short(v):
    v = _plain(v)
    return str(v)


def _same(a, b) -> bool:
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return str(a) == str(b)


def _sort_key(v):
    try:
        return (0, float(v), "")
    except (TypeError, ValueError):
        return (1, 0.0, str(v))


__all__ = ["OneSampleTTest", "IndependentTTest", "PairedTTest", "Dataset", "math"]
