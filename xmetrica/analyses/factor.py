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

from ..i18n import R_, ntr, rnt, rt, tr
from ..results import new_result, table
from . import words
from .base import AnalysisDef, Check, Meta, Role
from .ttests import _list, _rvec
from .words import f1, f2, p_text, r2

MOST_ANSWERS = 10          # polychoric correlations: at most this many different answers per item
METHODS = {"paf": R_("principal axis factoring"), "ml": R_("maximum likelihood")}
ROTATIONS = {"oblimin": R_("direct oblimin"), "varimax": R_("varimax"), "none": "none"}
NO_SOLUTION = {
    "heywood": R_("With this number of factors ({n}) there is no proper solution: the unique variance of an item goes to zero "
                  "(a Heywood case)."),
    "failed": R_("With this number of factors ({n}) no solution was found; the items do not hold that many factors."),
}
ADVICE = R_("Choose fewer factors, the other extraction method, or leave out an item that is almost a copy of another.")


def kmo_word(x: float) -> str:
    """Kaiser's (1974) steps in plain words."""
    return (rt("unacceptable") if x < 0.5 else rt("poor") if x < 0.6 else rt("mediocre") if x < 0.7 else
            rt("acceptable") if x < 0.8 else rt("good") if x < 0.9 else rt("excellent"))


def _suggests(q: int) -> str:
    return rnt("Parallel analysis suggests {n} factor.", "Parallel analysis suggests {n} factors.", q)


