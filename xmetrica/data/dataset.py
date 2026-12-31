"""A data set: the values (a pandas DataFrame) plus a description of every variable.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

MEASURES = ("nominal", "ordinal", "scale")
TYPES = ("numeric", "string")
# Whole numbers with at most this many different values are guessed to be category codes.
SMALL_CODE_COUNT = 10


@dataclass
class Variable:
    """Description of one variable (column)."""
    name: str
    type: str = "numeric"            # numeric | string
    measure: str = "scale"           # nominal | ordinal | scale
    label: str = ""
    value_labels: dict[Any, str] = field(default_factory=dict)
    missing_values: list[Any] = field(default_factory=list)   # user-defined missing codes
    guessed: bool = False            # the program guessed the measure of few whole numbers; the user has not said it

    def to_dict(self) -> dict:
        d: dict[str, Any] = {"name": self.name, "type": self.type, "measure": self.measure}
        if self.label:
            d["label"] = self.label
        if self.value_labels:
            d["value_labels"] = [{"value": _json_value(k), "label": v} for k, v in self.value_labels.items()]
        if self.missing_values:
            d["missing_values"] = [_json_value(v) for v in self.missing_values]
        if self.guessed:
            d["guessed"] = True
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Variable":
        v = cls(name=str(d["name"]), type=d.get("type", "numeric"), measure=d.get("measure", "scale"),
                label=d.get("label", ""))
        if v.type not in TYPES:
            raise ValueError(f"Variable {v.name}: unknown type '{v.type}'")
        if v.measure not in MEASURES:
            raise ValueError(f"Variable {v.name}: unknown measure '{v.measure}'")
        v.value_labels = {item["value"]: str(item["label"]) for item in d.get("value_labels", [])}
        v.missing_values = list(d.get("missing_values", []))
        v.guessed = bool(d.get("guessed", False))
        return v

    def display_name(self) -> str:
        return f"{self.label} ({self.name})" if self.label and self.label != self.name else self.name


def _json_value(v):
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        f = float(v)
        return int(f) if f.is_integer() else f
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


class Dataset:
    """Values plus variable descriptions. Column order of the frame is the variable order."""

    def __init__(self, frame: pd.DataFrame, variables: list[Variable] | None = None,
                 source: dict | None = None):
        self.frame = frame.reset_index(drop=True)
        self.frame.columns = [str(c) for c in self.frame.columns]
        known = {v.name: v for v in (variables or [])}
        self.variables: list[Variable] = [known.get(c) or infer_variable(c, self.frame[c])
                                          for c in self.frame.columns]
        self.source = source or {}

    # ---- lookup
    @property
    def names(self) -> list[str]:
        return [v.name for v in self.variables]

    def variable(self, name: str) -> Variable:
        for v in self.variables:
            if v.name == name:
                return v
        raise KeyError(f"No variable named '{name}'")

    def __contains__(self, name: str) -> bool:
        return name in self.names

    @property
    def n_cases(self) -> int:
        return len(self.frame)

    # ---- values
    def column(self, name: str) -> pd.Series:
        """Values with user-defined missing codes turned into NaN."""
        v = self.variable(name)
        s = self.frame[name]
        if v.missing_values:
            s = s.where(~s.isin(v.missing_values))
        return s

    def numeric_column(self, name: str) -> pd.Series:
        s = self.column(name)
        if not pd.api.types.is_numeric_dtype(s):
            s = pd.to_numeric(s, errors="coerce")
        return s.astype(float)

    def analysis_frame(self, names: list[str]) -> pd.DataFrame:
        """Numeric columns for an analysis, missing codes applied (NaN = missing)."""
        return pd.DataFrame({n: self.numeric_column(n) for n in names})

    def categories(self, name: str) -> tuple[pd.Series, list, list]:
        """A categorical variable as numeric codes for the engines.
        Returns (codes, levels, missing_levels): valid values get codes 1..k in sorted order,
        user-defined missing values the codes after them, empty cells NaN."""
        v = self.variable(name)
        raw = self.frame[name]
        present = pd.unique(raw.dropna())
        try:
            present = sorted(present, key=float)
        except (TypeError, ValueError):
            present = sorted(present, key=str)
        present = [_json_value(x) for x in present]
        valid = [x for x in present if x not in v.missing_values]
        missing = [x for x in present if x in v.missing_values]
        code_of = {x: i for i, x in enumerate(valid + missing, 1)}
        codes = raw.map(lambda x: np.nan if pd.isna(x) else float(code_of[_json_value(x)]))
        return codes.astype(float), valid, missing

    def value_label(self, name: str, value) -> str:
        v = self.variable(name)
        for k, lab in v.value_labels.items():
            try:
                if float(k) == float(value):
                    return lab
            except (TypeError, ValueError):
                if str(k) == str(value):
                    return lab
        return ""

    def set_variable(self, var: Variable) -> None:
        for i, v in enumerate(self.variables):
            if v.name == var.name:
                self.variables[i] = var
                return
        raise KeyError(var.name)


def infer_variable(name: str, s: pd.Series) -> Variable:
    """A first guess at type and measurement level; the user can change it."""
    if pd.api.types.is_numeric_dtype(s):
        vals = s.dropna()
        few_codes = (len(vals) > 0 and bool(np.all(np.mod(vals, 1) == 0))
                     and vals.nunique() <= SMALL_CODE_COUNT)
        return Variable(name=name, type="numeric", measure="nominal" if few_codes else "scale", guessed=unclear(s))
    return Variable(name=name, type="string", measure="nominal")


def unclear(s: pd.Series, codes=()) -> bool:
    """Three to ten different whole numbers can be categories, ratings or numbers; the values do not show which.
    Two values mean the same in every analysis, however they are measured. codes: missing-value codes."""
    vals = s[~s.isin(list(codes))].dropna()
    return 2 < vals.nunique() <= SMALL_CODE_COUNT and bool(np.all(np.mod(vals, 1) == 0))
