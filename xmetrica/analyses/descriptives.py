"""Descriptive statistics for scale variables.

Statistics (per variable, missing values left out variable by variable):
  N, missing, mean, standard error of the mean, median, standard deviation, variance,
  minimum, maximum, range, sum, 25th and 75th percentile, skewness and kurtosis with their
  standard errors.
Skewness and kurtosis are the sample-adjusted estimates G1 and G2 (the ones most statistics
programs report); kurtosis is excess kurtosis.
Percentiles: 'weighted' = weighted average at (n+1)p (R quantile type 6, Xmetrica's default),
'linear' = linear interpolation at 1+(n-1)p (R quantile type 7, R's default).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from ..data import Dataset
from ..i18n import rnt, rt, tr
from ..results import new_result, table
from .base import AnalysisDef, Check, Meta, Role
from .words import f2, listed

STAT_KEYS = ("n", "missing", "mean", "se_mean", "median", "sd", "variance", "min", "max", "range",
             "sum", "p25", "p75", "skewness", "se_skewness", "kurtosis", "se_kurtosis")

PERCENTILE_TYPES = {"weighted": 6, "linear": 7}


class Descriptives(AnalysisDef):
    def __init__(self):
        super().__init__(
            id="descriptives", title="Descriptive statistics", question="describe", version=1,
            roles=[Role("variables", "Variables", ("scale", "ordinal"), 1, None,
                        "Numeric variables to describe")],
            defaults={"percentile_method": "weighted"},
            meta=Meta(
                purpose="Describes numeric variables: centre, spread and shape.",
                statistics=["N, missing, M, SE of M, Mdn, SD, variance, min, max, range, sum",
                            "25th and 75th percentile", "skewness G1 and kurtosis G2 with standard errors"],
                assumptions=["None: the statistics only summarise the data."],
                missing="Missing values are left out variable by variable.",
                interpretation=["|skewness| >= 1: clearly skewed; skewness / SE > 1.96: slightly skewed."],
                references=["Joanes, D. N., & Gill, C. A. (1998). Comparing measures of sample skewness and "
                            "kurtosis. The Statistician, 47, 183-189.",
                            "Hyndman, R. J., & Fan, Y. (1996). Sample quantiles in statistical packages. "
                            "The American Statistician, 50, 361-365."],
                validation=["NIST StRD NumAcc1-4 certified mean and SD",
                            "exact rational arithmetic (mean, variance, G1, G2, both percentile methods)",
                            "R = Python on example data and edge cases",
                            "generated R and Python scripts reproduce the numbers"]))

    def validate(self, spec, ds):
        errors = super().validate(spec, ds)
        if self.options(spec).get("percentile_method") not in PERCENTILE_TYPES:
            errors.append(tr("Percentile method must be 'weighted' or 'linear'."))
        for n in spec.get("roles", {}).get("variables", []):
            if n in ds and ds.variable(n).type != "numeric":
                errors.append(tr("'{name}' is text, not numbers; it cannot be described with means.", name=n))
        return errors

    def assumptions(self, spec, ds, raw=None):
        checks = [Check(rt("No assumptions"), "ok",
                        rt("Descriptive statistics only summarise the data; there is nothing to test."))]
        for n in spec.get("roles", {}).get("variables", []):
            if n in ds and ds.variable(n).measure == "nominal":
                checks.append(Check(rt("{variable} is nominal", variable=n), "warn",
                                    rt("A mean of category codes usually has no meaning. Use frequencies for nominal "
                                       "variables.")))
        return checks

    # ------------------------------------------------------------------ result
    def build_result(self, raw, spec, ds, engine):
        opts = self.options(spec)
        res = new_result(self.id, rt(self.title), engine, raw)
        rows = []
        for item in raw["variables"]:
            v = ds.variable(item["name"]) if item["name"] in ds else None
            rows.append({"variable": v.display_name() if v else item["name"], **{k: item.get(k) for k in STAT_KEYS}})
        res["tables"].append(table(
            "descriptives", rt("Descriptive statistics"),
            [("variable", rt("Variable"), "text"), ("n", "N", "int"), ("missing", rt("Missing"), "int"),
             ("mean", "M", "f2"), ("sd", "SD", "f2"), ("median", "Mdn", "f2"),
             ("min", "Min", "f2"), ("max", "Max", "f2")],
            rows))
        pct = (rt("weighted average at (n + 1)p") if opts["percentile_method"] == "weighted"
               else rt("linear interpolation at 1 + (n - 1)p"))
        res["tables"].append(table(
            "details", rt("Spread and shape"),
            [("variable", rt("Variable"), "text"), ("se_mean", rt("SE of M"), "f3"), ("variance", rt("Variance"), "f3"),
             ("range", rt("Range"), "f2"), ("p25", "P25", "f2"), ("p75", "P75", "f2"),
             ("skewness", rt("Skewness"), "f3"), ("se_skewness", "SE", "f3"),
             ("kurtosis", rt("Kurtosis"), "f3"), ("se_kurtosis", "SE", "f3")],
            rows,
            [rt("Percentiles: {method}. Kurtosis is excess kurtosis (0 for a normal distribution). Missing values are left "
                "out separately for each variable.", method=pct)]))
        res["interpretation"] = [self._plain(item, ds) for item in raw["variables"] if item.get("n")]
        for item in raw["variables"]:
            if not item.get("n"):
                res["warnings"].append(rt("{variable}: no valid values.", variable=item["name"]))
            elif item["n"] < 3:
                res["warnings"].append(rt("{variable}: fewer than 3 values; skewness is not defined.",
                                          variable=item["name"]))
        res["methods"] = self._methods(raw, ds)
        return res

    @staticmethod
    def _label(name, ds):
        return ds.variable(name).label or name if name in ds else name

    def _plain(self, item, ds):
        name = self._label(item["name"], ds)
        if item.get("sd") is None:   # one valid value: no spread, no shape
            text = rt("{variable}: only one valid value ({value}); spread and shape are not defined", variable=name,
                      value=f2(item["mean"]))
            if item.get("missing"):
                text += f" ({rt('{n} missing', n=item['missing'])})"
            return text + "."
        text = rnt("{variable}: on average {mean} (SD = {sd}), from {low} to {high}, based on {n} case",
                   "{variable}: on average {mean} (SD = {sd}), from {low} to {high}, based on {n} cases", item["n"],
                   variable=name, mean=f2(item["mean"]), sd=f2(item["sd"]), low=f2(item["min"]), high=f2(item["max"]))
        if item.get("missing"):
            text += f" ({rt('{n} missing', n=item['missing'])})"
        sk = item.get("skewness")
        if sk is not None and item.get("se_skewness"):
            z = sk / item["se_skewness"]
            if abs(sk) >= 1:
                text += "; " + (rt("the distribution is clearly right-skewed (skewness = {value})", value=f2(sk)) if sk > 0
                                else rt("the distribution is clearly left-skewed (skewness = {value})", value=f2(sk)))
            elif abs(z) > 1.96:
                text += "; " + (rt("slightly right-skewed (skewness = {value})", value=f2(sk)) if sk > 0
                                else rt("slightly left-skewed (skewness = {value})", value=f2(sk)))
            else:
                text += "; " + rt("roughly symmetric")
        return text + "."

    def _methods(self, raw, ds):
        names = [self._label(i["name"], ds) for i in raw["variables"]]
        return rt("Means, standard deviations, medians, ranges, skewness and kurtosis were computed for {variables}. "
                  "Missing values were excluded variable by variable.", variables=listed(names))

    # ------------------------------------------------------------------ scripts
    def script_body(self, language, spec):
        opts = self.options(spec)
        cols = self.columns(spec)
        if language == "r":
            qtype = PERCENTILE_TYPES[opts["percentile_method"]]
            vec = "c(" + ", ".join(_r_str(c) for c in cols) + ")"
            return f"""describe <- function(x) {{
  n_all <- length(x); x <- x[!is.na(x)]; n <- length(x)
  m <- mean(x); s <- sd(x); d <- x - m
  m2 <- mean(d^2); m3 <- mean(d^3); m4 <- mean(d^4)
  g1 <- m3 / m2^1.5; g2 <- m4 / m2^2 - 3
  skew <- if (n > 2) sqrt(n * (n - 1)) / (n - 2) * g1 else NA
  kurt <- if (n > 3) ((n + 1) * g2 + 6) * (n - 1) / ((n - 2) * (n - 3)) else NA
  se_skew <- if (n > 2) sqrt(6 * n * (n - 1) / ((n - 2) * (n + 1) * (n + 3))) else NA
  se_kurt <- if (n > 3) 2 * se_skew * sqrt((n^2 - 1) / ((n - 3) * (n + 5))) else NA
  q <- quantile(x, c(0.25, 0.5, 0.75), type = {qtype}, names = FALSE)
  data.frame(n = n, missing = n_all - n, mean = m, se_mean = s / sqrt(n), median = q[2],
             sd = s, variance = s^2, min = min(x), max = max(x), range = max(x) - min(x),
             sum = sum(x), p25 = q[1], p75 = q[3], skewness = skew, se_skewness = se_skew,
             kurtosis = kurt, se_kurtosis = se_kurt)
}}

