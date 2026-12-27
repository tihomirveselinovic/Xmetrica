"""One-way analysis of variance: Welch's F by default, the classic F, Levene's test, Shapiro-Wilk per
group, eta squared and omega squared with confidence intervals, Games-Howell and Tukey post hoc tests.

  Classic F = MS between / MS within, df = (k - 1, N - k).
  Welch (1951): w_i = n_i / s_i^2, m* = sum(w_i m_i) / W, L = sum((1 - w_i / W)^2 / (n_i - 1)),
     F = [sum(w_i (m_i - m*)^2) / (k - 1)] / [1 + 2 (k - 2) L / (k^2 - 1)], df = (k - 1, (k^2 - 1) / (3 L)).
  eta^2 = SS between / SS total; omega^2 = (SS between - (k - 1) MS within) / (SS total + MS within).
  Their intervals invert the noncentral F distribution for the noncentrality lambda (Steiger, 2004) and
  apply the same formulas with F = lambda / (k - 1): eta^2 = lambda / (lambda + N - k),
  omega^2 = max(0, (lambda - (k - 1)) / (lambda + N - k + 1)).
  Tukey-Kramer: q = |M_j - M_i| / sqrt(MS within / 2 (1/n_i + 1/n_j)), studentized range (k, N - k).
  Games-Howell: q = |M_j - M_i| / sqrt((s_i^2/n_i + s_j^2/n_j) / 2), studentized range (k, Welch df of the pair).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import pandas as pd

from ..i18n import R_, ntr, rt, tr
from ..results import new_result, table
from . import words
from .base import Check, Meta, Role, SpecError
from .ttests import _TTestBase, _list, _plain, _r_val, _rs, _rvec, _same, _short, _sort_key
from .words import df_text, f2, p_text

ES_KEYS = ("eta2_ci_low", "eta2_ci_high", "omega2_ci_low", "omega2_ci_high")


def es_label(v: float | None) -> str:
    """Cohen (1988) for eta^2 / omega^2: .01 small, .06 medium, .14 large."""
    if v is None:
        return ""
    return "negligible" if v < 0.01 else "small" if v < 0.06 else "medium" if v < 0.14 else "large"


class OneWayAnova(_TTestBase):
    NONPARAMETRIC = ("kruskal", R_("Kruskal-Wallis test"))

    def __init__(self):
        super().__init__(
            id="anova_oneway", title="One-way ANOVA", question="compare", version=1, since="0.3",
            roles=[Role("outcomes", "Outcome variables", ("scale", "ordinal"), 1, None, "What is compared"),
                   Role("group", "Grouping variable", ("nominal", "ordinal"), 1, 1,
                        "Which group each case is in (two or more groups)")],
            defaults={"groups": None, "ci_level": 0.95},
            # R's ptukey() is accurate to about 8 significant digits (SciPy's to about 12)
            tolerances={**{k: 1e-6 for k in ES_KEYS}, "p_adj": 1e-7, "ci_low": 1e-7, "ci_high": 1e-7},
            meta=Meta(
                purpose="Compares the means of two or more independent groups (e.g. three faculties).",
                hypotheses=["H0: all population means are equal.", "H1: at least two means differ."],
                assumptions=["Independent observations within and between groups (design, not checked).",
                             "Approximately normal values in each group; checked with Shapiro-Wilk per group. "
                             "With 30 or more cases per group the test is robust to non-normality.",
                             "Equal variances only for the classic F and Tukey's test; Welch's F (the default) "
                             "and the Games-Howell test do not need it. Levene's test is shown for information."],
                statistics=["n, M, SD, SE per group", "Welch's F (default) and the classic F with sums of "
                            "squares: F, df, p", "Levene's test",
                            "post hoc: Games-Howell (default) and Tukey-Kramer: mean difference, confidence "
                            "interval, adjusted p"],
                effect_size="eta squared and omega squared (less biased), with confidence intervals from the "
                            "noncentral F distribution.",
                intervals="Confidence level 95% by default (option ci_level); post hoc intervals are "
                          "family-wise (studentized range).",
                missing="Cases with a missing outcome or group are left out, outcome by outcome.",
                interpretation=["The Welch result and the Games-Howell comparisons are used in the plain-words "
                                "text and the methods text.",
                                "Significant when p < .05.",
                                "omega^2 < .01 negligible, < .06 small, < .14 medium, otherwise large "
                                "(Cohen, 1988)."],
                validation=["Dobson's (1983) plant growth data (R's PlantGrowth): published classic F, Welch's F "
                            "and Tukey's comparisons; Games-Howell as published",
                            "exact rational arithmetic for the sums of squares, F and Welch's F and df",
                            "effect-size limits checked with a 40-digit noncentral F (mpmath)",
                            "Tukey p-values and quantiles: R's ptukey = SciPy's studentized_range",
                            "R = Python on edge cases (missing values, a group with one case, unequal groups, "
                            "text groups, chosen groups)",
                            "scripts using R's oneway.test / TukeyHSD and SciPy's f_oneway / tukey_hsd "
                            "reproduce the numbers"],
                references=["Welch, B. L. (1951). Biometrika, 38, 330-336.",
                            "Games, P. A., & Howell, J. F. (1976). Journal of Educational Statistics, 1, 113-125.",
                            "Kramer, C. Y. (1956). Biometrics, 12, 307-310.",
                            "Steiger, J. H. (2004). Psychological Methods, 9, 164-182.",
                            "Delacre, M., Leys, C., Mora, Y. L., & Lakens, D. (2019). Taking parametric "
                            "assumptions seriously. International Review of Social Psychology, 32(1)."]))

    # ---- groups
    def group_levels(self, spec, ds) -> list:
        o = self.options(spec)
        g = spec.get("roles", {}).get("group", [])
        if not g or g[0] not in ds:
            raise SpecError(tr("Choose a grouping variable."))
        values = sorted(pd.unique(ds.column(g[0]).dropna()), key=_sort_key)
        if o.get("groups"):
            levels = list(o["groups"])
            for lv in levels:
                if not any(_same(lv, v) for v in values):
                    raise SpecError(tr("Group {group} does not occur in {variable}.", group=repr(lv), variable=g[0]))
            if len({str(_plain(v)) for v in levels}) != len(levels):
                raise SpecError(tr("Each group can be chosen once."))
        else:
            levels = [_plain(v) for v in values]
        if len(levels) < 2:
            raise SpecError(tr("{variable} needs at least two groups.", variable=g[0]))
        if len(levels) > 50:
            raise SpecError(ntr("{variable} has {n} different value; is it really a grouping variable?",
                                "{variable} has {n} different values; is it really a grouping variable?",
                                len(levels), variable=g[0]))
        return levels

    def validate(self, spec, ds):
        errors = super(_TTestBase, self).validate(spec, ds)
        if not (0.5 < float(self.options(spec).get("ci_level", 0.95)) < 1):
            errors.append(tr("Confidence level must be between 0.5 and 1 (e.g. 0.95)."))
        if not errors:
            try:
                self.group_levels(spec, ds)
            except SpecError as e:
                errors.append(str(e))
        return errors

    def frame(self, spec, ds):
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
        var = ds.variable(spec["roles"]["group"][0])
        out = []
        for lv in self.group_levels(spec, ds):
            lab = next((t for k, t in var.value_labels.items() if _same(k, lv)), None)
            out.append(lab or _short(lv))
        return out

    # ---- checks
    def _checks(self, spec, ds, raw=None):
        if raw is None:
            return [Check(rt("Normality and variances"), "info", words.later())]
        labels = self.level_labels(spec, ds)
        checks = [Check(rt("Independent observations"), "info",
                        rt("Each case should be in one group only, and cases should not influence each other "
                           "(this follows from the design)."))]
        for t in raw["tests"]:
            name = self._name(t["name"], ds)
            small = [labels[gr["code"] - 1] for gr in t["groups"] if gr["n"] < 2]
            if small:
                checks.append(Check(
                    rt("Group size: {what}", what=name), "warn",
                    rt("{group} has fewer than two values; Welch's F and the Games-Howell test need at least two per "
                       "group.", group=small[0]) if len(small) == 1 else
                    rt("{groups} have fewer than two values; Welch's F and the Games-Howell test need at least two per "
                       "group.", groups=_list(small))))
            cells = [(f"{name}, {labels[gr['code'] - 1]}", gr["n"], gr.get("shapiro_w"), gr.get("shapiro_p"))
                     for gr in t["groups"] if gr["n"] > 0]
            checks += self._normality_checks(cells, R_("ANOVA"))
            if t.get("levene_p") is not None:
                eq = t["levene_p"] >= 0.05
                checks.append(Check(
                    rt("Equal variances: {what}", what=name), "ok",
                    rt("Levene F({df1}, {df2}) = {f}, {p}.", df1=t["levene_df1"], df2=t["levene_df2"],
                       f=f2(t["levene_f"]), p=p_text(t["levene_p"])) + " "
                    + (rt("Variances look equal.") if eq else rt("Variances differ.")) + " "
                    + rt("Welch's F and the Games-Howell test, used by default, do not assume equal variances.")))
        return checks

    # ---- result
    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        lvl = words.percent(o["ci_level"])
        low, high = words.ci(o["ci_level"])
        labels = self.level_labels(spec, ds)
        gname = self._name(spec["roles"]["group"][0], ds)
        res = new_result(self.id, rt(self.title), engine, raw)
        desc, tests, ss, eff, gh, tk = [], [], [], [], [], []
        for t in raw["tests"]:
            name = self._name(t["name"], ds)
            for i, gr in enumerate(t["groups"]):
                desc.append({"variable": name if i == 0 else "", "group": labels[gr["code"] - 1], **gr})
            w, c = t.get("welch") or {}, t.get("classic") or {}
            tests.append({"variable": name, "test": rt("Welch (default)"), **w})
            tests.append({"variable": "", "test": rt("Classic (equal variances)"),
                          **{k: c.get(k) for k in ("f", "df1", "df2", "p")}})
            if c:
                ss += [{"variable": name, "source": rt("Between groups"), "ss": c["ss_between"], "df": c["df1"],
                        "ms": c["ms_between"], "f": c.get("f"), "p": c.get("p")},
                       {"variable": "", "source": rt("Within groups"), "ss": c["ss_within"], "df": c["df2"],
                        "ms": c["ms_within"]},
                       {"variable": "", "source": rt("Total"), "ss": c["ss_total"], "df": c["df1"] + c["df2"]}]
            eff.append({"variable": name, **{k: v for k, v in t.items() if k.startswith(("levene", "eta2", "omega2"))},
                        "omega2_shown": None if t.get("omega2") is None else max(0.0, t["omega2"])})
            for rows, key in ((gh, "games_howell"), (tk, "tukey")):
                for j, r in enumerate(t.get(key) or []):
                    rows.append({"variable": name if j == 0 else "",
                                 "pair": f"{labels[r['g2'] - 1]} - {labels[r['g1'] - 1]}", **r})
        res["tables"].append(table("descriptives", rt("Groups of {variable}", variable=gname),
                                   [("variable", rt("Variable"), "text"), ("group", rt("Group"), "text"), ("n", "N", "int"),
                                    ("mean", "M", "f2"), ("sd", "SD", "f2"), ("se", "SE", "f2")], desc))
        res["tables"].append(table(
            "test", rt("Tests of equal means"),
            [("variable", rt("Variable"), "text"), ("test", rt("Test"), "text"), ("f", "F", "f2"), ("df1", "df1", "df"),
             ("df2", "df2", "df"), ("p", "p", "p")], tests,
            [rt("Welch's F does not assume equal variances and is used for the interpretation.")]))
        res["tables"].append(table(
            "anova", rt("Analysis of variance (classic)"),
            [("variable", rt("Variable"), "text"), ("source", rt("Source"), "text"), ("ss", "SS", "f2"), ("df", "df", "int"),
             ("ms", "MS", "f2"), ("f", "F", "f2"), ("p", "p", "p")], ss))
        res["tables"].append(table(
            "levene", rt("Levene's test of equal variances"),
            [("variable", rt("Variable"), "text"), ("levene_f", "F", "f2"), ("levene_df1", "df1", "int"),
             ("levene_df2", "df2", "int"), ("levene_p", "p", "p")], eff,
            [rt("Deviations from the group means. Shown for information: Welch's F does not assume equal variances.")]))
        res["tables"].append(table(
            "effect", rt("Effect size"),
            [("variable", rt("Variable"), "text"), ("eta2", "eta2", "f3"), ("eta2_ci_low", low, "f3"),
             ("eta2_ci_high", high, "f3"), ("omega2_shown", "omega2", "f3"),
             ("omega2_ci_low", low, "f3"), ("omega2_ci_high", high, "f3")], eff,
            [rt("omega2 is less biased than eta2; negative estimates are shown as 0. Intervals from the noncentral F "
                "distribution of the classic F.")]))
        ph_cols = [("variable", rt("Variable"), "text"), ("pair", rt("Comparison"), "text"), ("diff", rt("M diff."), "f2"),
                   ("se", "SE", "f2"), ("ci_low", low, "f2"), ("ci_high", high, "f2"),
                   ("p_adj", "p", "p")]
        res["tables"].append(table("games_howell", rt("Post hoc comparisons: Games-Howell (default)"), ph_cols, gh,
                                   [rt("Does not assume equal variances. p-values and intervals are adjusted for "
                                       "all comparisons (studentized range).")]))
        res["tables"].append(table("tukey", rt("Post hoc comparisons: Tukey-Kramer (equal variances)"), ph_cols, tk,
                                   [rt("p-values and intervals are adjusted for all comparisons (studentized range).")]))
        for t in raw["tests"]:
            name = self._name(t["name"], ds)
            w = t.get("welch") or {}
            if w.get("f") is None:
                res["warnings"].append(
                    rt("{variable}: Welch's F needs at least two values with some spread in each group; the classic F is "
                       "shown.", variable=name) if (t.get("classic") or {}).get("f") is not None else
                    rt("{variable}: Welch's F needs at least two values with some spread in each group.", variable=name))
                continue
            sig = w["p"] < 0.05
            om = max(0.0, t["omega2"]) if t.get("omega2") is not None else None
            values = {"df1": df_text(w["df1"]), "df2": df_text(w["df2"]), "f": f2(w["f"]), "p": p_text(w["p"])}
            stat = (rt("Welch's F({df1}, {df2}) = {f}, {p}", **values) if om is None else
                    rt("Welch's F({df1}, {df2}) = {f}, {p}, omega2 = {omega2} ({effect})", **values, omega2=f2(om),
                       effect=words.effect(es_label(om))))
            if not sig:
                res["interpretation"].append(rt("{variable}: the groups of {grouping} do not differ significantly, "
                                                "{stats}.", variable=name, grouping=gname, stats=stat))
                continue
            res["interpretation"].append(rt("{variable}: the groups of {grouping} differ significantly, {stats}.",
                                            variable=name, grouping=gname, stats=stat))
            means = {gr["code"]: gr.get("mean") for gr in t["groups"]}
            diffs = [r for r in (t.get("games_howell") or []) if r["p_adj"] < 0.05]
            if t["k"] > 2:
                if diffs:
                    parts = []
                    for r in diffs:
                        hi, lo = (r["g2"], r["g1"]) if r["diff"] > 0 else (r["g1"], r["g2"])
                        parts.append(rt("{higher} (M = {mean1}) higher than {lower} (M = {mean2}), {p}",
                                        higher=labels[hi - 1], mean1=f2(means[hi]), lower=labels[lo - 1],
                                        mean2=f2(means[lo]), p=p_text(r["p_adj"])))
                    res["interpretation"].append("  Games-Howell: " + "; ".join(parts) + ".")
                else:
                    res["interpretation"].append("  Games-Howell: " + rt(
                        "no pair of groups differs significantly on its own (the overall difference is spread over several "
                        "groups)."))
        names = [self._name(t["name"], ds) for t in raw["tests"]]
        res["methods"] = rt(
            "Welch's one-way analyses of variance (which do not assume equal variances) compared {variables} between the "
            "groups of {grouping} ({groups}), followed by Games-Howell post hoc tests. Effect sizes are eta squared and "
            "omega squared with {level}% confidence intervals; normality was checked with the Shapiro-Wilk test in each "
            "group and the equality of variances with Levene's test.", variables=_list(names), grouping=gname,
            groups=_list(labels), level=lvl)
        return res

    # ---- scripts
    def script_body(self, language, spec):
        o = self.options(spec)
        outs = spec["roles"]["outcomes"]
        g = spec["roles"]["group"][0]
        levels = o.get("groups")
        level = float(o["ci_level"])
        if language == "r":
            lv = ("c(" + ", ".join(_r_val(v) for v in levels) + ")") if levels else \
                f"sort(unique(na.omit(data[[{_rs(g)}]])))"
            return f"""levels <- {lv}   # the groups compared
