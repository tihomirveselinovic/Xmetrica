"""Reliability of a questionnaire scale: Cronbach's alpha with Feldt's exact confidence interval, McDonald's
omega (total) from a one-factor model, the statistics of the items, and Spearman-Brown for two items.

  alpha = k / (k - 1) (1 - sum of the item variances / variance of the sum of the items).
  Standardized alpha = k r / (1 + (k - 1) r), r = the mean correlation between items.
  Feldt (1965): (1 - alpha_population) / (1 - alpha) ~ F(n - 1, (n - 1)(k - 1)).
  omega = (sum l_i)^2 / ((sum l_i)^2 + sum psi_i), l and psi from the maximum likelihood one-factor model of the
  covariance matrix. Spearman-Brown (two items) = 2 r / (1 + r).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from ..results import fmt_value, new_result, table
from .base import AnalysisDef, Check, Meta, Role
from .ttests import _list, _rvec

LOW_ITEM = 0.30        # corrected item-total correlation below this is pointed out (a common rule of thumb)
OMEGA_WHY = {
    "two_items": "Omega needs at least three items.",
    "heywood": "Omega is not reported: the one-factor model has no proper solution for these items (a residual "
               "variance at zero). The items may measure more than one thing, or there are too few items or cases.",
    "failed": "Omega is not reported: the one-factor model could not be estimated (for example, two items are "
              "copies of each other).",
}


def level_text(a: float) -> str:
    """Nunnally & Bernstein's (1994) conventions, worded as conventions."""
    return ("below the conventional minimum of .70" if a < 0.70 else
            "above the conventional minimum of .70" if a < 0.80 else
            "good by the usual conventions (.80 or higher)" if a < 0.90 else
            "very high (.90 or higher)")


