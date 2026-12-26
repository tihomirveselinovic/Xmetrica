"""Exploratory factor analysis of questionnaire items.

  Number of factors: parallel analysis (Horn, 1965) with the 95th percentile of random eigenvalues.
  Extraction: principal axis factoring iterated to convergence, or maximum likelihood.
  Rotation: direct oblimin (delta = 0) or varimax, both with Kaiser normalisation.
  Correlations: Pearson, or polychoric for items with a few ordered answers.
  Factor scores: regression method (Thurstone).

The numbers come from the engines (engines/factor.py, engines/r/engine.R).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from ..results import fmt_value, new_result, table
from .base import AnalysisDef, Check, Meta, Role
from .ttests import _list, _rvec

MOST_ANSWERS = 10          # polychoric correlations: at most this many different answers per item
METHODS = {"paf": "principal axis factoring", "ml": "maximum likelihood"}
ROTATIONS = {"oblimin": "direct oblimin", "varimax": "varimax", "none": "none"}
NO_SOLUTION = {
    "heywood": "With {q} there is no proper solution: the unique variance of an item goes to zero (a Heywood case).",
    "failed": "With {q} no solution was found; the items do not hold that many factors.",
}
ADVICE = " Choose fewer factors, the other extraction method, or leave out an item that is almost a copy of another."


def kmo_word(x: float) -> str:
    """Kaiser's (1974) steps in plain words."""
    return ("unacceptable" if x < 0.5 else "poor" if x < 0.6 else "mediocre" if x < 0.7 else
            "acceptable" if x < 0.8 else "good" if x < 0.9 else "excellent")


def _factors(q: int) -> str:
    return "1 factor" if q == 1 else f"{q} factors"


def factor_items(raw: dict, cutoff: float) -> list[list[tuple[str, float]]]:
    """For each factor the (item, loading) pairs that belong to it: the largest loading of the item is on this
    factor and reaches the cut-off; strongest first."""
    out = [[] for _ in range(raw["n_factors"])]
    for it in raw["items"]:
        j = max(range(len(out)), key=lambda f: abs(it["loadings"][f]))
        if abs(it["loadings"][j]) >= cutoff:
            out[j].append((it["name"], it["loadings"][j]))
    return [sorted(f, key=lambda p: -abs(p[1])) for f in out]


