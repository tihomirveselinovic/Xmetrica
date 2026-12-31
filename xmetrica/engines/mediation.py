"""Mediation (one mediator, bootstrap interval of the indirect effect) and moderation (interaction, simple slopes,
Johnson-Neyman region), both with ordinary least squares.

  Mediation: M = X + covariates gives a; Y = X + M + covariates gives b and c'; Y = X + covariates gives c;
  c = c' + ab. The interval of ab is the percentile bootstrap (Preacher & Hayes, 2008). Both engines draw the same
  samples: every sample has its own stream of MRG32k3a (L'Ecuyer, 1999), which is exact in double precision.
  Moderation: Y = X + W + XW + covariates. Slope of X at w: b1 + b3 w, variance v11 + 2 w v13 + w^2 v33.
  Johnson-Neyman: the w for which the slope is just significant, (b1 + b3 w)^2 = t^2 (v11 + 2 w v13 + w^2 v33).

Copyright (C) 2026 Tihomir Veselinovi\u0107 - GPL-3.0-or-later
"""
from __future__ import annotations

import numpy as np
from scipy import stats

from .base import clean

M1, M2 = 4294967087, 4294944443
BLOCK = 500                      # samples computed at once


def _clean(d: dict) -> dict:
    return {k: (v if isinstance(v, (list, dict, str)) else clean(v)) for k, v in d.items()}


def _step(s):
    p1 = (1403580 * s[1] - 810728 * s[0]) % M1
    p2 = (527612 * s[5] - 1370589 * s[3]) % M2
    u = (p1 - p2) % M1
    return [s[1], s[2], p1, s[4], s[5], p2], u


def streams(sets, seed):
    """Six starting values for every sample, drawn from one generator started with the seed."""
    s = [int(seed)] * 6
    out = np.empty((sets, 6))
    for i in range(sets):
        for j in range(6):
            s, u = _step(s)
            out[i, j] = 1 + u % (M2 - 1)
    return [out[:, j] for j in range(6)]


def sample_counts(n, sets, seed):
    """How often each case is in each bootstrap sample (sets x n)."""
    s = streams(sets, seed)
    W = np.zeros((sets, n))
    rows = np.arange(sets)
    for _ in range(n):
        s, u = _step(s)
        np.add.at(W, (rows, np.floor(np.where(u == 0, M1, u) / (M1 + 1) * n).astype(int)), 1)
    return W


def _ols(y, X, names, level):
    n, p = X.shape
    if n <= p:
        raise ValueError(f"only {n} complete cases for {p - 1} predictors; at least {p + 1} are needed")
    if np.linalg.matrix_rank(X) < p:
        raise ValueError("the predictors are perfectly collinear (one is a combination of the others)")
    sst = float(((y - y.mean()) ** 2).sum())
    if sst == 0:
        raise ValueError("the outcome has the same value for every case")
    V0 = np.linalg.inv(X.T @ X)
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    df = n - p
    mse = float(e @ e) / df
    r2 = 1 - float(e @ e) / sst
    se = np.sqrt(np.diag(V0) * mse)
    q = stats.t.ppf(0.5 + level / 2, df)
    f = r2 / (p - 1) / ((1 - r2) / df) if r2 < 1 else np.nan
    model = _clean({"r2": r2, "adj_r2": 1 - (1 - r2) * (n - 1) / df, "f": f, "df1": p - 1, "df2": df,
                    "p": stats.f.sf(f, p - 1, df)})
    model["coefficients"] = [_clean({"term": t, "b": b[j], "se": se[j], "t": b[j] / se[j], "p": 2 * stats.t.sf(abs(b[j] / se[j]), df),
                                     "ci_low": b[j] - q * se[j], "ci_high": b[j] + q * se[j]}) for j, t in enumerate(names)]
    return b, V0 * mse, df, e, model


