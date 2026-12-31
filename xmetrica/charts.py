"""Charts as SVG, drawn by Xmetrica itself (no plotting library).

The charts are made from the data and the engine's numbers when a result is shown; they are not
stored in the project file. Each chart is a Chart(id, title, svg, width, height) in pixels at 96 dpi.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import html
import math
from dataclasses import dataclass

import numpy as np

from .i18n import number, rt

ACCENT = "#2f6fb0"
ACCENT_LIGHT = "#a9c4e2"
GREY = "#6b7280"
GRID = "#e5e7eb"
RED = "#c2410c"
LINES = (ACCENT, RED, "#15803d", "#8b5cf6", "#a16207", "#0e7490", "#be185d", GREY)     # several lines in one chart
DASHES = (None, "6 3", "2 3", "8 3 2 3")
FONT = "Segoe UI, Helvetica, Arial, sans-serif"
W, H = 520, 330
MAX_POINTS = 5000         # scatter plots of larger data show a random sample of this size
MAX_PAIRS = 6             # scatter plots for at most this many pairs of a correlation matrix


@dataclass
class Chart:
    id: str
    title: str
    svg: str
    width: int = W
    height: int = H


def _e(s) -> str:
    return html.escape(str(s), quote=True)


def on_screen(svg: str, page: str, text: str, soft: str, line: str, accent: str) -> str:
    """The same chart in the colours of a dark window. Saved and exported charts stay on white."""
    for old, new in (('fill="white"', f'fill="{page}"'), ("#111827", text), ("#374151", text), (GREY, soft),
                     (GRID, line), (ACCENT_LIGHT, line), (ACCENT, accent), (RED, "#f08a5d")):
        svg = svg.replace(old, new)
    return svg


def nice_ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    """Round tick values covering [lo, hi]."""
    if not np.isfinite(lo) or not np.isfinite(hi):
        return [0.0, 1.0]
    if hi == lo:
        d = abs(lo) * 0.1 or 1.0
        lo, hi = lo - d, hi + d
    raw = (hi - lo) / max(1, n)
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    start = math.floor(lo / step) * step
    ticks = []
    v = start
    while v <= hi + step * 1e-9:
        ticks.append(round(v, 12))
        v += step
    if ticks[-1] < hi:
        ticks.append(round(v, 12))
    return ticks


def _fmt_tick(v: float, ticks: list[float]) -> str:
    step = abs(ticks[1] - ticks[0]) if len(ticks) > 1 else 1
    dec = max(0, -int(math.floor(math.log10(step)))) if step < 1 else 0
    if step < 1 and round(step * 10 ** dec, 6) % 1:
        dec += 1
    if step >= 1 and round(step, 6) % 1:        # steps of 2.5: 57.5, 60.0, 62.5
        dec = 1
    s = f"{v:.{dec}f}"
    return "0" if s in ("-0", "-0.0", "-0.00") else number(s)


class Plot:
    """A rectangular plot area with linear axes."""

    def __init__(self, xlo, xhi, ylo, yhi, title="", xlabel="", ylabel="", width=W, height=H,
                 xticks=None, yticks=None, xcats=None, below=0):
        """below: room under the axis title, for a legend."""
        self.w, self.h, self.below = width, height + below, below
        height += below
        self.left, self.right, self.top, self.bottom = 62, 18, 44 if title else 20, 50 + below
        self.xticks = xticks if xticks is not None else (nice_ticks(xlo, xhi) if xcats is None else [])
        self.yticks = yticks if yticks is not None else nice_ticks(ylo, yhi)
        self.x0, self.x1 = (self.xticks[0], self.xticks[-1]) if xcats is None else (xlo, xhi)
        self.y0, self.y1 = self.yticks[0], self.yticks[-1]
        self.xcats = xcats
        self.parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                      f'viewBox="0 0 {width} {height}" font-family="{FONT}" font-size="11">',
                      f'<rect width="{width}" height="{height}" fill="white"/>']
        if title:
            self.parts.append(f'<text x="{width / 2}" y="20" text-anchor="middle" font-size="13" '
                              f'font-weight="600" fill="#111827">{_e(title)}</text>')
        self._axes(xlabel, ylabel)

    # coordinates
    def X(self, v):
        return self.left + (v - self.x0) / ((self.x1 - self.x0) or 1) * (self.w - self.left - self.right)

    def Y(self, v):
        return self.h - self.bottom - (v - self.y0) / ((self.y1 - self.y0) or 1) * (self.h - self.top - self.bottom)

    def _axes(self, xlabel, ylabel):
        p = self.parts
        L, R, T, B = self.left, self.w - self.right, self.top, self.h - self.bottom
        for t in self.yticks:
            y = self.Y(t)
            p.append(f'<line x1="{L}" y1="{y:.1f}" x2="{R}" y2="{y:.1f}" stroke="{GRID}"/>')
            p.append(f'<text x="{L - 6}" y="{y + 4:.1f}" text-anchor="end" fill="{GREY}">'
                     f'{_e(_fmt_tick(t, self.yticks))}</text>')
        for t in self.xticks:
            x = self.X(t)
            p.append(f'<line x1="{x:.1f}" y1="{B}" x2="{x:.1f}" y2="{B + 4}" stroke="{GREY}"/>')
            p.append(f'<text x="{x:.1f}" y="{B + 17}" text-anchor="middle" fill="{GREY}">'
                     f'{_e(_fmt_tick(t, self.xticks))}</text>')
        if self.xcats:
            for i, c in enumerate(self.xcats):
                x = self.X(i)
                label = c if len(c) <= 18 else c[:17] + "\u2026"
                p.append(f'<text x="{x:.1f}" y="{B + 17}" text-anchor="middle" fill="#374151">{_e(label)}</text>')
        p.append(f'<line x1="{L}" y1="{B}" x2="{R}" y2="{B}" stroke="{GREY}"/>')
        p.append(f'<line x1="{L}" y1="{T}" x2="{L}" y2="{B}" stroke="{GREY}"/>')
        if xlabel:
            p.append(f'<text x="{(L + R) / 2:.1f}" y="{self.h - self.below - 10}" text-anchor="middle" fill="#374151">{_e(xlabel)}</text>')
        if ylabel:
            cy = (T + B) / 2
            p.append(f'<text x="14" y="{cy:.1f}" text-anchor="middle" fill="#374151" '
                     f'transform="rotate(-90 14 {cy:.1f})">{_e(ylabel)}</text>')

    # marks
    def points(self, xs, ys, r=2.6, color=ACCENT, opacity=0.6):
        self.parts += [f'<circle cx="{self.X(x):.1f}" cy="{self.Y(y):.1f}" r="{r}" fill="{color}" '
                       f'fill-opacity="{opacity}"/>' for x, y in zip(xs, ys)]

    def line(self, x1, y1, x2, y2, color=GREY, width=1.2, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(f'<line x1="{self.X(x1):.1f}" y1="{self.Y(y1):.1f}" x2="{self.X(x2):.1f}" '
                          f'y2="{self.Y(y2):.1f}" stroke="{color}" stroke-width="{width}"{d}/>')

    def polyline(self, xs, ys, color=ACCENT, width=1.6):
        pts = " ".join(f"{self.X(x):.1f},{self.Y(y):.1f}" for x, y in zip(xs, ys))
        self.parts.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{width}"/>')

    def rect(self, x0, y0, x1, y1, fill=ACCENT_LIGHT, stroke=ACCENT):
        X0, X1 = sorted((self.X(x0), self.X(x1)))
        Y0, Y1 = sorted((self.Y(y0), self.Y(y1)))
        self.parts.append(f'<rect x="{X0:.1f}" y="{Y0:.1f}" width="{X1 - X0:.1f}" height="{Y1 - Y0:.1f}" '
                          f'fill="{fill}" stroke="{stroke}" stroke-width="0.8"/>')

    def text(self, x, y, s, anchor="middle", color="#374151", dy=0, size=11):
        self.parts.append(f'<text x="{self.X(x):.1f}" y="{self.Y(y) + dy:.1f}" text-anchor="{anchor}" '
                          f'fill="{color}" font-size="{size}">{_e(s)}</text>')

    def note(self, s):
        self.parts.append(f'<text x="{self.w - self.right}" y="{self.top - 8}" text-anchor="end" fill="{GREY}" '
                          f'font-size="10">{_e(s)}</text>')

    def svg(self) -> str:
        return "".join(self.parts) + "</svg>"


# ---------------------------------------------------------------- chart types
def histogram(values, title, xlabel) -> str:
    x = np.asarray(values, float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n == 0:
        return Plot(0, 1, 0, 1, title, xlabel, rt("Count")).svg()
    if np.ptp(x) == 0:
        edges = np.array([x[0] - 0.5, x[0] + 0.5])
    else:
        iqr = np.subtract(*np.percentile(x, [75, 25]))
        width = 2 * iqr / n ** (1 / 3) if iqr > 0 else np.ptp(x) / max(1, math.ceil(math.log2(n) + 1))
        k = int(min(40, max(5, math.ceil(np.ptp(x) / width))))
        edges = np.linspace(x.min(), x.max(), k + 1)
    counts, edges = np.histogram(x, bins=edges)
    xt = nice_ticks(edges[0], edges[-1])
    p = Plot(edges[0], edges[-1], 0, counts.max() * 1.25 if counts.max() else 1, title, xlabel, rt("Count"), xticks=xt)
    for c, a, b in zip(counts, edges[:-1], edges[1:]):
        if c:
            p.rect(a, 0, b, c)
    # box plot strip above the bars: median, quartiles, whiskers at 1.5 IQR, outliers
    q1, med, q3 = np.percentile(x, [25, 50, 75])
    lo_w = x[x >= q1 - 1.5 * (q3 - q1)].min()
    hi_w = x[x <= q3 + 1.5 * (q3 - q1)].max()
    yb = counts.max() * 1.13 if counts.max() else 0.9
    hb = counts.max() * 0.05 if counts.max() else 0.05
    p.line(lo_w, yb, q1, yb, color=GREY)
    p.line(q3, yb, hi_w, yb, color=GREY)
    p.rect(q1, yb - hb, q3, yb + hb, fill="white", stroke=GREY)
    p.line(med, yb - hb, med, yb + hb, color="#111827", width=1.8)
    out = x[(x < lo_w) | (x > hi_w)]
    p.points(out, [yb] * len(out), r=2.4, color=RED, opacity=0.8)
    p.note(f"N = {n}")
    return p.svg()


def few_whole_values(values) -> bool:
    """Whole numbers with few different values (children, a rating): one bar per value says more than classes."""
    x = np.asarray(values, float)
    x = x[np.isfinite(x)]
    return len(x) > 0 and bool((x % 1 == 0).all()) and np.ptp(x) <= 20 and len(np.unique(x)) <= 15


def value_bars(values, title, xlabel) -> str:
    """One bar for every whole number between the smallest and the largest value."""
    x = np.asarray(values, float)
    x = x[np.isfinite(x)].astype(int)
    lo, hi = int(x.min()), int(x.max())
    counts = np.bincount(x - lo, minlength=hi - lo + 1)
    p = Plot(lo - 0.6, hi + 0.6, 0, counts.max() * 1.1, title, xlabel, rt("Count"), xcats=[])
    base = p.Y(p.y0)
    for v, c in zip(range(lo, hi + 1), counts):
        if c:
            p.rect(v - 0.35, 0, v + 0.35, c)
            p.text(v, c, str(c), dy=-4, size=10)
        p.parts.append(f'<text x="{p.X(v):.1f}" y="{base + 17:.1f}" text-anchor="middle" fill="{GREY}">{v}</text>')
    p.note(f"N = {len(x)}")
    return p.svg()


def lines_chart(xs, series, title, xlabel, ylabel, xcats=None, legend_title="", note="") -> str:
    """series: [(label, ys, lows or None, highs or None)], one line each, with a legend under the title."""
    vals = [v for _l, *cols in series for col in cols if col for v in col if v is not None and np.isfinite(v)]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.08 or 1
    rows = (len(series) + 2) // 3 if len(series) > 1 else 0
    pad_x = 0.4 if xcats else 0
    p = Plot(min(xs) - pad_x, max(xs) + pad_x, lo - pad, hi + pad, title, xlabel, ylabel, xcats=xcats,
             below=22 + 17 * rows if rows else 0)
    if rows:                                    # the legend: under the axis title, three in a row
        top = H + 6
        p.parts.append(f'<text x="{p.left}" y="{top}" fill="{GREY}" font-size="10.5">{_e(legend_title)}</text>')
        for i, (lab, *_rest) in enumerate(series):
            x, y = p.left + (i % 3) * 150, top + 18 + 17 * (i // 3)
            color, dash = LINES[i % len(LINES)], DASHES[i % len(DASHES)]
            d = f' stroke-dasharray="{dash}"' if dash else ""
            p.parts.append(f'<line x1="{x}" y1="{y - 4}" x2="{x + 22}" y2="{y - 4}" stroke="{color}" stroke-width="2"{d}/>'
                           f'<text x="{x + 27}" y="{y}" fill="#374151" font-size="10.5">'
                           f'{_e(lab if len(lab) <= 21 else lab[:20] + chr(8230))}</text>')
    k = len(series)
    for i, (_lab, ys, lows, highs) in enumerate(series):
        color, dash = LINES[i % len(LINES)], DASHES[i % len(DASHES)]
        shift = (i - (k - 1) / 2) * 0.06 if lows and k > 1 else 0          # intervals beside each other
        px = [x + shift for x in xs]
        for a, b, ya, yb in zip(px, px[1:], ys, ys[1:]):
            p.line(a, ya, b, yb, color=color, width=1.8, dash=dash)
        if lows:
            for x, a, b in zip(px, lows, highs):
                if a is not None and b is not None:
                    p.line(x, a, x, b, color=color, width=1.3)
            p.points(px, ys, r=4, color=color, opacity=1)
    if note:
        p.note(note)
    return p.svg()


def path_diagram(x, m, y, a, b, direct, title) -> str:
    """X -> M -> Y with the coefficients on the arrows."""
    w, h = W, 240
    boxes = {"x": (20, 150), "m": (190, 44), "y": (360, 150)}
    cut = lambda s: s if len(s) <= 20 else s[:19] + "\u2026"  # noqa: E731
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}" '
           f'font-size="12"><rect width="{w}" height="{h}" fill="white"/>',
           f'<text x="{w / 2}" y="20" text-anchor="middle" font-size="13" font-weight="600" fill="#111827">{_e(title)}</text>']

    def arrow(x1, y1, x2, y2, text, tx, ty, anchor):
        ang = math.atan2(y2 - y1, x2 - x1)
        tips = [(x2 - 9 * math.cos(ang + s), y2 - 9 * math.sin(ang + s)) for s in (0.4, -0.4)]
        pts = f"{x2:.1f},{y2:.1f} " + " ".join(f"{px:.1f},{py:.1f}" for px, py in tips)
        out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{GREY}" stroke-width="1.5"/>'
                   f'<polygon points="{pts}" fill="{GREY}"/>'
                   f'<text x="{tx}" y="{ty}" text-anchor="{anchor}" fill="#374151">{_e(text)}</text>')
    for key, text in (("x", x), ("m", m), ("y", y)):
        bx, by = boxes[key]
        out.append(f'<rect x="{bx}" y="{by}" width="140" height="40" rx="4" fill="white" stroke="{ACCENT}" stroke-width="1.5"/>'
                   f'<text x="{bx + 70}" y="{by + 24}" text-anchor="middle" fill="#111827">{_e(cut(text))}</text>')
    arrow(90, 150, 188, 72, a, 128, 104, "end")
    arrow(330, 72, 430, 148, b, 394, 104, "start")
    arrow(160, 170, 358, 170, direct, 260, 190, "middle")
    out.append(f'<text x="{w / 2}" y="{h - 12}" text-anchor="middle" fill="{GREY}" font-size="10">'
               f'{_e(rt("Unstandardized coefficients; * p < .05, ** p < .01, *** p < .001"))}</text></svg>')
    return "".join(out)


def bars(labels, percents, title, ylabel="") -> str:
    k = len(labels)
    p = Plot(-0.6, k - 0.4, 0, max(percents) * 1.15 if percents else 1, title, "",
             ylabel or rt("Percent of valid values"), xcats=list(labels))
    for i, v in enumerate(percents):
        p.rect(i - 0.35, 0, i + 0.35, v)
        p.text(i, v, number(f"{v:.1f}%"), dy=-4, size=10)
    return p.svg()


def scatter(x, y, title, xlabel, ylabel, line=None, seed=1) -> str:
    x, y = np.asarray(x, float), np.asarray(y, float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    n = len(x)
    if n > MAX_POINTS:
        idx = np.random.default_rng(seed).choice(n, MAX_POINTS, replace=False)
        xs, ys = x[idx], y[idx]
    else:
        xs, ys = x, y
    if n == 0:
        return Plot(0, 1, 0, 1, title, xlabel, ylabel).svg()
    p = Plot(x.min(), x.max(), y.min(), y.max(), title, xlabel, ylabel)
    p.points(xs, ys, opacity=0.5 if n > 200 else 0.7)
    if line is not None:
        a, b = line
        lo, hi = p.x0, p.x1
        ylo, yhi = a + b * lo, a + b * hi
        # clip the line to the plot area
        if b != 0:
            for yy in (p.y0, p.y1):
                xx = (yy - a) / b
                if ylo < p.y0 or ylo > p.y1:
                    if lo <= xx <= hi and min(ylo, yhi) <= yy <= max(ylo, yhi):
                        lo, ylo = xx, yy
                if yhi < p.y0 or yhi > p.y1:
                    if lo <= xx <= hi and min(ylo, yhi) <= yy <= max(ylo, yhi):
                        hi, yhi = xx, yy
        p.line(lo, ylo, hi, yhi, color=RED, width=1.8)
    p.note(rt("N = {n} (a random {shown} shown)", n=n, shown=MAX_POINTS) if n > MAX_POINTS else f"N = {n}")
    return p.svg()


def means_ci(labels, means, lows, highs, title, ylabel, ref=None, ref_label="") -> str:
    k = len(labels)
    vals = [v for v in list(lows) + list(highs) + list(means) + ([ref] if ref is not None else [])
            if v is not None and np.isfinite(v)]
    if not vals:
        return Plot(0, 1, 0, 1, title, "", ylabel).svg()
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.1 or 1
    p = Plot(-0.6, k - 0.4, lo - pad, hi + pad, title, "", ylabel, xcats=list(labels))
    if ref is not None:
        p.line(-0.6, ref, k - 0.4, ref, color=GREY, dash="4 3")
        p.text(k - 0.45, ref, ref_label, anchor="end", dy=-4, size=10, color=GREY)
    for i, (m, a, b) in enumerate(zip(means, lows, highs)):
        if a is not None and b is not None and np.isfinite(a) and np.isfinite(b):
            p.line(i, a, i, b, color=ACCENT, width=1.6)
            p.line(i - 0.08, a, i + 0.08, a, color=ACCENT, width=1.6)
            p.line(i - 0.08, b, i + 0.08, b, color=ACCENT, width=1.6)
        if m is not None:
            p.points([i], [m], r=4.5, color=ACCENT, opacity=1)
    p.note(rt("Means with 95% confidence intervals"))
    return p.svg()


def residuals_fitted(fitted, std_resid, title="") -> str:
    title = title or rt("Residuals against predicted values")
    f, r = np.asarray(fitted, float), np.asarray(std_resid, float)
    f, r = f[np.isfinite(r)], r[np.isfinite(r)]          # cases fitted exactly have no standardized residual
    if not len(r):
        return Plot(-3, 3, -3.5, 3.5, title, rt("Predicted value"), rt("Standardized residual")).svg()
    lim = max(3.5, float(np.nanmax(np.abs(r))) if len(r) else 3.5)
    p = Plot(f.min(), f.max(), -lim, lim, title, rt("Predicted value"), rt("Standardized residual"))
    p.line(p.x0, 0, p.x1, 0, color=GREY)
    for v in (-3, 3):
        p.line(p.x0, v, p.x1, v, color=RED, dash="4 3", width=1)
    big = np.abs(r) > 3
    p.points(f[~big], r[~big])
    p.points(f[big], r[big], color=RED, opacity=0.9, r=3.2)
    p.note(rt("A pattern or a funnel shape points to a problem"))
    return p.svg()


def qq(std_resid, title="") -> str:
    from scipy import stats
    title = title or rt("Normal Q-Q plot of the residuals")
    r = np.asarray(std_resid, float)
    r = np.sort(r[np.isfinite(r)])
    n = len(r)
    if n == 0:
        return Plot(-3, 3, -3, 3, title).svg()
    q = stats.norm.ppf((np.arange(1, n + 1) - 0.375) / (n + 0.25))     # Blom's plotting positions
    lo, hi = min(q.min(), r.min()), max(q.max(), r.max())
    p = Plot(lo, hi, lo, hi, title, rt("Expected under normality"), rt("Standardized residual"))
    p.line(max(lo, p.x0), max(lo, p.y0), min(hi, p.x1), min(hi, p.y1), color=RED, width=1.4)
    p.points(q, r)
    p.note(rt("Points near the line: normal residuals"))
    return p.svg()


def cooks(values, n_pred, title="") -> str:
    title = title or rt("Cook's distance")
    c = np.asarray(values, float)
    n = len(c)
    thr = 4 / n if n else 0
    top = float(np.nanmax(c)) if np.isfinite(c).any() else thr
    p = Plot(1, max(2, n), 0, max(top, thr, 1e-9) * 1.15, title,
             rt("Case (order in the data)"), rt("Cook's distance"))
    for i, v in enumerate(c, 1):
        if not np.isfinite(v):
            continue
        p.line(i, 0, i, v, color=RED if v > thr else ACCENT, width=1)
    p.line(p.x0, thr, p.x1, thr, color=RED, dash="4 3", width=1)
    p.text(p.x1, thr, "4/N", anchor="end", dy=-4, size=10, color=RED)
    p.note(rt("Cases above the line influence the model strongly"))
    return p.svg()


# ---------------------------------------------------------------- charts of a result
def _t_ci(mean, sd, n, level=0.95):
    from scipy import stats
    if mean is None or sd is None or not n or n < 2:
        return None, None
    h = stats.t.ppf(0.5 + level / 2, n - 1) * sd / math.sqrt(n)
    return mean - h, mean + h


def _makers() -> dict:
    return {"descriptives": _descriptives, "frequencies": _frequencies, "correlation": _correlation,
            "ttest_independent": _groups, "anova_oneway": _groups, "ttest_paired": _paired, "ttest_one": _one,
            "regression_linear": _regression, "factor": _scree, "anova_twoway": _twoway, "anova_rm": _repeated,
            "mediation": _mediation, "moderation": _moderation, "missing_overview": _missing}


def has_charts(analysis: str) -> bool:
    return analysis in _makers()


def charts_for(result: dict, spec: dict, ds) -> list[Chart]:
    """The charts of one result. ds: the data set of the session (charts that show data need it)."""
    from . import analyses
    try:
        a = analyses.get(result.get("analysis") or spec["analysis"])
    except Exception:
        return []
    fn = _makers().get(a.id)
    if fn is None or ds is None:
        return []
    try:
        return fn(a, result, spec, ds)
    except Exception:          # a chart must never stop a result from being shown
        import logging
        logging.getLogger(__name__).exception("chart of %s failed", a.id)
        return []


def _label(ds, name):
    return ds.variable(name).label or name if name in ds else name


def _descriptives(a, result, spec, ds):
    out = []
    for name in spec["roles"]["variables"]:
        title = rt("Distribution of {variable}", variable=_label(ds, name))
        x = ds.numeric_column(name).to_numpy()
        draw = value_bars if few_whole_values(x) else histogram
        out.append(Chart(f"hist_{name}", title, draw(x, title, _label(ds, name))))
    return out


def _frequencies(a, result, spec, ds):
    out = []
    for v in result["raw"]["variables"]:
        name = v["name"]
        _codes, valid, _missing = ds.categories(name)
        counts = {c["code"]: c["n"] for c in v["counts"] if c["code"] <= len(valid)}
        total = sum(counts.values())
        if not total or len(valid) > 25:
            continue
        labels = [ds.value_label(name, val) or str(val) for val in valid]
        pcts = [100 * counts.get(k, 0) / total for k in range(1, len(valid) + 1)]
        title = rt("Frequencies of {variable}", variable=_label(ds, name))
        out.append(Chart(f"bars_{name}", title, bars(labels, pcts, title)))
    return out


def _correlation(a, result, spec, ds):
    names = spec["roles"]["variables"]
    out = []
    pairs = [(names[i], names[j]) for i in range(len(names)) for j in range(i + 1, len(names))][:MAX_PAIRS]
    for x, y in pairs:
        xv, yv = ds.numeric_column(x).to_numpy(), ds.numeric_column(y).to_numpy()
        ok = np.isfinite(xv) & np.isfinite(yv)
        line = None
        if ok.sum() > 2 and np.ptp(xv[ok]) > 0:
            b, a0 = np.polyfit(xv[ok], yv[ok], 1)
            line = (a0, b)
        title = rt("{first} and {second}", first=_label(ds, y), second=_label(ds, x))
        out.append(Chart(f"scatter_{x}_{y}", title, scatter(xv, yv, title, _label(ds, x), _label(ds, y), line)))
    return out


def _groups(a, result, spec, ds):
    labels = a.level_labels(spec, ds)
    out = []
    for t in result["raw"]["tests"]:
        groups = t["groups"]
        means = [g.get("mean") for g in groups]
        cis = [_t_ci(g.get("mean"), g.get("sd"), g.get("n")) for g in groups]
        if a.id == "ttest_independent":
            labs = labels
        else:
            labs = [labels[g["code"] - 1] for g in groups]
        title = rt("{variable} by group", variable=_label(ds, t["name"]))
        out.append(Chart(f"means_{t['name']}", title,
                         means_ci(labs, means, [c[0] for c in cis], [c[1] for c in cis], title, _label(ds, t["name"]))))
    return out


def _paired(a, result, spec, ds):
    out = []
    for t in result["raw"]["tests"]:
        labs = [_label(ds, t["first"]), _label(ds, t["second"])]
        means = [t.get("mean1"), t.get("mean2")]
        cis = [_t_ci(t.get("mean1"), t.get("sd1"), t.get("n")), _t_ci(t.get("mean2"), t.get("sd2"), t.get("n"))]
        title = rt("{first} and {second}", first=labs[0], second=labs[1])
        out.append(Chart(f"means_{t['first']}_{t['second']}", title,
                         means_ci(labs, means, [c[0] for c in cis], [c[1] for c in cis], title, rt("Mean"))))
    return out


def _one(a, result, spec, ds):
    mu = float(a.options(spec).get("test_value", 0))
    tests = result["raw"]["tests"]
    if not tests:
        return []
    labs = [_label(ds, t["name"]) for t in tests]
    means = [t.get("mean") for t in tests]
    cis = [_t_ci(t.get("mean"), t.get("sd"), t.get("n")) for t in tests]
    title = rt("Means and the test value")
    return [Chart("means_one", title, means_ci(labs, means, [c[0] for c in cis], [c[1] for c in cis], title, rt("Mean"),
                                               ref=mu, ref_label=rt("test value {value}", value=number(f"{mu:g}"))))]


def _scree(a, result, spec, ds):
    ev = result["raw"]["eigen"]
    xs = list(range(1, len(ev) + 1))
    real, high = [e["value"] for e in ev], [e["random_high"] for e in ev]
    title = rt("Scree plot with parallel analysis")
    step = 1 if len(xs) <= 15 else 2 if len(xs) <= 30 else 5 if len(xs) <= 75 else 10
    ticks = [0] + [x for x in xs if x % step == 0] + ([len(xs) + step - len(xs) % step] if len(xs) % step else [])
    p = Plot(0, ticks[-1], 0, max(real + high) * 1.05, title, rt("Factor"), rt("Eigenvalue"), xticks=ticks)
    p.polyline(xs, high, color=RED, width=1.3)
    p.points(xs, high, r=2.2, color=RED, opacity=1)
    p.polyline(xs, real)
    p.points(xs, real, r=3.2, opacity=1)
    p.note(rt("Blue: these items. Red: 95th percentile of random data"))
    return [Chart("scree", title, p.svg())]


def _twoway(a, result, spec, ds):
    raw = result["raw"]
    y, first, second = a._names(spec, ds)
    la, lb = a.level_labels(spec, ds, "factor_a"), a.level_labels(spec, ds, "factor_b")
    cell = {(c["a"], c["b"]): (c, *_t_ci(c.get("mean"), c.get("sd"), c.get("n"))) for c in raw["cells"]}
    series = []
    for j, lab in enumerate(lb, 1):
        row = [cell[(i, j)] for i in range(1, len(la) + 1)]
        series.append((lab, [c[0]["mean"] for c in row], [c[1] for c in row], [c[2] for c in row]))
    title = rt("{outcome} by {first} and {second}", outcome=y, first=first, second=second)
    svg = lines_chart(list(range(len(la))), series, title, first, y, xcats=la, legend_title=rt("Lines: {variable}", variable=second),
                      note=rt("Means with 95% confidence intervals"))
    return [_sized("interaction", title, svg)]


def _sized(cid, title, svg):
    import re
    w, h = re.search(r'width="(\d+)" height="(\d+)"', svg).groups()
    return Chart(cid, title, svg, int(w), int(h))


def _repeated(a, result, spec, ds):
    raw = result["raw"]
    labs = [_label(ds, m["name"]) for m in raw["measures"]]
    cis = [_t_ci(m["mean"], m["sd"], raw["n"]) for m in raw["measures"]]
    title = rt("Means of the measurements")
    svg = lines_chart(list(range(len(labs))), [("", [m["mean"] for m in raw["measures"]], [c[0] for c in cis], [c[1] for c in cis])],
                      title, "", rt("Mean"), xcats=labs, note=rt("Means with 95% confidence intervals"))
    return [_sized("means", title, svg)]


def _mediation(a, result, spec, ds):
    raw = result["raw"]
    from .analyses.words import f2
    star = lambda p: "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else ""  # noqa: E731
    path = lambda model, term: next(c for c in raw[model]["coefficients"] if c["term"] == term)  # noqa: E731
    say = lambda letter, c: f"{letter} = {f2(c['b'])}{star(c['p'])}"  # noqa: E731
    title = rt("Paths of the mediation")
    r = spec["roles"]
    svg = path_diagram(_label(ds, r["predictor"][0]), _label(ds, r["mediator"][0]), _label(ds, r["outcome"][0]),
                       say("a", path("model_m", "v2")), say("b", path("model_y", "v3")), say("c'", path("model_y", "v2")), title)
    return [_sized("paths", title, svg)]


def _moderation(a, result, spec, ds):
    """Predicted outcome on the predictor, one line per value of the moderator (covariates at their means)."""
    raw = result["raw"]
    f = a.frame(spec, ds).dropna().to_numpy(float)
    b = [c["b"] for c in raw["model"]["coefficients"]]
    base = b[0] + float(f[:, 3:].mean(0) @ np.array(b[4:])) if f.shape[1] > 3 else b[0]
    x, y, w = (_label(ds, spec["roles"][r][0]) for r in ("predictor", "outcome", "moderator"))
    term = a.terms(spec, ds)[1]
    ends = [0.0, 1.0] if raw["binary_x"] else [float(f[:, 1].min()), float(f[:, 1].max())]
    cats = [term["reference"], term["category"]] if raw["binary_x"] and term["level"] is not None else None
    series = []
    for s, lab in zip(raw["slopes"], a.moderator_values(raw, spec, ds)):
        wc = s["at"] - raw["mean_w"]
        series.append((lab, [base + b[2] * wc + s["b"] * (v - raw["mean_x"]) for v in ends], None, None))
    title = rt("{outcome} by {first} and {second}", outcome=y, first=x, second=w)
    svg = lines_chart(ends, series, title, x, rt("Predicted {outcome}", outcome=y), xcats=cats,
                      legend_title=rt("Lines: {variable}", variable=w))
    return [_sized("slopes", title, svg)]


def _missing(a, result, spec, ds):
    raw = result["raw"]
    rows = sorted((v for v in raw["variables"] if v["missing"]), key=lambda v: -v["missing"])[:20]
    if not rows:
        return []
    title = rt("Missing values by variable")
    left, top, step = 170, 40, 22
    h = top + step * len(rows) + 16
    room = W - left - 60
    most = max(v["share"] for v in rows)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" font-family="{FONT}" '
           f'font-size="11"><rect width="{W}" height="{h}" fill="white"/><text x="{W / 2}" y="20" text-anchor="middle" '
           f'font-size="13" font-weight="600" fill="#111827">{_e(title)}</text>']
    for i, v in enumerate(rows):
        lab, y = _label(ds, v["name"]), top + i * step
        out.append(f'<text x="{left - 8}" y="{y + 13}" text-anchor="end" fill="#374151">'
                   f'{_e(lab if len(lab) <= 26 else lab[:25] + chr(8230))}</text><rect x="{left}" y="{y + 2}" '
                   f'width="{max(1, room * v["share"] / most):.1f}" height="{step - 7}" fill="{ACCENT_LIGHT}" stroke="{ACCENT}" '
                   f'stroke-width="0.8"/><text x="{left + room * v["share"] / most + 6:.1f}" y="{y + 13}" fill="{GREY}">'
                   f'{_e(number("%.1f%%" % (100 * v["share"])))}</text>')
    return [Chart("missing", title, "".join(out) + "</svg>", W, h)]


def _regression(a, result, spec, ds):
    raw = result["raw"]
    cases = raw.get("cases")
    if not cases:
        return []
    out = [Chart("resid_fitted", rt("Residuals against predicted values"),
                 residuals_fitted(cases["fitted"], cases["std_resid"])),
           Chart("qq", rt("Normal Q-Q plot of the residuals"), qq(cases["std_resid"])),
           Chart("cooks", rt("Cook's distance"), cooks(cases["cooks"], raw["blocks"][-1]["k"]))]
    preds = spec["roles"]["predictors"]
    if len(preds) == 1 and not a.is_categorical(ds, preds[0]):
        y = spec["roles"]["outcome"][0]
        c = raw["blocks"][-1]["coefficients"]
        title = rt("{first} and {second}", first=_label(ds, y), second=_label(ds, preds[0]))
        out.insert(0, Chart("scatter", title, scatter(ds.numeric_column(preds[0]).to_numpy(),
                                                      ds.numeric_column(y).to_numpy(), title, _label(ds, preds[0]),
                                                      _label(ds, y), (c[0]["b"], c[1]["b"]))))
    return out
