"""Reading data files: CSV/text, Excel, SPSS (.sav), Stata (.dta).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import csv
import os

import pandas as pd

from .dataset import Dataset, Variable

SUPPORTED = {
    ".csv": "csv", ".txt": "csv", ".tsv": "csv", ".dat": "csv",
    ".xlsx": "excel", ".xlsm": "excel", ".xls": "excel",
    ".sav": "spss", ".zsav": "spss",
    ".dta": "stata",
}

FILE_FILTER = ("Data files (*.csv *.txt *.tsv *.dat *.xlsx *.xlsm *.xls *.sav *.zsav *.dta);;"
               "CSV / text (*.csv *.txt *.tsv *.dat);;Excel (*.xlsx *.xlsm *.xls);;"
               "SPSS (*.sav *.zsav);;Stata (*.dta);;All files (*)")


class DataError(Exception):
    pass


def file_format(path: str) -> str:
    fmt = SUPPORTED.get(os.path.splitext(path)[1].lower())
    if not fmt:
        raise DataError(f"Unknown data file type: {os.path.basename(path)}")
    return fmt


def fingerprint(path: str) -> dict:
    """Identity of a data file: SHA-256 of its bytes and its size. Used to notice when the data
    behind a project's results have changed."""
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return {"sha256": h.hexdigest(), "size": os.path.getsize(path)}


def read_data(path: str, options: dict | None = None) -> Dataset:
    """Read a data file. options: csv -> sep, decimal, encoding; excel -> sheet."""
    if not os.path.isfile(path):
        raise DataError(f"File not found: {path}")
    ds = _read(path, dict(options or {}))
    ds.source["fingerprint"] = fingerprint(path)
    return ds


def _read(path: str, options: dict) -> Dataset:
    fmt = file_format(path)
    try:
        if fmt == "csv":
            frame, used = _read_csv(path, options)
            return Dataset(frame, source={"file": path, "format": "csv", "options": used})
        if fmt == "excel":
            sheet = options.get("sheet", 0)
            frame = pd.read_excel(path, sheet_name=sheet)
            frame = frame.dropna(axis=1, how="all")
            return Dataset(frame, source={"file": path, "format": "excel", "options": {"sheet": sheet}})
        return _read_readstat(path, fmt)
    except DataError:
        raise
    except Exception as e:  # pandas/pyreadstat errors become one readable message
        raise DataError(f"Could not read {os.path.basename(path)}: {e}") from e


def _read_csv(path: str, options: dict) -> tuple[pd.DataFrame, dict]:
    encoding = options.get("encoding") or _guess_encoding(path)
    sep = options.get("sep")
    decimal = options.get("decimal")
    if sep is None or decimal is None:
        with open(path, encoding=encoding, newline="") as f:
            sample = f.read(64_000)
        if sep is None:
            sep = _sniff_sep(sample, path)
        if decimal is None:
            decimal = "," if sep == ";" and _has_decimal_commas(sample, sep) else "."
    frame = pd.read_csv(path, sep=sep, decimal=decimal, encoding=encoding,
                        na_values=["", "NA", "N/A", ".", "NaN"], keep_default_na=False,
                        skipinitialspace=True)
    frame.columns = [str(c).strip() for c in frame.columns]
    return frame, {"sep": sep, "decimal": decimal, "encoding": encoding}


def _guess_encoding(path: str) -> str:
    with open(path, "rb") as f:
        raw = f.read(64_000)
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    try:
        raw.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "cp1250"   # Central European Windows (Bosnian, Croatian, Serbian Latin)


def _sniff_sep(sample: str, path: str) -> str:
    if path.lower().endswith(".tsv"):
        return "\t"
    try:
        return csv.Sniffer().sniff(sample.split("\n", 20)[0] + "\n", delimiters=",;\t|").delimiter
    except csv.Error:
        first = sample.split("\n", 1)[0]
        counts = {d: first.count(d) for d in (",", ";", "\t", "|")}
        best = max(counts, key=counts.get)
        return best if counts[best] else ","


def _has_decimal_commas(sample: str, sep: str) -> bool:
    import re
    body = sample.split("\n")[1:50]
    return any(re.search(r"(^|" + re.escape(sep) + r")\s*-?\d+,\d+\s*(" + re.escape(sep) + r"|$)", line)
               for line in body)


def _read_readstat(path: str, fmt: str) -> Dataset:
    import pyreadstat
    if fmt == "spss":
        frame, meta = pyreadstat.read_sav(path, user_missing=True, apply_value_formats=False)
    else:
        frame, meta = pyreadstat.read_dta(path, apply_value_formats=False)
    labels = dict(zip(meta.column_names, meta.column_labels or [None] * len(meta.column_names)))
    measures = getattr(meta, "variable_measure", {}) or {}
    value_labels = getattr(meta, "variable_value_labels", {}) or {}
    user_missing = getattr(meta, "missing_user_values", {}) or {}
    ranges = getattr(meta, "missing_ranges", {}) or {}
    variables = []
    for name in frame.columns:
        is_num = pd.api.types.is_numeric_dtype(frame[name])
        measure = measures.get(name, "unknown")
        if measure not in ("nominal", "ordinal", "scale"):
            measure = ("nominal" if value_labels.get(name) else "scale") if is_num else "nominal"
        missing = list(user_missing.get(name, []))
        for r in ranges.get(name, []):
            lo, hi = r.get("lo"), r.get("hi")
            if lo == hi and lo not in missing:
                missing.append(lo)
            elif lo is not None and hi is not None and is_num:
                vals = frame[name][(frame[name] >= lo) & (frame[name] <= hi)].dropna().unique()
                missing.extend(v for v in vals if v not in missing)
        variables.append(Variable(name=name, type="numeric" if is_num else "string", measure=measure,
                                  label=labels.get(name) or "",
                                  value_labels=dict(value_labels.get(name, {})),
                                  missing_values=missing))
    return Dataset(frame, variables, source={"file": path, "format": fmt, "options": {}})
