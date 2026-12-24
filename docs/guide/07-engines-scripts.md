# 7. Engines, checks and scripts

## Two engines

Every analysis in Xmetrica can be computed by two independent engines:

- **R** - written in base R (the `jsonlite` package only exchanges data with the program);
- **Python** - NumPy and SciPy, plus statsmodels for linear and logistic regression.

The window, the tables and the reports are the same whichever engine computed a result. Choose the
engine in **Settings > Engine**; R is the default. If the chosen engine is not available (for
example R is not installed), the other one is used and the result says so.

## Checking every result with both engines

With **Settings > Check every result with both engines (R and Python)**, each analysis is computed
twice and the numbers are compared. The result then says, for example:

> Checked with a second engine: R 4.5.1 and Python 3.12.10 give the same numbers (largest relative
> difference 1e-15).

Differences larger than 1e-8 (relative) are reported with the numbers that differ. This takes a
little longer and is worth turning on for the analyses of a thesis or paper.

## How accuracy is checked

Each analysis is tested against independent reference values: published examples, certified data
sets (NIST), exact rational arithmetic or 30-digit computations. Both engines must agree, edge cases
(missing values, ties, small groups, text codes) are tested, and the generated scripts must
reproduce the numbers. The tests run automatically on Windows and Linux for every change. The
details are in the [validation report](../validation-report.md); **Help > Check engines (self-test)**
repeats a set of these checks on your own computer.

## Scripts

For every analysis Xmetrica can write a script that gives the same numbers without Xmetrica:
**Save script...** on the Report page. The script is in the language of the engine that computed
the result; when the result was checked with both engines, you can choose R or Python.

A script:

- reads the original data file;
- repeats the transformations and the selection of cases;
- runs the analysis with standard functions (for example R's `t.test`, `wilcox.test`, `lm`,
  `glm`, or SciPy and statsmodels in Python) and prints the results.

Scripts make the analysis reproducible: they can be attached to a paper, checked by a supervisor
or a reviewer, or extended.
