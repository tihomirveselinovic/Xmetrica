"""Tests for scale reliability: Cronbach's alpha, McDonald's omega, item statistics.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import sys
from fractions import Fraction

import numpy as np
import pandas as pd

from test_core import HAVE_R, _close, _script_numbers  # noqa: E402
from xmetrica import analyses, results  # noqa: E402
from xmetrica.core import Session  # noqa: E402
from xmetrica.data import Dataset  # noqa: E402
from xmetrica.validation import ATTITUDE  # noqa: E402
from xmetrica.verify import compare  # noqa: E402

ENGINES = ["python"] + (["r"] if HAVE_R else [])
REL = analyses.get("reliability")


def _session(df, engine="python"):
    s = Session(engine=engine)
    s.dataset = Dataset(df, source={})
    for v in s.dataset.variables:
        v.measure = "ordinal"
    return s


def _likert(n=200, k=5, seed=5, reverse=(), missing=0.0):
    rng = np.random.default_rng(seed)
    f = rng.normal(size=n)
    d = {}
    for i in range(k):
        x = np.clip(np.round(3 + (0.5 + 0.12 * i) * f + rng.normal(size=n) * 0.8), 1, 5)
        d[f"q{i + 1}"] = 6 - x if i in reverse else x
    df = pd.DataFrame(d)
    return df.mask(rng.random(df.shape) < missing) if missing else df


def test_psych_and_lavaan_values():
    r_drop = [0.6712620572, 0.7421097102, 0.5607111115, 0.7144454981, 0.7862755938, 0.2650343392, 0.4608105495]
    loading = [0.852477, 0.902241, 0.592706, 0.730697, 0.764994, 0.246093, 0.377845]
    for e in ENGINES:
        r = _session(pd.DataFrame(ATTITUDE, dtype=float), e).add_and_run(REL.new_spec({"items": list(ATTITUDE)})).result["raw"]
        for key, want, tol in (("alpha", 0.8431427696, 1e-9), ("alpha_std", 0.839083803, 1e-9),
                               ("alpha_ci_low", 0.739375686, 1e-8), ("alpha_ci_high", 0.915773072, 1e-8),
                               ("omega", 0.856326779, 1e-7)):
            _close(r[key], want, tol, f"{e} {key}")
        for i, a, b in zip(r["items"], r_drop, loading):
            _close(i["r_drop"], a, 1e-9, f"{e} {i['name']}")
            _close(i["loading"], b, 2e-6, f"{e} {i['name']} loading")


def test_alpha_exact():
    df = _likert(40, 4)
    cols = [[Fraction(int(v)) for v in df[c]] for c in df]
    n = len(df)

    def var(x):
        m = sum(x) / n
        return sum((v - m) ** 2 for v in x) / (n - 1)

    def alpha(cs):
        k = len(cs)
        return Fraction(k, k - 1) * (1 - sum(var(c) for c in cs) / var([sum(r) for r in zip(*cs)]))
    for e in ENGINES:
        r = _session(df, e).add_and_run(REL.new_spec({"items": list(df)})).result["raw"]
        _close(r["alpha"], float(alpha(cols)), 1e-14, f"{e} alpha")
        for j, i in enumerate(r["items"]):
            _close(i["alpha_drop"], float(alpha(cols[:j] + cols[j + 1:])), 1e-13, f"{e} alpha without {i['name']}")


def test_engines_agree_and_status():
    rng = np.random.default_rng(1)
    f = rng.normal(size=40)
    cases = {
        "missing": (_likert(missing=0.05), "ok"), "reversed": (_likert(reverse=(0, 3)), "ok"),
        "many": (_likert(150, 25), "ok"), "two": (_likert(k=2), "two_items"),
        "heywood": (pd.DataFrame({"x": f, "y": f + rng.normal(size=40) * 0.05, "z": rng.normal(size=40) + 0.1 * f,
                                  "w": rng.normal(size=40)}), "heywood"),
        "copies": (_likert(k=3).assign(q4=lambda d: d.q3), "failed")}
    for name, (df, status) in cases.items():
        raws = []
        for e in ENGINES:
            s = _session(df, e)
            spec = REL.new_spec({"items": list(df)}, {"ci_level": 0.9})
            assert s.check_assumptions(spec)
            item = s.add_and_run(spec)
            raws.append(item.result["raw"])
            assert item.result["raw"]["omega_status"] == status, (name, e, item.result["raw"]["omega_status"])
            text = results.render_text(item.result)
            assert "nan" not in text.lower().split() and "omega" in text.lower() and "90% CI" in text
        if len(raws) == 2:
            _w, diffs = compare(raws[0], raws[1], tolerances=REL.tolerances)
            assert not diffs, (name, diffs[:4])


def test_spearman_brown_and_reversed_items():
    df = _likert(k=2)
    r = _session(df).add_and_run(REL.new_spec({"items": ["q1", "q2"]})).result
    c = df.corr().iloc[0, 1]
    _close(r["raw"]["spearman_brown"], 2 * c / (1 + c), 1e-14, "Spearman-Brown")
    assert "Spearman-Brown" in r["interpretation"][0] and "omega" not in r["methods"]
    s = _session(_likert(reverse=(1,)))
    spec = REL.new_spec({"items": list(s.dataset.names)})
    d = [c for c in s.check_assumptions(spec) if c.title == "Direction of the items"][0]
    assert d.status == "warn" and "q2" in d.text
    before = s.add_and_run(spec).result
    assert any("q2" in w for w in before["warnings"])
    # reversing the item removes the warning and raises alpha
    s.dataset.frame["q2"] = 6 - s.dataset.frame["q2"]
    s2 = _session(s.dataset.frame.copy())
    after = s2.add_and_run(spec).result
    assert not after["warnings"] and after["raw"]["alpha"] > before["raw"]["alpha"] + 0.1


def test_what_cannot_run_is_explained():
    s = _session(_likert().assign(same=3.0))
    for items, words in ((["q1"], "at least 2"), (["q1", "same"], "same answer"), (["q1", "q1"], "once")):
        try:
            REL.check_spec(REL.new_spec({"items": items}), s.dataset)
        except analyses.SpecError as e:
            assert words in str(e), e
        else:
            raise AssertionError(items)


def test_scripts_reproduce_results():
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "q.csv")
        _likert(missing=0.03).to_csv(p, index=False)
        s = Session(engine="python", verify=HAVE_R)
        s.open_data(p)
        for items in (["q1", "q2", "q3", "q4", "q5"], ["q1", "q2"]):
            item = s.add_and_run(REL.new_spec({"items": items}))
            raw = item.result["raw"]
            for language in Session.script_languages(item):
                row = _script_numbers(language, s, item)[0]
                for k in ("alpha", "alpha_ci_low", "alpha_ci_high", "alpha_std") + (("spearman_brown",) if len(items) == 2 else ()):
                    _close(raw[k], row[k], 1e-9, f"{language} {k}")
                if len(items) > 2:
                    _close(raw["omega"], row["omega"], 1e-6, f"{language} omega")


def test_window():
    """The guided card, the suggestion of items after the level of a variable was changed, and the score button."""
    if not os.environ.get("DISPLAY") and sys.platform.startswith("linux"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import tempfile
    import time
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QDialog
    from xmetrica.gui import make_app
    from xmetrica.gui.main_window import MainWindow
    from xmetrica.gui.transform_dialogs import DIALOGS
    make_app()
    w = MainWindow()
    seen = {}

    def fake(dlg):
        seen["items"] = dlg.step()["items"]
        return QDialog.Rejected
    old = DIALOGS["scale"].exec
    old_dir = w.settings.value("last_dir")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "q.csv")
            _likert().to_csv(p, index=False)
            w.show()
            w.open_data(p)
            w.go(2)
            w.q_cards["scale"].click()
            lw = w.scale_panel.items
            assert lw.count() == 5 and w.current_spec() is None
            for i in range(3):
                lw.item(i).setCheckState(Qt.Checked)
            assert w.current_spec()["roles"]["items"] == ["q1", "q2", "q3"]
            w.run_spec(w.current_spec())
            t0 = time.time()
            while time.time() - t0 < 60 and not (w.session.plan and w.session.plan[-1].result and w.run_button.isEnabled()):
                QApplication.processEvents()
                time.sleep(0.02)
            assert not w.score_button.isHidden()
            DIALOGS["scale"].exec = fake
            w.score_button.click()
            assert seen["items"] == ["q1", "q2", "q3"]
    finally:
        DIALOGS["scale"].exec = old
        w.settings.setValue("last_dir", old_dir) if old_dir is not None else w.settings.remove("last_dir")
        w.modified = False
        w.close()


def test_item_list_and_changed_levels():
    """Answers read from a CSV file come first (the case number last), and the lists of step 3 follow the
    Variables page."""
    if not os.environ.get("DISPLAY") and sys.platform.startswith("linux"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import dataclasses
    import tempfile
    from xmetrica.gui import make_app
    from xmetrica.gui.main_window import MainWindow
    make_app()
    w = MainWindow()

    def texts(lw):
        return [lw.item(i).text().split()[0] + " " + lw.item(i).text().split()[-1] for i in range(lw.count())]
    try:
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "q.csv")
            df = _likert()
            df.insert(0, "id", range(1, len(df) + 1))
            df.insert(1, "sex", [1, 2] * (len(df) // 2))
            df.insert(2, "score", np.arange(len(df)) % 37 + 0.5)
            df.to_csv(p, index=False)
            w.session.open_data(p)
            w._data_loaded()
            w.go(2)
            w.q_cards["scale"].click()
            lw = w.scale_panel.items
            assert [t.split()[0] for t in texts(lw)] == ["q1", "q2", "q3", "q4", "q5", "score", "id", "sex"], texts(lw)
            assert lw.item(0).foreground().color() != lw.item(6).foreground().color()
            lw.item(1).setCheckState(lw.item(1).checkState().Checked)
            for name, measure in (("q1", "ordinal"), ("q3", "scale")):
                w._variable_changed(dataclasses.replace(w.session.dataset.variable(name), measure=measure))
            w.go(2)
            assert "q1 [ordinal]" in texts(lw) and lw.item(1).checkState().name == "Checked"
            w.q_cards["relate"].click()
            assert "q1 [ordinal]" in texts(w.relate_panel.cor_vars)
            w.q_cards["predict"].click()
            assert w.predict_panel.regression.outcome.findData("q3") > 0
            w.q_cards["compare"].click()
            assert "q1 [ordinal]" in texts(w.compare_panel.ind_outcomes)
    finally:
        w.modified = False
        w.close()
