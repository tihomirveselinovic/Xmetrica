"""Correlations: Pearson's r and Spearman's rho with confidence intervals and p-values adjusted for
the number of correlations tested (Holm by default).

  r = sum(dx dy) / sqrt(sum(dx^2) sum(dy^2)); Spearman's rho = Pearson's r of the ranks (ties: mean ranks).
  t = r sqrt((n - 2) / (1 - r^2)), df = n - 2, two-sided p from the t distribution (for Spearman the
  usual large-sample approximation, as R's cor.test(exact = FALSE)).
  Confidence interval with Fisher's z = atanh(r): SE = 1 / sqrt(n - 3) for Pearson; for Spearman
  SE = sqrt((1 + rho^2 / 2) / (n - 3)) (Bonett & Wright, 2000).
  Holm (1979): the k-th smallest of m p-values is multiplied by (m - k + 1), kept monotone, at most 1.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from ..i18n import R_, rnt, rt, tr
from ..results import new_result, table
from . import words
from .base import AnalysisDef, Check, Meta, Role
from .ttests import _list, _rvec
from .words import p_text, r2

METHODS = ("pearson", "spearman")
METHOD_TITLE = {"pearson": R_("Pearson's r"), "spearman": R_("Spearman's rho")}
SYMBOL = {"pearson": "r", "spearman": "rho"}
ADJUST = ("holm", "bonferroni", "none")
ADJUST_TITLE = {"holm": "Holm", "bonferroni": "Bonferroni", "none": ""}
STRENGTHS = {"negligible": R_("negligible"), "small": R_("small"), "medium": R_("medium"), "large": R_("large")}
MANY_PAIRS = 10      # more pairs: the plain-words text lists only the significant ones


def strength(r: float | None) -> str:
    """Cohen (1988): .10 small, .30 medium, .50 large."""
    if r is None:
        return ""
    a = abs(r)
    return "negligible" if a < 0.1 else "small" if a < 0.3 else "medium" if a < 0.5 else "large"


def stars(p: float | None) -> str:
    if p is None:
        return ""
    return "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else ""


class Correlation(AnalysisDef):
    def __init__(self):
        super().__init__(
            id="correlation", title="Correlations", question="relate", version=1, since="0.3",
            roles=[Role("variables", "Variables", ("scale", "ordinal"), 2, None,
                        "Every pair of these variables is correlated")],
            defaults={"methods": ["pearson"], "adjust": "holm", "missing": "pairwise", "ci_level": 0.95},
            tolerances={"ci_low": 1e-9, "ci_high": 1e-9},
            meta=Meta(
                purpose="Measures how strongly two numeric or ordinal variables go together, for every pair "
                        "of the chosen variables.",
                hypotheses=["H0: the population correlation is 0.", "H1: it is not 0 (two-sided)."],
                assumptions=["Independent observations (design, not checked).",
                             "Pearson: a linear relationship and no strong outliers; the p-value and interval "
                             "assume approximately normal variables. Spearman needs only a monotonic "
                             "relationship and suits ordinal variables. Xmetrica suggests Spearman when a "
                             "variable is ordinal or clearly not normal."],
                statistics=["r (or rho), N, two-sided p", "p adjusted for the number of correlations (Holm "
                            "by default; Bonferroni or none on request)", "correlation matrix with stars"],
                effect_size="The correlation itself, with a confidence interval from Fisher's z "
                            "(Spearman: Bonett & Wright's standard error).",
                intervals="Confidence level 95% by default (option ci_level).",
                missing="Pairwise by default: each correlation uses the cases with both values. Option "
                        "listwise: only cases with all chosen variables.",
                interpretation=["Significant when the adjusted p < .05.",
                                "|r| < .10 negligible, < .30 small, < .50 medium, otherwise large (Cohen, 1988)."],
                validation=["published values (Pearson: Fisher's iris data; Spearman: a textbook example)",
                            "exact rational arithmetic for r, rho and t",
                            "R = Python on edge cases (ties, missing values, constant variable, perfect "
                            "correlation, listwise and pairwise)",
                            "Holm and Bonferroni against R's p.adjust",
                            "scripts using R's cor.test and SciPy's pearsonr / spearmanr reproduce the numbers"],
                references=["Cohen, J. (1988). Statistical power analysis for the behavioral sciences (2nd ed.).",
                            "Fisher, R. A. (1921). Metron, 1, 3-32.",
                            "Bonett, D. G., & Wright, T. A. (2000). Psychometrika, 65, 23-28.",
                            "Holm, S. (1979). Scandinavian Journal of Statistics, 6, 65-70."]))

    def validate(self, spec, ds):
        errors = super().validate(spec, ds)
        o = self.options(spec)
        m = o.get("methods") or []
        if not m or any(x not in METHODS for x in m):
            errors.append(tr("Methods must be pearson and/or spearman."))
        if o.get("adjust") not in ADJUST:
            errors.append(tr("Adjustment must be holm, bonferroni or none."))
        if o.get("missing") not in ("pairwise", "listwise"):
            errors.append(tr("Missing values must be pairwise or listwise."))
        if not (0.5 < float(o.get("ci_level", 0.95)) < 1):
            errors.append(tr("Confidence level must be between 0.5 and 1 (e.g. 0.95)."))
        names = spec.get("roles", {}).get("variables", [])
        if len(set(names)) != len(names):
            errors.append(tr("Each variable can be chosen once."))
        for n in names:
            if n in ds and ds.variable(n).type != "numeric":
                errors.append(tr("'{name}' is not numeric.", name=n))
        return errors

    def _name(self, n, ds):
        return ds.variable(n).label or n if n in ds else n

    def assumptions(self, spec, ds, raw=None):
        o = self.options(spec)
        names = spec["roles"]["variables"]
        checks = [Check(rt("Independent observations"), "info",
                        rt("Each case should be a different person or unit (this follows from the design)."))]
        if "pearson" in o["methods"]:
            ordinal = [self._name(n, ds) for n in names if ds.variable(n).measure == "ordinal"]
            if ordinal:
                checks.append(Check(
                    rt("Measurement level"), "warn",
                    (rt("{variables} is ordinal", variables=ordinal[0]) if len(ordinal) == 1 else
                     rt("{variables} are ordinal", variables=_list(ordinal))) + ". "
                    + rt("Spearman's rho suits ordinal variables better than Pearson's r.")))
            from scipy import stats
            skewed = []
            for n in names:
                x = ds.analysis_frame([n])[n].dropna()
                if len(x) > 2 and x.std() > 0 and abs(stats.skew(x, bias=False)) > 2:
                    skewed.append(self._name(n, ds))
            if skewed:
                checks.append(Check(
                    rt("Distribution"), "warn",
                    (rt("{variables} is strongly skewed (|skewness| > 2).", variables=skewed[0]) if len(skewed) == 1 else
                     rt("{variables} are strongly skewed (|skewness| > 2).", variables=_list(skewed))) + " "
                    + rt("Outliers can distort Pearson's r; consider Spearman's rho.")))
            else:
                checks.append(Check(rt("Distribution"), "ok", rt("No variable is strongly skewed (|skewness| <= 2).")))
            checks.append(Check(rt("Linearity"), "info",
                                rt("Pearson's r measures linear relationships. The scatter plot in the results shows "
                                   "whether the relationship is curved.")))
        f = ds.analysis_frame(names)
        small = []
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                n = int(f[[names[i], names[j]]].dropna().shape[0])
                if n < 10:
                    small.append(f"{self._name(names[i], ds)} - {self._name(names[j], ds)} (N = {n})")
        if small:
            checks.append(Check(rt("Sample size"), "warn",
                                rt("Very few cases for {pairs}; the estimates are imprecise.", pairs=_list(small))))
        if len(names) > 2:
            m = len(names) * (len(names) - 1) // 2
            adj = ADJUST_TITLE[o["adjust"]]
            checks.append(Check(rt("Number of tests"), "info",
                                rnt("{n} correlation is tested.", "{n} correlations are tested.", m) + " "
                                + (rt("The p-values are adjusted with the {method} method.", method=adj) if adj else
                                   rt("The p-values are not adjusted, so some may be significant by chance."))))
        return checks

    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        lvl = words.percent(o["ci_level"])
        low, high = words.ci(o["ci_level"])
        names = spec["roles"]["variables"]
        adj = ADJUST_TITLE[o["adjust"]]
        res = new_result(self.id, rt(self.title), engine, raw)
        sig_key = "p_adj" if adj else "p"
        for method in o["methods"]:
            pairs = [p for p in raw["pairs"] if p["method"] == method]
            by = {(p["x"], p["y"]): p for p in pairs}
            # matrix (lower triangle) with stars
            cols = [("var", rt("Variable"), "text")] + [(f"c{j}", str(j + 1), "text") for j in range(len(names) - 1)]
            rows = []
            for i, a in enumerate(names):
                row = {"var": f"{i + 1}. {self._name(a, ds)}"}
                for j in range(i):
                    p = by.get((names[j], a)) or by.get((a, names[j])) or {}
                    row[f"c{j}"] = (r2(p["r"]) + stars(p.get(sig_key))) if p.get("r") is not None else ""
                rows.append(row)
            notes = [rt("* p < .05, ** p < .01, *** p < .001") + (f" ({rt('{method}-adjusted', method=adj)})." if adj else ".")]
            if o["missing"] == "listwise":
                notes.append(rt("Listwise deletion: N = {n}.", n=raw["n_listwise"]))
            else:
                ns = sorted({p["n"] for p in pairs})
                notes.append(rt("Pairwise deletion: N = {least} to {most}.", least=ns[0], most=ns[-1]) if len(ns) > 1 else
                             rt("Pairwise deletion: N = {n}.", n=ns[0]))
            res["tables"].append(table(f"matrix_{method}", rt("{coefficient}: correlation matrix", coefficient=rt(METHOD_TITLE[method])),
                                       cols, rows, notes))
            # details per pair
            detail = []
            for p in pairs:
                detail.append({"pair": f"{self._name(p['x'], ds)} - {self._name(p['y'], ds)}", **p})
            dcols = [("pair", rt("Pair"), "text"), ("n", "N", "int"), ("r", SYMBOL[method], "r"),
                     ("ci_low", low, "r"), ("ci_high", high, "r"), ("p", "p", "p")]
            if adj:
                dcols.append(("p_adj", f"p ({adj})", "p"))
            res["tables"].append(table(f"pairs_{method}", rt("{coefficient}: details", coefficient=rt(METHOD_TITLE[method])), dcols, detail,
                                       [rt("Two-sided tests. Confidence intervals from Fisher's z with Bonett & Wright's standard "
                                          "error.") if method == "spearman" else
                                       rt("Two-sided tests. Confidence intervals from Fisher's z.")]))
            # plain words
            sym = SYMBOL[method]
            texts = []
            for p in pairs:
                a, b = self._name(p["x"], ds), self._name(p["y"], ds)
                if p.get("r") is None:
                    res["warnings"].append(rt("{pair}: {coefficient} is not defined (fewer than 3 cases or a constant "
                                              "variable).", pair=f"{a} - {b}", coefficient=sym))
                    continue
                ps = p.get(sig_key)
                sig = ps is not None and ps < 0.05
                stat = words.series([f"{sym}({p['df']}) = {r2(p['r'])}"]
                                    + ([words.ci_text(o["ci_level"], p["ci_low"], p["ci_high"])]
                                       if p.get("ci_low") is not None else [])
                                    + [p_text(ps) + (f" ({rt('{method}-adjusted', method=adj)})"
                                                     if adj and len(pairs) > 1 else "")])
                say = {"first": a, "second": b, "stats": stat}
                if sig:
                    say["strength"] = rt(STRENGTHS[strength(p["r"])])
                    texts.append((True, rt("{first} and {second}: a significant {strength} positive correlation, {stats}.",
                                           **say) if p["r"] > 0 else
                                  rt("{first} and {second}: a significant {strength} negative correlation, {stats}.",
                                     **say)))
                else:
                    texts.append((False, rt("{first} and {second}: no significant correlation, {stats}.", **say)))
            if len(pairs) > MANY_PAIRS:
                sig_texts = [t for s, t in texts if s]
                res["interpretation"].append(
                    rt("{coefficient}: {n} of {total} correlations are significant", coefficient=rt(METHOD_TITLE[method]),
                       n=len(sig_texts), total=len(pairs))
                    + " (" + (rt("{method}-adjusted p < .05", method=adj) if adj else rt("p < .05")) + ")"
                    + ("." if not sig_texts else ":"))
                res["interpretation"] += sig_texts
            else:
                res["interpretation"] += [t for _, t in texts]
        say = {"variables": _list([self._name(n, ds) for n in names]), "level": lvl,
               "coefficients": _list([rt(METHOD_TITLE[m]) for m in o["methods"]])}
        res["methods"] = (
            rt("Relationships between {variables} were measured with {coefficients} (listwise deletion of missing values), "
               "with {level}% confidence intervals from Fisher's z", **say) if o["missing"] == "listwise" else
            rt("Relationships between {variables} were measured with {coefficients} (pairwise deletion of missing values), "
               "with {level}% confidence intervals from Fisher's z", **say))
        if adj and len(names) > 2:
            res["methods"] += "; " + rt("p-values were adjusted for {n} tests with the {method} method",
                                        n=len(names) * (len(names) - 1) // 2, method=adj)
        res["methods"] += "."
        return res

    def script_body(self, language, spec):
        o = self.options(spec)
        cols = spec["roles"]["variables"]
        level = float(o["ci_level"])
        listwise = o["missing"] == "listwise"
        if language == "r":
            return f"""vars <- {_rvec(cols)}
