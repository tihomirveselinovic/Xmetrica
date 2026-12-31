"""What the engines say when they cannot compute, in the language of the program or of the results.

Both engines (the R code too) say the same English sentences. explain() finds the sentence in MESSAGES and gives it in
another language with its values; anything else, such as an error of R itself, stays as it is.

Copyright (C) 2026 Tihomir Veselinovi\u0107 - GPL-3.0-or-later
"""
from __future__ import annotations

import re

from ..i18n import E_, tr

WITH_REASON = [E_("R stopped without a result.\n{message}"), E_("R: {message}"), E_("Python engine: {message}")]
MESSAGES = [
    E_("Cancelled."),
    E_("R did not finish in time."),
    E_("R was not found. Install R from https://cran.r-project.org or set its path in Settings."),
    E_("Unknown engine: {name}"),
    E_("The {engine} engine cannot run '{analysis}' yet."),
    E_("{engine} cannot run this analysis yet"),
    E_("no second engine can run this analysis yet"),
    E_("only {n} complete cases for {k} predictors; at least {least} are needed"),
    E_("the outcome has the same value for every case"),
    E_("all analysed cases are in the same outcome category"),
    E_("the predictors are perfectly collinear (one is a combination of the others)"),
    E_("HC3 standard errors cannot be computed: a case is fitted exactly (for example, it is alone in its category); "
       "merge the category or turn HC3 off"),
    E_("fewer than 3 cases answered all items"),
    E_("{n} cases answered all items; factor analysis needs more cases than items"),
    E_("'{name}' has the same value in all cases used; leave it out"),
    E_("the polychoric correlation of '{first}' and '{second}' cannot be estimated (some combinations of answers do not "
       "occur, or the items are almost copies); use Pearson correlations"),
    E_("the correlations are not consistent with each other (the matrix is not positive definite): an item is a copy or a "
       "sum of others"),
    E_("the polychoric correlations are not consistent with each other (the matrix is not positive definite); use Pearson "
       "correlations"),
    E_("a combination of the two factors has no cases; the interaction cannot be estimated"),
    E_("every combination of the two factors has only one case; the error cannot be estimated"),
    E_("the outcome does not vary within the combinations of the two factors"),
    E_("too few cases with all measurements; there must be at least as many cases as measurements"),
    E_("all cases change in exactly the same way; the error cannot be estimated"),
    E_("too many bootstrap samples cannot be computed; there are too few cases or a category is too rare"),
    E_("no case has a value for all variables"),
]


def _pattern(text: str):
    parts = re.split(r"\{(\w+)\}", text)
    return re.compile("".join(f"(?P<{p}>.+)" if i % 2 else re.escape(p) for i, p in enumerate(parts)), re.S)


_PATTERNS = [(t, _pattern(t)) for t in WITH_REASON + MESSAGES]


def explain(message: str, say=tr) -> str:
    """The message in the language of the program (say=tr) or of the results (say=rt)."""
    for text, pattern in _PATTERNS:
        m = pattern.fullmatch(message)
        if m:
            values = m.groupdict()
            if "message" in values:
                values["message"] = explain(values["message"], say)
            return say(text, **values)
    return message
