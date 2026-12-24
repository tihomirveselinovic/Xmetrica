"""How to cite Xmetrica: the one place the program, the tests and the documentation take it from.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from . import __version__

YEAR = 2026                  # of the release; also in CITATION.cff
DOI = "10.5281/zenodo.25615602"   # Zenodo: all versions (each release also has its own)
URL = "https://github.com/tihomirveselinovic/Xmetrica"


def link() -> str:
    return f"https://doi.org/{DOI}" if DOI else URL


def apa() -> str:
    return f"Veselinović, T. ({YEAR}). Xmetrica (Version {__version__}) [Computer software]. {'Zenodo. ' if DOI else ''}{link()}"


def apa_html() -> str:
    return apa().replace("Xmetrica (", "<i>Xmetrica</i> (", 1)


def bibtex() -> str:
    lines = [f"@software{{xmetrica{YEAR},", "  author  = {Veselinovi{\\'c}, Tihomir},", "  title   = {{Xmetrica}},",
             f"  year    = {{{YEAR}}},", f"  version = {{{__version__}}},"]
    if DOI:
        lines.append(f"  doi     = {{{DOI}}},")
    return "\n".join(lines + [f"  url     = {{{link()}}}", "}"])


def sentence() -> str:
    """For the methods section."""
    return f"The analyses were carried out in Xmetrica (Version {__version__}; Veselinović, {YEAR})."