games_howell <- function(y, grp, level) {{
  k <- nlevels(grp); out <- NULL
  for (i in 1:(k - 1)) for (j in (i + 1):k) {{
    xi <- y[grp == levels(grp)[i]]; xj <- y[grp == levels(grp)[j]]
    vi <- var(xi) / length(xi); vj <- var(xj) / length(xj); d <- mean(xj) - mean(xi)
    se <- sqrt((vi + vj) / 2); df <- (vi + vj)^2 / (vi^2 / (length(xi) - 1) + vj^2 / (length(xj) - 1))
    qc <- uniroot(function(q) ptukey(q, k, df) - level, c(1e-8, 100), tol = 1e-13)$root
    out <- rbind(out, data.frame(comparison = paste(levels(grp)[j], levels(grp)[i], sep = "-"), diff = d,
                                 p = ptukey(abs(d) / se, k, df, lower.tail = FALSE),
                                 ci_low = d - qc * se, ci_high = d + qc * se))
  }}
  out
}}
results <- NULL; posthoc <- NULL
for (v in {_rvec(outs)}) {{
  ok <- !is.na(data[[v]]) & data[[{_rs(g)}]] %in% levels
  y <- as.numeric(data[[v]][ok]); grp <- factor(data[[{_rs(g)}]][ok], levels = levels)
  grp <- droplevels(grp)
  welch <- oneway.test(y ~ grp, var.equal = FALSE)
  fit <- aov(y ~ grp); tab <- summary(fit)[[1]]
  results <- rbind(results, data.frame(variable = v, welch_f = unname(welch$statistic),
    welch_df2 = unname(welch$parameter[2]), welch_p = welch$p.value, f = tab[1, "F value"], p = tab[1, "Pr(>F)"],
    eta2 = tab[1, "Sum Sq"] / sum(tab[, "Sum Sq"])))
  tk <- TukeyHSD(fit, conf.level = {level})$grp
  posthoc <- rbind(posthoc,
    data.frame(variable = v, test = "tukey", comparison = rownames(tk), diff = tk[, "diff"], p = tk[, "p adj"],
               ci_low = tk[, "lwr"], ci_high = tk[, "upr"]),
    data.frame(variable = v, test = "games_howell", games_howell(y, grp, {level})))
}}
print(results, digits = 6, row.names = FALSE)
print(posthoc, digits = 6, row.names = FALSE)
# Note: R's TukeyHSD intervals use qtukey(), which is exact to about 4 digits only.
"""
        lv = repr(levels) if levels else f"sorted(data[{g!r}].dropna().unique())"
        return f"""from scipy.optimize import brentq
