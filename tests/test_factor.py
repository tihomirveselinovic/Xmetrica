"""Tests for exploratory factor analysis: published software, other algorithms, R = Python, scores, the window.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import tempfile

import numpy as np
import pandas as pd
from scipy import stats

from test_core import HAVE_R, _script_numbers  # noqa: E402
from xmetrica import analyses, charts, engines, results  # noqa: E402
from xmetrica import transform as T  # noqa: E402
from xmetrica.core import Session  # noqa: E402
from xmetrica.data import Dataset  # noqa: E402
from xmetrica.engines import factor as F  # noqa: E402
from xmetrica.validation import ATTITUDE  # noqa: E402
from xmetrica.verify import compare  # noqa: E402

ENGINES = ["python"] + (["r"] if HAVE_R else [])
FA = analyses.get("factor")
# R 4.3.3: stats::factanal (factr = 1) + varimax(eps = 1e-15); psych::fa(fm = "pa", min.err = 1e-13) +
# GPArotation::oblimin(normalize = TRUE); psych::KMO and cortest.bartlett. Order of the items: ATTITUDE
ML_VARIMAX = [[0.88202714699, 0.1109071559], [0.91403341507, 0.1794642021], [0.50505318446, 0.3223446531],
              [0.58682012738, 0.5091745308], [0.61305761019, 0.5535528450], [0.15207341678, 0.2828733796],
              [0.05307283393, 0.9800853715]]
PAF_OBLIMIN = [[0.93896686667, -0.14491922641], [0.97803038197, -0.09032874383], [0.47524727600, 0.19595390471],
               [0.55358040859, 0.34539713638], [0.53311196506, 0.45160556328], [0.08843246344, 0.28039710618],
               [-0.13588186449, 1.00588641620]]


def _items(n=300, answers=5, seed=4, missing=0.0):
    """Six answers to two factors; the third item of each factor is worded negatively."""
    rng = np.random.default_rng(seed)
    f = rng.multivariate_normal([0, 0], [[1, 0.3], [0.3, 1]], n)
    out = {}
    for i in range(8):
        x = f[:, i // 4] * (0.8 - 0.05 * (i % 4)) + rng.normal(size=n) * 0.6
        x = -x if i % 4 == 2 else x
        cuts = np.quantile(x, np.linspace(0, 1, answers + 1)[1:-1]) + rng.normal(size=answers - 1) * 0.1
        out[f"q{i + 1}"] = 1.0 + np.searchsorted(np.sort(cuts), x)
    d = pd.DataFrame(out)
    if missing:
        d = d.mask(rng.random(d.shape) < missing)
    return d


def _run(engine, d, **options):
    return engines.get_engine(engine).run("factor", d, options, {"items": list(d.columns)})


def _loadings(raw):
    return np.array([i["loadings"] for i in raw["items"]], float)


def _session(df, engine="python"):
    s = Session(engine=engine)
    s.dataset = Dataset(df, source={})
    for v in s.dataset.variables:
        v.measure = "ordinal"
    return s


def test_other_software():
    d = pd.DataFrame(ATTITUDE, dtype=float)
    for e in ENGINES:
        r = _run(e, d, n_factors=2, extraction="ml", rotation="varimax")
        assert np.abs(_loadings(r) - ML_VARIMAX).max() < 1e-7, e
        assert abs(r["chi2"] - 5.47420119401) < 1e-9 and abs(r["p"] - 0.705896579863) < 1e-10
        assert abs(r["kmo"] - 0.763275432159) < 1e-11 and abs(r["bartlett_chi2"] - 98.7527786622) < 1e-9
        r = _run(e, d, n_factors=2)
        assert np.abs(_loadings(r) - PAF_OBLIMIN).max() < 1e-7, e
        assert abs(r["phi"][0][1] - 0.4511338484) < 1e-7 and abs(r["items"][0]["h2"] - 0.7798848668) < 1e-8


def test_extraction_by_other_ways():
    """Principal axis: plain iteration of the communalities. Maximum likelihood: SciPy's optimiser."""
    from scipy.optimize import minimize
    R = _items().corr().to_numpy()
    k = len(R)
    for q in (1, 2):
        status, L, _f = F.extract(R, q, "paf")
        h2 = 1 - 1 / np.diag(np.linalg.inv(R))
        for _ in range(5000):
            A = R.copy()
            np.fill_diagonal(A, h2)
            w, V = np.linalg.eigh(A)
            h2 = (V[:, -q:] ** 2) @ w[-q:]
        assert status == "ok" and np.abs((L ** 2).sum(1) - h2).max() < 1e-10, q
        status, L, f = F.extract(R, q, "ml")

        def misfit(p):
            L, u = p[:k * q].reshape(k, q), np.exp(p[k * q:])
            S = L @ L.T + np.diag(u)
            return np.linalg.slogdet(S)[1] + np.trace(np.linalg.solve(S, R)) - np.linalg.slogdet(R)[1] - k
        start = np.r_[(L + 0.05).ravel(), np.log(1 - (L ** 2).sum(1)) + 0.1]
        m = minimize(misfit, start, method="BFGS", options={"gtol": 1e-8})
        assert status == "ok" and abs(m.fun - f) < 1e-9 and misfit(np.r_[L.ravel(), np.log(1 - (L ** 2).sum(1))]) < m.fun + 1e-10


