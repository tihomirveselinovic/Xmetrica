"""Categorical variables: frequency tables and cross tables with the chi-square test.

Cross tables
  Pearson's chi-square without continuity correction. When more than 20% of the expected
  counts are below 5 (or any is below 1), Fisher's exact test is added: the probability of all
  tables with the observed margins that are no more likely than the observed one (as R's
  fisher.test; exact enumeration, also for tables larger than 2 x 2).
  Cramer's V = sqrt(chi2 / (N (k - 1))), k = min(rows, columns), with a confidence interval from
  the noncentral chi-square distribution (Smithson, 2003): V limit = sqrt(lambda / (N (k - 1))).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import pandas as pd

from ..data import Dataset
from ..i18n import number, rnt, rt, tr
from ..results import new_result, table
from . import words
from .base import AnalysisDef, Check, Meta, Role
from .ttests import _list, _r_val, _rs, _rvec
from .words import association, f1, f2, p_text

MOST_TIES = 4                # more equally frequent categories are counted, not listed
FISHER_LIMIT = 5_000_000    # work units at most for Fisher's exact test in the Python engine


def v_label(v: float | None, k: int) -> str:
    """Cohen's (1988) benchmarks for w, which equals V when k = 2; for larger tables divided by sqrt(k-1)."""
    if v is None:
        return ""
    s = (k - 1) ** 0.5
    w = v * s
    return "negligible" if w < 0.1 else "small" if w < 0.3 else "medium" if w < 0.5 else "large"


def _labels(ds: Dataset, name: str, values: list) -> list[str]:
    out = []
    for v in values:
        lab = ds.value_label(name, v) if name in ds else ""
        shown = str(v) if isinstance(v, str) else number(str(v))
        out.append(f"{shown} ({lab})" if lab else shown)
    return out


