"""Two-way analysis of variance (Type III) and the analysis of variance for repeated measurements.

The formulas are in engines/designs.py; both engines compute the same numbers.

Copyright (C) 2026 Tihomir Veselinovi\u0107 - GPL-3.0-or-later
"""
from __future__ import annotations

import pandas as pd

from ..i18n import R_, rnt, rt, tr
from ..results import new_result, table
from . import words
from .anova import es_label
from .base import AnalysisDef, Check, Meta, Role
from .ttests import SMALL_SAMPLE, _list, _rs, _rvec, _short
from .words import df_text, f2, f3, p_text

MAX_CELLS = 60


def _name(n, ds):
    return ds.variable(n).label or n if n in ds else n


def _level_error(o) -> list[str]:
    ok = 0.5 < float(o.get("ci_level", 0.95)) < 1
    return [] if ok else [tr("Confidence level must be between 0.5 and 1 (e.g. 0.95).")]


def _f_text(f, df1, df2, p) -> str:
    return words.series([rt("F({df1}, {df2}) = {f}", df1=df_text(df1), df2=df_text(df2), f=f2(f)), p_text(p)])


class TwoWayAnova(AnalysisDef):
    needs_engine_for_checks = True
    script_needs_data = True

    def __init__(self):
        super().__init__(
            id="anova_twoway", title="Two-way ANOVA", question="compare", version=1, since="1.4",
            roles=[Role("outcome", "Outcome variable", ("scale", "ordinal"), 1, 1, "What is compared"),
                   Role("factor_a", "First factor", ("nominal", "ordinal"), 1, 1, "First grouping variable"),
                   Role("factor_b", "Second factor", ("nominal", "ordinal"), 1, 1, "Second grouping variable")],
            defaults={"ci_level": 0.95},
            tolerances={"eta2p_ci_low": 1e-6, "eta2p_ci_high": 1e-6, "p_adj": 1e-7, "ci_low": 1e-7, "ci_high": 1e-7},
            meta=Meta(
                purpose="Compares means by two grouping variables at once and tests whether the effect of one depends "
                        "on the other (the interaction).",
                hypotheses=["H0 for each factor: its estimated marginal means are equal.",
                            "H0 for the interaction: the differences between the groups of one factor are the same in "
                            "every group of the other."],
                assumptions=["Independent observations (design, not checked).",
                             "Approximately normal residuals; Shapiro-Wilk test of the residuals (less important with 30 "
                             "or more cases per combination).",
                             "Equal variances in all combinations; Levene's test.",
                             "Every combination of the two factors has cases."],
                statistics=["n, M, SD, SE of every combination",
                            "SS (Type III), df, MS, F and p of both factors and the interaction",
                            "estimated marginal means and their Tukey-Kramer comparisons",
                            "simple effects: one factor within each group of the other, p adjusted by Holm"],
                effect_size="partial eta squared with a confidence interval from the noncentral F distribution.",
                intervals="Confidence level 95% by default (option ci_level).",
                missing="Listwise: cases with the outcome and both factors.",
                interpretation=["The interaction is read first. When it is significant, the simple effects are described "
                                "instead of the main effects.",
                                "Type III sums of squares with sum-to-zero contrasts: every combination counts equally, "
                                "however many cases it has. With equal numbers all types give the same result.",
                                "Significant when p < .05. Partial eta squared < .01 negligible, < .06 small, < .14 "
                                "medium, otherwise large (Cohen, 1988)."],
                validation=["Tooth growth data (R's ToothGrowth): published sums of squares, F and p",
                            "Type III on unequal numbers of cases: statsmodels' anova_lm",
                            "scripts using R's drop1 and statsmodels' anova_lm reproduce the numbers"],
                references=["Fox, J. (2016). Applied regression analysis and generalized linear models (3rd ed.).",
                            "Kramer, C. Y. (1956). Biometrics, 12, 307-310.",
                            "Steiger, J. H. (2004). Psychological Methods, 9, 164-182.",
                            "Holm, S. (1979). Scandinavian Journal of Statistics, 6, 65-70."]))

    def validate(self, spec, ds):
        errors = super().validate(spec, ds) + _level_error(self.options(spec))
        if errors:
            return errors
        names = [spec["roles"][r][0] for r in ("outcome", "factor_a", "factor_b")]
        if len(set(names)) < 3:
            return [tr("Choose three different variables.")]
        sizes = []
        for n in names[1:]:
            k = len(ds.categories(n)[1])
            sizes.append(k)
            if k < 2:
                errors.append(tr("{variable} needs at least two groups.", variable=n))
        if not errors and sizes[0] * sizes[1] > MAX_CELLS:
            errors.append(tr("The two factors make {n} combinations; at most {most} are allowed. Merge some groups first.",
                             n=sizes[0] * sizes[1], most=MAX_CELLS))
        return errors

    def frame(self, spec, ds):
        r = spec["roles"]
        out = pd.DataFrame({"__y": ds.numeric_column(r["outcome"][0])})
        for col, role in (("__a", "factor_a"), ("__b", "factor_b")):
            codes, valid, _missing = ds.categories(r[role][0])
            out[col] = codes.where(codes <= len(valid))
        return out

    def engine_roles(self, spec):
        return {"outcome": ["__y"], "factor_a": ["__a"], "factor_b": ["__b"]}

    def level_labels(self, spec, ds, role):
        n = spec["roles"][role][0]
        return [ds.value_label(n, v) or _short(v) for v in ds.categories(n)[1]]

    def _names(self, spec, ds):
        return [_name(spec["roles"][r][0], ds) for r in ("outcome", "factor_a", "factor_b")]

    def assumptions(self, spec, ds, raw=None):
        if raw is None:
            return [Check(rt("Assumptions"), "info", words.later())]
        smallest = min(c["n"] for c in raw["cells"])
        checks = [Check(rt("Independent observations"), "info",
                        rt("Each case should be in one group only, and cases should not influence each other "
                           "(this follows from the design)."))]
        checks.append(Check(rt("Cases per combination"), "warn" if smallest < 5 else "ok",
                            rt("The smallest combination of the two factors has {n} cases.", n=smallest) + " "
                            + (rt("With fewer than 5 the results are uncertain; consider merging groups.") if smallest < 5
                               else rt("The numbers are equal in all combinations.") if raw["balanced"] else
                               rt("The numbers differ between the combinations; the sums of squares are Type III."))))
        if raw.get("shapiro_p") is not None:
            bad = raw["shapiro_p"] < 0.05
            text = rt("Shapiro-Wilk of the residuals W = {w}, {p}.", w=f3(raw["shapiro_w"]), p=p_text(raw["shapiro_p"])) + " "
            text += (rt("The residuals look normal.") if not bad else
                     rt("The residuals are not normal; with this many cases the tests are still reliable.")
                     if smallest >= SMALL_SAMPLE else
                     rt("The residuals are not normal; with a small sample the p-values may be inaccurate."))
            checks.append(Check(rt("Normal residuals"), "warn" if bad and smallest < SMALL_SAMPLE else "ok", text, "normality"))
        if raw.get("levene_p") is not None:
            bad = raw["levene_p"] < 0.05
            checks.append(Check(rt("Equal variances"), "warn" if bad else "ok",
                                rt("Levene F({df1}, {df2}) = {f}, {p}.", df1=raw["levene_df1"], df2=raw["levene_df2"],
                                   f=f2(raw["levene_f"]), p=p_text(raw["levene_p"])) + " "
                                + (rt("Variances differ; the F tests are less reliable, above all when the numbers of cases "
                                      "are unequal.") if bad else rt("Variances look equal."))))
        return checks

    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        yname, aname, bname = self._names(spec, ds)
        la, lb = self.level_labels(spec, ds, "factor_a"), self.level_labels(spec, ds, "factor_b")
        low, high = words.ci(o["ci_level"])
        res = new_result(self.id, rt(self.title), engine, raw)
        inter = rt("{first} x {second}", first=aname, second=bname)
        rows = [{"a": la[c["a"] - 1] if c["b"] == 1 else "", "b": lb[c["b"] - 1], **{k: c.get(k) for k in ("n", "mean", "sd", "se")}}
                for c in raw["cells"]]
        res["tables"].append(table("descriptives", rt("{outcome} by {first} and {second}", outcome=yname, first=aname,
                                                       second=bname),
                                   [("a", aname, "text"), ("b", bname, "text"), ("n", "N", "int"), ("mean", "M", "f2"),
                                    ("sd", "SD", "f2"), ("se", "SE", "f2")], rows,
                                   [f"N = {raw['n']}" + (f"; {rt('{n} left out', n=raw['missing'])}." if raw["missing"] else ".")]))
        names = {"a": aname, "b": bname, "ab": inter}
        rows = [{"source": names[e["term"]], **{k: v for k, v in e.items() if k != "term"}} for e in raw["effects"]]
        rows += [{"source": rt("Error"), **raw["residual"]}, {"source": rt("Total"), **raw["total"]}]
        res["tables"].append(table("anova", rt("Analysis of variance"),
                                   [("source", rt("Source"), "text"), ("ss", "SS", "f2"), ("df", "df", "int"), ("ms", "MS", "f2"),
                                    ("f", "F", "f2"), ("p", "p", "p"), ("eta2p", "eta2p", "f3"),
                                    ("eta2p_ci_low", low, "f3"), ("eta2p_ci_high", high, "f3")], rows,
                                   [rt("Type III sums of squares; R2 of the model = {r2}.", r2=f3(raw["r2"]))]))
        for key, labels, title in (("a", la, aname), ("b", lb, bname)):
            res["tables"].append(table(
                f"emm_{key}", rt("Estimated marginal means of {variable}", variable=title),
                [("group", rt("Group"), "text"), ("mean", "M", "f2"), ("se", "SE", "f2"), ("ci_low", low, "f2"),
                 ("ci_high", high, "f2")], [{"group": labels[m["code"] - 1], **m} for m in raw[f"emm_{key}"]],
                [rt("Every group of the other factor counts equally.")]))
        for key, labels, title in (("a", la, aname), ("b", lb, bname)):
            if len(labels) > 2:
                res["tables"].append(table(
                    f"pairs_{key}", rt("Post hoc comparisons of {variable}: Tukey-Kramer", variable=title),
                    [("pair", rt("Comparison"), "text"), ("diff", rt("M diff."), "f2"), ("se", "SE", "f2"),
                     ("ci_low", low, "f2"), ("ci_high", high, "f2"), ("p_adj", "p", "p")],
                    [{"pair": f"{labels[r['g2'] - 1]} - {labels[r['g1'] - 1]}", **r} for r in raw[f"pairs_{key}"]],
                    [rt("Differences of the estimated marginal means. p-values and intervals are adjusted for all comparisons "
                        "(studentized range).")]))
        rows = [{"effect": rt("{variable} when {other} = {group}", variable=aname if s["factor"] == "a" else bname,
                              other=bname if s["factor"] == "a" else aname,
                              group=(lb if s["factor"] == "a" else la)[s["at"] - 1]), **s} for s in raw["simple"]]
        res["tables"].append(table("simple", rt("Simple effects"),
                                   [("effect", rt("Effect"), "text"), ("f", "F", "f2"), ("df1", "df1", "int"),
                                    ("df2", "df2", "int"), ("p", "p", "p"), ("p_adj", rt("p (Holm)"), "p")], rows,
                                   [rt("One factor within each group of the other, tested with the error of the whole model. "
                                       "Read them when the interaction is significant.")]))
        e = {x["term"]: x for x in raw["effects"]}
        dfe = raw["residual"]["df"]
        stat = lambda x: rt("{test}, partial eta2 = {eta} ({effect})", test=_f_text(x["f"], x["df"], dfe, x["p"]),  # noqa: E731
                            eta=words.r2(x["eta2p"]), effect=words.effect(es_label(x["eta2p"])))
        say = res["interpretation"]
        if e["ab"]["p"] < 0.05:
            say.append(rt("The effect of {first} on {outcome} depends on {second}: the interaction is significant, {stats}. "
                          "Read the differences within the groups, not the main effects alone.", first=aname, second=bname,
                          outcome=yname, stats=stat(e["ab"])))
            for key, name, labels in (("a", aname, lb), ("b", bname, la)):
                mine = [s for s in raw["simple"] if s["factor"] == key]
                yes = [labels[s["at"] - 1] for s in mine if s["p_adj"] < 0.05]
                no = [labels[s["at"] - 1] for s in mine if s["p_adj"] >= 0.05]
                parts = []
                if yes:
                    parts.append(rt("significant for {groups}", groups=_list(yes)))
                if no:
                    parts.append(rt("not significant for {groups}", groups=_list(no)))
                say.append(rt("Differences by {variable}: {parts}.", variable=name, parts="; ".join(parts)))
        else:
            say.append(rt("The effect of {first} on {outcome} does not depend significantly on {second} (interaction: {stats}).",
                          first=aname, second=bname, outcome=yname, stats=stat(e["ab"])))
            for key, name, labels in (("a", aname, la), ("b", bname, lb)):
                x = e[key]
                say.append(rt("{variable}: the groups differ significantly in {outcome}, {stats}.", variable=name, outcome=yname,
                              stats=stat(x)) if x["p"] < 0.05 else
                           rt("{variable}: the groups do not differ significantly in {outcome}, {stats}.", variable=name,
                              outcome=yname, stats=stat(x)))
                pairs = [r for r in raw[f"pairs_{key}"] if r["p_adj"] < 0.05]
                if x["p"] < 0.05 and pairs:
                    means = {m["code"]: m["mean"] for m in raw[f"emm_{key}"]}
                    parts = []
                    for r in pairs:
                        hi, lo = (r["g2"], r["g1"]) if r["diff"] > 0 else (r["g1"], r["g2"])
                        parts.append(rt("{higher} (M = {mean1}) higher than {lower} (M = {mean2}), {p}", higher=labels[hi - 1],
                                        mean1=f2(means[hi]), lower=labels[lo - 1], mean2=f2(means[lo]), p=p_text(r["p_adj"])))
                    say.append("  " + "; ".join(parts) + ".")
        res["methods"] = rt(
            "A two-way analysis of variance tested the effects of {first} and {second} and their interaction on {outcome} (Type III "
            "sums of squares). Main effects were followed by Tukey-Kramer comparisons of the estimated marginal means and the "
            "interaction by simple effects with Holm's correction. The effect size is partial eta squared with {level}% "
            "confidence intervals; the residuals were checked with the Shapiro-Wilk test and the variances with Levene's test.",
            first=aname, second=bname, outcome=yname, level=words.percent(o["ci_level"]))
        return res

    def script_body(self, language, spec, ds=None):
        y, a, b = (spec["roles"][r][0] for r in ("outcome", "factor_a", "factor_b"))
        level = float(self.options(spec)["ci_level"])
        if language == "r":
            return f"""d <- data.frame(y = as.numeric(data[[{_rs(y)}]]), a = factor(data[[{_rs(a)}]]), b = factor(data[[{_rs(b)}]]))
d <- d[complete.cases(d), ]
contrasts(d$a) <- contr.sum(nlevels(d$a)); contrasts(d$b) <- contr.sum(nlevels(d$b))
fit <- lm(y ~ a * b, data = d)
tab <- drop1(fit, . ~ ., test = "F")                       # Type III
sse <- deviance(fit); dfe <- df.residual(fit); mse <- sse / dfe
results <- data.frame(effect = rownames(tab)[-1], ss = tab[-1, "Sum of Sq"], df = tab[-1, "Df"], f = tab[-1, "F value"],
                      p = tab[-1, "Pr(>F)"])
results$eta2p <- results$ss / (results$ss + sse)
print(results, digits = 6, row.names = FALSE)
m <- tapply(d$y, list(d$a, d$b), mean); n <- tapply(d$y, list(d$a, d$b), length)
marginal <- function(means, inv) {{                         # estimated marginal means and Tukey-Kramer comparisons
  k <- length(means); out <- NULL
  print(data.frame(group = names(means), mean = means, se = sqrt(mse * inv)), digits = 6, row.names = FALSE)
  qc <- uniroot(function(q) ptukey(q, k, dfe) - {level}, c(1e-8, 100), tol = 1e-13)$root
  for (i in 1:(k - 1)) for (j in (i + 1):k) {{
    se <- sqrt(mse * (inv[i] + inv[j])); diff <- means[j] - means[i]
    out <- rbind(out, data.frame(comparison = paste(names(means)[j], names(means)[i], sep = " - "), diff = diff, se = se,
                                 p = ptukey(abs(diff) / se * sqrt(2), k, dfe, lower.tail = FALSE),
                                 ci_low = diff - qc * se / sqrt(2), ci_high = diff + qc * se / sqrt(2)))
  }}
  out
}}
posthoc <- rbind(marginal(rowMeans(m), rowSums(1 / n) / ncol(m)^2), marginal(colMeans(m), colSums(1 / n) / nrow(m)^2))
print(posthoc, digits = 6, row.names = FALSE)
simple <- function(m, n) sapply(seq_len(nrow(m)), function(i) {{ # columns of m compared within each row
  f <- sum(n[i, ] * (m[i, ] - weighted.mean(m[i, ], n[i, ]))^2) / (ncol(m) - 1) / mse
  c(f = f, p = pf(f, ncol(m) - 1, dfe, lower.tail = FALSE)) }})
print(simple(t(m), t(n))); print(simple(m, n))
"""
        return f"""import statsmodels.api as sm
import statsmodels.formula.api as smf
d = pd.DataFrame({{"y": pd.to_numeric(data[{y!r}], errors="coerce"), "a": data[{a!r}], "b": data[{b!r}]}}).dropna()
fit = smf.ols("y ~ C(a, Sum) * C(b, Sum)", data=d).fit()
tab = sm.stats.anova_lm(fit, typ=3)
sse, dfe = fit.ssr, fit.df_resid
mse = sse / dfe
results = tab.iloc[1:4].reset_index()
results.columns = ["effect", "ss", "df", "f", "p"]
results["eta2p"] = results["ss"] / (results["ss"] + sse)
print(results.to_string(index=False))
g = d.groupby(["a", "b"])["y"]
m, n = g.mean().unstack(), g.count().unstack()
posthoc = []
for means, inv in ((m.mean(axis=1), (1 / n).sum(axis=1) / m.shape[1] ** 2), (m.mean(), (1 / n).sum() / m.shape[0] ** 2)):
    k = len(means)                                  # estimated marginal means and Tukey-Kramer comparisons
    print(pd.DataFrame({{"mean": means, "se": np.sqrt(mse * inv)}}).to_string())
    qc = stats.studentized_range.ppf({level}, k, dfe)
    for i in range(k):
        for j in range(i + 1, k):
            se, diff = np.sqrt(mse * (inv.iloc[i] + inv.iloc[j])), means.iloc[j] - means.iloc[i]
            posthoc.append({{"comparison": f"{{means.index[j]}} - {{means.index[i]}}", "diff": diff, "se": se,
                            "p": stats.studentized_range.sf(abs(diff) / se * np.sqrt(2), k, dfe),
                            "ci_low": diff - qc * se / np.sqrt(2), "ci_high": diff + qc * se / np.sqrt(2)}})
print(pd.DataFrame(posthoc).to_string(index=False))
for M, N in ((m.T, n.T), (m, n)):                   # simple effects: columns compared within each row
    for row in M.index:
        x, w = M.loc[row], N.loc[row]
        f = (w * (x - (w * x).sum() / w.sum()) ** 2).sum() / (len(x) - 1) / mse
        print(row, "F =", f, "p =", stats.f.sf(f, len(x) - 1, dfe))
"""


