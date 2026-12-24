"""Linear regression (ordinary least squares) with one or more blocks of predictors (hierarchical
regression), dummy coding of categorical predictors, standardized coefficients, VIF, optional
HC3 robust standard errors and diagnostics of the final model.

  Each block adds predictors to those of the earlier blocks. For every model:
  R^2 = 1 - SSE / SST, adjusted R^2 = 1 - (1 - R^2)(N - 1)/(N - k - 1), F = (R^2/k) / ((1 - R^2)/(N - k - 1));
  change from the previous model: F = (dR^2 / dk) / ((1 - R^2)/(N - k - 1)).
  beta = B sd(x) / sd(y); VIF = 1 / (1 - R^2 of the predictor on the other predictors).
  HC3 (MacKinnon & White, 1985): (X'X)^-1 X' diag(e_i^2 / (1 - h_i)^2) X (X'X)^-1.
  Breusch-Pagan in Koenker's studentized form: N R^2 of e^2 regressed on the predictors, chi-square(k).
  Cook's distance = r_i^2 h_i / ((k + 1)(1 - h_i)), r_i = internally studentized residual.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import pandas as pd

from ..results import fmt_value, new_result, table
from .base import AnalysisDef, Check, Meta, Role, SpecError
from .ttests import _list, _plain, _r_val, _rs, _rvec, _same, _short, p_text

MAX_LEVELS = 30       # more categories than this are refused as a predictor
WARN_LEVELS = 20      # more than this: a warning in step 4


class LinearRegression(AnalysisDef):
    needs_engine_for_checks = True
    script_needs_data = True

    def __init__(self):
        super().__init__(
            id="regression_linear", title="Linear regression", question="predict", version=1, since="0.4",
            roles=[Role("outcome", "Outcome (dependent variable)", ("scale",), 1, 1, "What is predicted"),
                   Role("predictors", "Predictors", ("scale", "ordinal", "nominal"), 1, None,
                        "Variables that explain the outcome; categories become dummy variables")],
            defaults={"blocks": None, "reference": {}, "robust": False, "ci_level": 0.95},
            tolerances={"vif": 1e-9, "shapiro_p": 1e-6, "shapiro_w": 1e-9},
            meta=Meta(
                purpose="Explains a numeric outcome with one or more predictors, entered at once or in blocks "
                        "(hierarchical regression: what does a block add to the earlier ones?).",
                hypotheses=["Model: H0: the predictors together explain nothing (R^2 = 0).",
                            "Block: H0: the block adds nothing to the earlier blocks (change in R^2 = 0).",
                            "Coefficient: H0: B = 0, holding the other predictors constant."],
                assumptions=["Independent observations (design; Durbin-Watson shown when the order of cases "
                             "matters).",
                             "A linear relationship (residual plot).",
                             "Residuals with constant variance; Breusch-Pagan test. If it is violated, HC3 robust "
                             "standard errors (option robust) give valid tests.",
                             "Approximately normal residuals; Shapiro-Wilk test (less important with large samples).",
                             "No strong multicollinearity (VIF); no single case that dominates (Cook's distance)."],
                statistics=["R, R^2, adjusted R^2, standard error of the estimate, F of each model",
                            "change in R^2 and its F test for each block",
                            "B, SE, beta, t, p, confidence interval and VIF of each coefficient",
                            "optional: HC3 robust standard errors, t, p and intervals",
                            "diagnostics: Shapiro-Wilk of the residuals, Breusch-Pagan, Durbin-Watson, Cook's "
                            "distance, standardized residuals, leverage"],
                effect_size="R^2 and adjusted R^2 for the model, change in R^2 for blocks, standardized "
                            "coefficients (beta) for predictors.",
                intervals="Confidence level 95% by default (option ci_level).",
                missing="Listwise: only cases with the outcome and all predictors of all blocks, so that the "
                        "blocks are compared on the same cases.",
                interpretation=["Significant when p < .05 (with the HC3 p-values when robust is chosen).",
                                "A dummy coefficient is the difference from the reference category, holding the "
                                "other predictors constant.",
                                "beta is the change in standard deviations of the outcome for one standard "
                                "deviation of the predictor (for dummies, of the 0/1 variable)."],
                validation=["Longley's (1967) data against the certified NIST StRD values (at least 8 digits)",
                            "Dobson's (1983) plant growth data with dummy variables: the published ANOVA and mean "
                            "differences",
                            "exact rational arithmetic for B, R^2 and F",
                            "R (base R, lm.fit) = Python (statsmodels) on edge cases (dummies, blocks, missing "
                            "values, HC3)",
                            "scripts using R's lm / anova and statsmodels' formula interface reproduce the numbers"],
                references=["Cohen, J., Cohen, P., West, S. G., & Aiken, L. S. (2003). Applied multiple "
                            "regression/correlation analysis for the behavioral sciences (3rd ed.).",
                            "MacKinnon, J. G., & White, H. (1985). Journal of Econometrics, 29, 305-325.",
                            "Long, J. S., & Ervin, L. H. (2000). The American Statistician, 54, 217-224.",
                            "Koenker, R. (1981). Journal of Econometrics, 17, 107-112.",
                            "Cook, R. D. (1977). Technometrics, 19, 15-18."]))

    # ---- design
    def blocks(self, spec) -> list[list[str]]:
        o = self.options(spec)
        preds = spec.get("roles", {}).get("predictors", [])
        return [list(b) for b in o["blocks"]] if o.get("blocks") else [list(preds)]

    def is_categorical(self, ds, name) -> bool:
        v = ds.variable(name)
        return v.type != "numeric" or v.measure == "nominal"

    def levels(self, spec, ds, name) -> tuple[list, object]:
        """Valid categories of a categorical predictor and the reference category."""
        _codes, valid, _missing = ds.categories(name)
        ref = self.options(spec).get("reference", {}).get(name)
        if ref is None:
            ref = valid[0] if valid else None
        else:
            match = [v for v in valid if _same(ref, v)]
            if not match:
                raise SpecError(f"Reference category {ref!r} does not occur in {name}.")
            ref = match[0]
        return valid, ref

    def terms(self, spec, ds) -> list[dict]:
        """Engine columns: [{col, var, level, label, block}] in block order."""
        out = []
        for bi, block in enumerate(self.blocks(spec), 1):
            for name in block:
                lab = ds.variable(name).label or name
                if self.is_categorical(ds, name):
                    valid, ref = self.levels(spec, ds, name)
                    reflab = ds.value_label(name, ref) or _short(ref)
                    for lv in valid:
                        if _same(lv, ref):
                            continue
                        lvlab = ds.value_label(name, lv) or _short(lv)
                        out.append({"col": f"x{len(out) + 1}", "var": name, "level": _plain(lv), "block": bi,
                                    "label": f"{lab}: {lvlab} (vs {reflab})"})
                else:
                    out.append({"col": f"x{len(out) + 1}", "var": name, "level": None, "block": bi, "label": lab})
        return out

    def validate(self, spec, ds):
        errors = super().validate(spec, ds)
        if errors:
            return errors
        o = self.options(spec)
        y = spec["roles"]["outcome"][0]
        preds = spec["roles"]["predictors"]
        if ds.variable(y).type != "numeric" or ds.variable(y).measure != "scale":
            errors.append(f"The outcome '{y}' must be a numeric (scale) variable; for an outcome with two "
                          "categories use logistic regression.")
        if y in preds:
            errors.append("The outcome cannot also be a predictor.")
        if len(set(preds)) != len(preds):
            errors.append("Each predictor can be chosen once.")
        blocks = self.blocks(spec)
        flat = [n for b in blocks for n in b]
        if any(not b for b in blocks):
            errors.append("A block has no predictors.")
        if sorted(flat) != sorted(preds):
            errors.append("The blocks must contain each predictor exactly once.")
        if not (0.5 < float(o.get("ci_level", 0.95)) < 1):
            errors.append("Confidence level must be between 0.5 and 1 (e.g. 0.95).")
        for name in set(o.get("reference") or {}) - set(preds):
            errors.append(f"A reference category is given for '{name}', which is not a predictor.")
        if errors:
            return errors
        for name in preds:
            if self.is_categorical(ds, name):
                try:
                    valid, _ref = self.levels(spec, ds, name)
                except SpecError as e:
                    errors.append(str(e))
                    continue
                if len(valid) < 2:
                    errors.append(f"'{name}' has fewer than two categories.")
                elif len(valid) > MAX_LEVELS:
                    errors.append(self.too_many_levels(ds, name, len(valid)))
        return errors

    @staticmethod
    def too_many_levels(ds, name, k) -> str:
        return (f"'{name}' has {k} categories, which would make {k - 1} dummy variables (at most {MAX_LEVELS} "
                "categories are allowed). If it identifies the cases (such as an ID), leave it out; if it is a "
                "number, set its measure to scale on the Variables page; otherwise merge categories first.")

    def many_levels_checks(self, spec, ds, n) -> list:
        """A warning for categorical predictors with many categories, or few cases per category."""
        many = []
        for name in spec["roles"]["predictors"]:
            if self.is_categorical(ds, name):
                k = len(self.levels(spec, ds, name)[0])
                if k > WARN_LEVELS or 2 * k > n:
                    many.append(f"{ds.variable(name).label or name} ({k} categories, {k - 1} dummy variables)")
        if not many:
            return []
        return [Check("Many categories", "warn", _list(many) + f" - with {n} cases there are few cases per category, so "
                      "the coefficients are imprecise and the model fits the sample too closely. Consider merging "
                      "categories or leaving the variable out.")]

    def frame(self, spec, ds):
        y = spec["roles"]["outcome"][0]
        f = pd.DataFrame({"__y": ds.numeric_column(y)})
        for t in self.terms(spec, ds):
            if t["level"] is None:
                f[t["col"]] = ds.numeric_column(t["var"])
            else:
                codes, valid, _missing = ds.categories(t["var"])
                k = next(i for i, v in enumerate(valid, 1) if _same(v, t["level"]))
                col = (codes == k).astype(float)
                col[codes.isna() | (codes > len(valid))] = float("nan")
                f[t["col"]] = col
        terms = self.terms(spec, ds)
        nblocks = len(self.blocks(spec))
        f.attrs["engine_roles"] = {"outcome": ["__y"],
                                   "blocks": [[t["col"] for t in terms if t["block"] == b] for b in range(1, nblocks + 1)]}
        return f

    def columns(self, spec):
        return spec["roles"]["outcome"] + spec["roles"]["predictors"]

    def _name(self, n, ds):
        return ds.variable(n).label or n

    # ---- checks (step 4)
    def assumptions(self, spec, ds, raw=None):
        if raw is None:
            return [Check("Assumptions", "info", "Checked when the analysis is prepared.")]
        o = self.options(spec)
        d = raw["diagnostics"]
        n, k = raw["n"], raw["blocks"][-1]["k"]
        checks = [Check("Independent observations", "info",
                        "Each case should be a different person or unit (this follows from the design).")]
        if raw.get("excluded"):
            checks.append(Check("Missing values", "info", f"{raw['excluded']} case(s) with a missing value are left "
                                f"out; {n} cases are analysed."))
        checks.append(Check("Sample size", "warn" if n < 10 * k else "ok",
                            f"{n} cases for {k} predictor(s)" + (" - fewer than 10 per predictor; the estimates are "
                                                                 "imprecise." if n < 10 * k else ".")))
        checks += self.many_levels_checks(spec, ds, n)
        vifs = [(c["term"], c.get("vif")) for c in raw["blocks"][-1]["coefficients"] if c.get("vif") is not None]
        if vifs:
            labels = {t["col"]: t["label"] for t in self.terms(spec, ds)}
            high = [f"{labels.get(t, t)} (VIF = {v:.1f})" for t, v in vifs if v > 5]
            worst = max(v for _, v in vifs)
            checks.append(Check("Multicollinearity", "warn" if worst > 10 else "info" if high else "ok",
                                ("Some predictors overlap strongly: " + _list(high) + ". Their coefficients are "
                                 "unstable; consider leaving one out." if high else
                                 f"No problem (largest VIF = {worst:.2f}).")))
        if d.get("bp_p") is not None:
            het = d["bp_p"] < 0.05
            txt = f"Breusch-Pagan chi2({d['bp_df']}) = {d['bp_lm']:.2f}, {p_text(d['bp_p'])}. "
            if het:
                txt += ("The spread of the residuals is not constant. " +
                        ("HC3 robust standard errors are used for the tests." if o["robust"] else
                         "Consider HC3 robust standard errors (option in step 3), which stay valid."))
            else:
                txt += "The spread of the residuals looks constant."
            checks.append(Check("Constant variance", "warn" if het and not o["robust"] else "ok", txt))
        if d.get("shapiro_p") is not None:
            bad = d["shapiro_p"] < 0.05
            txt = f"Shapiro-Wilk of the residuals W = {d['shapiro_w']:.3f}, {p_text(d['shapiro_p'])}. "
            txt += (("The residuals are not normal" + ("; with this many cases the tests are still reliable."
                                                       if n >= 100 else "; with a small sample the p-values may be "
                                                       "inaccurate.")) if bad else "The residuals look normal.")
            checks.append(Check("Normal residuals", "warn" if bad and n < 100 else "ok", txt))
        if d.get("n_std_resid_large") or d.get("n_cooks_large"):
            checks.append(Check("Unusual cases", "warn" if d.get("n_std_resid_large") else "info",
                                f"{d['n_std_resid_large']} case(s) with a standardized residual beyond 3; "
                                f"{d['n_cooks_large']} with Cook's distance above 4/N (largest {fmt_value(d.get('cooks_max'), 'f3')}). "
                                "Check these cases for errors; a single case should not decide the result."))
        if d.get("n_exact"):
            checks.append(Check("Cases fitted exactly", "warn",
                                f"{d['n_exact']} case(s) are the only ones in their category (or combination), so the "
                                "model fits them exactly: they have no standardized residual or Cook's distance, and the "
                                "coefficient of that category rests on one case. Consider merging the category."))
        if d.get("dw") is not None:
            checks.append(Check("Independent residuals", "warn" if not 1.5 <= d["dw"] <= 2.5 else "info",
                                f"Durbin-Watson = {d['dw']:.2f}. This matters only when the order of the cases "
                                "means something (e.g. time); values near 2 indicate no autocorrelation."))
        checks.append(Check("Linearity", "info", "Look at the plot of residuals against predicted values in the "
                                                 "results; a curve means the relationship is not linear."))
        return checks

    # ---- result
    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        lvl = int(round(float(o["ci_level"]) * 100))
        terms = self.terms(spec, ds)
        labels = {t["col"]: t["label"] for t in terms}
        labels["(Intercept)"] = "(Constant)"
        yname = self._name(spec["roles"]["outcome"][0], ds)
        blocks = self.blocks(spec)
        many = len(blocks) > 1
        res = new_result(self.id, self.title, engine, raw)
        summ, anova, coef, rob = [], [], [], []
        for bi, b in enumerate(raw["blocks"], 1):
            row = {"model": str(bi), "r": b["r2"] ** 0.5, **b}
            summ.append(row)
            anova.append({"model": str(bi), **{k: b[k] for k in ("f", "df1", "df2", "p")}})
            for j, c in enumerate(b["coefficients"]):
                first = {"model": str(bi) if j == 0 else ""}
                coef.append({**c, **first, "term": labels.get(c["term"], c["term"])})
                if o["robust"]:
                    rob.append({**c, **first, "term": labels.get(c["term"], c["term"])})
        scols = [("model", "Model", "text"), ("r", "R", "f3"), ("r2", "R2", "f3"), ("adj_r2", "Adj. R2", "f3"),
                 ("se_estimate", "SE of estimate", "f3")]
        if many:
            scols += [("r2_change", "R2 change", "f3"), ("f_change", "F change", "f2"), ("df1_change", "df1", "int"),
                      ("df2_change", "df2", "int"), ("p_change", "p", "p")]
        notes = [f"Model {i}: " + _list([self._name(n, ds) for n in blk]) + (" added" if i > 1 else "")
                 for i, blk in enumerate(blocks, 1)] if many else []
        notes.append(f"N = {raw['n']}" + (f" ({raw['excluded']} case(s) with missing values left out)."
                                          if raw.get("excluded") else "."))
        res["tables"].append(table("summary", f"Model summary: {yname}", scols, summ, notes))
        res["tables"].append(table("anova", "Test of the model", [("model", "Model", "text"), ("f", "F", "f2"),
                                                                 ("df1", "df1", "int"), ("df2", "df2", "int"),
                                                                 ("p", "p", "p")], anova))
        ccols = [("model", "Model", "text"), ("term", "Predictor", "text"), ("b", "B", "f3"), ("se", "SE", "f3"),
                 ("beta", "beta", "f3"), ("t", "t", "f2"), ("p", "p", "p"), ("ci_low", f"{lvl}% CI lower", "f3"),
                 ("ci_high", f"{lvl}% CI upper", "f3"), ("vif", "VIF", "f2")]
        res["tables"].append(table("coefficients", "Coefficients", ccols, coef,
                                   ["beta = standardized coefficient. Dummy variables compare a category with the "
                                    "reference category."]))
        if o["robust"]:
            res["tables"].append(table(
                "robust", "Coefficients with HC3 robust standard errors",
                [("model", "Model", "text"), ("term", "Predictor", "text"), ("b", "B", "f3"), ("se_hc3", "SE (HC3)", "f3"),
                 ("t_hc3", "t", "f2"), ("p_hc3", "p", "p"), ("ci_low_hc3", f"{lvl}% CI lower", "f3"),
                 ("ci_high_hc3", f"{lvl}% CI upper", "f3")], rob,
                ["HC3 standard errors stay valid when the spread of the residuals is not constant (Long & Ervin, "
                 "2000). These p-values are used for the interpretation."]))
        d = raw["diagnostics"]
        diag = [{"check": "Shapiro-Wilk test of the residuals (W)", "stat": fmt_value(d.get("shapiro_w"), "f3"),
                 "p": d.get("shapiro_p")},
                {"check": "Breusch-Pagan test (Koenker), chi-square", "stat": fmt_value(d.get("bp_lm"), "f2"),
                 "df": d.get("bp_df"), "p": d.get("bp_p")},
                {"check": "Durbin-Watson", "stat": fmt_value(d.get("dw"), "f2")},
                {"check": "Largest Cook's distance", "stat": fmt_value(d.get("cooks_max"), "f3")},
                {"check": "Cases with Cook's distance > 4/N", "stat": fmt_value(d.get("n_cooks_large"), "int")},
                {"check": "Cases with |standardized residual| > 3", "stat": fmt_value(d.get("n_std_resid_large"), "int")},
                {"check": "Largest leverage", "stat": fmt_value(d.get("leverage_max"), "f3")}]
        res["tables"].append(table("diagnostics", "Diagnostics of the final model",
                                   [("check", "Check", "text"), ("stat", "Value", "text"), ("df", "df", "int"),
                                    ("p", "p", "p")], diag))
        # plain words
        last = raw["blocks"][-1]
        pk, tk, lo_k, hi_k = ("p_hc3", "t_hc3", "ci_low_hc3", "ci_high_hc3") if o["robust"] else ("p", "t", "ci_low", "ci_high")
        sig_model = last["p"] < 0.05
        res["interpretation"].append(
            f"The {'full ' if many else ''}model explains {100 * last['r2']:.1f}% of the variance of {yname} "
            f"(R2 = {fmt_value(last['r2'], 'r')}, adjusted R2 = {fmt_value(last['adj_r2'], 'r')}), "
            f"F({last['df1']}, {last['df2']}) = {last['f']:.2f}, {p_text(last['p'])}"
            + (" - a significant prediction." if sig_model else " - not a significant prediction."))
        if many:
            for bi, b in enumerate(raw["blocks"][1:], 2):
                names = _list([self._name(n, ds) for n in blocks[bi - 1]])
                if b.get("f_change") is None:
                    continue
                res["interpretation"].append(
                    f"Block {bi} ({names}) {'adds significantly' if b['p_change'] < 0.05 else 'does not add significantly'} "
                    f"to the earlier block(s): R2 change = {fmt_value(b['r2_change'], 'r')}, "
                    f"F({b['df1_change']}, {b['df2_change']}) = {b['f_change']:.2f}, {p_text(b['p_change'])}.")
        sig, ns = [], []
        for c in last["coefficients"][1:]:
            lab = labels.get(c["term"], c["term"])
            ci = f"{lvl}% CI [{c[lo_k]:.2f}, {c[hi_k]:.2f}]"
            if c[pk] < 0.05:
                t = next(t for t in terms if t["col"] == c["term"])
                if t["level"] is None:
                    sig.append(f"{lab}: one unit more goes with a {abs(c['b']):.2f} {'higher' if c['b'] > 0 else 'lower'} "
                               f"outcome (B = {c['b']:.2f}, {ci}, beta = {fmt_value(c['beta'], 'r')}, {p_text(c[pk])})")
                else:
                    sig.append(f"{lab}: {abs(c['b']):.2f} {'higher' if c['b'] > 0 else 'lower'} "
                               f"(B = {c['b']:.2f}, {ci}, {p_text(c[pk])})")
            else:
                ns.append(lab)
        if sig:
            res["interpretation"].append("Holding the other predictors constant - " + "; ".join(sig) + ".")
        if ns:
            res["interpretation"].append(f"Not significant: {_list(ns)}.")
        if o["robust"]:
            res["interpretation"].append("The tests of the coefficients use HC3 robust standard errors.")
        preds = [self._name(n, ds) for n in spec["roles"]["predictors"]]
        res["methods"] = (f"{yname} was predicted from {_list(preds)} with ordinary least squares regression"
                          + (f", entering the predictors in {len(blocks)} blocks (hierarchical regression)" if many else "")
                          + ". Categorical predictors were dummy coded. "
                          + ("Tests of the coefficients used HC3 heteroscedasticity-consistent standard errors. "
                             if o["robust"] else "")
                          + "Assumptions were checked with the Shapiro-Wilk test of the residuals, the Breusch-Pagan "
                            "test, variance inflation factors and Cook's distance.")
        return res

    # ---- scripts
    def script_body(self, language, spec, ds=None):
        o = self.options(spec)
        y = spec["roles"]["outcome"][0]
        blocks = self.blocks(spec)
        level = float(o["ci_level"])
        if language == "r":
            allv = [y] + [n for b in blocks for n in b]
            lines = [f"d <- data[, {_rvec(allv)}]",
                     "# categorical predictors: factors with the reference category first (set in Xmetrica)"]
            lines.append("cats <- CATEGORICAL")
            lines.append("for (v in names(cats)) d[[v]] <- relevel(factor(d[[v]]), ref = as.character(cats[[v]]))")
            lines.append("d <- d[complete.cases(d), ]   # the same cases for all blocks")
            lines.append("models <- list()")
            cum = []
            for i, b in enumerate(blocks, 1):
                cum += b
                rhs = " + ".join(f"`{n}`" for n in cum)
                lines.append(f"models[[{i}]] <- lm(`{y}` ~ {rhs}, data = d)")
            lines.append("for (m in models) print(summary(m))")
            if len(blocks) > 1:
                lines.append("print(do.call(anova, models))   # change in R2: F tests of the blocks")
            lines.append(f"""final <- models[[length(models)]]
