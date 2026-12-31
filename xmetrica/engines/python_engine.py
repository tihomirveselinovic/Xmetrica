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
NEEDS_STATSMODELS = {"regression_linear"}


class PythonEngine(Engine):
    name = "python"
    label = "Python"

    def available(self):
        return True, "Built in."

    def supports(self, analysis_id):
        if analysis_id in NEEDS_STATSMODELS:
            try:
                import statsmodels  # noqa: F401
            except ImportError:
                return False
        return analysis_id in ANALYSES

    def info(self):
        import scipy
        try:
            import statsmodels
            sm = f", statsmodels {statsmodels.__version__}"
        except ImportError:
            sm = ""
        return {"name": self.name,
                "label": f"Python {platform.python_version()} (NumPy {np.__version__}, SciPy {scipy.__version__}{sm})",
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


# ---------------------------------------------------------------- correlations
def _holm(p):
    """Holm (1979) step-down adjusted p-values (None stays None), as R's p.adjust(method = "holm")."""
    idx = [i for i, v in enumerate(p) if v is not None]
    m = len(idx)
    out = list(p)
    run = 0.0
    for rank, i in enumerate(sorted(idx, key=lambda i: p[i])):
        run = max(run, min(1.0, (m - rank) * p[i]))
        out[i] = run
    return out


def _adjust(p, method):
    if method == "holm":
        return _holm(p)
    if method == "bonferroni":
        m = sum(v is not None for v in p)
        return [None if v is None else min(1.0, m * v) for v in p]
    return list(p)


def _rank(x):
    from scipy import stats
    return stats.rankdata(x, method="average")


def _corr_pair(x, y, method, level):
    """r, t, df, p (two-sided, t distribution) and the Fisher-z confidence interval."""
    from scipy import stats
    n = int(x.size)
    item = {"n": n}
    if n < 3:
        return item
    if method == "spearman":
        x, y = _rank(x), _rank(y)
    dx, dy = x - x.mean(), y - y.mean()
    sxx, syy = float(dx @ dx), float(dy @ dy)
    if sxx == 0 or syy == 0:
        return item
    r = float(dx @ dy) / np.sqrt(sxx * syy)
    r = max(-1.0, min(1.0, r))
    df = n - 2
    item.update({"r": r, "df": df})
    if abs(r) < 1:
        t = r * np.sqrt(df / (1 - r * r))
        item.update({"t": t, "p": 2 * stats.t.sf(abs(t), df)})
    else:
        item.update({"p": 0.0})
    if n > 3:
        q = stats.norm.ppf(0.5 + level / 2)
        if abs(r) < 1:
            # Pearson: SE 1/sqrt(n-3); Spearman: Bonett & Wright (2000), SE sqrt((1 + r^2/2) / (n-3))
            se = np.sqrt((1 + r * r / 2) / (n - 3)) if method == "spearman" else 1 / np.sqrt(n - 3)
            z = np.arctanh(r)
            item.update({"ci_low": np.tanh(z - q * se), "ci_high": np.tanh(z + q * se)})
        else:
            item.update({"ci_low": r, "ci_high": r})
    return item


def _correlation(frame, options, roles):
    names = list(roles["variables"])
    level = float(options.get("ci_level", 0.95))
    data = frame[names]
    if options.get("missing", "pairwise") == "listwise":
        data = data.dropna()
    out = []
    for method in options.get("methods", ["pearson"]):
        pairs = []
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                sub = data[[names[i], names[j]]].dropna()
                item = {"method": method, "x": names[i], "y": names[j],
                        **_corr_pair(sub[names[i]].to_numpy(float), sub[names[j]].to_numpy(float), method, level)}
                pairs.append(item)
        adj = _adjust([p.get("p") for p in pairs], options.get("adjust", "holm"))
        for p, a in zip(pairs, adj):
            if a is not None:
                p["p_adj"] = a
        out += [{k: (v if k in ("method", "x", "y") else clean(v)) for k, v in p.items()} for p in pairs]
    return {"pairs": out, "n_listwise": int(frame[names].dropna().shape[0])}


ANALYSES.update({"correlation": _correlation})


# ---------------------------------------------------------------- one-way ANOVA
TUKEY_DIRECT = 1e-3   # below this upper-tail probability the studentized range is integrated directly


def _prange_sf(w, k):
    """P(range of k standard normals >= w) = k int phi(z) [Phi(z)^(k-1) - (Phi(z) - Phi(z-w))^(k-1)] dz,
    with the difference of powers factored (a^m - b^m = (a - b) sum a^(m-1-i) b^i), so that small
    probabilities keep their relative accuracy."""
    from scipy import integrate, special
    if w <= 0:
        return 1.0

    def f(z):
        a = special.ndtr(z)
        b = special.ndtr(z - w)
        d = a - b
        s = sum(a ** (k - 2 - i) * d ** i for i in range(k - 1))
        return np.exp(-z * z / 2) / np.sqrt(2 * np.pi) * b * s
    lo, hi = min(-10.0, w / 2 - 15), max(10.0, w / 2 + 15)
    v, _ = integrate.quad(f, lo, hi, points=[w / 2], epsabs=0, epsrel=1e-13, limit=500)
    return k * v


def _ptukey_direct(q, k, df):
    """Upper tail of the studentized range: int f_S(s) P(range >= q s) ds, S = sqrt(chi2(df) / df)."""
    from scipy import integrate, special
    if df > 1e7:
        return _prange_sf(q, k)
    c = np.log(2) + (df / 2) * np.log(df / 2) - special.gammaln(df / 2)

    def g(s):
        if s <= 0:
            return 0.0
        return np.exp(c + (df - 1) * np.log(s) - df * s * s / 2) * _prange_sf(q * s, k)
    # the integrand peaks near s* = sqrt((df - 1) / (df + q^2 / 2)) (for large q s, P(range >= q s) ~ exp(-(q s)^2 / 4))
    peak = np.sqrt((df - 1) / (df + q * q / 2))
    width = 1 / np.sqrt(2 * (df + q * q / 2))
    a, b = max(0.0, peak - 12 * width), peak + 12 * width
    v = 0.0
    for lo, hi in ((0, a), (a, peak), (peak, b), (b, np.inf)):
        if hi > lo:
            val, _ = integrate.quad(g, lo, hi, epsabs=0, epsrel=1e-12, limit=500)
            v += val
    return v


def _ptukey_sf(q, k, df):
    """P(Q >= q) for the studentized range (k means, df). SciPy's value where it is accurate; small
    probabilities (below TUKEY_DIRECT, where 1 - cdf loses digits) by direct integration."""
    from scipy import stats
    p = float(stats.studentized_range.sf(q, k, df))
    return p if p >= TUKEY_DIRECT else _ptukey_direct(q, k, df)


def _qtukey(level, k, df):
    """Quantile of the studentized range, by root finding on its distribution function (to 1e-12)."""
    from scipy import stats
    from scipy.optimize import brentq
    f = lambda q: float(stats.studentized_range.cdf(q, k, df)) - level
    hi = 10.0
    while f(hi) < 0:
        hi *= 2
    return brentq(f, 1e-8, hi, xtol=1e-13, rtol=1e-14, maxiter=500)


def _ncf_lambda(f, df1, df2, p):
    """Noncentrality lambda with P(F <= f; df1, df2, lambda) = p; 0 when even lambda = 0 gives less."""
    from scipy import stats
    from scipy.optimize import brentq
    cdf = lambda lam: float(stats.f.cdf(f, df1, df2)) if lam == 0 else float(stats.ncf.cdf(f, df1, df2, lam))
    if cdf(0) < p:
        return 0.0
    hi = max(10.0, f * df1 * 2)
    while cdf(hi) > p:
        hi *= 2
    return brentq(lambda lam: cdf(lam) - p, 0, hi, xtol=1e-12, rtol=1e-14, maxiter=1000)


def _levene_k(groups):
    """Levene's test (deviations from the group means) for k groups: (F, df1, df2, p)."""
    from scipy import stats
    z = [np.abs(x - x.mean()) for x in groups]
    zall = np.concatenate(z)
    n, k = len(zall), len(z)
    between = sum(len(zi) * (zi.mean() - zall.mean()) ** 2 for zi in z)
    within = sum(((zi - zi.mean()) ** 2).sum() for zi in z)
    df1, df2 = k - 1, n - k
    if within <= 0 or df2 <= 0:
        return None, df1, df2, None
    f = (between / df1) / (within / df2)
    return f, df1, df2, stats.f.sf(f, df1, df2)


def _anova_oneway(frame, options, roles):
    from scipy import stats
    level = float(options.get("ci_level", 0.95))
    a = (1 - level) / 2
    g = frame[roles["group"][0]]
    codes = sorted(int(c) for c in pd.unique(g.dropna()))
    out = []
    for name in roles["outcomes"]:
        y = frame[name]
        ok = y.notna() & g.notna()
        xs = {c: y[ok & (g == c)].to_numpy(dtype=float) for c in codes}
        groups = []
        for c in codes:
            x = xs[c]
            gr = {"code": c, "n": len(x)}
            if len(x):
                gr["mean"] = x.mean()
            if len(x) > 1:
                gr["sd"] = x.std(ddof=1)
                gr["se"] = gr["sd"] / np.sqrt(len(x))
                gr["shapiro_w"], gr["shapiro_p"] = _shapiro(x)
            groups.append({k: clean(v) for k, v in gr.items()})
        used = [c for c in codes if len(xs[c]) > 0]
        k, n = len(used), int(sum(len(xs[c]) for c in used))
        item = {"name": name, "groups": groups, "k": k, "n": n, "missing": int((g.notna() & y.isna()).sum())}
        if k >= 2 and n - k > 0:
            grand = np.concatenate([xs[c] for c in used]).mean()
            ssb = sum(len(xs[c]) * (xs[c].mean() - grand) ** 2 for c in used)
            ssw = sum(((xs[c] - xs[c].mean()) ** 2).sum() for c in used)
            df1, df2 = k - 1, n - k
            msb, msw = ssb / df1, ssw / df2
            item["classic"] = {"ss_between": ssb, "ss_within": ssw, "ss_total": ssb + ssw, "df1": df1, "df2": df2,
                               "ms_between": msb, "ms_within": msw}
            if msw > 0:
                f = msb / msw
                item["classic"].update({"f": f, "p": stats.f.sf(f, df1, df2)})
                lam_lo, lam_hi = _ncf_lambda(f, df1, df2, 1 - a), _ncf_lambda(f, df1, df2, a)
                item.update({
                    "eta2": ssb / (ssb + ssw), "eta2_ci_low": lam_lo / (lam_lo + df2),
                    "eta2_ci_high": lam_hi / (lam_hi + df2),
                    "omega2": (ssb - df1 * msw) / (ssb + ssw + msw),
                    "omega2_ci_low": max(0.0, (lam_lo - df1) / (lam_lo + df2 + 1)),
                    "omega2_ci_high": max(0.0, (lam_hi - df1) / (lam_hi + df2 + 1))})
            item["classic"] = {kk: clean(v) for kk, v in item["classic"].items()}
            # Welch (1951)
            if all(len(xs[c]) > 1 for c in used) and all(xs[c].var(ddof=1) > 0 for c in used):
                ns = np.array([len(xs[c]) for c in used], float)
                ms = np.array([xs[c].mean() for c in used])
                w = ns / np.array([xs[c].var(ddof=1) for c in used])
                wsum = w.sum()
                mstar = (w * ms).sum() / wsum
                lam = ((1 - w / wsum) ** 2 / (ns - 1)).sum()
                fa = (w * (ms - mstar) ** 2).sum() / (k - 1)
                fw = fa / (1 + 2 * (k - 2) / (k * k - 1) * lam)
                d2 = (k * k - 1) / (3 * lam)
                item["welch"] = {"f": clean(fw), "df1": k - 1, "df2": clean(d2), "p": clean(stats.f.sf(fw, k - 1, d2))}
            lf, l1, l2, lp = _levene_k([xs[c] for c in used])
            item.update({"levene_f": lf, "levene_df1": l1, "levene_df2": l2, "levene_p": lp})
            # post hoc: Tukey-Kramer and Games-Howell; difference = later group - earlier group
            tukey, gh = [], []
            q_t = _qtukey(level, k, df2) if msw > 0 else None
            for i in range(k):
                for j in range(i + 1, k):
                    xi, xj = xs[used[i]], xs[used[j]]
                    diff = xj.mean() - xi.mean()
                    if msw > 0:
                        se = np.sqrt(msw / 2 * (1 / len(xi) + 1 / len(xj)))
                        q = abs(diff) / se
                        tukey.append({"g1": used[i], "g2": used[j], "diff": diff, "se": se, "q": q,
                                      "p_adj": _ptukey_sf(q, k, df2), "ci_low": diff - q_t * se, "ci_high": diff + q_t * se})
                    if len(xi) > 1 and len(xj) > 1:
                        vi, vj = xi.var(ddof=1) / len(xi), xj.var(ddof=1) / len(xj)
                        if vi + vj > 0:
                            se = np.sqrt((vi + vj) / 2)
                            dfg = (vi + vj) ** 2 / (vi ** 2 / (len(xi) - 1) + vj ** 2 / (len(xj) - 1))
                            q = abs(diff) / se
                            qc = _qtukey(level, k, dfg)
                            gh.append({"g1": used[i], "g2": used[j], "diff": diff, "se": se, "df": dfg, "q": q,
                                       "p_adj": _ptukey_sf(q, k, dfg), "ci_low": diff - qc * se, "ci_high": diff + qc * se})
            item["tukey"] = [{kk: clean(v) for kk, v in r.items()} for r in tukey]
            item["games_howell"] = [{kk: clean(v) for kk, v in r.items()} for r in gh]
        keep = ("name", "groups", "classic", "welch", "tukey", "games_howell")
        out.append({kk: (v if kk in keep else clean(v)) for kk, v in item.items()})
    return {"tests": out}


ANALYSES.update({"anova_oneway": _anova_oneway})


# ---------------------------------------------------------------- linear regression (statsmodels)
def _ols_block(y, X, cols, level, robust):
    """One (cumulative) model: fit, coefficients with VIF and standardized betas."""
    import statsmodels.api as sm
    from statsmodels.stats.outliers_influence import variance_inflation_factor
    from scipy import stats
    fit = sm.OLS(y, X).fit()
    n, p = X.shape
    q = stats.t.ppf(0.5 + level / 2, n - p)
    sy = y.std(ddof=1)
    coefs = []
    if robust and (fit.get_influence().hat_matrix_diag > 1 - 1e-10).any():
        raise ValueError("HC3 standard errors cannot be computed: a case is fitted exactly (for example,"
                         " it is alone in its category); merge the category or turn HC3 off")
    hc3 = fit.HC3_se if robust else None
    for j, name in enumerate(["(Intercept)"] + cols):
        b, se = float(fit.params[j]), float(fit.bse[j])
        c = {"term": name, "b": b, "se": se, "t": b / se, "p": 2 * stats.t.sf(abs(b / se), n - p),
             "ci_low": b - q * se, "ci_high": b + q * se}
        if j > 0:
            c["beta"] = b * X[:, j].std(ddof=1) / sy
            c["vif"] = float(variance_inflation_factor(X, j)) if p > 2 else 1.0
        if robust:
            r = float(hc3[j])
            c.update({"se_hc3": r, "t_hc3": b / r, "p_hc3": 2 * stats.t.sf(abs(b / r), n - p),
                      "ci_low_hc3": b - q * r, "ci_high_hc3": b + q * r})
        coefs.append({k: (v if k == "term" else clean(v)) for k, v in c.items()})
    return fit, coefs


def _rank_sse(X, y):
    """Rank and residual sum of squares; the columns are scaled first, so units do not decide the rank."""
    size = np.sqrt((X ** 2).sum(0))
    Q = X[:, size > 0] / size[size > 0]
    u, s, _v = np.linalg.svd(Q, full_matrices=False)
    r = int((s > 1e-7 * s[0]).sum())
    e = y - u[:, :r] @ (u[:, :r].T @ y)
    return r, float(e @ e)


def _reset_white(y, X, fitted, resid):
    """Ramsey's (1969) RESET with the 2nd to 4th power of the predicted values, and White's (1980) test: N R2 of
    e^2 on the predictors, their squares and products."""
    from scipy import stats
    out = dict.fromkeys(("reset_f", "reset_df1", "reset_df2", "reset_p", "white_lm", "white_df", "white_p"))
    n, p = X.shape
    z = (fitted - fitted.mean()) / (fitted.std() or 1)
    r0, s0 = _rank_sse(X, y)
    r1, s1 = _rank_sse(np.column_stack([X, z ** 2, z ** 3, z ** 4]), y)
    if r1 > r0 and n - r1 > 0 and s1 > 1e-12 * float(((y - y.mean()) ** 2).sum()):
        f = (s0 - s1) / (r1 - r0) / (s1 / (n - r1))
        out.update({"reset_f": clean(f), "reset_df1": r1 - r0, "reset_df2": n - r1, "reset_p": clean(stats.f.sf(f, r1 - r0, n - r1))})
    Z = X[:, 1:]
    Z = (Z - Z.mean(0)) / np.where(Z.std(0) > 0, Z.std(0), 1)
    k = Z.shape[1]
    aux = np.column_stack([np.ones(n), Z] + [Z[:, i] * Z[:, j] for i in range(k) for j in range(i, k)])
    e2 = resid ** 2
    sst = float(((e2 - e2.mean()) ** 2).sum())
    if aux.shape[1] < n / 2 and sst > 0:
        r, sse = _rank_sse(aux, e2)
        lm = n * (1 - sse / sst)
        out.update({"white_lm": clean(lm), "white_df": r - 1, "white_p": clean(stats.chi2.sf(lm, r - 1))})
    return out


def _regression(frame, options, roles):
    import statsmodels.api as sm
    from statsmodels.stats.diagnostic import het_breuschpagan
    from statsmodels.stats.stattools import durbin_watson
    from scipy import stats
    level = float(options.get("ci_level", 0.95))
    robust = bool(options.get("robust", False))
    ycol = roles["outcome"][0]
    blocks = [list(b) for b in roles["blocks"]]
    allx = [c for b in blocks for c in b]
    data = frame[[ycol] + allx].dropna()
    n = len(data)
    y = data[ycol].to_numpy(float)
    out = {"n": n, "excluded": int(len(frame) - n), "blocks": []}
    if n < len(allx) + 2:
        raise ValueError(f"only {n} complete cases for {len(allx)} predictors; at least {len(allx) + 2} are needed")
    sst = float(((y - y.mean()) ** 2).sum())
    if sst == 0:
        raise ValueError("the outcome has the same value for every case")
    prev_r2, prev_k = 0.0, 0
    cols = []
    for b in blocks:
        cols = cols + b
        X = sm.add_constant(data[cols].to_numpy(float), has_constant="add")
        if np.linalg.matrix_rank(X) < X.shape[1]:
            raise ValueError("the predictors are perfectly collinear (one is a combination of the others)")
        fit, coefs = _ols_block(y, X, cols, level, robust)
        k = len(cols)
        df2 = n - k - 1
        r2 = float(fit.rsquared)
        dr2 = r2 - prev_r2
        fch = (dr2 / (k - prev_k)) / ((1 - r2) / df2) if r2 < 1 else None
        blk = {"k": k, "r2": r2, "adj_r2": float(fit.rsquared_adj), "f": float(fit.fvalue), "df1": k, "df2": df2,
               "p": float(fit.f_pvalue), "se_estimate": float(np.sqrt(fit.mse_resid)),
               "r2_change": dr2, "f_change": fch, "df1_change": k - prev_k, "df2_change": df2,
               "p_change": None if fch is None else stats.f.sf(fch, k - prev_k, df2),
               "coefficients": coefs}
        out["blocks"].append({kk: (v if kk == "coefficients" else clean(v)) for kk, v in blk.items()})
        prev_r2, prev_k = r2, k
    # diagnostics of the final model
    infl = fit.get_influence()
    resid = np.asarray(fit.resid, float)
    cooks = np.asarray(infl.cooks_distance[0], float)
    std = np.asarray(infl.resid_studentized_internal, float)
    lev = np.asarray(infl.hat_matrix_diag, float)
    # a case with leverage 1 is fitted exactly: its standardized residual and Cook's distance are 0/0
    exact = lev > 1 - 1e-10
    std, cooks = np.where(exact, np.nan, std), np.where(exact, np.nan, cooks)
    lev = np.where(exact, 1.0, lev)
    sw, sp = _shapiro(resid)
    lm, lmp, _, _ = het_breuschpagan(resid, X, robust=True)
    out["diagnostics"] = {k: clean(v) for k, v in {
        "shapiro_w": sw, "shapiro_p": sp, "bp_lm": lm, "bp_df": X.shape[1] - 1, "bp_p": lmp,
        "dw": durbin_watson(resid), "cooks_max": np.nan if exact.all() else np.nanmax(cooks), "n_cooks_large": int((cooks > 4 / n).sum()),
        "n_std_resid_large": int((np.abs(std) > 3).sum()), "leverage_max": lev.max()}.items()}
    if exact.any():
        out["diagnostics"]["n_exact"] = int(exact.sum())
    out["diagnostics"].update(_reset_white(y, X, np.asarray(fit.fittedvalues, float), resid))
    out["cases"] = {"fitted": [clean(v) for v in fit.fittedvalues], "resid": [clean(v) for v in resid],
                    "std_resid": [clean(v) for v in std], "cooks": [clean(v) for v in cooks],
                    "leverage": [clean(v) for v in lev]}
    return out


ANALYSES.update({"regression_linear": _regression})


# ---------------------------------------------------------------- binary logistic regression (statsmodels)
SEPARATION_P = 1e-8      # fitted probabilities closer than this to 0 or 1 count as separation


def _quantile7(x, probs):
    """Quantiles as R's quantile(type = 7)."""
    xs = np.sort(np.asarray(x, float))
    n = len(xs)
    out = []
    for p in probs:
        h = (n - 1) * p
        lo = int(np.floor(h))
        hi = min(lo + 1, n - 1)
        out.append(xs[lo] + (h - lo) * (xs[hi] - xs[lo]))
    return np.array(out)


def _hosmer_lemeshow(y, p, g=10):
    """Groups cut at the deciles of the fitted probabilities (as ResourceSelection::hoslem.test):
    intervals closed on the right, the lowest included; df = number of groups - 2."""
    breaks = np.unique(_quantile7(p, np.linspace(0, 1, g + 1)))
    if len(breaks) < 3:
        return None, None, None, 0
    idx = np.searchsorted(breaks, p, side="left")      # (b[k-1], b[k]] -> k
    idx[idx == 0] = 1
    stat, groups = 0.0, 0
    for k in range(1, len(breaks)):
        m = idx == k
        if not m.any():
            continue
        groups += 1
        o1, e1 = y[m].sum(), p[m].sum()
        o0, e0 = m.sum() - o1, m.sum() - e1
        stat += (o1 - e1) ** 2 / e1 + (o0 - e0) ** 2 / e0
    from scipy import stats
    df = groups - 2
    return stat, df, (stats.chi2.sf(stat, df) if df > 0 else None), groups


def _logistic(frame, options, roles):
    import statsmodels.api as sm
    from scipy import stats
    level = float(options.get("ci_level", 0.95))
    cutoff = float(options.get("cutoff", 0.5))
    ycol = roles["outcome"][0]
    blocks = [list(b) for b in roles["blocks"]]
    allx = [c for b in blocks for c in b]
    data = frame[[ycol] + allx].dropna()
    n = len(data)
    y = data[ycol].to_numpy(float)
    events = int(y.sum())
    out = {"n": n, "excluded": int(len(frame) - n), "events": events, "blocks": []}
    if n < len(allx) + 2:
        raise ValueError(f"only {n} complete cases for {len(allx)} predictors; at least {len(allx) + 2} are needed")
    if events == 0 or events == n:
        raise ValueError("all analysed cases are in the same outcome category")
    p0 = events / n
    null_dev = -2 * (events * np.log(p0) + (n - events) * np.log(1 - p0))
    out["null_deviance"] = null_dev
    q = stats.norm.ppf(0.5 + level / 2)
    prev_dev, prev_k = null_dev, 0
    cols = []
    fit = X = None
    for b in blocks:
        cols = cols + b
        X = sm.add_constant(data[cols].to_numpy(float), has_constant="add")
        if np.linalg.matrix_rank(X) < X.shape[1]:
            raise ValueError("the predictors are perfectly collinear (one is a combination of the others)")
        k = len(cols)
        with np.errstate(all="ignore"):
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                try:
                    fit = sm.GLM(y, X, family=sm.families.Binomial()).fit(maxiter=100, tol=1e-12)
                    pfit = np.asarray(fit.fittedvalues, float)
                    converged = bool(fit.converged)
                except Exception:            # perfect separation stops statsmodels
                    fit, pfit, converged = None, None, False
        sep = (not converged) or pfit is None or bool(np.any(pfit < SEPARATION_P) or np.any(pfit > 1 - SEPARATION_P))
        blk = {"k": k, "separation": sep}
        if not sep:
            dev = float(fit.deviance)
            chi = null_dev - dev
            ch = prev_dev - dev
            cs = 1 - np.exp((dev - null_dev) / n)
            blk.update({"deviance": dev, "chi2": chi, "df": k, "p": stats.chi2.sf(chi, k),
                        "chi2_change": ch, "df_change": k - prev_k, "p_change": stats.chi2.sf(ch, k - prev_k),
                        "cox_snell_r2": cs, "nagelkerke_r2": cs / (1 - np.exp(-null_dev / n)),
                        "mcfadden_r2": 1 - dev / null_dev})
            coefs = []
            for j, name in enumerate(["(Intercept)"] + cols):
                bj, se = float(fit.params[j]), float(fit.bse[j])
                coefs.append({"term": name, "b": bj, "se": se, "z": bj / se, "p": 2 * stats.norm.sf(abs(bj / se)),
                              "or": np.exp(bj), "or_ci_low": np.exp(bj - q * se), "or_ci_high": np.exp(bj + q * se)})
            blk["coefficients"] = [{kk: (v if kk == "term" else clean(v)) for kk, v in c.items()} for c in coefs]
            prev_dev, prev_k = dev, k
        out["blocks"].append({kk: (v if kk in ("coefficients", "separation") else clean(v)) for kk, v in blk.items()})
        if sep:
            break
    last = out["blocks"][-1]
    if not last["separation"]:
        p = np.asarray(fit.fittedvalues, float)
        hl, hdf, hp, groups = _hosmer_lemeshow(y, p)
        pred = (p >= cutoff).astype(int)
        tab = {"obs0_pred0": int(((y == 0) & (pred == 0)).sum()), "obs0_pred1": int(((y == 0) & (pred == 1)).sum()),
               "obs1_pred0": int(((y == 1) & (pred == 0)).sum()), "obs1_pred1": int(((y == 1) & (pred == 1)).sum())}
        out["hosmer_lemeshow"] = {"chi2": clean(hl), "df": hdf, "p": clean(hp), "groups": groups}
        out["classification"] = {**tab, "cutoff": cutoff}
    out["null_deviance"] = clean(null_dev)
    return out


ANALYSES.update({"regression_logistic": _logistic})
NEEDS_STATSMODELS.add("regression_logistic")


# ---------------------------------------------------------------- nonparametric tests (normal approximation)
def _ties(r):
    """sum(t^3 - t) over groups of tied values."""
    _v, t = np.unique(r, return_counts=True)
    return float((t ** 3 - t).sum())


def _z_p(z, alt):
    from scipy import stats
    if z is None:
        return None
    if alt == "greater":
        return stats.norm.sf(z)
    if alt == "less":
        return stats.norm.cdf(z)
    return 2 * stats.norm.sf(abs(z))


def _rb_ci(r, se, level):
    """Confidence interval of a rank-biserial correlation through Fisher's z (as R's effectsize)."""
    from scipy import stats
    if r is None or se is None or not np.isfinite(se):
        return None, None
    if abs(r) >= 1:
        return r, r
    q = stats.norm.ppf(0.5 + level / 2)
    z = np.arctanh(r)
    return np.tanh(z - q * se), np.tanh(z + q * se)


def _mannwhitney(frame, options, roles):
    from scipy import stats
    alt, level = options.get("alternative", "two-sided"), float(options.get("ci_level", 0.95))
    g = frame[roles["group"][0]]
    out = []
    for name in roles["outcomes"]:
        y = frame[name]
        ok = y.notna() & g.isin([1.0, 2.0])
        x1 = y[ok & (g == 1)].to_numpy(float)
        x2 = y[ok & (g == 2)].to_numpy(float)
        n1, n2 = len(x1), len(x2)
        item = {"name": name, "n1": n1, "n2": n2, "missing": int((g.isin([1.0, 2.0]) & y.isna()).sum())}
        if n1:
            item["median1"] = float(np.median(x1))
        if n2:
            item["median2"] = float(np.median(x2))
        if n1 and n2:
            r = stats.rankdata(np.concatenate([x1, x2]))
            n = n1 + n2
            r1 = r[:n1].sum()
            u1 = r1 - n1 * (n1 + 1) / 2
            var = n1 * n2 / 12 * ((n + 1) - _ties(r) / (n * (n - 1))) if n > 1 else 0
            item.update({"mean_rank1": r1 / n1, "mean_rank2": r[n1:].mean(), "sum_rank1": r1, "u": u1,
                         "u2": n1 * n2 - u1, "rank_biserial": 2 * u1 / (n1 * n2) - 1})
            if var > 0:
                z = (u1 - n1 * n2 / 2) / np.sqrt(var)
                lo, hi = _rb_ci(item["rank_biserial"], np.sqrt((n1 + n2 + 1) / (3 * n1 * n2)), level)
                item.update({"z": z, "p": _z_p(z, alt), "r": z / np.sqrt(n), "rb_ci_low": lo, "rb_ci_high": hi})
        out.append({k: (v if k == "name" else clean(v)) for k, v in item.items()})
    return {"tests": out}


def _signed_rank(d, alt, level):
    """Wilcoxon signed-rank test of differences d (zeros dropped, as R and SPSS)."""
    from scipy import stats
    d = d[d != 0]
    n = len(d)
    item = {"n_nonzero": n}
    if n == 0:
        return item
    r = stats.rankdata(np.abs(d))
    wp, wm = r[d > 0].sum(), r[d < 0].sum()
    var = n * (n + 1) * (2 * n + 1) / 24 - _ties(r) / 48
    rb = (wp - wm) / (wp + wm)
    item.update({"w_plus": wp, "w_minus": wm, "rank_biserial": rb})
    if var > 0:
        z = (wp - n * (n + 1) / 4) / np.sqrt(var)
        lo, hi = _rb_ci(rb, np.sqrt((2 * n ** 3 + 3 * n ** 2 + n) / 6) / ((n ** 2 + n) / 2), level)
        item.update({"z": z, "p": _z_p(z, alt), "r": z / np.sqrt(n), "rb_ci_low": lo, "rb_ci_high": hi})
    return item


def _wilcoxon_paired(frame, options, roles):
    alt, level = options.get("alternative", "two-sided"), float(options.get("ci_level", 0.95))
    out = []
    for a, b in zip(roles["first"], roles["second"]):
        ok = frame[a].notna() & frame[b].notna()
        x, y = frame[a][ok].to_numpy(float), frame[b][ok].to_numpy(float)
        item = {"first": a, "second": b, "n": len(x), "missing": int((~ok).sum())}
        if len(x):
            item.update({"median1": float(np.median(x)), "median2": float(np.median(y)),
                         "median_diff": float(np.median(x - y))})
            item.update(_signed_rank(x - y, alt, level))
        out.append({k: (v if k in ("first", "second") else clean(v)) for k, v in item.items()})
    return {"tests": out}


def _wilcoxon_one(frame, options, roles):
    alt, level = options.get("alternative", "two-sided"), float(options.get("ci_level", 0.95))
    mu = float(options.get("test_value", 0.0))
    out = []
    for name in roles["variables"]:
        x = frame[name].dropna().to_numpy(float)
        item = {"name": name, "n": len(x), "missing": int(frame[name].isna().sum())}
        if len(x):
            item["median"] = float(np.median(x))
            item.update(_signed_rank(x - mu, alt, level))
        out.append({k: (v if k == "name" else clean(v)) for k, v in item.items()})
    return {"tests": out}


def _kruskal(frame, options, roles):
    from scipy import stats
    g = frame[roles["group"][0]]
    codes = sorted(int(c) for c in pd.unique(g.dropna()))
    out = []
    for name in roles["outcomes"]:
        y = frame[name]
        ok = y.notna() & g.notna()
        xs = {c: y[ok & (g == c)].to_numpy(float) for c in codes}
        used = [c for c in codes if len(xs[c])]
        allx = np.concatenate([xs[c] for c in used]) if used else np.array([])
        n, k = len(allx), len(used)
        r = stats.rankdata(allx) if n else allx
        groups, start, rank_of = [], 0, {}
        for c in codes:
            gr = {"code": c, "n": len(xs[c])}
            if len(xs[c]):
                rr = r[start:start + len(xs[c])]
                start += len(xs[c])
                rank_of[c] = rr
                gr.update({"median": float(np.median(xs[c])), "mean_rank": rr.mean()})
            groups.append({kk: clean(v) for kk, v in gr.items()})
        item = {"name": name, "groups": groups, "n": n, "k": k, "missing": int((g.notna() & y.isna()).sum())}
        tie = _ties(r) if n else 0
        corr = 1 - tie / (n ** 3 - n) if n > 1 else 0
        if k >= 2 and corr > 0:
            h = (12 / (n * (n + 1)) * sum(rank_of[c].sum() ** 2 / len(rank_of[c]) for c in used) - 3 * (n + 1)) / corr
            item.update({"h": h, "df": k - 1, "p": stats.chi2.sf(h, k - 1), "epsilon2": h * (n + 1) / (n ** 2 - 1)})
            # Dunn (1964) with the tie correction, Holm-adjusted
            s2 = n * (n + 1) / 12 - tie / (12 * (n - 1))
            pairs = []
            for i in range(k):
                for j in range(i + 1, k):
                    ci, cj = used[i], used[j]
                    diff = rank_of[cj].mean() - rank_of[ci].mean()
                    z = diff / np.sqrt(s2 * (1 / len(rank_of[ci]) + 1 / len(rank_of[cj])))
                    pairs.append({"g1": ci, "g2": cj, "diff": diff, "z": z, "p": 2 * stats.norm.sf(abs(z))})
            adj = _holm([p["p"] for p in pairs])
            for p, a in zip(pairs, adj):
                p["p_adj"] = a
            item["dunn"] = [{kk: clean(v) for kk, v in p.items()} for p in pairs]
        keep = ("name", "groups", "dunn")
        out.append({kk: (v if kk in keep else clean(v)) for kk, v in item.items()})
    return {"tests": out}


def _friedman(frame, options, roles):
    from scipy import stats
    names = list(roles["measures"])
    d = frame[names].dropna()
    n, k = d.shape
    out = {"n": n, "k": k, "missing": int(len(frame) - n),
           "measures": [{"name": c, "median": clean(float(np.median(d[c]))) if n else None} for c in names]}
    if n >= 1 and k >= 2:
        r = np.apply_along_axis(stats.rankdata, 1, d.to_numpy(float))
        rs = r.sum(axis=0)
        tie = sum(_ties(row) for row in r)
        corr = 1 - tie / (n * k * (k * k - 1))
        for m, s in zip(out["measures"], rs):
            m["mean_rank"] = clean(s / n)
        if corr > 0:
            q = (12 / (n * k * (k + 1)) * (rs ** 2).sum() - 3 * n * (k + 1)) / corr
            out.update({"chi2": clean(q), "df": k - 1, "p": clean(stats.chi2.sf(q, k - 1)),
                        "kendall_w": clean(q / (n * (k - 1)))})
    return out


ANALYSES.update({"mannwhitney": _mannwhitney, "wilcoxon_paired": _wilcoxon_paired, "wilcoxon_one": _wilcoxon_one,
                 "kruskal": _kruskal, "friedman": _friedman})


# ---------------------------------------------------------------- scale reliability
HEYWOOD = 0.005          # a uniqueness below this: the one-factor model has no proper solution


def _one_factor(R):
    """Maximum likelihood one-factor model of a correlation matrix by Fisher scoring:
    (loadings, status), status "ok", "heywood" (a uniqueness at its limit) or "failed"."""
    k = len(R)
    w, v = np.linalg.eigh(R)
    if w[0] < 1e-10:
        return None, "failed"
    lam = v[:, -1] * np.sqrt(w[-1])
    lam = lam * (1 if lam.sum() >= 0 else -1) * 0.9
    psi = np.maximum(1 - lam ** 2, 0.1)

    def fit(lam, psi):
        s = np.outer(lam, lam) + np.diag(psi)
        return np.linalg.slogdet(s)[1] + np.trace(np.linalg.solve(s, R))
    f = fit(lam, psi)
    for _ in range(2000):
        S = np.outer(lam, lam) + np.diag(psi)
        W = np.linalg.inv(S)
        G = W @ (S - R) @ W
        g = np.concatenate([2 * G @ lam, np.diag(G)])
        wl = W @ lam
        ll = 2 * (np.outer(wl, wl) + W * (lam @ wl))
        lp = 2 * W * wl[None, :]
        try:
            step = -np.linalg.solve(np.block([[ll, lp], [lp.T, W ** 2]]), g)
        except np.linalg.LinAlgError:
            return None, "failed"
        t = 1.0
        while t > 1e-10:
            l2, p2 = lam + t * step[:k], psi + t * step[k:]
            if p2.min() > 0:
                f2 = fit(l2, p2)
                if f2 <= f + 1e-12:
                    break
            t /= 2
        else:
            return None, "heywood" if psi.min() < HEYWOOD else "failed"
        lam, psi, f = l2, p2, f2
        if psi.min() < HEYWOOD / 10:
            return None, "heywood"
        if np.abs(step).max() < 1e-13:
            break
    else:
        if np.abs(step).max() > 1e-9:
            return None, "failed"
    if psi.min() < HEYWOOD:
        return None, "heywood"
    return lam * (1 if lam.sum() >= 0 else -1), "ok"


def _alpha_of(C):
    k = len(C)
    total = C.sum()
    return k / (k - 1) * (1 - np.trace(C) / total) if k > 1 and total > 0 else np.nan


def _reliability(frame, options, roles):
    from scipy import stats
    names = list(roles["items"])
    level = float(options.get("ci_level", 0.95))
    d = frame[names].dropna()
    X = d.to_numpy(float)
    n, k = X.shape
    if n < 3:
        raise ValueError("fewer than 3 cases answered all items")
    constant = [m for m, x in zip(names, X.T) if x.max() == x.min()]
    if constant:
        raise ValueError(f"'{constant[0]}' has the same value in all cases used; leave it out")
    C = np.cov(X, rowvar=False)
    sd = np.sqrt(np.diag(C))
    R = C / np.outer(sd, sd)
    np.fill_diagonal(R, 1)
    off = R[np.triu_indices(k, 1)]
    total = X.sum(axis=1)
    alpha = _alpha_of(C)
    out = {"n": n, "k": k, "n_missing": int(len(frame) - n), "alpha": alpha,
           "alpha_std": k * off.mean() / (1 + (k - 1) * off.mean()),
           "mean_r": off.mean(), "min_r": off.min(), "max_r": off.max(),
           "scale_mean": total.mean(), "scale_sd": total.std(ddof=1)}
    if np.isfinite(alpha):
        df1, df2 = n - 1, (n - 1) * (k - 1)
        out["alpha_ci_low"] = 1 - (1 - alpha) * stats.f.isf((1 - level) / 2, df1, df2)
        out["alpha_ci_high"] = 1 - (1 - alpha) * stats.f.ppf((1 - level) / 2, df1, df2)
    if k == 2:
        out["spearman_brown"] = 2 * off[0] / (1 + off[0])
        lam, status = None, "two_items"
    else:
        lam, status = _one_factor(R)
    if status == "ok":
        s1 = (lam * sd).sum() ** 2
        out["omega"] = s1 / (s1 + ((1 - lam ** 2) * sd ** 2).sum())
    out = {key: clean(v) for key, v in out.items()}
    out["omega_status"] = status
    items = []
    for i, m in enumerate(names):
        rest = np.delete(np.arange(k), i)
        cr = C[i, rest].sum()
        vr = C[np.ix_(rest, rest)].sum()
        items.append({"name": m, **{a: clean(b) for a, b in {
            "mean": X[:, i].mean(), "sd": sd[i], "r_drop": cr / (sd[i] * np.sqrt(vr)) if vr > 0 else np.nan,
            "alpha_drop": _alpha_of(C[np.ix_(rest, rest)]) if k > 2 else np.nan,
            "loading": lam[i] if lam is not None else np.nan}.items()}})
    out["items"] = items
    return out


from . import designs, mediation  # noqa: E402
from .factor import factor_analysis  # noqa: E402

ANALYSES.update({"reliability": _reliability, "factor": factor_analysis, **designs.ANALYSES, **mediation.ANALYSES})
