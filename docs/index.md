# Xmetrica

Free statistics program for students and researchers, for the everyday analyses of a thesis or a
research paper. Every analysis can run in **R** or in **Python**: you choose the engine, and the two
engines check each other.

- **Download:** the Windows installer is on the [Releases page](https://github.com/tihomirveselinovic/Xmetrica/releases).
- **User guide:** [read it here](guide/index.md), or download it as a PDF with each release.
- **Analyses:** [what each analysis computes, assumes and reports](analyses.md).
- **Accuracy:** [validation report](validation-report.md) - every analysis against published and
  certified reference values, and R against Python.
- **Source code:** [github.com/tihomirveselinovic/Xmetrica](https://github.com/tihomirveselinovic/Xmetrica)
  (GNU General Public License, version 3 or later).

## What it does

Descriptive statistics and frequencies; t-tests and one-way ANOVA with post hoc tests;
Mann-Whitney U, Wilcoxon, Kruskal-Wallis and Friedman tests; cross tables with the chi-square test,
Fisher's exact test and Cramér's V; Pearson and Spearman correlations; linear regression with blocks
of predictors and diagnostics; binary logistic regression. Results come in APA style, in plain words
and with charts, and are exported to Word (APA 7) or Excel. Data can be recoded, computed, scored and
filtered, and every analysis can be reproduced with an R or Python script.

Xmetrica reads CSV, Excel, SPSS (.sav) and Stata (.dta) files. SPSS is a trademark of IBM; Stata is
a trademark of StataCorp. Xmetrica is independent software and is not affiliated with them.