class FactorAnalysis(AnalysisDef):
    needs_engine_for_checks = True

    def __init__(self):
        super().__init__(
            id="factor", title="Exploratory factor analysis", question="scale", version=1, since="1.2",
            roles=[Role("items", "Items", ("ordinal", "scale"), 3, None, "The items of the questionnaire, or of a part of it")],
            defaults={"n_factors": None, "extraction": "paf", "rotation": "oblimin", "correlation": "pearson",
                      "cutoff": 0.30},
            tolerances={k: 1e-6 for k in ("loadings", "structure", "weights", "phi", "h2", "ss", "share", "score_r2",
                                          "random_mean", "random_high", "rmsr")},
            meta=Meta(
                purpose="Finds out how many different things (factors) the items of a questionnaire measure, and which "
                        "items belong together.",
                hypotheses=["Bartlett's test - H0: the items are not correlated at all.",
                            "Maximum likelihood, test of fit - H0: the chosen number of factors is enough."],
                assumptions=["The items are related: KMO of at least .50 (better .70) and a significant Bartlett test. "
                             "Checked.",
                             "Enough cases: Xmetrica warns below 100 cases or 5 cases per item.",
                             "Relationships between items are linear. For items with a few ordered answers, polychoric "
                             "correlations can be chosen.",
                             "Maximum likelihood also assumes normally distributed items (for its test of fit); "
                             "principal axis factoring does not."],
                statistics=["Kaiser-Meyer-Olkin measure (KMO), overall and for each item, and Bartlett's test of "
                            "sphericity", "eigenvalues with those of random data (parallel analysis) and a scree plot",
                            "rotated loadings, communalities, variance explained, correlations of the factors, "
                            "structure matrix", "root mean square of the residual correlations (RMSR); for maximum "
                            "likelihood also chi-square, RMSEA and TLI", "factor scores (regression method), saved "
                            "as new variables"],
                effect_size="Loadings and communalities; the share of the variance of the items that the factors explain.",
                intervals="None.",
                missing="Only cases that answered all items; the number left out is reported.",
                interpretation=["KMO: below .50 unacceptable, .50 poor, .60 mediocre, .70 acceptable, .80 good, .90 "
                                "excellent (after Kaiser, 1974). These are conventions, not tests.",
                                "Number of factors: factors are kept while their eigenvalue is larger than the 95th "
                                "percentile of the eigenvalues of 500 random data sets of the same size (Horn, 1965; "
                                "Glorfeld, 1995). The user can choose another number.",
                                "An item belongs to the factor on which its loading is largest, if it reaches the "
                                "cut-off (.30 by default, option cutoff)."],
                validation=["stats::factanal, psych and GPArotation in R (bfi data: 25 items, 2436 cases)",
                            "principal axis factoring against a plain iteration to convergence",
                            "polychoric correlations against direct maximisation of the likelihood",
                            "parallel analysis against simulated raw data", "R = Python to about 12 digits",
                            "scripts with other algorithms (factanal, GPArotation, SciPy) reproduce the loadings"],
                references=["Horn, J. L. (1965). Psychometrika, 30, 179-185.",
                            "Glorfeld, L. W. (1995). Educational and Psychological Measurement, 55, 377-393.",
                            "Kaiser, H. F. (1974). Psychometrika, 39, 31-36.",
                            "Joreskog, K. G. (1967). Psychometrika, 32, 443-482.",
                            "Jennrich, R. I. (2002). Psychometrika, 67, 7-19.",
                            "Olsson, U. (1979). Psychometrika, 44, 443-460.",
                            "Fabrigar, L. R., Wegener, D. T., MacCallum, R. C., & Strahan, E. J. (1999). Psychological "
                            "Methods, 4, 272-299."]))

    # ---------------------------------------------------------------- specification
    @staticmethod
    def most_factors(k: int) -> int:
        """The largest number of factors that k items can identify."""
        return max(q for q in range(k) if (k - q) ** 2 - (k + q) >= 0) if k > 2 else 0

    def validate(self, spec, ds):
        errors = super().validate(spec, ds)
        names = spec.get("roles", {}).get("items", [])
        o = self.options(spec)
        if len(set(names)) != len(names):
            errors.append("Each item can be chosen once.")
        for n in names:
            if n in ds and ds.variable(n).type != "numeric":
                errors.append(f"'{n}' is text; recode its answers to numbers first (Transform > Recode values).")
        for key, allowed in (("extraction", METHODS), ("rotation", ROTATIONS), ("correlation", ("pearson", "polychoric"))):
            if o[key] not in allowed:
                errors.append(f"Unknown {key} '{o[key]}'.")
        try:
            if not 0 <= float(o["cutoff"]) < 1:
                errors.append("The cut-off for loadings must be at least 0 and below 1.")
        except (TypeError, ValueError):
            errors.append("The cut-off for loadings must be a number.")
        q = o["n_factors"]
        if q is not None and (isinstance(q, bool) or not isinstance(q, (int, float)) or q != int(q) or q < 1):
            errors.append("The number of factors must be a whole number of at least 1.")
        elif q is not None and len(names) >= 3 and q > self.most_factors(len(names)):
            errors.append(f"{len(names)} items can hold at most {_factors(self.most_factors(len(names)))}.")
        if not errors:
            f = ds.analysis_frame(names).dropna()
            if len(f) <= len(names):
                errors.append(f"Only {len(f)} case(s) answered all items; more cases than items are needed.")
            else:
                same = [n for n in names if f[n].max() == f[n].min()]
                if same:
                    errors.append(f"{_list(same)}: all cases gave the same answer. Leave it out.")
                many = [n for n in names if f[n].nunique() > MOST_ANSWERS]
                if o["correlation"] == "polychoric" and many:
                    errors.append(f"{_list(many)}: more than {MOST_ANSWERS} different values. Polychoric correlations are "
                                  "for items with a few ordered answers; use Pearson correlations.")
        return errors

    def _name(self, n, ds):
        return ds.variable(n).label or n if n in ds else n

    # ---------------------------------------------------------------- step 4
    def assumptions(self, spec, ds, raw=None):
        names, o = spec["roles"]["items"], self.options(spec)
        checks = []
        nominal = [self._name(n, ds) for n in names if ds.variable(n).measure == "nominal"]
        if nominal:
            checks.append(Check("Measurement level", "warn", f"{_list(nominal)}: measured as nominal. Items should be "
                                "ordered answers (such as 1-5); change the level on the Variables page if they are."))
        if raw:
            n, k = raw["n"], raw["k"]
            checks.append(Check("Are the items related?", "ok" if raw["kmo"] >= 0.6 else "warn",
                                f"KMO = {fmt_value(raw['kmo'], 'r')}, {kmo_word(raw['kmo'])}"
                                + ("." if raw["kmo"] >= 0.6 else "; factor analysis may not be useful for these items.")))
            low = [self._name(i["name"], ds) for i in raw["items"] if i["msa"] < 0.5]
            if low:
                checks.append(Check("Items that do not fit", "warn", f"{_list(low)}: KMO of the item below .50. It shares "
                                    "little with the other items; consider leaving it out."))
            p = raw["bartlett_p"]
            checks.append(Check("Bartlett's test", "ok" if p < 0.05 else "warn",
                                f"chi2({int(raw['bartlett_df'])}) = {raw['bartlett_chi2']:.2f}, p "
                                + (fmt_value(p, "p") if p < 0.001 else "= " + fmt_value(p, "p"))
                                + (". The items are correlated." if p < 0.05 else ". There is no evidence that the items "
                                   "are correlated at all.")))
            few = n < 100 or n < 5 * k
            checks.append(Check("Number of cases", "warn" if few else "ok", f"{n} cases answered all {k} items"
                                + (f" ({raw['n_missing']} left out)" if raw["n_missing"] else "") + f", {n / k:.0f} per item."
                                + (" With fewer than 100 cases or 5 per item the solution may look different in another "
                                   "sample." if few else "")))
            if raw["n_missing"] > 0.1 * (n + raw["n_missing"]):
                checks.append(Check("Missing answers", "warn", f"{raw['n_missing']} of {n + raw['n_missing']} cases "
                                    "skipped at least one item and are not used."))
            checks.append(Check("Number of factors", "info" if raw["suggested"] else "warn",
                                (f"Parallel analysis suggests {_factors(raw['suggested'])}." if raw["suggested"] else
                                 "Parallel analysis finds no factor: the items are hardly more related than random numbers.")
                                + (f" You chose {o['n_factors']}." if o["n_factors"] else "")))
            if raw["status"] != "ok":
                checks.append(Check("Solution", "warn", NO_SOLUTION[raw["status"]].format(q=_factors(raw["n_factors"])) + ADVICE))
        f = ds.analysis_frame(names)
        if o["correlation"] == "pearson" and max(f[n].nunique() for n in names) <= 5:
            checks.append(Check("Few answers per item", "info", "The items have five or fewer different answers. Polychoric "
                                "correlations (step 3) treat them as ordered categories; compare the two solutions."))
        if o["extraction"] == "ml":
            checks.append(Check("Normal distribution", "info", "The test of fit of maximum likelihood assumes normally "
                                "distributed items; with many cases it is significant even for good solutions."))
        return checks

    # ---------------------------------------------------------------- result
    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        res = new_result(self.id, self.title, engine, raw)
        n, k, q, cut = raw["n"], raw["k"], raw["n_factors"], float(o["cutoff"])
        poly = o["correlation"] == "polychoric"
        say, warn, tables = res["interpretation"], res["warnings"], res["tables"]
        left = f"N = {n} cases with all {k} items" + (f" ({raw['n_missing']} left out)." if raw["n_missing"] else ".")
        tables.append(table("suitability", "Suitability of the items", [
            ("kmo", "KMO", "f3"), ("bartlett_chi2", "Bartlett's chi2", "f2"), ("bartlett_df", "df", "int"),
            ("bartlett_p", "p", "p")], [raw], [left + (" Polychoric correlations." if poly else "")]))
        eigen = table("eigen", "Eigenvalues and parallel analysis", [
            ("f", "Factor", "int"), ("value", "Eigenvalue", "f3"), ("share", "% of variance", "f1"),
            ("random_mean", "Random data: mean", "f3"), ("random_high", "95th percentile", "f3")],
            [{**e, "f": i, "share": 100 * e["value"] / k} for i, e in enumerate(raw["eigen"], 1)],
            ["A factor is kept while its eigenvalue is above the 95th percentile of the eigenvalues of 500 random data "
             "sets of the same size." + (" Eigenvalues of the Pearson correlations." if poly else "")])
        good = raw["kmo"] >= 0.6 and raw["bartlett_p"] < 0.05
        p = raw["bartlett_p"]
        say.append(f"The items are {'suitable' if good else 'hardly suitable'} for factor analysis: KMO = "
                   f"{fmt_value(raw['kmo'], 'r')} ({kmo_word(raw['kmo'])}), Bartlett's chi2({int(raw['bartlett_df'])}) = "
                   f"{raw['bartlett_chi2']:.2f}, p {'' if p < 0.001 else '= '}{fmt_value(p, 'p')}.")
        sug = raw["suggested"]
        if raw["status"] != "ok":
            warn.append(NO_SOLUTION[raw["status"]].format(q=_factors(q)) + ADVICE)
            say.append(f"Parallel analysis suggests {_factors(sug)}." if sug else "Parallel analysis finds no factor.")
            tables.append(eigen)
            tables.append(self._item_table(raw, ds))
            res["methods"] = ""
            return res
        # ---- loadings
        order = {name: (j, -abs(v)) for j, f in enumerate(factor_items(raw, 0.0)) for name, v in f}
        rows = []
        for it in sorted(raw["items"], key=lambda i: order[i["name"]]):
            rows.append({"item": self._name(it["name"], ds), "h2": it["h2"],
                         **{f"f{j}": v if abs(v) >= cut else None for j, v in enumerate(it["loadings"])}})
        fcols = [(f"f{j}", f"Factor {j + 1}", "r") for j in range(q)]
        oblique = raw.get("phi") is not None
        title = ("Factor loadings" if q == 1 or o["rotation"] == "none" else
                 "Rotated factor loadings (pattern matrix)" if oblique else "Rotated factor loadings")
        how = f"Extraction: {METHODS[o['extraction']]}" + (
            f"; rotation: {ROTATIONS[o['rotation']]} with Kaiser normalization." if q > 1 and o["rotation"] != "none" else ".")
        tables.append(table("loadings", title, [("item", "Item", "text")] + fcols + [("h2", "Communality", "f2")], rows,
                            [how + (f" Loadings below {fmt_value(cut, 'r')} are not shown." if cut > 0 else "")
                             + " Items are sorted by factor and size of the loading."]))
        total, rows = 0.0, []
        for j, f in enumerate(raw["factors"]):
            total += f["share"]
            rows.append({"f": f"Factor {j + 1}", "ss": f["ss"], "share": 100 * f["share"], "cum": 100 * total,
                         "r2": raw["score_r2"][j]})
        tables.append(table("variance", "Variance explained", [
            ("f", "Factor", "text"), ("ss", "Sum of squared loadings", "f2"), ("share", "% of variance", "f1"),
            ("cum", "Cumulative %", "f1"), ("r2", "R2 of the scores", "f2")], rows,
            [("The factors are correlated; the variance they share is divided between them. " if oblique else "")
             + "R2 of the scores = how well factor scores represent the factor (1 = perfectly)."]))
        if oblique:
            tables.append(table("phi", "Correlations of the factors", [("f", "Factor", "text")] + fcols,
                                [{"f": f"Factor {i + 1}", **{f"f{j}": r[j] for j in range(i + 1)}}
                                 for i, r in enumerate(raw["phi"])]))
        fit = [("rmsr", "RMSR", "f3"), ("large", "Residuals above .05 (%)", "f1")]
        row = {**raw, "large": 100 * raw["large_residuals"] / raw["n_residuals"]}
        if raw.get("chi2") is not None:
            fit = [("chi2", "chi2", "f2"), ("df", "df", "int"), ("p", "p", "p"), ("rmsea", "RMSEA", "f3"),
                   ("tli", "TLI", "f3")] + fit
        tables.append(table("fit", "Fit of the solution", fit, [row],
                            ["RMSR = root mean square of the residual correlations; small values mean that the factors "
                             "reproduce the correlations well."
                             + (" chi2 with Bartlett's correction; RMSEA and TLI are computed from it."
                                if raw.get("chi2") is not None else "")]))
        tables.append(eigen)
        if oblique:
            tables.append(table("structure", "Structure matrix", [("item", "Item", "text")] + fcols,
                                [{"item": self._name(it["name"], ds), **{f"f{j}": v for j, v in enumerate(it["structure"])}}
                                 for it in sorted(raw["items"], key=lambda i: order[i["name"]])],
                                ["Correlations of the items with the factors."]))
        tables.append(self._item_table(raw, ds))
        # ---- plain words
        share = f"{100 * total:.1f}% of the variance of the items"
        does = "explains" if q == 1 else "together explain"
        if o["n_factors"] is None and sug == q:
            say.append(f"Parallel analysis suggests {_factors(q)}, which {does} {share}.")
        elif o["n_factors"] is None and sug == 0:
            say.append(f"Parallel analysis finds no factor in these items. For information, 1 factor is shown; it explains {share}.")
            warn.append("The items are hardly more related than random numbers; do not interpret the factor.")
        elif o["n_factors"] is None:
            say.append(f"{_factors(q)} {does} {share}.")
            warn.append(f"Parallel analysis suggests {_factors(sug)}, but that number has no proper solution for these "
                        f"items, so {_factors(q)} {'is' if q == 1 else 'are'} shown.")
        else:
            say.append(f"The chosen {_factors(q)} {does} {share}"
                       + (f"; parallel analysis suggests {sug or 'none'}." if sug != q else ", as parallel analysis suggests."))
        show = max(cut, 0.10)
        groups = factor_items(raw, show)
        for j, g in enumerate(groups):
            if not g:
                say.append(f"Factor {j + 1}: no item has its largest loading here.")
                continue
            names = [f"{self._name(a, ds)} ({fmt_value(v, 'r')})" for a, v in g[:8]]
            more = f" and {len(g) - 8} more" if len(g) > 8 else ""
            say.append(f"Factor {j + 1}: {_list(names) if not more else ', '.join(names) + more}.")
        cross = [self._name(i["name"], ds) for i in raw["items"] if sum(abs(v) >= show for v in i["loadings"]) > 1]
        none = [self._name(i["name"], ds) for i in raw["items"] if max(abs(v) for v in i["loadings"]) < show]
        if cross:
            say.append(f"Loads on more than one factor: {_list(cross)}.")
        if none:
            say.append(f"Belongs to no factor (all loadings below {fmt_value(show, 'r')}): {_list(none)}.")
        if oblique and q > 1:
            v, a, b = max(((raw["phi"][i][j], j + 1, i + 1) for i in range(q) for j in range(i)), key=lambda t: abs(t[0]))
            say.append(f"The strongest correlation is between factors {a} and {b}, r = {fmt_value(v, 'r')}."
                       if q > 2 else f"The two factors correlate, r = {fmt_value(v, 'r')}.")
        small = [j + 1 for j, g in enumerate(groups) if len(g) < 3]
        if small and q > 1:
            warn.append(f"Fewer than three items on {'factor' if len(small) == 1 else 'factors'} "
                        f"{_list([str(s) for s in small])}; such a factor is weak and may not come back in another sample.")
        # ---- methods
        res["methods"] = (
            f"The {k} items were examined with an exploratory factor analysis ({METHODS[o['extraction']]}"
            + (" of the polychoric correlations" if poly else "")
            + (f", {ROTATIONS[o['rotation']]} rotation with Kaiser normalization" if q > 1 and o["rotation"] != "none" else "")
            + f"), using the {n} cases with answers to all items. The suitability of the items was checked with the "
              "Kaiser-Meyer-Olkin measure and Bartlett's test. "
            + ("The number of factors was determined by parallel analysis (500 random data sets, 95th percentile)."
               if o["n_factors"] is None and sug == q else
               f"{q} factor{'s were' if q > 1 else ' was'} extracted; parallel analysis (500 random data sets, 95th percentile) "
               f"suggested {sug or 'none'}."))
        return res

    def _item_table(self, raw, ds):
        return table("items", "Items", [("item", "Item", "text"), ("mean", "M", "f2"), ("sd", "SD", "f2"),
                                        ("msa", "KMO of the item", "f3")],
                     [{**i, "item": self._name(i["name"], ds)} for i in raw["items"]])

    # ---------------------------------------------------------------- scripts
    script_needs_data = True

    def script_body(self, language, spec, ds=None):
        o = self.options(spec)
        cols = spec["roles"]["items"]
        q = o["n_factors"]
        return (_script_r if language == "r" else _script_python)(cols, o, q)


