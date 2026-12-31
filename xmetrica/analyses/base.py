"""What every analysis declares: roles (which variables go where), options, checks, result layout.

The engines only compute raw numbers; everything the user sees is built here, the same way
for every engine.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..data import Dataset
from ..i18n import ntr, tr

# The questions of the guided mode (step 3). Analyses register under one of them.
QUESTIONS = {
    "describe": ("Describe data", "Averages, spread, counts and percentages"),
    "compare": ("Compare groups", "Do groups differ on an outcome?"),
    "relate": ("Relationship", "Do two variables go together?"),
    "predict": ("Predict an outcome", "Which variables explain an outcome?"),
    "scale": ("Check a scale", "Do the items of a questionnaire belong together?"),
}


@dataclass
class Role:
    name: str
    title: str
    measures: tuple[str, ...] = ("scale",)   # allowed measurement levels
    min_count: int = 1
    max_count: int | None = None
    hint: str = ""


@dataclass
class Check:
    """One assumption check shown in the guided mode (step 4)."""
    title: str
    status: str          # ok | warn | info
    text: str
    kind: str = ""       # what it checks, for the program: "normality"
    suggest: dict | None = None     # a spec of another analysis the user can run instead (one click)


class SpecError(Exception):
    pass


@dataclass
class Meta:
    """Formal statistical description of an analysis (shown in Help and in docs/analyses.md)."""
    purpose: str = ""
    hypotheses: list[str] = field(default_factory=list)      # H0 / H1 in words
    assumptions: list[str] = field(default_factory=list)     # each with how Xmetrica checks it
    statistics: list[str] = field(default_factory=list)      # what is reported
    effect_size: str = ""
    intervals: str = ""
    missing: str = ""
    interpretation: list[str] = field(default_factory=list)  # rules used for the plain-words text
    references: list[str] = field(default_factory=list)
    validation: list[str] = field(default_factory=list)      # independent checks in the tests


@dataclass
class AnalysisDef:
    id: str = ""
    title: str = ""
    question: str = "describe"
    version: int = 1
    roles: list[Role] = field(default_factory=list)
    defaults: dict = field(default_factory=dict)
    since: str = "0.1"
    meta: Meta = field(default_factory=Meta)
    # Relative tolerance per raw key for the check with the second engine (default verify.TOLERANCE).
    # Iterative results (e.g. confidence limits found by root finding) agree less closely.
    tolerances: dict = field(default_factory=dict)

    # ---- spec helpers
    def new_spec(self, roles: dict[str, list[str]], options: dict | None = None) -> dict:
        return {"analysis": self.id, "version": self.version,
                "roles": {k: list(v) for k, v in roles.items()},
                "options": {**self.defaults, **(options or {})}}

    def options(self, spec: dict) -> dict:
        return {**self.defaults, **spec.get("options", {})}

    def columns(self, spec: dict) -> list[str]:
        cols: list[str] = []
        for r in self.roles:
            for name in spec.get("roles", {}).get(r.name, []):
                if name not in cols:
                    cols.append(name)
        return cols

    def validate(self, spec: dict, ds: Dataset) -> list[str]:
        errors = []
        if spec.get("analysis") != self.id:
            errors.append(tr("Specification is for '{other}', not '{this}'.", other=spec.get("analysis"), this=self.id))
        roles = spec.get("roles", {})
        for r in self.roles:
            names = roles.get(r.name, [])
            if len(names) < r.min_count:
                errors.append(ntr("{role}: choose at least {n} variable.", "{role}: choose at least {n} variables.",
                                  r.min_count, role=tr(r.title)))
            if r.max_count is not None and len(names) > r.max_count:
                errors.append(ntr("{role}: at most {n} variable.", "{role}: at most {n} variables.", r.max_count,
                                  role=tr(r.title)))
            for n in names:
                if n not in ds:
                    errors.append(tr("{role}: variable '{name}' is not in the data.", role=tr(r.title), name=n))
                elif ds.variable(n).type != "numeric" and "scale" in r.measures and len(r.measures) == 1:
                    errors.append(tr("{role}: '{name}' is not numeric.", role=tr(r.title), name=n))
        unknown = set(roles) - {r.name for r in self.roles}
        if unknown:
            errors.append(tr("Unknown roles: {names}.", names=", ".join(sorted(unknown))))
        return errors

    def frame(self, spec: dict, ds: Dataset):
        """The numbers the engine gets (NaN = missing)."""
        return ds.analysis_frame(self.columns(spec))

    def engine_roles(self, spec: dict) -> dict:
        """Roles as the engine sees them (column names in frame())."""
        return spec["roles"]

    script_needs_data = False      # True: script_body(language, spec, ds)

    def roles_for_frame(self, spec: dict, frame) -> dict:
        """Engine roles for a frame made by frame(); a frame whose columns depend on the data (dummy
        variables) carries its roles in frame.attrs["engine_roles"]."""
        return frame.attrs.get("engine_roles") or self.engine_roles(spec)

    def check_spec(self, spec: dict, ds: Dataset) -> None:
        errors = self.validate(spec, ds)
        if errors:
            raise SpecError("\n".join(errors))

    LEVEL_FREE = ("group", "factor_a", "factor_b", "rows", "columns")    # roles in which every variable is a category
    LEVEL_DECIDES = ()             # roles in which the measure decides how a variable enters the computation

    def level_guessed(self, spec: dict, ds: Dataset, decides: bool = False) -> list[str]:
        """The variables whose measure is only the program's guess. decides: only where it changes the numbers."""
        names = [n for r in self.roles if (r.name in self.LEVEL_DECIDES if decides else r.name not in self.LEVEL_FREE)
                 for n in spec.get("roles", {}).get(r.name, [])]
        return [n for n in dict.fromkeys(names) if n in ds and ds.variable(n).guessed]

    # ---- to be provided by each analysis
    needs_engine_for_checks = False   # True: the checks of step 4 use numbers from the engine

    def assumptions(self, spec: dict, ds: Dataset, raw: dict | None = None) -> list[Check]:
        return []

    def build_result(self, raw: dict, spec: dict, ds: Dataset, engine: dict) -> dict:
        raise NotImplementedError

    def script_body(self, language: str, spec: dict) -> str:
        """Code that computes the analysis from a data frame 'data' (R) / 'data' (Python)."""
        raise NotImplementedError
