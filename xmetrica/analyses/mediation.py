"""Mediation and moderation with ordinary least squares.

The formulas are in engines/mediation.py; both engines draw the same bootstrap samples.

Copyright (C) 2026 Tihomir Veselinovi\u0107 - GPL-3.0-or-later
"""
from __future__ import annotations

import pandas as pd

from ..i18n import rnt, rt, tr
from ..results import new_result, table
from . import words
from .base import AnalysisDef, Check, Meta, Role
from .regression import MAX_LEVELS, LinearRegression
from .ttests import _list, _plain, _r_val, _rs, _short
from .words import f2, f3, p_text

MIN_SAMPLES, MAX_SAMPLES = 1000, 20000


def _name(n, ds):
    return ds.variable(n).label or n if n in ds else n


class _Paths(AnalysisDef):
    """What the two analyses share: numeric or two-category variables, covariates with dummy variables."""
    LEVEL_DECIDES = ("predictor", "moderator", "covariates")
    needs_engine_for_checks = True
    script_needs_data = True
    TWO_LEVELS = ("predictor",)          # roles that may be a variable with two categories
    NUMERIC = ("outcome",)

    def is_categorical(self, ds, name) -> bool:
        v = ds.variable(name)
        return v.type != "numeric" or v.measure == "nominal"

    def used(self, spec) -> list[str]:
        """The variables in the order of the engine: outcome, the two of interest, covariates."""
        r = spec["roles"]
        return [r[x.name][0] for x in self.roles[:3]] + list(r.get("covariates", []))

    def columns(self, spec):
        return self.used(spec)

    def validate(self, spec, ds):
        errors = super().validate(spec, ds)
        if not (0.5 < float(self.options(spec).get("ci_level", 0.95)) < 1):
            errors.append(tr("Confidence level must be between 0.5 and 1 (e.g. 0.95)."))
        if errors:
            return errors
        names = self.used(spec)
        if len(set(names)) != len(names):
            errors.append(tr("Each variable can be used once."))
        for r in self.NUMERIC:
            n = spec["roles"][r][0]
            if self.is_categorical(ds, n):
                errors.append(tr("'{name}' must be a number here (measured as scale or ordinal).", name=n))
        for r in self.TWO_LEVELS:
            n = spec["roles"][r][0]
            if self.is_categorical(ds, n) and len(ds.categories(n)[1]) != 2:
                errors.append(tr("'{name}' must be a number or have exactly two categories.", name=n))
        for n in spec["roles"].get("covariates", []):
            if self.is_categorical(ds, n):
                k = len(ds.categories(n)[1])
                if k < 2:
                    errors.append(tr("'{name}' has fewer than two categories.", name=n))
                elif k > MAX_LEVELS:
                    errors.append(LinearRegression.too_many_levels(ds, n, k))
        return errors

    def terms(self, spec, ds) -> list[dict]:
        out = []
        for i, n in enumerate(self.used(spec)):
            lab = _name(n, ds)
            if i and self.is_categorical(ds, n):
                valid = ds.categories(n)[1]
                text = [ds.value_label(n, v) or _short(v) for v in valid]
                out += [{"col": f"v{len(out) + j}", "var": n, "level": j + 1, "role": i, "name": lab, "category": text[j],
                         "reference": text[0], "label": rt("{variable}: {category} (vs {reference})", variable=lab,
                                                           category=text[j], reference=text[0])}
                        for j in range(1, len(valid))]
            else:
                out.append({"col": f"v{len(out) + 1}", "var": n, "level": None, "role": i, "name": lab, "label": lab})
        return out

    def frame(self, spec, ds):
        terms = self.terms(spec, ds)
        f = {}
        for t in terms:
            if t["level"] is None:
                f[t["col"]] = ds.numeric_column(t["var"])
            else:
                codes, valid, _missing = ds.categories(t["var"])
                f[t["col"]] = (codes == t["level"]).astype(float).where(codes <= len(valid))
        f = pd.DataFrame(f)
        roles = {r.name: [t["col"] for t in terms if t["role"] == i] for i, r in enumerate(self.roles[:3])}
        f.attrs["engine_roles"] = {**roles, "covariates": [t["col"] for t in terms if t["role"] > 2]}
        return f

    def _labels(self, spec, ds):
        return {"(Intercept)": rt("(Constant)"), **{t["col"]: t["label"] for t in self.terms(spec, ds)}}

    def _coefficients(self, tid, title, model, labels, o, notes=()):
        low, high = words.ci(o["ci_level"])
        foot = [*notes, rt("R2 = {r2}, {test}.", r2=f3(model["r2"]), test=LinearRegression._f(
            model["df1"], model["df2"], model["f"], model["p"]))]
        return table(tid, title, [("term", rt("Predictor"), "text"), ("b", "B", "f3"), ("se", "SE", "f3"), ("t", "t", "f2"),
                                  ("p", "p", "p"), ("ci_low", low, "f3"), ("ci_high", high, "f3")],
                     [{**c, "term": labels.get(c["term"], c["term"])} for c in model["coefficients"]], [" ".join(foot)])

    def _first_checks(self, raw):
        checks = [Check(rt("Independent observations"), "info",
                        rt("Each case should be a different person or unit (this follows from the design)."))]
        if raw.get("excluded"):
            checks.append(Check(rt("Missing values"), "info", rnt(
                "{n} case with a missing value is left out; {rest} cases are analysed.",
                "{n} cases with a missing value are left out; {rest} cases are analysed.", raw["excluded"], rest=raw["n"])))
        return checks

    def _residual_check(self, raw):
        d, n = raw["diagnostics"], raw["n"]
        if d.get("shapiro_p") is None:
            return []
        bad = d["shapiro_p"] < 0.05
        text = rt("Shapiro-Wilk of the residuals W = {w}, {p}.", w=f3(d["shapiro_w"]), p=p_text(d["shapiro_p"])) + " "
        text += (rt("The residuals look normal.") if not bad else
                 rt("The residuals are not normal; with this many cases the tests are still reliable.") if n >= 100 else
                 rt("The residuals are not normal; with a small sample the p-values may be inaccurate."))
        return [Check(rt("Normal residuals"), "warn" if bad and n < 100 else "ok", text)]

    def _n_note(self, raw):
        return f"N = {raw['n']}" + (
            f" ({rnt('{n} case with missing values left out', '{n} cases with missing values left out', raw['excluded'])})."
            if raw.get("excluded") else ".")

    # ---- scripts: the same columns v1, v2, ... as in the program
    def _script_data(self, language, spec, ds):
        lines = []
        for t in self.terms(spec, ds):
            v = None if t["level"] is None else _plain(ds.categories(t["var"])[1][t["level"] - 1])
            if language == "r":
                x = f"data[[{_rs(t['var'])}]]"
                lines.append(f"  {t['col']} = " + (f"as.numeric({x})" if v is None else f"as.numeric({x} == {_r_val(v)})"))
            else:
                x = f"data[{t['var']!r}]"
                lines.append(f"    {t['col']!r}: " + (f"pd.to_numeric({x}, errors='coerce')" if v is None else
                                                       f"({x} == {v!r}).astype(float).where({x}.notna())"))
        roles = ", ".join(f"{t['col']} = {t['label']}" for t in self.terms(spec, ds)).replace("\n", " ")
        if language == "r":
            return f"# {roles}\nd <- data.frame(\n" + ",\n".join(lines) + ")\nd <- d[complete.cases(d), ]; n <- nrow(d)\n"
        return f"# {roles}\nd = pd.DataFrame({{\n" + ",\n".join(lines) + "}).dropna()\nn = len(d)\n"

    def _covariates(self, spec, ds):
        return "".join(f" + {t['col']}" for t in self.terms(spec, ds) if t["role"] > 2)


