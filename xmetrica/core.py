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
from .analyses.words import listed
from .i18n import R_, report_in, report_language, rnt, rt, tr

log = get_logger()


def _frame_hash(frame) -> str | None:
    """Identifies the values of a data frame (names, order, numbers and missing values)."""
    if frame is None:
        return None
    import hashlib

    import pandas as pd
    h = hashlib.sha256("\x1f".join(map(str, frame.columns)).encode("utf-8"))
    for c in frame.columns:
        h.update(pd.util.hash_pandas_object(frame[c], index=False).to_numpy().tobytes())
    return h.hexdigest()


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


MEASURES = {"nominal": R_("a category"), "ordinal": R_("a rating"), "scale": R_("a number")}


def _measured(ds, names: list[str]) -> str:
    """'education (a category) and children (a number)'"""
    return listed([f"{ds.variable(n).label or n} ({rt(MEASURES[ds.variable(n).measure])})" for n in names])


def _and(conditions: list[str]) -> str:
    return f" {rt('and')} ".join(conditions)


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
        for name in transform.made_by(removed):
            if name and name not in self.base:
                self._meta.pop(name, None)
        return self._rebuild()

    def _need_data(self) -> Dataset:
        if self.dataset is None:
            raise analyses.SpecError(tr("Open a data file first."))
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
        res = self._write(a, spec, raw, eng.info(), self._data_record(frame), note, a.level_guessed(spec, ds, decides=True))
        if self.verify:
            res["verification"] = self._verify(a, spec, frame, raw, eng, cancel)
        return res

    def _write(self, a, spec, raw: dict, engine: dict, record: dict, substitute: dict | None = None,
               guessed: list[str] | None = None) -> dict:
        """The result in words and tables, in the language of the results. substitute: another engine was used;
        guessed: variables whose level of measurement nobody confirmed."""
        res = a.build_result(raw, spec, self.dataset, engine)
        res["data"] = record
        if substitute:
            res["substitute"] = substitute
            res["notes"].append(rt("{why}; {engine} was used instead.", why=engines.explain(substitute["why"], rt).rstrip("."),
                                   engine=substitute["engine"]))
        guessed = [n for n in guessed or [] if n in self.dataset]
        if guessed:
            res["guessed"] = guessed
            res["warnings"].append(rt("The file does not say how these variables are measured, and it was not confirmed: "
                                      "{variables}. Another answer gives another result.",
                                      variables=_measured(self.dataset, guessed)))
        if record.get("filters"):
            res["notes"].append(rt("Selected cases: {condition} ({n} of {total} cases).",
                                   condition=_and(record["filters"]), n=record["n_cases"], total=record["n_total"]))
        return res

    def rewrite(self) -> int:
        """Write the results again in the language of the results, from their numbers: nothing is computed. A
        result of other data than those in use now stays as it is (its variables may be gone). How many stayed."""
        stayed = 0
        for item in self.plan:
            old = item.result
            if not old or old.get("language", "en") == report_language():
                continue
            try:
                if self.dataset is None or not self.is_current(item) or not old.get("data"):
                    stayed += 1
                    continue
                a = analyses.get(item.spec["analysis"])
                new = self._write(a, item.spec, old["raw"], old["engine"], old["data"], old.get("substitute"),
                                  old.get("guessed"))
            except Exception:                     # e.g. a result of an old version with fewer numbers
                log.exception("could not write %s in %s", item.id, report_language())
                stayed += 1
                continue
            new["created"] = old["created"]
            if old.get("verification"):
                new["verification"] = {**old["verification"], "text": verify.text(old["verification"])}
            item.result = new
        return stayed

    def _data_record(self, frame) -> dict:
        """Which data a result was computed from. "values" identifies the numbers the engine got, so a result
        can be told from one of other data, or of the same data after a transformation was changed."""
        src = self.dataset.source
        return {"file": os.path.basename(src.get("file") or "") or "data",
                "sha256": (src.get("fingerprint") or {}).get("sha256"),
                "n_cases": self.dataset.n_cases, "n_total": (self.base or self.dataset).n_cases,
                "filters": list(src.get("filters") or []), "values": _frame_hash(frame)}

    def is_current(self, item: PlanItem) -> bool:
        """False: the data in use are not the data the result was computed from. (Results of version 1.0 do
        not say; they are taken as current.)"""
        rec = (item.result or {}).get("data")
        if not rec:
            return True
        if self.dataset is None:
            return False
        a = analyses.get(item.spec["analysis"])
        try:
            a.check_spec(item.spec, self.dataset)
            return _frame_hash(a.frame(item.spec, self.dataset)) == rec["values"]
        except (analyses.SpecError, KeyError, ValueError):
            return False

    def charts(self, item: PlanItem) -> list:
        """The figures of a result; none when the data in use are not the ones it was computed from."""
        from . import charts as ch
        if not self.is_current(item):
            return []
        with report_in((item.result or {}).get("language")):
            return ch.charts_for(item.result, item.spec, self.dataset)

    def _for_report(self, item: PlanItem) -> dict:
        """The result, with a note when its figures are left out."""
        from .charts import has_charts
        if self.is_current(item) or not has_charts(item.spec["analysis"]):
            return item.result
        with report_in(item.result.get("language")):
            return {**item.result, "notes": item.result["notes"] + [rt(
                "The data were changed after this analysis, so its figures are left out. Run it again to include them.")]}

    def _verify(self, a, spec, frame, raw, primary, cancel) -> dict:
        """Compute the same analysis with the other engine and compare the raw numbers."""
        others = [e for n, e in engines.ENGINES.items() if n != primary.name and e.supports(a.id)]
        usable = [e for e in others if e.available()[0]]
        if not usable:
            return verify.skipped(others[0].available()[1] if others else
                                  "no second engine can run this analysis yet")
        second = usable[0]
        try:
            raw2 = second.run(a.id, frame, a.options(spec), a.roles_for_frame(spec, frame), cancel=cancel)
        except engines.EngineCancelled:
            raise
        except engines.EngineError as e:
            return verify.skipped(e.english)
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
        guessed = a.level_guessed(spec, ds)
        first = [analyses.Check(rt("Category, rating or number?"), "warn", rt(
            "Not confirmed yet: {variables}. The program guessed from the values and uses this guess.",
            variables=_measured(ds, guessed)), "level")] if guessed else []
        if not a.needs_engine_for_checks:
            return first + a.assumptions(spec, ds)
        eng, _note = engines.choose_engine(a.id, self.engine_name)
        frame = a.frame(spec, ds)
        raw = eng.run(a.id, frame, a.options(spec), a.roles_for_frame(spec, frame), cancel=cancel)
        self._cache[self._cache_key(spec, eng)] = raw
        return first + a.assumptions(spec, ds, raw)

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

        def item_html(i):
            imgs = []
            if with_charts:
                for c in self.charts(i):
                    src = "data:image/svg+xml;base64," + base64.b64encode(c.svg.encode("utf-8")).decode("ascii")
                    imgs.append({"src": src, "title": c.title, "width": c.width, "height": c.height})
            return results.render_html(self._for_report(i) if with_charts else i.result, full_page=False, charts=imgs)
        body = "<hr>".join(item_html(i) for i in self.plan if i.result)
        return f"<html><head><meta charset='utf-8'><style>{results.CSS}</style></head><body>{body}</body></html>"

    def data_text(self) -> str:
        ds = self.dataset
        if ds is None:
            return ""
        name = os.path.basename(ds.source.get("file", "")) or "data"
        if ds.source.get("filters") and self.base is not None:
            current = rt("Data: {file}; selected cases: {condition} ({n} of {total}).", file=name,
                         condition=_and(ds.source["filters"]), n=ds.n_cases, total=self.base.n_cases)
        else:
            current = rnt("Data: {file}; {n} case.", "Data: {file}; {n} cases.", ds.n_cases, file=name)
        records = [i.result.get("data") for i in self.plan if i.result]
        if any(r and self._other_data(r) for r in records):
            # the results do not all come from the data in use now: name every source
            lines = []
            for r in records:
                line = results.data_line(r) if r else rt("data not recorded")
                if line not in lines:
                    lines.append(line)
            text = rt("Data: {data}.", data="; ".join(lines))
            return text + (" " + rt("The data of each analysis are given with it.") if len(lines) > 1 else "")
        return current

    def _other_data(self, rec: dict) -> bool:
        now = self._data_record(None)
        return any(rec.get(k) != now[k] for k in ("file", "sha256", "n_cases", "filters"))

    def report_docx(self, path: str, png=None, with_charts: bool = True) -> dict:
        """Word report (APA 7). png(chart) -> PNG bytes renders the figures (the window passes one)."""
        from .export_docx import build_docx
        items = [(self._for_report(i), self.charts(i)) if with_charts and png else (i.result, [])
                 for i in self.plan if i.result]
        return build_docx(path, self.title or rt("Results"), items, self.data_text(), png)

    def report_xlsx(self, path: str) -> dict:
        from .export_xlsx import build_xlsx
        return build_xlsx(path, self.title or rt("Results"), [i.result for i in self.plan if i.result], self.data_text())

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
            raise analyses.SpecError(tr("Run the analysis first; a script is made for the engine that computed it."))
        language = language or langs[0]
        if language not in langs:
            raise analyses.SpecError(
                tr("This analysis was computed with {done}, so only that script is available. Run it with {wanted} "
                   "(Settings > Engine) to get its script.", done=" + ".join(engines.ENGINE_LABELS[n] for n in langs),
                   wanted=engines.ENGINE_LABELS.get(language, language)))
        if not self.is_current(item):
            raise analyses.SpecError(
                tr("This result was computed from other data ({data}) than the data in use now, so a script would not "
                   "reproduce it. Open those data again or run the analysis again.",
                   data=results.data_line(item.result["data"])))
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
                s.data_warning = tr("The data file was located at a new place: {path}.", path=data_file)
            if saved.get("sha256") and saved["sha256"] != ds.source["fingerprint"]["sha256"]:
                s.data_warning = ((s.data_warning + " ") if s.data_warning else "") + (
                    tr("The data file has changed since the project was saved, so the stored results may "
                       "not match the data any more. Re-run the plan to update them."))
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
        s.rewrite()
        return s
