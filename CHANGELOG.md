# Changes

## 1.4.0 (in development)

- **Two-way ANOVA**: both factors and their interaction (Type III), partial eta squared with confidence intervals, estimated
  marginal means with Tukey-Kramer comparisons, simple effects and a chart of the means.
- **Repeated-measures ANOVA**: Greenhouse-Geisser correction by default, Huynh-Feldt, Mauchly's test, partial and generalized
  eta squared, paired comparisons. The rank-based alternative is the Friedman test, as before.
- **Mediation** with a bootstrap confidence interval of the indirect effect (the same samples in R and Python) and **moderation**
  with simple slopes and the Johnson-Neyman limits, both with covariates and a chart.
- **Linear regression**: White's test and Ramsey's RESET. With a single predictor the text no longer says "Holding the other
  predictors constant", and dummy coding is mentioned only when there is a categorical predictor.
- **Category, rating or number?** Whole numbers with few different values can be any of these, and most files do not say which.
  The Variables page now asks. Until it is answered the analysis uses the guess, and step 4 and the result say so.
- **Text answers to numbers**: answers such as "Agree (4)" or "Agree" become numbers with value labels, for many questions at
  once. The step is kept in the project and in the scripts.
- **Overview of missing values** by variable, by case and by the combinations in which they occur. Nothing is imputed.
- Numeric variables with few whole values have a chart with one bar for each value.
- Ratings (ordinal predictors) enter a regression as numbers, as before; step 3 and step 4 now say so.
- **Help > Licences**: every component of the installation with its version and full licence text (`THIRD_PARTY_NOTICES.md`,
  `licences/`). Each release has a software bill of materials (CycloneDX). The build stops when a component is missing from
  the list. Parts of Qt that Xmetrica does not use are no longer installed.
- **Corrected:** the mouse wheel over a list or a number field no longer changes it. Until now, scrolling the Variables page
  could change the measure of a variable unnoticed.
- Files of online surveys, where the whole question is the name of a variable: short names in messages, columns of a readable
  width with the full question as a tooltip, and wide tables open several times faster.
- When indicator variables overlap only because the reference category has few cases, step 4 says so instead of advising to
  leave a predictor out.
- **Corrected:** a new project no longer starts with the choices and the search text of the previous one.
- **Corrected:** removing the step with factor scores also forgets the descriptions of these variables.

## 1.3.0 (2026-12-28)

- **Results and reports in Bosnian**: Settings > Report language. The checks of step 4, tables, sentences, charts, the
  methods text and the Word, Excel and web reports follow it; numbers have a decimal comma (p = 0,032) and the symbols (M,
  SD, df, CI) are explained below the tables. Changing the language writes the results again and computes nothing. Scripts
  and the guide stay in English. On the command line: --report-language bs.
- The messages that say why an analysis cannot run (a wrong choice of variables, too few cases, collinear predictors, R not
  found) follow the language of the windows; before, they were always in English.
- A long message in step 4 goes on in the next line instead of out of the window.
- Charts whose axis goes in steps of 2.5 show 57.5 and 62.5; before, these labels were rounded (58, 62).
- Frequencies of a variable with many different values no longer list every value that is equally frequent.
- Clicking a step before any data are open no longer leaves that step marked.
- The source code runs with Python 3.11 again.
- Small corrections of English sentences ("6 cases" instead of "6 case(s)").

## 1.2.0 (2026-12-27)

- **Exploratory factor analysis** (step 3 "Check a scale", and the Analyze menu): KMO and Bartlett's test, the number
  of factors by parallel analysis with a scree plot, principal axis factoring or maximum likelihood, direct oblimin or
  varimax rotation, communalities, correlations of the factors and measures of fit. Pearson or polychoric correlations.
  From the result, factor scores can be saved as new variables, and the reliability of the items of a factor can be
  computed. Both engines have their own code and agree to about 12 digits; no additional R packages are needed.
- **New look, part 1**: one palette, clearer controls (lists, check boxes, fields), icons for the steps, questions and
  buttons, and on every page one main button that leads on. Steps that are done have a check mark.
- **New look, part 2**: the analysis plan is on the left below the steps, so data and results have the whole width.
  The first page lists the last projects and data files (also **File > Open recent**). Short messages appear at
  the top of the window and no longer move the page, and opening other data goes to the Data page.
- **New look, part 3**: a result begins with its findings in plain words; diagnostics, further tables and the methods
  text open with a click, and what you open stays open for the next results. In step 3 the variables and the other
  choices stand side by side and fit on the page; from nine variables on there is a search field, and Enter ticks
  the only match. The Report page lists the analyses with their findings instead of repeating all tables. Exports
  still have everything. Words in tables are aligned left, numbers right (in Word and Excel centred).
- **Bosnian windows**: Settings > Program language. Results, reports, the checks of step 4 and the guide stay in English for now. Other languages can be
  added as a file (`xmetrica/resources/lang`, `tools/collect_texts.py`).