X <- model.matrix(final); e <- residuals(final); h <- hatvalues(final)
XtXi <- solve(crossprod(X))
se_hc3 <- sqrt(diag(XtXi %*% crossprod(X * (e / (1 - h))) %*% XtXi))
q <- qt(0.5 + {level} / 2, df.residual(final))
results <- data.frame(term = names(coef(final)), b = unname(coef(final)),
                      se = unname(sqrt(diag(vcov(final)))), p = summary(final)$coefficients[, 4],
                      ci_low = confint(final, level = {level})[, 1], ci_high = confint(final, level = {level})[, 2],
                      se_hc3 = unname(se_hc3), p_hc3 = 2 * pt(abs(coef(final) / se_hc3), df.residual(final), lower.tail = FALSE),
                      r2 = summary(final)$r.squared, f = unname(summary(final)$fstatistic[1]))
print(results, digits = 6, row.names = FALSE)""")
            body = "\n".join(lines) + "\n"
            refs = self._script_refs(spec, ds)
            cats = "list(" + ", ".join(f"{_rs(n)} = {_r_val(r)}" for n, r in refs.items()) + ")"
            return body.replace("CATEGORICAL", cats)
        refs = self._script_refs(spec, ds)
        cum, models = [], []
        for b in blocks:
            cum += b
            models.append(" + ".join((f"C(Q({n!r}), Treatment(reference={refs[n]!r}))" if n in refs else f"Q({n!r})")
                                     for n in cum))
        return f"""import statsmodels.formula.api as smf
