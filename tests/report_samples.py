"""Every analysis with several choices, on data that lead to its different sentences: used to check that the English
texts do not change by accident and that no text of a translated report is left in English.

    python tests/report_samples.py out.txt [language]

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from xmetrica import analyses, results                      # noqa: E402
from xmetrica.core import Session                           # noqa: E402
from xmetrica.data import read_data                         # noqa: E402


def data(folder: str) -> str:
    r = np.random.default_rng(5)
    n = 90
    f = r.normal(size=(n, 2))
    d = {"g2": np.where(np.arange(n) % 2 == 0, 1, 2), "g3": np.arange(n) % 3 + 1}
    d["x"] = r.normal(50, 10, n)
    d["y"] = d["x"] * 0.7 + r.normal(0, 6, n)
    d["z"] = r.normal(10, 2, n) + (d["g2"] == 1) * 2.5
    d["w"] = r.exponential(3, n) + d["g3"]
    d["neg"] = -d["x"] + r.normal(0, 3, n)
    d["const"] = np.ones(n)
    d["pass"] = (d["x"] + r.normal(0, 8, n) > 50).astype(int)
    for i in range(1, 9):
        q = f[:, int(i > 4)] * 0.8 + r.normal(0, 0.6, n)
        d[f"q{i}"] = np.digitize(q if i != 8 else -q, [-1.2, -0.4, 0.4, 1.2]) + 1
    t = pd.DataFrame(d)
    t["txt"] = np.where(t["g3"] == 1, "north", "south")
    t["rare"] = np.where(np.arange(n) < 4, 1, 2)
    t["one"] = np.nan
    t.loc[0, "one"] = 7.0
    t["empty"] = np.nan
    t["cross"] = t["x"] * np.where(t["g2"] == 1, 1.0, -0.5) + t["g3"] * 4 + r.normal(0, 5, n)
    t["bent"] = (t["x"] - 45) ** 2 / 10 + (t["x"] - 50) * (t["z"] - 11) + r.normal(0, 4, n)
    t.loc[3:8, "x"] = np.nan
    t.loc[5, "g2"] = np.nan
    path = os.path.join(folder, "samples.csv")
    t.to_csv(path, index=False)
    small = t.iloc[:12][["g2", "g3", "x", "y", "z", "w", "neg", "q1", "q2"]].copy()
    small["w"] = [0.1, 0.1, 0.2, 0.1, 0.3, 0.2, 0.1, 0.2, 0.1, 9, 11, 30]
    small.to_csv(os.path.join(folder, "small.csv"), index=False)
    return path


def specs():
    def s(aid, roles, **o):
        return analyses.get(aid).new_spec(roles, o)
    q = [f"q{i}" for i in range(1, 9)]
    big = [
        s("descriptives", {"variables": ["x", "w", "one", "empty", "g2"]}),
        s("descriptives", {"variables": ["y"]}, percentile_method="linear"),
        s("frequencies", {"variables": ["g3", "txt", "g2", "empty"]}), s("frequencies", {"variables": ["x"]}, sort="count"),
        s("ttest_one", {"variables": ["x", "z", "const"]}, test_value=8.5), s("ttest_one", {"variables": ["y"]}, alternative="less", test_value=50),
        s("ttest_independent", {"outcomes": ["x", "z", "const"], "group": ["g2"]}),
        s("ttest_independent", {"outcomes": ["w", "q1"], "group": ["g3"]}, groups=[1, 3], alternative="greater", ci_level=0.9),
        s("ttest_paired", {"first": ["x", "q1"], "second": ["y", "q2"]}), s("ttest_paired", {"first": ["y"], "second": ["x"]}, alternative="less"),
        s("anova_oneway", {"outcomes": ["x", "w", "z", "const"], "group": ["g3"]}), s("anova_oneway", {"outcomes": ["z"], "group": ["g2"]}),
        s("anova_twoway", {"outcome": ["z"], "factor_a": ["g2"], "factor_b": ["g3"]}),
        s("anova_twoway", {"outcome": ["w"], "factor_a": ["g3"], "factor_b": ["pass"]}),
        s("anova_twoway", {"outcome": ["cross"], "factor_a": ["g3"], "factor_b": ["g2"]}),
        s("anova_rm", {"measures": ["x", "y", "z"]}), s("anova_rm", {"measures": ["q1", "q2", "q3"]}),
        s("mediation", {"outcome": ["y"], "predictor": ["g2"], "mediator": ["x"], "covariates": ["g3"]}, samples=1000),
        s("mediation", {"outcome": ["neg"], "predictor": ["y"], "mediator": ["x"], "covariates": []}, samples=1000),
        s("moderation", {"outcome": ["cross"], "predictor": ["x"], "moderator": ["g2"], "covariates": ["z", "g3"]}),
        s("moderation", {"outcome": ["bent"], "predictor": ["x"], "moderator": ["z"], "covariates": []}),
        s("moderation", {"outcome": ["y"], "predictor": ["x"], "moderator": ["z"], "covariates": []}),
        s("missing_overview", {"variables": ["x", "g2", "one", "empty", "txt"]}), s("missing_overview", {"variables": ["y", "z"]}),
        s("regression_linear", {"outcome": ["bent"], "predictors": ["x"]}), s("regression_linear", {"outcome": ["y"], "predictors": ["q1"]}),
        s("mannwhitney", {"outcomes": ["w", "z", "q1"], "group": ["g2"]}), s("wilcoxon_paired", {"first": ["x", "q1"], "second": ["y", "q2"]}),
        s("wilcoxon_one", {"variables": ["x", "q1"]}, test_value=3), s("kruskal", {"outcomes": ["w", "x", "q1"], "group": ["g3"]}),
        s("friedman", {"measures": ["q1", "q2", "q3"]}), s("friedman", {"measures": ["x", "y", "z"]}),
        s("crosstab", {"rows": ["g2", "rare", "txt"], "columns": ["g3"]}, percentages=["row", "column", "total"], expected=True),
        s("crosstab", {"rows": ["g2"], "columns": ["pass"]}),
        s("correlation", {"variables": ["x", "y", "neg", "z"]}), s("correlation", {"variables": ["q1", "q2", "w"]}, methods=["spearman"]),
        s("correlation", {"variables": ["x", "y", "const"]}, methods=["pearson", "spearman"], missing="listwise", adjust="none"),
        s("regression_linear", {"outcome": ["y"], "predictors": ["x"]}),
        s("regression_linear", {"outcome": ["w"], "predictors": ["x", "g3", "z"]}, blocks=[["x"], ["g3", "z"]], robust=True),
        s("regression_linear", {"outcome": ["y"], "predictors": ["x", "neg"]}),
        s("regression_logistic", {"outcome": ["pass"], "predictors": ["x"]}),
        s("regression_logistic", {"outcome": ["pass"], "predictors": ["x", "g3", "z"]}, blocks=[["x"], ["g3", "z"]]),
        s("reliability", {"items": q}), s("reliability", {"items": q[:4]}), s("reliability", {"items": q[:2]}),
        s("factor", {"items": q}), s("factor", {"items": q}, extraction="ml", rotation="varimax", n_factors=2),
        s("factor", {"items": q[:4]}, n_factors=1), s("factor", {"items": q}, correlation="polychoric", rotation="none"),
    ]
    small = [s("ttest_one", {"variables": ["w", "x"]}), s("ttest_independent", {"outcomes": ["w"], "group": ["g2"]}),
             s("ttest_paired", {"first": ["w"], "second": ["x"]}), s("anova_oneway", {"outcomes": ["w"], "group": ["g3"]}),
             s("mannwhitney", {"outcomes": ["w"], "group": ["g2"]}), s("kruskal", {"outcomes": ["w"], "group": ["g3"]}),
             s("descriptives", {"variables": ["w"]}), s("correlation", {"variables": ["w", "x"]}),
             s("crosstab", {"rows": ["g2"], "columns": ["g3"]}), s("regression_linear", {"outcome": ["w"], "predictors": ["x"]}),
             s("anova_twoway", {"outcome": ["w"], "factor_a": ["g2"], "factor_b": ["g3"]}), s("anova_rm", {"measures": ["w", "x", "y"]}),
             s("mediation", {"outcome": ["w"], "predictor": ["x"], "mediator": ["y"], "covariates": []}, samples=1000),
             s("moderation", {"outcome": ["w"], "predictor": ["x"], "moderator": ["y"], "covariates": []}),
             s("wilcoxon_paired", {"first": ["w"], "second": ["x"]}), s("wilcoxon_one", {"variables": ["w"]})]
    return [("samples.csv", x) for x in big] + [("small.csv", x) for x in small]


def sessions(folder: str, engine: str = "python", verify: bool = False) -> list[Session]:
    data(folder)
    out = []
    for file in ("samples.csv", "small.csv"):
        s = Session(engine=engine, verify=verify)
        s.set_data(read_data(os.path.join(folder, file)))
        for f, spec in specs():
            if f == file:
                item = s.add(spec)
                try:
                    s.run_item(item)
                except Exception as e:                          # an error is a text too
                    item.error = f"{type(e).__name__}: {e}"
        out.append(s)
    return out


def everything(sess: list[Session]) -> str:
    """All the texts of all results: checks, tables, sentences, charts, reports."""
    out = []
    for s in sess:
        for item in s.plan:
            out.append(f"##### {item.spec['analysis']} {item.spec['roles']} {item.spec['options']}")
            try:
                out += [f"[{c.status}] {c.title}: {c.text}" for c in s.check_assumptions(item.spec)]
            except Exception as e:
                out.append(f"checks: {type(e).__name__}: {e}")
            if not item.result:
                out.append(f"error: {item.error}")
                continue
            r = dict(item.result)
            r["engine"] = {**r["engine"], "label": "ENGINE"}
            out.append(results.render_text(r))
            out += [f"chart {c.id}: {c.title}\n{c.svg}" for c in s.charts(item)]
        out.append(s.data_text())
        out.append(s.methods_text())
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    import tempfile
    if len(sys.argv) > 2:
        from xmetrica import i18n
        i18n.set_report_language(sys.argv[2])
    with tempfile.TemporaryDirectory() as tmp, open(sys.argv[1], "w", encoding="utf-8") as fh:
        fh.write(everything(sessions(tmp)))
