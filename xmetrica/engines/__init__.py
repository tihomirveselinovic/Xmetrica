"""Engines and the capability registry.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from .base import Engine, EngineCancelled, EngineError  # noqa: F401
from .messages import explain  # noqa: F401
from .python_engine import PythonEngine
from .r_engine import REngine, find_rscript  # noqa: F401

ENGINES: dict[str, Engine] = {"r": REngine(), "python": PythonEngine()}
DEFAULT_ENGINE = "r"
ENGINE_LABELS = {"r": "R", "python": "Python"}


def get_engine(name: str) -> Engine:
    try:
        return ENGINES[name]
    except KeyError:
        raise EngineError(f"Unknown engine: {name}") from None


def set_rscript(path: str | None) -> None:
    ENGINES["r"] = REngine(path or None)


def choose_engine(analysis_id: str, preferred: str) -> tuple[Engine, dict | None]:
    """The preferred engine if it can run the analysis, otherwise another one plus {"engine", "why"}: the reason in English, see explain()."""
    eng = get_engine(preferred)
    ok, msg = eng.available()
    if ok and eng.supports(analysis_id):
        return eng, None
    reason = msg if not ok else f"{ENGINE_LABELS[preferred]} cannot run this analysis yet"
    for name, other in ENGINES.items():
        if name != preferred and other.supports(analysis_id) and other.available()[0]:
            return other, {"engine": ENGINE_LABELS[name], "why": reason}
    raise EngineError(reason)