def test_polychoric():
    """Against direct maximisation with SciPy's bivariate normal, and the known value of a simple table."""
    from scipy.optimize import minimize_scalar
    d = _items(n=250, answers=4).to_numpy()
    r = F.polychoric_pair(d[:, 0], d[:, 1])
    t = pd.crosstab(d[:, 0], d[:, 1]).to_numpy()
    a = np.r_[-10, stats.norm.ppf(np.cumsum(t.sum(1))[:-1] / t.sum()), 10]
    b = np.r_[-10, stats.norm.ppf(np.cumsum(t.sum(0))[:-1] / t.sum()), 10]
    grid = np.dstack(np.meshgrid(a, b, indexing="ij"))

    def misfit(r):
        c = stats.multivariate_normal([0, 0], [[1, r], [r, 1]]).cdf(grid)
        return -np.sum(t * np.log(np.diff(np.diff(c, axis=0), axis=1)))
    best = minimize_scalar(misfit, bounds=(-0.99, 0.99), method="bounded", options={"xatol": 1e-10}).x
    assert abs(r - best) < 1e-6
    # both cut at the median: P(+,+) = 1/4 + arcsin(r) / (2 pi)
    x, y = np.repeat([0, 0, 1, 1], [30, 20, 20, 30]), np.repeat([0, 1, 0, 1], [30, 20, 20, 30])
    assert abs(F.polychoric_pair(x, y) - np.sin(2 * np.pi * (0.30 - 0.25))) < 1e-12
    assert F.polychoric_pair(x, x) is None
    for r in (-0.95, 0.2, 0.99):
        want = stats.multivariate_normal([0, 0], [[1, r], [r, 1]]).cdf([0.4, -0.7])
        assert abs(F._bvn_cdf(np.array([0.4]), np.array([-0.7]), r)[0] - want) < 1e-8


def test_parallel_analysis():
    """The random numbers of L'Ecuyer's article, and the same limits as simulated raw data."""
    assert np.allclose(F.uniforms(3, 12345), [0.1270111, 0.3185276, 0.3091860], atol=1e-7)
    n, k = 120, 8
    mean, high = F.parallel(n, k)
    rng = np.random.default_rng(3)
    raw = np.array([np.linalg.eigvalsh(np.corrcoef(rng.normal(size=(n, k)), rowvar=False))[::-1] for _ in range(4000)])
    assert np.abs(mean - raw.mean(0)).max() < 0.012 and np.abs(high - np.quantile(raw, 0.95, axis=0)).max() < 0.035
    assert abs(mean.sum() - k) < 1e-10


