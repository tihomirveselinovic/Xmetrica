"""What an engine is: something that turns (analysis, data, options) into raw numbers.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import math
import threading

import pandas as pd

from .messages import explain


class EngineError(Exception):
    """Made with the English message; str() gives it in the language of the program."""

    @property
    def english(self) -> str:
        return str(self.args[0]) if self.args else ""

    def __str__(self) -> str:
        return explain(self.english)


class EngineCancelled(EngineError):
    pass


class Engine:
    name = ""
    label = ""

    def available(self) -> tuple[bool, str]:
        """(usable, message for the user)"""
        raise NotImplementedError

    def supports(self, analysis_id: str) -> bool:
        raise NotImplementedError

    def info(self) -> dict:
        """{'name', 'label', 'version'} - stored in every result."""
        raise NotImplementedError

    def run(self, analysis_id: str, frame: pd.DataFrame, options: dict, roles: dict,
            cancel: threading.Event | None = None) -> dict:
        raise NotImplementedError


def clean(v):
    """JSON-safe number: NaN/inf -> None, numpy scalars -> Python."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    if math.isnan(f) or math.isinf(f):
        return None
    if isinstance(v, (bool,)):
        return v
    if float(f).is_integer() and abs(f) < 2 ** 53 and not isinstance(v, float) and "float" not in type(v).__name__:
        return int(f)
    return f
