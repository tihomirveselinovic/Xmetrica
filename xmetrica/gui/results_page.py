"""Step 5 (Results) and step 6 (Report) of the main window.

The findings are on top, the tables a reader needs below them; diagnostics and the methods text open with a
click. Exports are not affected: they always contain everything.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import html
import re
import json
import os

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QTextDocument
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QMenu, QMessageBox, QTextBrowser, QTextEdit

from .. import APP_NAME, analyses, results
from ..analyses.factor import factor_items
from ..charts import on_screen
from ..core import PlanItem
from ..i18n import ntr, report_in, rnt, rt, tr
from .chartimg import save_png, svg_to_image
from .style import GAP, color, theme
from .widgets import action_button, plan_title, release_after

OPEN = "results_open"           # settings key: the parts the user keeps open
MOST_FINDINGS = 7               # more of them (a large correlation matrix) open with a click
# tables and charts that check or complete the main ones, by analysis
MORE_TABLES = {"descriptives": {"details"}, "ttest_independent": {"levene"},
               "anova_oneway": {"anova", "levene", "tukey"}, "regression_linear": {"diagnostics"},
               "regression_logistic": {"hosmer_lemeshow", "classification"}, "reliability": {"scale"},
               "factor": {"eigen", "structure", "items"}, "anova_twoway": {"pairs_a", "pairs_b"}, "anova_rm": {"anova", "mauchly"},
               "mediation": {"model_m", "model_y", "model_total"}}
MORE_CHARTS = {"regression_linear": {"resid_fitted", "qq", "cooks"}}


def _screen_css() -> str:
    return results.CSS + f"""
