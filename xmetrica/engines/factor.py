"""Exploratory factor analysis for the Python engine: polychoric correlations, parallel analysis, principal axis
and maximum likelihood extraction, varimax and direct oblimin rotation. The R engine has the same methods.

Both extractions are minimised over the unique variances with exact second derivatives, so the two engines reach
the same solution to about 12 digits instead of stopping at a loose criterion:
  principal axis (iterated to convergence = unweighted least squares):  f = 1/2 sum of g_m^2, m > q, with g the
  eigenvalues of R - Psi;
  maximum likelihood (Joreskog, 1967):  f = sum of (t_m - log t_m - 1), m > q, with t the eigenvalues of
  Psi^-1/2 R Psi^-1/2, over log Psi.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import numpy as np
from scipy import stats

HEYWOOD = 0.005            # a unique variance below this is not a proper solution (the bound of R's factanal)
SETS = 500                 # random data sets of the parallel analysis
NODES = np.polynomial.legendre.leggauss(96)


# ---------------------------------------------------------------- polychoric correlations
def _bvn_cdf(a, b, r):
    """P(X < a, Y < b) for the standard bivariate normal: Phi(a) Phi(b) + integral of the density over the
    correlation from 0 to r (Plackett, 1954), with r = sin(t) and Gauss-Legendre nodes."""
    a, b = np.clip(a, -40, 40), np.clip(b, -40, 40)
    t = np.arcsin(r) * (NODES[0] + 1) / 2
    s, c2 = np.sin(t), np.cos(t) ** 2
    e = np.exp(-(a[..., None] ** 2 + b[..., None] ** 2 - 2 * a[..., None] * b[..., None] * s) / (2 * c2))
    return stats.norm.cdf(a) * stats.norm.cdf(b) + np.arcsin(r) / 2 * (e @ NODES[1]) / (2 * np.pi)


def _bvn_pdf(a, b, r):
    a, b = np.clip(a, -40, 40), np.clip(b, -40, 40)
    q = 1 - r * r
    return np.exp(-(a * a + b * b - 2 * r * a * b) / (2 * q)) / (2 * np.pi * np.sqrt(q))


def _cells(g):
    return g[1:, 1:] - g[:-1, 1:] - g[1:, :-1] + g[:-1, :-1]


def polychoric_pair(x, y):
    """Two-step maximum likelihood (Olsson, 1979): thresholds from the margins, then the correlation, found as
    the root of the score. None when it runs to 1 or -1 (empty cells, copies)."""
    tab = np.array([[np.sum((x == u) & (y == v)) for v in np.unique(y)] for u in np.unique(x)], float)
    n = tab.sum()
    ta = np.r_[-np.inf, stats.norm.ppf(np.cumsum(tab.sum(1))[:-1] / n), np.inf]
    tb = np.r_[-np.inf, stats.norm.ppf(np.cumsum(tab.sum(0))[:-1] / n), np.inf]
    A, B = np.meshgrid(ta, tb, indexing="ij")
    used = tab > 0

    def score(r):
        p, d = _cells(_bvn_cdf(A, B, r)), _cells(_bvn_pdf(A, B, r))
        p = np.maximum(p, 1e-300)
        return np.sum(tab[used] * d[used] / p[used]), np.sum(n * d * d / p)     # and the expected information
    lo, hi = -0.999, 0.999
    if score(lo)[0] <= 0 or score(hi)[0] >= 0:
        return None
    r = 0.0
    for _ in range(200):
        s, info = score(r)
        if s > 0:
            lo = r
        else:
            hi = r
        new = r + s / info
        if not lo < new < hi:
            new = (lo + hi) / 2
        done = abs(new - r) < 1e-14
        r = new
        if done:
            break
    return r


def polychoric(d, names):
    k = d.shape[1]
    R = np.eye(k)
    for i in range(k):
        for j in range(i):
            r = polychoric_pair(d[:, i], d[:, j])
            if r is None:
                raise ValueError(f"the polychoric correlation of '{names[j]}' and '{names[i]}' cannot be estimated "
                                 "(some combinations of answers do not occur, or the items are almost copies); use "
                                 "Pearson correlations")
            R[i, j] = R[j, i] = r
    return R


# ---------------------------------------------------------------- parallel analysis
def uniforms(m, seed):
    """L'Ecuyer's (1999) generator MRG32k3a: whole-number arithmetic that is exact in double precision, so R and
    Python draw the same numbers."""
    m1, m2 = 4294967087, 4294944443
    s = [seed] * 6
    out = np.empty(m)
    a0, a1, a2, b0, b1, b2 = s
    for i in range(m):
        p1 = (1403580 * a1 - 810728 * a0) % m1
        a0, a1, a2 = a1, a2, p1
        p2 = (527612 * b2 - 1370589 * b0) % m2
        b0, b1, b2 = b1, b2, p2
        out[i] = ((p1 - p2) % m1 or m1) / (m1 + 1)
    return out


def parallel(n, k, seed=12345, sets=SETS, percentile=0.95):
    """Eigenvalues of correlation matrices of n unrelated normal cases (Horn, 1965). The covariance matrix is
    drawn directly (Bartlett decomposition of the Wishart distribution), which is the same as drawing the cases
    but needs far fewer random numbers."""
    m = k * (k + 1) // 2
    u = uniforms(m * sets, seed).reshape(sets, m)
    low = np.tril_indices(k, -1)
    T = np.zeros((sets, k, k))
    T[:, range(k), range(k)] = np.sqrt(stats.chi2.ppf(u[:, :k], n - 1 - np.arange(k)))
    T[:, low[0], low[1]] = stats.norm.ppf(u[:, k:])
    W = T @ np.swapaxes(T, 1, 2)
    s = np.sqrt(np.diagonal(W, axis1=1, axis2=2))
    ev = np.linalg.eigvalsh(W / (s[:, :, None] * s[:, None, :]))[:, ::-1]
    return ev.mean(0), np.quantile(ev, percentile, axis=0)


# ---------------------------------------------------------------- extraction
def _newton(point, x, lower):
    """Minimise point(x) -> f, gradient, Hessian (the last two on demand) by Newton steps with halving."""
    f, g, H = point(x)
    for _ in range(500):
        w, V = np.linalg.eigh(H)
        step = -V @ ((V.T @ g) / np.maximum(np.abs(w), 1e-6 * np.abs(w).max()))
        size = np.abs(step).max()
        t = min(1.0, 0.5 / size) if size > 0.5 else 1.0
        while True:
            new = x + t * step
            f2, g2, H2 = point(new)
            if f2 <= f + 1e-13 or t < 1e-8:
                break
            t /= 2
        x, f, g, H = new, f2, g2, H2
        if x.min() < lower:
            return x, "heywood"
        if size < 1e-13:
            break
    return x, "ok" if size < 1e-7 else "failed"


def extract(R, q, method):
    """(status, unrotated loadings, minimum of the fit function)"""
    k = len(R)
    start = np.clip((1 - 0.5 * q / k) / np.diag(np.linalg.inv(R)), 0.02, 0.98)

    def order(M):
        w, V = np.linalg.eigh(M)
        return w[::-1], V[:, ::-1]

    def pairs(V, C):
        """sum over m, n of C_mn v_im v_in v_jm v_jn, with the rest (m > q) first and all n"""
        P = V[:, q:, None] * V[:, None, :]                       # i, m, n
        return np.einsum("imn,mn,jmn->ij", P, C, P)

    if method == "paf":
        def point(psi):
            g, V = order(R - np.diag(psi))
            rest = g[q:]
            C = np.ones((k - q, k))
            C[:, :q] = 2 * rest[:, None] / (rest[:, None] - g[None, :q])
            return 0.5 * np.sum(rest ** 2), -(V[:, q:] ** 2) @ rest, pairs(V, C)
        psi, status = _newton(point, start, HEYWOOD)
        if status != "ok":
            return status, None, None
        g, V = order(R - np.diag(psi))
        if g[q - 1] <= 1e-8:
            return "failed", None, None
        return "ok", V[:, :q] * np.sqrt(g[:q]), 0.5 * np.sum(g[q:] ** 2)

    def point(x):
        s = np.exp(-x / 2)
        t, V = order(R * np.outer(s, s))
        rest = t[q:]
        C = (rest[:, None] + t[None, :]) / 2
        C[:, :q] = (rest[:, None] - 1) * (rest[:, None] + t[None, :q]) / (rest[:, None] - t[None, :q])
        return np.sum(rest - np.log(rest) - 1), (V[:, q:] ** 2) @ (1 - rest), pairs(V, C)
    x, status = _newton(point, np.log(start), np.log(HEYWOOD))
    if status != "ok":
        return status, None, None
    s = np.exp(-x / 2)
    t, V = order(R * np.outer(s, s))
    if t[q - 1] <= 1 + 1e-8:
        return "failed", None, None
    return "ok", V[:, :q] * np.sqrt(t[:q] - 1) / s[:, None], np.sum(t[q:] - np.log(t[q:]) - 1)


# ---------------------------------------------------------------- rotation (Kaiser normalisation)
def varimax(A):
    T = np.eye(A.shape[1])
    for _ in range(20000):
        L = A @ T
        U, _s, Vt = np.linalg.svd(A.T @ (L ** 3 - L * (L ** 2).mean(0)))
        new = U @ Vt
        done = np.abs(new - T).max() < 1e-14
        T = new
        if done:
            break
    return T


def _oblimin_from(A, T):
    """Direct oblimin with gamma = 0 (direct quartimin) by gradient projection (Jennrich, 2002)."""
    q = A.shape[1]
    N = np.ones((q, q)) - np.eye(q)

    def crit(T):
        Ti = np.linalg.inv(T)
        L = A @ Ti.T
        X = L ** 2 @ N
        return np.sum(L ** 2 * X) / 4, L, -(L.T @ (L * X) @ Ti).T
    f, L, G = crit(T)
    al = 1.0
    for _ in range(20000):
        Gp = G - T * np.sum(T * G, 0)
        s = np.sqrt(np.sum(Gp ** 2))
        if s < 1e-12:
            break
        fine = s < 1e-5                   # here the criterion no longer changes in double precision
        if not fine:
            al *= 2
        while True:
            X = T - al * Gp
            X = X / np.sqrt(np.sum(X ** 2, 0))
            f2, L2, G2 = crit(X)
            if fine or f2 < f - 0.5 * s * s * al or al < 1e-10:
                break
            al /= 2
        if fine:
            Gp2 = G2 - X * np.sum(X * G2, 0)
            if np.sqrt(np.sum(Gp2 ** 2)) > s:
                if al < 1e-3:
                    break
                al /= 2
                continue
        T, f, L, G = X, f2, L2, G2
    return f, L, T.T @ T


def rotate(L, how):
    """(pattern, factor correlations or None)"""
    q = L.shape[1]
    if q == 1 or how == "none":
        return L, None
    h = np.sqrt(np.sum(L ** 2, 1))
    A = L / h[:, None]
    T = varimax(A)
    if how == "varimax":
        return L @ T, None
    best = _oblimin_from(A, np.eye(q))
    other = _oblimin_from(A, T)
    if other[0] < best[0] - 1e-9:
        best = other
    return best[1] * h[:, None], best[2]


def tidy(L, phi, keep_order):
    """Factors by the variance they explain, each pointing so that its loadings sum to a positive number."""
    q = L.shape[1]
    if not keep_order:
        ss = np.sum(L * (L @ phi if phi is not None else L), 0)
        o = np.argsort(-ss, kind="stable")
        L = L[:, o]
        phi = phi[np.ix_(o, o)] if phi is not None else None
    sign = np.where(L.sum(0) < 0, -1.0, 1.0)
    L = L * sign
    if phi is not None:
        phi = phi * np.outer(sign, sign)
        phi[range(q), range(q)] = 1.0
    return L, phi


# ---------------------------------------------------------------- the analysis
def _num(x):
    return None if x is None or not np.isfinite(x) else float(x)


def factor_analysis(frame, options, roles):
    names = roles["items"]
    d = frame[names].dropna().to_numpy(float)
    n, k = d.shape
    if n < 3 or n <= k:
        raise ValueError(f"{n} cases answered all items; factor analysis needs more cases than items")
    for i, v in enumerate(names):
        if d[:, i].max() == d[:, i].min():
            raise ValueError(f"'{v}' has the same value in all cases used; leave it out")
    pearson = np.corrcoef(d, rowvar=False)
    R = polychoric(d, names) if options.get("correlation") == "polychoric" else pearson
    low = np.linalg.eigvalsh(R)[0]
    if low < 1e-8:
        raise ValueError("the correlations are not consistent with each other (the matrix is not positive definite): "
                         "an item is a copy or a sum of others" if R is pearson else
                         "the polychoric correlations are not consistent with each other (the matrix is not positive "
                         "definite); use Pearson correlations")
    inv = np.linalg.inv(R)
    part = -inv / np.sqrt(np.outer(np.diag(inv), np.diag(inv)))
    off = ~np.eye(k, dtype=bool)
    r2, p2 = np.where(off, R, 0) ** 2, np.where(off, part, 0) ** 2
    chi = -(n - 1 - (2 * k + 5) / 6) * np.linalg.slogdet(R)[1]
    df = k * (k - 1) / 2
    ev = np.linalg.eigvalsh(pearson)[::-1]
    pa_mean, pa_high = parallel(n, k)
    above = ev > pa_high
    suggested = int(k if above.all() else np.argmin(above))
    most = max(q for q in range(0, k) if (k - q) ** 2 - (k + q) >= 0)
    out = {"n": n, "k": k, "n_missing": int(len(frame) - n), "kmo": float(r2.sum() / (r2.sum() + p2.sum())),
           "bartlett_chi2": float(chi), "bartlett_df": df, "bartlett_p": float(stats.chi2.sf(chi, df)),
           "determinant": float(np.linalg.det(R)),
           "eigen": [{"value": float(a), "random_mean": float(b), "random_high": float(c)}
                     for a, b, c in zip(ev, pa_mean, pa_high)],
           "suggested": suggested, "most": most}
    wanted = options.get("n_factors")
    q = int(wanted) if wanted else min(max(suggested, 1), most)
    method = options.get("extraction", "paf")
    while True:
        status, L, fmin = extract(R, q, method)
        if status == "ok" or wanted or q == 1:
            break
        q -= 1                                    # suggested number without a proper solution: one factor fewer
    out.update(n_factors=q, status=status)
    msa = r2.sum(1) / (r2.sum(1) + p2.sum(1))
    items = [{"name": v, "mean": float(d[:, i].mean()), "sd": float(d[:, i].std(ddof=1)), "msa": float(msa[i])}
             for i, v in enumerate(names)]
    out["items"] = items
    if status != "ok":
        return out
    h2 = np.sum(L ** 2, 1)
    resid = (R - L @ L.T)[np.triu_indices(k, 1)]
    out["rmsr"] = float(np.sqrt(np.mean(resid ** 2)))
    out["large_residuals"] = int(np.sum(np.abs(resid) > 0.05))
    out["n_residuals"] = len(resid)
    mdf = ((k - q) ** 2 - (k + q)) / 2
    out["df"] = mdf
    if method == "ml" and options.get("correlation") != "polychoric" and mdf > 0:
        c = (n - 1 - (2 * k + 5) / 6 - 2 * q / 3) * fmin
        out["chi2"], out["p"] = float(c), float(stats.chi2.sf(c, mdf))
        out["rmsea"] = float(np.sqrt(max(0.0, (c / mdf - 1) / (n - 1))))
        base = chi / df
        out["tli"] = _num((base - c / mdf) / (base - 1))
    how = options.get("rotation", "oblimin")
    P, phi = tidy(*rotate(L, how), how == "none")
    S = P if phi is None else P @ phi
    ss = np.sum(P * S, 0)
    out["factors"] = [{"ss": float(s), "share": float(s / k)} for s in ss]
    out["phi"] = None if phi is None else [[float(x) for x in r] for r in phi]
    W = inv @ S
    out["score_r2"] = [float(x) for x in np.sum(W * S, 0)]
    for i, it in enumerate(items):
        it.update(h2=float(h2[i]), loadings=[float(x) for x in P[i]], structure=[float(x) for x in S[i]],
                  weights=[float(x) for x in W[i]])
    return out
