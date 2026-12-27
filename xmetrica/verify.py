"""Checking a result with the second engine: both engines compute, the raw numbers are compared.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import math

from .engines.messages import explain
from .i18n import number, rt

# Two independent computations in double precision agree to about 12-15 significant digits.
# A number passes when its RELATIVE difference |x - y| / max(|x|, |y|) is within the tolerance -
# a true relative measure, also for very small numbers such as p = 1e-40 - or, except for
# p values, when both are practically zero (absolute difference below ABS_FLOOR, e.g. a mean
# difference of -2e-17 vs 3e-17, which is rounding noise around a true value of zero).
# p values are always compared relatively: p = 1e-20 vs 3e-20 is a real disagreement.
TOLERANCE = 1e-8
ABS_FLOOR = 1e-13


def is_probability(key: str) -> bool:
    return key == "p" or key.endswith("_p") or key.startswith("p_")


def compare(a, b, path: str = "", tolerances: dict | None = None) -> tuple[float, list[str]]:
    """(largest relative difference, differences beyond the tolerance). tolerances: {raw key:
    relative tolerance} for numbers found iteratively (e.g. confidence limits from root finding).
    The largest absolute difference is available as compare.last_abs."""
    worst = {"rel": 0.0, "abs": 0.0}
    diffs: list[str] = []
    tolerances = tolerances or {}

    def walk(x, y, p):
        if isinstance(x, dict) and isinstance(y, dict):
            for k in sorted(set(x) | set(y)):
                walk(x.get(k), y.get(k), f"{p}.{k}" if p else k)
        elif isinstance(x, list) and isinstance(y, list):
            if len(x) != len(y):
                diffs.append(f"{p}: {len(x)} vs {len(y)} items")
            for i, (u, v) in enumerate(zip(x, y)):
                walk(u, v, f"{p}[{i}]")
        elif isinstance(x, (int, float)) and isinstance(y, (int, float)) and not isinstance(x, bool):
            ad = abs(x - y)
            scale = max(abs(x), abs(y))
            rel = ad / scale if scale > 0 else 0.0
            if math.isnan(ad):
                rel = ad = math.inf
            key = p.rsplit(".", 1)[-1].split("[")[0]
            floor = 1e-300 if is_probability(key) else ABS_FLOOR
            ok = rel <= tolerances.get(key, TOLERANCE) or ad <= floor
            if not ok:
                diffs.append(f"{p}: {x!r} vs {y!r} (relative difference {rel:.1e})")
            if ad > floor:                  # differences of practically-zero numbers do not count
                worst["rel"] = max(worst["rel"], rel)
            worst["abs"] = max(worst["abs"], ad)
        elif x != y:
            diffs.append(f"{p}: {x!r} vs {y!r}")
            worst["rel"] = math.inf

    walk(a, b, path)
    compare.last_abs = worst["abs"]
    return worst["rel"], diffs


compare.last_abs = 0.0


def describe_check(primary_label: str, second_label: str, worst: float, diffs: list[str],
                   engine_names: list[str] | None = None) -> dict:
    out = {"status": "disagree" if diffs else "agree", "engines": [primary_label, second_label],
           "max_relative_difference": worst, "max_absolute_difference": compare.last_abs, "differences": diffs[:50],
           "n_differences": len(diffs), "engine_names": list(engine_names or [])}
    return {**out, "text": text(out)}



def skipped(why: str) -> dict:
    out = {"status": "skipped", "why": why}
    return {**out, "text": text(out)}


def text(ver: dict) -> str:
    """What the check found, in the language of the results."""
    if ver["status"] == "skipped":
        return rt("Not checked with a second engine: {why}", why=explain(ver.get("why", ""), rt)) if "why" in ver else ver["text"]
    first, second = ver["engines"]
    if ver["status"] == "disagree":
        diffs = ver["differences"]
        n = ver.get("n_differences", len(diffs))
        return rt("Checked with a second engine: {first} and {second} DISAGREE on {n} number(s): {differences}. "
                  "Please report this.", first=first, second=second, n=n,
                  differences="; ".join(diffs[:3]) + (" ..." if n > 3 else ""))
    worst, most = ver["max_relative_difference"], ver["max_absolute_difference"]
    if worst == 0 and most == 0:
        return rt("Checked with a second engine: {first} and {second} give the same numbers (identical).",
                  first=first, second=second)
    return rt("Checked with a second engine: {first} and {second} give the same numbers (largest relative difference "
              "{relative}, absolute {absolute}).", first=first, second=second, relative=number(f"{worst:.0e}"),
              absolute=number(f"{most:.0e}"))