# ====================================================================== frequencies
class Frequencies(AnalysisDef):
    def __init__(self):
        super().__init__(
            id="frequencies", title="Frequencies", question="describe", version=1, since="0.2",
            roles=[Role("variables", "Variables", ("nominal", "ordinal", "scale"), 1, None,
                        "Count how often each value occurs")],
            defaults={"sort": "value"},
            meta=Meta(
                purpose="Counts how often each value (category) of a variable occurs.",
                statistics=["frequency, percent of all cases, valid percent, cumulative percent",
                            "user-defined missing values and empty cells listed separately"],
                assumptions=["None: the table only counts the data."],
                missing="Missing values are shown in the table but left out of the valid and cumulative percent.",
                interpretation=["The most frequent category (mode) is named in the plain-words text."],
                validation=["counts and percentages from exact rational arithmetic",
                            "R = Python, including text values, user-defined missing values and empty variables",
                            "generated R and Python scripts reproduce the counts"]))

    def validate(self, spec, ds):
        errors = super().validate(spec, ds)
        if self.options(spec).get("sort") not in ("value", "count"):
            errors.append(tr("Sort must be 'value' or 'count'."))
        return errors

    def frame(self, spec, ds):
        return pd.DataFrame({n: ds.categories(n)[0] for n in self.columns(spec)})

    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        res = new_result(self.id, rt(self.title), engine, raw)
        for item in raw["variables"]:
            name = item["name"]
            _codes, valid, missing = ds.categories(name)
            counts = {c["code"]: c["n"] for c in item["counts"]}
            total = item["n_total"]
            n_valid = sum(counts.get(i, 0) for i in range(1, len(valid) + 1))
            rows = []
            for i, v in enumerate(valid, 1):
                rows.append({"value": _labels(ds, name, [v])[0], "code": i, "n": counts.get(i, 0)})
            if o["sort"] == "count":
                rows.sort(key=lambda r: -r["n"])
            cum = 0
            for r in rows:
                cum += r["n"]
                r["pct"] = 100 * r["n"] / total if total else None
                r["valid_pct"] = 100 * r["n"] / n_valid if n_valid else None
                r["cum_pct"] = 100 * cum / n_valid if n_valid else None
            if rows:
                rows.append({"value": rt("Total valid"), "n": n_valid, "pct": 100 * n_valid / total if total else None,
                             "valid_pct": 100.0 if n_valid else None})
            for j, v in enumerate(missing, len(valid) + 1):
                rows.append({"value": rt("Missing: {value}", value=_labels(ds, name, [v])[0]), "n": counts.get(j, 0),
                             "pct": 100 * counts.get(j, 0) / total if total else None})
            if item["system_missing"]:
                rows.append({"value": rt("Missing: empty"), "n": item["system_missing"],
                             "pct": 100 * item["system_missing"] / total if total else None})
            rows.append({"value": rt("Total"), "n": total, "pct": 100.0 if total else None})
            var = ds.variable(name) if name in ds else None
            title = var.display_name() if var else name
            notes = []
            if len(valid) > 30:
                notes.append(rt("{n} different values; for a numeric variable descriptive statistics may be more "
                                "useful.", n=len(valid)))
            res["tables"].append(table(f"freq_{name}", title,
                                       [("value", rt("Value"), "text"), ("n", rt("Frequency"), "int"),
                                        ("pct", rt("Percent"), "f1"), ("valid_pct", rt("Valid percent"), "f1"),
                                        ("cum_pct", rt("Cumulative percent"), "f1")], rows, notes))
            if n_valid:
                top = max((r for r in rows if "code" in r), key=lambda r: r["n"])
                ties = [r for r in rows if "code" in r and r["n"] == top["n"]]
                label = var.label or name if var else name
                mode = f" {rt('and')} ".join(r["value"] for r in ties)
                res["interpretation"].append(
                    (rt("{variable}: {n} valid answers in {k} categories; none stands out ({ties} of them are the most frequent, "
                        "with {count} each)", variable=label, n=n_valid, k=len(valid), ties=len(ties), count=top["n"])
                     if len(ties) > MOST_TIES else rt("{variable}: {n} valid answers in {k} categories; the most frequent is {mode} ({count}, "
                       "{percent}% of valid answers)", variable=label, n=n_valid, k=len(valid), mode=mode,
                       count=top["n"], percent=f1(100 * top["n"] / n_valid)))
                    + (f"; {rt('{n} missing', n=total - n_valid)}." if total - n_valid else "."))
            else:
                res["warnings"].append(rt("{variable}: no valid values.", variable=name))
        names = [ds.variable(i["name"]).label or i["name"] if i["name"] in ds else i["name"] for i in raw["variables"]]
        res["methods"] = rt("Frequencies and percentages were computed for {variables}.", variables=_list(names))
        return res

    def script_body(self, language, spec):
        cols = self.columns(spec)
        if language == "r":
            return f"""for (v in {_rvec(cols)}) {{
  x <- data[[v]]
  counts <- table(x, useNA = "ifany")
  valid <- sum(!is.na(x))
  out <- data.frame(value = names(counts), n = as.vector(counts),
                    percent = 100 * as.vector(counts) / length(x))
  out$valid_percent <- ifelse(is.na(names(counts)), NA, 100 * out$n / valid)
  cat("\\n", v, "\\n"); print(out, row.names = FALSE, digits = 6)
  assign(paste0("freq_", v), out)
}}
results <- do.call(rbind, lapply({_rvec(cols)}, function(v) {{
  x <- data[[v]]; t <- table(x)
  data.frame(variable = v, value = names(t), n = as.vector(t))
}}))
"""
        return f"""rows = []
for v in {cols!r}:
    x = data[v]
    counts = x.value_counts(dropna=False).sort_index()
    out = pd.DataFrame({{"value": counts.index.astype(str), "n": counts.to_numpy(),
                        "percent": 100 * counts.to_numpy() / len(x)}})
    print("\\n" + v)
    print(out.to_string(index=False))
    for value, n in x.dropna().value_counts().sort_index().items():
        rows.append({{"variable": v, "value": str(value), "n": int(n)}})
results = pd.DataFrame(rows)
"""


