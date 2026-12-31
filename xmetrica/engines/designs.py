"""Factorial and repeated-measures analysis of variance, and the overview of missing values.

  Two-way (between subjects), Type III: factors coded with sum-to-zero contrasts; the SS of an effect is the
  increase of the residual SS when its columns are left out of the full model (Fox, 2016).
  Estimated marginal means: unweighted means of the cell means. Their differences: Tukey-Kramer with the pooled
  error, q = |d| / (se / sqrt(2)). Simple effects: one factor within a level of the other, tested with the pooled error.
  Repeated measures: SS between measurements / SS (measurements x cases). Sphericity: Mauchly (1940) with the
  second-order chi-square approximation (Anderson, 2003, as in R's mauchly.test). epsilon: Greenhouse-Geisser
  tr(S)^2 / (p tr(S^2)), Huynh-Feldt (n p e - 2) / (p (n - 1 - p e)), S = covariance of p orthonormal contrasts.

Copyright (C) 2026 Tihomir Veselinovi\u0107 - GPL-3.0-or-later
"""
from __future__ import annotations

import numpy as np
from scipy import stats

from .base import clean


def _clean(d: dict) -> dict:
    return {k: (v if isinstance(v, (list, dict, str)) else clean(v)) for k, v in d.items()}


def _sse(X, y):
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    return float(e @ e)


def _effects(code, k):
    """Sum-to-zero coding: level k is -1 in every column."""
    X = np.zeros((len(code), k - 1))
    for j in range(1, k):
        X[code == j, j - 1] = 1
    X[code == k] = -1
    return X


def anova_twoway(frame, options, roles):
    from .python_engine import _holm, _levene_k, _ncf_lambda, _ptukey_sf, _qtukey, _shapiro
    level = float(options.get("ci_level", 0.95))
    tail = (1 - level) / 2
    y, a, b = (frame[roles[r][0]] for r in ("outcome", "factor_a", "factor_b"))
    ok = y.notna() & a.notna() & b.notna()
    n_all, ka, kb = len(y), int(a.max()), int(b.max())
    y, a, b = y[ok].to_numpy(float), a[ok].to_numpy(int), b[ok].to_numpy(int)
    n = len(y)
    xs = [[y[(a == i) & (b == j)] for j in range(1, kb + 1)] for i in range(1, ka + 1)]
    ns = np.array([[len(x) for x in r] for r in xs])
    if (ns == 0).any():
        raise ValueError("a combination of the two factors has no cases; the interaction cannot be estimated")
    if n <= ka * kb:
        raise ValueError("every combination of the two factors has only one case; the error cannot be estimated")
    m = np.array([[x.mean() for x in r] for r in xs])
    cells = []
    for i in range(ka):
        for j in range(kb):
            x = xs[i][j]
            s = x.std(ddof=1) if len(x) > 1 else np.nan
            cells.append(_clean({"a": i + 1, "b": j + 1, "n": len(x), "mean": m[i, j], "sd": s,
                                 "se": s / np.sqrt(len(x))}))
    resid = y - m[a - 1, b - 1]
    sse = float(resid @ resid)
    dfe = n - ka * kb
    out = {"n": n, "missing": n_all - n, "balanced": bool((ns == ns[0, 0]).all()), "cells": cells}
    if sse <= 1e-12 * float(((y - y.mean()) ** 2).sum()) or sse == 0:
        raise ValueError("the outcome does not vary within the combinations of the two factors")
    mse = sse / dfe
    A, B = _effects(a, ka), _effects(b, kb)
    AB = np.column_stack([A[:, i] * B[:, j] for i in range(ka - 1) for j in range(kb - 1)])
    one = np.ones((n, 1))
    eff = []
    for term, rest, df in (("a", (B, AB), ka - 1), ("b", (A, AB), kb - 1), ("ab", (A, B), (ka - 1) * (kb - 1))):
        ss = _sse(np.hstack((one,) + rest), y) - sse
        f = ss / df / mse
        lo, hi = _ncf_lambda(f, df, dfe, 1 - tail), _ncf_lambda(f, df, dfe, tail)
        eff.append(_clean({"term": term, "ss": ss, "df": df, "ms": ss / df, "f": f, "p": stats.f.sf(f, df, dfe),
                           "eta2p": ss / (ss + sse), "eta2p_ci_low": lo / (lo + dfe), "eta2p_ci_high": hi / (hi + dfe)}))
    out["effects"] = eff
    out["residual"] = _clean({"ss": sse, "df": dfe, "ms": mse})
    out["total"] = _clean({"ss": float(((y - y.mean()) ** 2).sum()), "df": n - 1})
    out["r2"] = clean(1 - sse / out["total"]["ss"])
    lf, l1, l2, lp = _levene_k([x for r in xs for x in r])
    w, p = _shapiro(resid)
    out.update(_clean({"levene_f": lf, "levene_df1": l1, "levene_df2": l2, "levene_p": lp, "shapiro_w": w,
                       "shapiro_p": p}))
    tq = stats.t.ppf(0.5 + level / 2, dfe)
    for key, means, inv in (("a", m.mean(1), (1 / ns).sum(1) / kb ** 2), ("b", m.mean(0), (1 / ns).sum(0) / ka ** 2)):
        k = len(means)
        se = np.sqrt(mse * inv)
        out[f"emm_{key}"] = [_clean({"code": i + 1, "mean": means[i], "se": se[i], "ci_low": means[i] - tq * se[i],
                                     "ci_high": means[i] + tq * se[i]}) for i in range(k)]
        qc = _qtukey(level, k, dfe)
        pairs = []
        for i in range(k):
            for j in range(i + 1, k):
                d, sd = means[j] - means[i], np.sqrt(mse * (inv[i] + inv[j]))
                h = qc * sd / np.sqrt(2)
                pairs.append(_clean({"g1": i + 1, "g2": j + 1, "diff": d, "se": sd,
                                     "p_adj": _ptukey_sf(abs(d) / sd * np.sqrt(2), k, dfe), "ci_low": d - h, "ci_high": d + h}))
        out[f"pairs_{key}"] = pairs
    simple = []
    for key, M, N in (("a", m.T, ns.T), ("b", m, ns)):          # rows: the levels of the other factor
        rows = []
        for j in range(len(M)):
            g = (N[j] * M[j]).sum() / N[j].sum()
            ss, df = float((N[j] * (M[j] - g) ** 2).sum()), M.shape[1] - 1
            f = ss / df / mse
            rows.append({"factor": key, "at": j + 1, "f": f, "df1": df, "df2": dfe, "p": stats.f.sf(f, df, dfe)})
        for r, q in zip(rows, _holm([r["p"] for r in rows])):
            simple.append(_clean({**r, "p_adj": q}))
    out["simple"] = simple
    return out


