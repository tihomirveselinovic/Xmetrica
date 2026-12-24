"""The core facade: the only thing the interface (window, command line) talks to.

    session = Session()
    session.open_data("survey.sav")
    item = session.add_and_run(analyses.get("descriptives").new_spec({"variables": ["age"]}))
    print(results.render_text(item.result))

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import itertools
import os
import threading
from dataclasses import dataclass

from . import analyses, engines, project, results, scripts, transform, verify
from .applog import get_logger
from .data import Dataset, Variable, read_data

log = get_logger()


@dataclass
class PlanItem:
    id: str
    spec: dict
    result: dict | None = None
    error: str | None = None

    @property
    def title(self) -> str:
        a = analyses.get(self.spec["analysis"])
        cols = a.columns(self.spec)
        short = ", ".join(cols[:3]) + (" ..." if len(cols) > 3 else "")
        return f"{a.title}: {short}" if short else a.title


class Session:
    def __init__(self, engine: str = engines.DEFAULT_ENGINE, verify: bool = False):
        self.dataset: Dataset | None = None    # the data as the analyses see them (after the steps)
        self.base: Dataset | None = None       # the data as read from the file
        self.steps: list[dict] = []            # transformations (recode, compute, ...), in order
        self._meta: dict[str, Variable] = {}   # descriptions the user changed, by variable name
        self.plan: list[PlanItem] = []
        self.engine_name = engine
        self.verify = verify          # check every result with the second engine
        self.title = ""
        self.path: str | None = None
        self.data_warning: str | None = None   # e.g. the data file changed since the results
        self._cache: dict = {}                  # raw numbers computed for the checks of step 4
        self._ids = itertools.count(1)

    # ---------------------------------------------------------------- data
    def open_data(self, path: str, options: dict | None = None) -> Dataset:
        self.set_data(read_data(path, options))
        log.info("data: %s (%d cases, %d variables)", path, self.dataset.n_cases, len(self.dataset.variables))
        return self.dataset

    def set_data(self, ds: Dataset, steps: list[dict] | None = None) -> None:
        """Use these data (as read), with these transformations."""
        self.base = ds
        self._meta = {}
        self.steps = []
        self.dataset = ds
        for st in steps or []:
            self.steps.append(dict(st))
        if self.steps:
            self._rebuild()

    def update_variable(self, var: Variable) -> None:
        self._need_data().set_variable(var)
        self._meta[var.name] = var
        if self.steps and var.name in self.base:
            self._rebuild()        # e.g. new missing-value codes change what the steps compute

    # ---------------------------------------------------------------- transformations
    def _rebuild(self, steps: list[dict] | None = None) -> Dataset:
        steps = self.steps if steps is None else steps
        base = Dataset(self.base.frame, [self._meta.get(v.name, v) for v in self.base.variables],
                       dict(self.base.source))
        ds = transform.apply_steps(steps, base)
        for name, var in self._meta.items():
            if name in ds and name not in self.base:
                ds.set_variable(var)
        if steps is self.steps:
            self.dataset = ds
        return ds

    def add_step(self, step: dict) -> Dataset:
        """Add a transformation; raises transform.TransformError if it cannot be applied."""
        self._need_data()
        if self.base is None:
            self.base = self.dataset
        transform.apply_step(step, self.dataset)
        self.steps.append(dict(step))
        return self._rebuild()

    def replace_step(self, index: int, step: dict) -> Dataset:
        """Change a transformation; raises transform.TransformError if it, or a later one, no longer works.
        Descriptions of the variables the old step made are dropped, so the new label and level apply."""
        steps = list(self.steps)
        steps[index] = dict(step)
        self._rebuild(steps)               # raises if it no longer works
        old = self.steps[index]
        self.steps = steps
        for name in transform.made_by(old):
            if name and name not in self.base:
                self._meta.pop(name, None)
        return self._rebuild()

    def dataset_before(self, index: int) -> Dataset:
        """The data as the transformation at `index` sees them (after the ones before it)."""
        ds = self._need_data()
        return ds if self.base is None else self._rebuild(list(self.steps[:index]))

    def save_data(self, path: str) -> dict:
        """Save the data as they are used (transformations applied) as .csv or .xlsx."""
        from .data import write_data
        return write_data(self._need_data(), path)

    def remove_step(self, index: int) -> Dataset:
        """Remove a transformation; raises transform.TransformError if a later one needs it."""
        steps = self.steps[:index] + self.steps[index + 1:]
        self._rebuild(steps)
        removed = self.steps[index]
        self.steps = steps
        made = {removed.get("target")} | {n + removed.get("suffix", "_r") for n in removed.get("variables", [])}
        for name in made:
            if name and name not in self.base:
                self._meta.pop(name, None)
        return self._rebuild()

    def _need_data(self) -> Dataset:
        if self.dataset is None:
            raise analyses.SpecError("Open a data file first.")
        return self.dataset

    # ---------------------------------------------------------------- analyses
    def run_spec(self, spec: dict, cancel: threading.Event | None = None, engine: str | None = None) -> dict:
        ds = self._need_data()
        a = analyses.get(spec["analysis"])
        a.check_spec(spec, ds)
        eng, note = engines.choose_engine(a.id, engine or self.engine_name)
        frame = a.frame(spec, ds)
        raw = self._cached(a, spec, eng)
        if raw is None:
            raw = eng.run(a.id, frame, a.options(spec), a.roles_for_frame(spec, frame), cancel=cancel)
        res = a.build_result(raw, spec, ds, eng.info())
        if note:
            res["notes"].append(note)
        if ds.source.get("filters"):
            res["notes"].append(f"Selected cases: {' and '.join(ds.source['filters'])} "
                                f"({ds.n_cases} of {self.base.n_cases} cases).")
        if self.verify:
            res["verification"] = self._verify(a, spec, frame, raw, eng, cancel)
        return res

    def _verify(self, a, spec, frame, raw, primary, cancel) -> dict:
        """Compute the same analysis with the other engine and compare the raw numbers."""
        others = [e for n, e in engines.ENGINES.items() if n != primary.name and e.supports(a.id)]
        usable = [e for e in others if e.available()[0]]
        if not usable:
            why = others[0].available()[1] if others else "no second engine can run this analysis yet"
            return {"status": "skipped", "text": f"Not checked with a second engine: {why}"}
        second = usable[0]
        try:
            raw2 = second.run(a.id, frame, a.options(spec), a.roles_for_frame(spec, frame), cancel=cancel)
        except engines.EngineCancelled:
            raise
        except engines.EngineError as e:
            return {"status": "skipped", "text": f"Not checked with a second engine: {e}"}
        worst, diffs = verify.compare(raw, raw2, tolerances=a.tolerances)
        if diffs:
            log.warning("engines disagree on %s: %s", a.id, diffs[:5])
        def short(e):
            return e.info()["label"].split(" (")[0].replace("R version", "R")
        return verify.describe_check(short(primary), short(second), worst, diffs, [primary.name, second.name])

    # ---------------------------------------------------------------- assumption checks (step 4)
    def check_assumptions(self, spec: dict, cancel: threading.Event | None = None) -> list:
        """The checks of the guided step 4. For analyses whose checks need numbers (normality tests,
        Levene) the engine computes the analysis now; the numbers are kept, so Run does not repeat it."""
        ds = self._need_data()
        a = analyses.get(spec["analysis"])
        a.check_spec(spec, ds)
        if not a.needs_engine_for_checks:
            return a.assumptions(spec, ds)
        eng, _note = engines.choose_engine(a.id, self.engine_name)
        frame = a.frame(spec, ds)
        raw = eng.run(a.id, frame, a.options(spec), a.roles_for_frame(spec, frame), cancel=cancel)
        self._cache[self._cache_key(spec, eng)] = raw
        return a.assumptions(spec, ds, raw)

    def _cache_key(self, spec, eng):
        import json
        fp = (self.dataset.source.get("fingerprint") or {}).get("sha256") if self.dataset else None
        meta = [v.to_dict() for v in self.dataset.variables] if self.dataset else []
        return json.dumps([spec, eng.name, fp, meta, self.steps], sort_keys=True, default=str)

    def _cached(self, a, spec, eng):
        return self._cache.pop(self._cache_key(spec, eng), None)

    def add(self, spec: dict) -> PlanItem:
        item = PlanItem(id=f"a{next(self._ids)}", spec=spec)
        self.plan.append(item)
        return item

    def run_item(self, item: PlanItem, cancel: threading.Event | None = None) -> PlanItem:
        try:
            item.result = self.run_spec(item.spec, cancel)
            item.error = None
        except (analyses.SpecError, engines.EngineError) as e:
            item.error = str(e)
            raise
        return item

    def add_and_run(self, spec: dict, cancel: threading.Event | None = None) -> PlanItem:
        item = self.add(spec)
        return self.run_item(item, cancel)

    def run_all(self, cancel: threading.Event | None = None) -> list[PlanItem]:
        for item in self.plan:
            try:
                self.run_item(item, cancel)
            except (analyses.SpecError, engines.EngineError) as e:
                log.warning("plan item %s failed: %s", item.id, e)
        return self.plan

    def remove(self, item_id: str) -> None:
        self.plan = [i for i in self.plan if i.id != item_id]

    def item(self, item_id: str) -> PlanItem:
        for i in self.plan:
            if i.id == item_id:
                return i
        raise KeyError(item_id)

    # ---------------------------------------------------------------- output
    def report_text(self) -> str:
        parts = [results.render_text(i.result) for i in self.plan if i.result]
        return "\n\n".join(parts)

    def report_html(self, with_charts: bool = True) -> str:
        import base64

        from . import charts as ch

        def item_html(i):
            imgs = []
            if with_charts:
                for c in ch.charts_for(i.result, i.spec, self.dataset):
                    src = "data:image/svg+xml;base64," + base64.b64encode(c.svg.encode("utf-8")).decode("ascii")
                    imgs.append({"src": src, "title": c.title, "width": c.width, "height": c.height})
            return results.render_html(i.result, full_page=False, charts=imgs)
        body = "<hr>".join(item_html(i) for i in self.plan if i.result)
        return f"<html><head><meta charset='utf-8'><style>{results.CSS}</style></head><body>{body}</body></html>"

    def data_text(self) -> str:
        ds = self.dataset
        if ds is None:
            return ""
        name = os.path.basename(ds.source.get("file", "")) or "data"
        sel = (f"; selected cases: {' and '.join(ds.source['filters'])} ({ds.n_cases} of {self.base.n_cases})"
               if ds.source.get("filters") and self.base is not None else f"; {ds.n_cases} cases")
        return f"Data: {name}{sel}."

    def report_docx(self, path: str, png=None, with_charts: bool = True) -> dict:
        """Word report (APA 7). png(chart) -> PNG bytes renders the figures (the window passes one)."""
        from . import charts as ch
        from .export_docx import build_docx
        items = [(i.result, ch.charts_for(i.result, i.spec, self.dataset) if with_charts and png else [])
                 for i in self.plan if i.result]
        return build_docx(path, self.title or "Results", items, self.data_text(), png)

    def report_xlsx(self, path: str) -> dict:
        from .export_xlsx import build_xlsx
        return build_xlsx(path, self.title or "Results", [i.result for i in self.plan if i.result], self.data_text())

    def methods_text(self) -> str:
        return " ".join(i.result["methods"] for i in self.plan if i.result and i.result.get("methods"))

    @staticmethod
    def script_languages(item: PlanItem) -> list[str]:
        """Scripts are offered only for the engines that actually computed this result."""
        if not item.result:
            return []
        langs = [item.result["engine"]["name"]]
        for name in item.result.get("verification", {}).get("engine_names", []):
            if name not in langs:
                langs.append(name)
        return langs

    def script(self, item: PlanItem, language: str | None = None) -> str:
        langs = self.script_languages(item)
        if not langs:
            raise analyses.SpecError("Run the analysis first; a script is made for the engine that computed it.")
        language = language or langs[0]
        if language not in langs:
            raise analyses.SpecError(
                f"This analysis was computed with {' and '.join(engines.ENGINE_LABELS[n] for n in langs)}, "
                f"so only that script is available. Run it with {engines.ENGINE_LABELS.get(language, language)} "
                "(Settings > Engine) to get its script.")
        return scripts.make_script(language, item.spec, self._need_data())

    # ---------------------------------------------------------------- project
    def save(self, path: str) -> None:
        project.save_project(self, path)
        self.path = path if path.lower().endswith(project.EXTENSION) else path + project.EXTENSION

    @classmethod
    def load(cls, path: str, data_file: str | None = None) -> "Session":
        """Open a project. data_file: where the data file is now, if it was moved."""
        d = project.load_project_dict(path)
        st = d.get("settings", {})
        s = cls(engine=st.get("engine", engines.DEFAULT_ENGINE), verify=bool(st.get("verify", False)))
        s.title = d.get("title", "")
        s.path = path
        data = d.get("data")
        if data and data.get("file"):
            file = data_file or data["file"]
            if not os.path.isfile(file):
                raise project.DataFileMissing(data["file"])
            ds = read_data(file, data.get("options"))
            saved = data.get("fingerprint") or {}
            if data_file and os.path.abspath(data_file) != os.path.abspath(data["file"]):
                s.data_warning = f"The data file was located at a new place: {data_file}."
            if saved.get("sha256") and saved["sha256"] != ds.source["fingerprint"]["sha256"]:
                s.data_warning = ((s.data_warning + " ") if s.data_warning else "") + (
                    "The data file has changed since the project was saved, so the stored results may "
                    "not match the data any more. Re-run the plan to update them.")
            s.set_data(ds)
            metas = [Variable.from_dict(vd) for vd in data.get("variables", [])]
            for var in metas:
                if var.name in ds:
                    ds.set_variable(var)
                s._meta[var.name] = var
            s.steps = [dict(st) for st in data.get("steps", [])]
            s._rebuild()
        for entry in d.get("plan", []):
            item = s.add(entry["spec"])
            item.result = entry.get("result")
        return s