def test_rotation():
    """Rotation keeps the communalities; oblimin finds the best of its starts and a simple structure is kept."""
    simple = np.zeros((9, 3))
    for i in range(9):
        simple[i, i // 3] = 0.5 + 0.05 * i
    phi = np.array([[1, 0.3, 0.2], [0.3, 1, 0.4], [0.2, 0.4, 1]])
    C = simple @ phi @ simple.T
    w, V = np.linalg.eigh(C)
    L = V[:, -3:] * np.sqrt(w[-3:])
    P, ph = F.tidy(*F.rotate(L, "oblimin"), False)
    order = [int(np.argmax(np.abs(P[3 * j]))) for j in range(3)]
    assert np.abs(P[:, order] - simple).max() < 1e-7 and np.abs(ph[np.ix_(order, order)] - phi).max() < 1e-7
    P, ph = F.rotate(L, "varimax")
    assert ph is None and np.allclose(P @ P.T, C)


def test_engines_agree():
    if not HAVE_R:
        return
    d = _items(missing=0.02)
    for options in ({}, {"extraction": "ml", "rotation": "varimax"}, {"correlation": "polychoric", "n_factors": 3},
                    {"extraction": "ml", "n_factors": 1, "correlation": "polychoric"}, {"rotation": "none", "n_factors": 2},
                    {"extraction": "ml", "n_factors": 4}):
        a, b = _run("python", d, **options), _run("r", d, **options)
        worst, diffs = compare(a, b, "", FA.tolerances)
        assert not diffs, (options, diffs[:3])
        assert a["status"] in ("ok", "heywood", "failed")
    b["items"][0]["msa"] *= 1 + 1e-6
    assert compare(a, b, "", FA.tolerances)[1]


def test_result_text():
    s = _session(_items(missing=0.02))
    item = s.add_and_run(FA.new_spec({"items": [f"q{i}" for i in range(1, 9)]}))
    res = item.result
    raw = res["raw"]
    assert raw["suggested"] == raw["n_factors"] == 2 and raw["n"] + raw["n_missing"] == 300
    text = results.render_text(res)
    assert "Parallel analysis suggests 2 factors" in text and "The two factors correlate" in text
    tab = next(t for t in res["tables"] if t["id"] == "loadings")
    assert len(tab["rows"]) == 8 and any(r["f0"] is None for r in tab["rows"])
    assert {r["item"] for r in tab["rows"][:4]} in ({"q1", "q2", "q3", "q4"}, {"q5", "q6", "q7", "q8"})
    c = charts.charts_for(res, item.spec, s.dataset)
    assert [x.id for x in c] == ["scree"] and "polyline" in c[0].svg
    # another number of factors, unrotated, everything shown
    item = s.add_and_run(FA.new_spec({"items": [f"q{i}" for i in range(1, 9)]},
                                     {"n_factors": 1, "cutoff": 0, "extraction": "ml"}))
    text = results.render_text(item.result)
    assert "The chosen 1 factor explains" in text and "parallel analysis suggests 2" in text and "RMSEA" in text
    assert item.result["raw"]["phi"] is None and "Correlations of the factors" not in text
    # nothing in common
    rng = np.random.default_rng(1)
    s = _session(pd.DataFrame(rng.normal(size=(200, 6)).round(1), columns=list("abcdef")))
    item = s.add_and_run(FA.new_spec({"items": list("abcdef")}))
    if item.result["raw"]["suggested"] == 0:
        assert "finds no factor" in results.render_text(item.result)


def test_no_proper_solution():
    """Asked for too many factors: said plainly, no loadings; suggested automatically: one factor fewer."""
    d = pd.DataFrame(ATTITUDE, dtype=float)
    found = False
    for q in (1, 2, 3):
        s = _session(d)
        item = s.add_and_run(FA.new_spec({"items": list(d.columns)}, {"n_factors": q, "extraction": "ml"}))
        if item.result["raw"]["status"] != "ok":
            found = True
            assert item.result["warnings"] and not any(t["id"] == "loadings" for t in item.result["tables"])
            assert "Choose fewer factors" in results.render_text(item.result)
            checks = s.check_assumptions(item.spec)
            assert any(c.title == "Solution" and c.status == "warn" for c in checks)
            assert item.result["methods"] == ""
    assert found


def test_what_cannot_run_is_explained():
    d = _items()
    d["same"], d["copy"], d["fine"], d["word"] = 3.0, d["q1"], np.arange(300.0), "x"
    s = _session(d)

    def why(items, **o):
        spec = FA.new_spec({"items": items}, o)
        found = "; ".join(FA.validate(spec, s.dataset))
        if found:
            return found
        try:
            s.run_spec(spec)
        except engines.EngineError as e:
            return str(e)
        return ""
    q = [f"q{i}" for i in range(1, 9)]
    for text, items, o in (("at least 3", q[:2], {}), ("same answer", q[:3] + ["same"], {}), ("copy", q[:4] + ["copy"], {}),
                           ("at most 4 factors", q, {"n_factors": 5}), ("whole number", q, {"n_factors": 1.5}),
                           ("whole number", q, {"n_factors": 0}), ("Pearson", q + ["fine"], {"correlation": "polychoric"}),
                           ("Pearson", q[:3] + ["copy"], {"correlation": "polychoric"}), ("is text", q[:3] + ["word"], {}),
                           ("Unknown rotation", q, {"rotation": "promax"}), ("cut-off", q, {"cutoff": 1})):
        assert text in why(items, **o), (text, why(items, **o))
    s = _session(_items(n=7))
    assert "more cases than items" in why(q)


def test_scripts_reproduce_results():
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "q.csv")
        _items(missing=0.02).to_csv(p, index=False)
        s = Session(engine="python", verify=HAVE_R)
        s.open_data(p)
        need_r = HAVE_R and _have_r_packages("GPArotation", "polycor")
        for o in ({}, {"extraction": "ml", "rotation": "varimax", "n_factors": 2}, {"correlation": "polychoric"}):
            item = s.add_and_run(FA.new_spec({"items": [f"q{i}" for i in range(1, 9)]}, o))
            want = _loadings(item.result["raw"])
            for language in Session.script_languages(item):
                if language == "r" and not need_r and o.get("rotation") != "varimax":
                    continue
                rows = _script_numbers(language, s, item)
                got = np.array([[r[f"factor{j + 1}"] for j in range(want.shape[1])] for r in rows])
                assert np.abs(got - want).max() < (1e-3 if o.get("correlation") else 1e-6), (language, o)