def _script_r(cols, o, q):
    poly, ml, rot = o["correlation"] == "polychoric", o["extraction"] == "ml", o["rotation"]
    need = (["polycor"] if poly else []) + (["GPArotation"] if rot == "oblimin" else [])
    s = f"# Packages used besides base R: {', '.join(need)}  (install.packages once)\n" if need else ""
    s += f"""items <- {_rvec(cols)}
d <- as.matrix(data[complete.cases(data[, items]), items])
n <- nrow(d); k <- ncol(d)
pearson <- cor(d)
"""
    s += """R <- diag(k)                                    # polychoric correlations
for (i in 2:k) for (j in 1:(i - 1)) R[i, j] <- R[j, i] <- polycor::polychor(d[, i], d[, j])
""" if poly else "R <- pearson\n"
    s += """
# suitability: KMO and Bartlett's test
P <- cov2cor(solve(R)); r2 <- sum(R[upper.tri(R)]^2); p2 <- sum(P[upper.tri(P)]^2)
chi2 <- -(n - 1 - (2 * k + 5) / 6) * as.numeric(determinant(R)$modulus)
cat("KMO =", r2 / (r2 + p2), " Bartlett chi2 =", chi2, " df =", k * (k - 1) / 2,
    " p =", pchisq(chi2, k * (k - 1) / 2, lower.tail = FALSE), "\\n")

# parallel analysis with simulated data (random: the limits differ a little from those in Xmetrica)
set.seed(1)
eigenvalues <- eigen(pearson)$values
random <- replicate(500, eigen(cor(matrix(rnorm(n * k), n)))$values)
limit <- apply(random, 1, quantile, 0.95)
print(data.frame(eigenvalue = eigenvalues, random_95 = limit))
"""
    s += (f"q <- {q}                                          # number of factors, as chosen\n" if q else
          "q <- max(1, which(eigenvalues <= limit)[1] - 1)      # number of factors\n")
    s += """
# extraction: maximum likelihood
f <- factanal(covmat = R, n.obs = n, factors = q, rotation = "none", control = list(opt = list(factr = 10)))
L <- matrix(as.numeric(f$loadings), k)
""" if ml else """
# extraction: principal axis factoring, repeated until the communalities stay the same
h2 <- 1 - 1 / diag(solve(R))
repeat {
  A <- R; diag(A) <- h2
  e <- eigen(A)
  L <- e$vectors[, 1:q, drop = FALSE] %*% diag(sqrt(e$values[1:q]), q)
  new <- rowSums(L^2); change <- max(abs(new - h2)); h2 <- new
  if (change < 1e-12) break
}
"""
    s += {"oblimin": """
# rotation: direct oblimin with Kaiser normalization
if (q > 1) {
  o <- GPArotation::oblimin(L, normalize = TRUE, eps = 1e-8, maxit = 10000)
  L <- unclass(o$loadings); phi <- o$Phi
} else phi <- diag(1)
""", "varimax": """
# rotation: varimax with Kaiser normalization
if (q > 1) L <- unclass(varimax(L, eps = 1e-14)$loadings)
phi <- diag(q)
""", "none": "phi <- diag(q)\n"}[rot]
    if rot != "none":
        s += "o <- order(-colSums(L * (L %*% phi))); L <- L[, o, drop = FALSE]; phi <- phi[o, o, drop = FALSE]\n"
    s += """sg <- ifelse(colSums(L) < 0, -1, 1); L <- sweep(L, 2, sg, "*"); phi <- phi * tcrossprod(sg)
results <- data.frame(item = items, L, communality = rowSums(L * (L %*% phi)))
names(results)[1 + 1:q] <- paste0("factor", 1:q)
print(results, digits = 3, row.names = FALSE)
cat("Correlations of the factors:\\n"); print(phi, digits = 3)
scores <- scale(d) %*% solve(R, L %*% phi)          # factor scores (regression method), complete cases
"""
    return s


