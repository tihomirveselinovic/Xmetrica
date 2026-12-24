"""python -m xmetrica <command> ...: the command line (engines, describe, run, script, selftest).

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
import sys

from .cli import main

sys.exit(main())
