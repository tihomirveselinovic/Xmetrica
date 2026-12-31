# Xmetrica

[![tests](https://github.com/tihomirveselinovic/Xmetrica/actions/workflows/tests.yml/badge.svg)](https://github.com/tihomirveselinovic/Xmetrica/actions/workflows/tests.yml)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25615602.svg)](https://doi.org/10.5281/zenodo.25615602)

Free statistics program for students and researchers, for the everyday analyses of a thesis or
a research paper. Every analysis can run in **R** or in **Python**: you choose the engine, and the
two engines check each other.

> Version 1.4: descriptive statistics, frequencies, an overview of missing values, t-tests, one-way ANOVA with
> post hoc tests, two-way ANOVA with simple effects, repeated-measures ANOVA, cross tables with the chi-square test, Fisher's exact test and Cramér's V, Pearson
> and Spearman correlations, linear regression with blocks of predictors, dummy variables and robust
> standard errors, binary logistic regression with odds ratios, mediation with bootstrap confidence intervals,
> moderation with simple slopes, and the rank-based tests (Mann-Whitney U,
> Wilcoxon signed-rank, Kruskal-Wallis with Dunn's test, Friedman), scale reliability
> (Cronbach's alpha, McDonald's omega) and exploratory factor analysis. The windows, the results and the reports can be in English or Bosnian. Results come with charts and are
> exported as a Word report in APA 7 style (editable tables, figures) or an Excel workbook. Data can
> be recoded (text answers of a survey become numbers), computed, scored and filtered; the steps are kept in the project, can be changed later
> and are repeated by the scripts, the data file is never changed (the transformed data can be saved
> as CSV or Excel).

**Documentation:** [user guide](docs/guide/index.md) (also in the program under **Help > User guide**,
and as a PDF with each release), [list of analyses](docs/analyses.md),
[validation report](docs/validation-report.md), [project website](https://tihomirveselinovic.github.io/Xmetrica/).

**Questions and discussion:** join the [Xmetrica User Group](https://groups.google.com/g/xmetrica) to ask questions,
suggest features and get news about new releases. You can also help validate Xmetrica by comparing its results
with the statistics program you already use.

## How it works

Xmetrica leads you through six steps:

1. **Data** - open CSV or text, Excel, SPSS (.sav) or Stata (.dta) files. The original file is
   never changed.
2. **Variables** - check the measurement level (nominal, ordinal, scale), labels and
   missing-value codes.
3. **Question** - say what you want to find out (describe data, compare groups, relationship,
   predict an outcome, check a scale). Xmetrica suggests the analysis that fits.
4. **Check assumptions** - before running, Xmetrica checks whether the analysis fits your data.
5. **Results** - APA-style tables, plus every result in plain words.
6. **Report** - a methods text for your paper, the full report (web page or text) and scripts.

Users who know which analysis they want can skip the steps and use the **Analyze** menu.

Every analysis is added to the **analysis plan**. The plan is saved in the project file
(`.xmetrica`) and can be re-run at any time, for example after the data have changed.

## Reproducible by design

- For every analysis Xmetrica writes a **script** in the language of the engine that computed it
  (R or Python; both when the result was checked with both engines). The script gives the same
  numbers without Xmetrica.
- The project file is open, documented JSON ([docs/project-format.md](docs/project-format.md)).
- Results are stored in an engine-independent format ([docs/result-format.md](docs/result-format.md)).
- A command line runs projects without the window:

```
xmetrica describe survey.sav age income --engine python --verify
xmetrica run analysis.xmetrica --out report.txt
xmetrica script analysis.xmetrica a1 --language r
xmetrica selftest
```

## Accuracy

With **Settings > Check every result with both engines**, each analysis is computed in R and in
Python and the numbers are compared; the result then says, for example, "R 4.5.1 and Python 3.12
give the same numbers (largest difference 4e-15)". Differences larger than 1e-8 are reported.

Every analysis is checked against independent reference values (published results, certified
data sets, exact or 30-digit computations), the two engines must agree, and edge cases are
tested. See [VALIDATION.md](VALIDATION.md) and the table of analyses in
[docs/analyses.md](docs/analyses.md).

## Planned versions

| Version | Content |
|---|---|
| 0.1 | Structure of the program, data import, descriptive statistics |
| 0.2 | t-tests, frequencies, cross tables, chi-square and Fisher's exact test (done) |
| 0.3 | Correlations, one-way ANOVA and post hoc tests (done) |
| 0.4 | Linear regression (blocks, VIF, diagnostics, robust standard errors), charts (done) |
| 0.5 | Word and Excel export (APA tables), data transformations (done) |
| 0.6 | Logistic regression (done) |
| 0.7 | Non-parametric tests (done) |
| 1.0 | Stable package, user guide, published validation (done) |
| 1.1 | Scale reliability: Cronbach's alpha, McDonald's omega (done) |
| 1.2 | Exploratory factor analysis, new look, Bosnian windows, dark theme (done) |
| 1.3 | Results and reports in Bosnian (done) |
| 1.4 | Two-way and repeated-measures ANOVA, mediation and moderation, overview of missing values, survey answers as numbers, licence list and software bill of materials (done) |

## Installation

Windows installer: see the [Releases page](https://github.com/tihomirveselinovic/Xmetrica/releases). R is
included in the installer; each release also has the user guide and the validation report as PDF, and a software bill of materials (CycloneDX).
To build it yourself, see [HOW_TO_BUILD_INSTALLER.txt](HOW_TO_BUILD_INSTALLER.txt).

From source: Python 3.11+, `pip install PySide6 pandas numpy scipy statsmodels openpyxl pyreadstat`, and R
with the `jsonlite` package for the R engine. Start with `python run_xmetrica.py`.
Tests: `python tests/run_tests.py`.

## How to cite

Veselinović, T. (2027). *Xmetrica* (Version 1.4.0) [Computer software]. Zenodo.
https://doi.org/10.5281/zenodo.25615602

Give the version you used; **Help > How to cite** has the reference with that version, ready to copy. This DOI
stands for all versions; the DOI of a single version is on the Zenodo page it leads to.

## Licence

Copyright (C) 2026 Tihomir Veselinović. Free software under the GNU General Public License,
version 3 or later (see [LICENSE](LICENSE)). The icons are from [Tabler Icons](https://tabler.io/icons) (MIT licence).
The components of the installer and their licences are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Xmetrica can read data files in the SPSS (.sav) and Stata (.dta) formats. SPSS is a trademark of
IBM; Stata is a trademark of StataCorp. Xmetrica is independent software and is not affiliated
with them.