def _have_r_packages(*names):
    import subprocess
    code = f"cat(all(sapply(c({', '.join(repr(n) for n in names)}), requireNamespace, quietly = TRUE)))"
    out = subprocess.run([engines.get_engine("r").rscript(), "-e", code], capture_output=True, text=True)
    return "TRUE" in out.stdout


def _score_step(raw):
    return {"type": "scores", "targets": ["f1", "f2"], "items": [i["name"] for i in raw["items"]],
            "means": [i["mean"] for i in raw["items"]], "sds": [i["sd"] for i in raw["items"]],
            "weights": [[i["weights"][j] for i in raw["items"]] for j in range(2)], "labels": ["One", "Two"]}


def test_factor_scores():
    d = _items(missing=0.02)
    raw = _run("python", d)
    ds = Dataset(d, source={})
    step = _score_step(raw)
    new = T.apply_step(step, ds)
    full = d.dropna()
    z = (full - full.mean()) / full.std()
    S = np.array([i["structure"] for i in raw["items"]])
    want = z.to_numpy() @ np.linalg.solve(full.corr().to_numpy(), S)
    got = new.frame.loc[full.index, ["f1", "f2"]].to_numpy()
    assert np.abs(got - want).max() < 1e-10 and new.frame["f1"].notna().sum() == len(full)
    assert abs(got[:, 0].mean()) < 1e-10 and np.allclose(got.var(0, ddof=1), raw["score_r2"])
    assert new.variable("f2").label == "Two" and T.made_by(step) == ["f1", "f2"] and "8 items" in T.describe(step)
    for bad, text in (({"targets": ["f1", "f1"]}, "own name"), ({"targets": ["q1", "f2"]}, "already exists"),
                      ({"targets": ["1f", "f2"]}, "not a valid"), ({"sds": [0.0] * 8}, "do not fit"),
                      ({"weights": [[1.0]]}, "do not fit"), ({"items": ["no"] * 8}, "no variable")):
        try:
            T.apply_step({**step, **bad}, ds)
        except T.TransformError as e:
            assert text in str(e), (bad, e)
        else:
            raise AssertionError(bad)
    # scripts repeat the step
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "q.csv")
        d.to_csv(p, index=False)
        s = Session(engine="python", verify=HAVE_R)
        s.open_data(p)
        s.add_step(step)
        item = s.add_and_run(analyses.get("descriptives").new_spec({"variables": ["f1", "f2"]}))
        for language in Session.script_languages(item):
            for r, v in zip(_script_numbers(language, s, item), item.result["raw"]["variables"]):
                assert r["n"] == v["n"] and abs(r["sd"] - v["sd"]) < 1e-9, language
        project = os.path.join(tmp, "p.xmetrica")
        s.save(project)
        assert np.allclose(Session.load(project).dataset.frame["f1"], s.dataset.frame["f1"], equal_nan=True)