def _no_solution(raw: dict) -> str:
    return rt(NO_SOLUTION[raw["status"]], n=raw["n_factors"]) + " " + rt(ADVICE)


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
            errors.append(tr("Each item can be chosen once."))
        for n in names:
            if n in ds and ds.variable(n).type != "numeric":
                errors.append(tr("'{name}' is text; recode its answers to numbers first (Transform > Recode values).", name=n))
        for key, allowed in (("extraction", METHODS), ("rotation", ROTATIONS), ("correlation", ("pearson", "polychoric"))):
            if o[key] not in allowed:
                errors.append(tr("Unknown {option} '{value}'.", option=key, value=o[key]))
        try:
            if not 0 <= float(o["cutoff"]) < 1:
                errors.append(tr("The cut-off for loadings must be at least 0 and below 1."))
        except (TypeError, ValueError):
            errors.append(tr("The cut-off for loadings must be a number."))
        q = o["n_factors"]
        if q is not None and (isinstance(q, bool) or not isinstance(q, (int, float)) or q != int(q) or q < 1):
            errors.append(tr("The number of factors must be a whole number of at least 1."))
        elif q is not None and len(names) >= 3 and q > self.most_factors(len(names)):
            errors.append(ntr("{k} items can hold at most {n} factor.", "{k} items can hold at most {n} factors.",
                              self.most_factors(len(names)), k=len(names)))
        if not errors:
            f = ds.analysis_frame(names).dropna()
            if len(f) <= len(names):
                errors.append(ntr("Only {n} case answered all items; more cases than items are needed.",
                                  "Only {n} cases answered all items; more cases than items are needed.", len(f)))
            else:
                same = [n for n in names if f[n].max() == f[n].min()]
                if same:
                    errors.append(tr("{items}: all cases gave the same answer. Leave it out.", items=", ".join(same)))
                many = [n for n in names if f[n].nunique() > MOST_ANSWERS]
                if o["correlation"] == "polychoric" and many:
                    errors.append(tr("{items}: more than {most} different values. Polychoric correlations are for items "
                                     "with a few ordered answers; use Pearson correlations.",
                                     items=", ".join(many), most=MOST_ANSWERS))
        return errors

    def _name(self, n, ds):
        return ds.variable(n).label or n if n in ds else n

    # ---------------------------------------------------------------- step 4
    def assumptions(self, spec, ds, raw=None):
        names, o = spec["roles"]["items"], self.options(spec)
        checks = []
        nominal = [self._name(n, ds) for n in names if ds.variable(n).measure == "nominal"]
        if nominal:
            checks.append(Check(rt("Measurement level"), "warn", rt(
                "{items}: measured as nominal. Items should be ordered answers (such as 1-5); change the level on the "
                "Variables page if they are.", items=_list(nominal))))
        if raw:
            n, k = raw["n"], raw["k"]
            checks.append(Check(rt("Are the items related?"), "ok" if raw["kmo"] >= 0.6 else "warn",
                                f"KMO = {r2(raw['kmo'])} ({kmo_word(raw['kmo'])})"
                                + ("." if raw["kmo"] >= 0.6 else
                                   "; " + rt("factor analysis may not be useful for these items."))))
            low = [self._name(i["name"], ds) for i in raw["items"] if i["msa"] < 0.5]
            if low:
                checks.append(Check(rt("Items that do not fit"), "warn", rt(
                    "{items}: KMO of the item below .50. It shares little with the other items; consider leaving it out.",
                    items=_list(low))))
            p = raw["bartlett_p"]
            checks.append(Check(rt("Bartlett's test"), "ok" if p < 0.05 else "warn",
                                words.series([f"chi2({int(raw['bartlett_df'])}) = {f2(raw['bartlett_chi2'])}", p_text(p)])
                                + ". " + (rt("The items are correlated.") if p < 0.05 else
                                          rt("There is no evidence that the items are correlated at all."))))
            few = n < 100 or n < 5 * k
            checks.append(Check(rt("Number of cases"), "warn" if few else "ok",
                                rnt("{n} case answered all {k} items", "{n} cases answered all {k} items", n, k=k)
                                + (f" ({rt('{n} left out', n=raw['n_missing'])})" if raw["n_missing"] else "") + ", "
                                + rt("{n} per item.", n=f"{n / k:.0f}")
                                + (" " + rt("With fewer than 100 cases or 5 per item the solution may look different in "
                                            "another sample.") if few else "")))
            if raw["n_missing"] > 0.1 * (n + raw["n_missing"]):
                checks.append(Check(rt("Missing answers"), "warn", rt(
                    "{n} of {total} cases skipped at least one item and are not used.", n=raw["n_missing"],
                    total=n + raw["n_missing"])))
            checks.append(Check(rt("Number of factors"), "info" if raw["suggested"] else "warn",
                                (_suggests(raw["suggested"]) if raw["suggested"] else
                                 rt("Parallel analysis finds no factor: the items are hardly more related than random "
                                    "numbers.")) + (" " + rt("You chose {n}.", n=o["n_factors"]) if o["n_factors"] else "")))
            if raw["status"] != "ok":
                checks.append(Check(rt("Solution"), "warn", _no_solution(raw)))
        f = ds.analysis_frame(names)
        if o["correlation"] == "pearson" and max(f[n].nunique() for n in names) <= 5:
            checks.append(Check(rt("Few answers per item"), "info", rt(
                "The items have five or fewer different answers. Polychoric correlations (step 3) treat them as ordered "
                "categories; compare the two solutions.")))
        if o["extraction"] == "ml":
            checks.append(Check(rt("Normal distribution"), "info", rt(
                "The test of fit of maximum likelihood assumes normally distributed items; with many cases it is significant "
                "even for good solutions.")))
        return checks

    # ---------------------------------------------------------------- result
    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        res = new_result(self.id, rt(self.title), engine, raw)
        n, k, q, cut = raw["n"], raw["k"], raw["n_factors"], float(o["cutoff"])
        poly = o["correlation"] == "polychoric"
        say, warn, tables = res["interpretation"], res["warnings"], res["tables"]
        left = rt("N = {n} cases with all {k} items", n=n, k=k) + (
            f" ({rt('{n} left out', n=raw['n_missing'])})." if raw["n_missing"] else ".")
        tables.append(table("suitability", rt("Suitability of the items"), [
            ("kmo", "KMO", "f3"), ("bartlett_chi2", rt("Bartlett's chi2"), "f2"), ("bartlett_df", "df", "int"),
            ("bartlett_p", "p", "p")], [raw], [left + (" " + rt("Polychoric correlations.") if poly else "")]))
        eigen = table("eigen", rt("Eigenvalues and parallel analysis"), [
            ("f", rt("Factor"), "int"), ("value", rt("Eigenvalue"), "f3"), ("share", rt("% of variance"), "f1"),
            ("random_mean", rt("Random data: mean"), "f3"), ("random_high", rt("95th percentile"), "f3")],
            [{**e, "f": i, "share": 100 * e["value"] / k} for i, e in enumerate(raw["eigen"], 1)],
            [rt("A factor is kept while its eigenvalue is above the 95th percentile of the eigenvalues of 500 random data sets of "
                "the same size.") + (" " + rt("Eigenvalues of the Pearson correlations.") if poly else "")])
        good = raw["kmo"] >= 0.6 and raw["bartlett_p"] < 0.05
        p = raw["bartlett_p"]
        stat = words.series([f"KMO = {r2(raw['kmo'])} ({kmo_word(raw['kmo'])})",
                             rt("Bartlett's chi2") + f"({int(raw['bartlett_df'])}) = {f2(raw['bartlett_chi2'])}", p_text(p)])
        say.append(rt("The items are suitable for factor analysis: {stats}.", stats=stat) if good else
                   rt("The items are hardly suitable for factor analysis: {stats}.", stats=stat))
        sug = raw["suggested"]
        if raw["status"] != "ok":
            warn.append(_no_solution(raw))
            say.append(_suggests(sug) if sug else rt("Parallel analysis finds no factor."))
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
        fcols = [(f"f{j}", rt("Factor {n}", n=j + 1), "r") for j in range(q)]
        oblique = raw.get("phi") is not None
        title = (rt("Factor loadings") if q == 1 or o["rotation"] == "none" else
                 rt("Rotated factor loadings (pattern matrix)") if oblique else rt("Rotated factor loadings"))
        turned = q > 1 and o["rotation"] != "none"
        how = rt("Extraction: {method}", method=rt(METHODS[o["extraction"]])) + (
            "; " + rt("rotation: {method} with Kaiser normalization", method=rt(ROTATIONS[o["rotation"]])) if turned else "") + "."
        tables.append(table("loadings", title, [("item", rt("Item"), "text")] + fcols + [("h2", rt("Communality"), "f2")], rows,
                            [how + (" " + rt("Loadings below {limit} are not shown.", limit=r2(cut)) if cut > 0 else "")
                             + " " + rt("Items are sorted by factor and size of the loading.")]))
        total, rows = 0.0, []
        for j, f in enumerate(raw["factors"]):
            total += f["share"]
            rows.append({"f": rt("Factor {n}", n=j + 1), "ss": f["ss"], "share": 100 * f["share"], "cum": 100 * total,
                         "r2": raw["score_r2"][j]})
        tables.append(table("variance", rt("Variance explained"), [
            ("f", rt("Factor"), "text"), ("ss", rt("Sum of squared loadings"), "f2"), ("share", rt("% of variance"), "f1"),
            ("cum", rt("Cumulative %"), "f1"), ("r2", rt("R2 of the scores"), "f2")], rows,
            [(rt("The factors are correlated; the variance they share is divided between them.") + " " if oblique else "")
             + rt("R2 of the scores = how well factor scores represent the factor (1 = perfectly).")]))
        if oblique:
            tables.append(table("phi", rt("Correlations of the factors"), [("f", rt("Factor"), "text")] + fcols,
                                [{"f": rt("Factor {n}", n=i + 1), **{f"f{j}": r[j] for j in range(i + 1)}}
                                 for i, r in enumerate(raw["phi"])]))
        fit = [("rmsr", "RMSR", "f3"), ("large", rt("Residuals above .05 (%)"), "f1")]
        row = {**raw, "large": 100 * raw["large_residuals"] / raw["n_residuals"]}
        if raw.get("chi2") is not None:
            fit = [("chi2", "chi2", "f2"), ("df", "df", "int"), ("p", "p", "p"), ("rmsea", "RMSEA", "f3"),
                   ("tli", "TLI", "f3")] + fit
        tables.append(table("fit", rt("Fit of the solution"), fit, [row],
                            [rt("RMSR = root mean square of the residual correlations; small values mean that the factors "
                                "reproduce the correlations well.")
                             + (" " + rt("chi2 with Bartlett's correction; RMSEA and TLI are computed from it.")
                                if raw.get("chi2") is not None else "")]))
        tables.append(eigen)
        if oblique:
            tables.append(table("structure", rt("Structure matrix"), [("item", rt("Item"), "text")] + fcols,
                                [{"item": self._name(it["name"], ds), **{f"f{j}": v for j, v in enumerate(it["structure"])}}
                                 for it in sorted(raw["items"], key=lambda i: order[i["name"]])],
                                [rt("Correlations of the items with the factors.")]))
        tables.append(self._item_table(raw, ds))
        # ---- plain words
        share = f1(100 * total)
        if o["n_factors"] is None and sug == q:
            say.append(rnt("Parallel analysis suggests {n} factor, which explains {percent}% of the variance of the items.",
                           "Parallel analysis suggests {n} factors, which together explain {percent}% of the variance of the "
                           "items.", q, percent=share))
        elif o["n_factors"] is None and sug == 0:
            say.append(rt("Parallel analysis finds no factor in these items. For information, 1 factor is shown; it explains "
                          "{percent}% of the variance of the items.", percent=share))
            warn.append(rt("The items are hardly more related than random numbers; do not interpret the factor."))
        elif o["n_factors"] is None:
            say.append(rnt("{n} factor explains {percent}% of the variance of the items.",
                           "{n} factors together explain {percent}% of the variance of the items.", q, percent=share))
            warn.append(rt("The number of factors that parallel analysis suggests ({suggested}) has no proper solution for "
                           "these items; the solution shown has fewer ({n}).", suggested=sug, n=q))
        else:
            say.append(rnt("The chosen {n} factor explains {percent}% of the variance of the items",
                           "The chosen {n} factors together explain {percent}% of the variance of the items", q, percent=share)
                       + (", " + rt("as parallel analysis suggests.") if sug == q else
                          "; " + (rt("parallel analysis suggests {n}.", n=sug) if sug else
                                  rt("parallel analysis suggests none."))))
        show = max(cut, 0.10)
        groups = factor_items(raw, show)
        for j, g in enumerate(groups):
            if not g:
                say.append(rt("Factor {n}: no item has its largest loading here.", n=j + 1))
                continue
            names = [f"{self._name(a, ds)} ({r2(v)})" for a, v in g[:8]]
            if len(g) > 8:
                names.append(rt("{n} more", n=len(g) - 8))
            say.append(rt("Factor {n}", n=j + 1) + f": {_list(names)}.")
        cross = [self._name(i["name"], ds) for i in raw["items"] if sum(abs(v) >= show for v in i["loadings"]) > 1]
        none = [self._name(i["name"], ds) for i in raw["items"] if max(abs(v) for v in i["loadings"]) < show]
        if cross:
            say.append(rt("Loads on more than one factor: {items}.", items=_list(cross)))
        if none:
            say.append(rt("Belongs to no factor (all loadings below {limit}): {items}.", limit=r2(show), items=_list(none)))
        if oblique and q > 1:
            v, a, b = max(((raw["phi"][i][j], j + 1, i + 1) for i in range(q) for j in range(i)), key=lambda t: abs(t[0]))
            say.append(rt("The strongest correlation is between factors {first} and {second}, r = {r}.", first=a, second=b, r=r2(v))
                       if q > 2 else rt("The two factors correlate, r = {r}.", r=r2(v)))
        small = [j + 1 for j, g in enumerate(groups) if len(g) < 3]
        if small and q > 1:
            which = _list([str(s) for s in small])
            warn.append((rt("Fewer than three items on factor {which};", which=which) if len(small) == 1 else
                         rt("Fewer than three items on factors {which};", which=which)) + " "
                        + rt("such a factor is weak and may not come back in another sample."))
        # ---- methods
        res["methods"] = (
            rt("The {k} items were examined with an exploratory factor analysis ({details}), using the {n} cases with answers to "
               "all items. The suitability of the items was checked with the Kaiser-Meyer-Olkin measure and Bartlett's test.",
               k=k, n=n, details=(rt("{method} of the polychoric correlations", method=rt(METHODS[o["extraction"]])) if poly
                                  else rt(METHODS[o["extraction"]]))
               + (", " + rt("{method} rotation with Kaiser normalization", method=rt(ROTATIONS[o["rotation"]])) if turned
                  else "")) + " "
            + (rt("The number of factors was determined by parallel analysis (500 random data sets, 95th percentile).")
               if o["n_factors"] is None and sug == q else
               rnt("{n} factor was extracted;", "{n} factors were extracted;", q) + " "
               + (rt("parallel analysis (500 random data sets, 95th percentile) suggested {n}.", n=sug) if sug else
                  rt("parallel analysis (500 random data sets, 95th percentile) suggested none."))))
        return res

    def _item_table(self, raw, ds):
        return table("items", rt("Items"), [("item", rt("Item"), "text"), ("mean", "M", "f2"), ("sd", "SD", "f2"),
                                        ("msa", rt("KMO of the item"), "f3")],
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
