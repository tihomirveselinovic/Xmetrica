"""Data layer: data sets, variable descriptions and data files.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from .dataset import MEASURES, Dataset, Variable  # noqa: F401
from .io import FILE_FILTER, WRITE_FILTER, DataError, fingerprint, read_data, write_data  # noqa: F401
