"""Checking a result with the second engine: both engines compute, the raw numbers are compared.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import math

# Two independent computations in double precision agree to about 12-15 significant digits;
# anything beyond 1e-8 (relative) is a real difference, not rounding.
TOLERANCE = 1e-8


def compare(a, b, path: str = "") -> tuple[float, list[str]]:
    """(largest relative difference, list of differences beyond TOLERANCE)."""
    worst, diffs = 0.0, []

    def walk(x, y, p):
        nonlocal worst
        if isinstance(x, dict) and isinstance(y, dict):
            for k in sorted(set(x) | set(y)):
                walk(x.get(k), y.get(k), f"{p}.{k}" if p else k)
        elif isinstance(x, list) and isinstance(y, list):
            if len(x) != len(y):
                diffs.append(f"{p}: {len(x)} vs {len(y)} items")
            for i, (u, v) in enumerate(zip(x, y)):
                walk(u, v, f"{p}[{i}]")
        elif isinstance(x, (int, float)) and isinstance(y, (int, float)) and not isinstance(x, bool):
            rel = abs(x - y) / max(1.0, abs(x), abs(y))
            if math.isnan(rel):
                rel = math.inf
            worst = max(worst, rel)
            if rel > TOLERANCE:
                diffs.append(f"{p}: {x!r} vs {y!r}")
        elif x != y:
            diffs.append(f"{p}: {x!r} vs {y!r}")
            worst = math.inf if worst == 0.0 else worst

    walk(a, b, path)
    return worst, diffs


def describe_check(primary_label: str, second_label: str, worst: float, diffs: list[str],
                   engine_names: list[str] | None = None) -> dict:
    out = _describe(primary_label, second_label, worst, diffs)
    out["engine_names"] = list(engine_names or [])
    return out


def _describe(primary_label, second_label, worst, diffs) -> dict:
    if diffs:
        text = (f"Checked with a second engine: {primary_label} and {second_label} DISAGREE on "
                f"{len(diffs)} number(s): " + "; ".join(diffs[:3]) + (" ..." if len(diffs) > 3 else "")
                + ". Please report this.")
        return {"status": "disagree", "engines": [primary_label, second_label],
                "max_relative_difference": worst, "differences": diffs[:50], "text": text}
    shown = "identical" if worst == 0 else f"largest difference {worst:.0e}"
    return {"status": "agree", "engines": [primary_label, second_label],
            "max_relative_difference": worst, "differences": [],
            "text": f"Checked with a second engine: {primary_label} and {second_label} give the same numbers ({shown})."}
