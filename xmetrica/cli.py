"""Command line.

    xmetrica engines
    xmetrica describe DATA VAR [VAR ...] [--engine r|python] [--percentiles weighted|linear] [--json]
    xmetrica run PROJECT.xmetrica [--engine r|python] [--out report.txt] [--save]
    xmetrica script PROJECT.xmetrica ITEM --language r|python [--out file]
    xmetrica selftest

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__, analyses, engines, results
from .core import Session
from .data import DataError
from .i18n import report_in, report_languages
from .project import DataFileMissing, ProjectError

COMMANDS = ("engines", "describe", "run", "script", "selftest")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="xmetrica", description=f"Xmetrica {__version__} command line")
    p.add_argument("--report-language", choices=list(report_languages()), default="en",
                   help="the language of the results (default: en)")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("engines", help="show which engines are available")
    d = sub.add_parser("describe", help="descriptive statistics for variables of a data file")
    d.add_argument("data")
    d.add_argument("variables", nargs="+")
    d.add_argument("--engine", choices=list(engines.ENGINES), default=engines.DEFAULT_ENGINE)
    d.add_argument("--percentiles", choices=["weighted", "linear"], default="weighted")
    d.add_argument("--json", action="store_true", help="print the result as JSON")
    d.add_argument("--verify", action="store_true", help="check the result with the second engine")
    r = sub.add_parser("run", help="run every analysis of a project")
    r.add_argument("project")
    r.add_argument("--engine", choices=list(engines.ENGINES))
    r.add_argument("--out", help="write the report to this file: .docx (Word, APA 7), .xlsx, .html or text")
    r.add_argument("--save", action="store_true", help="store the new results in the project")
    r.add_argument("--verify", action="store_true", help="check every result with the second engine")
    r.add_argument("--data", help="the data file, if it was moved since the project was saved")
    s = sub.add_parser("script", help="R or Python script that reproduces one analysis")
    s.add_argument("project")
    s.add_argument("item", help="analysis id in the plan, e.g. a1")
    s.add_argument("--language", choices=["r", "python"],
                   help="default: the engine that computed the result")
    s.add_argument("--out")
    sub.add_parser("selftest", help="check that the engines compute correctly")
    return p


def _png_renderer():
    """Charts as PNG for a Word report; needs Qt (without a screen it draws off-screen)."""
    try:
        from PySide6.QtGui import QGuiApplication
        if QGuiApplication.instance() is None:
            if not os.environ.get("DISPLAY") and sys.platform.startswith("linux"):
                os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
            _png_renderer.app = QGuiApplication([])
        from .gui.chartimg import png_bytes
        return png_bytes
    except Exception:
        return None


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    with report_in(args.report_language):
        return _run(args)


def _run(args) -> int:
    try:
        if args.command == "engines":
            for name, eng in engines.ENGINES.items():
                ok, msg = eng.available()
                print(f"{name:7s} {'available' if ok else 'NOT available'}  {msg}")
            return 0
        if args.command == "describe":
            s = Session(engine=args.engine, verify=args.verify)
            s.open_data(args.data)
            spec = analyses.get("descriptives").new_spec({"variables": args.variables},
                                                         {"percentile_method": args.percentiles})
            item = s.add_and_run(spec)
            print(json.dumps(item.result, indent=2) if args.json else results.render_text(item.result))
            return 0
        if args.command == "run":
            s = Session.load(args.project, data_file=args.data)
            if s.data_warning:
                print(f"Warning: {s.data_warning}", file=sys.stderr)
            if args.engine:
                s.engine_name = args.engine
            if args.verify:
                s.verify = True
            s.run_all()
            failed = [i for i in s.plan if i.error
                      or (i.result or {}).get("verification", {}).get("status") == "disagree"]
            text = s.report_text()
            for i in failed:
                text += f"\n{i.id} {i.title}: FAILED - {i.error or 'engines disagree'}\n"
            ext = os.path.splitext(args.out or "")[1].lower()
            if ext == ".docx":
                s.report_docx(args.out, png=_png_renderer())
            elif ext == ".xlsx":
                s.report_xlsx(args.out)
            elif ext in (".html", ".htm"):
                with open(args.out, "w", encoding="utf-8") as f:
                    f.write(s.report_html())
            elif args.out:
                with open(args.out, "w", encoding="utf-8") as f:
                    f.write(text)
            if not args.out or ext in (".docx", ".xlsx", ".html", ".htm"):
                print(text)
            if args.save:
                s.save(args.project)
            return 1 if failed else 0
        if args.command == "script":
            s = Session.load(args.project)
            code = s.script(s.item(args.item), args.language)
            if args.out:
                with open(args.out, "w", encoding="utf-8") as f:
                    f.write(code)
            else:
                print(code)
            return 0
        if args.command == "selftest":
            from .selftest import run_selftest
            ok, report = run_selftest()
            print(report)
            return 0 if ok else 1
    except (DataError, ProjectError, analyses.SpecError, engines.EngineError, KeyError) as e:
        print(f"Error: {e}", file=sys.stderr)
        if isinstance(e, DataFileMissing):
            print("Give its new place with --data FILE.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
