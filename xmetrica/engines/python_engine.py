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