# ====================================================================== cross tables
class Crosstab(AnalysisDef):
    def __init__(self):
        super().__init__(
            id="crosstab", title="Cross table and chi-square test", question="relate", version=1, since="0.2",
            roles=[Role("rows", "Rows", ("nominal", "ordinal"), 1, None, "One table per row variable"),
                   Role("columns", "Columns", ("nominal", "ordinal"), 1, 1, "")],
            defaults={"percentages": ["row"], "expected": False, "ci_level": 0.95},
            tolerances={"v_ci_low": 1e-6, "v_ci_high": 1e-6},
            meta=Meta(
                purpose="Shows how two categorical variables go together and tests whether they are related.",
                hypotheses=["H0: the two variables are independent.", "H1: they are related."],
                assumptions=["Independent observations; each case counted once (design, not checked).",
                             "Expected counts large enough for the chi-square approximation: at most 20% below 5 "
                             "and none below 1. Otherwise Fisher's exact test is reported as well."],
                statistics=["counts with row percentages (column and total percentages and expected counts "
                            "on request)", "Pearson's chi-square, df, p", "Fisher's exact p when needed"],
                effect_size="Cramer's V with a confidence interval from the noncentral chi-square distribution.",
                intervals="Confidence level 95% by default (option ci_level).",
                missing="Cases with a missing value in either variable are left out.",
                interpretation=["Significant when p < .05 (Fisher's p when it is reported).",
                                "V judged with Cohen's (1988) benchmarks for w (0.1 small, 0.3 medium, 0.5 large), "
                                "divided by sqrt(k - 1) for larger tables."],
                references=["Agresti, A. (2007). An introduction to categorical data analysis (2nd ed.).",
                            "Cochran, W. G. (1954). Some methods for strengthening the common chi-square tests. "
                            "Biometrics, 10, 417-451.",
                            "Smithson, M. (2003). Confidence intervals. Sage."],
                validation=["published values: Agresti's (2007) gender x party table (chi2 = 30.07, df = 2, "
                            "p = 2.954e-07); Fisher's tea tasting (p = .4857) and a 4 x 4 job satisfaction "
                            "table (p = .7827)",
                            "chi-square from exact rational arithmetic; Fisher's p from an exact enumeration "
                            "with rational numbers",
                            "limits of V checked with a 30-digit noncentral chi-square (mpmath)",
                            "R = Python, including text categories and missing values",
                            "scripts using R's chisq.test / fisher.test and SciPy reproduce the numbers"]))

    def validate(self, spec, ds):
        errors = super().validate(spec, ds)
        o = self.options(spec)
        bad = [p for p in o.get("percentages", []) if p not in ("row", "column", "total")]
        if bad:
            errors.append(tr("Percentages can be row, column or total."))
        if not (0.5 < float(o.get("ci_level", 0.95)) < 1):
            errors.append(tr("Confidence level must be between 0.5 and 1 (e.g. 0.95)."))
        r = spec.get("roles", {})
        if set(r.get("rows", [])) & set(r.get("columns", [])):
            errors.append(tr("A variable cannot be both a row and the column variable."))
        return errors

    def frame(self, spec, ds):
        f = {}
        for n in self.columns(spec):
            codes, valid, _missing = ds.categories(n)
            f[n] = codes.where(codes <= len(valid))      # user-defined missing values left out
        return pd.DataFrame(f)

    needs_engine_for_checks = True

    def assumptions(self, spec, ds, raw=None):
        if raw is None:
            return [Check(rt("Expected counts"), "info", words.later())]
        checks = [Check(rt("Independent observations"), "info",
                        rt("Each case must appear in one cell only (this follows from the design)."))]
        for t in raw["tables"]:
            title = f"{ds.variable(t['row']).label or t['row']} x {ds.variable(t['col']).label or t['col']}"
            if not t.get("n"):
                checks.append(Check(title, "warn", rt("No case has values in both variables.")))
                continue
            low = t["pct_expected_lt5"]
            ok = low <= 20 and t["min_expected"] >= 1
            text = rt("{percent}% of the expected counts are below 5 (smallest {smallest}).", percent=f"{low:.0f}",
                      smallest=f2(t["min_expected"])) + " "
            text += (rt("The chi-square test is appropriate.") if ok else
                     rt("The chi-square approximation may be poor, so Fisher's exact test is reported as well."))
            checks.append(Check(rt("Expected counts: {what}", what=title), "ok" if ok else "warn", text))
        return checks

    def build_result(self, raw, spec, ds, engine):
        o = self.options(spec)
        lvl = words.percent(o["ci_level"])
        low, high = words.ci(o["ci_level"])
        res = new_result(self.id, rt(self.title), engine, raw)
        tests = []
        for t in raw["tables"]:
            rname, cname = t["row"], t["col"]
            rvalid = ds.categories(rname)[1]
            cvalid = ds.categories(cname)[1]
            rlabs = _labels(ds, rname, [rvalid[c - 1] for c in t["row_codes"]])
            clabs = _labels(ds, cname, [cvalid[c - 1] for c in t["col_codes"]])
            rtitle = ds.variable(rname).label or rname
            ctitle = ds.variable(cname).label or cname
            obs = t["observed"]
            n = t["n"]
            rsum = [sum(r) for r in obs]
            csum = [sum(obs[i][j] for i in range(len(obs))) for j in range(len(clabs))]
            cols = [("row", rtitle, "text"), ("stat", "", "text")]
            cols += [(f"c{j}", lab, "text") for j, lab in enumerate(clabs)] + [("total", rt("Total"), "text")]
            rows = []
            show = o.get("percentages", [])

            def pct(x, d):
                return f"{f1(100 * x / d)}%" if d else ""
            for i, lab in enumerate(rlabs + [rt("Total")]):
                cells = obs[i] if i < len(obs) else csum
                tot = rsum[i] if i < len(obs) else n
                rows.append({"row": lab, "stat": rt("Count"), **{f"c{j}": str(v) for j, v in enumerate(cells)},
                             "total": str(tot)})
                if o.get("expected") and t.get("expected") and i < len(obs):
                    rows.append({"row": "", "stat": rt("Expected"),
                                 **{f"c{j}": f1(v) for j, v in enumerate(t["expected"][i])}, "total": ""})
                if "row" in show:
                    rows.append({"row": "", "stat": rt("% within {variable}", variable=rtitle),
                                 **{f"c{j}": pct(v, tot) for j, v in enumerate(cells)}, "total": pct(tot, tot)})
                if "column" in show:
                    rows.append({"row": "", "stat": rt("% within {variable}", variable=ctitle),
                                 **{f"c{j}": pct(v, csum[j]) for j, v in enumerate(cells)}, "total": pct(tot, n)})
                if "total" in show:
                    rows.append({"row": "", "stat": rt("% of total"),
                                 **{f"c{j}": pct(v, n) for j, v in enumerate(cells)}, "total": pct(tot, n)})
            notes = []
            if t.get("missing"):
                notes.append(rnt("{n} case with a missing value left out.", "{n} cases with a missing value left out.",
                                 t["missing"]))
            res["tables"].append(table(f"crosstab_{rname}_{cname}", f"{rtitle} x {ctitle}", cols, rows, notes))
            tests.append({"pair": f"{rtitle} x {ctitle}", **t})
        res["tables"].append(table(
            "tests", rt("Chi-square tests"),
            [("pair", rt("Table"), "text"), ("n", "N", "int"), ("chi2", rt("Chi-square"), "f2"), ("df", "df", "int"),
             ("p", "p", "p"), ("fisher_p", rt("Fisher's exact p"), "p"), ("cramers_v", rt("Cramer's V"), "f2"),
             ("v_ci_low", low, "f2"), ("v_ci_high", high, "f2")],
            tests, [rt("Pearson's chi-square without continuity correction. Fisher's exact test is reported when more "
                       "than 20% of the expected counts are below 5 or any is below 1.")]))
        for t in raw["tables"]:
            rtitle = ds.variable(t["row"]).label or t["row"]
            ctitle = ds.variable(t["col"]).label or t["col"]
            if t.get("chi2") is None:
                res["warnings"].append(rt("{table}: the test needs at least two rows and two columns with cases.",
                                          table=f"{rtitle} x {ctitle}"))
                continue
            if t.get("fisher_needed") and t.get("fisher_p") is None:
                res["warnings"].append(rt("{table}: Fisher's exact test would be needed, but the table is too large to "
                                          "compute it exactly; the chi-square p-value may be inaccurate.",
                                          table=f"{rtitle} x {ctitle}"))
            use_fisher = t.get("fisher_p") is not None
            p = t["fisher_p"] if use_fisher else t["p"]
            sig = p < 0.05
            k = min(len(t["row_codes"]), len(t["col_codes"]))
            test_text = (rt("Fisher's exact test, {p}", p=p_text(p)) if use_fisher else
                         rt("chi2({df}, N = {n}) = {chi2}, {p}", df=t["df"], n=t["n"], chi2=f2(t["chi2"]), p=p_text(p)))
            say = {"first": rtitle, "second": ctitle, "test": test_text, "v": f2(t["cramers_v"]),
                   "strength": association(v_label(t["cramers_v"], k))}
            res["interpretation"].append(
                rt("{first} and {second} are significantly related, {test}, Cramer's V = {v} ({strength}).", **say)
                if sig else
                rt("{first} and {second} are not significantly related, {test}, Cramer's V = {v} ({strength}).", **say))
            if t.get("fisher_needed") and t.get("fisher_p") is None:
                res["warnings"].append(rt("{table}: expected counts are small, but the table is too large for Fisher's "
                                          "exact test; interpret the chi-square test with care.",
                                          table=f"{rtitle} x {ctitle}"))
        rnames = [ds.variable(t["row"]).label or t["row"] for t in raw["tables"]]
        cname = ds.variable(spec["roles"]["columns"][0]).label or spec["roles"]["columns"][0]
        res["methods"] = rt("The relationship of {variable} with {others} was tested with Pearson's chi-square test "
                            "(Fisher's exact test when expected counts were small); the strength of the association is "
                            "given as Cramer's V with a {level}% confidence interval.", variable=cname,
                            others=_list(rnames), level=lvl)
        return res

    def script_body(self, language, spec):
        rows, col = spec["roles"]["rows"], spec["roles"]["columns"][0]
        if language == "r":
            return f"""results <- do.call(rbind, lapply({_rvec(rows)}, function(v) {{
  tab <- table(data[[v]], data[[{_rs(col)}]])
  tab <- tab[rowSums(tab) > 0, colSums(tab) > 0, drop = FALSE]
  print(tab)
  ch <- suppressWarnings(chisq.test(tab, correct = FALSE))
  e <- ch$expected
  needed <- mean(e < 5) > 0.2 || min(e) < 1
  fp <- if (needed) fisher.test(tab, workspace = 2e7)$p.value else NA
  k <- min(dim(tab))
  data.frame(variable = v, n = sum(tab), chi2 = unname(ch$statistic), df = unname(ch$parameter),
             p = ch$p.value, fisher_p = fp, cramers_v = sqrt(unname(ch$statistic) / (sum(tab) * (k - 1))))
}}))
print(results, row.names = FALSE, digits = 6)
"""
        return f"""rows = []
for v in {rows!r}:
    tab = pd.crosstab(data[v], data[{col!r}])
    print(tab)
    chi2, p, df, e = stats.chi2_contingency(tab.to_numpy(), correction=False)
    k = min(tab.shape)
    needed = (e < 5).mean() > 0.2 or e.min() < 1
    fp = np.nan
    if needed and tab.shape == (2, 2):
        fp = stats.fisher_exact(tab.to_numpy()).pvalue
    rows.append({{"variable": v, "n": int(tab.to_numpy().sum()), "chi2": chi2, "df": df, "p": p,
                 "fisher_p": fp, "cramers_v": np.sqrt(chi2 / (tab.to_numpy().sum() * (k - 1)))}})
results = pd.DataFrame(rows)
with pd.option_context("display.max_columns", None, "display.width", 200):
    print(results.to_string(index=False))
"""


__all__ = ["Frequencies", "Crosstab", "FISHER_LIMIT", "_r_val"]
