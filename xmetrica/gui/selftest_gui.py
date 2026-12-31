"""Self-test of the window: open the example, answer the guided steps, run, save and reopen.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import tempfile

from .. import analyses


def run_gui_selftest() -> tuple[bool, str]:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from . import make_app
    from .main_window import MainWindow
    from ..paths import examples_dir
    lines = []
    make_app()
    w = MainWindow()
    w.modified = False
    # the self-test needs charts and changes the "check with both engines" setting: the user's own
    # settings come back at the end
    user_settings = {k: w.settings.value(k) for k in ("verify", "show_charts", "engine", "last_dir", "recent", "results_open", "language", "theme")}
    w.show_charts_action.setChecked(True)
    w.set_show_charts(True)
    try:
        w.show()
        w.open_data(os.path.join(examples_dir(), "students.sav"))
        lines.append(f"data opened: {w.session.dataset.n_cases} cases")
        # the pictures of the controls and the icons are in the build
        from PySide6.QtGui import QPixmap
        from .icons import pixmap
        shown = not QPixmap("controls:check.svg").isNull() and not pixmap("check").toImage().allGray()
        lines.append(f"icons: {'ok' if shown else 'FAILED'}")
        w.go(1)
        w.go(2)
        w.q_cards["describe"].click()
        for i in range(w.q_vars.count()):          # a categorical variable too: frequencies run as well
            if w.q_vars.item(i).data(Qt.UserRole) == "faculty":
                w.q_vars.item(i).setCheckState(Qt.Checked)
        chosen = w._question_vars()
        lines.append("guided variables: " + ", ".join(chosen))
        w.set_verify(True)
        w.go(3)
        import gc
        import time
        w.run_button.click()          # exactly what a click does: the analysis runs in the background
        gc.collect()                  # the background work must survive garbage collection
        t0 = time.time()
        while time.time() - t0 < 60:
            QApplication.processEvents()
            time.sleep(0.02)
            if len(w.session.plan) == 2 and (w.session.plan[-1].result or w.session.plan[-1].error) \
                    and w.run_button.isEnabled():
                break
        QApplication.processEvents()
        item = w.session.plan[0]
        ok = (shown and item.result is not None and w.session.plan[1].result is not None
              and w.session.plan[1].spec["analysis"] == "frequencies" and "Frequencies" in w.result_view.toPlainText())
        lines.append(f"guided describe (descriptives + frequencies): {'ok' if ok else 'FAILED ' + str(item.error)}")
        ver = (item.result or {}).get("verification", {})
        lines.append("second engine: " + ver.get("text", "missing"))
        ok &= ver.get("status") in ("agree", "skipped")
        # compare groups: independent-samples t-test through the guided steps
        w.go(2)
        w.q_cards["compare"].click()
        p = w.compare_panel
        p.kind_buttons["ttest_independent"].setChecked(True)
        for i in range(p.ind_outcomes.count()):
            if p.ind_outcomes.item(i).data(Qt.UserRole) == "exam_score":
                p.ind_outcomes.item(i).setCheckState(Qt.Checked)
        p.ind_group.setCurrentIndex(p.ind_group.findData("gender"))
        w.go(3)
        t0 = time.time()
        while time.time() - t0 < 60 and not w.run_button.isEnabled():
            QApplication.processEvents()
            time.sleep(0.02)
        w.run_button.click()
        t0 = time.time()
        while time.time() - t0 < 60:
            QApplication.processEvents()
            time.sleep(0.02)
            if len(w.session.plan) == 3 and (w.session.plan[-1].result or w.session.plan[-1].error) \
                    and w.run_button.isEnabled():
                break
        QApplication.processEvents()
        t_item = w.session.plan[-1]
        t_ok = t_item.result is not None and "Welch" in w.result_view.toPlainText()
        lines.append(f"guided t-test: {'ok' if t_ok else 'FAILED ' + str(t_item.error)}")
        ok &= t_ok
        # relationship: cross table through the guided steps
        w.go(2)
        w.q_cards["relate"].click()
        r = w.relate_panel
        r.kind_buttons["crosstab"].setChecked(True)
        for i in range(r.rows.count()):
            if r.rows.item(i).data(Qt.UserRole) == "faculty":
                r.rows.item(i).setCheckState(Qt.Checked)
        r.col.setCurrentIndex(r.col.findData("gender"))
        w.go(3)
        t0 = time.time()
        while time.time() - t0 < 60 and not w.run_button.isEnabled():
            QApplication.processEvents()
            time.sleep(0.02)
        w.run_button.click()
        t0 = time.time()
        while time.time() - t0 < 60:
            QApplication.processEvents()
            time.sleep(0.02)
            if len(w.session.plan) == 4 and (w.session.plan[-1].result or w.session.plan[-1].error) \
                    and w.run_button.isEnabled():
                break
        QApplication.processEvents()
        c_item = w.session.plan[-1]
        c_ok = c_item.result is not None and "Chi-square tests" in w.result_view.toPlainText()
        lines.append(f"guided cross table: {'ok' if c_ok else 'FAILED ' + str(c_item.error)}")
        ok &= c_ok
        # relationship: correlations through the guided steps
        w.go(2)
        w.q_cards["relate"].click()
        r.kind_buttons["correlation"].setChecked(True)
        for i in range(r.cor_vars.count()):
            if r.cor_vars.item(i).data(Qt.UserRole) in ("study_hours", "exam_score"):
                r.cor_vars.item(i).setCheckState(Qt.Checked)
        w.go(3)
        t0 = time.time()
        while time.time() - t0 < 60 and not w.run_button.isEnabled():
            QApplication.processEvents()
            time.sleep(0.02)
        w.run_button.click()
        t0 = time.time()
        while time.time() - t0 < 60:
            QApplication.processEvents()
            time.sleep(0.02)
            if len(w.session.plan) == 5 and (w.session.plan[-1].result or w.session.plan[-1].error) \
                    and w.run_button.isEnabled():
                break
        QApplication.processEvents()
        k_item = w.session.plan[-1]
        k_ok = k_item.result is not None and "correlation matrix" in w.result_view.toPlainText()
        lines.append(f"guided correlations: {'ok' if k_ok else 'FAILED ' + str(k_item.error)}")
        ok &= k_ok
        # compare groups: one-way ANOVA through the guided steps
        w.go(2)
        w.q_cards["compare"].click()
        p.kind_buttons["anova_oneway"].setChecked(True)
        for i in range(p.an_outcomes.count()):
            if p.an_outcomes.item(i).data(Qt.UserRole) == "exam_score":
                p.an_outcomes.item(i).setCheckState(Qt.Checked)
        p.an_group.setCurrentIndex(p.an_group.findData("faculty"))
        w.go(3)
        t0 = time.time()
        while time.time() - t0 < 120 and not w.run_button.isEnabled():
            QApplication.processEvents()
            time.sleep(0.02)
        w.run_button.click()
        t0 = time.time()
        while time.time() - t0 < 120:
            QApplication.processEvents()
            time.sleep(0.02)
            if len(w.session.plan) == 6 and (w.session.plan[-1].result or w.session.plan[-1].error) \
                    and w.run_button.isEnabled():
                break
        QApplication.processEvents()
        a_item = w.session.plan[-1]
        a_ok = a_item.result is not None and "Games-Howell" in w.result_view.toPlainText()
        lines.append(f"guided one-way ANOVA: {'ok' if a_ok else 'FAILED ' + str(a_item.error)}")
        ok &= a_ok
        # rank-based tests: the same form with the checkbox, and Friedman
        w.go(2)
        seen = []
        p.ranks.setChecked(True)
        seen.append((w.current_spec() or {}).get("analysis"))
        p.kind_buttons["anova_rm"].setChecked(True)
        for i in range(p.fr_measures.count()):
            if p.fr_measures.item(i).data(Qt.UserRole) in ("study_hours", "age", "satisfaction"):
                p.fr_measures.item(i).setCheckState(Qt.Checked)
        seen.append((w.current_spec() or {}).get("analysis"))
        p.ranks.setChecked(False)
        seen.append((w.current_spec() or {}).get("analysis"))
        p.kind_buttons["anova_twoway"].setChecked(True)
        for cb, name in ((p.tw_outcome, "exam_score"), (p.tw_a, "gender"), (p.tw_b, "faculty")):
            cb.setCurrentIndex(cb.findData(name))
        seen.append((w.current_spec() or {}).get("analysis"))
        p.kind_buttons["anova_oneway"].setChecked(True)
        seen.append((w.current_spec() or {}).get("analysis"))
        for kind in ("mediation", "moderation"):
            panel = w.predict_panel.panels[kind]
            for cb, name in zip(panel.combos.values(), ("study_hours", "satisfaction", "exam_score")):
                cb.setCurrentIndex(cb.findData(name))
            seen.append((panel.spec() or {}).get("analysis"))
        n_ok = seen == ["kruskal", "friedman", "anova_rm", "anova_twoway", "anova_oneway", "mediation", "moderation"]
        lines.append(f"other tests in the guided form: {'ok' if n_ok else 'FAILED ' + str(seen)}")
        ok &= n_ok
        # predict: linear regression with two blocks through the guided steps
        w.go(2)
        w.q_cards["predict"].click()
        pp = w.predict_panel.regression
        pp.outcome.setCurrentIndex(pp.outcome.findData("exam_score"))
        def tick(lw, names):
            for i in range(lw.count()):
                if lw.item(i).data(Qt.UserRole) in names:
                    lw.item(i).setCheckState(Qt.Checked)
        tick(pp.lists[0], ("study_hours",))
        pp.add_block.click()
        tick(pp.lists[1], ("faculty", "gender"))
        reg_spec = w.current_spec()
        w.go(3)
        t0 = time.time()
        while time.time() - t0 < 120 and not w.run_button.isEnabled():
            QApplication.processEvents()
            time.sleep(0.02)
        w.run_button.click()
        t0 = time.time()
        while time.time() - t0 < 120:
            QApplication.processEvents()
            time.sleep(0.02)
            if len(w.session.plan) == 7 and (w.session.plan[-1].result or w.session.plan[-1].error) \
                    and w.run_button.isEnabled():
                break
        QApplication.processEvents()
        r_item = w.session.plan[-1]
        r_ok = (r_item.result is not None and "R2 change" in w.result_view.toPlainText()
                and reg_spec["options"]["blocks"] == [["study_hours"], ["faculty", "gender"]])
        lines.append(f"guided linear regression: {'ok' if r_ok else 'FAILED ' + str(r_item.error)}")
        ok &= r_ok
        # an outcome with two categories switches the panel to logistic regression
        w.go(2)
        pp.outcome.setCurrentIndex(pp.outcome.findData("gender"))
        tick(pp.lists[0], ("study_hours",))
        lg = w.current_spec()
        l_ok = (lg is not None and lg["analysis"] == "regression_logistic" and pp.event.isVisibleTo(pp)
                and not pp.robust.isVisibleTo(pp))
        if l_ok:
            analyses.get("regression_logistic").check_spec(lg, w.session.dataset)
        lines.append(f"logistic regression chosen for a two-category outcome: {'ok' if l_ok else 'FAILED'}")
        ok &= l_ok
        # charts: shown with the regression result and saved as a 300 dpi PNG
        from .chartimg import save_png
        png = os.path.join(tempfile.gettempdir(), "xmetrica_selftest_chart.png")
        c_ok = len(w.shown_charts) >= 3 and save_png(w.shown_charts[0].svg, w.shown_charts[0].width,
                                                     w.shown_charts[0].height, png)
        if c_ok:
            from PySide6.QtGui import QImage
            img = QImage(png)
            c_ok = img.width() == round(w.shown_charts[0].width * 300 / 96)
            os.remove(png)
        lines.append(f"charts: {'ok (' + str(len(w.shown_charts)) + ' with the regression, PNG at 300 dpi)' if c_ok else 'FAILED'}")
        ok &= c_ok
        # transformations: a computed variable and a selection of cases, listed on the Variables page
        w.session.add_step({"type": "compute", "target": "hours_x2", "expression": "study_hours * 2"})
        w.session.add_step({"type": "filter", "expression": "faculty != 3"})
        w._steps_changed("selftest")
        t_ok = w.steps_list.count() == 2 and "hours_x2" in w.session.dataset
        lines.append(f"transformations: {'ok' if t_ok else 'FAILED'}")
        ok &= t_ok
        # changing a step: every dialog shows a step exactly as it is, and the window applies a change
        from .transform_dialogs import DIALOGS
        examples = [
            {"type": "recode", "source": "satisfaction", "target": "sat3",
             "rules": [{"old": {"range": [None, 2]}, "new": 1}, {"old": {"value": 3}, "new": 2},
                       {"old": {"range": [4, None]}, "new": 3}, {"old": {"missing": True}, "new": None}],
             "else": "missing", "measure": "ordinal", "label": "Satisfaction, 3 levels"},
            {"type": "reverse", "variables": ["satisfaction"], "min": 1, "max": 5, "suffix": "_rev"},
            {"type": "compute", "target": "h3", "expression": "study_hours * 3", "measure": "scale", "label": "x3"},
            {"type": "scale", "target": "sc", "items": ["age", "study_hours", "exam_score"], "method": "sum",
             "min_items": 2, "measure": "scale", "label": "Score"},
            {"type": "filter", "expression": "age >= 20"}]
        same = []
        for st in examples:
            dlg = DIALOGS[st["type"]](w, w.session.dataset_before(0))
            dlg.edit(st)
            same.append(dlg.step() == st)
            dlg.deleteLater()
        w.steps_list.setCurrentRow(0)
        orig_exec = DIALOGS["compute"].exec
        def fake_exec(dlg):
            dlg.expr.setText("study_hours * 3")
            dlg._ok()
            return dlg.result() == 1
        DIALOGS["compute"].exec = fake_exec
        try:
            w.edit_step()
        finally:
            DIALOGS["compute"].exec = orig_exec
        x = w.session.dataset.numeric_column("study_hours")
        e_ok = all(same) and bool(((w.session.dataset.numeric_column("hours_x2") - 3 * x).abs().dropna() < 1e-12).all())
        lines.append(f"changing a transformation: {'ok' if e_ok else 'FAILED ' + str(same)}")
        ok &= e_ok
        with tempfile.TemporaryDirectory() as tmp:
            n = w.session.save_data(os.path.join(tmp, "d.xlsx"))
            d_ok = n["cases"] == w.session.dataset.n_cases
        lines.append(f"save data: {'ok' if d_ok else 'FAILED'}")
        ok &= d_ok
        # the user guide: shown in the program and written as PDF
        w.guide_action.trigger()               # exactly what the menu does (it passes a "checked" flag)
        g_ok = w._guide.isVisible() and "Xmetrica user guide" in w._guide.view.toPlainText()
        w.show_guide("02-data.md")
        g_ok &= "Data and variables" in w._guide.view.toPlainText()
        w._guide.close()
        with tempfile.TemporaryDirectory() as tmp:
            from ..manual import write_pdf
            g_ok &= write_pdf(os.path.join(tmp, "guide.pdf")) > 10
        lines.append(f"user guide and PDF manual: {'ok' if g_ok else 'FAILED'}")
        ok &= g_ok
        # reports: Word with figures, Excel (the data were changed above, so the plan is computed again first)
        stale = sum(1 for i in w.session.plan if not w.session.is_current(i))
        w.session.run_all()
        ok &= stale > 0
        with tempfile.TemporaryDirectory() as tmp:
            from .chartimg import png_bytes
            n = w.session.report_docx(os.path.join(tmp, "r.docx"), png=png_bytes)
            m = w.session.report_xlsx(os.path.join(tmp, "r.xlsx"))
            e_ok = n["tables"] > 10 and n["figures"] >= 3 and m["sheets"] == len(w.session.plan)
        lines.append(f"Word and Excel reports: {'ok' if e_ok else 'FAILED'} ({n['tables']} tables, {n['figures']} figures)")
        ok &= e_ok
        w.go(5)
        ok &= "were computed" in w.methods_view.toPlainText()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "test.xmetrica")
            w._save(path)
            w.modified = False
            w.open_project(path)
            ok &= len(w.session.plan) == 7 and all(i.result is not None for i in w.session.plan)
            ok &= len(w.session.steps) == 2 and w.steps_list.count() == 2
            lines.append(f"project saved and reopened: {len(w.session.plan)} analyses")
            w.modified = False
    finally:
        for k, v in user_settings.items():
            if v is None:
                w.settings.remove(k)
            else:
                w.settings.setValue(k, v)
        w.modified = False
        w.close()
    lines.append("GUI SELFTEST PASSED" if ok else "GUI SELFTEST FAILED")
    return ok, "\n".join(lines)
