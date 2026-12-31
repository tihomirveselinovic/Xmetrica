"""Binary logistic regression with blocks of predictors, dummy variables, odds ratios with Wald
intervals, likelihood-ratio tests of the model and of each block, pseudo R squared, the
Hosmer-Lemeshow test and a classification table. Complete or quasi-complete separation is
detected; then no coefficients are reported.

  log(p / (1 - p)) = b0 + b1 x1 + ...; maximum likelihood (iteratively reweighted least squares).
  Model chi2 = null deviance - deviance (df = number of predictor columns); block chi2 = change.
  Cox & Snell R2 = 1 - exp((D - D0) / N); Nagelkerke R2 = Cox & Snell / (1 - exp(-D0 / N));
  McFadden R2 = 1 - D / D0.  OR = exp(B), interval exp(B -/+ z SE) (Wald).
  Hosmer-Lemeshow: 10 groups cut at the deciles of the fitted probabilities, df = groups - 2.
  Separation: the fit does not converge or fitted probabilities come within 1e-8 of 0 or 1.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import numpy as np

from ..i18n import rnt, rt, tr
from ..results import new_result, table
from . import words
from .base import Check, Meta, Role, SpecError
from .regression import MAX_LEVELS, LinearRegression
from .ttests import _list, _r_val, _rs, _rvec, _same, _short
from .words import f1, f2, p_text, r2


class LogisticRegression(LinearRegression):
    def __init__(self):
        super().__init__()
        self.id, self.title, self.version, self.since = "regression_logistic", "Logistic regression", 1, "0.6"
        self.roles = [Role("outcome", "Outcome (two categories)", ("nominal", "ordinal", "scale"), 1, 1,
                           "What is predicted: e.g. passed / failed"),
                      Role("predictors", "Predictors", ("scale", "ordinal", "nominal"), 1, None,
                           "Variables that explain the outcome; categories become dummy variables")]
        self.defaults = {"blocks": None, "reference": {}, "event": None, "cutoff": 0.5, "ci_level": 0.95}
        self.tolerances = {"b": 1e-7, "se": 1e-7, "z": 1e-7, "p": 1e-7, "or": 1e-7, "or_ci_low": 1e-7,
                           "or_ci_high": 1e-7, "deviance": 1e-9, "chi2": 1e-7, "chi2_change": 1e-7, "p_change": 1e-7,
                           "cox_snell_r2": 1e-8, "nagelkerke_r2": 1e-8, "mcfadden_r2": 1e-8}
        self.meta = Meta(
            purpose="Explains an outcome with two categories (e.g. passed / failed) with one or more predictors, "
                    "entered at once or in blocks; gives the odds ratio of each predictor.",
            hypotheses=["Model: H0: the predictors together do not change the odds of the event.",
                        "Block: H0: the block adds nothing to the earlier blocks.",
                        "Coefficient: H0: B = 0 (OR = 1), holding the other predictors constant."],
            assumptions=["Independent observations (design, not checked).",
                         "A linear relationship between numeric predictors and the log odds (not checked).",
                         "No strong multicollinearity; no complete separation (detected: then no coefficients "
                         "are reported).",
                         "Enough events: about 10 or more cases in the smaller outcome category per predictor."],
            statistics=["B, SE, Wald z, p, odds ratio with confidence interval",
                        "likelihood-ratio chi-square of the model and of each block",
                        "-2 log likelihood, Cox & Snell, Nagelkerke and McFadden R2",
                        "Hosmer-Lemeshow test, classification table (cutoff 0.5)"],
            effect_size="Odds ratios (OR) for predictors; pseudo R2 for the model.",
            intervals="Wald intervals for the odds ratios, 95% by default (option ci_level).",
            missing="Listwise over the outcome and all predictors of all blocks.",
            interpretation=["OR > 1: higher odds of the event; OR < 1: lower odds (holding the other predictors "
                            "constant). For a dummy variable: compared with the reference category.",
                            "Significant when p < .05. A non-significant Hosmer-Lemeshow test means no evidence of "
                            "poor fit."],
            validation=["the Challenger O-ring data (Dalal, Fowlkes & Hoadley, 1989): published coefficients",
                        "the maximum likelihood equations solved with 40 digits (mpmath)",
                        "R (base R, glm.fit) = Python (statsmodels) on edge cases (blocks, dummies, text outcome, "
                        "missing values, separation)",
                        "Hosmer-Lemeshow and the classification table recomputed from their definitions",
                        "scripts using R's glm and statsmodels' formula interface reproduce the numbers"],
            references=["Hosmer, D. W., Lemeshow, S., & Sturdivant, R. X. (2013). Applied logistic regression "
                        "(3rd ed.).",
                        "Nagelkerke, N. J. D. (1991). Biometrika, 78, 691-692.",
                        "Dalal, S. R., Fowlkes, E. B., & Hoadley, B. (1989). Journal of the American Statistical "
                        "Association, 84, 945-957.",
                        "Albert, A., & Anderson, J. A. (1984). Biometrika, 71, 1-10."])

    # ---- outcome
    def outcome_levels(self, spec, ds) -> tuple[list, object]:
        """The two valid categories of the outcome and the event category (coded 1)."""
        y = spec["roles"]["outcome"][0]
        _codes, valid, _missing = ds.categories(y)
        if len(valid) != 2:
            raise SpecError(tr("The outcome '{name}' must have exactly two categories (it has {n}).", name=y, n=len(valid)))
        ev = self.options(spec).get("event")
        if ev is None:
            return valid, valid[1]
        match = [v for v in valid if _same(ev, v)]
        if not match:
            raise SpecError(tr("The event category {category} does not occur in {variable}.", category=repr(ev), variable=y))
        return valid, match[0]

    def validate(self, spec, ds):
        errors = super(LinearRegression, self).validate(spec, ds)
        if errors:
            return errors
        y = spec["roles"]["outcome"][0]
        try:
            self.outcome_levels(spec, ds)
        except SpecError as e:
            errors.append(str(e))
        if not 0 < float(self.options(spec).get("cutoff", 0.5)) < 1:
            errors.append(tr("The classification cutoff must be between 0 and 1."))
        errors += [e for e in self._predictor_errors(spec, ds) if e not in errors]
        if y in spec["roles"]["predictors"]:
            errors.append(tr("The outcome cannot also be a predictor."))
        return errors

    def _predictor_errors(self, spec, ds):
        errors = []
        o = self.options(spec)
        preds = spec["roles"]["predictors"]
        if len(set(preds)) != len(preds):
            errors.append(tr("Each predictor can be chosen once."))
        blocks = self.blocks(spec)
        if any(not b for b in blocks):
            errors.append(tr("A block has no predictors."))
        if sorted(n for b in blocks for n in b) != sorted(preds):
            errors.append(tr("The blocks must contain each predictor exactly once."))
        if not (0.5 < float(o.get("ci_level", 0.95)) < 1):
            errors.append(tr("Confidence level must be between 0.5 and 1 (e.g. 0.95)."))
        for name in set(o.get("reference") or {}) - set(preds):
            errors.append(tr("A reference category is given for '{name}', which is not a predictor.", name=name))
        for name in preds:
            if name in ds and self.is_categorical(ds, name):
                try:
                    valid, _ref = self.levels(spec, ds, name)
                except SpecError as e:
                    errors.append(str(e))
                    continue
                if len(valid) < 2:
                    errors.append(tr("'{name}' has fewer than two categories.", name=name))
                elif len(valid) > MAX_LEVELS:
                    errors.append(self.too_many_levels(ds, name, len(valid)))
        return errors

    def frame(self, spec, ds):
        f = super().frame(spec, ds)
        y = spec["roles"]["outcome"][0]
        valid, event = self.outcome_levels(spec, ds)
        codes, _v, _m = ds.categories(y)
        k = next(i for i, v in enumerate(valid, 1) if _same(v, event))
        out = (codes == k).astype(float)
        out[codes.isna() | (codes > len(valid))] = float("nan")
        f["__y"] = out.to_numpy()
        return f

    def _labels(self, spec, ds):
        y = spec["roles"]["outcome"][0]
        valid, event = self.outcome_levels(spec, ds)
        other = next(v for v in valid if not _same(v, event))
        lab = lambda v: ds.value_label(y, v) or _short(v)  # noqa: E731
        return lab(event), lab(other)

    # ---- separation: which predictor?
    def separating(self, spec, ds) -> list[str]:
        """Predictor columns that separate the outcome on their own (all events on one side)."""
        f = self.frame(spec, ds)
        terms = self.terms(spec, ds)
        cols = ["__y"] + [t["col"] for t in terms]
        d = f[cols].dropna()
        y = d["__y"].to_numpy()
        out = []
        for t in terms:
            x = d[t["col"]].to_numpy()
            if t["level"] is not None:                    # dummy: a category with only one outcome
                for val in (0.0, 1.0):
                    m = x == val
                    if m.any() and len(np.unique(y[m])) == 1:
                        out.append(t["label"])
                        break
            else:
                x0, x1 = x[y == 0], x[y == 1]
                if len(x0) and len(x1) and (x0.max() <= x1.min() or x1.max() <= x0.min()):
                    out.append(t["label"])
        return out

    # ---- checks
    def assumptions(self, spec, ds, raw=None):
        if raw is None:
            return [Check(rt("Assumptions"), "info", words.later())]
        ev, other = self._labels(spec, ds)
        n, events = raw["n"], raw["events"]
        k = raw["blocks"][-1]["k"]
        smaller = min(events, n - events)
        checks = [Check(rt("Independent observations"), "info",
                        rt("Each case should be a different person or unit (this follows from the design)."))]
        if raw.get("excluded"):
            checks.append(Check(rt("Missing values"), "info", rnt(
                "{n} case with a missing value is left out; {rest} cases are analysed.",
                "{n} cases with a missing value are left out; {rest} cases are analysed.", raw["excluded"], rest=n)))
        checks.append(Check(rt("Events per predictor"), "warn" if smaller < 10 * k else "ok",
                            rnt("{events} cases with '{event}' and {rest} with '{other}' for {n} predictor column",
                                "{events} cases with '{event}' and {rest} with '{other}' for {n} predictor columns", k,
                                events=events, event=ev, rest=n - events, other=other)
                            + (": " + rt("fewer than 10 cases of the smaller category per predictor; the estimates may be "
                                         "biased and unstable.") if smaller < 10 * k else ".")))
        checks += self.many_levels_checks(spec, ds, n)
        if raw["blocks"][-1]["separation"]:
            culprits = self.separating(spec, ds)
            checks.append(Check(rt("Separation"), "warn", (
                rt("The outcome is perfectly (or almost perfectly) predicted by {predictors}.", predictors=_list(culprits))
                if culprits else
                rt("The outcome is perfectly (or almost perfectly) predicted by a combination of predictors.")) + " "
                + rt("The coefficients would be infinite, so they are not reported. Leave the predictor out, merge rare "
                     "categories, or collect more data.")))
        else:
            checks.append(Check(rt("Separation"), "ok", rt("No complete or quasi-complete separation.")))
            hl = raw.get("hosmer_lemeshow") or {}
            if hl.get("p") is not None:
                bad = hl["p"] < 0.05
                checks.append(Check(rt("Goodness of fit"), "warn" if bad else "ok",
                                    words.series([f"Hosmer-Lemeshow chi2({hl['df']}) = {f2(hl['chi2'])}", p_text(hl["p"])])
                                    + ". " + (rt("The predicted probabilities do not fit the observed outcomes well.")
                                              if bad else rt("No evidence of poor fit."))))
        checks.append(Check(rt("Linearity of the log odds"), "info",
                            rt("Numeric predictors are assumed to change the log odds linearly (not checked).")))
        return checks + self.rating_checks(spec, ds)

    # ---- result
    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        lvl = words.percent(o["ci_level"])
        low, high = words.ci(o["ci_level"])
        terms = self.terms(spec, ds)
        labels = {t["col"]: t["label"] for t in terms}
        labels["(Intercept)"] = rt("(Constant)")
        yname = self._name(spec["roles"]["outcome"][0], ds)
        ev, other = self._labels(spec, ds)
        blocks = self.blocks(spec)
        many = len(blocks) > 1
        res = new_result(self.id, rt(self.title), engine, raw)
        if raw["blocks"][-1]["separation"]:
            culprits = self.separating(spec, ds)
            bi = len(raw["blocks"])
            res["warnings"].append(
                (rt("Complete or quasi-complete separation in model {n}:", n=bi) if many else
                 rt("Complete or quasi-complete separation:")) + " "
                + (rt("'{event}' is perfectly (or almost perfectly) predicted by {predictors}.", event=ev,
                      predictors=_list(culprits)) if culprits else
                   rt("'{event}' is perfectly (or almost perfectly) predicted by a combination of predictors.", event=ev)) + " "
                + rt("The coefficients would be infinite and their tests meaningless, so they are not reported. Leave that "
                     "predictor out, merge rare categories, or collect more data."))
        summ, coef = [], []
        for bi, b in enumerate(raw["blocks"], 1):
            if b["separation"]:
                continue
            summ.append({"model": str(bi), **b})
            for j, c in enumerate(b["coefficients"]):
                coef.append({**c, "model": str(bi) if j == 0 else "", "term": labels.get(c["term"], c["term"])})
        scols = [("model", rt("Model"), "text"), ("deviance", "-2LL", "f2"), ("chi2", rt("Model chi2"), "f2"),
                 ("df", "df", "int"), ("p", "p", "p")]
        if many:
            scols += [("chi2_change", rt("Block chi2"), "f2"), ("df_change", "df", "int"), ("p_change", "p", "p")]
        scols += [("cox_snell_r2", "Cox & Snell R2", "f3"), ("nagelkerke_r2", "Nagelkerke R2", "f3"),
                  ("mcfadden_r2", "McFadden R2", "f3")]
        notes = [rt("Outcome: {outcome}; event = '{event}' (coded 1), compared with '{other}'. N = {n}, {events} events",
                    outcome=yname, event=ev, other=other, n=raw["n"], events=raw["events"])
                 + ("; " + rnt("{n} case with missing values left out", "{n} cases with missing values left out",
                               raw["excluded"]) + "." if raw.get("excluded") else ".")]
        if many:
            notes += [(rt("Model {n}: {predictors} added", n=i, predictors=_list([self._name(n, ds) for n in blk])) if i > 1 else
                  rt("Model {n}: {predictors}", n=i, predictors=_list([self._name(n, ds) for n in blk])))
                      for i, blk in enumerate(blocks, 1)]
        notes.append(rt("Null model: -2LL = {value}. Chi-square tests are likelihood-ratio tests.",
                        value=f2(raw["null_deviance"])))
        res["tables"].append(table("summary", rt("Model summary: {outcome}", outcome=yname), scols, summ, notes))
        res["tables"].append(table(
            "coefficients", rt("Coefficients"),
            [("model", rt("Model"), "text"), ("term", rt("Predictor"), "text"), ("b", "B", "f3"), ("se", "SE", "f3"),
             ("z", "Wald z", "f2"), ("p", "p", "p"), ("or", "OR", "f2"), ("or_ci_low", low, "f2"),
             ("or_ci_high", high, "f2")], coef,
            [rt("OR = odds ratio of '{event}'. Wald confidence intervals. Dummy variables compare a category with the "
                "reference category.", event=ev)]))
        hl = raw.get("hosmer_lemeshow")
        if hl:
            res["tables"].append(table("hosmer_lemeshow", rt("Hosmer-Lemeshow test"),
                                       [("chi2", "chi2", "f2"), ("df", "df", "int"), ("p", "p", "p"),
                                        ("groups", rt("Groups"), "int")], [hl],
                                       [rt("Groups cut at the deciles of the predicted probabilities.")]))
        cl = raw.get("classification")
        if cl:
            n0 = cl["obs0_pred0"] + cl["obs0_pred1"]
            n1 = cl["obs1_pred0"] + cl["obs1_pred1"]
            rows = [{"obs": other, "p0": cl["obs0_pred0"], "p1": cl["obs0_pred1"],
                     "pct": 100 * cl["obs0_pred0"] / n0 if n0 else None},
                    {"obs": ev, "p0": cl["obs1_pred0"], "p1": cl["obs1_pred1"],
                     "pct": 100 * cl["obs1_pred1"] / n1 if n1 else None},
                    {"obs": rt("Overall"), "pct": 100 * (cl["obs0_pred0"] + cl["obs1_pred1"]) / (n0 + n1)}]
            res["tables"].append(table("classification", rt("Classification table"),
                                       [("obs", rt("Observed"), "text"), ("p0", rt("Predicted {category}", category=other), "int"),
                                        ("p1", rt("Predicted {category}", category=ev), "int"), ("pct", rt("% correct"), "f1")], rows,
                                       [rt("Predicted '{event}' when its probability is at least {cutoff}. Always predicting the "
                                           "larger category would give {percent}% correct.", event=ev,
                                           cutoff=words.plain(cl["cutoff"]), percent=f1(100 * max(n0, n1) / (n0 + n1)))]))
        # plain words
        good = [b for b in raw["blocks"] if not b["separation"]]
        if good:
            last = good[-1]
            say = {"outcome": yname, "event": ev, "other": other, "stats": words.series(
                [f"chi2({last['df']}) = {f2(last['chi2'])}", p_text(last["p"]), f"Nagelkerke R2 = {r2(last['nagelkerke_r2'])}"])}
            res["interpretation"].append(
                rt("The model predicts {outcome} ('{event}' vs '{other}') significantly better than chance: {stats}.", **say)
                if last["p"] < 0.05 else
                rt("The model predicts {outcome} ('{event}' vs '{other}') not significantly better than chance: {stats}.",
                   **say))
            if many:
                for bi, b in enumerate(good[1:], 2):
                    names = _list([self._name(n, ds) for n in blocks[bi - 1]])
                    say = {"n": bi, "predictors": names, "stats": words.series(
                        [f"chi2({b['df_change']}) = {f2(b['chi2_change'])}", p_text(b["p_change"])])}
                    res["interpretation"].append(
                        rt("Block {n} ({predictors}) adds significantly: {stats}.", **say) if b["p_change"] < 0.05 else
                        rt("Block {n} ({predictors}) does not add significantly: {stats}.", **say))
            sig, ns = [], []
            for c in last["coefficients"][1:]:
                lab = labels.get(c["term"], c["term"])
                if c["p"] < 0.05:
                    t = next(t for t in terms if t["col"] == c["term"])
                    say = {"predictor": lab, "event": ev, "times": f2(c["or"]), "percent": f"{100 * (1 - c['or']):.0f}",
                           "stats": words.series([f"OR = {f2(c['or'])}", rt("{level}% CI [{low}, {high}]", level=lvl,
                                                                         low=f2(c["or_ci_low"]), high=f2(c["or_ci_high"])),
                                                  p_text(c["p"])])}
                    if t["level"] is None:
                        sig.append(rt("{predictor}: each unit more goes with {times} times the odds of '{event}' ({stats})",
                                      **say) if c["or"] >= 1 else
                                   rt("{predictor}: each unit more goes with {percent}% lower odds of '{event}' ({stats})",
                                      **say))
                    else:
                        sig.append(rt("{predictor}: this category goes with {times} times the odds of '{event}' ({stats})",
                                      **say) if c["or"] >= 1 else
                                   rt("{predictor}: this category goes with {percent}% lower odds of '{event}' ({stats})",
                                      **say))
                else:
                    ns.append(lab)
            if sig:
                res["interpretation"].append((
                    rt("Holding the other predictors constant") + " - " if len(spec["roles"]["predictors"]) > 1 else "")
                    + "; ".join(sig) + ".")
            if ns:
                res["interpretation"].append(rt("Not significant: {predictors}.", predictors=_list(ns)))
            if cl:
                tot = sum(cl[k] for k in ("obs0_pred0", "obs0_pred1", "obs1_pred0", "obs1_pred1"))
                res["interpretation"].append(rt("{percent}% of the cases are classified correctly.",
                                                percent=f1(100 * (cl["obs0_pred0"] + cl["obs1_pred1"]) / tot)))
        preds = [self._name(n, ds) for n in spec["roles"]["predictors"]]
        say = {"outcome": yname, "event": ev, "other": other, "predictors": _list(preds)}
        res["methods"] = (
            rt("{outcome} ('{event}' vs '{other}') was predicted from {predictors} with binary logistic regression (maximum "
               "likelihood), entering the predictors in {n} blocks.", n=len(blocks), **say) if many else
            rt("{outcome} ('{event}' vs '{other}') was predicted from {predictors} with binary logistic regression (maximum "
               "likelihood).", **say)) + " " + (
            rt("Categorical predictors were dummy coded.") + " " if any(t["level"] is not None for t in terms) else "") + rt(
            "Odds ratios are reported with Wald {level}% confidence intervals; model "
            "fit was assessed with likelihood-ratio tests, Nagelkerke's R2 and the Hosmer-Lemeshow test.", level=lvl)
        return res

    # ---- scripts
    def script_body(self, language, spec, ds=None):
        o = self.options(spec)
        y = spec["roles"]["outcome"][0]
        blocks = self.blocks(spec)
        level = float(o["ci_level"])
        refs = self._script_refs(spec, ds)
        _valid, event = self.outcome_levels(spec, ds)
        numeric_event = isinstance(event, (int, float)) and not isinstance(event, bool)
        if numeric_event:
            event = float(event)
            event = int(event) if event.is_integer() else event
        allv = [y] + [n for b in blocks for n in b]
        if language == "r":
            cats = "list(" + ", ".join(f"{_rs(n)} = {_r_val(r)}" for n, r in refs.items()) + ")"
            lines = [f"d <- data[, {_rvec(allv)}]",
                     (f"d[[{_rs(y)}]] <- as.numeric(as.numeric(d[[{_rs(y)}]]) == {event!r})   # event = 1"
                      if numeric_event else
                      f"d[[{_rs(y)}]] <- ifelse(is.na(d[[{_rs(y)}]]), NA, as.numeric(as.character(d[[{_rs(y)}]]) == "
                      f"{_r_val(event)}))   # event = 1"),
                     f"cats <- {cats}   # categorical predictors and their reference categories",
                     "for (v in names(cats)) d[[v]] <- relevel(factor(d[[v]]), ref = as.character(cats[[v]]))",
                     "d <- d[complete.cases(d), ]   # the same cases for all blocks",
                     "models <- list()"]
            cum = []
            for i, b in enumerate(blocks, 1):
                cum += b
                rhs = " + ".join(f"`{n}`" for n in cum)
                lines.append(f"models[[{i}]] <- glm(`{y}` ~ {rhs}, family = binomial, data = d,\n"
                             "                   control = glm.control(epsilon = 1e-12, maxit = 100))   # converge fully")
            lines.append("for (m in models) print(summary(m))")
            if len(blocks) > 1:
                lines.append('print(do.call(anova, c(models, test = "Chisq")))   # likelihood-ratio tests of the blocks')
            lines.append(f"""final <- models[[length(models)]]