d <- data[, vars]
{"d <- d[complete.cases(d), ]" if listwise else "# pairwise deletion: each pair uses the cases with both values"}
results <- do.call(rbind, lapply({_rvec(o['methods'])}, function(m) {{
  out <- do.call(rbind, combn(vars, 2, simplify = FALSE, FUN = function(v) {{
    ok <- complete.cases(d[, v]); x <- d[ok, v[1]]; y <- d[ok, v[2]]; n <- sum(ok)
    ct <- suppressWarnings(cor.test(x, y, method = m, exact = FALSE))
    r <- unname(ct$estimate)
    se <- if (m == "spearman") sqrt((1 + r^2 / 2) / (n - 3)) else 1 / sqrt(n - 3)
    q <- qnorm(0.5 + {level} / 2)
    data.frame(method = m, x = v[1], y = v[2], n = n, r = r, p = ct$p.value,
               ci_low = tanh(atanh(r) - q * se), ci_high = tanh(atanh(r) + q * se))
  }}))
  out$p_adj <- p.adjust(out$p, method = "{o['adjust']}")
  out
}}))
print(results, digits = 4, row.names = FALSE)
"""
        return f"""from itertools import combinations
vars = {cols!r}
d = data[vars].apply(pd.to_numeric, errors="coerce")
{"d = d.dropna()" if listwise else "# pairwise deletion: each pair uses the cases with both values"}


