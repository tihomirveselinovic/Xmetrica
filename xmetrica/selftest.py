"""Self-test of an installed Xmetrica: known values (NIST) and R = Python on the example data.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import math
import os

import pandas as pd

from . import __version__, analyses, engines
from .data import Dataset, read_data
from .paths import examples_dir

# NIST StRD univariate summary statistics, certified values (mean, standard deviation).
# The data sets are built exactly as NIST defines them. Required number of correct digits (LRE):
# NumAcc4 is stored with 9 significant digits in front of the decimal part, so a double precision
# number holds its deviations to about 8 digits - no program can do better from double input.
MIN_LRE = {"NumAcc1": 9, "NumAcc2": 9, "NumAcc3": 9, "NumAcc4": 8}


def nist_sets() -> dict[str, tuple[list[float], float, float]]:
    def alternating(first: float, low: float, high: float) -> list[float]:
        return [first] + [low, high] * 500
    return {
        "NumAcc1": ([10000001.0, 10000003.0, 10000002.0], 10000002.0, 1.0),
        "NumAcc2": (alternating(1.2, 1.1, 1.3), 1.2, 0.1),
        "NumAcc3": (alternating(1000000.2, 1000000.1, 1000000.3), 1000000.2, 0.1),
        "NumAcc4": (alternating(10000000.2, 10000000.1, 10000000.3), 10000000.2, 0.1),
    }


def lre(value: float, certified: float) -> float:
    """Log relative error (number of correct significant digits), as used by NIST."""
    if value == certified:
        return 15.0
    return -math.log10(abs(value - certified) / abs(certified))


def compare_raw(a, b, tol=1e-9, path="") -> list[str]:
    """Differences between two raw results (relative tolerance)."""
    diffs = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            diffs += compare_raw(a.get(k), b.get(k), tol, f"{path}.{k}")
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} vs {len(b)}"]
        for i, (x, y) in enumerate(zip(a, b)):
            diffs += compare_raw(x, y, tol, f"{path}[{i}]")
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        if abs(a - b) > tol * max(1.0, abs(a), abs(b)):
            diffs.append(f"{path}: {a!r} vs {b!r}")
    elif a != b:
        diffs.append(f"{path}: {a!r} vs {b!r}")
    return diffs


def run_selftest() -> tuple[bool, str]:
    lines = [f"Xmetrica {__version__} self-test"]
    ok = True
    a = analyses.get("descriptives")
    names = [n for n, e in engines.ENGINES.items() if e.available()[0]]
    lines.append("Engines available: " + ", ".join(names))
    if "r" not in names:
        lines.append("  (R not found: " + engines.get_engine("r").available()[1] + ")")
    # 1. NIST certified values
    for set_name, (values, mean, sd) in nist_sets().items():
        ds = Dataset(pd.DataFrame({"x": values}))
        spec = a.new_spec({"variables": ["x"]})
        for en in names:
            raw = engines.get_engine(en).run("descriptives", ds.analysis_frame(["x"]), a.options(spec), spec["roles"])
            item = raw["variables"][0]
            l_mean, l_sd = lre(item["mean"], mean), lre(item["sd"], sd)
            good = l_mean >= 9 and l_sd >= MIN_LRE[set_name]
            ok &= good
            lines.append(f"  NIST {set_name:8s} {en:6s} mean LRE {min(l_mean, 15):4.1f}, SD LRE {min(l_sd, 15):4.1f}  "
                         f"{'ok' if good else 'FAILED'}")
    # 2. R and Python give the same numbers on the example data
    path = os.path.join(examples_dir(), "students.csv")
    if os.path.isfile(path) and len(names) > 1:
        ds = read_data(path)
        cols = ["age", "study_hours", "exam_score", "satisfaction"]
        for method in ("weighted", "linear"):
            spec = a.new_spec({"variables": cols}, {"percentile_method": method})
            raws = [engines.get_engine(en).run("descriptives", ds.analysis_frame(cols), a.options(spec), spec["roles"])
                    for en in names]
            diffs = compare_raw(raws[0], raws[1])
            ok &= not diffs
            lines.append(f"  R = Python, descriptives ({method} percentiles): "
                         + ("ok" if not diffs else "FAILED " + "; ".join(diffs[:5])))
    elif len(names) < 2:
        lines.append("  R = Python comparison skipped (only one engine available)")
    lines.append("SELFTEST PASSED" if ok else "SELFTEST FAILED")
    return ok, "\n".join(lines)
