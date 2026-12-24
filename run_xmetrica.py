"""Start Xmetrica.

    run_xmetrica.py [project.xmetrica]        window
    run_xmetrica.py <command> ...             command line (engines, describe, run, script, selftest)
    run_xmetrica.py --selftest REPORT.txt     self-test for the installer build
    run_xmetrica.py --selftest-gui REPORT.txt
    run_xmetrica.py --manual GUIDE.pdf         the user guide as PDF
    run_xmetrica.py --validation REPORT.pdf    the validation report (published values, R = Python) as PDF

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
import sys


def _write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text + "\n")


def main() -> int:
    args = sys.argv[1:]
    if args and args[0] == "--selftest":
        from xmetrica.selftest import run_selftest
        ok, report = run_selftest()
        _write(args[1], report) if len(args) > 1 else print(report)
        return 0 if ok else 1
    if args and args[0] == "--selftest-gui":
        from xmetrica.gui.selftest_gui import run_gui_selftest
        try:
            ok, report = run_gui_selftest()
        except Exception as e:  # report every failure in the file
            import traceback
            ok, report = False, "GUI SELFTEST FAILED\n" + traceback.format_exc()
        _write(args[1], report) if len(args) > 1 else print(report)
        return 0 if ok else 1
    if args and args[0] in ("--manual", "--validation") and len(args) > 1:
        from xmetrica.manual import write_pdf
        if args[0] == "--manual":
            write_pdf(args[1])
            return 0
        from xmetrica.validation import build_report
        ok, md = build_report()
        write_pdf(args[1], md, title="Xmetrica validation report")
        if len(args) > 2:                         # also as Markdown (for the web pages)
            _write(args[2], md)
        return 0 if ok else 1
    from xmetrica.cli import COMMANDS
    if args and args[0] in COMMANDS:
        from xmetrica.cli import main as cli_main
        return cli_main(args)
    from xmetrica.gui import main as gui_main
    return gui_main(args[0] if args else None)


if __name__ == "__main__":
    sys.exit(main())