class Mediation(_Paths):
    NUMERIC = ("outcome", "mediator")

    def __init__(self):
        super().__init__(
            id="mediation", title="Mediation", question="predict", version=1, since="1.4",
            roles=[Role("outcome", "Outcome (dependent variable)", ("scale", "ordinal"), 1, 1, "What is explained (Y)"),
                   Role("predictor", "Predictor (X)", ("scale", "ordinal", "nominal"), 1, 1,
                        "A number or a variable with two categories"),
                   Role("mediator", "Mediator (M)", ("scale", "ordinal"), 1, 1, "The variable through which X acts on Y"),
                   Role("covariates", "Covariates", ("scale", "ordinal", "nominal"), 0, None, "Held constant in all models")],
            defaults={"samples": 5000, "seed": 12345, "ci_level": 0.95}, tolerances={"shapiro_p": 1e-6},
            meta=Meta(
                purpose="Tests whether a predictor X is related to an outcome Y through a third variable, the mediator M "
                        "(one mediator, optional covariates).",
                hypotheses=["Indirect effect: H0: ab = 0 (X is not related to Y through M).",
                            "Direct effect: H0: c' = 0 (no relation of X with Y when M is held constant)."],
                assumptions=["Independent observations; linear relationships; no strong influence of a third variable on both M "
                             "and Y (design, not checked).",
                             "X precedes M and M precedes Y (design). A cross-sectional study cannot show the order.",
                             "Residuals of the outcome model; Shapiro-Wilk test. The bootstrap interval of the indirect effect "
                             "does not need normal residuals."],
                statistics=["paths a, b, c' (direct) and c (total): B, SE, t, p, confidence interval",
                            "indirect effect ab with its bootstrap SE and percentile bootstrap interval",
                            "R^2 and F of the three models"],
                effect_size="the indirect effect in units of the outcome and in its standard deviations (completely "
                            "standardized; for a two-category predictor the 0/1 variable is standardized too).",
                intervals="Paths: t distribution. Indirect effect: percentile bootstrap (option samples, 5000 by default; option "
                          "seed). The same samples are drawn in R and in Python, so both give the same interval.",
                missing="Listwise: cases with all variables.",
                interpretation=["The indirect effect is significant when its bootstrap interval does not contain 0. No p value is "
                                "computed for it.",
                                "A significant total effect is not required (Zhao, Lynch & Chen, 2010)."],
                validation=["paths against statsmodels' and R's lm; c = c' + ab exactly",
                            "the bootstrap against refitting both models in every sample",
                            "R = Python: the same samples and the same interval",
                            "scripts reproduce the numbers"],
                references=["Preacher, K. J., & Hayes, A. F. (2008). Behavior Research Methods, 40, 879-891.",
                            "Zhao, X., Lynch, J. G., & Chen, Q. (2010). Journal of Consumer Research, 37, 197-206.",
                            "L'Ecuyer, P. (1999). Operations Research, 47, 159-164."]))

    def validate(self, spec, ds):
        errors = super().validate(spec, ds)
        o = self.options(spec)
        if not (MIN_SAMPLES <= int(o["samples"]) <= MAX_SAMPLES):
            errors.append(tr("The number of bootstrap samples must be between {low} and {high}.", low=MIN_SAMPLES,
                             high=MAX_SAMPLES))
        if not (1 <= int(o["seed"]) <= 2 ** 31 - 1):
            errors.append(tr("The seed must be a whole number from 1 to 2147483647."))
        return errors

    def assumptions(self, spec, ds, raw=None):
        if raw is None:
            return [Check(rt("Assumptions"), "info", words.later())]
        checks = self._first_checks(raw)
        checks.append(Check(rt("Order of the variables"), "info",
                            rt("Mediation assumes that the predictor comes before the mediator and the mediator before the "
                               "outcome. The analysis cannot show this; with data collected at one time, write of an indirect "
                               "relationship, not of a cause.")))
        checks.append(Check(rt("Sample size"), "warn" if raw["n"] < 100 else "ok",
                            rt("{n} cases.", n=raw["n"]) + (" " + rt("Indirect effects are usually small; with fewer than 100 "
                                                                     "cases they are easily missed.") if raw["n"] < 100 else "")))
        a = next(c for c in raw["model_m"]["coefficients"] if c["term"] == "v2")
        if abs(a["t"]) and a["t"] ** 2 / (a["t"] ** 2 + raw["model_m"]["df2"]) > 0.8:
            checks.append(Check(rt("Multicollinearity"), "warn",
                                rt("The predictor and the mediator overlap strongly; their separate effects are uncertain.")))
        return checks + self._residual_check(raw)

    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        labels = self._labels(spec, ds)
        y, x, m = (_name(spec["roles"][r][0], ds) for r in ("outcome", "predictor", "mediator"))
        xlab = labels["v2"]
        low, high = words.ci(o["ci_level"])
        res = new_result(self.id, rt(self.title), engine, raw)
        path = lambda model, term: next(c for c in raw[model]["coefficients"] if c["term"] == term)  # noqa: E731
        a, b = path("model_m", "v2"), path("model_y", "v3")
        direct, total, ab = path("model_y", "v2"), path("model_total", "v2"), raw["indirect"]
        rows = [{"effect": rt("Total effect (c)"), **total}, {"effect": rt("Direct effect (c')"), **direct},
                {"effect": rt("Indirect effect (ab)"), "b": ab["effect"], "se": ab["se"], "ci_low": ab["ci_low"],
                 "ci_high": ab["ci_high"]}]
        res["tables"].append(table("effects", rt("Effects of {predictor} on {outcome}", predictor=xlab, outcome=y),
                                   [("effect", rt("Effect"), "text"), ("b", "B", "f3"), ("se", "SE", "f3"), ("t", "t", "f2"),
                                    ("p", "p", "p"), ("ci_low", low, "f3"), ("ci_high", high, "f3")], rows,
                                   [self._n_note(raw) + " " + rt(
                                       "The interval and SE of the indirect effect come from {n} bootstrap samples (percentile "
                                       "method, seed {seed}). Completely standardized indirect effect = {value}.",
                                       n=ab["samples"], seed=str(o["seed"]), value=f3(ab["standardized"]))]))
        res["tables"].append(self._coefficients("model_m", rt("Model of the mediator: {outcome}", outcome=m), raw["model_m"],
                                                labels, o, [rt("Path a is the coefficient of {predictor}.", predictor=xlab)]))
        res["tables"].append(self._coefficients("model_y", rt("Model of the outcome: {outcome}", outcome=y), raw["model_y"],
                                                labels, o, [rt("Path b is the coefficient of {mediator}.", mediator=m)]))
        res["tables"].append(self._coefficients("model_total", rt("Model without the mediator: {outcome}", outcome=y),
                                                raw["model_total"], labels, o))
        if ab["failed"]:
            res["notes"].append(rt("{n} bootstrap samples could not be computed and are left out.", n=ab["failed"]))
        lvl = words.percent(o["ci_level"])
        num = lambda c: words.series([f"B = {f2(c['b'])}", p_text(c["p"])])  # noqa: E731
        say = res["interpretation"]
        stat = words.series([f"ab = {f3(ab['effect'])}", rt("{level}% bootstrap CI [{low}, {high}]", level=lvl,
                                                             low=f3(ab["ci_low"]), high=f3(ab["ci_high"]))])
        found = ab["ci_low"] > 0 or ab["ci_high"] < 0
        say.append(rt("{predictor} is related to {outcome} indirectly, through {mediator}: {stats}. The interval does not contain 0.",
                      predictor=x, outcome=y, mediator=m, stats=stat) if found else
                   rt("No indirect relationship of {predictor} with {outcome} through {mediator} was found: {stats}. The interval "
                      "contains 0.", predictor=x, outcome=y, mediator=m, stats=stat))
        say.append(rt("Path a ({predictor} to {mediator}): {first}. Path b ({mediator} to {outcome}): {second}.", predictor=x,
                      mediator=m, outcome=y, first=num(a), second=num(b)))
        say.append(rt("The direct relationship that remains with {mediator} held constant is significant ({stats}).", mediator=m,
                      stats=num(direct)) if direct["p"] < 0.05 else
                   rt("No significant direct relationship remains with {mediator} held constant ({stats}).", mediator=m,
                      stats=num(direct)))
        cov = [_name(n, ds) for n in spec["roles"].get("covariates", [])]
        if cov:
            say.append(rt("Held constant in the analysis: {variables}.", variables=_list(cov)))
        res["methods"] = rt(
            "A mediation analysis with ordinary least squares regression tested whether {predictor} is related to {outcome} through "
            "{mediator}. The indirect effect was tested with a percentile bootstrap confidence interval ({level}%, {n} samples).",
            predictor=x, outcome=y, mediator=m, level=lvl, n=int(o["samples"]))
        if cov:
            res["methods"] += " " + rt("Covariates: {variables}.", variables=_list(cov))
        return res

    def script_body(self, language, spec, ds=None):
        o = self.options(spec)
        c = self._covariates(spec, ds)
        level, sets, seed = float(o["ci_level"]), int(o["samples"]), int(o["seed"])
        if language == "r":
            return self._script_data("r", spec, ds) + f"""model_m <- lm(v3 ~ v2{c}, data = d)          # path a
model_y <- lm(v1 ~ v2 + v3{c}, data = d)     # path b and the direct effect
total <- lm(v1 ~ v2{c}, data = d)
print(summary(model_m)); print(summary(model_y)); print(summary(total))
# bootstrap samples as in Xmetrica: every sample has its own stream of MRG32k3a (L'Ecuyer, 1999)
m1 <- 4294967087; m2 <- 4294944443
advance <- function(s) {{
  p1 <- (1403580 * s[[2]] - 810728 * s[[1]]) %% m1; p2 <- (527612 * s[[6]] - 1370589 * s[[4]]) %% m2
  list(s = list(s[[2]], s[[3]], p1, s[[5]], s[[6]], p2), u = (p1 - p2) %% m1)
}}
s <- as.list(rep({seed}, 6)); u <- numeric({sets} * 6)
for (i in seq_along(u)) {{ r <- advance(s); s <- r$s; u[i] <- 1 + r$u %% (m2 - 1) }}
u <- matrix(u, {sets}, 6, byrow = TRUE); s <- lapply(1:6, function(j) u[, j])
rows <- matrix(0, n, {sets})
for (i in 1:n) {{ r <- advance(s); s <- r$s; rows[i, ] <- floor(ifelse(r$u == 0, m1, r$u) / (m1 + 1) * n) + 1 }}
XM <- model.matrix(model_m); XY <- model.matrix(model_y)
ab <- apply(rows, 2, function(i) .lm.fit(XM[i, ], d$v3[i])$coefficients[2] * .lm.fit(XY[i, ], d$v1[i])$coefficients[3])
results <- data.frame(a = coef(model_m)[["v2"]], b = coef(model_y)[["v3"]], direct = coef(model_y)[["v2"]],
                      total = coef(total)[["v2"]], indirect = coef(model_m)[["v2"]] * coef(model_y)[["v3"]], se = sd(ab),
                      ci_low = quantile(ab, {round((1 - level) / 2, 10)}, names = FALSE),
                      ci_high = quantile(ab, {round((1 + level) / 2, 10)}, names = FALSE))
print(results, digits = 6, row.names = FALSE)
"""
        return self._script_data("python", spec, ds) + f"""import statsmodels.formula.api as smf
model_m = smf.ols("v3 ~ v2{c}", data=d).fit()          # path a
model_y = smf.ols("v1 ~ v2 + v3{c}", data=d).fit()     # path b and the direct effect
total = smf.ols("v1 ~ v2{c}", data=d).fit()
for model in (model_m, model_y, total):
    print(model.summary())
# bootstrap samples as in Xmetrica: every sample has its own stream of MRG32k3a (L'Ecuyer, 1999)
M1, M2 = 4294967087, 4294944443


def advance(s):
    p1, p2 = (1403580 * s[1] - 810728 * s[0]) % M1, (527612 * s[5] - 1370589 * s[3]) % M2
    return [s[1], s[2], p1, s[4], s[5], p2], (p1 - p2) % M1


s, start = [{seed}] * 6, np.empty({sets} * 6)
for i in range(len(start)):
    s, u = advance(s)
    start[i] = 1 + u % (M2 - 1)
s = list(start.reshape({sets}, 6).T)
rows = np.empty((n, {sets}), int)
for i in range(n):
    s, u = advance(s)
    rows[i] = np.floor(np.where(u == 0, M1, u) / (M1 + 1) * n)
XM, XY, m, y = model_m.model.exog, model_y.model.exog, d["v3"].to_numpy(), d["v1"].to_numpy()
ab = np.array([np.linalg.lstsq(XM[i], m[i], rcond=None)[0][1] * np.linalg.lstsq(XY[i], y[i], rcond=None)[0][2] for i in rows.T])
results = pd.DataFrame([{{"a": model_m.params["v2"], "b": model_y.params["v3"], "direct": model_y.params["v2"],
                         "total": total.params["v2"], "indirect": model_m.params["v2"] * model_y.params["v3"],
                         "se": ab.std(ddof=1), "ci_low": np.quantile(ab, {round((1 - level) / 2, 10)}),
                         "ci_high": np.quantile(ab, {round((1 + level) / 2, 10)})}}])
print(results.to_string(index=False))
"""