z <- qnorm(0.5 + {level} / 2)
co <- summary(final)$coefficients
n <- nrow(d); d0 <- final$null.deviance; d1 <- deviance(final)
results <- data.frame(term = rownames(co), b = co[, 1], se = co[, 2], p = co[, 4], or = exp(co[, 1]),
                      or_ci_low = exp(co[, 1] - z * co[, 2]), or_ci_high = exp(co[, 1] + z * co[, 2]),
                      chi2 = d0 - d1, nagelkerke_r2 = (1 - exp((d1 - d0) / n)) / (1 - exp(-d0 / n)))
print(results, digits = 6, row.names = FALSE)""")
            return "\n".join(lines) + "\n"
        cum, models = [], []
        for b in blocks:
            cum += b
            models.append(" + ".join((f"C(Q({n!r}), Treatment(reference={refs[n]!r}))" if n in refs else f"Q({n!r})")
                                     for n in cum))
        return f"""import statsmodels.api as sm
import statsmodels.formula.api as smf
allv = {allv!r}
d = data[allv].copy()
{f"d[{y!r}] = (pd.to_numeric(d[{y!r}], errors='coerce') == {event!r}).astype(float).where(d[{y!r}].notna())"
 if numeric_event else f"d[{y!r}] = (d[{y!r}].astype(str) == {event!r}).astype(float).where(d[{y!r}].notna())"}   # event = 1