def adjust(p, method):
    p = np.asarray(p, dtype=float)
    m = len(p)
    if method == "bonferroni":
        return np.minimum(1, m * p)
    if method == "holm":
        order = np.argsort(p)
        adj = np.maximum.accumulate((m - np.arange(m)) * p[order])
        out = np.empty(m)
        out[order] = np.minimum(1, adj)
        return out
    return p


rows = []
for method in {o['methods']!r}:
    block = []
    for a, b in combinations(vars, 2):
        pair = d[[a, b]].dropna()
        n = len(pair)
        test = stats.pearsonr if method == "pearson" else stats.spearmanr
        r, p = test(pair[a], pair[b])
        se = np.sqrt((1 + r ** 2 / 2) / (n - 3)) if method == "spearman" else 1 / np.sqrt(n - 3)
        q = stats.norm.ppf(0.5 + {level} / 2)
        block.append({{"method": method, "x": a, "y": b, "n": n, "r": r, "p": p,
                      "ci_low": np.tanh(np.arctanh(r) - q * se), "ci_high": np.tanh(np.arctanh(r) + q * se)}})
    for row, pa in zip(block, adjust([r["p"] for r in block], "{o['adjust']}")):
        row["p_adj"] = pa
    rows += block
results = pd.DataFrame(rows)
with pd.option_context("display.max_columns", None, "display.width", 200):
    print(results.to_string(index=False))
"""
