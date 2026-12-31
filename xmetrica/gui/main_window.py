"""The main window: the guided steps and, below them, the analysis plan on the left; the current step in the
rest of the window. The Analyze menu is the free mode for users who know which analysis they want.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import QSettings, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication, QIcon, QKeySequence
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
                               QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QScrollArea, QSizePolicy, QSplitter, QStackedWidget, QTableView,
                               QVBoxLayout, QWidget)

from .. import APP_NAME, analyses, engines
from ..analyses import QUESTIONS
from ..applog import get_logger
from ..core import PlanItem, Session
from ..data import FILE_FILTER, DataError
from ..i18n import N_, ntr, tr
from ..paths import app_base_dir, examples_dir, is_inside, resource_path
from ..project import EXTENSION, DataFileMissing, ProjectError
from ..transform import TransformError, answers_of, describe as describe_step, likely_answers
from .compare import KINDS, CompareDialog, ComparePanel
from .chartimg import png_bytes
from .levels import LevelDialog
from .quiet import QComboBox
from .predict import PredictDialog, PredictPanel
from .transform_dialogs import DIALOGS as TRANSFORM_DIALOGS, TITLES as TRANSFORM_TITLES
from .preferences import Preferences
from .results_page import ResultsAndReport
from .relate import RelateDialog, RelatePanel
from .scale import ReliabilityDialog, ScalePanel
from .help_menu import HelpCommands
from .icons import icon, pixmap
from .start import StartPanel, forget, recent, remember
from .style import GAP, MARGIN
from .widgets import (Card, DataModel, Notice, SearchList, StepDelegate, VariablePicker, VariablesTable, action_button, make_primary, plan_title, release_after,
                      short_name, start_worker, stop_all_workers, variable_text)

log = get_logger()
STEPS = [N_("Data"), N_("Variables"), N_("Question"), N_("Assumptions"), N_("Results"), N_("Report")]
STEP_ICONS = ["table", "list-details", "help-circle", "checklist", "chart-dots", "file-text"]
QUESTION_ICONS = {"describe": "chart-histogram", "compare": "users", "relate": "arrows-exchange",
                  "predict": "trending-up", "scale": "list-check"}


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
    lay.setContentsMargins(MARGIN, 22, MARGIN, 8)
    lay.setSpacing(GAP)
    scroll.setWidget(content)
    outer.addWidget(scroll, 1)
    footer = QVBoxLayout()
    footer.setContentsMargins(MARGIN, 8, MARGIN, 14)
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


def nav(back=None, nxt=None, next_text: str = "", shape: str = "arrow-right") -> QHBoxLayout:
    """The bottom row of a page: back on the left, the way on (the main button of the page) on the right."""
    row = QHBoxLayout()
    row.setSpacing(GAP)
    if back:
        row.addWidget(action_button(tr("Back"), "arrow-left", back))
    row.addStretch()
    if nxt:
        n = action_button(next_text, shape, nxt, primary=True, icon_right=shape == "arrow-right")
        row.addWidget(n)
        row.next_button = n  # type: ignore[attr-defined]
    return row


def section(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("section")
    lab.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
    return lab


class MainWindow(HelpCommands, ResultsAndReport, Preferences, QMainWindow):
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
        self._shortcuts()
        self._update_engine_status()
        self._refresh_plan()
        self._refresh_recent()
        self._data_loaded()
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
        self.steps.setIconSize(QSize(18, 18))
        self.steps.setItemDelegate(StepDelegate(self.steps))
        for i, s in enumerate(STEPS):
            self.steps.addItem(QListWidgetItem(icon(STEP_ICONS[i], "soft", "accent"), f"{i + 1}  {tr(s)}"))
        self.steps.currentRowChanged.connect(self._step_clicked)
        self.stack = QStackedWidget()
        for build in (self._page_data, self._page_variables, self._page_question,
                      self._page_assumptions, self._page_results, self._page_report):
            self.stack.addWidget(build())
        split.addWidget(self._side())
        split.addWidget(self.stack)
        split.setSizes([236, 1000])
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        self.setCentralWidget(split)
        self.notice = Notice(self)

    def statusBar(self):
        return self.notice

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
            QTimer.singleShot(0, self._back_to_first_step)      # after the list has dealt with the click
            self.statusBar().showMessage(tr("Open a data file first."), 4000)
            return
        self.stack.setCurrentIndex(index)
        self._on_enter(index)

    def _back_to_first_step(self):
        self.steps.blockSignals(True)
        self.steps.setCurrentRow(self.stack.currentIndex())
        self.steps.blockSignals(False)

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
        for i, on in enumerate(done):
            self.steps.item(i).setData(StepDelegate.DONE, on)
            self.steps.item(i).setToolTip(tr("Done") if on else "")
        # one main button on the first page: opening data, then going on
        make_primary(self.open_button, not has_data)
        make_primary(self.next_from_data, has_data)
        self.next_from_data.setVisible(has_data)

    # ------------------------------------------------------------------ 1 data
    def _page_data(self):
        w, lay, footer = page(tr("Data"), tr("Open your data: CSV or text, Excel, SPSS (.sav) or Stata (.dta). "
                              "Xmetrica never changes the original file."))
        row = QHBoxLayout()
        self.open_button = action_button(tr("Open data file..."), "folder-open", self.open_data_dialog, primary=True)
        row.addWidget(self.open_button)
        row.addWidget(action_button(tr("Open example data"), "table",
                                    lambda: self.open_data(os.path.join(examples_dir(), "students.sav"))))
        self.project_button = action_button(tr("Open project..."), "chart-dots", self.open_project_dialog)
        row.addWidget(self.project_button)
        row.addStretch()
        lay.addLayout(row)
        self.start = StartPanel(self.settings)
        self.start.chosen.connect(self.open_recent)
        self.start.cleared.connect(self._refresh_recent)
        self.start.guide.connect(self.show_guide)
        lay.addWidget(self.start, 1)
        self.data_info = QLabel()
        self.data_info.setObjectName("section")
        lay.addWidget(self.data_info)
        self.data_model = DataModel()
        self.data_view = QTableView()
        self.data_view.setModel(self.data_model)
        self.data_view.verticalHeader().setDefaultSectionSize(30)
        self.data_view.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.data_view.setMinimumHeight(160)
        lay.addWidget(self.data_view, 1)
        row = nav(nxt=self._next_from_data, next_text=tr("Next: check variables"))
        self.next_from_data = row.next_button
        footer.addLayout(row)
        return w

    def open_recent(self, path: str):
        """A project or a data file from the list on the first page or in the File menu."""
        if not os.path.isfile(path):
            QMessageBox.information(self, APP_NAME, tr("{path} is not there any more. It is taken off the list.", path=path))
            forget(self.settings, path)
            self._refresh_recent()
        elif path.lower().endswith(EXTENSION):
            if self._maybe_save():
                self.open_project(path)
        else:
            self.open_data(path)

    def _refresh_recent(self, path: str | None = None):
        if path:
            remember(self.settings, path)
        self.start.refresh()
        for act in self.recent_menu.actions():        # not clear(): the command may be the one running now
            self.recent_menu.removeAction(act)
            act.deleteLater()
        for p in recent(self.settings):
            act = self.recent_menu.addAction(os.path.basename(p).replace("&", "&&"))
            act.setToolTip(p)
            act.triggered.connect(lambda _=False, p=p: self.open_recent(p))
        self.recent_menu.setEnabled(not self.recent_menu.isEmpty())

    def _next_from_data(self):
        if self.session.dataset is None:
            QMessageBox.information(self, APP_NAME, tr("Open a data file first."))
            return
        self.go(1)

    # ------------------------------------------------------------------ 2 variables
    def _page_variables(self):
        w, lay, footer = page(tr("Variables"), tr("Check how each variable is measured - it decides which analyses fit. "
                                   "Nominal = categories (faculty, gender), ordinal = ordered categories "
                                   "(agreement 1-5), scale = numbers you can average (age, score). "
                                   "Labels and missing-value codes can be edited here."))
        self.answers_box = QFrame()
        self.answers_box.setObjectName("suggest")
        bl = QHBoxLayout(self.answers_box)
        bl.setContentsMargins(16, 10, 16, 10)
        self.answers_text = QLabel()
        self.answers_text.setWordWrap(True)
        bl.addWidget(self.answers_text, 1)
        bl.addWidget(action_button(tr("Turn into numbers..."), "pencil", lambda: self.add_transform("answers")))
        self.answers_box.setVisible(False)
        self.level_box = QFrame()
        self.level_box.setObjectName("suggest")
        bl = QHBoxLayout(self.level_box)
        bl.setContentsMargins(16, 10, 16, 10)
        self.level_text = QLabel()
        self.level_text.setWordWrap(True)
        bl.addWidget(self.level_text, 1)
        self.level_button = action_button(tr("Answer..."), "pencil", self.ask_levels)
        bl.addWidget(self.level_button)
        self.level_box.setVisible(False)
        self.var_table = VariablesTable()
        self.var_table.changed.connect(self._variable_changed)
        lay.addWidget(self.var_table, 1)
        lay.addWidget(self.level_box)
        lay.addWidget(self.answers_box)
        lay.addWidget(section(tr("Transformations")))
        why = QLabel(tr("Applied in this order. The data file itself is not changed."))
        why.setObjectName("small")
        lay.addWidget(why)
        self.steps_list = QListWidget()
        self.steps_list.setMaximumHeight(110)
        self.steps_list.itemDoubleClicked.connect(lambda _: self.edit_step())
        lay.addWidget(self.steps_list)
        row = QHBoxLayout()
        add = action_button(tr("Add a transformation"), "plus")
        menu = QMenu(add)
        for kind, text in TRANSFORM_TITLES.items():
            menu.addAction(tr(text), lambda k=kind: self.add_transform(k))
        add.setObjectName("menu")
        add.setMenu(menu)
        release_after(menu, add)
        self.edit_step_button = action_button(tr("Change..."), "pencil", self.edit_step)
        self.remove_step_button = action_button(tr("Remove"), "trash", self.remove_step)
        row.addWidget(add)
        row.addWidget(self.edit_step_button)
        row.addWidget(self.remove_step_button)
        row.addStretch()
        lay.addLayout(row)
        footer.addLayout(nav(back=lambda: self.go(0), nxt=lambda: self.go(2), next_text=tr("Next: your question")))
        return w

    # ------------------------------------------------------------------ transformations
    def add_transform(self, kind: str, items: list[str] | None = None, start: dict | None = None):
        if self.session.dataset is None:
            QMessageBox.information(self, APP_NAME, tr("Open a data file first."))
            return
        dlg = TRANSFORM_DIALOGS[kind](self, self.session.dataset)
        if items:
            dlg.choose(items)
        if start:
            dlg.load(start)
        if not dlg.exec() or dlg.result_step is None:
            return
        try:
            self.session.add_step(dlg.result_step)
        except TransformError as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        self._steps_changed(tr("Added: {step}", step=describe_step(dlg.result_step)))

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
            QMessageBox.warning(self, APP_NAME, tr("The change does not fit the transformations after it:\n{e}", e=e))
            return
        self._steps_changed(tr("Changed: {step}", step=describe_step(dlg.result_step)))
        self.steps_list.setCurrentRow(row)

    def remove_step(self):
        row = self.steps_list.currentRow()
        if not 0 <= row < len(self.session.steps):
            return
        try:
            self.session.remove_step(row)
        except TransformError as e:
            QMessageBox.warning(self, APP_NAME, tr("This transformation is needed by a later one:\n{e}", e=e))
            return
        self._steps_changed(tr("Transformation removed."))

    def _steps_changed(self, message: str):
        self._data_loaded()
        self._set_modified()
        if any(i.result and not self.session.is_current(i) for i in self.session.plan):
            message = message.rstrip(".") + ". " + tr("Re-run the plan to update the results.")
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

    def _refresh_levels(self):
        """The question under the table while the measure of some variables is only a guess."""
        ds = self.session.dataset
        texts = likely_answers(ds, every=True) if ds is not None else []
        self.answers_box.setVisible(bool(texts))
        if texts:
            self.answers_text.setText(ntr("{n} variable has answers as text, e.g. \"{answer}\". As numbers they can be analysed.",
                                          "{n} variables have answers as text, e.g. \"{answer}\". As numbers they can be analysed.",
                                          len(texts), answer=answers_of(ds, texts[:1])[-1]))
        names = [v.name for v in ds.variables if v.guessed] if ds is not None else []
        self.level_box.setVisible(bool(names))
        if names:
            shown = ", ".join(short_name(n) for n in names[:4]) + (" ..." if len(names) > 4 else "")
            self.level_text.setText(ntr("{n} variable has few whole numbers ({names}). Is it a category, a rating or a number?",
                                        "{n} variables have few whole numbers ({names}). Are they categories, ratings or numbers?",
                                        len(names), names=shown))

    def ask_levels(self, names: list[str] | None = None):
        ds = self.session.dataset
        names = names or [v.name for v in ds.variables if v.guessed]
        dlg = LevelDialog(self, ds, names)
        if not dlg.exec():
            return
        self.apply_levels(dlg.answers())

    def apply_levels(self, answers: dict[str, str]):
        if not answers:
            return
        for name, level in answers.items():
            var = self.session.dataset.variable(name)
            var.measure, var.guessed = level, False
            self.session.update_variable(var)
        self.var_table.set_dataset(self.session.dataset)
        self.data_model.set_dataset(self.session.dataset)
        self._refresh_levels()
        self._set_modified()

    def _variable_changed(self, var):
        self._refresh_levels()
        self.session.update_variable(var)
        self.data_model.set_dataset(self.session.dataset)
        self._set_modified()

    # ------------------------------------------------------------------ 3 question
    def _page_question(self):
        w, lay, footer = page(tr("What do you want to find out?"))
        grid = QGridLayout()
        grid.setSpacing(10)
        self.q_group = QButtonGroup(self)
        self.q_group.setExclusive(True)
        self.q_cards = {}
        for qid, (title, sub) in QUESTIONS.items():
            card = Card(tr(title), tr(sub), QUESTION_ICONS.get(qid, "calculator"))
            card.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            self.q_group.addButton(card)
            card.clicked.connect(lambda _=False, q=qid: self._choose_question(q))
            self.q_cards[qid] = card
        self.q_grid = grid
        self._lay_cards(False)
        lay.addLayout(grid)
        self.q_detail = QWidget()
        dl = QVBoxLayout(self.q_detail)
        dl.setContentsMargins(0, 6, 0, 0)
        self.describe_box = QWidget()
        dbl = QVBoxLayout(self.describe_box)
        dbl.setContentsMargins(0, 0, 0, 0)
        dbl.addWidget(section(tr("Which variables?")))
        self.q_vars = QListWidget()
        self.q_vars.setMinimumHeight(90)
        self.q_vars.itemChanged.connect(lambda _: self._update_suggestion())
        dbl.addWidget(SearchList(self.q_vars), 1)
        dl.addWidget(self.describe_box, 1)
        for name, panel in self.PANELS.items():
            setattr(self, name, panel())
            getattr(self, name).changed.connect(self._update_suggestion)
            dl.addWidget(getattr(self, name), 1)
        self.suggest = QFrame()
        self.suggest.setObjectName("suggest")
        sl = QVBoxLayout(self.suggest)
        sl.setContentsMargins(16, 12, 16, 12)
        self.suggest_title = QLabel()
        self.suggest_title.setObjectName("strong")
        self.suggest_text = QLabel()
        self.suggest_text.setWordWrap(True)
        self.suggest_text.setObjectName("small")
        self.suggest_text.setMinimumHeight(36)
        self.q_missing = QCheckBox(tr("Add an overview of the missing values"))
        self.q_missing.toggled.connect(lambda _: self._update_suggestion())
        self.percentile_row = QWidget()
        opt = QHBoxLayout(self.percentile_row)
        opt.setContentsMargins(0, 0, 0, 0)
        opt.addWidget(QLabel(tr("Percentiles:")))
        self.q_percentiles = QComboBox()
        self.q_percentiles.addItem(tr("weighted average at (n+1)p"), "weighted")
        self.q_percentiles.addItem(tr("linear interpolation (R default)"), "linear")
        opt.addWidget(self.q_percentiles)
        opt.addStretch()
        sl.addWidget(self.suggest_title)
        sl.addWidget(self.suggest_text)
        sl.addWidget(self.percentile_row)
        sl.addWidget(self.q_missing)
        dl.addWidget(self.suggest)
        lay.addWidget(self.q_detail, 1)
        self.q_space = QWidget()                     # holds the cards at the top until a question is chosen
        lay.addWidget(self.q_space, 1)
        self.q_detail.setVisible(False)
        footer.addLayout(nav(back=lambda: self.go(1), nxt=self._next_from_question,
                          next_text=tr("Next: check assumptions")))
        return w

    def _lay_cards(self, compact: bool):
        """Large cards with explanations to choose from; after the choice one row of titles, so that the
        variables fit on the page."""
        columns = len(self.q_cards) if compact else 2
        for i, card in enumerate(self.q_cards.values()):
            self.q_grid.addWidget(card, i // columns, i % columns)
            card.set_compact(compact)
        for i in range(len(self.q_cards)):
            self.q_grid.setColumnStretch(i, 1 if i < columns else 0)

    def _choose_question(self, qid: str):
        self.question = qid
        self._lay_cards(True)
        self.q_detail.setVisible(True)
        self.q_space.setVisible(False)
        self.describe_box.setVisible(qid == "describe")
        self.percentile_row.setVisible(qid == "describe")
        self.q_missing.setVisible(qid == "describe")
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
            it = QListWidgetItem(variable_text(v))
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
            parts.append(ntr("Mean, SD, median, range, skewness and kurtosis for {n} numeric variable.",
                             "Mean, SD, median, range, skewness and kurtosis for {n} numeric variables.", len(nums)))
        if cats:
            parts.append(ntr("Counts and percentages for {n} categorical variable.",
                             "Counts and percentages for {n} categorical variables.", len(cats)))
        self.suggest_title.setText(
            tr("Suggested: descriptive statistics and frequency tables") if nums and cats else
            tr("Suggested: frequency tables") if cats else tr("Suggested: descriptive statistics"))
        self.suggest_text.setText(" ".join(parts + [tr("Each comes with a sentence in plain words and a methods text.")])
                                  if parts else tr("Tick at least one variable."))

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
        if self.q_missing.isChecked() and specs:
            specs.append(analyses.get("missing_overview").new_spec({"variables": self._question_vars()}))
        return specs

    def current_spec(self) -> dict | None:
        specs = self.current_specs()
        return specs[0] if specs else None

    def _next_from_question(self):
        if not self.current_specs():
            QMessageBox.information(self, APP_NAME, tr("Choose a question and at least one variable."))
            return
        self.go(3)

    # ------------------------------------------------------------------ 4 assumptions
    def _page_assumptions(self):
        w, lay, footer = page(tr("Check assumptions"), tr("Before the analysis runs, Xmetrica checks whether it fits your data."))
        self.checks_box = QVBoxLayout()
        holder = QWidget()
        holder.setLayout(self.checks_box)
        lay.addWidget(holder)
        lay.addStretch()
        row = nav(back=lambda: self.go(2), nxt=self.run_current, next_text=tr("Run analysis"), shape="player-play")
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
            self._checks_message(tr("Choose a question and variables first (step 3)."))
            return
        try:
            for spec in specs:
                analyses.get(spec["analysis"]).check_spec(spec, self.session.dataset)
        except analyses.SpecError as e:
            self._checks_message(str(e))
            return
        if any(analyses.get(s["analysis"]).needs_engine_for_checks for s in specs):
            waiting = self._checks_message(tr("Checking the data..."))
            self.run_button.setEnabled(False)

            def done(checks):
                waiting.deleteLater()
                self.run_button.setEnabled(True)
                self._show_checks(checks)

            def failed(msg):
                waiting.setText(tr("The checks could not be computed: {msg}", msg=msg))
                self.run_button.setEnabled(True)

            start_worker(self, lambda cancel: [c for s in specs for c in self.session.check_assumptions(s, cancel)],
                         done, failed)
            return
        self._show_checks([c for s in specs for c in self.session.check_assumptions(s)])

    def _checks_message(self, text: str) -> QLabel:
        """A sentence instead of the checks; long ones go on in the next line."""
        lab = QLabel(text)
        lab.setTextFormat(Qt.PlainText)
        lab.setWordWrap(True)
        self.checks_box.addWidget(lab)
        return lab

    def _show_checks(self, checks):
        shapes = {"ok": ("circle-check", "ok", tr("Fine")), "warn": ("alert-triangle", "warn", tr("Warning")),
                  "info": ("info-circle", "accent", tr("Information"))}
        for c in checks:
            shape, colour, meaning = shapes[c.status]
            line = QWidget()
            grid = QGridLayout(line)
            grid.setContentsMargins(0, 5, 0, 5)
            grid.setHorizontalSpacing(12)
            grid.setVerticalSpacing(2)
            mark = QLabel()
            mark.setPixmap(pixmap(shape, colour, 20, max(1.0, self.devicePixelRatioF())))
            mark.setToolTip(meaning)
            mark.setAccessibleName(meaning)
            title, text = QLabel(c.title), QLabel(c.text)
            title.setObjectName(c.status)
            text.setObjectName("lead")
            for lab in (title, text):
                lab.setTextFormat(Qt.PlainText)
                lab.setWordWrap(True)
            grid.addWidget(mark, 0, 0, Qt.AlignTop)
            grid.addWidget(title, 0, 1)
            grid.addWidget(text, 1, 1)
            grid.setColumnStretch(1, 1)
            self.checks_box.addWidget(line)
            if c.kind == "level":
                names = [n for n in dict.fromkeys(x for s in self.current_specs() for x in
                                                  analyses.get(s["analysis"]).level_guessed(s, self.session.dataset))]
                self._check_button(action_button(tr("Answer..."), "pencil", lambda n=names: self._levels_from_checks(n)))
            if c.suggest:
                btn = action_button(tr("Run the {title} instead", title=tr(analyses.get(c.suggest["analysis"]).title)),
                                    fn=lambda sp=c.suggest: self.run_spec(sp))
                self._check_button(btn)
        eng = engines.ENGINE_LABELS[self.session.engine_name]
        info = QLabel(tr("Engine: {engine}, checked with the second engine (change in Settings)", engine=eng)
                      if self.session.verify else tr("Engine: {engine} (change in Settings)", engine=eng))
        info.setObjectName("small")
        self.checks_box.addWidget(info)

    def _check_button(self, button):
        row = QHBoxLayout()
        row.setContentsMargins(32, 0, 0, 6)
        row.addWidget(button)
        row.addStretch()
        self.checks_box.addLayout(row)

    def _levels_from_checks(self, names):
        """The answer may change which analysis fits, so the form of step 3 is filled again."""
        before = self.current_specs()
        self.ask_levels(names)
        self._refresh_question()
        if self.current_specs() and [s["analysis"] for s in self.current_specs()] == [s["analysis"] for s in before]:
            self._refresh_assumptions()
        else:
            self.go(2)

    # ------------------------------------------------------------------ plan panel
    def _side(self):
        """The left column: the steps, the analyses run so far, the engine."""
        w = QWidget()
        w.setObjectName("side")
        w.setMinimumWidth(214)
        w.setMaximumWidth(340)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 10)
        lay.setSpacing(6)
        self.steps.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.steps.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lay.addWidget(self.steps)
        self.plan_box = QWidget()
        box = QVBoxLayout(self.plan_box)
        box.setContentsMargins(8, 4, 8, 0)
        box.setSpacing(4)
        head = section(tr("Analysis plan"))
        head.setContentsMargins(10, 0, 0, 0)
        box.addWidget(head)
        self.plan_list = QListWidget()
        self.plan_list.setObjectName("planList")
        self.plan_list.setWordWrap(True)
        self.plan_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.plan_list.setMinimumHeight(60)
        self.plan_list.itemClicked.connect(self._plan_clicked)
        box.addWidget(self.plan_list, 1)
        self.rerun_button = action_button(tr("Re-run all"), "refresh", self.run_all,
                                          tr("Compute every analysis of the plan again"))
        self.remove_button = action_button(tr("Remove"), "trash", self.remove_selected,
                                           tr("Take the selected analysis off the plan"))
        row = QHBoxLayout()
        for b in (self.rerun_button, self.remove_button):
            b.setObjectName("quiet")
            row.addWidget(b)
        row.addStretch()
        box.addLayout(row)
        lay.addWidget(self.plan_box, 1)
        self.plan_space = QWidget()
        lay.addWidget(self.plan_space, 1)
        self.engine_label = QLabel()
        self.engine_label.setObjectName("small")
        self.engine_label.setContentsMargins(18, 6, 12, 0)
        self.engine_label.setWordWrap(True)
        lay.addWidget(self.engine_label)
        return w

    def showEvent(self, e):
        super().showEvent(e)
        rows = sum(self.steps.sizeHintForRow(i) for i in range(self.steps.count()))
        self.steps.setFixedHeight(rows + 26)            # all steps, never a scroll bar

    def _refresh_plan(self):
        self.plan_list.clear()
        for i, item in enumerate(self.session.plan, 1):
            state = "" if item.result else "  " + (tr("(failed)") if item.error else tr("(not run)"))
            it = QListWidgetItem(f"{i}  {plan_title(item)}{state}")
            it.setData(Qt.UserRole, item.id)
            self.plan_list.addItem(it)
        self.plan_box.setVisible(bool(self.session.plan))
        self.plan_space.setVisible(not self.session.plan)
        self._mark_plan()
        self._mark_steps()

    def _mark_plan(self):
        """The analysis on the Results page is the selected one."""
        for i in range(self.plan_list.count()):
            if self.shown_item is not None and self.plan_list.item(i).data(Qt.UserRole) == self.shown_item.id:
                self.plan_list.setCurrentRow(i)

    def _plan_clicked(self, it: QListWidgetItem):
        self.show_item(self.session.item(it.data(Qt.UserRole)))
        self.go(4)

    def remove_selected(self):
        it = self.plan_list.currentItem()
        if it is None:
            return
        self.session.remove(it.data(Qt.UserRole))
        if self.shown_item not in self.session.plan:
            self.show_none() if not self.session.plan else self.show_item(self.session.plan[-1])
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
        self._busy(True, tr("Computing..."))

        def done(_):
            self._busy(False)
            self._refresh_plan()
            self.show_item(item)
            self.go(4)
            note = "; ".join(item.result.get("notes", [])) if item.result else ""
            self.statusBar().showMessage(note, 8000)
            self._set_modified()
            if then:
                then()

        def failed(msg):
            self._busy(False)
            self._refresh_plan()
            log.warning("analysis failed: %s", msg)
            QMessageBox.warning(self, APP_NAME, tr("The analysis could not be computed.\n\n{msg}", msg=msg))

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
        self._busy(True, tr("Re-running the plan..."))

        def done(_):
            self._busy(False)
            self._refresh_plan()
            failed = [i for i in self.session.plan if i.error]
            self.statusBar().showMessage(ntr("{n} analysis failed.", "{n} analyses failed.", len(failed)) if failed else tr("Plan re-run."), 8000)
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
        m = mb.addMenu(tr("&File"))
        self._act(m, tr("New project"), self.new_project, QKeySequence.New)
        self._act(m, tr("Open project..."), self.open_project_dialog, QKeySequence.Open)
        self._act(m, tr("Open data..."), self.open_data_dialog, "Ctrl+D")
        self.recent_menu = m.addMenu(tr("Open recent"))
        self.recent_menu.setToolTipsVisible(True)
        m.addSeparator()
        self._act(m, tr("Save project"), self.save_project, QKeySequence.Save)
        self._act(m, tr("Save project as..."), self.save_project_as, QKeySequence.SaveAs)
        self._act(m, tr("Export report..."), self.export_report, "Ctrl+E")
        self._act(m, tr("Save data as..."), self.save_data_as)
        m.addSeparator()
        self._act(m, tr("Exit"), self.close, QKeySequence.Quit)
        t = mb.addMenu(tr("&Transform"))
        for kind, text in TRANSFORM_TITLES.items():
            self._act(t, tr(text), lambda _=False, k=kind: self.add_transform(k))
        a = mb.addMenu(tr("&Analyze"))
        self._act(a, tr("Descriptive statistics..."), self.free_descriptives)
        self._act(a, tr("Frequencies..."), self.free_frequencies)
        self._act(a, tr("Missing values..."), self.free_missing)
        self._act(a, tr("Cross table and chi-square..."), self.free_crosstab)
        self._act(a, tr("Correlations..."), self.free_correlation)
        self._act(a, tr("Linear or logistic regression..."), lambda: self.free_regression())
        self._act(a, tr("Mediation..."), lambda: self.free_regression("mediation"))
        self._act(a, tr("Moderation..."), lambda: self.free_regression("moderation"))
        self._act(a, tr("Scale reliability..."), lambda: self.free_reliability())
        self._act(a, tr("Exploratory factor analysis..."), lambda: self.free_reliability("factor"))
        cm = a.addMenu(tr("Compare means"))
        for kid, title, _hint in KINDS:
            self._act(cm, tr(analyses.get(kid).title) + "...", lambda _=False, k=kid: self.free_compare(k))
        nm = a.addMenu(tr("Rank-based (non-parametric) tests"))
        for kid in ("mannwhitney", "wilcoxon_paired", "wilcoxon_one", "kruskal", "friedman"):
            self._act(nm, tr(analyses.get(kid).title) + "...", lambda _=False, k=kid: self.free_compare(k))
        s = mb.addMenu(tr("&Settings"))
        em = s.addMenu(tr("Engine"))
        self.engine_group = QActionGroup(self)
        self.engine_actions = {}
        for name, label in engines.ENGINE_LABELS.items():
            act = em.addAction(label)
            act.setCheckable(True)
            act.setChecked(name == self.session.engine_name)
            act.triggered.connect(lambda _=False, n=name: self.set_engine(n))
            self.engine_group.addAction(act)
            self.engine_actions[name] = act
        self.verify_action = s.addAction(tr("Check every result with both engines (R and Python)"))
        self.verify_action.setCheckable(True)
        self.verify_action.setChecked(self.session.verify)
        self.verify_action.setToolTip(tr("Each analysis is computed twice and the numbers are compared. Takes a little longer."))
        self.verify_action.toggled.connect(self.set_verify)
        self.show_charts_action = s.addAction(tr("Show charts with the results"))
        self.show_charts_action.setCheckable(True)
        self.show_charts_action.setChecked(self.settings.value("show_charts", True, type=bool))
        self.show_charts_action.toggled.connect(self.set_show_charts)
        s.addSeparator()
        self._act(s, tr("Path to R..."), self.choose_rscript)
        s.addSeparator()
        self._preference_menus(s)
        h = mb.addMenu(tr("&Help"))
        self.guide_action = self._act(h, tr("User guide"), lambda: self.show_guide(),   # not the "checked" flag as page
                                      QKeySequence.HelpContents)
        self._act(h, tr("Save the user guide as PDF..."), self.save_manual_pdf)
        h.addSeparator()
        self._act(h, tr("Analyses and engines"), self.show_catalog)
        self._act(h, tr("Check engines (self-test)"), self.run_selftest)
        self._act(h, tr("Validation report..."), self.validation_report)
        self._act(h, tr("How to cite..."), self.how_to_cite)
        self._act(h, tr("Licences..."), self.show_licences)
        self._act(h, tr("About {program}", program=APP_NAME), self.about)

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
        text = tr("Engine: {engine}", engine=engines.ENGINE_LABELS[name])
        if not ok:
            text += " - " + tr("not found. {reason}", reason=engines.explain(msg))
        if self.session.verify:
            text += "\n" + tr("Every result is checked with both engines.")
        if hasattr(self, "verify_action"):
            self.verify_action.blockSignals(True)
            self.verify_action.setChecked(self.session.verify)
            self.verify_action.blockSignals(False)
        self.engine_label.setText(text)
        if name in getattr(self, "engine_actions", {}):
            self.engine_actions[name].setChecked(True)

    def choose_rscript(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Where is Rscript?"), "", "Rscript (Rscript.exe Rscript);;" + tr("All files (*)"))
        if path:
            self.settings.setValue("rscript", path)
            engines.set_rscript(path)
            self._update_engine_status()

    def free_descriptives(self):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, tr("Open a data file first."))
            return
        combo = QComboBox()
        combo.addItem(tr("Percentiles: weighted average at (n+1)p"), "weighted")
        combo.addItem(tr("Percentiles: linear interpolation (R default)"), "linear")
        dlg = VariablePicker(self, tr("Descriptive statistics"), ds, ("scale", "ordinal"), extra=combo)
        if dlg.exec() and dlg.chosen():
            self.run_spec(analyses.get("descriptives").new_spec({"variables": dlg.chosen()},
                                                                {"percentile_method": combo.currentData()}))

    def free_missing(self):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, tr("Open a data file first."))
            return
        dlg = VariablePicker(self, tr("Overview of missing values"), ds, ("nominal", "ordinal", "scale"),
                             preselected=ds.names, include_text=True)
        if dlg.exec() and dlg.chosen():
            self.run_spec(analyses.get("missing_overview").new_spec({"variables": dlg.chosen()}))

    def free_frequencies(self):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, tr("Open a data file first."))
            return
        dlg = VariablePicker(self, tr("Frequencies"), ds, ("nominal", "ordinal", "scale"), include_text=True)
        if dlg.exec() and dlg.chosen():
            self.run_spec(analyses.get("frequencies").new_spec({"variables": dlg.chosen()}))

    def free_crosstab(self):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, tr("Open a data file first."))
            return
        dlg = RelateDialog(self, ds, "crosstab")
        if dlg.exec():
            self.run_spec(dlg.panel.spec())

    def free_regression(self, kind: str = "regression"):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, tr("Open a data file first."))
            return
        dlg = PredictDialog(self, ds, kind)
        if dlg.exec():
            self.run_spec(dlg.panel.spec())

    def free_reliability(self, kind: str = "reliability", items=(), note: str = ""):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, tr("Open a data file first."))
            return
        dlg = ReliabilityDialog(self, ds, kind, items, note)
        if dlg.exec():
            self.run_spec(dlg.panel.spec())

    def free_correlation(self):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, tr("Open a data file first."))
            return
        dlg = RelateDialog(self, ds, "correlation")
        if dlg.exec():
            self.run_spec(dlg.panel.spec())

    def free_compare(self, kind: str):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, tr("Open a data file first."))
            return
        dlg = CompareDialog(self, ds, kind)
        if dlg.exec():
            self.run_spec(dlg.panel.spec())

    # ================================================================== files
    def open_data_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Open data"), self._last_dir(), FILE_FILTER)
        if path:
            self.open_data(path)

    def open_data(self, path: str):
        if self.session.dataset is not None and self.session.plan and not self._confirm(
                tr("Open other data? The analysis plan stays, but its variables must exist in the new data.")):
            return
        try:
            self.session.open_data(path)
        except DataError as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        self.settings.setValue("last_dir", os.path.dirname(path))
        self._refresh_recent(path)
        self._clear_searches()
        self._data_loaded()
        self._set_modified()
        self.go(0)

    def _data_loaded(self):
        ds = self.session.dataset
        self.data_model.set_dataset(ds)
        self.data_view.horizontalHeader().setResizeContentsPrecision(60)
        self.data_view.resizeColumnsToContents()
        for i in range(len(ds.variables) if ds is not None else 0):       # a whole question as a name: the rest is in the tooltip
            if self.data_view.columnWidth(i) > 320:
                self.data_view.setColumnWidth(i, 320)
        self.var_table.set_dataset(ds)
        self._refresh_levels()
        self._refresh_steps()
        if ds is not None:
            info = [os.path.basename(ds.source.get("file", "")), ntr("{n} case", "{n} cases", ds.n_cases)]
            if ds.source.get("filters") and self.session.base:
                info[-1] += " " + tr("(selected from {cases})", cases=self.session.base.n_cases)
            self.data_info.setText(", ".join(info + [ntr("{n} variable", "{n} variables", len(ds.variables))]))
        for part, on in ((self.start, ds is None), (self.project_button, ds is None), (self.data_info, ds is not None),
                         (self.data_view, ds is not None)):
            part.setVisible(on)
        self.q_vars.clear()
        self.compare_panel.set_dataset(ds)
        self.relate_panel.set_dataset(ds)
        self.predict_panel.set_dataset(ds)
        self.scale_panel.set_dataset(ds)
        if self.shown_item in self.session.plan:
            self.show_item(self.shown_item)          # says so if its result is from other data
        self._mark_steps()

    PANELS = {"compare_panel": ComparePanel, "relate_panel": RelatePanel, "predict_panel": PredictPanel, "scale_panel": ScalePanel}

    def _fresh_questions(self):
        """Step 3 without the choices and searches of the project that was open before."""
        for name, panel in self.PANELS.items():
            old, new = getattr(self, name), panel()
            old.changed.disconnect(self._update_suggestion)
            new.changed.connect(self._update_suggestion)
            new.setVisible(name == f"{self.question}_panel")
            self.q_detail.layout().replaceWidget(old, new)
            setattr(self, name, new)
            old.setParent(None)
            old.deleteLater()
        self._clear_searches()

    def _clear_searches(self):
        for part in self.q_detail.findChildren(SearchList):
            part.field.clear()

    def new_project(self):
        if not self._maybe_save():
            return
        self._fresh_questions()
        self.session = Session(engine=self.session.engine_name, verify=self._verify_setting())
        self.question = None
        self.shown_item = None
        self.q_group.setExclusive(False)
        for c in self.q_cards.values():
            c.setChecked(False)
        self.q_group.setExclusive(True)
        self._lay_cards(False)
        self.q_detail.setVisible(False)
        self.q_space.setVisible(True)
        self._data_loaded()
        self.start.refresh()
        self.show_none()
        self._refresh_plan()
        self.modified = False
        self._update_title()
        self.go(0)

    def open_project_dialog(self):
        if not self._maybe_save():
            return
        path, _ = QFileDialog.getOpenFileName(self, tr("Open project"), self._last_dir(),
                                              tr("Xmetrica project (*{extension})", extension=EXTENSION) + ";;" + tr("All files (*)"))
        if path:
            self.open_project(path)

    def open_project(self, path: str):
        data_file = None
        while True:
            try:
                self.session = Session.load(path, data_file=data_file)
                break
            except DataFileMissing as e:
                if QMessageBox.question(self, APP_NAME, f"{e}\n\n" + tr("Do you want to locate the data file?")) != QMessageBox.Yes:
                    return
                start = os.path.dirname(path)
                data_file, _ = QFileDialog.getOpenFileName(
                    self, tr("Where is {file}?", file=os.path.basename(e.path)), start, FILE_FILTER)
                if not data_file:
                    return
            except (ProjectError, DataError) as e:
                QMessageBox.warning(self, APP_NAME, str(e))
                return
        self.settings.setValue("last_dir", os.path.dirname(path))
        self._refresh_recent(path)
        self._fresh_questions()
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
        path, _ = QFileDialog.getSaveFileName(self, tr("Save project"), start, tr("Xmetrica project (*{extension})", extension=EXTENSION))
        return self._save(path) if path else False

    def _save(self, path: str) -> bool:
        try:
            self.session.save(path)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, tr("Could not save: {e}", e=e))
            return False
        self.modified = False
        self._refresh_recent(self.session.path)
        self._update_title()
        self.statusBar().showMessage(tr("Saved {path}", path=self.session.path), 5000)
        return True

    def export_report(self):
        if not any(i.result for i in self.session.plan):
            QMessageBox.information(self, APP_NAME, tr("There are no results yet."))
            return
        filters = {tr("Word document, APA 7 (*.docx)"): ".docx", tr("Excel workbook (*.xlsx)"): ".xlsx",
                   tr("Web page (*.html)"): ".html", "Text (*.txt)": ".txt"}
        path, flt = QFileDialog.getSaveFileName(self, tr("Export report"), os.path.join(self._last_dir(), "report.docx"),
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
                what = ", ".join([ntr("{n} table", "{n} tables", n["tables"]), ntr("{n} figure", "{n} figures", n["figures"])])
            elif ext == ".xlsx":
                n = self.session.report_xlsx(path)
                what = ", ".join([ntr("{n} sheet", "{n} sheets", n["sheets"]), ntr("{n} table", "{n} tables", n["tables"])])
            else:
                text = self.session.report_text() if ext == ".txt" else self.session.report_html(
                    with_charts=self.show_charts_action.isChecked())
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
                what = ""
        except (OSError, PermissionError) as e:
            QMessageBox.warning(self, APP_NAME, tr("Could not write {path}: {e}\n\nIs the file open in another program?", path=path, e=e))
            return
        finally:
            QGuiApplication.restoreOverrideCursor()
        self.settings.setValue("last_dir", os.path.dirname(path))
        self.statusBar().showMessage(tr("Report written to {path}", path=path) + (f" ({what})" if what else ""), 8000)

    def save_data_as(self):
        ds = self.session.dataset
        if ds is None:
            QMessageBox.information(self, APP_NAME, tr("Open a data file first."))
            return
        base = os.path.splitext(os.path.basename(ds.source.get("file", "") or "data"))[0]
        suffix = "_transformed" if self.session.steps else ""
        filters = {tr("CSV, comma-separated (*.csv)"): ".csv", tr("Excel workbook (*.xlsx)"): ".xlsx"}
        path, flt = QFileDialog.getSaveFileName(self, tr("Save data as"), os.path.join(self._last_dir(),
                                                base + suffix + ".csv"), ";;".join(filters))
        if not path:
            return
        ext = os.path.splitext(path)[1].lower()
        if ext not in filters.values():
            path += filters.get(flt, ".csv")
        src = ds.source.get("file")
        if src and os.path.abspath(src) == os.path.abspath(path):
            QMessageBox.warning(self, APP_NAME, tr("Choose another name: the original data file is never overwritten."))
            return
        try:
            n = self.session.save_data(path)
        except (OSError, PermissionError) as e:
            QMessageBox.warning(self, APP_NAME, tr("Could not write {path}: {e}\n\nIs the file open in another program?", path=path, e=e))
            return
        self.settings.setValue("last_dir", os.path.dirname(path))
        self.statusBar().showMessage(tr("Data saved to {path} ({cases} cases, {variables} variables; missing-value codes written "
                                        "as empty cells)", path=path, cases=n["cases"], variables=n["variables"]), 8000)

    def set_show_charts(self, on: bool):
        self.settings.setValue("show_charts", on)
        if self.shown_item is not None:
            self.show_item(self.shown_item)

    def save_script(self):
        item = self.shown_item or (self.session.plan[-1] if self.session.plan else None)
        langs = self.session.script_languages(item) if item else []
        if not langs:
            QMessageBox.information(self, APP_NAME, tr("Run an analysis first."))
            return
        try:
            self.session.script(item, langs[0])
        except analyses.SpecError as e:          # e.g. the result is from other data
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        language = langs[0]
        if len(langs) > 1:   # checked with both engines: both scripts are available
            box = QMessageBox(self)
            box.setWindowTitle(tr("Save script"))
            box.setText(tr("This analysis was computed with R and with Python. Which script?"))
            buttons = {box.addButton(engines.ENGINE_LABELS[n], QMessageBox.AcceptRole): n for n in langs}
            box.addButton(QMessageBox.Cancel)
            box.exec()
            if box.clickedButton() not in buttons:
                return
            language = buttons[box.clickedButton()]
        ext = ".R" if language == "r" else ".py"
        path, _ = QFileDialog.getSaveFileName(self, tr("Save script"), os.path.join(self._last_dir(), f"{item.spec['analysis']}{ext}"),
                                              tr("Script (*{extension})", extension=ext))
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.session.script(item, language))
            self.statusBar().showMessage(tr("Script written to {path}", path=path), 5000)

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
        name = os.path.basename(self.session.path) if self.session.path else tr("Untitled")
        self.setWindowTitle(f"{'*' if self.modified else ''}{name} - {APP_NAME}")

    def _confirm(self, text: str) -> bool:
        return QMessageBox.question(self, APP_NAME, text) == QMessageBox.Yes

    def _maybe_save(self) -> bool:
        if not self.modified:
            return True
        r = QMessageBox.question(self, APP_NAME, tr("Save changes to the project?"),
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