class Reliability(AnalysisDef):
    needs_engine_for_checks = True

    def __init__(self):
        super().__init__(
            id="reliability", title="Scale reliability", question="scale", version=1, since="1.1",
            roles=[Role("items", "Items", ("ordinal", "scale"), 2, None,
                        "The items of one scale, all scored in the same direction")],
            defaults={"ci_level": 0.95},
            tolerances={"alpha_ci_low": 1e-7, "alpha_ci_high": 1e-7},
            meta=Meta(
                purpose="Measures how consistently the items of a questionnaire scale measure the same thing, "
                        "before a score is made from them.",
                hypotheses=["No hypothesis is tested; the coefficients are estimates with a confidence interval."],
                assumptions=["All items are scored in the same direction. Xmetrica points out items that correlate "
                             "negatively with the rest of the scale; reverse them first.",
                             "The items measure one thing (one factor). Reliability does not prove this.",
                             "Independent observations (design, not checked).",
                             "Alpha equals the reliability only when all items reflect the common factor equally "
                             "strongly; otherwise it is too low, and omega is the better estimate.",
                             "Feldt's interval assumes approximately normal scores."],
                statistics=["Cronbach's alpha and the standardized alpha", "McDonald's omega (three or more items)",
                            "Spearman-Brown coefficient (two items)",
                            "for each item: mean, SD, corrected item-total correlation, alpha if the item is "
                            "deleted, standardized loading", "mean, SD and range of the inter-item correlations"],
                effect_size="The coefficients themselves (0 to 1; alpha can be negative when items are scored in "
                            "opposite directions).",
                intervals="Feldt's exact interval for alpha, 95% by default (option ci_level). Omega is given "
                          "without an interval.",
                missing="Only cases that answered all items; the number left out is reported.",
                interpretation=["Alpha of .70 is the conventional minimum, .80 good, .90 very high (Nunnally & "
                                "Bernstein, 1994). These are conventions, not tests.",
                                "Items with a corrected item-total correlation below .30 are pointed out."],
                validation=["the psych package in R: alpha, standardized alpha, Feldt's interval, item statistics "
                            "(bfi and attitude data)",
                            "omega against a one-factor model in lavaan (attitude data)",
                            "exact rational arithmetic for alpha", "R = Python, also for negative alpha, two items "
                            "and models without a proper solution",
                            "scripts with base R (factanal) and SciPy reproduce the numbers"],
                references=["Cronbach, L. J. (1951). Psychometrika, 16, 297-334.",
                            "Feldt, L. S. (1965). Psychometrika, 30, 357-370.",
                            "McDonald, R. P. (1999). Test theory: A unified treatment.",
                            "Nunnally, J. C., & Bernstein, I. H. (1994). Psychometric theory (3rd ed.).",
                            "Eisinga, R., te Grotenhuis, M., & Pelzer, B. (2013). International Journal of Public "
                            "Health, 58, 637-642."]))

    def validate(self, spec, ds):
        errors = super().validate(spec, ds)
        names = spec.get("roles", {}).get("items", [])
        if len(set(names)) != len(names):
            errors.append("Each item can be chosen once.")
        for n in names:
            if n in ds and ds.variable(n).type != "numeric":
                errors.append(f"'{n}' is text; recode its answers to numbers first (Transform > Recode values).")
        if not (0.5 < float(self.options(spec).get("ci_level", 0.95)) < 1):
            errors.append("Confidence level must be between 0.5 and 1.")
        if not errors:
            f = ds.analysis_frame(names).dropna()
            if len(f) < 3:
                errors.append(f"Only {len(f)} case(s) answered all items; at least 3 are needed.")
            else:
                same = [n for n in names if f[n].max() == f[n].min()]
                if same:
                    errors.append(f"{_list(same)}: all cases gave the same answer, so it says nothing about "
                                  "reliability. Leave it out.")
        return errors

    def _name(self, n, ds):
        return ds.variable(n).label or n if n in ds else n

    def assumptions(self, spec, ds, raw=None):
        names = spec["roles"]["items"]
        f = ds.analysis_frame(names)
        checks = []
        nominal = [self._name(n, ds) for n in names if ds.variable(n).measure == "nominal"]
        if nominal:
            checks.append(Check("Measurement level", "warn", f"{_list(nominal)}: measured as nominal. Items should be "
                                "ordered answers (such as 1-5); change the level on the Variables page if they are."))
        lo, hi = f.min(), f.max()
        if (hi - lo).max() > 2 * (hi - lo).min():
            checks.append(Check("Answer scales", "warn", "The items use quite different ranges of values, so the items "
                                "with larger numbers dominate the score. Look at the standardized alpha, and check "
                                "that all variables are items of this scale."))
        if raw:
            neg = [self._name(i["name"], ds) for i in raw["items"] if i["r_drop"] is not None and i["r_drop"] < 0]
            if neg:
                checks.append(Check("Direction of the items", "warn", f"{_list(neg)}: correlates negatively with the "
                                    "rest of the scale. If the wording is negative, reverse the item first (Transform "
                                    "> Reverse items) and use the reversed one."))
            else:
                checks.append(Check("Direction of the items", "ok", "All items go in the same direction as the rest "
                                    "of the scale."))
            n = raw["n"]
            checks.append(Check("Number of cases", "ok" if n >= 100 else "warn", f"{n} cases answered all items"
                                + (f" ({raw['n_missing']} left out)" if raw["n_missing"] else "") + "."
                                + ("" if n >= 100 else " With fewer than about 100 cases the coefficients are "
                                   "imprecise; look at the confidence interval.")))
            if raw["n_missing"] > 0.1 * (n + raw["n_missing"]):
                checks.append(Check("Missing answers", "warn", f"{raw['n_missing']} of {n + raw['n_missing']} cases "
                                    "skipped at least one item and are not used."))
            if raw["omega_status"] in ("heywood", "failed"):
                checks.append(Check("One factor", "warn", OMEGA_WHY[raw["omega_status"]]))
        checks.append(Check("One thing measured", "info", "A high coefficient does not prove that the items measure "
                            "only one thing. Analyse each scale of the questionnaire separately."))
        if len(names) == 2:
            checks.append(Check("Two items", "info", "For two items the Spearman-Brown coefficient is the better "
                                "estimate (Eisinga et al., 2013); it is reported as well."))
        return checks

    def build_result(self, raw, spec, ds, engine):
        lvl = int(round(float(self.options(spec)["ci_level"]) * 100))
        res = new_result(self.id, self.title, engine, raw)
        k, n = raw["k"], raw["n"]
        left = f"N = {n} cases with {'both' if k == 2 else f'all {k}'} items" + (f" ({raw['n_missing']} left out)." if raw["n_missing"] else ".")
        rows = [{"c": "Cronbach's alpha", "v": raw["alpha"], "lo": raw.get("alpha_ci_low"),
                 "hi": raw.get("alpha_ci_high")},
                {"c": "Standardized alpha", "v": raw["alpha_std"]}]
        if raw.get("omega") is not None:
            rows.append({"c": "McDonald's omega", "v": raw["omega"]})
        if k == 2:
            rows.append({"c": "Spearman-Brown coefficient", "v": raw["spearman_brown"]})
        res["tables"].append(table("reliability", "Reliability of the scale",
                                   [("c", "Coefficient", "text"), ("v", "Value", "f3"), ("lo", f"{lvl}% CI lower", "f3"),
                                    ("hi", f"{lvl}% CI upper", "f3")], rows,
                                   [left + " Feldt's confidence interval for alpha."]
                                   + ([OMEGA_WHY[raw["omega_status"]]] if raw["omega_status"] != "ok" else [])))
        cols = [("item", "Item", "text"), ("mean", "M", "f2"), ("sd", "SD", "f2"),
                ("r_drop", "Item-total r", "r")]
        if k > 2:
            cols.append(("alpha_drop", "Alpha if deleted", "f3"))
        if raw["omega_status"] == "ok":
            cols.append(("loading", "Loading", "r"))
        res["tables"].append(table("items", "Items", cols,
                                   [{**i, "item": self._name(i["name"], ds)} for i in raw["items"]],
                                   ["Item-total r = correlation of the item with the sum of the other items."
                                    + (" Loading = standardized loading in the one-factor model."
                                       if raw["omega_status"] == "ok" else "")]))
        res["tables"].append(table("scale", "Scale", [
            ("k", "Items", "int"), ("scale_mean", "M of the sum", "f2"), ("scale_sd", "SD of the sum", "f2"),
            ("mean_r", "Mean inter-item r", "r"), ("min_r", "Lowest", "r"), ("max_r", "Highest", "r")], [raw]))
        # plain words
        a, say = raw["alpha"], res["interpretation"]
        if a is None:
            res["warnings"].append("Alpha is not defined: the sum of the items does not vary.")
        else:
            ci = f", {lvl}% CI [{fmt_value(raw['alpha_ci_low'], 'r')}, {fmt_value(raw['alpha_ci_high'], 'r')}]"
            stat = f"Cronbach's alpha = {fmt_value(a, 'r')}{ci}"
            om = f", McDonald's omega = {fmt_value(raw['omega'], 'r')}" if raw.get("omega") is not None else ""
            sb = f", Spearman-Brown = {fmt_value(raw['spearman_brown'], 'r')}" if k == 2 else ""
            if a < 0:
                say.append(f"The items do not form a scale as they are scored now ({stat}). Alpha is negative, which "
                           "usually means that some items must be reversed.")
            else:
                say.append(f"The reliability of the {k} items is {level_text(a)}, {stat}{om}{sb}.")
        neg = [self._name(i["name"], ds) for i in raw["items"] if i["r_drop"] is not None and i["r_drop"] < 0]
        low = [i for i in raw["items"] if i["r_drop"] is not None and 0 <= i["r_drop"] < LOW_ITEM]
        if neg:
            res["warnings"].append(f"{_list(neg)}: negative item-total correlation. Check whether the item must be "
                                   "reversed; until then the coefficients are too low.")
        if low:
            say.append(f"Weakly related to the rest of the scale (item-total r below {fmt_value(LOW_ITEM, 'r')}): "
                       + _list([f"{self._name(i['name'], ds)} ({fmt_value(i['r_drop'], 'r')})" for i in low]) + ".")
        if k > 2 and a is not None and not neg:
            better = [i for i in raw["items"] if i["alpha_drop"] is not None and i["alpha_drop"] > a + 0.01]
            if better:
                b = max(better, key=lambda i: i["alpha_drop"])
                say.append(f"Without {self._name(b['name'], ds)} alpha would be {fmt_value(b['alpha_drop'], 'r')}. Remove "
                           "an item only when its content also justifies it.")
        res["methods"] = (f"The internal consistency of the {k} items was estimated with Cronbach's alpha ({lvl}% "
                          "confidence interval by Feldt's method)"
                          + (" and McDonald's omega from a one-factor maximum likelihood model"
                             if raw.get("omega") is not None else "")
                          + (" and the Spearman-Brown coefficient" if k == 2 else "")
                          + f", using the {n} cases with answers to all items.")
        return res

    def script_body(self, language, spec):
        cols = spec["roles"]["items"]
        level = float(self.options(spec)["ci_level"])
        if language == "r":
            return f"""items <- {_rvec(cols)}
d <- data[complete.cases(data[, items]), items]
n <- nrow(d); k <- ncol(d)
C <- cov(d); R <- cor(d)
alpha_of <- function(C) nrow(C) / (nrow(C) - 1) * (1 - sum(diag(C)) / sum(C))
alpha <- alpha_of(C)
r_mean <- mean(R[upper.tri(R)])
omega <- NA
if (k > 2) {{                                    # one-factor maximum likelihood model
  f <- factanal(covmat = R, factors = 1, rotation = "none", control = list(opt = list(factr = 10)))
  if (min(f$uniquenesses) > 0.00501) {{          # otherwise the model has no proper solution
    s <- sqrt(diag(C))
    common <- sum(as.numeric(f$loadings) * s)^2
    omega <- common / (common + sum(f$uniquenesses * s^2))
  }}
}}
results <- data.frame(n = n, k = k, alpha = alpha,
  alpha_ci_low = 1 - (1 - alpha) * qf((1 + {level}) / 2, n - 1, (n - 1) * (k - 1)),     # Feldt
  alpha_ci_high = 1 - (1 - alpha) * qf((1 - {level}) / 2, n - 1, (n - 1) * (k - 1)),
  alpha_std = k * r_mean / (1 + (k - 1) * r_mean), omega = omega,
  spearman_brown = if (k == 2) 2 * R[1, 2] / (1 + R[1, 2]) else NA)
item_table <- data.frame(item = items, mean = colMeans(d), sd = sapply(d, sd),
  r_drop = sapply(items, function(i) cor(d[[i]], rowSums(d[, setdiff(items, i), drop = FALSE]))),
  alpha_drop = sapply(items, function(i) if (k > 2) alpha_of(C[setdiff(items, i), setdiff(items, i)]) else NA))
print(results, digits = 4, row.names = FALSE)
print(item_table, digits = 4, row.names = FALSE)
"""
        return f"""from scipy.optimize import minimize
items = {cols!r}
d = data[items].apply(pd.to_numeric, errors="coerce").dropna()
n, k = d.shape
C, R = d.cov().to_numpy(), d.corr().to_numpy()


def alpha_of(C):
    k = len(C)
    return k / (k - 1) * (1 - np.trace(C) / C.sum())


alpha = alpha_of(C)
r_mean = R[np.triu_indices(k, 1)].mean()
omega = np.nan
if k > 2:                                       # one-factor maximum likelihood model
    def misfit(p):
        S = np.outer(p[:k], p[:k]) + np.diag(p[k:])
        W = np.linalg.inv(S)
        G = W @ (S - R) @ W
        return np.linalg.slogdet(S)[1] + np.trace(W @ R), np.r_[2 * G @ p[:k], np.diag(G)]
    first = np.linalg.eigh(R)[1][:, -1]
    start = np.r_[0.7 * first / np.abs(first).max() * np.sign(first.sum() or 1), np.full(k, 0.5)]
    f = minimize(misfit, start, jac=True, method="L-BFGS-B", bounds=[(None, None)] * k + [(0.005, None)] * k,
                 options={{"ftol": 1e-15, "gtol": 1e-10, "maxiter": 5000}})
    if f.x[k:].min() > 0.00501:                  # otherwise the model has no proper solution
        s = np.sqrt(np.diag(C))
        common = (f.x[:k] * s).sum() ** 2
        omega = common / (common + (f.x[k:] * s ** 2).sum())
df1, df2 = n - 1, (n - 1) * (k - 1)
results = pd.DataFrame([{{
    "n": n, "k": k, "alpha": alpha,
    "alpha_ci_low": 1 - (1 - alpha) * stats.f.ppf((1 + {level}) / 2, df1, df2),      # Feldt
    "alpha_ci_high": 1 - (1 - alpha) * stats.f.ppf((1 - {level}) / 2, df1, df2),
    "alpha_std": k * r_mean / (1 + (k - 1) * r_mean), "omega": omega,
    "spearman_brown": 2 * R[0, 1] / (1 + R[0, 1]) if k == 2 else np.nan}}])
item_table = pd.DataFrame([{{
    "item": i, "mean": d[i].mean(), "sd": d[i].std(), "r_drop": d[i].corr(d.drop(columns=i).sum(axis=1)),
    "alpha_drop": alpha_of(d.drop(columns=i).cov().to_numpy()) if k > 2 else np.nan}} for i in items])
with pd.option_context("display.max_columns", None, "display.width", 200):
    print(results.to_string(index=False))
    print(item_table.to_string(index=False))
"""
