"""Pieces of sentences that the analyses share, in the language of the results (i18n.rt).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from ..i18n import R_, comma_decimals, number, rt
from ..results import fmt_value

EFFECTS = {"negligible": R_("negligible effect"), "small": R_("small effect"), "medium": R_("medium effect"),
           "large": R_("large effect"), "": R_("effect not defined")}
ASSOCIATIONS = {"negligible": R_("negligible association"), "small": R_("small association"),
                "medium": R_("medium association"), "large": R_("large association"), "": R_("association not defined")}
ALTERNATIVES = {"two-sided": R_("two-sided"), "greater": R_("greater"), "less": R_("less")}


def f1(v) -> str:
    return fmt_value(v, "f1")


def f2(v) -> str:
    return fmt_value(v, "f2")


def f3(v) -> str:
    return fmt_value(v, "f3")


def plain(v) -> str:
    """A number as short as possible: 3, 2.5."""
    return number(f"{v:g}")


def p_text(p: float | None) -> str:
    if p is None:
        return rt("p not defined")
    shown = fmt_value(p, "p")
    return f"p {shown}" if shown.startswith("<") else f"p = {shown}"


def df_text(df: float) -> str:
    return fmt_value(df, "df")


def effect(size: str) -> str:
    return rt(EFFECTS[size])


def association(size: str) -> str:
    return rt(ASSOCIATIONS[size])


def alternative(alt: str) -> str:
    return rt(ALTERNATIVES[alt])


def listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + f" {rt('and')} " + names[-1]


def ci(level: float) -> tuple[str, str]:
    """The two column headings of a confidence interval."""
    lvl = percent(level)
    return rt("{level}% CI lower", level=lvl), rt("{level}% CI upper", level=lvl)


def percent(level: float) -> int:
    return int(round(float(level) * 100))


def later() -> str:
    return rt("Checked when the analysis is prepared.")


def ci_text(level: float, low, high) -> str:
    """95% CI [.12, .48] for coefficients between -1 and 1."""
    return rt("{level}% CI [{low}, {high}]", level=percent(level), low=fmt_value(low, "r"), high=fmt_value(high, "r"))


def r2(v) -> str:
    return fmt_value(v, "r")


def series(parts: list[str]) -> str:
    """Statistics one after another. With a decimal comma they are set apart with semicolons."""
    return ("; " if comma_decimals() else ", ").join(parts)