allv = {[y] + [n for b in blocks for n in b]!r}
d = data[allv].dropna()   # the same cases for all blocks
cats = {refs!r}   # categorical predictors and their reference categories
for v in allv:
    if v not in cats:
        d[v] = pd.to_numeric(d[v], errors="coerce")
d = d.dropna()
formulas = {[f"Q({y!r}) ~ " + m for m in models]!r}
models = [smf.ols(f, data=d).fit() for f in formulas]
for i, m in enumerate(models, 1):
    print(f"Model {{i}}"); print(m.summary())
for i in range(1, len(models)):
    f, p, df = models[i].compare_f_test(models[i - 1])
    print(f"Block {{i + 1}}: R2 change = {{models[i].rsquared - models[i - 1].rsquared:.4f}}, F = {{f:.3f}}, p = {{p:.4g}}")
final = models[-1]
ci = final.conf_int(alpha={round(1 - level, 10)!r})
results = pd.DataFrame({{"term": final.params.index, "b": final.params.values, "se": final.bse.values,
                         "p": final.pvalues.values, "ci_low": ci[0].values, "ci_high": ci[1].values,
                         "se_hc3": final.HC3_se.values,
                         "p_hc3": 2 * stats.t.sf(abs(final.params.values / final.HC3_se.values), final.df_resid),
                         "r2": final.rsquared, "f": final.fvalue}})
with pd.option_context("display.max_columns", None, "display.width", 200):
    print(results.to_string(index=False))
"""

    def _script_refs(self, spec, ds):
        """Categorical predictors and their reference categories."""
        return {n: self.levels(spec, ds, n)[1] for n in spec["roles"]["predictors"] if self.is_categorical(ds, n)}