def test_window():
    """Guided path, saving the scores and going on to the reliability of a factor."""
    import time

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QLineEdit
    from xmetrica.gui import make_app
    from xmetrica.gui.main_window import MainWindow
    app = make_app()
    w = MainWindow()
    engine, recent = w.settings.value("engine"), w.settings.value("recent")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "q.csv")
            _items(missing=0.02).to_csv(p, index=False)
            w.set_engine("python")
            w.open_data(p)
            w.go(2)
            w.q_cards["scale"].click()
            panel = w.scale_panel
            panel.choose(["q1", "q2", "q3", "q4"])
            assert w.current_spec()["analysis"] == "reliability"
            panel.kind_buttons["factor"].setChecked(True)
            assert w.current_spec()["analysis"] == "factor" and panel.n_factors.maximum() == 1
            panel.choose([f"q{i}" for i in range(1, 9)])
            assert panel.n_factors.maximum() == 4 and w.current_spec()["options"]["n_factors"] is None
            assert "factor analysis" in w.suggest_title.text()
            w.run_spec(w.current_spec())
            t0 = time.time()
            while not (w.session.plan and w.session.plan[-1].result and w.run_button.isEnabled()) and time.time() - t0 < 60:
                app.processEvents()
            app.processEvents()
            assert not w.factor_scores_button.isHidden() and len(w.factor_menu.actions()) == 2
            seen = []

            def names():
                d = app.activeModalWidget()
                d.names[0].setText("q1")
                seen.append(d.preview.text())
                d.names[0].setText("work")
                seen.append([f.text() for f in d.findChildren(QLineEdit)])
                d._ok()
            QTimer.singleShot(100, names)
            w.save_factor_scores()
            assert "already exists" in seen[0] and seen[1] == ["work", "factor2"], seen
            assert w.session.dataset.numeric_column("work").notna().any() and len(w.session.steps) == 1

            def ticked():
                d = app.activeModalWidget()
                seen.append((d.panel.spec()["roles"]["items"], d.windowTitle()))
                d.reject()
            QTimer.singleShot(100, ticked)
            w.factor_menu.actions()[0].trigger()
            assert len(seen[2][0]) == 4 and seen[2][1] == "Scale reliability"
            # change the name in the list of transformations
            QTimer.singleShot(100, lambda: (app.activeModalWidget().names[0].setText("life"), app.activeModalWidget()._ok()))
            w.steps_list.setCurrentRow(0)
            w.edit_step()
            assert "life" in w.session.dataset and "work" not in w.session.dataset
    finally:
        w.settings.setValue("engine", engine) if engine is not None else w.settings.remove("engine")
        w.settings.setValue("recent", recent) if recent is not None else w.settings.remove("recent")
        w.modified = False
        w.close()
        w.deleteLater()