body {{ color: {color('text')}; }}
table.apa th {{ border-top: 1px solid {color('text')}; border-bottom: 1px solid {color('text')}; }}
table.apa tr.last td {{ border-bottom: 1px solid {color('text')}; }}
a {{ color: {color('accent')}; }}
h2 {{ margin: 2px 0 0 0; }}
table.apa {{ margin: 0 0 2px 0; }}
.title {{ font-style: italic; margin: 14px 0 4px 0; }}
.engine, .note {{ color: {color('soft')}; }}
.finding {{ background: {color('accent_soft')}; }}
.finding p {{ margin: 0 0 5px 0; }}
.fold {{ margin: 14px 0 4px 0; }}
.fold a {{ color: {color('accent')}; text-decoration: none; font-weight: 600; }}
.soft {{ color: {color('soft')}; }}
.warn {{ color: {color('warn')}; }}
.ok {{ color: {color('ok')}; }}
"""


def _page(body: str) -> str:
    return f"<html><head><style>{_screen_css()}</style></head><body>{body}</body></html>"


def _box(inner: str) -> str:
    return (f"<table class='finding' width='100%' cellspacing='0' cellpadding='12' style='margin: 10px 0 4px 0'>"
            f"<tr><td>{inner}</td></tr></table>")


def _fold(name: str, title: str, note: str, is_open: bool) -> str:
    mark = "\u25be" if is_open else "\u25b8"
    extra = f" <span class='soft'>{html.escape(note)}</span>" if note and not is_open else ""
    return f"<p class='fold'><a href='xmetrica:fold/{name}'>{mark} {html.escape(title)}</a>{extra}</p>"


def _whole(text: str) -> str:
    """Keeps numbers such as .69 on one line; Qt breaks a line after the point (U+2060 forbids that)."""
    return re.sub(r"(?<!\d)\.(?=\d)", ".\u2060", text)


def screen_html(result: dict, charts: list | None = None, opened=(), stale: str = "") -> str:
    with report_in(result.get("language")):
        return _screen(result, charts, opened, stale)


def _screen(result: dict, charts: list | None, opened, stale: str) -> str:
    """A result as the Results page shows it. charts: as in results.render_html, with "id"."""
    e = html.escape
    aid = result["analysis"]
    parts = [f"<h2>{e(result['title'])}</h2>", results.engine_html(result)]
    if stale:
        parts.append(f"<p class='warn'>{e(stale)}</p>")
    said = result.get("interpretation") or []
    if said:
        shown = said if "findings" in opened else said[:MOST_FINDINGS]
        inner = f"<p><b>{e(rt('In plain words'))}</b></p>" + "".join(f"<p>{_whole(e(s))}</p>" for s in shown)
        if len(said) > MOST_FINDINGS:
            n = len(said) - MOST_FINDINGS
            inner += _fold("findings", rt("Fewer findings") if "findings" in opened else
                           rnt("{n} more finding", "{n} more findings", n), "", "findings" in opened)
        parts.append(_box(inner))
    parts += [f"<p class='warn'>{e(rt('Warning: {what}', what=w))}</p>" for w in result.get("warnings", [])]
    parts += [f"<p class='note'>{e(n)}</p>" for n in result.get("notes", [])]
    more_t = [t for t in result["tables"] if t["id"] in MORE_TABLES.get(aid, ())]
    more_c = [c for c in charts or [] if c["id"] in MORE_CHARTS.get(aid, ())]
    save = tr("Save as PNG")
    parts += [results.table_html(t, True) for t in result["tables"] if t not in more_t]
    parts += [results.chart_html(c, save) for c in charts or [] if c not in more_c]
    if more_t or more_c:
        names = "; ".join([t["title"] for t in more_t] + [c["title"] for c in more_c])
        parts.append(_fold("more", rt("Checks and more tables"), names, "more" in opened))
        if "more" in opened:
            parts += [results.table_html(t, True) for t in more_t] + [results.chart_html(c, save) for c in more_c]
    if result.get("methods"):
        parts.append(_fold("methods", rt("Methods text"), rt("for your paper"), "methods" in opened))
        if "methods" in opened:
            parts.append(f"<p>{_whole(e(result['methods']))}</p>")
    parts.append(results.verification_html(result))
    return _page("\n".join(parts))


class ResultsAndReport:
    """The part of MainWindow that shows results; uses its session, settings and plan."""

    def _page_results(self):
        from .main_window import page
        w, lay, footer = page(tr("Results"))
        self.result_view = QTextBrowser()
        self.result_view.setOpenLinks(False)
        self.result_view.anchorClicked.connect(self._result_link)
        self.shown_charts = []
        try:
            self.opened = set(json.loads(str(self.settings.value(OPEN) or "[]")))
        except (ValueError, TypeError):
            self.opened = set()
        self.result_view.setMinimumHeight(200)
        lay.addWidget(self.result_view, 1)
        row = QHBoxLayout()
        row.setSpacing(GAP)
        row.addWidget(action_button(tr("Copy"), "copy", self._copy_result,
                                    tr("The whole result as text, with all tables and the methods text")))
        self.score_button = action_button(tr("Make the scale score..."), "calculator", self.score_from_result,
                                          tr("A new variable: the mean or sum of these items for each case"))
        self.score_button.setVisible(False)
        row.addWidget(self.score_button)
        self.factor_scores_button = action_button(tr("Save factor scores..."), "calculator", self.save_factor_scores,
                                                  tr("A new variable for each factor"))
        self.factor_alpha_button = action_button(tr("Reliability of a factor"), "list-check",
                                                 tip=tr("Cronbach's alpha of the items that belong to one factor"))
        self.factor_alpha_button.setObjectName("menu")
        self.factor_menu = QMenu(self.factor_alpha_button)
        self.factor_alpha_button.setMenu(self.factor_menu)
        release_after(self.factor_menu, self.factor_alpha_button)
        for b in (self.factor_scores_button, self.factor_alpha_button):
            b.setVisible(False)
            row.addWidget(b)
        row.addStretch()
        row.addWidget(action_button(tr("New analysis"), "plus", lambda: self.go(2)))
        row.addWidget(action_button(tr("Next: report"), "arrow-right", lambda: self.go(5), primary=True, icon_right=True))
        footer.addLayout(row)
        self.show_none()
        return w

    def _copy_result(self):
        if self.shown_item and self.shown_item.result:
            QGuiApplication.clipboard().setText(results.render_text(self.shown_item.result))
            self.statusBar().showMessage(tr("Copied."), 3000)

    def show_none(self):
        """No analysis in the plan."""
        self.shown_item, self.shown_charts = None, []
        for b in (self.score_button, self.factor_scores_button, self.factor_alpha_button):
            b.setVisible(False)
        self.result_view.setHtml(_page(f"<p class='soft'>{html.escape(tr('There are no results yet.'))}</p>"))

    def show_item(self, item: PlanItem):
        self.shown_item = item
        self._mark_plan()
        self.score_button.setVisible(bool(item.result) and item.spec["analysis"] == "reliability")
        self._factor_buttons(item)
        self.shown_charts = []
        if not item.result:
            self.result_view.setHtml(_page(f"<p>{html.escape(tr('Not run yet.'))}</p>"
                                           f"<p>{html.escape(item.error or '')}</p>"))
            return
        imgs = []
        if self.show_charts_action.isChecked():
            self.shown_charts = self.session.charts(item)
            doc = self.result_view.document()
            ratio = max(1.0, self.devicePixelRatioF())
            for i, c in enumerate(self.shown_charts):
                url = f"chart{id(item)}_{i}.png"
                doc.addResource(QTextDocument.ImageResource, QUrl(url),
                                svg_to_image(self._screen_svg(c), c.width * ratio, c.height * ratio, ratio))
                imgs.append({"id": c.id, "src": url, "title": c.title, "width": c.width, "height": c.height,
                             "save": f"xmetrica:savechart/{i}"})
        stale = "" if self.session.is_current(item) else tr(
            "The data in use have changed since this result was computed, so its charts are not shown. "
            "Run the analysis again to update it.")
        self.result_view.setHtml(screen_html(item.result, imgs, self.opened, stale))

    def score_from_result(self):
        """After a reliability analysis: the Scale score dialog with the same items ticked."""
        item = self.shown_item
        if item is None or item.spec["analysis"] != "reliability" or self.session.dataset is None:
            return
        self.add_transform("scale", items=[n for n in item.spec["roles"]["items"] if n in self.session.dataset])

    # ---------------------------------------------------------------- after a factor analysis
    def _factor_buttons(self, item: PlanItem):
        raw = item.result["raw"] if item.result and item.spec["analysis"] == "factor" else {}
        solved = raw.get("status") == "ok"
        self.factor_scores_button.setVisible(solved)
        self.factor_menu.clear()
        if solved:
            cut = max(0.1, analyses.get("factor").options(item.spec)["cutoff"])
            for j, group in enumerate(factor_items(raw, cut), 1):
                if len(group) > 1:
                    act = self.factor_menu.addAction(tr("Factor {n}: {items}", n=j, items=", ".join(n for n, _ in group)))
                    act.triggered.connect(lambda _=False, g=group: self._factor_reliability(g))
        self.factor_alpha_button.setVisible(not self.factor_menu.isEmpty())

    def _items_there(self, names) -> bool:
        ds = self.session.dataset
        if ds is not None and all(n in ds for n in names):
            return True
        QMessageBox.information(self, APP_NAME, tr("The items of this result are not in the data in use."))
        return False

    def _factor_reliability(self, group):
        names = [n for n, _ in group]
        if not self._items_there(names):
            return
        most = 1 if sum(v > 0 for _, v in group) * 2 >= len(group) else -1
        turned = [n for n, v in group if v * most < 0]
        self.free_reliability("reliability", names, tr(
            "These items go in the opposite direction: {items}. Reverse them first (Transform > Reverse items) and tick the "
            "reversed ones instead.", items=", ".join(turned)) if turned else "")

    def save_factor_scores(self):
        item = self.shown_item
        if item is None or not item.result or item.spec["analysis"] != "factor":
            return
        raw = item.result["raw"]
        names = [i["name"] for i in raw["items"]]
        if not self._items_there(names):
            return
        if not self.session.is_current(item):
            QMessageBox.information(self, APP_NAME, tr("The data in use have changed since this result was computed. Run the "
                                                       "analysis again, then save the scores."))
            return
        ds, q, end = self.session.dataset, raw["n_factors"], ""
        while any(f"factor{j}{end}" in ds for j in range(1, q + 1)):
            end = "_b" if not end else end[:-1] + chr(ord(end[-1]) + 1)
        self.add_transform("scores", start={
            "type": "scores", "targets": [f"factor{j}{end}" for j in range(1, q + 1)], "items": names,
            "means": [i["mean"] for i in raw["items"]], "sds": [i["sd"] for i in raw["items"]],
            "weights": [[i["weights"][j] for i in raw["items"]] for j in range(q)],
            "labels": [f"Factor {j} (scores)" for j in range(1, q + 1)]})

    @staticmethod
    def _screen_svg(chart) -> str:
        if theme() == "light":
            return chart.svg
        return on_screen(chart.svg, *(color(n) for n in ("page", "text", "soft", "line", "accent")))

    def _result_link(self, url: QUrl):
        what, _, value = url.path().partition("/")
        if url.scheme() == "xmetrica" and what == "savechart":
            self.save_chart(int(value))
        elif url.scheme() == "xmetrica" and what == "fold":
            self._toggle(value)
        elif url.scheme() == "xmetrica" and what == "item":
            self.show_item(self.session.item(value))
            self.go(4)
        elif url.scheme() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)

    def _toggle(self, part: str):
        """Open or close a part of the result; the choice is kept for the next results too."""
        self.opened ^= {part}
        self.settings.setValue(OPEN, json.dumps(sorted(self.opened - {"findings"})))
        if self.shown_item is not None:
            bar = self.result_view.verticalScrollBar()
            at = bar.value()
            self.show_item(self.shown_item)
            bar.setValue(at)

    def save_chart(self, index: int):
        if not 0 <= index < len(self.shown_charts):
            return
        c = self.shown_charts[index]
        name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in c.title)[:60] or "chart"
        path, _ = QFileDialog.getSaveFileName(self, tr("Save chart"), os.path.join(self._last_dir(), name + ".png"),
                                              tr("PNG image (*.png)"))
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        if save_png(c.svg, c.width, c.height, path):
            self.statusBar().showMessage(tr("Chart saved: {path} (300 dpi)", path=path), 5000)
        else:
            QMessageBox.warning(self, APP_NAME, tr("Could not save {path}.", path=path))

    # ------------------------------------------------------------------ 6 report
    def _page_report(self):
        from .main_window import page, section
        w, lay, footer = page(tr("Report"), tr("The report has every analysis of the plan with all its tables, charts "
                                               "and notes, and the methods text for your paper."))
        row = QHBoxLayout()
        row.setSpacing(GAP)
        buttons = [(tr("Export report..."), "file-export", self.export_report,
                    tr("Results of the whole plan as a Word document, an Excel workbook, a web page or text")),
                   (tr("Save script..."), "code", self.save_script,
                    tr("Code that reproduces the selected analysis without Xmetrica, in the language of the "
                       "engine that computed it")),
                   (tr("Save project..."), "device-floppy", self.save_project_as, "")]
        for i, (text, shape, fn, tip) in enumerate(buttons):
            row.addWidget(action_button(text, shape, fn, tip, primary=i == 0))
        row.addStretch()
        lay.addLayout(row)
        lay.addSpacing(4)
        lay.addWidget(section(tr("In this report")))
        self.report_view = QTextBrowser()
        self.report_view.setOpenLinks(False)
        self.report_view.anchorClicked.connect(self._result_link)
        self.report_view.setMinimumHeight(160)
        lay.addWidget(self.report_view, 3)
        head = QHBoxLayout()
        head.addWidget(section(tr("Methods text")))
        head.addStretch()
        copy = action_button(tr("Copy"), "copy", self._copy_methods)
        copy.setObjectName("quiet")
        head.addWidget(copy)
        lay.addLayout(head)
        self.methods_view = QTextEdit()
        self.methods_view.setReadOnly(True)
        self.methods_view.setMinimumHeight(90)
        lay.addWidget(self.methods_view, 1)
        return w

    def _copy_methods(self):
        text = self.session.methods_text()
        if text:
            QGuiApplication.clipboard().setText(text)
            self.statusBar().showMessage(tr("Copied."), 3000)

    def _refresh_report(self):
        self.methods_view.setPlainText(self.session.methods_text() or tr("Run an analysis first."))
        self.report_view.setHtml(self._contents_html())

    def _contents_html(self) -> str:
        """The analyses of the plan with their findings, each linked to its result."""
        e = html.escape
        parts = []
        for n, item in enumerate(self.session.plan, 1):
            parts.append(f"<p style='margin: {14 if n > 1 else 2}px 0 3px 0'><b>{n}. {e(plan_title(item))}</b> &nbsp; "
                         f"<a href='xmetrica:item/{item.id}' style='text-decoration: none; color: {color('accent')}'>"
                         f"{e(tr('Show the result'))}</a></p>")
            if not item.result:
                parts.append(f"<p class='warn' style='margin: 0'>"
                             f"{e(tr('Not in the report: this analysis has no result. {why}', why=item.error or ''))}</p>")
                continue
            if not self.session.is_current(item):
                parts.append(f"<p class='warn' style='margin: 0 0 3px 0'>"
                             f"{e(tr('The data have changed since this result was computed.'))}</p>")
            said = item.result.get("interpretation") or []
            parts += [f"<p style='margin: 0 0 3px 0'>{e(s)}</p>" for s in said[:3]]
            if len(said) > 3:
                parts.append("<p class='soft' style='margin: 0'>" + e(ntr("and {n} more finding", "and {n} more findings",
                                                                         len(said) - 3)) + "</p>")
        return _page("".join(parts) or f"<p>{e(tr('Run an analysis first.'))}</p>")
