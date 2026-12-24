"""The main window: guided steps on the left, the current step in the middle, the analysis plan on
the right. The Analyze menu is the free mode for users who know which analysis they want.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import html
import os
import sys

from PySide6.QtCore import QSettings, QStandardPaths, Qt, QUrl
from PySide6.QtGui import (QAction, QActionGroup, QDesktopServices, QGuiApplication, QIcon, QKeySequence,
                           QTextDocument)
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QPushButton, QScrollArea, QSizePolicy, QSplitter, QStackedWidget, QTableView, QTextBrowser,
                               QTextEdit, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__, analyses, engines, results
from ..analyses import QUESTIONS
from ..applog import get_logger
from ..core import PlanItem, Session
from ..data import FILE_FILTER, DataError
from ..paths import app_base_dir, examples_dir, is_inside, resource_path
from ..project import EXTENSION, DataFileMissing, ProjectError
from ..transform import TransformError, describe as describe_step
from .compare import KINDS, CompareDialog, ComparePanel
from .chartimg import png_bytes, save_png, svg_to_image
from .predict import PredictDialog, PredictPanel
from .transform_dialogs import DIALOGS as TRANSFORM_DIALOGS, TITLES as TRANSFORM_TITLES
from .relate import RelateDialog, RelatePanel
from .scale import ReliabilityDialog, ScalePanel
from .widgets import DataModel, VariablePicker, VariablesTable, start_worker, stop_all_workers

log = get_logger()
STEPS = ["Data", "Variables", "Question", "Check assumptions", "Results", "Report"]
COMING: dict[str, str] = {}


def page(title: str, lead: str = "") -> tuple[QWidget, QVBoxLayout, QVBoxLayout]:
    """A step page: scrollable content on top, buttons pinned at the bottom (always visible,
    also on small screens and with 125-150 % Windows scaling)."""
    w = QWidget()
    w.setObjectName("page")
    outer = QVBoxLayout(w)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    content = QWidget()
    content.setObjectName("page")
    lay = QVBoxLayout(content)
    lay.setContentsMargins(22, 18, 22, 8)
    lay.setSpacing(10)
    scroll.setWidget(content)
    outer.addWidget(scroll, 1)
    footer = QVBoxLayout()
    footer.setContentsMargins(22, 6, 22, 10)
    outer.addLayout(footer)
    h = QLabel(title)
    h.setObjectName("h1")
    lay.addWidget(h)
    if lead:
        lb = QLabel(lead)
        lb.setObjectName("lead")
        lb.setWordWrap(True)
        lay.addWidget(lb)
    return w, lay, footer


def nav(back=None, nxt=None, next_text="Next", primary=False) -> QHBoxLayout:
    row = QHBoxLayout()
    if back:
        b = QPushButton("Back")
        b.clicked.connect(back)
        row.addWidget(b)
    row.addStretch()
    if nxt:
        n = QPushButton(next_text)
        if primary:
            n.setObjectName("primary")
        n.clicked.connect(nxt)
        row.addWidget(n)
        row.next_button = n  # type: ignore[attr-defined]
    return row


class MainWindow(QMainWindow):
    def __init__(self, project_path: str | None = None):
        super().__init__()
        self.settings = QSettings("Xmetrica", "Xmetrica")
        rs = self.settings.value("rscript", "")
        if rs:
            engines.set_rscript(rs)
        self.session = Session(engine=self.settings.value("engine", engines.DEFAULT_ENGINE),
                               verify=self._verify_setting())
        self.modified = False
        self.question: str | None = None
        self.shown_item: PlanItem | None = None
        self.setWindowTitle(APP_NAME)
        icon = resource_path("resources", "xmetrica.ico")
        if os.path.isfile(icon):
            self.setWindowIcon(QIcon(icon))
        self._build_menus()
        self._build_body()
        self._update_engine_status()
        self._fit_to_screen()
        self.go(0)
        if project_path:
            self.open_project(project_path)

    # ================================================================== layout
    def _build_body(self):
        split = QSplitter(Qt.Horizontal)
        self.steps = QListWidget()
        self.steps.setObjectName("steps")
        self.steps.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.steps.setFocusPolicy(Qt.NoFocus)
        self.steps.setMinimumWidth(150)
        self.steps.setMaximumWidth(220)
        for i, s in enumerate(STEPS):
            self.steps.addItem(QListWidgetItem(f"{i + 1}   {s}"))
        self.steps.currentRowChanged.connect(self._step_clicked)
        self.stack = QStackedWidget()
        for build in (self._page_data, self._page_variables, self._page_question,
                      self._page_assumptions, self._page_results, self._page_report):
            self.stack.addWidget(build())
        split.addWidget(self.steps)
        split.addWidget(self.stack)
        split.addWidget(self._plan_panel())
        split.setSizes([180, 860, 240])
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setStretchFactor(2, 0)
        split.setChildrenCollapsible(False)
        self.setCentralWidget(split)

    def _fit_to_screen(self):
        """Open at a size that fits the screen (laptops, 125-150 % Windows scaling)."""
        saved = self.settings.value("geometry")
        if saved is not None and self.restoreGeometry(saved):
            scr = QGuiApplication.screenAt(self.frameGeometry().center())
            if scr is not None and scr.availableGeometry().contains(self.frameGeometry()):
                return
        scr = QGuiApplication.primaryScreen()
        if scr is None:
            self.resize(1280, 780)
            return
        avail = scr.availableGeometry()
        w = min(1400, int(avail.width() * 0.92))
        h = min(860, int(avail.height() * 0.88))
        self.resize(w, h)
        self.move(avail.x() + (avail.width() - w) // 2, avail.y() + max(0, (avail.height() - h) // 3))
        if avail.width() < 1300 or avail.height() < 760:
            self.setWindowState(Qt.WindowMaximized)

    def go(self, index: int):
        self.steps.blockSignals(True)
        self.steps.setCurrentRow(index)
        self.steps.blockSignals(False)
        self.stack.setCurrentIndex(index)
        self._on_enter(index)

    def _step_clicked(self, index: int):
        if index >= 1 and self.session.dataset is None:
            self.steps.blockSignals(True)
            self.steps.setCurrentRow(0)
            self.steps.blockSignals(False)
            self.statusBar().showMessage("Open a data file first.", 4000)
            return
        self.stack.setCurrentIndex(index)
        self._on_enter(index)

    def _on_enter(self, index: int):
        if index == 2:
            self._refresh_question()
        elif index == 3:
            self._refresh_assumptions()
        elif index == 5:
            self._refresh_report()
        self._mark_steps()

    def _mark_steps(self):
        has_data = self.session.dataset is not None
        done = [has_data, has_data and self.stack.currentIndex() > 1, self.question is not None,
                bool(self.session.plan), any(i.result for i in self.session.plan), False]
        for i, s in enumerate(STEPS):
            self.steps.item(i).setText(("\u2713 " if done[i] else "") + f"{i + 1}   {s}")

    # ------------------------------------------------------------------ 1 data
    def _page_data(self):
        w, lay, footer = page("Data", "Open your data: CSV or text, Excel, SPSS (.sav) or Stata (.dta). "
                              "Xmetrica never changes the original file.")
        row = QHBoxLayout()
        b = QPushButton("Open data file...")
        b.setObjectName("primary")
        b.clicked.connect(self.open_data_dialog)
        ex = QPushButton("Open example data")
        ex.clicked.connect(lambda: self.open_data(os.path.join(examples_dir(), "students.sav")))
        row.addWidget(b)
        row.addWidget(ex)
        row.addStretch()
        lay.addLayout(row)
        self.data_info = QLabel("No data yet.")
        self.data_info.setObjectName("small")
        lay.addWidget(self.data_info)
        self.data_model = DataModel()
        self.data_view = QTableView()
        self.data_view.setModel(self.data_model)
        self.data_view.setAlternatingRowColors(True)
        self.data_view.setMinimumHeight(160)
        lay.addWidget(self.data_view, 1)
        footer.addLayout(nav(nxt=lambda: self._next_from_data(), next_text="Next: check variables"))
        return w

    def _next_from_data(self):
        if self.session.dataset is None:
            QMessageBox.information(self, APP_NAME, "Open a data file first.")
            return
        self.go(1)

    # ------------------------------------------------------------------ 2 variables
    def _page_variables(self):
        w, lay, footer = page("Variables", "Check how each variable is measured - it decides which analyses fit. "
                                   "Nominal = categories (faculty, gender), ordinal = ordered categories "
                                   "(agreement 1-5), scale = numbers you can average (age, score). "
                                   "Labels and missing-value codes can be edited here.")
        self.var_table = VariablesTable()
        self.var_table.changed.connect(self._variable_changed)
        lay.addWidget(self.var_table, 1)
        lab = QLabel("Transformations (applied in this order; the data file itself is not changed)")
        lab.setObjectName("section")
        lay.addWidget(lab)
        self.steps_list = QListWidget()
        self.steps_list.setMaximumHeight(110)
        self.steps_list.itemDoubleClicked.connect(lambda _: self.edit_step())
        lay.addWidget(self.steps_list)
        row = QHBoxLayout()
        add = QPushButton("Add a transformation")
        menu = QMenu(add)
        for kind, text in TRANSFORM_TITLES.items():
            menu.addAction(text, lambda k=kind: self.add_transform(k))
        add.setMenu(menu)
        self.edit_step_button = QPushButton("Change...")
        self.edit_step_button.clicked.connect(self.edit_step)
        self.remove_step_button = QPushButton("Remove")
        self.remove_step_button.clicked.connect(self.remove_step)
        row.addWidget(add)
        row.addWidget(self.edit_step_button)
        row.addWidget(self.remove_step_button)
        row.addStretch()
        lay.addLayout(row)
        footer.addLayout(nav(back=lambda: self.go(0), nxt=lambda: self.go(2), next_text="Next: your question"))
        return w

    # ------------------------------------------------------------------ transformations
    def add_transform(self, kind: str, items: list[str] | None = None):
        if self.session.dataset is None:
            QMessageBox.information(self, APP_NAME, "Open a data file first.")
            return
        dlg = TRANSFORM_DIALOGS[kind](self, self.session.dataset)
        if items:
            dlg.choose(items)
        if not dlg.exec() or dlg.result_step is None:
            return
        try:
            self.session.add_step(dlg.result_step)
        except TransformError as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        self._steps_changed(f"Added: {describe_step(dlg.result_step)}")

    def edit_step(self):
        """Change a transformation in its dialog; later transformations are applied again."""
        row = self.steps_list.currentRow()
        if not 0 <= row < len(self.session.steps):
            return
        st = self.session.steps[row]
        dlg = TRANSFORM_DIALOGS[st["type"]](self, self.session.dataset_before(row))
        dlg.edit(st)
        if not dlg.exec() or dlg.result_step is None:
            return
        try:
            self.session.replace_step(row, dlg.result_step)
        except TransformError as e:
            QMessageBox.warning(self, APP_NAME, f"The change does not fit the transformations after it:\n{e}")
            return
        self._steps_changed(f"Changed: {describe_step(dlg.result_step)}")
        self.steps_list.setCurrentRow(row)

    def remove_step(self):
        row = self.steps_list.currentRow()
        if not 0 <= row < len(self.session.steps):
            return
        try:
            self.session.remove_step(row)
        except TransformError as e:
            QMessageBox.warning(self, APP_NAME, f"This transformation is needed by a later one:\n{e}")
            return
        self._steps_changed("Transformation removed.")

    def _steps_changed(self, message: str):
        self._data_loaded()
        self._set_modified()
        if any(i.result for i in self.session.plan):
            message = message.rstrip(".") + ". Re-run the plan to update the results."
        self.statusBar().showMessage(message, 8000)

    def _refresh_steps(self):
        self.steps_list.clear()
        for i, st in enumerate(self.session.steps, 1):
            self.steps_list.addItem(f"{i}. {describe_step(st)}")
        has = bool(self.session.steps)
        self.remove_step_button.setEnabled(has)
        self.edit_step_button.setEnabled(has)
        if has and self.steps_list.currentRow() < 0:
            self.steps_list.setCurrentRow(len(self.session.steps) - 1)

    def _variable_changed(self, var):
        self.session.update_variable(var)
        self.data_model.set_dataset(self.session.dataset)
        self._set_modified()

    # ------------------------------------------------------------------ 3 question
    def _page_question(self):
        w, lay, footer = page("What do you want to find out?")
        grid = QGridLayout()
        grid.setSpacing(10)
        self.q_group = QButtonGroup(self)
        self.q_group.setExclusive(True)
        self.q_cards = {}
        for i, (qid, (title, sub)) in enumerate(QUESTIONS.items()):
            available = bool(analyses.for_question(qid))
            card = QPushButton(f"{title}\n{sub if available else COMING.get(qid, 'coming later')}")
            card.setObjectName("card")
            card.setCheckable(True)
            card.setEnabled(available)
            card.setMinimumHeight(64)
            card.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            card.setToolTip(f"{title}: {sub if available else COMING.get(qid, 'coming later')}")
            self.q_group.addButton(card)
            card.clicked.connect(lambda _=False, q=qid: self._choose_question(q))
            grid.addWidget(card, i // 2, i % 2)
            self.q_cards[qid] = card
        lay.addLayout(grid)
        self.q_detail = QWidget()
        dl = QVBoxLayout(self.q_detail)
        dl.setContentsMargins(0, 6, 0, 0)
        self.describe_box = QWidget()
        dbl = QVBoxLayout(self.describe_box)
        dbl.setContentsMargins(0, 0, 0, 0)
        lab = QLabel("Which variables?")
        lab.setObjectName("section")
        lab.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        dbl.addWidget(lab)
        self.q_vars = QListWidget()
        self.q_vars.setMinimumHeight(110)
        self.q_vars.setMaximumHeight(260)
        self.q_vars.itemChanged.connect(lambda _: self._update_suggestion())
        dbl.addWidget(self.q_vars)
        dl.addWidget(self.describe_box)
        self.compare_panel = ComparePanel()
        self.compare_panel.changed.connect(self._update_suggestion)
        dl.addWidget(self.compare_panel)
        self.relate_panel = RelatePanel()
        self.relate_panel.changed.connect(self._update_suggestion)
        dl.addWidget(self.relate_panel)
        self.predict_panel = PredictPanel()
        self.predict_panel.changed.connect(self._update_suggestion)
        dl.addWidget(self.predict_panel)
        self.scale_panel = ScalePanel()
        self.scale_panel.changed.connect(self._update_suggestion)
        dl.addWidget(self.scale_panel)
        self.suggest = QFrame()
        self.suggest.setObjectName("suggest")
        sl = QVBoxLayout(self.suggest)
        self.suggest_title = QLabel()
        self.suggest_title.setStyleSheet("font-weight: 600;")
        self.suggest_text = QLabel()
        self.suggest_text.setWordWrap(True)
        self.suggest_text.setObjectName("small")
        self.suggest_text.setMinimumHeight(36)
        self.percentile_row = QWidget()
        opt = QHBoxLayout(self.percentile_row)
        opt.setContentsMargins(0, 0, 0, 0)
        opt.addWidget(QLabel("Percentiles:"))
        self.q_percentiles = QComboBox()
        self.q_percentiles.addItem("weighted average at (n+1)p", "weighted")
        self.q_percentiles.addItem("linear interpolation (R default)", "linear")
        opt.addWidget(self.q_percentiles)
        opt.addStretch()
        sl.addWidget(self.suggest_title)
        sl.addWidget(self.suggest_text)
        sl.addWidget(self.percentile_row)
        dl.addWidget(self.suggest)
        dl.addStretch(1)
        lay.addWidget(self.q_detail)
        lay.addStretch(1)
        self.q_detail.setVisible(False)
        footer.addLayout(nav(back=lambda: self.go(1), nxt=self._next_from_question,
                          next_text="Next: check assumptions"))
        return w

    def _choose_question(self, qid: str):
        self.question = qid
        self.q_detail.setVisible(True)
        self.describe_box.setVisible(qid == "describe")
        self.percentile_row.setVisible(qid == "describe")
        self.compare_panel.setVisible(qid == "compare")
        self.relate_panel.setVisible(qid == "relate")
        self.predict_panel.setVisible(qid == "predict")
        self.scale_panel.setVisible(qid == "scale")
        self._refresh_question()

    def _refresh_question(self):
        ds = self.session.dataset
        if ds is None or self.question is None:
            return
        if self.question in ("compare", "relate", "predict", "scale"):
            self._panel().set_dataset(ds)
            self._update_suggestion()
            return
        checked = set(self._question_vars()) if self.q_vars.count() else None
        self.q_vars.blockSignals(True)
        self.q_vars.clear()
        for v in ds.variables:
            it = QListWidgetItem(f"{v.display_name()}   [{v.measure}]")
            it.setData(Qt.UserRole, v.name)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            on = (v.name in checked) if checked is not None else v.measure == "scale"
            it.setCheckState(Qt.Checked if on else Qt.Unchecked)
            self.q_vars.addItem(it)
        self.q_vars.blockSignals(False)
        self._update_suggestion()

    def _question_vars(self) -> list[str]:
        return [self.q_vars.item(i).data(Qt.UserRole) for i in range(self.q_vars.count())
                if self.q_vars.item(i).checkState() == Qt.Checked]

    def _panel(self):
        return {"compare": self.compare_panel, "relate": self.relate_panel, "predict": self.predict_panel,
                "scale": self.scale_panel}[self.question]

    def _describe_split(self) -> tuple[list[str], list[str]]:
        """Ticked variables: (numbers to describe with means, categories to count)."""
        ds = self.session.dataset
        nums, cats = [], []
        for n in self._question_vars():
            v = ds.variable(n)
            (nums if v.type == "numeric" and v.measure == "scale" else cats).append(n)
        return nums, cats

    def _update_suggestion(self):
        if self.question in ("compare", "relate", "predict", "scale"):
            title, text = self._panel().summary()
            self.suggest_title.setText(title)
            self.suggest_text.setText(text)
            return
        nums, cats = self._describe_split()
        self.percentile_row.setVisible(bool(nums))
        parts = []
        if nums:
            parts.append(f"descriptive statistics for {len(nums)} numeric variable(s) (mean, SD, median, range, "
                         "skewness, kurtosis)")
        if cats:
            parts.append(f"frequency tables for {len(cats)} categorical variable(s) (counts and percentages)")
        self.suggest_title.setText("Suggested: " + (" and ".join(p.split(" for ")[0] for p in parts)
                                                    if parts else "descriptive statistics"))
        self.suggest_text.setText(("You will get " + "; and ".join(parts) + ", each with a sentence in plain "
                                   "words and a methods text.") if parts else "Tick at least one variable.")

    def current_specs(self) -> list[dict]:
        if self.question == "compare":
            s = self.compare_panel.spec()
            return [s] if s else []
        if self.question in ("relate", "predict", "scale"):
            s = self._panel().spec()
            return [s] if s else []
        if self.question != "describe" or self.session.dataset is None:
            return []
        nums, cats = self._describe_split()
        specs = []
        if nums:
            specs.append(analyses.get("descriptives").new_spec(
                {"variables": nums}, {"percentile_method": self.q_percentiles.currentData()}))
        if cats:
            specs.append(analyses.get("frequencies").new_spec({"variables": cats}))
        return specs

    def current_spec(self) -> dict | None:
        specs = self.current_specs()
        return specs[0] if specs else None

    def _next_from_question(self):
        if not self.current_specs():
            QMessageBox.information(self, APP_NAME, "Choose a question and at least one variable.")
            return
        self.go(3)

    # ------------------------------------------------------------------ 4 assumptions
    def _page_assumptions(self):
        w, lay, footer = page("Check assumptions", "Before the analysis runs, Xmetrica checks whether it fits your data.")
        self.checks_box = QVBoxLayout()
        holder = QWidget()
        holder.setLayout(self.checks_box)
        lay.addWidget(holder)
        lay.addStretch()
        row = nav(back=lambda: self.go(2), nxt=self.run_current, next_text="Run analysis", primary=True)
        self.run_button = row.next_button
        footer.addLayout(row)
        return w

    def _refresh_assumptions(self):
        while self.checks_box.count():
            it = self.checks_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                while it.layout().count():
                    sub = it.layout().takeAt(0)
                    if sub.widget():
                        sub.widget().deleteLater()
                it.layout().deleteLater()
        specs = self.current_specs()
        if not specs or self.session.dataset is None:
            self.checks_box.addWidget(QLabel("Choose a question and variables first (step 3)."))
            return
        try:
            for spec in specs:
                analyses.get(spec["analysis"]).check_spec(spec, self.session.dataset)
        except analyses.SpecError as e:
            self.checks_box.addWidget(QLabel(str(e)))
            return
        if any(analyses.get(s["analysis"]).needs_engine_for_checks for s in specs):
            waiting = QLabel("Checking the data...")
            self.checks_box.addWidget(waiting)
            self.run_button.setEnabled(False)

            def done(checks):
                waiting.deleteLater()
                self.run_button.setEnabled(True)
                self._show_checks(checks)

            def failed(msg):
                waiting.setText(f"The checks could not be computed: {msg}")
                self.run_button.setEnabled(True)

            start_worker(self, lambda cancel: [c for s in specs for c in self.session.check_assumptions(s, cancel)],
                         done, failed)
            return
        self._show_checks([c for s in specs for c in self.session.check_assumptions(s)])

    def _show_checks(self, checks):
        colors = {"ok": "#1d7a46", "warn": "#9a5b00", "info": "#2f6fdb"}
        marks = {"ok": "\u2713", "warn": "!", "info": "i"}
        for c in checks:
            lab = QLabel(f"<span style='color:{colors[c.status]}; font-weight:600'>{marks[c.status]}  "
                         f"{html.escape(c.title)}</span><br><span style='color:#5d6168'>{html.escape(c.text)}</span>")
            lab.setWordWrap(True)
            self.checks_box.addWidget(lab)
            if c.suggest:
                title = analyses.get(c.suggest["analysis"]).title
                btn = QPushButton(f"Run the {title} instead")
                btn.setObjectName("suggest")
                btn.clicked.connect(lambda _=False, sp=c.suggest: self.run_spec(sp))
                row = QHBoxLayout()
                row.addWidget(btn)
                row.addStretch()
                self.checks_box.addLayout(row)
        eng = engines.ENGINE_LABELS[self.session.engine_name]
        extra = ", checked with the second engine" if self.session.verify else ""
        info = QLabel(f"Engine: {eng}{extra} (change in Settings)")
        info.setObjectName("small")
        self.checks_box.addWidget(info)

    # ------------------------------------------------------------------ 5 results
    def _page_results(self):
        w, lay, footer = page("Results")
        self.result_view = QTextBrowser()
        self.result_view.setOpenLinks(False)
        self.result_view.anchorClicked.connect(self._result_link)
        self.shown_charts = []
        self.result_view.setMinimumHeight(200)
        lay.addWidget(self.result_view, 1)
        row = QHBoxLayout()
        cp = QPushButton("Copy")
        cp.clicked.connect(lambda: QGuiApplication.clipboard().setText(
            results.render_text(self.shown_item.result) if self.shown_item and self.shown_item.result else ""))
        row.addWidget(cp)
        self.score_button = QPushButton("Make the scale score...")
        self.score_button.setToolTip("A new variable: the mean or sum of these items for each case")
        self.score_button.clicked.connect(lambda: self.score_from_result())
        self.score_button.setVisible(False)
        row.addWidget(self.score_button)
        row.addStretch()
        new = QPushButton("New analysis")
        new.clicked.connect(lambda: self.go(2))
        rep = QPushButton("Next: report")
        rep.clicked.connect(lambda: self.go(5))
        row.addWidget(new)
        row.addWidget(rep)
        footer.addLayout(row)
        return w

    def show_item(self, item: PlanItem):
        self.shown_item = item
        self.score_button.setVisible(bool(item.result) and item.spec["analysis"] == "reliability")
        if item.result:
            imgs = []
            self.shown_charts = []
            if self.show_charts_action.isChecked():
                self.shown_charts = self.session.charts(item)
                doc = self.result_view.document()
                ratio = max(1.0, self.devicePixelRatioF())
                for i, c in enumerate(self.shown_charts):
                    url = f"chart{id(item)}_{i}.png"
                    doc.addResource(QTextDocument.ImageResource, QUrl(url), svg_to_image(c.svg, c.width * ratio,
                                                                                        c.height * ratio, ratio))
                    imgs.append({"src": url, "title": c.title, "width": c.width, "height": c.height,
                                 "save": f"xmetrica:savechart/{i}"})
            page_html = results.render_html(item.result, charts=imgs)
            if not self.session.is_current(item):
                page_html = page_html.replace("<body>", "<body><p class='warn'>The data in use have changed since this "
                                              "result was computed, so its charts are not shown. Run the analysis again "
                                              "to update it.</p>", 1)
            self.result_view.setHtml(page_html)
        else:
            self.result_view.setHtml(f"<p>Not run yet.</p><p>{item.error or ''}</p>")

    # ------------------------------------------------------------------ 6 report
    def _page_report(self):
        w, lay, footer = page("Report", "All results of the plan, a methods text for your paper and a script that "
                                "reproduces the analysis in the engine that computed it.")
        lab = QLabel("Methods text")
        lab.setObjectName("section")
        lay.addWidget(lab)
        self.methods_view = QTextEdit()
        self.methods_view.setReadOnly(True)
        self.methods_view.setMaximumHeight(120)
        lay.addWidget(self.methods_view)
        grid = QGridLayout()
        buttons = [("Export report...", self.export_report, "Results of the whole plan as a web page or text"),
                   ("Save script...", self.save_script,
                    "Code that reproduces the selected analysis without Xmetrica, in the language of the "
                    "engine that computed it"),
                   ("Save project...", self.save_project_as, "")]
        for i, (text, fn, tip) in enumerate(buttons):
            b = QPushButton(text)
            b.clicked.connect(fn)
            b.setToolTip(tip)
            grid.addWidget(b, 0, i)
        lay.addLayout(grid)
        self.report_view = QTextBrowser()
        self.report_view.setMinimumHeight(200)
        lay.addWidget(self.report_view, 1)
        return w

    def _refresh_report(self):
        self.methods_view.setPlainText(self.session.methods_text() or "Run an analysis first.")
        self.report_view.setHtml(self.session.report_html())

    # ------------------------------------------------------------------ plan panel
    def _plan_panel(self):
        w = QWidget()
        w.setObjectName("plan")
        w.setMinimumWidth(170)
        w.setMaximumWidth(320)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 14, 12, 12)
        lab = QLabel("Analysis plan")
        lab.setObjectName("section")
        lay.addWidget(lab)
        self.plan_list = QListWidget()
        self.plan_list.setObjectName("planList")
        self.plan_list.setWordWrap(True)
        self.plan_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.plan_list.itemClicked.connect(self._plan_clicked)
        lay.addWidget(self.plan_list, 1)
        rerun = QPushButton("Re-run all")
        rerun.clicked.connect(self.run_all)
        remove = QPushButton("Remove")
        remove.clicked.connect(self.remove_selected)
        row = QHBoxLayout()
        row.addWidget(rerun)
        row.addWidget(remove)
        lay.addLayout(row)
        self.engine_label = QLabel()
        self.engine_label.setObjectName("small")
        self.engine_label.setWordWrap(True)
        lay.addWidget(self.engine_label)
        return w

    def _refresh_plan(self):
        self.plan_list.clear()
        for i, item in enumerate(self.session.plan, 1):
            state = "" if item.result else ("  (failed)" if item.error else "  (not run)")
            it = QListWidgetItem(f"{i}  {item.title}{state}")
            it.setData(Qt.UserRole, item.id)
            self.plan_list.addItem(it)
        self._mark_steps()

    def _plan_clicked(self, it: QListWidgetItem):
        self.show_item(self.session.item(it.data(Qt.UserRole)))
        self.go(4)

    def remove_selected(self):
        it = self.plan_list.currentItem()
        if it is None:
            return
        self.session.remove(it.data(Qt.UserRole))
        self._refresh_plan()
        self._set_modified()

    # ================================================================== running
    def run_current(self):
        specs = self.current_specs()
        if not specs:
            self.go(2)
            return
        self.run_specs(specs)

    def run_specs(self, specs: list[dict]):
        """Several analyses one after the other (e.g. descriptives and frequencies)."""
        if not specs:
            return
        self.run_spec(specs[0], then=lambda: self.run_specs(specs[1:]))

    def run_spec(self, spec: dict, wait: bool = False, then=None):
        try:
            analyses.get(spec["analysis"]).check_spec(spec, self.session.dataset)
        except analyses.SpecError as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        item = self.session.add(spec)
        self._refresh_plan()
        self._busy(True, "Computing...")

        def done(_):
            self._busy(False)
            self._refresh_plan()
            self.show_item(item)
            self.go(4)
            note = "; ".join(item.result.get("notes", [])) if item.result else ""
            self.statusBar().showMessage(note or "Done.", 8000)
            self._set_modified()
            if then:
                then()

        def failed(msg):
            self._busy(False)
            self._refresh_plan()
            log.warning("analysis failed: %s", msg)
            QMessageBox.warning(self, APP_NAME, f"The analysis could not be computed.\n\n{msg}")

        t, _w = start_worker(self, lambda cancel: self.session.run_item(item, cancel), done, failed)
        if wait:   # used by the self-test: keep the event loop going until the thread ends
            import time
            while t.isRunning():
                QGuiApplication.processEvents()
                time.sleep(0.01)
            QGuiApplication.processEvents()

    def run_all(self):
        if not self.session.plan:
            return
        self._busy(True, "Re-running the plan...")

        def done(_):
            self._busy(False)
            self._refresh_plan()
            failed = [i for i in self.session.plan if i.error]
            self.statusBar().showMessage(f"{len(failed)} analysis(es) failed." if failed else "Plan re-run.", 8000)
            if self.shown_item:
                self.show_item(self.shown_item)
            self._set_modified()

        t, _w = start_worker(self, lambda cancel: self.session.run_all(cancel), done,
                             lambda msg: (self._busy(False), QMessageBox.warning(self, APP_NAME, msg)))

    def _busy(self, on: bool, text: str = ""):
        self.run_button.setEnabled(not on)
        if on:
            self.statusBar().showMessage(text)
            QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        else:
            QGuiApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()

    # ================================================================== menus
    def _build_menus(self):
        mb = self.menuBar()
        m = mb.addMenu("&File")
        self._act(m, "New project", self.new_project, QKeySequence.New)
        self._act(m, "Open project...", self.open_project_dialog, QKeySequence.Open)
        self._act(m, "Open data...", self.open_data_dialog, "Ctrl+D")
        m.addSeparator()
        self._act(m, "Save project", self.save_project, QKeySequence.Save)
        self._act(m, "Save project as...", self.save_project_as, QKeySequence.SaveAs)
        self._act(m, "Export report...", self.export_report, "Ctrl+E")
        self._act(m, "Save data as...", self.save_data_as)
        m.addSeparator()
        self._act(m, "Exit", self.close, QKeySequence.Quit)
        t = mb.addMenu("&Transform")
        for kind, text in TRANSFORM_TITLES.items():
            self._act(t, text, lambda _=False, k=kind: self.add_transform(k))
        a = mb.addMenu("&Analyze")
        self._act(a, "Descriptive statistics...", self.free_descriptives)
        self._act(a, "Frequencies...", self.free_frequencies)
        self._act(a, "Cross table and chi-square...", self.free_crosstab)
        self._act(a, "Correlations...", self.free_correlation)
        self._act(a, "Linear or logistic regression...", self.free_regression)
        self._act(a, "Scale reliability...", self.free_reliability)
        cm = a.addMenu("Compare means")
        for kid, title, _hint in KINDS:
            if kid != "friedman":
                self._act(cm, analyses.get(kid).title + "...", lambda _=False, k=kid: self.free_compare(k))
        nm = a.addMenu("Rank-based (non-parametric) tests")
        for kid in ("mannwhitney", "wilcoxon_paired", "wilcoxon_one", "kruskal", "friedman"):
            self._act(nm, analyses.get(kid).title + "...", lambda _=False, k=kid: self.free_compare(k))
        for qid, text in COMING.items():
            act = a.addAction(f"{QUESTIONS[qid][0]}: {text}")
            act.setEnabled(False)
        s = mb.addMenu("&Settings")
        em = s.addMenu("Engine")
        self.engine_group = QActionGroup(self)
        self.engine_actions = {}
        for name, label in engines.ENGINE_LABELS.items():
            act = em.addAction(label)
            act.setCheckable(True)
            act.setChecked(name == self.session.engine_name)
            act.triggered.connect(lambda _=False, n=name: self.set_engine(n))
            self.engine_group.addAction(act)
            self.engine_actions[name] = act
        self.verify_action = s.addAction("Check every result with both engines (R and Python)")
        self.verify_action.setCheckable(True)
        self.verify_action.setChecked(self.session.verify)
        self.verify_action.setToolTip("Each analysis is computed twice and the numbers are compared. Takes a little longer.")
        self.verify_action.toggled.connect(self.set_verify)
        self.show_charts_action = s.addAction("Show charts with the results")
        self.show_charts_action.setCheckable(True)
        self.show_charts_action.setChecked(self.settings.value("show_charts", True, type=bool))
        self.show_charts_action.toggled.connect(self.set_show_charts)
        s.addSeparator()
        self._act(s, "Path to R...", self.choose_rscript)
        h = mb.addMenu("&Help")
        self.guide_action = self._act(h, "User guide", lambda: self.show_guide(),   # not the "checked" flag as page
                                      QKeySequence.HelpContents)
        self._act(h, "Save the user guide as PDF...", self.save_manual_pdf)
        h.addSeparator()
        self._act(h, "Analyses and engines", self.show_catalog)
        self._act(h, "Check engines (self-test)", self.run_selftest)
        self._act(h, "Validation report...", self.validation_report)
        self._act(h, "How to cite...", self.how_to_cite)
        self._act(h, f"About {APP_NAME}", self.about)

    def _act(self, menu, text, fn, shortcut=None) -> QAction:
        act = menu.addAction(text)
        act.triggered.connect(fn)
        if shortcut:
            act.setShortcut(shortcut)
        return act

    def set_engine(self, name: str):
        self.session.engine_name = name
        self.settings.setValue("engine", name)
        self._update_engine_status()
        self._set_modified()

    def _verify_setting(self) -> bool:
        return str(self.settings.value("verify", "false")).lower() in ("true", "1")

    def set_verify(self, on: bool):
        self.session.verify = on
        self.settings.setValue("verify", on)
        self._update_engine_status()
        self._set_modified()

    def _update_engine_status(self):
        name = self.session.engine_name
        ok, msg = engines.get_engine(name).available()
        text = f"Engine: {engines.ENGINE_LABELS[name]}"
        if not ok:
            text += f" - not found. {msg}"
        if self.session.verify:
            text += "\nEvery result is checked with both engines."
        if hasattr(self, "verify_action"):
            self.verify_action.blockSignals(True)
            self.verify_action.setChecked(self.session.verify)
            self.verify_action.blockSignals(False)
        self.engine_label.setText(text)
        if name in getattr(self, "engine_actions", {}):
            self.engine_actions[name].setChecked(True)

    def choose_rscript(self):
        path, _ = QFileDialog.getOpenFileName(self, "Where is Rscript?", "", "Rscript (Rscript.exe Rscript);;All files (*)")
        if path:
            self.settings.setValue("rscript", path)
            engines.set_rscript(path)
            self._update_engine_status()

    def free_descriptives(self):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, "Open a data file first.")
            return
        combo = QComboBox()
        combo.addItem("Percentiles: weighted average at (n+1)p", "weighted")
        combo.addItem("Percentiles: linear interpolation (R default)", "linear")
        dlg = VariablePicker(self, "Descriptive statistics", ds, ("scale", "ordinal"), extra=combo)
        if dlg.exec() and dlg.chosen():
            self.run_spec(analyses.get("descriptives").new_spec({"variables": dlg.chosen()},
                                                                {"percentile_method": combo.currentData()}))

    def free_frequencies(self):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, "Open a data file first.")
            return
        dlg = VariablePicker(self, "Frequencies", ds, ("nominal", "ordinal", "scale"), include_text=True)
        if dlg.exec() and dlg.chosen():
            self.run_spec(analyses.get("frequencies").new_spec({"variables": dlg.chosen()}))

    def free_crosstab(self):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, "Open a data file first.")
            return
        dlg = RelateDialog(self, ds, "crosstab")
        if dlg.exec():
            self.run_spec(dlg.panel.spec())

    def free_regression(self):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, "Open a data file first.")
            return
        dlg = PredictDialog(self, ds)
        if dlg.exec():
            self.run_spec(dlg.panel.spec())

    def free_reliability(self):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, "Open a data file first.")
            return
        dlg = ReliabilityDialog(self, ds)
        if dlg.exec():
            self.run_spec(dlg.panel.spec())

    def score_from_result(self):
        """After a reliability analysis: the Scale score dialog with the same items ticked."""
        item = self.shown_item
        if item is None or item.spec["analysis"] != "reliability" or self.session.dataset is None:
            return
        self.add_transform("scale", items=[n for n in item.spec["roles"]["items"] if n in self.session.dataset])

    def free_correlation(self):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, "Open a data file first.")
            return
        dlg = RelateDialog(self, ds, "correlation")
        if dlg.exec():
            self.run_spec(dlg.panel.spec())

    def free_compare(self, kind: str):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, "Open a data file first.")
            return
        dlg = CompareDialog(self, ds, kind)
        if dlg.exec():
            self.run_spec(dlg.panel.spec())

    # ================================================================== files
    def open_data_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open data", self._last_dir(), FILE_FILTER)
        if path:
            self.open_data(path)

    def open_data(self, path: str):
        if self.session.dataset is not None and self.session.plan and not self._confirm(
                "Open other data? The analysis plan stays, but its variables must exist in the new data."):
            return
        try:
            self.session.open_data(path)
        except DataError as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        self.settings.setValue("last_dir", os.path.dirname(path))
        self._data_loaded()
        self._set_modified()

    def _data_loaded(self):
        ds = self.session.dataset
        self.data_model.set_dataset(ds)
        self.data_view.horizontalHeader().setResizeContentsPrecision(200)
        self.data_view.resizeColumnsToContents()
        self.var_table.set_dataset(ds)
        self._refresh_steps()
        if ds is not None:
            sel = f" (selected from {self.session.base.n_cases})" if ds.source.get("filters") and self.session.base else ""
            self.data_info.setText(f"{os.path.basename(ds.source.get('file', ''))}  -  "
                                   f"{ds.n_cases} cases{sel}, {len(ds.variables)} variables")
        self.q_vars.clear()
        self.compare_panel.set_dataset(ds)
        self.relate_panel.set_dataset(ds)
        self.predict_panel.set_dataset(ds)
        self.scale_panel.set_dataset(ds)
        if self.shown_item in self.session.plan:
            self.show_item(self.shown_item)          # says so if its result is from other data
        self._mark_steps()

    def new_project(self):
        if not self._maybe_save():
            return
        self.session = Session(engine=self.session.engine_name, verify=self._verify_setting())
        self.question = None
        self.shown_item = None
        self.q_group.setExclusive(False)
        for c in self.q_cards.values():
            c.setChecked(False)
        self.q_group.setExclusive(True)
        self.q_detail.setVisible(False)
        self._data_loaded()
        self.data_info.setText("No data yet.")
        self.result_view.clear()
        self._refresh_plan()
        self.modified = False
        self._update_title()
        self.go(0)

    def open_project_dialog(self):
        if not self._maybe_save():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open project", self._last_dir(),
                                              f"Xmetrica project (*{EXTENSION});;All files (*)")
        if path:
            self.open_project(path)

    def open_project(self, path: str):
        data_file = None
        while True:
            try:
                self.session = Session.load(path, data_file=data_file)
                break
            except DataFileMissing as e:
                if QMessageBox.question(self, APP_NAME, f"{e}\n\nDo you want to locate the data file?") != QMessageBox.Yes:
                    return
                start = os.path.dirname(path)
                data_file, _ = QFileDialog.getOpenFileName(
                    self, f"Where is {os.path.basename(e.path)}?", start, FILE_FILTER)
                if not data_file:
                    return
            except (ProjectError, DataError) as e:
                QMessageBox.warning(self, APP_NAME, str(e))
                return
        self.settings.setValue("last_dir", os.path.dirname(path))
        self._data_loaded()
        self._refresh_plan()
        self._update_engine_status()
        self.modified = bool(data_file)   # the new place of the data file must be saved
        self._update_title()
        if self.session.data_warning:
            QMessageBox.information(self, APP_NAME, self.session.data_warning)
        if self.session.plan:
            self.show_item(self.session.plan[-1])
            self.go(4)
        else:
            self.go(0)

    def save_project(self) -> bool:
        if not self.session.path:
            return self.save_project_as()
        return self._save(self.session.path)

    def save_project_as(self) -> bool:
        start = self.session.path or os.path.join(self._last_dir(), "analysis" + EXTENSION)
        path, _ = QFileDialog.getSaveFileName(self, "Save project", start, f"Xmetrica project (*{EXTENSION})")
        return self._save(path) if path else False

    def _save(self, path: str) -> bool:
        try:
            self.session.save(path)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Could not save: {e}")
            return False
        self.modified = False
        self._update_title()
        self.statusBar().showMessage(f"Saved {self.session.path}", 5000)
        return True

    def export_report(self):
        if not any(i.result for i in self.session.plan):
            QMessageBox.information(self, APP_NAME, "There are no results yet.")
            return
        filters = {"Word document, APA 7 (*.docx)": ".docx", "Excel workbook (*.xlsx)": ".xlsx",
                   "Web page (*.html)": ".html", "Text (*.txt)": ".txt"}
        path, flt = QFileDialog.getSaveFileName(self, "Export report", os.path.join(self._last_dir(), "report.docx"),
                                                ";;".join(filters))
        if not path:
            return
        ext = os.path.splitext(path)[1].lower()
        if ext not in filters.values():
            ext = filters.get(flt, ".docx")
            path += ext
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if ext == ".docx":
                n = self.session.report_docx(path, png=png_bytes, with_charts=self.show_charts_action.isChecked())
                what = f"{n['tables']} tables, {n['figures']} figures"
            elif ext == ".xlsx":
                n = self.session.report_xlsx(path)
                what = f"{n['sheets']} sheets, {n['tables']} tables"
            else:
                text = self.session.report_text() if ext == ".txt" else self.session.report_html(
                    with_charts=self.show_charts_action.isChecked())
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
                what = ""
        except (OSError, PermissionError) as e:
            QMessageBox.warning(self, APP_NAME, f"Could not write {path}: {e}\n\nIs the file open in another program?")
            return
        finally:
            QGuiApplication.restoreOverrideCursor()
        self.settings.setValue("last_dir", os.path.dirname(path))
        self.statusBar().showMessage(f"Report written to {path}" + (f" ({what})" if what else ""), 8000)

    def save_data_as(self):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, "Open a data file first.")
            return
        base = os.path.splitext(os.path.basename(ds.source.get("file", "") or "data"))[0]
        suffix = "_transformed" if self.session.steps else ""
        filters = {"CSV, comma-separated (*.csv)": ".csv", "Excel workbook (*.xlsx)": ".xlsx"}
        path, flt = QFileDialog.getSaveFileName(self, "Save data as", os.path.join(self._last_dir(),
                                                base + suffix + ".csv"), ";;".join(filters))
        if not path:
            return
        ext = os.path.splitext(path)[1].lower()
        if ext not in filters.values():
            path += filters.get(flt, ".csv")
        src = ds.source.get("file")
        if src and os.path.abspath(src) == os.path.abspath(path):
            QMessageBox.warning(self, APP_NAME, "Choose another name: the original data file is never overwritten.")
            return
        try:
            n = self.session.save_data(path)
        except (OSError, PermissionError) as e:
            QMessageBox.warning(self, APP_NAME, f"Could not write {path}: {e}\n\nIs the file open in another program?")
            return
        self.settings.setValue("last_dir", os.path.dirname(path))
        self.statusBar().showMessage(f"Data saved to {path} ({n['cases']} cases, {n['variables']} variables; "
                                     "missing-value codes written as empty cells)", 8000)

    def set_show_charts(self, on: bool):
        self.settings.setValue("show_charts", on)
        if self.shown_item is not None:
            self.show_item(self.shown_item)

    def _result_link(self, url: QUrl):
        if url.scheme() == "xmetrica" and url.path().startswith("savechart/"):
            self.save_chart(int(url.path().split("/")[1]))
        elif url.scheme() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)

    def save_chart(self, index: int):
        if not 0 <= index < len(self.shown_charts):
            return
        c = self.shown_charts[index]
        name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in c.title)[:60] or "chart"
        path, _ = QFileDialog.getSaveFileName(self, "Save chart", os.path.join(self._last_dir(), name + ".png"),
                                              "PNG image (*.png)")
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        if save_png(c.svg, c.width, c.height, path):
            self.statusBar().showMessage(f"Chart saved: {path} (300 dpi)", 5000)
        else:
            QMessageBox.warning(self, APP_NAME, f"Could not save {path}.")

    def save_script(self):
        item = self.shown_item or (self.session.plan[-1] if self.session.plan else None)
        langs = self.session.script_languages(item) if item else []
        if not langs:
            QMessageBox.information(self, APP_NAME, "Run an analysis first.")
            return
        try:
            self.session.script(item, langs[0])
        except analyses.SpecError as e:          # e.g. the result is from other data
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        language = langs[0]
        if len(langs) > 1:   # checked with both engines: both scripts are available
            box = QMessageBox(self)
            box.setWindowTitle("Save script")
            box.setText("This analysis was computed with R and with Python. Which script?")
            buttons = {box.addButton(engines.ENGINE_LABELS[n], QMessageBox.AcceptRole): n for n in langs}
            box.addButton(QMessageBox.Cancel)
            box.exec()
            if box.clickedButton() not in buttons:
                return
            language = buttons[box.clickedButton()]
        ext = ".R" if language == "r" else ".py"
        path, _ = QFileDialog.getSaveFileName(self, "Save script", os.path.join(self._last_dir(), f"{item.spec['analysis']}{ext}"),
                                              f"Script (*{ext})")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.session.script(item, language))
            self.statusBar().showMessage(f"Script written to {path}", 5000)

    # ================================================================== misc
    def _last_dir(self) -> str:
        """The folder used last; never the program's own folder (the example data are there)."""
        last = str(self.settings.value("last_dir", "") or "")
        own = [examples_dir()] + ([app_base_dir()] if getattr(sys, "frozen", False) else [])
        if os.path.isdir(last) and not any(is_inside(last, d) for d in own):
            return last
        docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        return docs if docs and os.path.isdir(docs) else os.path.expanduser("~")

    def _set_modified(self):
        self.modified = True
        self._update_title()

    def _update_title(self):
        name = os.path.basename(self.session.path) if self.session.path else "Untitled"
        self.setWindowTitle(f"{'*' if self.modified else ''}{name} - {APP_NAME}")

    def _confirm(self, text: str) -> bool:
        return QMessageBox.question(self, APP_NAME, text) == QMessageBox.Yes

    def _maybe_save(self) -> bool:
        if not self.modified:
            return True
        r = QMessageBox.question(self, APP_NAME, "Save changes to the project?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.save_project()
        return r == QMessageBox.Discard

    def closeEvent(self, e):
        if self._maybe_save():
            self.settings.setValue("geometry", self.saveGeometry())
            stop_all_workers()
            e.accept()
        else:
            e.ignore()

    def show_guide(self, page: str = "index.md"):
        from .help import GuideDialog
        if getattr(self, "_guide", None) is None:
            self._guide = GuideDialog(self, page)
        else:
            self._guide.open_page(page)
        self._guide.show()
        self._guide.raise_()

    def save_manual_pdf(self):
        from ..manual import write_pdf
        path, _ = QFileDialog.getSaveFileName(self, "Save the user guide as PDF",
                                              os.path.join(self._last_dir(), "Xmetrica-user-guide.pdf"), "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            n = write_pdf(path)
        except (OSError, FileNotFoundError) as e:
            QMessageBox.warning(self, APP_NAME, f"Could not write {path}: {e}")
            return
        self.statusBar().showMessage(f"User guide saved to {path} ({n} pages)", 8000)

    def show_catalog(self):
        from PySide6.QtWidgets import QDialog, QDialogButtonBox
        from ..catalog import markdown
        dlg = QDialog(self)
        dlg.setWindowTitle("Analyses and engines")
        dlg.resize(820, 640)
        lay = QVBoxLayout(dlg)
        view = QTextBrowser()
        view.setOpenExternalLinks(True)
        view.setMarkdown(markdown(for_program=True))
        lay.addWidget(view)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.exec()

    def validation_report(self):
        """Published reference values and R = Python, computed now on this computer, saved as PDF."""
        path, _ = QFileDialog.getSaveFileName(self, "Validation report",
                                              os.path.join(self._last_dir(), "Xmetrica-validation-report.pdf"),
                                              "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        from ..manual import write_pdf
        from ..validation import build_report

        def progress(text):
            self.statusBar().showMessage(f"Validation report: {text}...")
            QGuiApplication.processEvents()
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok, md = build_report(progress)
            write_pdf(path, md, title="Xmetrica validation report")
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Could not write {path}: {e}")
            return
        finally:
            QGuiApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
        QMessageBox.information(self, APP_NAME, ("All checks passed. " if ok else
                                                 "Some checks FAILED - see the report. ") + f"The report is in {path}.")

    def run_selftest(self):
        from ..selftest import run_selftest
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok, report = run_selftest()
        finally:
            QGuiApplication.restoreOverrideCursor()
        box = QMessageBox(self)
        box.setWindowTitle("Self-test")
        box.setIcon(QMessageBox.Information if ok else QMessageBox.Warning)
        box.setText("All checks passed." if ok else "Some checks failed.")
        box.setDetailedText(report)
        box.exec()

    def how_to_cite(self):
        from .help import CitationDialog
        dlg = CitationDialog(self)
        dlg.exec()
        dlg.deleteLater()

    def about(self):
        QMessageBox.about(self, f"About {APP_NAME}",
                          f"<b>{APP_NAME} {__version__}</b><br>Statistics for students and researchers, "
                          "with R and Python engines.<br><br>Copyright &copy; 2026 Tihomir Veselinović<br>"
                          "Free software under the GNU General Public License v3.<br>"
                          "Engines: R (R Core Team) and Python (NumPy, SciPy, statsmodels).")
