# 8. Projects and the command line

## Project files

A project (`.xmetrica`) keeps everything about one piece of work:

- where the data file is, with a fingerprint of its contents;
- the descriptions of the variables (labels, measurement levels, value labels, missing codes);
- the transformations;
- the analysis plan with every result.

The data themselves are not copied into the project, so a project is small and the data stay
where they are. Keep the project and the data together when you move or share them; if the data
file is not found, Xmetrica asks where it is.

Use **File > Save project** (Ctrl+S), **Save project as...** and **Open project...** (Ctrl+O).
Xmetrica asks before closing when there are unsaved changes.

The format is open and documented JSON ([project format](../project-format.md),
[result format](../result-format.md)), so other programs can read the results.

## The command line

The same computations run without the window. From the source code the command is
`python -m xmetrica` (below shortened to `xmetrica`). The installed program accepts the same
commands (`Xmetrica.exe run ...` in the installation folder); as a window program it does not print
to the console, so use it with `--out` to write the report to a file.

| Command | What it does |
|---|---|
| `xmetrica engines` | Shows which engines are available. |
| `xmetrica describe DATA VAR [VAR ...]` | Descriptive statistics of variables in a data file. Options: `--engine r` or `python`, `--verify`, `--json`. Before the command, `--report-language bs` gives the results of any command in Bosnian (from version 1.3). |
| `xmetrica run PROJECT.xmetrica` | Runs every analysis of a project. `--out report.docx` (or `.xlsx`, `.html`, `.txt`) writes the report; `--save` stores the new results in the project; `--verify` checks with both engines; `--data FILE` gives the data file if it was moved. |
| `xmetrica script PROJECT.xmetrica ITEM --language r` | Writes the R (or Python) script of one analysis of the plan. |
| `xmetrica selftest` | Checks that the engines compute correctly. |

Example: update the report of a project after the data were corrected:

```
xmetrica run thesis.xmetrica --verify --out results.docx
```