class RepeatedAnova(AnalysisDef):
    needs_engine_for_checks = True

    def __init__(self):
        super().__init__(
            id="anova_rm", title="Repeated-measures ANOVA", question="compare", version=1, since="1.4",
            roles=[Role("measures", "Repeated measurements", ("scale", "ordinal"), 3, None,
                        "Three or more measurements of the same cases (e.g. before, after, follow-up)")],
            defaults={"ci_level": 0.95}, tolerances={},
            meta=Meta(
                purpose="Compares the means of three or more measurements of the same cases (e.g. before, after, follow-up).",
                hypotheses=["H0: all measurements have the same population mean.", "H1: at least two means differ."],
                assumptions=["Cases are independent of each other (design, not checked).",
                             "Approximately normal residuals; Shapiro-Wilk per measurement (less important with 30 or more "
                             "cases).",
                             "Sphericity: equal variances of the differences between the measurements. Mauchly's test is shown, "
                             "but the default test does not need it: the Greenhouse-Geisser correction is always applied."],
                statistics=["M, SD, SE and confidence interval of each measurement",
                            "F, df and p without correction, with the Greenhouse-Geisser and with the Huynh-Feldt correction",
                            "Mauchly's W, chi-square, p", "paired comparisons: mean difference, t, p adjusted by Holm, d_z"],
                effect_size="partial eta squared and generalized eta squared (Olejnik & Algina, 2003); d_z for pairs.",
                intervals="Confidence level 95% by default (option ci_level); intervals of the paired differences are not "
                          "adjusted for the number of comparisons.",
                missing="Listwise: only cases with all measurements.",
                interpretation=["The result with the Greenhouse-Geisser correction and the Holm-adjusted comparisons are used in "
                                "the plain-words text and the methods text.",
                                "Significant when p < .05. Partial eta squared < .01 negligible, < .06 small, < .14 medium, "
                                "otherwise large (Cohen, 1988)."],
                validation=["Reaction times (Maxwell & Delaney; R's reacttime data): published F, Mauchly's W and p, both "
                            "epsilons and corrected p",
                            "p of Mauchly's test: the approximation as in Anderson (2003). R's mauchly.test (up to version 4.5) uses "
                            "the number of measurements in one place where the formula has the number of contrasts, so its p can "
                            "differ slightly (0.04765 instead of 0.04758 for the reaction times)",
                            "scripts using R's mauchly.test and anova reproduce the numbers",
                            "R = Python on missing values and two measurements"],
                references=["Greenhouse, S. W., & Geisser, S. (1959). Psychometrika, 24, 95-112.",
                            "Huynh, H., & Feldt, L. S. (1976). Journal of Educational Statistics, 1, 69-82.",
                            "Anderson, T. W. (2003). An introduction to multivariate statistical analysis (3rd ed.).",
                            "Mauchly, J. W. (1940). Annals of Mathematical Statistics, 11, 204-209.",
                            "Olejnik, S., & Algina, J. (2003). Psychological Methods, 8, 434-447.",
                            "Maxwell, S. E., & Delaney, H. D. (2004). Designing experiments and analyzing data (2nd ed.)."]))

    def validate(self, spec, ds):
        errors = super().validate(spec, ds) + _level_error(self.options(spec))
        names = spec.get("roles", {}).get("measures", [])
        if len(set(names)) != len(names):
            errors.append(tr("Each measurement can be chosen once."))
        return errors

    def nonparametric_spec(self, spec):
        from . import get
        return get("friedman").new_spec(dict(spec["roles"]))

    def assumptions(self, spec, ds, raw=None):
        checks = [Check(rt("Same cases"), "info",
                        rt("All measurements must come from the same cases (this follows from the design). Cases with a missing "
                           "measurement are left out."))]
        if raw is None:
            return checks
        n = raw["n"]
        if raw.get("missing"):
            checks.append(Check(rt("Missing values"), "info", rnt(
                "{n} case with a missing value is left out; {rest} cases are analysed.",
                "{n} cases with a missing value are left out; {rest} cases are analysed.", raw["missing"], rest=n)))
        bad = [_name(m["name"], ds) for m in raw["measures"] if m.get("shapiro_p") is not None and m["shapiro_p"] < 0.05]
        small = n < SMALL_SAMPLE
        checks.append(Check(rt("Normal residuals"), "warn" if bad and small else "ok",
                            rt("No evidence against a normal distribution (Shapiro-Wilk).") if not bad else
                            rt("Not normal for {measurements} (Shapiro-Wilk).", measurements=_list(bad)) + " "
                            + (rt("With a small sample the p-values may be inaccurate.") if small else
                               rt("With {n} cases the test is robust to this.", n=n)), "normality"))
        m = raw.get("mauchly")
        if m:
            checks.append(Check(rt("Sphericity"), "ok",
                                rt("Mauchly's W = {w}, {p}.", w=f3(m["w"]), p=p_text(m["p"])) + " "
                                + (rt("The differences between the measurements vary unequally.") if m["p"] < 0.05 else
                                   rt("No evidence against sphericity.")) + " "
                                + rt("The Greenhouse-Geisser correction, used by default, does not need sphericity.")))
        ordinal = [_name(x, ds) for x in spec["roles"]["measures"] if x in ds and ds.variable(x).measure == "ordinal"]
        if (bad and small) or ordinal:
            checks.append(Check(rt("Rank-based alternative"), "info",
                                rt("The Friedman test compares ranks and does not assume normal distributions; it may be the "
                                   "better choice for ratings or a small sample."), suggest=self.nonparametric_spec(spec)))
        return checks

    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        low, high = words.ci(o["ci_level"])
        names = [_name(m["name"], ds) for m in raw["measures"]]
        res = new_result(self.id, rt(self.title), engine, raw)
        res["tables"].append(table("measures", rt("Measurements"),
                                   [("variable", rt("Measurement"), "text"), ("mean", "M", "f2"), ("sd", "SD", "f2"),
                                    ("se", "SE", "f2"), ("ci_low", low, "f2"), ("ci_high", high, "f2")],
                                   [{"variable": n, **m} for n, m in zip(names, raw["measures"])],
                                   [rt("N = {n} cases with all measurements", n=raw["n"])
                                    + (f"; {rt('{n} left out', n=raw['missing'])}." if raw.get("missing") else ".")]))
        e = raw["effect"]
        rows = [{"test": rt("Greenhouse-Geisser (default)"), "f": e["f"], "df1": e["gg_df1"], "df2": e["gg_df2"], "p": e["gg_p"],
                 "eps": e["gg"]},
                {"test": "Huynh-Feldt", "f": e["f"], "df1": e["hf_df1"], "df2": e["hf_df2"], "p": e["hf_p"], "eps": e["hf"]},
                {"test": rt("Without correction (sphericity)"), "f": e["f"], "df1": e["df1"], "df2": e["df2"], "p": e["p"]}]
        res["tables"].append(table("test", rt("Tests of equal means"),
                                   [("test", rt("Test"), "text"), ("f", "F", "f2"), ("df1", "df1", "df"), ("df2", "df2", "df"),
                                    ("p", "p", "p"), ("eps", "epsilon", "f3")], rows,
                                   [rt("The Greenhouse-Geisser correction does not need sphericity and is used for the "
                                       "interpretation.")]))
        res["tables"].append(table("anova", rt("Analysis of variance"),
                                   [("source", rt("Source"), "text"), ("ss", "SS", "f2"), ("df", "df", "int"), ("ms", "MS", "f2"),
                                    ("eta2p", "eta2p", "f3"), ("eta2g", "eta2g", "f3")],
                                   [{"source": rt("Measurements"), "ss": e["ss"], "df": e["df1"], "ms": e["ms"], "eta2p": e["eta2p"],
                                     "eta2g": e["eta2g"]},
                                    {"source": rt("Cases"), **raw["subjects"]}, {"source": rt("Error"), **raw["residual"]}]))
        if raw.get("mauchly"):
            res["tables"].append(table("mauchly", rt("Mauchly's test of sphericity"),
                                       [("w", "W", "f3"), ("chi2", "chi2", "f2"), ("df", "df", "int"), ("p", "p", "p")],
                                       [raw["mauchly"]]))
        pairs = [{"pair": f"{names[r['m2'] - 1]} - {names[r['m1'] - 1]}", **r} for r in raw["pairs"]]
        res["tables"].append(table("pairs", rt("Paired comparisons"),
                                   [("pair", rt("Comparison"), "text"), ("diff", rt("M diff."), "f2"), ("ci_low", low, "f2"),
                                    ("ci_high", high, "f2"), ("t", "t", "f2"), ("df", "df", "int"), ("p", "p", "p"),
                                    ("p_adj", rt("p (Holm)"), "p"), ("dz", "d_z", "f2")], pairs,
                                   [rt("Paired t-tests. The intervals are not adjusted for the number of comparisons.")]))
        stat = rt("{test}, partial eta2 = {eta} ({effect})", test=_f_text(e["f"], e["gg_df1"], e["gg_df2"], e["gg_p"]),
                  eta=words.r2(e["eta2p"]), effect=words.effect(es_label(e["eta2p"])))
        ms = _list(names)
        say = res["interpretation"]
        if e["gg_p"] < 0.05:
            say.append(rt("The measurements ({measurements}) differ significantly, {stats}.", measurements=ms, stats=stat))
            parts = []
            for r in raw["pairs"]:
                if r["p_adj"] is not None and r["p_adj"] < 0.05:
                    hi, lo = (r["m2"], r["m1"]) if r["diff"] > 0 else (r["m1"], r["m2"])
                    parts.append(rt("{higher} (M = {mean1}) higher than {lower} (M = {mean2}), {p}", higher=names[hi - 1],
                                    mean1=f2(raw["measures"][hi - 1]["mean"]), lower=names[lo - 1],
                                    mean2=f2(raw["measures"][lo - 1]["mean"]), p=p_text(r["p_adj"])))
            say.append(rt("Paired comparisons (Holm)") + ": " + ("; ".join(parts) if parts else
                       rt("no pair of measurements differs significantly on its own")) + ".")
        else:
            say.append(rt("The measurements ({measurements}) do not differ significantly, {stats}.", measurements=ms, stats=stat))
        res["methods"] = rt("The repeated measurements were compared with a repeated-measures analysis of variance with the "
                            "Greenhouse-Geisser correction, followed by paired t-tests with Holm's correction. Effect sizes are "
                            "partial and generalized eta squared and d_z; sphericity was examined with Mauchly's test.")
        return res

    def script_body(self, language, spec):
        names = spec["roles"]["measures"]
        level = float(self.options(spec)["ci_level"])
        if language == "r":
            return f"""m <- as.matrix(na.omit(data[, {_rvec(names)}]))
fit <- lm(m ~ 1)
print(mauchly.test(fit, X = ~1))   # its p can differ from Xmetrica in the 4th digit (see Help > Analyses and engines)
tab <- anova(fit, X = ~1, test = "Spherical"); print(tab, digits = 10)
n <- nrow(m); k <- ncol(m)
ss <- n * sum((colMeans(m) - mean(m))^2); cases <- k * sum((rowMeans(m) - mean(m))^2)
sse <- sum((m - mean(m))^2) - ss - cases
results <- data.frame(f = tab[1, "F"], df1 = tab[1, "num Df"], df2 = tab[1, "den Df"], p = tab[1, "Pr(>F)"],
                      p_gg = tab[1, "G-G Pr"], p_hf = tab[1, "H-F Pr"], eta2p = ss / (ss + sse), eta2g = ss / (ss + cases + sse))
print(results, digits = 6, row.names = FALSE)
pairs <- NULL
for (i in 1:(k - 1)) for (j in (i + 1):k) {{
  t <- t.test(m[, j], m[, i], paired = TRUE, conf.level = {level}); d <- m[, j] - m[, i]
  pairs <- rbind(pairs, data.frame(comparison = paste(colnames(m)[j], colnames(m)[i], sep = " - "), diff = mean(d),
                                   t = unname(t$statistic), p = t$p.value, ci_low = t$conf.int[1], ci_high = t$conf.int[2],
                                   dz = mean(d) / sd(d)))
}}
pairs$p_holm <- p.adjust(pairs$p, "holm")
print(pairs, digits = 6, row.names = FALSE)
"""
        return f"""m = data[{names!r}].apply(pd.to_numeric, errors="coerce").dropna()
d = m.to_numpy(float)
n, k = d.shape
ss = n * ((d.mean(0) - d.mean()) ** 2).sum()
cases = k * ((d.mean(1) - d.mean()) ** 2).sum()
sse = ((d - d.mean()) ** 2).sum() - ss - cases
df1, df2 = k - 1, (k - 1) * (n - 1)
f = (ss / df1) / (sse / df2)
S = np.cov(d.T)
S = S - S.mean(0) - S.mean(1)[:, None] + S.mean()              # double-centred covariance matrix
gg = min(1, np.trace(S) ** 2 / (df1 * (S ** 2).sum()))          # Greenhouse-Geisser epsilon
den = df1 * (n - 1 - df1 * gg)
hf = max(gg, min(1, (n * df1 * gg - 2) / den) if den > 0 else 1)  # Huynh-Feldt epsilon
results = pd.DataFrame([{{"f": f, "df1": df1, "df2": df2, "p": stats.f.sf(f, df1, df2), "gg": gg,
                         "p_gg": stats.f.sf(f, gg * df1, gg * df2), "hf": hf, "p_hf": stats.f.sf(f, hf * df1, hf * df2),
                         "eta2p": ss / (ss + sse), "eta2g": ss / (ss + cases + sse)}}])
rows = []
for i in range(k):
    for j in range(i + 1, k):
        t = stats.ttest_rel(d[:, j], d[:, i])
        x, ci = d[:, j] - d[:, i], t.confidence_interval({level})
        rows.append({{"comparison": f"{{m.columns[j]}} - {{m.columns[i]}}", "diff": x.mean(), "t": t.statistic, "p": t.pvalue,
                     "ci_low": ci.low, "ci_high": ci.high, "dz": x.mean() / x.std(ddof=1)}})
pairs = pd.DataFrame(rows).sort_values("p")
pairs["p_holm"] = np.minimum(1, np.maximum.accumulate(pairs["p"] * np.arange(len(pairs), 0, -1)))
with pd.option_context("display.max_columns", None, "display.width", 200):
    print(results.to_string(index=False))
    print(pairs.sort_index().to_string(index=False))
"""