cats = {refs!r}   # categorical predictors and their reference categories
for v in allv[1:]:
    if v not in cats:
        d[v] = pd.to_numeric(d[v], errors="coerce")
d = d.dropna()   # the same cases for all blocks
formulas = {[f"Q({y!r}) ~ " + m for m in models]!r}
models = [smf.glm(f, data=d, family=sm.families.Binomial()).fit(tol=1e-12, maxiter=100) for f in formulas]
for i, m in enumerate(models, 1):
    print(f"Model {{i}}"); print(m.summary())
for i in range(1, len(models)):
    ch = models[i - 1].deviance - models[i].deviance
    df = models[i].df_model - models[i - 1].df_model
    print(f"Block {{i + 1}}: chi2 = {{ch:.3f}}, df = {{df:.0f}}, p = {{stats.chi2.sf(ch, df):.4g}}")
final = models[-1]
z = stats.norm.ppf(0.5 + {level!r} / 2)
n, d0, d1 = len(d), final.null_deviance, final.deviance
results = pd.DataFrame({{"term": final.params.index, "b": final.params.values, "se": final.bse.values,
                         "p": final.pvalues.values, "or": np.exp(final.params.values),
                         "or_ci_low": np.exp(final.params.values - z * final.bse.values),
                         "or_ci_high": np.exp(final.params.values + z * final.bse.values),
                         "chi2": d0 - d1, "nagelkerke_r2": (1 - np.exp((d1 - d0) / n)) / (1 - np.exp(-d0 / n))}})
with pd.option_context("display.max_columns", None, "display.width", 200):
    print(results.to_string(index=False))
"""

