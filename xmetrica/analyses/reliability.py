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

from ..i18n import R_, ntr, rnt, rt, tr
from ..results import new_result, table
from . import words
from .base import AnalysisDef, Check, Meta, Role
from .ttests import _list, _rvec
from .words import r2

LOW_ITEM = 0.30        # corrected item-total correlation below this is pointed out (a common rule of thumb)
OMEGA_WHY = {
    "two_items": R_("Omega needs at least three items."),
    "heywood": R_("Omega is not reported: the one-factor model has no proper solution for these items (a residual variance "
                  "at zero). The items may measure more than one thing, or there are too few items or cases."),
    "failed": R_("Omega is not reported: the one-factor model could not be estimated (for example, two items are copies of "
                 "each other)."),
}


def level_text(a: float) -> str:
    """Nunnally & Bernstein's (1994) conventions, worded as conventions."""
    return (rt("below the conventional minimum of .70") if a < 0.70 else
            rt("above the conventional minimum of .70") if a < 0.80 else
            rt("good by the usual conventions (.80 or higher)") if a < 0.90 else
            rt("very high (.90 or higher)"))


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
            errors.append(tr("Each item can be chosen once."))
        for n in names:
            if n in ds and ds.variable(n).type != "numeric":
                errors.append(tr("'{name}' is text; recode its answers to numbers first (Transform > Recode values).", name=n))
        if not (0.5 < float(self.options(spec).get("ci_level", 0.95)) < 1):
            errors.append(tr("Confidence level must be between 0.5 and 1 (e.g. 0.95)."))
        if not errors:
            f = ds.analysis_frame(names).dropna()
            if len(f) < 3:
                errors.append(ntr("Only {n} case answered all items; at least 3 are needed.",
                                  "Only {n} cases answered all items; at least 3 are needed.", len(f)))
            else:
                same = [n for n in names if f[n].max() == f[n].min()]
                if same:
                    errors.append(tr("{items}: all cases gave the same answer, so it says nothing about reliability. "
                                     "Leave it out.", items=", ".join(same)))
        return errors

    def _name(self, n, ds):
        return ds.variable(n).label or n if n in ds else n

    def assumptions(self, spec, ds, raw=None):
        names = spec["roles"]["items"]
        f = ds.analysis_frame(names)
        checks = []
        nominal = [self._name(n, ds) for n in names if ds.variable(n).measure == "nominal"]
        if nominal:
            checks.append(Check(rt("Measurement level"), "warn", rt(
                "{items}: measured as nominal. Items should be ordered answers (such as 1-5); change the level on the "
                "Variables page if they are.", items=_list(nominal))))
        lo, hi = f.min(), f.max()
        if (hi - lo).max() > 2 * (hi - lo).min():
            checks.append(Check(rt("Answer scales"), "warn", rt(
                "The items use quite different ranges of values, so the items with larger numbers dominate the score. Look at "
                "the standardized alpha, and check that all variables are items of this scale.")))
        if raw:
            neg = [self._name(i["name"], ds) for i in raw["items"] if i["r_drop"] is not None and i["r_drop"] < 0]
            if neg:
                checks.append(Check(rt("Direction of the items"), "warn", rt(
                    "{items}: correlates negatively with the rest of the scale. If the wording is negative, reverse the item "
                    "first (Transform > Reverse items) and use the reversed one.", items=_list(neg))))
            else:
                checks.append(Check(rt("Direction of the items"), "ok",
                                    rt("All items go in the same direction as the rest of the scale.")))
            n = raw["n"]
            checks.append(Check(rt("Number of cases"), "ok" if n >= 100 else "warn",
                                rnt("{n} case answered all items", "{n} cases answered all items", n)
                                + (f" ({rt('{n} left out', n=raw['n_missing'])})" if raw["n_missing"] else "") + "."
                                + ("" if n >= 100 else " " + rt("With fewer than about 100 cases the coefficients are "
                                                                "imprecise; look at the confidence interval."))))
            if raw["n_missing"] > 0.1 * (n + raw["n_missing"]):
                checks.append(Check(rt("Missing answers"), "warn", rt(
                    "{n} of {total} cases skipped at least one item and are not used.", n=raw["n_missing"],
                    total=n + raw["n_missing"])))
            if raw["omega_status"] in ("heywood", "failed"):
                checks.append(Check(rt("One factor"), "warn", rt(OMEGA_WHY[raw["omega_status"]])))
        checks.append(Check(rt("One thing measured"), "info", rt(
            "A high coefficient does not prove that the items measure only one thing. Analyse each scale of the questionnaire "
            "separately.")))
        if len(names) == 2:
            checks.append(Check(rt("Two items"), "info", rt(
                "For two items the Spearman-Brown coefficient is the better estimate (Eisinga et al., 2013); it is reported as "
                "well.")))
        return checks

    def build_result(self, raw, spec, ds, engine):
        level = self.options(spec)["ci_level"]
        lvl = words.percent(level)
        low, high = words.ci(level)
        res = new_result(self.id, rt(self.title), engine, raw)
        k, n = raw["k"], raw["n"]
        left = (rt("N = {n} cases with both items", n=n) if k == 2 else rt("N = {n} cases with all {k} items", n=n, k=k)) + (
            f" ({rt('{n} left out', n=raw['n_missing'])})." if raw["n_missing"] else ".")
        rows = [{"c": rt("Cronbach's alpha"), "v": raw["alpha"], "lo": raw.get("alpha_ci_low"),
                 "hi": raw.get("alpha_ci_high")},
                {"c": rt("Standardized alpha"), "v": raw["alpha_std"]}]
        if raw.get("omega") is not None:
            rows.append({"c": rt("McDonald's omega"), "v": raw["omega"]})
        if k == 2:
            rows.append({"c": rt("Spearman-Brown coefficient"), "v": raw["spearman_brown"]})
        res["tables"].append(table("reliability", rt("Reliability of the scale"),
                                   [("c", rt("Coefficient"), "text"), ("v", rt("Value"), "f3"), ("lo", low, "f3"),
                                    ("hi", high, "f3")], rows,
                                   [left + " " + rt("Feldt's confidence interval for alpha.")]
                                   + ([rt(OMEGA_WHY[raw["omega_status"]])] if raw["omega_status"] != "ok" else [])))
        cols = [("item", rt("Item"), "text"), ("mean", "M", "f2"), ("sd", "SD", "f2"),
                ("r_drop", rt("Item-total r"), "r")]
        if k > 2:
            cols.append(("alpha_drop", rt("Alpha if deleted"), "f3"))
        if raw["omega_status"] == "ok":
            cols.append(("loading", rt("Loading"), "r"))
        res["tables"].append(table("items", rt("Items"), cols,
                                   [{**i, "item": self._name(i["name"], ds)} for i in raw["items"]],
                                   [rt("Item-total r = correlation of the item with the sum of the other items.")
                                    + (" " + rt("Loading = standardized loading in the one-factor model.")
                                       if raw["omega_status"] == "ok" else "")]))
        res["tables"].append(table("scale", rt("Scale"), [
            ("k", rt("Items"), "int"), ("scale_mean", rt("M of the sum"), "f2"), ("scale_sd", rt("SD of the sum"), "f2"),
            ("mean_r", rt("Mean inter-item r"), "r"), ("min_r", rt("Lowest"), "r"), ("max_r", rt("Highest"), "r")], [raw]))
        # plain words
        a, say = raw["alpha"], res["interpretation"]
        if a is None:
            res["warnings"].append(rt("Alpha is not defined: the sum of the items does not vary."))
        else:
            stat = [rt("Cronbach's alpha") + f" = {r2(a)}", words.ci_text(level, raw["alpha_ci_low"], raw["alpha_ci_high"])]
            if a < 0:
                say.append(rt("The items do not form a scale as they are scored now ({stats}). Alpha is negative, which "
                              "usually means that some items must be reversed.", stats=words.series(stat)))
            else:
                if raw.get("omega") is not None:
                    stat.append(rt("McDonald's omega") + f" = {r2(raw['omega'])}")
                if k == 2:
                    stat.append(f"Spearman-Brown = {r2(raw['spearman_brown'])}")
                say.append(rt("The reliability of the {k} items is {level}, {stats}.", k=k, level=level_text(a),
                              stats=words.series(stat)))
        neg = [self._name(i["name"], ds) for i in raw["items"] if i["r_drop"] is not None and i["r_drop"] < 0]
        weak = [i for i in raw["items"] if i["r_drop"] is not None and 0 <= i["r_drop"] < LOW_ITEM]
        if neg:
            res["warnings"].append(rt("{items}: negative item-total correlation. Check whether the item must be reversed; "
                                      "until then the coefficients are too low.", items=_list(neg)))
        if weak:
            say.append(rt("Weakly related to the rest of the scale (item-total r below {limit}): {items}.", limit=r2(LOW_ITEM),
                          items=_list([f"{self._name(i['name'], ds)} ({r2(i['r_drop'])})" for i in weak])))
        if k > 2 and a is not None and not neg:
            better = [i for i in raw["items"] if i["alpha_drop"] is not None and i["alpha_drop"] > a + 0.01]
            if better:
                b = max(better, key=lambda i: i["alpha_drop"])
                say.append(rt("Without {item} alpha would be {alpha}. Remove an item only when its content also justifies it.",
                              item=self._name(b["name"], ds), alpha=r2(b["alpha_drop"])))
        about = {"k": k, "n": n, "level": lvl}
        res["methods"] = (
            rt("The internal consistency of the {k} items was estimated with Cronbach's alpha ({level}% confidence interval by "
               "Feldt's method) and McDonald's omega from a one-factor maximum likelihood model, using the {n} cases with "
               "answers to all items.", **about) if raw.get("omega") is not None else
            rt("The internal consistency of the {k} items was estimated with Cronbach's alpha ({level}% confidence interval by "
               "Feldt's method) and the Spearman-Brown coefficient, using the {n} cases with answers to all items.", **about)
            if k == 2 else
            rt("The internal consistency of the {k} items was estimated with Cronbach's alpha ({level}% confidence interval by "
               "Feldt's method), using the {n} cases with answers to all items.", **about))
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
