"""Reading data files: CSV/text, Excel, SPSS (.sav), Stata (.dta).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import csv
import os

import pandas as pd

from ..i18n import tr
from .dataset import Dataset, Variable, unclear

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
        raise DataError(tr("Unknown data file type: {file}", file=os.path.basename(path)))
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
        raise DataError(tr("File not found: {path}", path=path))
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
        raise DataError(tr("Could not read {file}: {why}", file=os.path.basename(path), why=e)) from e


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
        said = measure in ("nominal", "ordinal", "scale")          # the file says it (.sav)
        if not said:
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
                                  missing_values=missing,
                                  guessed=is_num and not said and unclear(frame[name], missing)))
    return Dataset(frame, variables, source={"file": path, "format": fmt, "options": {}})


WRITE_FILTER = "CSV, comma-separated (*.csv);;Excel workbook (*.xlsx)"


def write_data(ds: Dataset, path: str) -> dict:
    """Save the data as they are used (after the transformations): .csv or .xlsx.

    User-defined missing codes are written as empty cells, so the file means the same when it is
    opened again. CSV: comma-separated, decimal point, UTF-8 with a byte-order mark (Excel reads the
    letters correctly). Excel: the data on the first sheet and a "Variables" sheet with labels,
    measurement levels, value labels and the missing codes that were cleared."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".csv", ".xlsx"):
        raise DataError(tr("Data can be saved as .csv or .xlsx."))
    frame = pd.DataFrame({v.name: ds.column(v.name) for v in ds.variables})
    for v in ds.variables:                       # whole numbers stay whole (1, not 1.0)
        s = frame[v.name]
        if pd.api.types.is_float_dtype(s) and s.notna().any() and (s.dropna() % 1 == 0).all():
            frame[v.name] = s.astype("Int64")
    if ext == ".csv":
        frame.to_csv(path, index=False, encoding="utf-8-sig", lineterminator="\n")
        return {"cases": len(frame), "variables": frame.shape[1]}
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(list(frame.columns))
    for row in frame.itertuples(index=False):
        ws.append([None if pd.isna(x) else (x.item() if hasattr(x, "item") else x) for x in row])
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.freeze_panes = "A2"
    vs = wb.create_sheet("Variables")
    vs.append(["Variable", "Label", "Measured as", "Value labels", "Missing codes (written as empty cells)"])
    for c in vs[1]:
        c.font = Font(bold=True)
    def g(x):
        return f"{x:g}" if isinstance(x, float) else str(x)
    for v in ds.variables:
        vl = "; ".join(f"{g(k)} = {lab}" for k, lab in v.value_labels.items())
        vs.append([v.name, v.label, v.measure, vl, ", ".join(g(m) for m in v.missing_values)])
    for sheet, widths in ((vs, (18, 40, 12, 50, 20)),):
        for col, wd in zip("ABCDE", widths):
            sheet.column_dimensions[col].width = wd
    wb.save(path)
    return {"cases": len(frame), "variables": frame.shape[1]}