def _script_python(cols, o, q):
    poly, ml, rot = o["correlation"] == "polychoric", o["extraction"] == "ml", o["rotation"]
    s = ("from scipy.optimize import minimize, minimize_scalar\n" if poly and ml else
         "from scipy.optimize import minimize_scalar\n" if poly else "from scipy.optimize import minimize\n" if ml else "")
    s += f"""items = {cols!r}
d = data[items].apply(pd.to_numeric, errors="coerce").dropna()
n, k = d.shape
pearson = d.corr().to_numpy()
"""
    s += '''

def polychoric(x, y):                            # thresholds from the margins, then the most likely correlation
    t = pd.crosstab(x, y).to_numpy()
    a = np.r_[-10, stats.norm.ppf(np.cumsum(t.sum(1))[:-1] / n), 10]
    b = np.r_[-10, stats.norm.ppf(np.cumsum(t.sum(0))[:-1] / n), 10]
    grid = np.dstack(np.meshgrid(a, b, indexing="ij"))

    def misfit(r):
        c = stats.multivariate_normal([0, 0], [[1, r], [r, 1]]).cdf(grid)
        p = np.diff(np.diff(c, axis=0), axis=1)
        return -np.sum(t * np.log(np.maximum(p, 1e-300)))
    return minimize_scalar(misfit, bounds=(-0.999, 0.999), method="bounded", options={"xatol": 1e-9}).x


R = np.eye(k)
for i in range(k):
    for j in range(i):
        R[i, j] = R[j, i] = polychoric(d.iloc[:, i], d.iloc[:, j])
''' if poly else "R = pearson\n"
    s += """
# suitability: KMO and Bartlett's test
inv = np.linalg.inv(R)
P = inv / np.sqrt(np.outer(np.diag(inv), np.diag(inv)))
up = np.triu_indices(k, 1)
kmo = (R[up] ** 2).sum() / ((R[up] ** 2).sum() + (P[up] ** 2).sum())
chi2 = -(n - 1 - (2 * k + 5) / 6) * np.linalg.slogdet(R)[1]
print(f"KMO = {kmo:.4f}, Bartlett chi2 = {chi2:.3f}, df = {k * (k - 1) // 2}, p = {stats.chi2.sf(chi2, k * (k - 1) / 2):.3g}")

# parallel analysis with simulated data (random: the limits differ a little from those in Xmetrica)
rng = np.random.default_rng(1)
eigenvalues = np.linalg.eigvalsh(pearson)[::-1]
random = np.array([np.linalg.eigvalsh(np.corrcoef(rng.normal(size=(n, k)), rowvar=False))[::-1] for _ in range(500)])
limit = np.quantile(random, 0.95, axis=0)
print(pd.DataFrame({"eigenvalue": eigenvalues, "random_95": limit}))
"""
    s += (f"q = {q}                                        # number of factors, as chosen\n" if q else
          "q = max(1, int(np.argmax(eigenvalues <= limit)))   # number of factors\n")
    s += """

# extraction: maximum likelihood
def misfit(x):                                   # x = log of the unique variances
    s = np.exp(-x / 2)
    t, V = np.linalg.eigh(R * np.outer(s, s))
    rest, V = t[:k - q], V[:, :k - q]
    return np.sum(rest - np.log(rest) - 1), V ** 2 @ (1 - rest)


x = minimize(misfit, np.log((1 - 0.5 * q / k) / np.diag(inv)), jac=True, method="BFGS", options={"gtol": 1e-9}).x
s = np.exp(-x / 2)
t, V = np.linalg.eigh(R * np.outer(s, s))
L = V[:, ::-1][:, :q] * np.sqrt(t[::-1][:q] - 1) / s[:, None]
""" if ml else """
# extraction: principal axis factoring, repeated until the communalities stay the same
h2, change = 1 - 1 / np.diag(inv), 1
while change > 1e-12:
    A = R.copy()
    np.fill_diagonal(A, h2)
    g, V = np.linalg.eigh(A)
    L = V[:, ::-1][:, :q] * np.sqrt(g[::-1][:q])
    change, h2 = np.abs((L ** 2).sum(1) - h2).max(), (L ** 2).sum(1)
"""
    s += "phi = np.eye(q)\n"
    if rot == "varimax":
        s += """
# rotation: varimax with Kaiser normalization
if q > 1:
    A = L / np.sqrt((L ** 2).sum(1))[:, None]
    T = np.eye(q)
    for _ in range(5000):
        B = A @ T
        U, _s, Vt = np.linalg.svd(A.T @ (B ** 3 - B * (B ** 2).mean(0)))
        T = U @ Vt
    L = L @ T
"""
    elif rot == "oblimin":
        s += """
# rotation: direct oblimin with Kaiser normalization (gradient projection, Jennrich 2002)
if q > 1:
    h = np.sqrt((L ** 2).sum(1))[:, None]
    A, T, step = L / h, np.eye(q), 1.0

    def criterion(T):
        Ti = np.linalg.inv(T)
        B = A @ Ti.T
        X = B ** 2 @ (1 - np.eye(q))
        return np.sum(B ** 2 * X) / 4, B, -(B.T @ (B * X) @ Ti).T
    f, B, G = criterion(T)
    for _ in range(5000):
        Gp = G - T * (T * G).sum(0)
        size = np.sqrt((Gp ** 2).sum())
        if size < 1e-8:
            break
        step *= 2
        for _ in range(30):
            X = T - step * Gp
            X = X / np.sqrt((X ** 2).sum(0))
            new = criterion(X)
            if new[0] < f - 0.5 * size ** 2 * step:
                break
            step /= 2
        T, (f, B, G) = X, new
    L, phi = B * h, T.T @ T
"""
    if rot != "none":
        s += "o = np.argsort(-(L * (L @ phi)).sum(0))\nL, phi = L[:, o], phi[np.ix_(o, o)]\n"
    s += """sign = np.where(L.sum(0) < 0, -1, 1)
L, phi = L * sign, phi * np.outer(sign, sign)
results = pd.DataFrame(L, columns=[f"factor{j + 1}" for j in range(q)])
results.insert(0, "item", items)
results["communality"] = (L * (L @ phi)).sum(1)
print(results.round(3).to_string(index=False))
print("Correlations of the factors:")
print(phi.round(3))
scores = (d - d.mean()) / d.std() @ np.linalg.solve(R, L @ phi)     # factor scores (regression method), complete cases
"""
    return s
