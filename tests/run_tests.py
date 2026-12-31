"""All tests:  python tests/run_tests.py  [--update-golden]

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import test_anova  # noqa: E402
import test_categorical  # noqa: E402
import test_charts  # noqa: E402
import test_core  # noqa: E402
import test_correlation  # noqa: E402
import test_export  # noqa: E402
import test_gui_menus  # noqa: E402
import test_new_14  # noqa: E402
import test_logistic  # noqa: E402
import test_look  # noqa: E402
import test_nonparametric  # noqa: E402
import test_regression  # noqa: E402
import test_report_language  # noqa: E402
import test_reliability  # noqa: E402
import test_factor  # noqa: E402
import test_transform  # noqa: E402
import test_validation  # noqa: E402

if __name__ == "__main__":
    update = "--update-golden" in sys.argv
    failures = 0
    tests = [(n, f) for m in (test_core, test_categorical, test_correlation, test_anova, test_regression, test_charts, test_transform, test_export, test_logistic, test_nonparametric, test_validation, test_gui_menus, test_reliability, test_factor, test_look, test_report_language, test_new_14) for n, f in vars(m).items()
             if n.startswith("test_") and callable(f) and getattr(f, "__module__", "") == m.__name__]
    for name, fn in tests:
        try:
            fn(update) if fn.__code__.co_argcount else fn()
            print(f"ok      {name}")
        except Exception:
            failures += 1
            print(f"FAILED  {name}")
            traceback.print_exc()
    from xmetrica.gui import close_windows
    close_windows()
    print(f"\n{len(tests) - failures} passed, {failures} failed")
    print("ALL TESTS PASSED" if not failures else "TESTS FAILED")
    sys.exit(1 if failures else 0)