def mediation(frame, options, roles):
    level = float(options.get("ci_level", 0.95))
    sets, seed = int(options.get("samples", 5000)), int(options.get("seed", 12345))
    y, x, m = (roles[r][0] for r in ("outcome", "predictor", "mediator"))
    cov = list(roles.get("covariates", []))
    d = frame[[y, x, m] + cov].dropna().to_numpy(float)
    n = len(d)
    Y, X, M, C = d[:, 0], d[:, 1], d[:, 2], d[:, 3:]
    one = np.ones(n)
    ba, _, _, _, ma = _ols(M, np.column_stack([one, X, C]), ["(Intercept)", x] + cov, level)
    bb, _, _, e, mb = _ols(Y, np.column_stack([one, X, M, C]), ["(Intercept)", x, m] + cov, level)
    _, _, _, _, mc = _ols(Y, np.column_stack([one, X, C]), ["(Intercept)", x] + cov, level)
    ab = ba[1] * bb[2]
    Z = np.column_stack([one, X, C, M, Y])
    q = Z.shape[1]
    iu = np.triu_indices(q)
    P = Z[:, iu[0]] * Z[:, iu[1]]
    W = sample_counts(n, sets, seed)
    est = np.full(sets, np.nan)
    r, im, iy = q - 2, q - 2, q - 1
    for lo in range(0, sets, BLOCK):
        T = W[lo:lo + BLOCK] @ P
        S = np.zeros((len(T), q, q))
        S[:, iu[0], iu[1]] = T
        S[:, iu[1], iu[0]] = T
        for i in range(len(T)):
            A, F = S[i, :r, :r], S[i, :im + 1, :im + 1]
            sc = np.sqrt(np.diag(F))
            if (sc == 0).any() or np.linalg.det(F / np.outer(sc, sc)) < 1e-12:
                continue
            est[lo + i] = np.linalg.solve(A, S[i, :r, im])[1] * np.linalg.solve(F, S[i, :im + 1, iy])[im]
    good = est[np.isfinite(est)]
    if len(good) < 0.9 * sets:
        raise ValueError("too many bootstrap samples cannot be computed; there are too few cases or a category is too rare")
    a = (1 - level) / 2
    sx, sy = X.std(ddof=1), Y.std(ddof=1)
    from .python_engine import _shapiro
    w, p = _shapiro(e)
    return {"n": n, "excluded": int(len(frame) - n), "model_m": ma, "model_y": mb, "model_total": mc,
            "indirect": _clean({"effect": ab, "se": good.std(ddof=1), "ci_low": np.quantile(good, a),
                                "ci_high": np.quantile(good, 1 - a), "standardized": ab * sx / sy, "samples": len(good),
                                "failed": sets - len(good)}),
            "diagnostics": _clean({"shapiro_w": w, "shapiro_p": p})}


def moderation(frame, options, roles):
    level = float(options.get("ci_level", 0.95))
    y, x, w = (roles[r][0] for r in ("outcome", "predictor", "moderator"))
    cov = list(roles.get("covariates", []))
    d = frame[[y, x, w] + cov].dropna().to_numpy(float)
    n = len(d)
    Y, X, V, C = d[:, 0], d[:, 1], d[:, 2], d[:, 3:]
    if n == 0:
        raise ValueError("no case has a value for all variables")
    bx, bw = (bool(np.isin(v, (0, 1)).all()) for v in (X, V))       # two categories: 0 and 1, not centred
    mx, mw = 0.0 if bx else X.mean(), 0.0 if bw else V.mean()
    xc, wc = X - mx, V - mw
    names = ["(Intercept)", x, w, "interaction"] + cov
    one = np.ones(n)
    b, cb, df, e, full = _ols(Y, np.column_stack([one, xc, wc, xc * wc, C]), names, level)
    _, _, _, _, small = _ols(Y, np.column_stack([one, xc, wc, C]), ["(Intercept)", x, w] + cov, level)
    q = stats.t.ppf(0.5 + level / 2, df)
    sw = V.std(ddof=1)
    at = [0.0, 1.0] if bw else [-sw, 0.0, sw]
    slopes = []
    for v in at:
        s = b[1] + b[3] * v
        se = np.sqrt(cb[1, 1] + 2 * v * cb[1, 3] + v * v * cb[3, 3])
        slopes.append(_clean({"at": v + mw, "b": s, "se": se, "t": s / se, "p": 2 * stats.t.sf(abs(s / se), df),
                              "ci_low": s - q * se, "ci_high": s + q * se}))
    dr = full["r2"] - small["r2"]
    out = {"n": n, "excluded": int(len(frame) - n), "binary_x": bx, "binary_w": bw, "mean_x": clean(mx), "mean_w": clean(mw), "sd_x": clean(X.std(ddof=1)),
           "sd_w": clean(sw), "min_w": clean(V.min()), "max_w": clean(V.max()), "model": full, "r2_change": clean(dr),
           "f_change": clean((b[3] ** 2) / cb[3, 3]), "slopes": slopes, "jn": [], "jn_share": None}
    if not bw:
        A = b[3] ** 2 - q * q * cb[3, 3]
        B = 2 * (b[1] * b[3] - q * q * cb[1, 3])
        D = b[1] ** 2 - q * q * cb[1, 1]
        disc = B * B - 4 * A * D
        if disc > 0 and A != 0:
            t = -0.5 * (B + (1 if B >= 0 else -1) * np.sqrt(disc))
            roots = sorted(([t / A, D / t] if t != 0 else [0.0]))
            out["jn"] = [clean(v + mw) for v in roots if V.min() <= v + mw <= V.max()]
        se = np.sqrt(cb[1, 1] + 2 * wc * cb[1, 3] + wc ** 2 * cb[3, 3])
        out["jn_share"] = clean(float((np.abs((b[1] + b[3] * wc) / se) > q).mean()))
    from .python_engine import _shapiro
    ws, ps = _shapiro(e)
    X2 = np.column_stack([one, xc, wc, xc * wc, C])
    e2 = e * e
    g = X2 @ np.linalg.lstsq(X2, e2, rcond=None)[0]
    lm = n * (1 - float(((e2 - g) ** 2).sum()) / float(((e2 - e2.mean()) ** 2).sum()))
    out["diagnostics"] = _clean({"shapiro_w": ws, "shapiro_p": ps, "bp_lm": lm, "bp_df": X2.shape[1] - 1,
                                 "bp_p": stats.chi2.sf(lm, X2.shape[1] - 1)})
    return out


ANALYSES = {"mediation": mediation, "moderation": moderation}
