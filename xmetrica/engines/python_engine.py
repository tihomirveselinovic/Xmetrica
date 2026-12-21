"""The Python engine: NumPy, SciPy and statsmodels, in the program's own process.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import platform

import numpy as np
import pandas as pd

from .base import Engine, EngineError, clean


def _descriptives(frame: pd.DataFrame, options: dict, roles: dict) -> dict:
    from scipy import stats
    method = {"weighted": "weibull", "linear": "linear"}[options.get("percentile_method", "weighted")]
    out = []
    for name in roles["variables"]:
        col = frame[name]
        x = col.dropna().to_numpy(dtype=float)
        n = int(x.size)
        item = {"name": name, "n": n, "missing": int(col.size - n)}
        if n:
            sd = float(x.std(ddof=1)) if n > 1 else float("nan")
            q25, q50, q75 = np.percentile(x, [25, 50, 75], method=method)
            se_skew = np.sqrt(6.0 * n * (n - 1) / ((n - 2) * (n + 1) * (n + 3))) if n > 2 else np.nan
            item.update({
                "mean": x.mean(), "se_mean": sd / np.sqrt(n), "median": q50, "sd": sd,
                "variance": sd ** 2, "min": x.min(), "max": x.max(), "range": x.max() - x.min(),
                "sum": x.sum(), "p25": q25, "p75": q75,
                "skewness": stats.skew(x, bias=False) if n > 2 and sd > 0 else np.nan,
                "se_skewness": se_skew,
                "kurtosis": stats.kurtosis(x, fisher=True, bias=False) if n > 3 and sd > 0 else np.nan,
                "se_kurtosis": 2 * se_skew * np.sqrt((n * n - 1.0) / ((n - 3) * (n + 5))) if n > 3 else np.nan,
            })
        out.append({k: (v if k == "name" else clean(v)) for k, v in item.items()})
    return {"variables": out}


ANALYSES = {"descriptives": _descriptives}


class PythonEngine(Engine):
    name = "python"
    label = "Python"

    def available(self):
        return True, "Built in."

    def supports(self, analysis_id):
        return analysis_id in ANALYSES

    def info(self):
        import scipy
        return {"name": self.name,
                "label": f"Python {platform.python_version()} (NumPy {np.__version__}, SciPy {scipy.__version__})",
                "version": platform.python_version()}

    def run(self, analysis_id, frame, options, roles, cancel=None):
        fn = ANALYSES.get(analysis_id)
        if fn is None:
            raise EngineError(f"The Python engine cannot run '{analysis_id}' yet.")
        try:
            return fn(frame, options, roles)
        except Exception as e:
            raise EngineError(f"Python engine: {e}") from e


# ---------------------------------------------------------------- t-tests
def _shapiro(x):
    from scipy import stats
    if 3 <= len(x) <= 5000 and np.ptp(x) > 0:
        r = stats.shapiro(x)
        return float(r.statistic), float(r.pvalue)
    return None, None


def _t_p_ci(t, df, est, se, alt, level):
    """p value and confidence interval of an estimate with a t distribution."""
    from scipy import stats
    if alt == "two-sided":
        p = 2 * stats.t.sf(abs(t), df)
        q = stats.t.ppf(1 - (1 - level) / 2, df)
        return p, est - q * se, est + q * se
    q = stats.t.ppf(level, df)
    if alt == "greater":
        return stats.t.sf(t, df), est - q * se, None
    return stats.t.cdf(t, df), None, est + q * se


def _nct_cdf(t, df, ncp):
    """Noncentral t distribution function. SciPy's nct.cdf, and where it fails (NaN for some extreme
    arguments) direct integration: P(T <= t) = E[ Phi(t * sqrt(V / df) - ncp) ], V ~ chi2(df)."""
    from scipy import integrate, stats
    p = stats.nct.cdf(t, df, ncp)
    if np.isfinite(p):
        return float(p)
    m, s = df, np.sqrt(2 * df)
    f = lambda v: stats.norm.cdf(t * np.sqrt(v / df) - ncp) * stats.chi2.pdf(v, df)
    val, _err = integrate.quad(f, max(0.0, m - 40 * s), m + 40 * s, epsabs=0, epsrel=1e-13, limit=2000)
    return float(val)


def _d_ci(t, df, k, level):
    """Cohen's d = t * k with CI by inverting the noncentral t; Hedges' g = d * J (exact J)."""
    from scipy.optimize import brentq
    from scipy.special import gammaln
    a = (1 - level) / 2

    def ncp(p):
        lo, hi = t - 10, t + 10
        while _nct_cdf(t, df, lo) < p:
            lo -= 10
        while _nct_cdf(t, df, hi) > p:
            hi += 10
        return brentq(lambda nc: _nct_cdf(t, df, nc) - p, lo, hi, xtol=1e-14, rtol=1e-15, maxiter=500)
    j = float(np.exp(gammaln(df / 2) - np.log(np.sqrt(df / 2)) - gammaln((df - 1) / 2)))
    d, lo, hi = t * k, ncp(1 - a) * k, ncp(a) * k
    return {"d": d, "d_ci_low": lo, "d_ci_high": hi, "g": d * j, "g_ci_low": lo * j, "g_ci_high": hi * j}


def _ttest_one(frame, options, roles):
    mu = float(options.get("test_value", 0))
    alt, level = options.get("alternative", "two-sided"), float(options.get("ci_level", 0.95))
    out = []
    for name in roles["variables"]:
        col = frame[name]
        x = col.dropna().to_numpy(dtype=float)
        n = int(x.size)
        item = {"name": name, "n": n, "missing": int(col.size - n), "test_value": mu}
        if n >= 1:
            item["mean"] = x.mean()
        if n >= 2:
            sd = x.std(ddof=1)
            se = sd / np.sqrt(n)
            item.update({"sd": sd, "se": se, "mean_diff": x.mean() - mu})
            item["shapiro_w"], item["shapiro_p"] = _shapiro(x)
            if sd > 0:
                t = (x.mean() - mu) / se
                p, lo, hi = _t_p_ci(t, n - 1, x.mean() - mu, se, alt, level)
                item.update({"t": t, "df": n - 1, "p": p, "ci_low": lo, "ci_high": hi,
                             **_d_ci(t, n - 1, np.sqrt(1 / n), level)})
        out.append({k: (v if k == "name" else clean(v)) for k, v in item.items()})
    return {"tests": out}


def _levene(x1, x2):
    """Levene's test with deviations from the group means: (F, df1, df2, p)."""
    from scipy import stats
    z1, z2 = np.abs(x1 - x1.mean()), np.abs(x2 - x2.mean())
    n1, n2 = len(z1), len(z2)
    zall = np.concatenate([z1, z2])
    between = n1 * (z1.mean() - zall.mean()) ** 2 + n2 * (z2.mean() - zall.mean()) ** 2
    within = ((z1 - z1.mean()) ** 2).sum() + ((z2 - z2.mean()) ** 2).sum()
    df2 = n1 + n2 - 2
    if within <= 0:
        return None, 1, df2, None
    f = between / (within / df2)
    return f, 1, df2, stats.f.sf(f, 1, df2)


