"""Stand-alone R and Python scripts that reproduce an analysis without Xmetrica.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from datetime import date

from . import __version__
from . import analyses
from .data import Dataset

LANGUAGES = {"r": ("R", ".R"), "python": ("Python", ".py")}


def _r_str(s) -> str:
    return '"' + str(s).replace("\\", "/").replace('"', '\\"') + '"'


def _r_value(v) -> str:
    return _r_str(v) if isinstance(v, str) else repr(v)


def make_script(language: str, spec: dict, ds: Dataset) -> str:
    a = analyses.get(spec["analysis"])
    src = ds.source or {}
    file = src.get("file", "data.csv")
    fmt = src.get("format", "csv")
    opts = src.get("options", {})
    missing = {n: ds.variable(n).missing_values for n in a.columns(spec)
               if n in ds and ds.variable(n).missing_values}
    head_lines = [f"{a.title} - script made by Xmetrica {__version__} on {date.today().isoformat()}",
                  "It gives the same numbers as Xmetrica without the program."]
    if language == "r":
        out = ["# " + line for line in head_lines]
        out += ["# Run it in R or RStudio:  source(\"this_file.R\")", ""]
        if fmt == "csv":
            out.append(f"data <- read.csv({_r_str(file)}, sep = {_r_str(opts.get('sep', ','))}, "
                       f"dec = {_r_str(opts.get('decimal', '.'))}, "
                       f"na.strings = c(\"\", \"NA\", \"N/A\", \".\", \"NaN\"), check.names = FALSE, "
                       f"fileEncoding = {_r_str(_r_encoding(opts.get('encoding', 'utf-8')))})")
        elif fmt == "excel":
            out.append(f"data <- as.data.frame(readxl::read_excel({_r_str(file)}, "
                       f"sheet = {_r_value(opts.get('sheet', 0) + 1 if isinstance(opts.get('sheet', 0), int) else opts['sheet'])}))")
        elif fmt == "spss":
            out.append(f"data <- as.data.frame(haven::read_sav({_r_str(file)}))  # missing-value codes of the .sav file become NA")
        else:
            out.append(f"data <- as.data.frame(haven::read_dta({_r_str(file)}))")
        for n, codes in missing.items():
            out.append(f"data[[{_r_str(n)}]][data[[{_r_str(n)}]] %in% c({', '.join(_r_value(c) for c in codes)})] <- NA"
                       "  # missing-value codes")
        out += ["", a.script_body("r", spec, ds) if a.script_needs_data else a.script_body("r", spec)]
        return "\n".join(out)
    if language == "python":
        out = ['"""' + "\n".join(head_lines), "Run it with:  python this_file.py", '"""',
               "import numpy as np", "import pandas as pd", "from scipy import stats", ""]
        if fmt == "csv":
            out.append(f"data = pd.read_csv({file!r}, sep={opts.get('sep', ',')!r}, "
                       f"decimal={opts.get('decimal', '.')!r}, encoding={opts.get('encoding', 'utf-8')!r},\n"
                       f"                   na_values=['', 'NA', 'N/A', '.', 'NaN'], keep_default_na=False,"
                       f" skipinitialspace=True)")
            out.append("data.columns = [str(c).strip() for c in data.columns]")
        elif fmt == "excel":
            out.append(f"data = pd.read_excel({file!r}, sheet_name={opts.get('sheet', 0)!r})")
        elif fmt == "spss":
            out += ["import pyreadstat", f"data, meta = pyreadstat.read_sav({file!r})  # missing-value codes of the .sav file become NaN"]
        else:
            out += ["import pyreadstat", f"data, meta = pyreadstat.read_dta({file!r})"]
        for n, codes in missing.items():
            out.append(f"data[{n!r}] = data[{n!r}].where(~data[{n!r}].isin({list(codes)!r}))  # missing-value codes")
        out += ["", "", a.script_body("python", spec, ds) if a.script_needs_data else a.script_body("python", spec)]
        return "\n".join(out)
    raise ValueError(f"Unknown script language: {language}")


def _r_encoding(enc: str) -> str:
    return {"utf-8-sig": "UTF-8-BOM", "utf-8": "UTF-8", "cp1250": "CP1250"}.get(enc.lower(), enc)