class Moderation(_Paths):
    TWO_LEVELS = ("predictor", "moderator")

    def __init__(self):
        super().__init__(
            id="moderation", title="Moderation", question="predict", version=1, since="1.4",
            roles=[Role("outcome", "Outcome (dependent variable)", ("scale", "ordinal"), 1, 1, "What is explained (Y)"),
                   Role("predictor", "Predictor (X)", ("scale", "ordinal", "nominal"), 1, 1,
                        "A number or a variable with two categories"),
                   Role("moderator", "Moderator (W)", ("scale", "ordinal", "nominal"), 1, 1,
                        "The variable on which the effect of X may depend; a number or two categories"),
                   Role("covariates", "Covariates", ("scale", "ordinal", "nominal"), 0, None, "Held constant")],
            defaults={"ci_level": 0.95}, tolerances={"shapiro_p": 1e-6},
            meta=Meta(
                purpose="Tests whether the relationship of a predictor X with an outcome Y depends on a third variable, the "
                        "moderator W (their interaction), and shows the slope of X at several values of W.",
                hypotheses=["H0: the coefficient of the interaction X x W is 0: the slope of X is the same for every value of W."],
                assumptions=["Independent observations; linear relationships (design, residuals).",
                             "Constant variance of the residuals; Breusch-Pagan test (Koenker).",
                             "Approximately normal residuals; Shapiro-Wilk test (less important with 100 or more cases)."],
                statistics=["B, SE, t, p, confidence interval of every term; R^2 and F",
                            "change in R^2 from the interaction with its F test",
                            "simple slopes of X: at the mean of W and one standard deviation below and above it, or in the two "
                            "categories of W",
                            "Johnson-Neyman: the values of W at which the slope becomes significant"],
                effect_size="change in R^2 from the interaction.",
                intervals="Confidence level 95% by default (option ci_level).",
                missing="Listwise: cases with all variables.",
                interpretation=["Numeric X and W are centred at their means, so the coefficient of X is its slope at the mean of W. "
                                "Two categories are coded 0 and 1.",
                                "The simple slopes are described in words only when the interaction is significant (p < .05)."],
                validation=["coefficients, slopes and their SE against refitting the model with W centred at each value",
                            "Johnson-Neyman limits: the slope there has p = .05 exactly",
                            "R = Python on numeric and two-category variables, covariates and missing values",
                            "scripts reproduce the numbers"],
                references=["Aiken, L. S., & West, S. G. (1991). Multiple regression: Testing and interpreting interactions.",
                            "Bauer, D. J., & Curran, P. J. (2005). Multivariate Behavioral Research, 40, 373-400.",
                            "Johnson, P. O., & Neyman, J. (1936). Statistical Research Memoirs, 1, 57-93."]))

    def assumptions(self, spec, ds, raw=None):
        if raw is None:
            return [Check(rt("Assumptions"), "info", words.later())]
        d, n = raw["diagnostics"], raw["n"]
        checks = self._first_checks(raw)
        checks.append(Check(rt("Sample size"), "warn" if n < 100 else "ok",
                            rt("{n} cases.", n=n) + (" " + rt("Interactions need large samples; with fewer than 100 cases they are "
                                                              "easily missed.") if n < 100 else "")))
        het = d["bp_p"] < 0.05
        checks.append(Check(rt("Constant variance"), "warn" if het else "ok",
                            words.series([f"Breusch-Pagan chi2({d['bp_df']}) = {f2(d['bp_lm'])}", p_text(d["bp_p"])]) + ". "
                            + (rt("The spread of the residuals is not constant.") + " "
                               + rt("The p-values and intervals may be inaccurate.") if het
                               else rt("The spread of the residuals looks constant."))))
        return checks + self._residual_check(raw)

    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        terms = self.terms(spec, ds)
        labels = self._labels(spec, ds)
        labels["interaction"] = rt("{first} x {second}", first=terms[1]["name"], second=terms[2]["name"])
        y, x, w = (_name(spec["roles"][r][0], ds) for r in ("outcome", "predictor", "moderator"))
        low, high = words.ci(o["ci_level"])
        res = new_result(self.id, rt(self.title), engine, raw)
        m = raw["model"]
        centred = [n for n, b in ((x, raw["binary_x"]), (w, raw["binary_w"])) if not b]
        notes = [self._n_note(raw)]
        if centred:
            notes.append(rt("Centred at the mean: {variables}.", variables=_list(centred)))
        res["tables"].append(self._coefficients("coefficients", rt("Coefficients: {outcome}", outcome=y), m, labels, o, notes))
        inter = next(c for c in m["coefficients"] if c["term"] == "interaction")
        res["tables"].append(table("interaction", rt("Test of the interaction"),
                                   [("r2_change", rt("R2 change"), "f3"), ("f", "F", "f2"), ("df1", "df1", "int"),
                                    ("df2", "df2", "int"), ("p", "p", "p")],
                                   [{"r2_change": raw["r2_change"], "f": raw["f_change"], "df1": 1, "df2": m["df2"],
                                     "p": inter["p"]}]))
        at = self.moderator_values(raw, spec, ds)
        res["tables"].append(table("slopes", rt("Slopes of {predictor}", predictor=labels["v2"]),
                                   [("at", w, "text"), ("b", "B", "f3"), ("se", "SE", "f3"), ("t", "t", "f2"), ("p", "p", "p"),
                                    ("ci_low", low, "f3"), ("ci_high", high, "f3")],
                                   [{**s, "at": t} for s, t in zip(raw["slopes"], at)],
                                   [rt("Johnson-Neyman: the slope is just significant at {moderator} = {values}.", moderator=w,
                                       values=_list([f2(v) for v in raw["jn"]]))] if raw["jn"] else []))
        lvl = words.percent(o["ci_level"])
        num = lambda c: words.series([f"B = {f2(c['b'])}", rt("{level}% CI [{low}, {high}]", level=lvl, low=f2(c["ci_low"]),  # noqa: E731
                                                                high=f2(c["ci_high"])), p_text(c["p"])])
        say = res["interpretation"]
        stat = words.series([f"B = {f2(inter['b'])}", LinearRegression._f(1, m["df2"], raw["f_change"], inter["p"]),
                             rt("R2 change = {change}", change=f3(raw["r2_change"]))])
        if inter["p"] < 0.05:
            say.append(rt("The relationship of {predictor} with {outcome} depends on {moderator}: the interaction is significant "
                          "({stats}).", predictor=x, outcome=y, moderator=w, stats=stat))
            say.append(rt("Slope of {predictor}:", predictor=labels["v2"]) + " " + "; ".join(
                rt("{moderator} = {value}: {stats}", moderator=w, value=t, stats=num(s)) for s, t in zip(raw["slopes"], at)) + ".")
        else:
            say.append(rt("No evidence that the relationship of {predictor} with {outcome} depends on {moderator}: the interaction is "
                          "not significant ({stats}).", predictor=x, outcome=y, moderator=w, stats=stat))
        if raw["jn"] and inter["p"] < 0.05:
            say.append(rt("The slope of {predictor} changes between significant and not significant at {moderator} = {values} "
                          "(Johnson-Neyman); it is significant for {percent}% of the cases.", predictor=x, moderator=w,
                          values=_list([f2(v) for v in raw["jn"]]), percent=words.f1(100 * raw["jn_share"])))
        cov = [_name(n, ds) for n in spec["roles"].get("covariates", [])]
        if cov:
            say.append(rt("Held constant in the analysis: {variables}.", variables=_list(cov)))
        res["methods"] = rt("A moderation analysis with ordinary least squares regression tested whether the relationship of {predictor} "
                            "with {outcome} depends on {moderator} (their interaction).", predictor=x, outcome=y, moderator=w) + " "
        if centred:
            res["methods"] += rt("Numeric variables in the interaction were centred at their means.") + " "
        res["methods"] += (rt("Simple slopes were tested in both categories of the moderator.") if raw["binary_w"] else
                           rt("Simple slopes were tested at the mean of the moderator and one standard deviation below and above it, "
                              "and the Johnson-Neyman method found the values at which the slope becomes significant."))
        if cov:
            res["methods"] += " " + rt("Covariates: {variables}.", variables=_list(cov))
        return res

    def moderator_values(self, raw, spec, ds) -> list[str]:
        """The values of the moderator at which the slopes are shown, in words."""
        t = self.terms(spec, ds)[2]
        if raw["binary_w"]:
            if t["level"] is None:
                return [words.plain(s["at"]) for s in raw["slopes"]]
            return [t["reference"], t["category"]]
        v = [f2(s["at"]) for s in raw["slopes"]]
        return [rt("{value} (mean - 1 SD)", value=v[0]), rt("{value} (mean)", value=v[1]), rt("{value} (mean + 1 SD)", value=v[2])]

    def script_body(self, language, spec, ds=None):
        c = self._covariates(spec, ds)
        level = float(self.options(spec)["ci_level"])
        if language == "r":
            return self._script_data("r", spec, ds) + f"""two <- function(v) all(v %in% 0:1)              # two categories stay 0 and 1, numbers are centred
mean_w <- if (two(d$v3)) 0 else mean(d$v3)
d$x <- d$v2 - (if (two(d$v2)) 0 else mean(d$v2)); d$w <- d$v3 - mean_w
fit <- lm(v1 ~ x + w + x:w{c}, data = d)
small <- lm(v1 ~ x + w{c}, data = d)
print(summary(fit)); print(anova(small, fit))
b <- coef(fit); V <- vcov(fit); q <- qt(0.5 + {level} / 2, df.residual(fit))
at <- if (two(d$v3)) c(0, 1) else c(-1, 0, 1) * sd(d$v3)
slope <- b[["x"]] + b[["x:w"]] * at
se <- sqrt(V["x", "x"] + 2 * at * V["x", "x:w"] + at^2 * V["x:w", "x:w"])
results <- data.frame(moderator = at + mean_w, slope = slope, se = se, p = 2 * pt(abs(slope / se), df.residual(fit), lower.tail = FALSE),
                      ci_low = slope - q * se, ci_high = slope + q * se,
                      r2_change = summary(fit)$r.squared - summary(small)$r.squared)
print(results, digits = 6, row.names = FALSE)
if (!two(d$v3)) {{                                 # Johnson-Neyman: (b1 + b3 w)^2 = q^2 var(slope)
  roots <- polyroot(c(b[["x"]]^2 - q^2 * V["x", "x"], 2 * (b[["x"]] * b[["x:w"]] - q^2 * V["x", "x:w"]),
                      b[["x:w"]]^2 - q^2 * V["x:w", "x:w"]))
  jn <- sort(Re(roots[abs(Im(roots)) < 1e-8])) + mean_w
  cat("Johnson-Neyman:", jn[jn >= min(d$v3) & jn <= max(d$v3)], "\\n")
}}
"""
        return self._script_data("python", spec, ds) + f"""import statsmodels.formula.api as smf


def two(v):                                        # two categories stay 0 and 1, numbers are centred
    return v.isin([0, 1]).all()


mean_w = 0 if two(d["v3"]) else d["v3"].mean()
d["x"], d["w"] = d["v2"] - (0 if two(d["v2"]) else d["v2"].mean()), d["v3"] - mean_w
fit = smf.ols("v1 ~ x + w + x:w{c}", data=d).fit()
small = smf.ols("v1 ~ x + w{c}", data=d).fit()
print(fit.summary())
b, V, q = fit.params, fit.cov_params(), stats.t.ppf(0.5 + {level} / 2, fit.df_resid)
at = np.array([0, 1]) if two(d["v3"]) else np.array([-1, 0, 1]) * d["v3"].std()
slope = b["x"] + b["x:w"] * at
se = np.sqrt(V.loc["x", "x"] + 2 * at * V.loc["x", "x:w"] + at ** 2 * V.loc["x:w", "x:w"])
results = pd.DataFrame({{"moderator": at + mean_w, "slope": slope, "se": se, "p": 2 * stats.t.sf(abs(slope / se), fit.df_resid),
                        "ci_low": slope - q * se, "ci_high": slope + q * se, "r2_change": fit.rsquared - small.rsquared}})
print(results.to_string(index=False))
if not two(d["v3"]):                               # Johnson-Neyman: (b1 + b3 w)^2 = q^2 var(slope)
    roots = np.roots([b["x:w"] ** 2 - q ** 2 * V.loc["x:w", "x:w"], 2 * (b["x"] * b["x:w"] - q ** 2 * V.loc["x", "x:w"]),
                      b["x"] ** 2 - q ** 2 * V.loc["x", "x"]])
    jn = np.sort(roots[np.isreal(roots)].real) + mean_w
    print("Johnson-Neyman:", jn[(jn >= d["v3"].min()) & (jn <= d["v3"].max())])
"""