def _ttest_independent(frame, options, roles):
    alt, level = options.get("alternative", "two-sided"), float(options.get("ci_level", 0.95))
    g = frame[roles["group"][0]]
    out = []
    for name in roles["outcomes"]:
        y = frame[name]
        ok = y.notna() & g.notna()
        x1 = y[ok & (g == 1)].to_numpy(dtype=float)
        x2 = y[ok & (g == 2)].to_numpy(dtype=float)
        n1, n2 = len(x1), len(x2)
        groups = []
        for x in (x1, x2):
            gr = {"n": len(x)}
            if len(x):
                gr["mean"] = x.mean()
            if len(x) > 1:
                gr["sd"] = x.std(ddof=1)
                gr["se"] = gr["sd"] / np.sqrt(len(x))
                gr["shapiro_w"], gr["shapiro_p"] = _shapiro(x)
            groups.append({k: clean(v) for k, v in gr.items()})
        # cases of the two groups without a value of this outcome
        item = {"name": name, "groups": groups, "missing": int((g.isin([1, 2]) & y.isna()).sum())}
        if n1 > 1 and n2 > 1:
            m1, m2, v1, v2 = x1.mean(), x2.mean(), x1.var(ddof=1), x2.var(ddof=1)
            diff = m1 - m2
            se_w = np.sqrt(v1 / n1 + v2 / n2)
            sp2 = ((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2)
            se_s = np.sqrt(sp2 * (1 / n1 + 1 / n2))
            if se_w > 0:
                df_w = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
                t_w = diff / se_w
                p, lo, hi = _t_p_ci(t_w, df_w, diff, se_w, alt, level)
                item["welch"] = {k: clean(v) for k, v in {"t": t_w, "df": df_w, "p": p, "mean_diff": diff,
                                                          "se_diff": se_w, "ci_low": lo, "ci_high": hi}.items()}
            if se_s > 0:
                df_s = n1 + n2 - 2
                t_s = diff / se_s
                p, lo, hi = _t_p_ci(t_s, df_s, diff, se_s, alt, level)
                item["student"] = {k: clean(v) for k, v in {"t": t_s, "df": df_s, "p": p, "mean_diff": diff,
                                                            "se_diff": se_s, "ci_low": lo, "ci_high": hi}.items()}
                item.update(_d_ci(t_s, df_s, np.sqrt(1 / n1 + 1 / n2), level))
            f, d1, d2, p = _levene(x1, x2)
            item.update({"levene_f": f, "levene_df1": d1, "levene_df2": d2, "levene_p": p})
        out.append({k: (v if k in ("name", "groups", "welch", "student") else clean(v)) for k, v in item.items()})
    return {"tests": out}


def _ttest_paired(frame, options, roles):
    alt, level = options.get("alternative", "two-sided"), float(options.get("ci_level", 0.95))
    out = []
    for a, b in zip(roles["first"], roles["second"]):
        ok = frame[a].notna() & frame[b].notna()
        x = frame[a][ok].to_numpy(dtype=float)
        y = frame[b][ok].to_numpy(dtype=float)
        n = len(x)
        item = {"first": a, "second": b, "n": n, "missing": int((~ok).sum())}
        if n >= 1:
            item.update({"mean1": x.mean(), "mean2": y.mean(), "mean_diff": (x - y).mean()})
        if n >= 2:
            dlt = x - y
            sd = dlt.std(ddof=1)
            item.update({"sd1": x.std(ddof=1), "sd2": y.std(ddof=1), "sd_diff": sd, "se_diff": sd / np.sqrt(n)})
            item["r"] = (np.corrcoef(x, y)[0, 1] if np.ptp(x) > 0 and np.ptp(y) > 0 else None)
            item["shapiro_w"], item["shapiro_p"] = _shapiro(dlt)
            if sd > 0:
                t = dlt.mean() / (sd / np.sqrt(n))
                p, lo, hi = _t_p_ci(t, n - 1, dlt.mean(), sd / np.sqrt(n), alt, level)
                item.update({"t": t, "df": n - 1, "p": p, "ci_low": lo, "ci_high": hi,
                             **_d_ci(t, n - 1, np.sqrt(1 / n), level)})
        out.append({k: (v if k in ("first", "second") else clean(v)) for k, v in item.items()})
    return {"tests": out}


ANALYSES.update({"ttest_one": _ttest_one, "ttest_independent": _ttest_independent, "ttest_paired": _ttest_paired})


# ---------------------------------------------------------------- categorical
def _frequencies(frame, options, roles):
    out = []
    for name in roles["variables"]:
        col = frame[name]
        counts = col.dropna().value_counts().sort_index()
        out.append({"name": name, "n_total": int(col.size), "system_missing": int(col.isna().sum()),
                    "counts": [{"code": int(c), "n": int(n)} for c, n in counts.items()]})
    return {"variables": out}


FISHER_LIMIT = 5_000_000      # work units (about 5-10 s at most); beyond it the test is not reported


def _fisher_exact(obs):
    """Fisher's exact test for an r x c table: the sum of the probabilities of all tables with the
    same margins that are not more likely than the observed one (relative tolerance 1e-7, as R's
    fisher.test). Network algorithm (Mehta & Patel, 1983): the table is built column by column;
    partial tables with the same remaining row totals and the same probability so far are merged,
    and with the exact shortest and longest completion of each node, whole groups of tables are
    added (all less likely than the observed one; their total is known in closed form) or skipped
    (all more likely). None when more than FISHER_LIMIT nodes would be needed."""
    import math
    from functools import lru_cache
    obs = [list(map(int, r)) for r in obs]
    nr, nc = len(obs), len(obs[0])
    rows = [sum(r) for r in obs]
    cols = sorted((sum(obs[i][j] for i in range(nr)) for j in range(nc)), reverse=True)
    n = sum(rows)
    lf = [math.lgamma(k + 1) for k in range(n + 1)]
    const = sum(lf[r] for r in rows) + sum(lf[c] for c in cols) - lf[n]
    limit = const - sum(lf[x] for r in obs for x in r) + math.log1p(1e-7)

    work = [0]

    def splits(total, rem):
        """All ways to put `total` into the rows, at most rem[i] in row i (a generator)."""
        k = len(rem)
        after = [sum(rem[i + 1:]) for i in range(k)]
        cur = [0] * k

        def rec(i, left):
            if i == k - 1:
                if left <= rem[i]:
                    work[0] += 1
                    if work[0] > FISHER_LIMIT:
                        raise OverflowError
                    cur[i] = left
                    yield tuple(cur)
                return
            for x in range(max(0, left - after[i]), min(left, rem[i]) + 1):
                cur[i] = x
                yield from rec(i + 1, left - x)
        return rec(0, total)

    @lru_cache(maxsize=None)
    def bounds(j, rem):
        """(smallest, largest) sum of log-factorials of the cells of columns j.. given row totals rem."""
        if j == nc - 1:
            v = sum(lf[x] for x in rem)
            return v, v
        lo, hi = math.inf, -math.inf
        work[0] += 1
        if work[0] > FISHER_LIMIT:
            raise OverflowError
        for x in splits(cols[j], rem):
            nxt = tuple(sorted(r - a for r, a in zip(rem, x)))
            a, b = bounds(j + 1, nxt)
            here = sum(lf[v] for v in x)
            lo, hi = min(lo, here + a), max(hi, here + b)
        return lo, hi

    def log_weight(j, rem):      # log of the sum over all completions of prod 1/x!
        return lf[sum(rem)] - sum(lf[r] for r in rem) - sum(lf[c] for c in cols[j:])

    try:
        return _fisher_network(nc, cols, rows, const, limit, lf, bounds, splits, log_weight)
    except (OverflowError, RecursionError):
        return None


def _fisher_network(nc, cols, rows, const, limit, lf, bounds, splits, log_weight):
    import math
    total = 0.0
    nodes = 0
    level = {tuple(sorted(rows)): {0.0: 1}}
    for j in range(nc):
        new_level: dict = {}
        for rem, pasts in level.items():
            lo, hi = bounds(j, rem)
            for acc, mult in pasts.items():
                nodes += 1
                if nodes > FISHER_LIMIT:
                    return None
                if const - acc - hi > limit:          # every completion is more likely: none counts
                    continue
                if const - acc - lo <= limit:         # every completion counts: add them all
                    total += mult * math.exp(const - acc + log_weight(j, rem))
                    continue
                for x in splits(cols[j], rem):        # otherwise branch on column j
                    nxt = tuple(sorted(r - a for r, a in zip(rem, x)))
                    a2 = round(acc + sum(lf[v] for v in x), 11)
                    d = new_level.setdefault(nxt, {})
                    d[a2] = d.get(a2, 0) + mult
        level = new_level
    return min(1.0, total)


def _v_ci(chi2, df, n, k, level):
    """Cramer's V limits from the noncentral chi-square distribution: lambda with
    P(X <= chi2 | lambda) = 1 - a/2 (lower) and a/2 (upper); V = sqrt(lambda / (n (k - 1)))."""
    from scipy import stats
    from scipy.optimize import brentq
    a = (1 - level) / 2

    def cdf(lam):
        return stats.chi2.cdf(chi2, df) if lam == 0 else stats.ncx2.cdf(chi2, df, lam)

    def lam_for(p):
        if cdf(0.0) < p:
            return 0.0
        hi = max(10.0, chi2)
        while cdf(hi) > p:
            hi *= 2
        return brentq(lambda lam: cdf(lam) - p, 0.0, hi, xtol=1e-12, rtol=1e-14, maxiter=500)
    to_v = lambda lam: min(1.0, (lam / (n * (k - 1))) ** 0.5)
    return to_v(lam_for(1 - a)), to_v(lam_for(a))


def _crosstab(frame, options, roles):
    from scipy import stats
    level = float(options.get("ci_level", 0.95))
    col = roles["columns"][0]
    out = []
    for row in roles["rows"]:
        ok = frame[row].notna() & frame[col].notna()
        r, c = frame[row][ok].astype(int), frame[col][ok].astype(int)
        rc, cc = sorted(r.unique()), sorted(c.unique())
        obs = [[int(((r == i) & (c == j)).sum()) for j in cc] for i in rc]
        n = int(ok.sum())
        item = {"row": row, "col": col, "row_codes": [int(x) for x in rc], "col_codes": [int(x) for x in cc],
                "observed": obs, "n": n, "missing": int((~ok).sum())}
        if len(rc) >= 2 and len(cc) >= 2:
            o = np.array(obs, dtype=float)
            e = np.outer(o.sum(1), o.sum(0)) / n
            chi2 = float(((o - e) ** 2 / e).sum())
            df = (len(rc) - 1) * (len(cc) - 1)
            k = min(len(rc), len(cc))
            needed = bool((e < 5).mean() > 0.2 or e.min() < 1)
            lo, hi = _v_ci(chi2, df, n, k, level)
            item.update({"expected": e.tolist(), "chi2": chi2, "df": df, "p": float(stats.chi2.sf(chi2, df)),
                         "min_expected": float(e.min()), "pct_expected_lt5": float(100 * (e < 5).mean()),
                         "fisher_needed": needed, "fisher_p": _fisher_exact(obs) if needed else None,
                         "cramers_v": (chi2 / (n * (k - 1))) ** 0.5, "v_ci_low": lo, "v_ci_high": hi})
        out.append({k2: (clean(v) if isinstance(v, (float, np.floating)) else v) for k2, v in item.items()})
    return {"tables": out}


ANALYSES.update({"frequencies": _frequencies, "crosstab": _crosstab})
