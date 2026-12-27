"""The project file (.xmetrica): link to the data, variable descriptions, the analysis plan
(specifications) and their latest results. Plain, documented JSON (docs/project-format.md).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import json
import os

from . import __version__
from .i18n import tr

EXTENSION = ".xmetrica"
FORMAT = "xmetrica.project"
FORMAT_VERSION = 1


class ProjectError(Exception):
    pass


class DataFileMissing(ProjectError):
    """The project's data file is not where the project says. The window offers to locate it."""

    def __init__(self, path: str):
        super().__init__(tr("The data file of this project was not found:\n{path}\n\nIt may have been moved or renamed.",
                            path=path))
        self.path = path


def project_to_dict(session) -> dict:
    ds = session.dataset
    data = None
    if ds is not None:
        src = dict(ds.source)
        data = {"file": src.get("file", ""), "format": src.get("format", "csv"),
                "options": src.get("options", {}),
                "fingerprint": src.get("fingerprint"),
                "variables": [v.to_dict() for v in ds.variables]}
        if session.steps:
            data["steps"] = [dict(st) for st in session.steps]
    return {"format": FORMAT, "version": FORMAT_VERSION, "created_by": f"Xmetrica {__version__}",
            "title": session.title, "settings": {"engine": session.engine_name, "verify": session.verify},
            "data": data,
            "plan": [{"id": it.id, "spec": it.spec, "result": it.result} for it in session.plan]}


def save_project(session, path: str) -> None:
    if not path.lower().endswith(EXTENSION):
        path += EXTENSION
    d = project_to_dict(session)
    if d["data"] and d["data"]["file"]:
        d["data"]["file"] = _relative(d["data"]["file"], os.path.dirname(os.path.abspath(path)))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load_project_dict(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise ProjectError(tr("Could not open {file}: {why}", file=os.path.basename(path), why=e)) from e
    if d.get("format") != FORMAT:
        raise ProjectError(tr("{file} is not an Xmetrica project.", file=os.path.basename(path)))
    if int(d.get("version", 0)) > FORMAT_VERSION:
        raise ProjectError(tr("This project was made by a newer Xmetrica. Please update the program."))
    data = d.get("data")
    if data and data.get("file") and not os.path.isabs(data["file"]):
        data["file"] = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(path)), data["file"]))
    return d


def _relative(file: str, base: str) -> str:
    try:
        return os.path.relpath(file, base)
    except ValueError:  # another drive on Windows
        return file
