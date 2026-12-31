"""Registry of analyses.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from ..i18n import tr
from .base import QUESTIONS, AnalysisDef, Check, Role, SpecError  # noqa: F401
from .descriptives import Descriptives
from .regression import LinearRegression
from .logistic import LogisticRegression
from .anova import OneWayAnova
from .categorical import Crosstab, Frequencies
from .correlation import Correlation
from .designs import RepeatedAnova, TwoWayAnova
from .factor import FactorAnalysis
from .mediation import Mediation, Moderation
from .missing import MissingOverview
from .nonparametric import Friedman, KruskalWallis, MannWhitney, WilcoxonOne, WilcoxonPaired
from .reliability import Reliability
from .ttests import IndependentTTest, OneSampleTTest, PairedTTest

_REGISTRY: dict[str, AnalysisDef] = {}


def register(a: AnalysisDef) -> None:
    _REGISTRY[a.id] = a


def get(analysis_id: str) -> AnalysisDef:
    try:
        return _REGISTRY[analysis_id]
    except KeyError:
        raise SpecError(tr("Unknown analysis: {name}", name=analysis_id)) from None


def all_analyses() -> list[AnalysisDef]:
    return list(_REGISTRY.values())


def for_question(q: str) -> list[AnalysisDef]:
    return [a for a in _REGISTRY.values() if a.question == q]


register(Descriptives())
register(Frequencies())
register(MissingOverview())
register(OneSampleTTest())
register(IndependentTTest())
register(PairedTTest())
register(OneWayAnova())
register(TwoWayAnova())
register(RepeatedAnova())
register(MannWhitney())
register(WilcoxonPaired())
register(WilcoxonOne())
register(KruskalWallis())
register(Friedman())
register(Crosstab())
register(Correlation())
register(LinearRegression())
register(LogisticRegression())
register(Mediation())
register(Moderation())
register(Reliability())
register(FactorAnalysis())
