"""What every analysis declares: roles (which variables go where), options, checks, result layout.

The engines only compute raw numbers; everything the user sees is built here, the same way
for every engine.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..data import Dataset

# The questions of the guided mode (step 3). Analyses register under one of them.
QUESTIONS = {
    "describe": ("Describe data", "Averages, spread and shape of variables"),
    "compare": ("Compare groups", "Do groups differ on an outcome?"),
    "relate": ("Relationship", "Do two variables go together?"),
    "predict": ("Predict an outcome", "Which variables explain an outcome?"),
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


class SpecError(Exception):
    pass


@dataclass
class AnalysisDef:
    id: str = ""
    title: str = ""
    question: str = "describe"
    version: int = 1
    roles: list[Role] = field(default_factory=list)
    defaults: dict = field(default_factory=dict)
    since: str = "0.1"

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
            errors.append(f"Specification is for '{spec.get('analysis')}', not '{self.id}'.")
        roles = spec.get("roles", {})
        for r in self.roles:
            names = roles.get(r.name, [])
            if len(names) < r.min_count:
                errors.append(f"{r.title}: choose at least {r.min_count} variable(s).")
            if r.max_count is not None and len(names) > r.max_count:
                errors.append(f"{r.title}: at most {r.max_count} variable(s).")
            for n in names:
                if n not in ds:
                    errors.append(f"{r.title}: variable '{n}' is not in the data.")
                elif ds.variable(n).type != "numeric" and "scale" in r.measures and len(r.measures) == 1:
                    errors.append(f"{r.title}: '{n}' is not numeric.")
        unknown = set(roles) - {r.name for r in self.roles}
        if unknown:
            errors.append(f"Unknown role(s): {', '.join(sorted(unknown))}.")
        return errors

    def check_spec(self, spec: dict, ds: Dataset) -> None:
        errors = self.validate(spec, ds)
        if errors:
            raise SpecError("\n".join(errors))

    # ---- to be provided by each analysis
    def assumptions(self, spec: dict, ds: Dataset) -> list[Check]:
        return []

    def build_result(self, raw: dict, spec: dict, ds: Dataset, engine: dict) -> dict:
        raise NotImplementedError

    def script_body(self, language: str, spec: dict) -> str:
        """Code that computes the analysis from a data frame 'data' (R) / 'data' (Python)."""
        raise NotImplementedError
