"""Self-test of the window: open the example, answer the guided steps, run, save and reopen.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import tempfile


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
    try:
        w.show()
        w.open_data(os.path.join(examples_dir(), "students.sav"))
        lines.append(f"data opened: {w.session.dataset.n_cases} cases")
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
            if len(w.session.plan) == 2 and (w.session.plan[-1].result or w.session.plan[-1].error):
                break
        QApplication.processEvents()
        item = w.session.plan[0]
        ok = (item.result is not None and w.session.plan[1].result is not None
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
            if len(w.session.plan) == 3 and (w.session.plan[-1].result or w.session.plan[-1].error):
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
            if len(w.session.plan) == 4 and (w.session.plan[-1].result or w.session.plan[-1].error):
                break
        QApplication.processEvents()
        c_item = w.session.plan[-1]
        c_ok = c_item.result is not None and "Chi-square tests" in w.result_view.toPlainText()
        lines.append(f"guided cross table: {'ok' if c_ok else 'FAILED ' + str(c_item.error)}")
        ok &= c_ok
        w.go(5)
        ok &= "were computed" in w.methods_view.toPlainText()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "test.xmetrica")
            w._save(path)
            w.modified = False
            w.open_project(path)
            ok &= len(w.session.plan) == 4 and all(i.result is not None for i in w.session.plan)
            lines.append(f"project saved and reopened: {len(w.session.plan)} analyses")
            w.modified = False
    finally:
        w.set_verify(False)
        w.modified = False
        w.close()
    lines.append("GUI SELFTEST PASSED" if ok else "GUI SELFTEST FAILED")
    return ok, "\n".join(lines)
