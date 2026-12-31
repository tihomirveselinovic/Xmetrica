"""Overview of the missing values: how many, in which variables, in how many cases and in which combinations.

Copyright (C) 2026 Tihomir Veselinovi\u0107 - GPL-3.0-or-later
"""
from __future__ import annotations

import pandas as pd

from ..i18n import rnt, rt, tr
from ..results import new_result, table
from . import words
from .base import AnalysisDef, Meta, Role
from .ttests import _list, _rvec

MAX_VARIABLES = 200


class MissingOverview(AnalysisDef):
    LEVEL_FREE = ("variables",)

    def __init__(self):
        super().__init__(
            id="missing_overview", title="Overview of missing values", question="describe", version=1, since="1.4",
            roles=[Role("variables", "Variables", ("scale", "ordinal", "nominal"), 1, None, "Variables that are looked at together")],
            defaults={}, tolerances={},
            meta=Meta(
                purpose="Shows how many values are missing, in which variables and in how many cases, and which variables are "
                        "missing together.",
                assumptions=["None; nothing is tested and no value is filled in."],
                statistics=["missing values of every variable (n, %)", "cases by the number of missing values",
                            "patterns: which variables are missing together (the 15 most frequent)",
                            "cases with all values, which is what most analyses use"],
                missing="Empty cells and the missing codes set on the Variables page both count as missing.",
                interpretation=["The numbers do not tell why the values are missing. That must be judged from how the data were "
                                "collected."],
                validation=["counts checked by hand on invented data", "R = Python", "scripts reproduce the numbers"],
                references=["Little, R. J. A., & Rubin, D. B. (2019). Statistical analysis with missing data (3rd ed.)."]))

    def validate(self, spec, ds):
        errors = super().validate(spec, ds)
        names = spec.get("roles", {}).get("variables", [])
        if len(set(names)) != len(names):
            errors.append(tr("Each variable can be used once."))
        if len(names) > MAX_VARIABLES:
            errors.append(tr("Choose at most {n} variables.", n=MAX_VARIABLES))
        return errors

    def frame(self, spec, ds):
        """1 where there is a value: texts need not be sent to the engine."""
        return pd.DataFrame({n: ds.column(n).notna().astype(float).where(lambda s: s > 0) for n in spec["roles"]["variables"]})

    def build_result(self, raw, spec, ds, engine):
        label = {v["name"]: ds.variable(v["name"]).label or v["name"] if v["name"] in ds else v["name"] for v in raw["variables"]}
        n, k = raw["n"], raw["k"]
        pc = lambda x, of=n: 100 * x / of if of else 0.0  # noqa: E731
        res = new_result(self.id, rt(self.title), engine, raw)
        rows = sorted(raw["variables"], key=lambda v: -v["missing"])
        res["tables"].append(table("variables", rt("Missing values by variable"),
                                   [("variable", rt("Variable"), "text"), ("valid", rt("Valid"), "int"), ("missing", rt("Missing"), "int"),
                                    ("percent", rt("Missing %"), "f1")],
                                   [{"variable": label[v["name"]], "valid": n - v["missing"], "missing": v["missing"],
                                     "percent": 100 * v["share"]} for v in rows],
                                   [rt("{n} cases, {k} variables.", n=n, k=k)]))
        res["tables"].append(table("cases", rt("Missing values by case"),
                                   [("missing", rt("Missing values"), "int"), ("n", rt("Cases"), "int"), ("percent", "%", "f1")],
                                   [{**c, "percent": pc(c["n"])} for c in raw["cases"]]))
        if raw["cells_missing"]:
            names = [label[v["name"]] for v in raw["variables"]]
            rows = [{"what": _list([names[i] for i, x in enumerate(p["pattern"]) if x == "1"]) if "1" in p["pattern"] else
                     rt("nothing missing"), "n": p["n"], "percent": pc(p["n"])} for p in raw["patterns"]]
            more = raw["n_patterns"] - len(raw["patterns"])
            res["tables"].append(table("patterns", rt("What is missing together"),
                                       [("what", rt("Missing"), "text"), ("n", rt("Cases"), "int"), ("percent", "%", "f1")], rows,
                                       [rnt("{n} less frequent combination is not shown.", "{n} less frequent combinations are not "
                                            "shown.", more)] if more > 0 else []))
        say = res["interpretation"]
        if not raw["cells_missing"]:
            say.append(rt("No values are missing."))
        else:
            say.append(rt("{missing} of {all} values are missing ({percent}%). {complete} of {n} cases ({share}%) have all values.",
                          missing=raw["cells_missing"], all=n * k, percent=words.f1(pc(raw["cells_missing"], n * k)),
                          complete=raw["complete"], n=n, share=words.f1(pc(raw["complete"]))))
            top = max(raw["variables"], key=lambda v: v["missing"])
            say.append(rt("Most are missing in {variable} ({n}, {percent}%).", variable=label[top["name"]], n=top["missing"],
                          percent=words.f1(100 * top["share"])))
            if raw["empty"]:
                say.append(rnt("{n} case has no values at all.", "{n} cases have no values at all.", raw["empty"]))
            if k > 1:
                say.append(rt("An analysis that uses all these variables together would leave out {n} cases.",
                              n=n - raw["complete"]))
            say.append(rt("The numbers do not tell why the values are missing; judge that from how the data were collected."))
        res["methods"] = rt("Missing values were examined by variable, by case and by the combinations in which they occur.")
        return res

    def script_body(self, language, spec):
        names = spec["roles"]["variables"]
        if language == "r":
            return f"""M <- is.na(data[, {_rvec(names)}, drop = FALSE])
results <- data.frame(variable = colnames(M), missing = colSums(M), percent = 100 * colMeans(M))
print(results, row.names = FALSE)
print(table(missing_values = rowSums(M)))
print(sort(table(pattern = apply(M, 1, function(r) paste(as.integer(r), collapse = ""))), decreasing = TRUE))
"""
        return f"""M = data[{names!r}].isna()
results = pd.DataFrame({{"variable": M.columns, "missing": M.sum().values, "percent": 100 * M.mean().values}})
print(results.to_string(index=False))
print(M.sum(axis=1).value_counts().sort_index())
print(M.astype(int).astype(str).agg("".join, axis=1).value_counts())
"""