- **Dark look**: Settings > Appearance (light, dark, or the same as in Windows). Exported charts and reports stay white.
- **Keyboard**: Ctrl+1 to Ctrl+6 for the steps, Ctrl+Enter for the main button of the page, Ctrl+F for the search.
- Long variable labels no longer make the window wider than a small screen.
- When the shown analysis is removed from the plan, its result is no longer left on the Results page.
- **Help > How to cite** gives the DOI of Xmetrica (Zenodo), which stands for all versions.

## 1.1.0 (2026-12-24)

- **Scale reliability** (step 3 "Check a scale", and the Analyze menu): Cronbach's alpha with Feldt's exact
  confidence interval, standardized alpha, McDonald's omega, the Spearman-Brown coefficient for two items, and
  for each item the item-total correlation, alpha if deleted and the loading. Step 4 points out items that must be
  reversed. **Make the scale score...** under the result makes the score of the same items.
- **Help > How to cite**: the reference with the version in use (APA 7, BibTeX) and a sentence for the methods
  section, ready to copy.
- Every result now says which data it was computed from. **Corrected:** when other data were opened while the
  plan had results, the report named only the new data, and the charts and scripts of the older results were
  made from the new data. The report now names the data of each analysis, and charts and scripts are not offered
  for results from other data.
- **Corrected:** the lists of step 3 did not follow a change of the measurement level or label on the Variables
  page; they kept the old level until the data were opened again.
- The windows are closed in a fixed order when the program ends (it could crash at the very end after a dialog).

## 1.0.0

The first stable version. Changes since release candidate 1:

- Fixed: **Help > User guide** (and F1) did not open the guide in 1.0.0rc1.
- Regression: a categorical predictor with more than 30 categories (such as an ID) is refused with an
  explanation, now in logistic regression too; step 4 warns when a predictor has more than 20 categories
  or few cases per category.
- Fixed: linear regression with a case that is alone in its category. Step 4 failed with the Python engine,
  and R showed rounding noise for that case's Cook's distance; now both engines leave it empty and step 4
  explains it. HC3 standard errors, which do not exist in this situation, are refused with an explanation.
- Fixed: a few messages still announced features as "coming" that have been in the program for a while.
- After opening the example data, reports and projects were offered to be saved in the program's own folder,
  where they would be lost with an uninstall; now the Documents folder is offered.
- The dialogs of the Analyze menu stay open and say what is wrong when an analysis cannot run, instead of
  closing and losing the choices. Options a test does not use (one-sided, confidence level) are not shown.
- A new test runs every menu command of the window, so an error of this kind is caught before a release.
- The self-test (also run by the build) no longer changes your settings: charts, checking with both engines
  and the last folder are as before afterwards; charts no longer need to be turned on for it to pass.

## 1.0.0 release candidate 1

The first complete version. Everything planned for 1.0 is included; this release candidate is for
testing before 1.0.0.

- **User guide**: in the program (**Help > User guide**, F1), as a PDF (**Help > Save the user guide
  as PDF...**, and with each release) and on the project website.
- **Validation report**: every analysis against published and certified reference values, computed
  in both engines, and R against Python on the example data. Made by the program itself
  (**Help > Validation report...**), so it can be repeated on any computer; attached as a PDF to
  each release.
- Transformations can be changed after they were added (**Change...** on the Variables page).
- **File > Save data as...** saves the data with all transformations applied, as CSV or Excel.
- `python -m xmetrica` runs the command line from the source code.

## 0.7 - rank-based tests

Mann-Whitney U, Wilcoxon signed-rank (paired and one sample), Kruskal-Wallis with Dunn's post hoc
tests (Holm), Friedman; r = z / sqrt(N), the rank-biserial correlation with a confidence interval,
epsilon squared and Kendall's W. Step 4 suggests a rank-based test for an ordinal outcome or a small
sample that is clearly not normal.

## 0.6 - logistic regression

Binary logistic regression with blocks, odds ratios with confidence intervals, likelihood-ratio
tests, pseudo R squared, the Hosmer-Lemeshow test, a classification table and a warning on
separation.

## 0.5 - reports and transformations

Word reports in APA 7 style (editable tables, figures) and Excel workbooks; recode, reverse items,
compute, scale scores and select cases, stored as steps in the project and repeated by the scripts.

## 0.4 - linear regression and charts

Linear regression with blocks, dummy variables, standardized coefficients, VIF, HC3 robust standard
errors and diagnostics; charts with the results, saved as PNG at 300 dpi.

## 0.3 - correlations and ANOVA

Pearson and Spearman correlations with confidence intervals and Holm adjustment; one-way ANOVA
(Welch and classic), Levene's test, eta and omega squared with intervals, Games-Howell and Tukey.

## 0.2 - t-tests and categorical data

One-sample, independent and paired t-tests with effect sizes; frequencies; cross tables with the
chi-square test, Fisher's exact test and Cramér's V; checking every result with both engines.

## 0.1 - first version

The guided steps, data import (CSV, Excel, SPSS, Stata), descriptive statistics in R and Python,
project files, scripts and the command line.
