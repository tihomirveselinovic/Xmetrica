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

from . import analyses, engines, project, results, scripts, verify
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
        self.dataset: Dataset | None = None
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
        self.dataset = read_data(path, options)
        log.info("data: %s (%d cases, %d variables)", path, self.dataset.n_cases, len(self.dataset.variables))
        return self.dataset

    def update_variable(self, var: Variable) -> None:
        self._need_data().set_variable(var)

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
        return json.dumps([spec, eng.name, fp, meta], sort_keys=True, default=str)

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
            for vd in data.get("variables", []):
                if vd["name"] in ds:
                    ds.set_variable(Variable.from_dict(vd))
            s.dataset = ds
        for entry in d.get("plan", []):
            item = s.add(entry["spec"])
            item.result = entry.get("result")
        return s
