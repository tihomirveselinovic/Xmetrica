"""The R engine: runs R in a separate process (Rscript engine.R job.json).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from ..applog import get_logger
from ..paths import app_base_dir, resource_path
from .base import Engine, EngineCancelled, EngineError

R_ANALYSES = {"descriptives", "ttest_one", "ttest_independent", "ttest_paired", "frequencies", "crosstab", "correlation", "anova_oneway", "regression_linear", "regression_logistic",
              "mannwhitney", "wilcoxon_paired", "wilcoxon_one", "kruskal", "friedman", "reliability",
              "factor"}
DESIGNS = {"anova_twoway", "anova_rm", "missing_overview", "mediation", "moderation"}      # in designs.R
R_ANALYSES |= DESIGNS
log = get_logger()


def find_rscript(custom: str | None = None) -> str | None:
    """The bundled R first, then a user setting, the XMETRICA_RSCRIPT variable, PATH, Program Files."""
    candidates = []
    base = app_base_dir()
    candidates += [os.path.join(base, "R", "bin", "Rscript.exe"),
                   os.path.join(base, "R", "bin", "x64", "Rscript.exe"),
                   os.path.join(base, "R", "bin", "Rscript")]
    if custom:
        candidates.insert(0, custom)
    env = os.environ.get("XMETRICA_RSCRIPT")
    if env:
        candidates.insert(0, env)
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    found = shutil.which("Rscript")
    if found:
        return found
    if sys.platform == "win32":
        for root in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                     os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
            rdir = os.path.join(root, "R")
            if os.path.isdir(rdir):
                for ver in sorted(os.listdir(rdir), reverse=True):
                    p = os.path.join(rdir, ver, "bin", "Rscript.exe")
                    if os.path.isfile(p):
                        return p
    return None


def _kill_tree(proc):
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        proc.kill()


class REngine(Engine):
    name = "r"
    label = "R"

    def __init__(self, rscript: str | None = None):
        self.custom = rscript
        self._version: str | None = None

    def rscript(self) -> str | None:
        return find_rscript(self.custom)

    def available(self):
        rs = self.rscript()
        if not rs:
            return False, "R was not found. Install R from https://cran.r-project.org or set its path in Settings."
        return True, rs

    def supports(self, analysis_id):
        return analysis_id in R_ANALYSES

    def info(self):
        return {"name": self.name, "label": self._version or "R", "version": self._version or ""}

    def run(self, analysis_id, frame, options, roles, cancel=None, timeout=3600):
        rs = self.rscript()
        if not rs:
            raise EngineError(self.available()[1])
        if analysis_id not in R_ANALYSES:
            raise EngineError(f"The R engine cannot run '{analysis_id}' yet.")
        with tempfile.TemporaryDirectory(prefix="xmetrica_") as tmp:
            data_csv = os.path.join(tmp, "data.csv")
            frame.to_csv(data_csv, index=False, na_rep="NA", encoding="utf-8")
            out = os.path.join(tmp, "result.json")
            job = {"analysis": analysis_id, "data": data_csv, "options": options, "roles": roles,
                   "output": out}
            if analysis_id in DESIGNS:
                job["code"] = resource_path("engines", "r", "designs.R")
            job_path = os.path.join(tmp, "job.json")
            with open(job_path, "w", encoding="utf-8") as f:
                json.dump(job, f)
            cmd = [rs, "--vanilla", resource_path("engines", "r", "engine.R"), job_path]
            log.info("R engine: %s", cmd)
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            rlog_path = os.path.join(tmp, "r.log")
            with open(rlog_path, "w", encoding="utf-8", errors="replace") as rlog:
                proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=rlog,
                                        stderr=subprocess.STDOUT, creationflags=flags)
                t0 = time.time()
                while proc.poll() is None:
                    if cancel is not None and cancel.is_set():
                        _kill_tree(proc)
                        raise EngineCancelled("Cancelled.")
                    if time.time() - t0 > timeout:
                        _kill_tree(proc)
                        raise EngineError("R did not finish in time.")
                    time.sleep(0.05)
            if not os.path.isfile(out):
                with open(rlog_path, encoding="utf-8", errors="replace") as f:
                    msg = f.read()[-2000:]
                raise EngineError(f"R stopped without a result.\n{msg}")
            with open(out, encoding="utf-8") as f:
                raw = json.load(f)
        if "error" in raw:
            raise EngineError(f"R: {raw['error']}")
        meta = raw.pop("_engine", {})
        self._version = meta.get("r_version", self._version)
        return raw