levels = {lv}   # the groups compared


def welch_anova(groups):
    n = np.array([len(x) for x in groups], float); m = np.array([x.mean() for x in groups])
    w = n / np.array([x.var(ddof=1) for x in groups]); W = w.sum(); k = len(groups)
    mstar = (w * m).sum() / W; lam = ((1 - w / W) ** 2 / (n - 1)).sum()
    f = (w * (m - mstar) ** 2).sum() / (k - 1) / (1 + 2 * (k - 2) / (k * k - 1) * lam)
    df2 = (k * k - 1) / (3 * lam)
    return f, df2, stats.f.sf(f, k - 1, df2)


def qtukey(level, k, df):
    return brentq(lambda q: stats.studentized_range.cdf(q, k, df) - level, 1e-8, 100, xtol=1e-13)


rows, posthoc = [], []
for v in {outs!r}:
    y = pd.to_numeric(data[v], errors="coerce")
    groups, names = [], []
    for lv in levels:
        x = y[(data[{g!r}] == lv) & y.notna()].to_numpy(dtype=float)
        if len(x):
            groups.append(x); names.append(str(lv))
    classic = stats.f_oneway(*groups)
    wf, wdf2, wp = welch_anova(groups)
    allx = np.concatenate(groups)
    ssb = sum(len(x) * (x.mean() - allx.mean()) ** 2 for x in groups)
    rows.append({{"variable": v, "welch_f": wf, "welch_df2": wdf2, "welch_p": wp, "f": classic.statistic,
                 "p": classic.pvalue, "eta2": ssb / ((allx - allx.mean()) ** 2).sum()}})
    tk = stats.tukey_hsd(*groups)
    ci = tk.confidence_interval({level})
    k = len(groups)
    for i in range(k):
        for j in range(i + 1, k):
            posthoc.append({{"variable": v, "test": "tukey", "comparison": names[j] + "-" + names[i],
                            "diff": groups[j].mean() - groups[i].mean(), "p": tk.pvalue[j, i],
                            "ci_low": ci.low[j, i], "ci_high": ci.high[j, i]}})
    for i in range(k):
        for j in range(i + 1, k):
            xi, xj = groups[i], groups[j]
            vi, vj = xi.var(ddof=1) / len(xi), xj.var(ddof=1) / len(xj)
            d = xj.mean() - xi.mean(); se = np.sqrt((vi + vj) / 2)
            df = (vi + vj) ** 2 / (vi ** 2 / (len(xi) - 1) + vj ** 2 / (len(xj) - 1))
            qc = qtukey({level}, k, df)
            posthoc.append({{"variable": v, "test": "games_howell", "comparison": names[j] + "-" + names[i],
                            "diff": d, "p": stats.studentized_range.sf(abs(d) / se, k, df),
                            "ci_low": d - qc * se, "ci_high": d + qc * se}})
results = pd.DataFrame(rows)
posthoc = pd.DataFrame(posthoc)
with pd.option_context("display.max_columns", None, "display.width", 200):
    print(results.to_string(index=False))
    print(posthoc.to_string(index=False))
"""
