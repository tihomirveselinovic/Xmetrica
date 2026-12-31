# PyInstaller build specification for Xmetrica (one-folder build).
# Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
import os
from PyInstaller.utils.hooks import collect_submodules

root = os.path.abspath(os.path.join(SPECPATH, ".."))
icon = os.path.join(root, "xmetrica", "resources", "xmetrica.ico")

a = Analysis(
    [os.path.join(root, "run_xmetrica.py")],
    pathex=[root],
    datas=[
        (os.path.join(root, "xmetrica", "engines", "r", "*.R"), "xmetrica/engines/r"),
        (os.path.join(root, "xmetrica", "resources"), "xmetrica/resources"),
        (os.path.join(root, "examples"), "examples"),
        (os.path.join(root, "LICENSE"), "."),
        (os.path.join(root, "docs"), "docs"),                 # user guide (Help > User guide, PDF)
        (os.path.join(root, "VALIDATION.md"), "."),
    ],
    hiddenimports=collect_submodules("pyreadstat") + ["openpyxl", "scipy.stats", "statsmodels.api",
                                                      "statsmodels.stats.diagnostic", "statsmodels.stats.stattools",
                                                      "statsmodels.stats.outliers_influence"],
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "PIL", "lxml"],
    noarchive=False,
)
# Parts of Qt that Xmetrica does not use; without them the program is smaller and fewer licences apply.
UNUSED = ("qt6pdf", "qpdf", "qt6virtualkeyboard", "qtvirtualkeyboardplugin", "qt6qml", "qt6quick", "opengl32sw")
a.binaries = [b for b in a.binaries if not os.path.basename(b[0]).lower().startswith(UNUSED)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Xmetrica",
    icon=icon if os.path.isfile(icon) else None,
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Xmetrica", upx=False)
