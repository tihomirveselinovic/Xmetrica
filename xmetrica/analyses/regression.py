"""Linear regression (ordinary least squares) with one or more blocks of predictors (hierarchical
regression), dummy coding of categorical predictors, standardized coefficients, VIF, optional
HC3 robust standard errors and diagnostics of the final model.

  Each block adds predictors to those of the earlier blocks. For every model:
  R^2 = 1 - SSE / SST, adjusted R^2 = 1 - (1 - R^2)(N - 1)/(N - k - 1), F = (R^2/k) / ((1 - R^2)/(N - k - 1));
  change from the previous model: F = (dR^2 / dk) / ((1 - R^2)/(N - k - 1)).
  beta = B sd(x) / sd(y); VIF = 1 / (1 - R^2 of the predictor on the other predictors).
  HC3 (MacKinnon & White, 1985): (X'X)^-1 X' diag(e_i^2 / (1 - h_i)^2) X (X'X)^-1.
  Breusch-Pagan in Koenker's studentized form: N R^2 of e^2 regressed on the predictors, chi-square(k).
  White: N R^2 of e^2 regressed on the predictors, their squares and products (left out when these terms are more than half the cases).
  RESET: F test of the 2nd to 4th power of the predicted values added to the model.
  Cook's distance = r_i^2 h_i / ((k + 1)(1 - h_i)), r_i = internally studentized residual.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import pandas as pd

from ..i18n import rnt, rt, tr
from ..results import fmt_value, new_result, table
from . import words
from .base import AnalysisDef, Check, Meta, Role, SpecError
from .ttests import _list, _plain, _r_val, _rs, _rvec, _same, _short
from .words import f1, f2, f3, p_text, r2

MAX_LEVELS = 30       # more categories than this are refused as a predictor
WARN_LEVELS = 20      # more than this: a warning in step 4


class LinearRegression(AnalysisDef):
    LEVEL_DECIDES = ("predictors",)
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
                             "A linear relationship; Ramsey's RESET test (powers 2 to 4 of the predicted values) and the residual "
                             "plot.",
                             "Residuals with constant variance; Breusch-Pagan test, with White's test for other patterns. If it is violated, HC3 robust "
                             "standard errors (option robust) give valid tests.",
                             "Approximately normal residuals; Shapiro-Wilk test (less important with large samples).",
                             "No strong multicollinearity (VIF); no single case that dominates (Cook's distance)."],
                statistics=["R, R^2, adjusted R^2, standard error of the estimate, F of each model",
                            "change in R^2 and its F test for each block",
                            "B, SE, beta, t, p, confidence interval and VIF of each coefficient",
                            "optional: HC3 robust standard errors, t, p and intervals",
                            "diagnostics: Shapiro-Wilk of the residuals, Breusch-Pagan, White, RESET, Durbin-Watson, Cook's "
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
                            "White, H. (1980). Econometrica, 48, 817-838.",
                            "Ramsey, J. B. (1969). Journal of the Royal Statistical Society B, 31, 350-371.",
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
                raise SpecError(tr("Reference category {category} does not occur in {variable}.", category=repr(ref),
                                   variable=name))
            ref = match[0]
        return valid, ref

    def small_references(self, spec, ds, names, n) -> dict:
        """{variable: (reference category, its cases)} for those of these variables whose reference category has fewer
        than a tenth of the cases: their indicators have a large VIF only because of the reference."""
        out = {}
        for name in ds.names:
            if name in names:
                _valid, ref = self.levels(spec, ds, name)
                cases = int(sum(_same(v, ref) for v in ds.column(name).dropna()))
                if cases < n / 10:
                    out[name] = (ds.value_label(name, ref) or _short(ref), cases)
        return out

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
                                    "label": rt("{variable}: {category} (vs {reference})", variable=lab,
                                                 category=lvlab, reference=reflab)})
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
            errors.append(tr("The outcome '{name}' must be a numeric (scale) variable; for an outcome with two categories "
                             "use logistic regression.", name=y))
        if y in preds:
            errors.append(tr("The outcome cannot also be a predictor."))
        if len(set(preds)) != len(preds):
            errors.append(tr("Each predictor can be chosen once."))
        blocks = self.blocks(spec)
        flat = [n for b in blocks for n in b]
        if any(not b for b in blocks):
            errors.append(tr("A block has no predictors."))
        if sorted(flat) != sorted(preds):
            errors.append(tr("The blocks must contain each predictor exactly once."))
        if not (0.5 < float(o.get("ci_level", 0.95)) < 1):
            errors.append(tr("Confidence level must be between 0.5 and 1 (e.g. 0.95)."))
        for name in set(o.get("reference") or {}) - set(preds):
            errors.append(tr("A reference category is given for '{name}', which is not a predictor.", name=name))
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
                    errors.append(tr("'{name}' has fewer than two categories.", name=name))
                elif len(valid) > MAX_LEVELS:
                    errors.append(self.too_many_levels(ds, name, len(valid)))
        return errors

    @staticmethod
    def too_many_levels(ds, name, k) -> str:
        return tr("'{name}' has {k} categories, which would make {d} dummy variables (at most {most} categories are "
                  "allowed). If it identifies the cases (such as an ID), leave it out; if it is a number, set its measure "
                  "to scale on the Variables page; otherwise merge categories first.", name=name, k=k, d=k - 1,
                  most=MAX_LEVELS)

    def many_levels_checks(self, spec, ds, n) -> list:
        """A warning for categorical predictors with many categories, or few cases per category."""
        many = []
        for name in spec["roles"]["predictors"]:
            if self.is_categorical(ds, name):
                k = len(self.levels(spec, ds, name)[0])
                if k > WARN_LEVELS or 2 * k > n:
                    many.append(rt("{variable} ({k} categories, {d} dummy variables)", variable=ds.variable(name).label or name,
                                   k=k, d=k - 1))
        if not many:
            return []
        return [Check(rt("Many categories"), "warn", rt(
            "{variables} - with {n} cases there are few cases per category, so the coefficients are imprecise and the model fits "
            "the sample too closely. Consider merging categories or leaving the variable out.", variables=_list(many), n=n))]

    def rating_checks(self, spec, ds) -> list:
        """An ordinal predictor enters as a number; say so."""
        ratings = [self._name(n, ds) for n in spec["roles"]["predictors"]
                   if ds.variable(n).measure == "ordinal" and not self.is_categorical(ds, n)]
        if not ratings:
            return []
        return [Check(rt("Ratings used as numbers"), "info", rt(
            "{variables}: used as numbers, so one step up is taken to mean the same everywhere on the scale. If that is doubtful, "
            "set the measure to category on the Variables page; each answer is then compared with a reference category.",
            variables=_list(ratings)))]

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

    @staticmethod
    def _f(df1, df2, f, p) -> str:
        return words.series([rt("F({df1}, {df2}) = {f}", df1=df1, df2=df2, f=f2(f)), p_text(p)])

    # ---- checks (step 4)
    def assumptions(self, spec, ds, raw=None):
        if raw is None:
            return [Check(rt("Assumptions"), "info", words.later())]
        o = self.options(spec)
        d = raw["diagnostics"]
        n, k = raw["n"], raw["blocks"][-1]["k"]
        checks = [Check(rt("Independent observations"), "info",
                        rt("Each case should be a different person or unit (this follows from the design)."))]
        if raw.get("excluded"):
            checks.append(Check(rt("Missing values"), "info", rnt(
                "{n} case with a missing value is left out; {rest} cases are analysed.",
                "{n} cases with a missing value are left out; {rest} cases are analysed.", raw["excluded"], rest=n)))
        checks.append(Check(rt("Sample size"), "warn" if n < 10 * k else "ok",
                            rnt("{cases} cases for {n} predictor", "{cases} cases for {n} predictors", k, cases=n)
                            + (" - " + rt("fewer than 10 per predictor; the estimates are imprecise.") if n < 10 * k
                               else ".")))
        checks += self.many_levels_checks(spec, ds, n)
        vifs = [(c["term"], c.get("vif")) for c in raw["blocks"][-1]["coefficients"] if c.get("vif") is not None]
        if len(vifs) > 1:
            terms = {t["col"]: t for t in self.terms(spec, ds)}
            small = self.small_references(spec, ds, {terms[t]["var"] for t, v in vifs if v > 5 and terms[t]["level"] is not None}, n)
            high = [f"{terms[t]['label']} (VIF = {f1(v)})" for t, v in vifs if v > 5 and terms[t]["var"] not in small]
            for name, (category, cases) in small.items():
                checks.append(Check(rt("Reference category"), "info", rnt(
                    "The coefficients of {variable} are imprecise because the reference category {category} has only {n} case. "
                    "A larger reference category (step 3) makes them more precise; the model as a whole stays the same.",
                    "The coefficients of {variable} are imprecise because the reference category {category} has only {n} cases. "
                    "A larger reference category (step 3) makes them more precise; the model as a whole stays the same.",
                    cases, variable=ds.variable(name).label or name, category=category)))
            worst = max([v for t, v in vifs if terms[t]["var"] not in small], default=1.0)
            checks.append(Check(rt("Multicollinearity"), "warn" if worst > 10 else "info" if high else "ok",
                                rt("Some predictors overlap strongly: {predictors}. Their coefficients are unstable; consider "
                                   "leaving one out.", predictors=_list(high)) if high else
                                rt("No problem (largest VIF = {vif}).", vif=f2(worst))))
        if d.get("bp_p") is not None:
            het = d["bp_p"] < 0.05
            txt = words.series([f"Breusch-Pagan chi2({d['bp_df']}) = {f2(d['bp_lm'])}", p_text(d["bp_p"])]) + ". "
            if het:
                txt += (rt("The spread of the residuals is not constant.") + " " +
                        (rt("HC3 robust standard errors are used for the tests.") if o["robust"] else
                         rt("Consider HC3 robust standard errors (option in step 3), which stay valid.")))
            else:
                txt += rt("The spread of the residuals looks constant.")
            white = d.get("white_p") is not None and d["white_p"] < 0.05 and not het and not o["robust"]
            if white:
                txt += " " + rt("White's test, which also looks for curved patterns, is significant (chi2({df}) = {chi2}, {p}); HC3 "
                                "robust standard errors are the safe choice.", df=d["white_df"], chi2=f2(d["white_lm"]),
                                p=p_text(d["white_p"]))
            checks.append(Check(rt("Constant variance"), "warn" if het and not o["robust"] else "info" if white else "ok", txt))
        if d.get("shapiro_p") is not None:
            bad = d["shapiro_p"] < 0.05
            txt = rt("Shapiro-Wilk of the residuals W = {w}, {p}.", w=f3(d["shapiro_w"]), p=p_text(d["shapiro_p"])) + " "
            txt += (rt("The residuals look normal.") if not bad else
                    rt("The residuals are not normal; with this many cases the tests are still reliable.") if n >= 100 else
                    rt("The residuals are not normal; with a small sample the p-values may be inaccurate."))
            checks.append(Check(rt("Normal residuals"), "warn" if bad and n < 100 else "ok", txt))
        if d.get("n_std_resid_large") or d.get("n_cooks_large"):
            checks.append(Check(rt("Unusual cases"), "warn" if d.get("n_std_resid_large") else "info", rt(
                "Cases with a standardized residual beyond 3: {residuals}; with Cook's distance above 4/N: {cooks} (largest "
                "{largest}). Check these cases for errors; a single case should not decide the result.",
                residuals=d["n_std_resid_large"], cooks=d["n_cooks_large"], largest=f3(d.get("cooks_max")))))
        if d.get("n_exact"):
            checks.append(Check(rt("Cases fitted exactly"), "warn", rt(
                "Cases that are the only ones in their category (or combination): {n}. The model fits them exactly: they have no "
                "standardized residual or Cook's distance, and the coefficient of that category rests on one case. Consider "
                "merging the category.", n=d["n_exact"])))
        if d.get("dw") is not None:
            checks.append(Check(rt("Independent residuals"), "warn" if not 1.5 <= d["dw"] <= 2.5 else "info",
                                f"Durbin-Watson = {f2(d['dw'])}. "
                                + rt("This matters only when the order of the cases means something (e.g. time); values near 2 "
                                     "indicate no autocorrelation.")))
        look = rt("Look at the plot of residuals against predicted values in the results; a curve means the relationship is not "
                  "linear.")
        if d.get("reset_p") is not None:
            bent = d["reset_p"] < 0.05
            checks.append(Check(rt("Linearity"), "warn" if bent else "ok", " ".join([
                words.series([rt("RESET F({df1}, {df2}) = {f}", df1=d["reset_df1"], df2=d["reset_df2"], f=f2(d["reset_f"])),
                              p_text(d["reset_p"])]) + ".",
                rt("The model misses a curve or an interaction; the relationship may not be linear.") if bent else
                rt("No sign of a curved relationship."), look])))
        else:
            checks.append(Check(rt("Linearity"), "info", look))
        checks += self.rating_checks(spec, ds)
        return checks

    # ---- result
    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        lvl = words.percent(o["ci_level"])
        low, high = words.ci(o["ci_level"])
        terms = self.terms(spec, ds)
        labels = {t["col"]: t["label"] for t in terms}
        labels["(Intercept)"] = rt("(Constant)")
        yname = self._name(spec["roles"]["outcome"][0], ds)
        blocks = self.blocks(spec)
        many = len(blocks) > 1
        res = new_result(self.id, rt(self.title), engine, raw)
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
        scols = [("model", rt("Model"), "text"), ("r", "R", "f3"), ("r2", "R2", "f3"), ("adj_r2", rt("Adj. R2"), "f3"),
                 ("se_estimate", rt("SE of estimate"), "f3")]
        if many:
            scols += [("r2_change", rt("R2 change"), "f3"), ("f_change", rt("F change"), "f2"), ("df1_change", "df1", "int"),
                      ("df2_change", "df2", "int"), ("p_change", "p", "p")]
        notes = [(rt("Model {n}: {predictors} added", n=i, predictors=_list([self._name(n, ds) for n in blk])) if i > 1 else
                  rt("Model {n}: {predictors}", n=i, predictors=_list([self._name(n, ds) for n in blk])))
                 for i, blk in enumerate(blocks, 1)] if many else []
        notes.append(f"N = {raw['n']}" + (
            f" ({rnt('{n} case with missing values left out', '{n} cases with missing values left out', raw['excluded'])})."
            if raw.get("excluded") else "."))
        res["tables"].append(table("summary", rt("Model summary: {outcome}", outcome=yname), scols, summ, notes))
        res["tables"].append(table("anova", rt("Test of the model"), [("model", rt("Model"), "text"), ("f", "F", "f2"),
                                                                 ("df1", "df1", "int"), ("df2", "df2", "int"),
                                                                 ("p", "p", "p")], anova))
        ccols = [("model", rt("Model"), "text"), ("term", rt("Predictor"), "text"), ("b", "B", "f3"), ("se", "SE", "f3"),
                 ("beta", "beta", "f3"), ("t", "t", "f2"), ("p", "p", "p"), ("ci_low", low, "f3"),
                 ("ci_high", high, "f3"), ("vif", "VIF", "f2")]
        res["tables"].append(table("coefficients", rt("Coefficients"), ccols, coef,
                                   [rt("beta = standardized coefficient. Dummy variables compare a category with the "
                                       "reference category.")]))
        if o["robust"]:
            res["tables"].append(table(
                "robust", rt("Coefficients with HC3 robust standard errors"),
                [("model", rt("Model"), "text"), ("term", rt("Predictor"), "text"), ("b", "B", "f3"), ("se_hc3", "SE (HC3)", "f3"),
                 ("t_hc3", "t", "f2"), ("p_hc3", "p", "p"), ("ci_low_hc3", low, "f3"),
                 ("ci_high_hc3", high, "f3")], rob,
                [rt("HC3 standard errors stay valid when the spread of the residuals is not constant (Long & Ervin, 2000). "
                    "These p-values are used for the interpretation.")]))
        d = raw["diagnostics"]
        diag = [{"check": rt("Shapiro-Wilk test of the residuals (W)"), "stat": f3(d.get("shapiro_w")),
                 "p": d.get("shapiro_p")},
                {"check": rt("Breusch-Pagan test (Koenker), chi-square"), "stat": f2(d.get("bp_lm")),
                 "df": d.get("bp_df"), "p": d.get("bp_p")},
                {"check": rt("White test, chi-square"), "stat": f2(d.get("white_lm")), "df": d.get("white_df"),
                 "p": d.get("white_p")},
                {"check": rt("RESET test of the functional form, F"), "stat": f2(d.get("reset_f")),
                 "df": None if d.get("reset_f") is None else words.series([str(d["reset_df1"]), str(d["reset_df2"])]),
                 "p": d.get("reset_p")},
                {"check": "Durbin-Watson", "stat": f2(d.get("dw"))},
                {"check": rt("Largest Cook's distance"), "stat": fmt_value(d.get("cooks_max"), "f3")},
                {"check": rt("Cases with Cook's distance > 4/N"), "stat": fmt_value(d.get("n_cooks_large"), "int")},
                {"check": rt("Cases with |standardized residual| > 3"), "stat": fmt_value(d.get("n_std_resid_large"), "int")},
                {"check": rt("Largest leverage"), "stat": fmt_value(d.get("leverage_max"), "f3")}]
        diag = [r for r in diag if r["stat"]]
        for r in diag:
            r["df"] = "" if r.get("df") is None else str(r["df"])
        res["tables"].append(table("diagnostics", rt("Diagnostics of the final model"),
                                   [("check", rt("Check"), "text"), ("stat", rt("Value"), "text"), ("df", "df", "text"),
                                    ("p", "p", "p")], diag))
        # plain words
        last = raw["blocks"][-1]
        pk, tk, lo_k, hi_k = ("p_hc3", "t_hc3", "ci_low_hc3", "ci_high_hc3") if o["robust"] else ("p", "t", "ci_low", "ci_high")
        sig_model = last["p"] < 0.05
        say = {"percent": f1(100 * last["r2"]), "outcome": yname, "r2": r2(last["r2"]), "adjusted": r2(last["adj_r2"]),
               "stats": self._f(last["df1"], last["df2"], last["f"], last["p"])}
        res["interpretation"].append(
            (rt("The full model explains {percent}% of the variance of {outcome} (R2 = {r2}, adjusted R2 = {adjusted}), {stats}",
                **say) if many else
             rt("The model explains {percent}% of the variance of {outcome} (R2 = {r2}, adjusted R2 = {adjusted}), {stats}",
                **say)) + " - "
            + (rt("a significant prediction.") if sig_model else rt("not a significant prediction.")))
        if many:
            for bi, b in enumerate(raw["blocks"][1:], 2):
                names = _list([self._name(n, ds) for n in blocks[bi - 1]])
                if b.get("f_change") is None:
                    continue
                say = {"n": bi, "predictors": names, "change": r2(b["r2_change"]),
                       "stats": self._f(b["df1_change"], b["df2_change"], b["f_change"], b["p_change"])}
                res["interpretation"].append(
                    rt("Block {n} ({predictors}) adds significantly to the earlier block(s): R2 change = {change}, {stats}.",
                       **say) if b["p_change"] < 0.05 else
                    rt("Block {n} ({predictors}) does not add significantly to the earlier block(s): R2 change = {change}, "
                       "{stats}.", **say))
        sig, ns = [], []
        for c in last["coefficients"][1:]:
            lab = labels.get(c["term"], c["term"])
            ci = rt("{level}% CI [{low}, {high}]", level=lvl, low=f2(c[lo_k]), high=f2(c[hi_k]))
            if c[pk] < 0.05:
                t = next(t for t in terms if t["col"] == c["term"])
                if t["level"] is None:
                    say = {"predictor": lab, "b": f2(abs(c["b"])), "stats": words.series(
                        [f"B = {f2(c['b'])}", ci, f"beta = {r2(c['beta'])}", p_text(c[pk])])}
                    sig.append(rt("{predictor}: one unit more goes with a {b} higher outcome ({stats})", **say) if c["b"] > 0
                               else rt("{predictor}: one unit more goes with a {b} lower outcome ({stats})", **say))
                else:
                    say = {"predictor": lab, "b": f2(abs(c["b"])),
                           "stats": words.series([f"B = {f2(c['b'])}", ci, p_text(c[pk])])}
                    sig.append(rt("{predictor}: {b} higher ({stats})", **say) if c["b"] > 0 else
                               rt("{predictor}: {b} lower ({stats})", **say))
            else:
                ns.append(lab)
        if sig:
            res["interpretation"].append((
                rt("Holding the other predictors constant") + " - " if len(spec["roles"]["predictors"]) > 1 else "")
                + "; ".join(sig) + ".")
        if ns:
            res["interpretation"].append(rt("Not significant: {predictors}.", predictors=_list(ns)))
        if o["robust"]:
            res["interpretation"].append(rt("The tests of the coefficients use HC3 robust standard errors."))
        preds = [self._name(n, ds) for n in spec["roles"]["predictors"]]
        res["methods"] = ((rt("{outcome} was predicted from {predictors} with ordinary least squares regression, entering the "
                              "predictors in {n} blocks (hierarchical regression).", outcome=yname, predictors=_list(preds),
                              n=len(blocks)) if many else
                           rt("{outcome} was predicted from {predictors} with ordinary least squares regression.",
                              outcome=yname, predictors=_list(preds)))
                          + " " + (rt("Categorical predictors were dummy coded.") + " "
                                   if any(t["level"] is not None for t in terms) else "")
                          + (rt("Tests of the coefficients used HC3 heteroscedasticity-consistent standard errors.") + " "
                             if o["robust"] else "")
                          + (rt("Assumptions were checked with the Shapiro-Wilk test of the residuals, the Breusch-Pagan "
                                "and White tests, Ramsey's RESET, variance inflation factors and Cook's distance.")
                             if d.get("white_lm") is not None and d.get("reset_f") is not None else
                             rt("Assumptions were checked with the Shapiro-Wilk test of the residuals, the Breusch-Pagan "
                                "test, variance inflation factors and Cook's distance.")))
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