def anova_rm(frame, options, roles):
    from .python_engine import _holm, _shapiro
    level = float(options.get("ci_level", 0.95))
    names = list(roles["measures"])
    d = frame[names].dropna().to_numpy(float)
    n, k = d.shape
    out = {"n": n, "k": k, "missing": int(len(frame) - n)}
    if n < 2 or n <= k - 1:
        raise ValueError("too few cases with all measurements; there must be at least as many cases as measurements")
    grand = d.mean()
    ssm = n * float(((d.mean(0) - grand) ** 2).sum())
    sss = k * float(((d.mean(1) - grand) ** 2).sum())
    R = d - d.mean(0) - d.mean(1)[:, None] + grand
    sse = float((R ** 2).sum())
    if sse <= 1e-14 * max(float(((d - grand) ** 2).sum()), 1e-300):
        raise ValueError("all cases change in exactly the same way; the error cannot be estimated")
    q = stats.t.ppf(0.5 + level / 2, n - 1)
    out["measures"] = []
    for i, name in enumerate(names):
        x = d[:, i]
        se = x.std(ddof=1) / np.sqrt(n)
        w, p = _shapiro(R[:, i])
        out["measures"].append(_clean({"name": name, "mean": x.mean(), "sd": x.std(ddof=1), "se": se,
                                       "ci_low": x.mean() - q * se, "ci_high": x.mean() + q * se,
                                       "shapiro_w": w, "shapiro_p": p}))
    df1, df2 = k - 1, (k - 1) * (n - 1)
    f = (ssm / df1) / (sse / df2)
    p_ = k - 1
    H = np.array([[1 / np.sqrt(i * (i + 1)) if j < i else -i / np.sqrt(i * (i + 1)) if j == i else 0.0
                   for j in range(k)] for i in range(1, k)])           # Helmert: orthonormal contrasts
    S = H @ np.atleast_2d(np.cov(d.T)) @ H.T
    gg = min(1.0, np.trace(S) ** 2 / (p_ * np.trace(S @ S)))
    den = p_ * (n - 1 - p_ * gg)
    hf = min(1.0, (n * p_ * gg - 2) / den) if den > 0 else 1.0
    hf = max(hf, gg)
    out["effect"] = _clean({"ss": ssm, "df1": df1, "ms": ssm / df1, "f": f, "df2": df2, "p": stats.f.sf(f, df1, df2),
                            "gg": gg, "gg_df1": gg * df1, "gg_df2": gg * df2, "gg_p": stats.f.sf(f, gg * df1, gg * df2),
                            "hf": hf, "hf_df1": hf * df1, "hf_df2": hf * df2, "hf_p": stats.f.sf(f, hf * df1, hf * df2),
                            "eta2p": ssm / (ssm + sse), "eta2g": ssm / (ssm + sss + sse)})
    out["residual"] = _clean({"ss": sse, "df": df2, "ms": sse / df2})
    out["subjects"] = _clean({"ss": sss, "df": n - 1})
    if k > 2:
        W = float(np.exp(np.linalg.slogdet(S)[1] - p_ * np.log(np.trace(S) / p_)))
        nu = n - 1
        df = p_ * (p_ + 1) // 2 - 1
        rho = 1 - (2 * p_ ** 2 + p_ + 2) / (6 * p_ * nu)
        w2 = (p_ + 2) * (p_ - 1) * (p_ - 2) * (2 * p_ ** 3 + 6 * p_ ** 2 + 3 * p_ + 2) / (288 * (nu * p_ * rho) ** 2)
        z = -nu * rho * np.log(W)
        p1, p2 = stats.chi2.sf(z, df), stats.chi2.sf(z, df + 4)
        out["mauchly"] = _clean({"w": W, "chi2": z, "df": df, "p": min(1.0, max(0.0, p1 + w2 * (p2 - p1)))})
    pairs = []
    for i in range(k):
        for j in range(i + 1, k):
            x = d[:, j] - d[:, i]
            s = x.std(ddof=1)
            if s == 0:
                pairs.append({"m1": i + 1, "m2": j + 1, "diff": x.mean(), "se": 0.0, "t": None, "df": n - 1, "p": None,
                              "dz": None, "ci_low": x.mean(), "ci_high": x.mean()})
                continue
            se = s / np.sqrt(n)
            t = x.mean() / se
            pairs.append({"m1": i + 1, "m2": j + 1, "diff": x.mean(), "se": se, "t": t, "df": n - 1,
                          "p": 2 * stats.t.sf(abs(t), n - 1), "dz": x.mean() / s,
                          "ci_low": x.mean() - q * se, "ci_high": x.mean() + q * se})
    adj = _holm([r["p"] for r in pairs])
    out["pairs"] = [_clean({**r, "p_adj": a}) for r, a in zip(pairs, adj)]
    return out


def missing_overview(frame, options, roles):
    names = list(roles["variables"])
    M = frame[names].isna().to_numpy()
    n, k = M.shape
    per_case = M.sum(1)
    keys: dict = {}
    for row in M:
        key = "".join("1" if x else "0" for x in row)
        keys[key] = keys.get(key, 0) + 1
    pats = sorted(keys.items(), key=lambda x: (-x[1], x[0]))
    return {"n": n, "k": k, "variables": [{"name": v, "missing": int(M[:, i].sum()), "share": clean(M[:, i].mean() if n else 0.0)}
                                          for i, v in enumerate(names)],
            "complete": int((per_case == 0).sum()), "empty": int((per_case == k).sum()), "cells_missing": int(M.sum()),
            "cases": [{"missing": int(c), "n": int((per_case == c).sum())} for c in np.unique(per_case)],
            "n_patterns": len(pats), "patterns": [{"pattern": p, "n": c} for p, c in pats[:15]]}


ANALYSES = {"anova_twoway": anova_twoway, "anova_rm": anova_rm, "missing_overview": missing_overview}