variables <- {vec}
results <- do.call(rbind, lapply(variables, function(v) describe(as.numeric(data[[v]]))))
results <- cbind(variable = variables, results)
print(results, digits = 6, row.names = FALSE)
"""
        method = "weibull" if opts["percentile_method"] == "weighted" else "linear"
        return f"""def describe(x):
    x = pd.to_numeric(x, errors="coerce")
    n_all = len(x)
    x = x.dropna().to_numpy(dtype=float)
    n = len(x)
    q25, q50, q75 = np.percentile(x, [25, 50, 75], method="{method}")
    sd = x.std(ddof=1)
    return {{"n": n, "missing": n_all - n, "mean": x.mean(), "se_mean": sd / np.sqrt(n),
            "median": q50, "sd": sd, "variance": sd ** 2, "min": x.min(), "max": x.max(),
            "range": x.max() - x.min(), "sum": x.sum(), "p25": q25, "p75": q75,
            "skewness": stats.skew(x, bias=False) if n > 2 else np.nan,
            "se_skewness": np.sqrt(6 * n * (n - 1) / ((n - 2) * (n + 1) * (n + 3))) if n > 2 else np.nan,
            "kurtosis": stats.kurtosis(x, bias=False) if n > 3 else np.nan,
            "se_kurtosis": (2 * np.sqrt(6 * n * (n - 1) / ((n - 2) * (n + 1) * (n + 3)))
                            * np.sqrt((n ** 2 - 1) / ((n - 3) * (n + 5)))) if n > 3 else np.nan}}


variables = {cols!r}
results = pd.DataFrame([{{"variable": v, **describe(data[v])}} for v in variables])
with pd.option_context("display.max_columns", None, "display.width", 200):
    print(results.to_string(index=False))
"""


def _r_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'
