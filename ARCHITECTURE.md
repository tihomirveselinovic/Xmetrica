# Xmetrica architecture

The interface and the engines are exchangeable. They meet only in two documented JSON formats:
the **analysis specification** and the **result**.

```
 Window (Qt)  /  command line
        |
   core.Session  (facade: data, analysis plan, run, report, scripts, project)
        |
   data layer          analyses (registry)              engines (registry)
   Dataset +           roles, options, validation,       R: Rscript engine.R job.json
   Variable            assumption checks, result          Python: NumPy / SciPy
   (CSV, Excel,        layout, plain-words text,          -> raw numbers only
    SPSS, Stata)       methods text, script code
        |                       |
        +------ specification --+--> engine --> raw numbers --> result (JSON)
                                                                    |
                                                  renderers: screen (HTML), text, report
```

## Layers

| Layer | Module | Responsibility |
|---|---|---|
| Data | `xmetrica/data` | `Dataset` (pandas frame + `Variable` descriptions: type, measurement level, label, value labels, missing codes); readers for CSV/Excel/SPSS/Stata |
| Analyses | `xmetrica/analyses` | One `AnalysisDef` per analysis: roles, default options, validation, assumption checks, building the result from raw numbers, script code |
| Engines | `xmetrica/engines` | `Engine` interface; `REngine` (separate R process) and `PythonEngine`; capability registry and fallback (`choose_engine`) |
| Results | `xmetrica/results.py` | Result format and renderers (text, HTML) |
| Core | `xmetrica/core.py` | `Session`: the only entry point for the window and the command line |
| Project | `xmetrica/project.py` | `.xmetrica` file: data link, variable descriptions, plan, results |
| Scripts | `xmetrica/scripts.py` | Stand-alone R and Python scripts per analysis |
| Interface | `xmetrica/gui`, `xmetrica/cli.py` | Guided steps + Analyze menu; command line |

## Rules

- Engines return **raw numbers only**. Everything the user sees (tables, wording, notes) is built
  once, in the analysis definition, so both engines produce identical output.
- An analysis is available in an engine only when both engines agree on it in the tests
  (`tests/test_core.py`), unless it is explicitly marked as engine-specific.
- Every analysis provides R and Python script code that reproduces the engine numbers; the
  tests run those scripts.
- The result layout is protected by golden files (`tests/golden`).

## Adding an analysis

1. `xmetrica/analyses/<name>.py`: an `AnalysisDef` subclass (roles, defaults, `validate`,
   `assumptions`, `build_result`, `script_body`), registered in `analyses/__init__.py`.
2. Python engine: a function in `engines/python_engine.py`.
3. R engine: `analysis_<name>` in `engines/r/engine.R` (or `designs.R`, which it reads), and the id in `R_ANALYSES`.
4. Tests: engines agree, known values, scripts reproduce, golden result.
5. Guided mode picks it up through its `question`.
