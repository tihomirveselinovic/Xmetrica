# Analyses in Xmetrica

Written by `python -m xmetrica.catalog` from the definitions in the program; do not edit by hand.

## Capabilities

| Analysis | Question | R | Python | Validated | Since |
|---|---|---|---|---|---|
| Descriptive statistics | Describe data | yes | yes | yes | 0.1 |
| Frequencies | Describe data | yes | yes | yes | 0.2 |
| One-sample t-test | Compare groups | yes | yes | yes | 0.2 |
| Independent-samples t-test | Compare groups | yes | yes | yes | 0.2 |
| Paired-samples t-test | Compare groups | yes | yes | yes | 0.2 |
| One-way ANOVA | Compare groups | yes | yes | yes | 0.3 |
| Mann-Whitney U test | Compare groups | yes | yes | yes | 0.7 |
| Wilcoxon signed-rank test | Compare groups | yes | yes | yes | 0.7 |
| One-sample Wilcoxon signed-rank test | Compare groups | yes | yes | yes | 0.7 |
| Kruskal-Wallis test | Compare groups | yes | yes | yes | 0.7 |
| Friedman test | Compare groups | yes | yes | yes | 0.7 |
| Cross table and chi-square test | Relationship | yes | yes | yes | 0.2 |
| Correlations | Relationship | yes | yes | yes | 0.3 |
| Linear regression | Predict an outcome | yes | yes | yes | 0.4 |
| Logistic regression | Predict an outcome | yes | yes | yes | 0.6 |
| Scale reliability | Check a scale | yes | yes | yes | 1.1 |
| Exploratory factor analysis | Check a scale | yes | yes | yes | 1.2 |

## Descriptive statistics (`descriptives`)

Describes numeric variables: centre, spread and shape.

**Assumptions**

- None: the statistics only summarise the data.

**Reported**

- N, missing, M, SE of M, Mdn, SD, variance, min, max, range, sum
- 25th and 75th percentile
- skewness G1 and kurtosis G2 with standard errors

**Interpretation**

- |skewness| >= 1: clearly skewed; skewness / SE > 1.96: slightly skewed.

**Validation**

- NIST StRD NumAcc1-4 certified mean and SD
- exact rational arithmetic (mean, variance, G1, G2, both percentile methods)
- R = Python on example data and edge cases
- generated R and Python scripts reproduce the numbers

**References**

- Joanes, D. N., & Gill, C. A. (1998). Comparing measures of sample skewness and kurtosis. The Statistician, 47, 183-189.
- Hyndman, R. J., & Fan, Y. (1996). Sample quantiles in statistical packages. The American Statistician, 50, 361-365.

**Missing values:** Missing values are left out variable by variable.

**Specification:** roles `variables` (Variables); options `percentile_method` = 'weighted'.

## Frequencies (`frequencies`)

Counts how often each value (category) of a variable occurs.

**Assumptions**

- None: the table only counts the data.

**Reported**

- frequency, percent of all cases, valid percent, cumulative percent
- user-defined missing values and empty cells listed separately

**Interpretation**

- The most frequent category (mode) is named in the plain-words text.

**Validation**

- counts and percentages from exact rational arithmetic
- R = Python, including text values, user-defined missing values and empty variables
- generated R and Python scripts reproduce the counts

**Missing values:** Missing values are shown in the table but left out of the valid and cumulative percent.

**Specification:** roles `variables` (Variables); options `sort` = 'value'.

## One-sample t-test (`ttest_one`)

Compares the mean of a variable with a fixed value (a norm, a scale midpoint, a target).

**Hypotheses**

- H0: the population mean equals the test value.
- H1: it differs (two-sided), or is greater / smaller (one-sided).

**Assumptions**

- Independent observations (design, not checked).
- Approximately normal values; checked with Shapiro-Wilk. With 30 or more cases the test is robust to non-normality.

**Reported**

- M, SD, SE
- t, df, p
- mean difference with confidence interval

**Interpretation**

- Significant when p < .05.
- |d| < 0.2 negligible, < 0.5 small, < 0.8 medium, otherwise large (Cohen, 1988).

**Validation**

- Student's (1908) sleep data: published t, df, p and confidence interval
- exact rational arithmetic for t and df; p from the incomplete beta function
- effect-size limits checked with a 30-digit noncentral t (mpmath)
- Levene against SciPy; Shapiro-Wilk R = SciPy
- R = Python on edge cases (missing values, constant variables, text groups, one-sided tests)
- scripts using R's t.test and SciPy's ttest reproduce the numbers

**References**

- Cohen, J. (1988). Statistical power analysis for the behavioral sciences (2nd ed.).
- Steiger, J. H., & Fouladi, R. T. (1997). Noncentrality interval estimation.
- Royston, P. (1995). Remark AS R94. Applied Statistics, 44, 547-551.

**Effect size:** Cohen's d = (M - test value) / SD and Hedges' g (small-sample corrected), with confidence intervals from the noncentral t distribution.

**Intervals:** Confidence level 95% by default (option ci_level).

**Missing values:** Cases with a missing value are left out, variable by variable.

**Specification:** roles `variables` (Test variables); options `test_value` = 0.0, `alternative` = 'two-sided', `ci_level` = 0.95.

## Independent-samples t-test (`ttest_independent`)

Compares the means of two independent groups (e.g. women and men).

**Hypotheses**

- H0: the two population means are equal.
- H1: they differ (two-sided), or group 1 is greater / smaller (one-sided).

**Assumptions**

- Independent observations within and between groups (design, not checked).
- Approximately normal values in each group; checked with Shapiro-Wilk per group. With 30 or more cases per group the test is robust to non-normality.
- Equal variances only for Student's t; Welch's t (the default) does not need it. Levene's test is shown for information.

**Reported**

- n, M, SD, SE per group
- Welch's t (default) and Student's t: t, df, p
- mean difference with confidence interval
- Levene's test

**Interpretation**

- The Welch result is used in the plain-words text and the methods text.
- Significant when p < .05.
- |d| < 0.2 negligible, < 0.5 small, < 0.8 medium, otherwise large (Cohen, 1988).

**Validation**

- Student's (1908) sleep data: published t, df, p and confidence interval
- exact rational arithmetic for t and df; p from the incomplete beta function
- effect-size limits checked with a 30-digit noncentral t (mpmath)
- Levene against SciPy; Shapiro-Wilk R = SciPy
- R = Python on edge cases (missing values, constant variables, text groups, one-sided tests)
- scripts using R's t.test and SciPy's ttest reproduce the numbers

**References**

- Welch, B. L. (1947). Biometrika, 34, 28-35.
- Delacre, M., Lakens, D., & Leys, C. (2017). Why psychologists should by default use Welch's t-test. International Review of Social Psychology, 30, 92-101.
- Levene, H. (1960). In Contributions to Probability and Statistics.
- Hedges, L. V. (1981). Journal of Educational Statistics, 6, 107-128.

**Effect size:** Cohen's d with the pooled standard deviation and Hedges' g, with confidence intervals from the noncentral t distribution.

**Intervals:** Confidence level 95% by default (option ci_level).

**Missing values:** Cases with a missing outcome or group are left out, outcome by outcome.

**Specification:** roles `outcomes` (Outcome variables), `group` (Grouping variable); options `groups` = None, `alternative` = 'two-sided', `ci_level` = 0.95.

## Paired-samples t-test (`ttest_paired`)

Compares two measurements of the same cases (before and after, two conditions).

**Hypotheses**

- H0: the mean difference (first - second) is zero.
- H1: it is not zero (two-sided), or greater / smaller than zero (one-sided).

**Assumptions**

- Pairs are independent of each other (design, not checked).
- Approximately normal differences; checked with Shapiro-Wilk on the differences. With 30 or more pairs the test is robust to non-normality.

**Reported**

- n, M, SD of both measurements and of the differences
- correlation of the pair
- t, df, p
- mean difference with confidence interval

**Interpretation**

- Significant when p < .05.
- |d_z| < 0.2 negligible, < 0.5 small, < 0.8 medium, otherwise large.

**Validation**

- Student's (1908) sleep data: published t, df, p and confidence interval
- exact rational arithmetic for t and df; p from the incomplete beta function
- effect-size limits checked with a 30-digit noncentral t (mpmath)
- Levene against SciPy; Shapiro-Wilk R = SciPy
- R = Python on edge cases (missing values, constant variables, text groups, one-sided tests)
- scripts using R's t.test and SciPy's ttest reproduce the numbers

**References**

- Lakens, D. (2013). Calculating and reporting effect sizes. Frontiers in Psychology, 4, 863.
- Student (1908). The probable error of a mean. Biometrika, 6, 1-25.

**Effect size:** Cohen's d_z = mean difference / SD of the differences and Hedges' g_z, with confidence intervals from the noncentral t distribution.

**Intervals:** Confidence level 95% by default (option ci_level).

**Missing values:** Pairs with a missing value in either measurement are left out, pair by pair.

**Specification:** roles `first` (First measurement), `second` (Second measurement); options `alternative` = 'two-sided', `ci_level` = 0.95.

## One-way ANOVA (`anova_oneway`)

Compares the means of two or more independent groups (e.g. three faculties).

**Hypotheses**

- H0: all population means are equal.
- H1: at least two means differ.

**Assumptions**

- Independent observations within and between groups (design, not checked).
- Approximately normal values in each group; checked with Shapiro-Wilk per group. With 30 or more cases per group the test is robust to non-normality.
- Equal variances only for the classic F and Tukey's test; Welch's F (the default) and the Games-Howell test do not need it. Levene's test is shown for information.

**Reported**

- n, M, SD, SE per group
- Welch's F (default) and the classic F with sums of squares: F, df, p
- Levene's test
- post hoc: Games-Howell (default) and Tukey-Kramer: mean difference, confidence interval, adjusted p

**Interpretation**

- The Welch result and the Games-Howell comparisons are used in the plain-words text and the methods text.
- Significant when p < .05.
- omega^2 < .01 negligible, < .06 small, < .14 medium, otherwise large (Cohen, 1988).

**Validation**

- Dobson's (1983) plant growth data (R's PlantGrowth): published classic F, Welch's F and Tukey's comparisons; Games-Howell as published
- exact rational arithmetic for the sums of squares, F and Welch's F and df
- effect-size limits checked with a 40-digit noncentral F (mpmath)
- Tukey p-values and quantiles: R's ptukey = SciPy's studentized_range
- R = Python on edge cases (missing values, a group with one case, unequal groups, text groups, chosen groups)
- scripts using R's oneway.test / TukeyHSD and SciPy's f_oneway / tukey_hsd reproduce the numbers

**References**

- Welch, B. L. (1951). Biometrika, 38, 330-336.
- Games, P. A., & Howell, J. F. (1976). Journal of Educational Statistics, 1, 113-125.
- Kramer, C. Y. (1956). Biometrics, 12, 307-310.
- Steiger, J. H. (2004). Psychological Methods, 9, 164-182.
- Delacre, M., Leys, C., Mora, Y. L., & Lakens, D. (2019). Taking parametric assumptions seriously. International Review of Social Psychology, 32(1).

**Effect size:** eta squared and omega squared (less biased), with confidence intervals from the noncentral F distribution.

**Intervals:** Confidence level 95% by default (option ci_level); post hoc intervals are family-wise (studentized range).

**Missing values:** Cases with a missing outcome or group are left out, outcome by outcome.

**Specification:** roles `outcomes` (Outcome variables), `group` (Grouping variable); options `groups` = None, `ci_level` = 0.95.

## Mann-Whitney U test (`mannwhitney`)

Compares two independent groups when the outcome is ordinal or not normally distributed (the rank-based alternative to the independent-samples t-test).

**Hypotheses**

- H0: values in one group are not systematically higher than in the other.
- H1: one group tends to have higher values (two-sided), or group 1 higher / lower (one-sided).

**Assumptions**

- Independent observations (design, not checked).
- An ordinal or numeric outcome; no normal distribution is needed. To compare medians the distributions should have a similar shape; otherwise the test compares the distributions (which group tends to have higher values).

**Reported**

- n, median and mean rank per group
- U, z, p
- r = z / sqrt(N)
- rank-biserial correlation with CI

**Interpretation**

- Significant when p < .05 (normal or chi-square approximation, corrected for ties, without a continuity correction).
- r and the rank-biserial correlation: < .10 negligible, < .30 small, < .50 medium, otherwise large.

**Validation**

- Hollander & Wolfe's example (R's wilcox.test help page): published U
- R's wilcox.test and SciPy's mannwhitneyu (normal approximation) reproduce z and p
- R = Python on ties, missing values, text groups, one-sided tests

**References**

- Mann, H. B., & Whitney, D. R. (1947). Annals of Mathematical Statistics, 18, 50-60.
- Wilcoxon, F. (1945). Biometrics Bulletin, 1, 80-83.
- Kerby, D. S. (2014). The simple difference formula. Comprehensive Psychology, 3.
- Hollander, M., Wolfe, D. A., & Chicken, E. (2014). Nonparametric statistical methods (3rd ed.).

**Effect size:** r = z / sqrt(N) and the rank-biserial correlation (the difference between the share of pairs in which group 1 is higher and the share in which it is lower).

**Intervals:** Confidence level 95% by default (option ci_level) for the rank-biserial correlation.

**Missing values:** Cases with a missing value in the variables of a test are left out, test by test.

**Specification:** roles `outcomes` (Outcome variables), `group` (Grouping variable); options `groups` = None, `alternative` = 'two-sided', `ci_level` = 0.95.

## Wilcoxon signed-rank test (`wilcoxon_paired`)

Compares two measurements of the same cases (e.g. before and after) when the differences are not normally distributed or the values are ordinal (the rank-based alternative to the paired t-test).

**Hypotheses**

- H0: positive and negative differences are equally likely and equally large.
- H1: one measurement tends to be higher (two-sided), or the first higher / lower (one-sided).

**Assumptions**

- Independent observations (design, not checked).
- An ordinal or numeric outcome; no normal distribution is needed. To compare medians the distributions should have a similar shape; otherwise the test compares the distributions (which group tends to have higher values).

**Reported**

- n, medians, median of the differences
- W+ (sum of positive ranks), W-, z, p
- r = z / sqrt(n)
- rank-biserial correlation with CI

**Interpretation**

- Significant when p < .05 (normal or chi-square approximation, corrected for ties, without a continuity correction).
- r and the rank-biserial correlation: < .10 negligible, < .30 small, < .50 medium, otherwise large.

**Validation**

- Hollander & Wolfe's example (R's wilcox.test help page): published V = W+
- R's wilcox.test and SciPy's wilcoxon (normal approximation) reproduce z and p
- R = Python on ties, zero differences, missing values, one-sided tests

**References**

- Mann, H. B., & Whitney, D. R. (1947). Annals of Mathematical Statistics, 18, 50-60.
- Wilcoxon, F. (1945). Biometrics Bulletin, 1, 80-83.
- Kerby, D. S. (2014). The simple difference formula. Comprehensive Psychology, 3.
- Hollander, M., Wolfe, D. A., & Chicken, E. (2014). Nonparametric statistical methods (3rd ed.).

**Effect size:** r = z / sqrt(n) (n = pairs with a non-zero difference) and the matched-pairs rank-biserial correlation (W+ - W-) / (W+ + W-).

**Intervals:** Confidence level 95% by default (option ci_level) for the rank-biserial correlation.

**Missing values:** Cases with a missing value in the variables of a test are left out, test by test.

**Specification:** roles `first` (First measurement), `second` (Second measurement); options `alternative` = 'two-sided', `ci_level` = 0.95.

## One-sample Wilcoxon signed-rank test (`wilcoxon_one`)

Tests whether the values of a variable tend to lie above or below a given value (the rank-based alternative to the one-sample t-test).

**Hypotheses**

- H0: values above and below the test value are equally likely and equally far.
- H1: the values tend to lie above or below it (two-sided), or above / below (one-sided).

**Assumptions**

- Independent observations (design, not checked).
- An ordinal or numeric outcome; no normal distribution is needed. To compare medians the distributions should have a similar shape; otherwise the test compares the distributions (which group tends to have higher values).

**Reported**

- n, median
- W+, z, p
- r = z / sqrt(n)
- rank-biserial correlation with CI

**Interpretation**

- Significant when p < .05 (normal or chi-square approximation, corrected for ties, without a continuity correction).
- r and the rank-biserial correlation: < .10 negligible, < .30 small, < .50 medium, otherwise large.

**Validation**

- equals the paired test of the values against a constant
- R's wilcox.test and SciPy's wilcoxon
- R = Python on ties, values equal to the test value, missing values

**References**

- Mann, H. B., & Whitney, D. R. (1947). Annals of Mathematical Statistics, 18, 50-60.
- Wilcoxon, F. (1945). Biometrics Bulletin, 1, 80-83.
- Kerby, D. S. (2014). The simple difference formula. Comprehensive Psychology, 3.
- Hollander, M., Wolfe, D. A., & Chicken, E. (2014). Nonparametric statistical methods (3rd ed.).

**Effect size:** r = z / sqrt(n) (n = values different from the test value) and the matched-pairs rank-biserial correlation.

**Intervals:** Confidence level 95% by default (option ci_level) for the rank-biserial correlation.

**Missing values:** Cases with a missing value in the variables of a test are left out, test by test.

**Specification:** roles `variables` (Test variables); options `test_value` = 0.0, `alternative` = 'two-sided', `ci_level` = 0.95.

## Kruskal-Wallis test (`kruskal`)

Compares two or more independent groups when the outcome is ordinal or not normally distributed (the rank-based alternative to the one-way ANOVA).

**Hypotheses**

- H0: the groups do not differ in their distributions.
- H1: at least one group tends to have higher or lower values.

**Assumptions**

- Independent observations (design, not checked).
- An ordinal or numeric outcome; no normal distribution is needed. To compare medians the distributions should have a similar shape; otherwise the test compares the distributions (which group tends to have higher values).

**Reported**

- n, median and mean rank per group
- H, df, p
- epsilon squared
- post hoc: Dunn's test with Holm-adjusted p-values

**Interpretation**

- Significant when p < .05 (normal or chi-square approximation, corrected for ties, without a continuity correction).
- r and the rank-biserial correlation: < .10 negligible, < .30 small, < .50 medium, otherwise large.

**Validation**

- Hollander & Wolfe's example (R's kruskal.test help page): published H = 0.7714
- R's kruskal.test and SciPy's kruskal reproduce H and p
- Dunn's test recomputed from its formula
- R = Python on ties, text groups, chosen groups, a group with one case

**References**

- Mann, H. B., & Whitney, D. R. (1947). Annals of Mathematical Statistics, 18, 50-60.
- Wilcoxon, F. (1945). Biometrics Bulletin, 1, 80-83.
- Kerby, D. S. (2014). The simple difference formula. Comprehensive Psychology, 3.
- Hollander, M., Wolfe, D. A., & Chicken, E. (2014). Nonparametric statistical methods (3rd ed.).
- Kruskal, W. H., & Wallis, W. A. (1952). JASA, 47, 583-621.
- Dunn, O. J. (1964). Technometrics, 6, 241-252.
- Tomczak, M., & Tomczak, E. (2014). Trends in Sport Sciences, 1(21), 19-25.

**Effect size:** Epsilon squared = H (N + 1) / (N^2 - 1).

**Intervals:** Confidence level 95% by default (option ci_level) for the rank-biserial correlation.

**Missing values:** Cases with a missing value in the variables of a test are left out, test by test.

**Specification:** roles `outcomes` (Outcome variables), `group` (Grouping variable); options `groups` = None.

## Friedman test (`friedman`)

Compares three or more measurements of the same cases when the values are ordinal or not normally distributed (the rank-based alternative to the repeated-measures ANOVA).

**Hypotheses**

- H0: the measurements do not differ (within each case every order of values is equally likely).
- H1: at least one measurement tends to be higher or lower.

**Assumptions**

- Independent observations (design, not checked).
- An ordinal or numeric outcome; no normal distribution is needed. To compare medians the distributions should have a similar shape; otherwise the test compares the distributions (which group tends to have higher values).

**Reported**

- n, median and mean rank of each measurement
- chi-square, df, p
- Kendall's W

**Interpretation**

- Significant when p < .05 (normal or chi-square approximation, corrected for ties, without a continuity correction).
- r and the rank-biserial correlation: < .10 negligible, < .30 small, < .50 medium, otherwise large.

**Validation**

- Hollander & Wolfe's rounding times (R's friedman.test help page): published chi-square 11.143
- R's friedman.test and SciPy's friedmanchisquare reproduce chi-square and p
- R = Python on ties within cases and missing values

**References**

- Mann, H. B., & Whitney, D. R. (1947). Annals of Mathematical Statistics, 18, 50-60.
- Wilcoxon, F. (1945). Biometrics Bulletin, 1, 80-83.
- Kerby, D. S. (2014). The simple difference formula. Comprehensive Psychology, 3.
- Hollander, M., Wolfe, D. A., & Chicken, E. (2014). Nonparametric statistical methods (3rd ed.).
- Friedman, M. (1937). JASA, 32, 675-701.

**Effect size:** Kendall's W = chi-square / (n (k - 1)) (0 = no agreement in the order, 1 = complete).

**Intervals:** Confidence level 95% by default (option ci_level) for the rank-biserial correlation.

**Missing values:** Cases with a missing value in the variables of a test are left out, test by test.

**Specification:** roles `measures` (Repeated measurements); options none.

## Cross table and chi-square test (`crosstab`)

Shows how two categorical variables go together and tests whether they are related.

**Hypotheses**

- H0: the two variables are independent.
- H1: they are related.

**Assumptions**

- Independent observations; each case counted once (design, not checked).
- Expected counts large enough for the chi-square approximation: at most 20% below 5 and none below 1. Otherwise Fisher's exact test is reported as well.

**Reported**

- counts with row percentages (column and total percentages and expected counts on request)
- Pearson's chi-square, df, p
- Fisher's exact p when needed

**Interpretation**

- Significant when p < .05 (Fisher's p when it is reported).
- V judged with Cohen's (1988) benchmarks for w (0.1 small, 0.3 medium, 0.5 large), divided by sqrt(k - 1) for larger tables.

**Validation**

- published values: Agresti's (2007) gender x party table (chi2 = 30.07, df = 2, p = 2.954e-07); Fisher's tea tasting (p = .4857) and a 4 x 4 job satisfaction table (p = .7827)
- chi-square from exact rational arithmetic; Fisher's p from an exact enumeration with rational numbers
- limits of V checked with a 30-digit noncentral chi-square (mpmath)
- R = Python, including text categories and missing values
- scripts using R's chisq.test / fisher.test and SciPy reproduce the numbers

**References**

- Agresti, A. (2007). An introduction to categorical data analysis (2nd ed.).
- Cochran, W. G. (1954). Some methods for strengthening the common chi-square tests. Biometrics, 10, 417-451.
- Smithson, M. (2003). Confidence intervals. Sage.

**Effect size:** Cramer's V with a confidence interval from the noncentral chi-square distribution.

**Intervals:** Confidence level 95% by default (option ci_level).

**Missing values:** Cases with a missing value in either variable are left out.

**Specification:** roles `rows` (Rows), `columns` (Columns); options `percentages` = ['row'], `expected` = False, `ci_level` = 0.95.

## Correlations (`correlation`)

Measures how strongly two numeric or ordinal variables go together, for every pair of the chosen variables.

**Hypotheses**

- H0: the population correlation is 0.
- H1: it is not 0 (two-sided).

**Assumptions**

- Independent observations (design, not checked).
- Pearson: a linear relationship and no strong outliers; the p-value and interval assume approximately normal variables. Spearman needs only a monotonic relationship and suits ordinal variables. Xmetrica suggests Spearman when a variable is ordinal or clearly not normal.

**Reported**

- r (or rho), N, two-sided p
- p adjusted for the number of correlations (Holm by default; Bonferroni or none on request)
- correlation matrix with stars

**Interpretation**

- Significant when the adjusted p < .05.
- |r| < .10 negligible, < .30 small, < .50 medium, otherwise large (Cohen, 1988).

**Validation**

- published values (Pearson: Fisher's iris data; Spearman: a textbook example)
- exact rational arithmetic for r, rho and t
- R = Python on edge cases (ties, missing values, constant variable, perfect correlation, listwise and pairwise)
- Holm and Bonferroni against R's p.adjust
- scripts using R's cor.test and SciPy's pearsonr / spearmanr reproduce the numbers

**References**

- Cohen, J. (1988). Statistical power analysis for the behavioral sciences (2nd ed.).
- Fisher, R. A. (1921). Metron, 1, 3-32.
- Bonett, D. G., & Wright, T. A. (2000). Psychometrika, 65, 23-28.
- Holm, S. (1979). Scandinavian Journal of Statistics, 6, 65-70.

**Effect size:** The correlation itself, with a confidence interval from Fisher's z (Spearman: Bonett & Wright's standard error).

**Intervals:** Confidence level 95% by default (option ci_level).

**Missing values:** Pairwise by default: each correlation uses the cases with both values. Option listwise: only cases with all chosen variables.

**Specification:** roles `variables` (Variables); options `methods` = ['pearson'], `adjust` = 'holm', `missing` = 'pairwise', `ci_level` = 0.95.

## Linear regression (`regression_linear`)

Explains a numeric outcome with one or more predictors, entered at once or in blocks (hierarchical regression: what does a block add to the earlier ones?).

**Hypotheses**

- Model: H0: the predictors together explain nothing (R^2 = 0).
- Block: H0: the block adds nothing to the earlier blocks (change in R^2 = 0).
- Coefficient: H0: B = 0, holding the other predictors constant.

**Assumptions**

- Independent observations (design; Durbin-Watson shown when the order of cases matters).
- A linear relationship (residual plot).
- Residuals with constant variance; Breusch-Pagan test. If it is violated, HC3 robust standard errors (option robust) give valid tests.
- Approximately normal residuals; Shapiro-Wilk test (less important with large samples).
- No strong multicollinearity (VIF); no single case that dominates (Cook's distance).

**Reported**

- R, R^2, adjusted R^2, standard error of the estimate, F of each model
- change in R^2 and its F test for each block
- B, SE, beta, t, p, confidence interval and VIF of each coefficient
- optional: HC3 robust standard errors, t, p and intervals
- diagnostics: Shapiro-Wilk of the residuals, Breusch-Pagan, Durbin-Watson, Cook's distance, standardized residuals, leverage

**Interpretation**

- Significant when p < .05 (with the HC3 p-values when robust is chosen).
- A dummy coefficient is the difference from the reference category, holding the other predictors constant.
- beta is the change in standard deviations of the outcome for one standard deviation of the predictor (for dummies, of the 0/1 variable).

**Validation**

- Longley's (1967) data against the certified NIST StRD values (at least 8 digits)
- Dobson's (1983) plant growth data with dummy variables: the published ANOVA and mean differences
- exact rational arithmetic for B, R^2 and F
- R (base R, lm.fit) = Python (statsmodels) on edge cases (dummies, blocks, missing values, HC3)
- scripts using R's lm / anova and statsmodels' formula interface reproduce the numbers

**References**

- Cohen, J., Cohen, P., West, S. G., & Aiken, L. S. (2003). Applied multiple regression/correlation analysis for the behavioral sciences (3rd ed.).
- MacKinnon, J. G., & White, H. (1985). Journal of Econometrics, 29, 305-325.
- Long, J. S., & Ervin, L. H. (2000). The American Statistician, 54, 217-224.
- Koenker, R. (1981). Journal of Econometrics, 17, 107-112.
- Cook, R. D. (1977). Technometrics, 19, 15-18.

**Effect size:** R^2 and adjusted R^2 for the model, change in R^2 for blocks, standardized coefficients (beta) for predictors.

**Intervals:** Confidence level 95% by default (option ci_level).

**Missing values:** Listwise: only cases with the outcome and all predictors of all blocks, so that the blocks are compared on the same cases.

**Specification:** roles `outcome` (Outcome (dependent variable)), `predictors` (Predictors); options `blocks` = None, `reference` = {}, `robust` = False, `ci_level` = 0.95.

## Logistic regression (`regression_logistic`)

Explains an outcome with two categories (e.g. passed / failed) with one or more predictors, entered at once or in blocks; gives the odds ratio of each predictor.

**Hypotheses**

- Model: H0: the predictors together do not change the odds of the event.
- Block: H0: the block adds nothing to the earlier blocks.
- Coefficient: H0: B = 0 (OR = 1), holding the other predictors constant.

**Assumptions**

- Independent observations (design, not checked).
- A linear relationship between numeric predictors and the log odds (not checked).
- No strong multicollinearity; no complete separation (detected: then no coefficients are reported).
- Enough events: about 10 or more cases in the smaller outcome category per predictor.

**Reported**

- B, SE, Wald z, p, odds ratio with confidence interval
- likelihood-ratio chi-square of the model and of each block
- -2 log likelihood, Cox & Snell, Nagelkerke and McFadden R2
- Hosmer-Lemeshow test, classification table (cutoff 0.5)

**Interpretation**

- OR > 1: higher odds of the event; OR < 1: lower odds (holding the other predictors constant). For a dummy variable: compared with the reference category.
- Significant when p < .05. A non-significant Hosmer-Lemeshow test means no evidence of poor fit.

**Validation**

- the Challenger O-ring data (Dalal, Fowlkes & Hoadley, 1989): published coefficients
- the maximum likelihood equations solved with 40 digits (mpmath)
- R (base R, glm.fit) = Python (statsmodels) on edge cases (blocks, dummies, text outcome, missing values, separation)
- Hosmer-Lemeshow and the classification table recomputed from their definitions
- scripts using R's glm and statsmodels' formula interface reproduce the numbers

**References**

- Hosmer, D. W., Lemeshow, S., & Sturdivant, R. X. (2013). Applied logistic regression (3rd ed.).
- Nagelkerke, N. J. D. (1991). Biometrika, 78, 691-692.
- Dalal, S. R., Fowlkes, E. B., & Hoadley, B. (1989). Journal of the American Statistical Association, 84, 945-957.
- Albert, A., & Anderson, J. A. (1984). Biometrika, 71, 1-10.

**Effect size:** Odds ratios (OR) for predictors; pseudo R2 for the model.

**Intervals:** Wald intervals for the odds ratios, 95% by default (option ci_level).

**Missing values:** Listwise over the outcome and all predictors of all blocks.

**Specification:** roles `outcome` (Outcome (two categories)), `predictors` (Predictors); options `blocks` = None, `reference` = {}, `event` = None, `cutoff` = 0.5, `ci_level` = 0.95.

## Scale reliability (`reliability`)

Measures how consistently the items of a questionnaire scale measure the same thing, before a score is made from them.

**Hypotheses**

- No hypothesis is tested; the coefficients are estimates with a confidence interval.

**Assumptions**

- All items are scored in the same direction. Xmetrica points out items that correlate negatively with the rest of the scale; reverse them first.
- The items measure one thing (one factor). Reliability does not prove this.
- Independent observations (design, not checked).
- Alpha equals the reliability only when all items reflect the common factor equally strongly; otherwise it is too low, and omega is the better estimate.
- Feldt's interval assumes approximately normal scores.

**Reported**

- Cronbach's alpha and the standardized alpha
- McDonald's omega (three or more items)
- Spearman-Brown coefficient (two items)
- for each item: mean, SD, corrected item-total correlation, alpha if the item is deleted, standardized loading
- mean, SD and range of the inter-item correlations

**Interpretation**

- Alpha of .70 is the conventional minimum, .80 good, .90 very high (Nunnally & Bernstein, 1994). These are conventions, not tests.
- Items with a corrected item-total correlation below .30 are pointed out.

**Validation**

- the psych package in R: alpha, standardized alpha, Feldt's interval, item statistics (bfi and attitude data)
- omega against a one-factor model in lavaan (attitude data)
- exact rational arithmetic for alpha
- R = Python, also for negative alpha, two items and models without a proper solution
- scripts with base R (factanal) and SciPy reproduce the numbers

**References**

- Cronbach, L. J. (1951). Psychometrika, 16, 297-334.
- Feldt, L. S. (1965). Psychometrika, 30, 357-370.
- McDonald, R. P. (1999). Test theory: A unified treatment.
- Nunnally, J. C., & Bernstein, I. H. (1994). Psychometric theory (3rd ed.).
- Eisinga, R., te Grotenhuis, M., & Pelzer, B. (2013). International Journal of Public Health, 58, 637-642.

**Effect size:** The coefficients themselves (0 to 1; alpha can be negative when items are scored in opposite directions).

**Intervals:** Feldt's exact interval for alpha, 95% by default (option ci_level). Omega is given without an interval.

**Missing values:** Only cases that answered all items; the number left out is reported.

**Specification:** roles `items` (Items); options `ci_level` = 0.95.

## Exploratory factor analysis (`factor`)

Finds out how many different things (factors) the items of a questionnaire measure, and which items belong together.

**Hypotheses**

- Bartlett's test - H0: the items are not correlated at all.
- Maximum likelihood, test of fit - H0: the chosen number of factors is enough.

**Assumptions**

- The items are related: KMO of at least .50 (better .70) and a significant Bartlett test. Checked.
- Enough cases: Xmetrica warns below 100 cases or 5 cases per item.
- Relationships between items are linear. For items with a few ordered answers, polychoric correlations can be chosen.
- Maximum likelihood also assumes normally distributed items (for its test of fit); principal axis factoring does not.

**Reported**

- Kaiser-Meyer-Olkin measure (KMO), overall and for each item, and Bartlett's test of sphericity
- eigenvalues with those of random data (parallel analysis) and a scree plot
- rotated loadings, communalities, variance explained, correlations of the factors, structure matrix
- root mean square of the residual correlations (RMSR); for maximum likelihood also chi-square, RMSEA and TLI
- factor scores (regression method), saved as new variables

**Interpretation**

- KMO: below .50 unacceptable, .50 poor, .60 mediocre, .70 acceptable, .80 good, .90 excellent (after Kaiser, 1974). These are conventions, not tests.
- Number of factors: factors are kept while their eigenvalue is larger than the 95th percentile of the eigenvalues of 500 random data sets of the same size (Horn, 1965; Glorfeld, 1995). The user can choose another number.
- An item belongs to the factor on which its loading is largest, if it reaches the cut-off (.30 by default, option cutoff).

**Validation**

- stats::factanal, psych and GPArotation in R (bfi data: 25 items, 2436 cases)
- principal axis factoring against a plain iteration to convergence
- polychoric correlations against direct maximisation of the likelihood
- parallel analysis against simulated raw data
- R = Python to about 12 digits
- scripts with other algorithms (factanal, GPArotation, SciPy) reproduce the loadings

**References**

- Horn, J. L. (1965). Psychometrika, 30, 179-185.
- Glorfeld, L. W. (1995). Educational and Psychological Measurement, 55, 377-393.
- Kaiser, H. F. (1974). Psychometrika, 39, 31-36.
- Joreskog, K. G. (1967). Psychometrika, 32, 443-482.
- Jennrich, R. I. (2002). Psychometrika, 67, 7-19.
- Olsson, U. (1979). Psychometrika, 44, 443-460.
- Fabrigar, L. R., Wegener, D. T., MacCallum, R. C., & Strahan, E. J. (1999). Psychological Methods, 4, 272-299.

**Effect size:** Loadings and communalities; the share of the variance of the items that the factors explain.

**Intervals:** None.

**Missing values:** Only cases that answered all items; the number left out is reported.

**Specification:** roles `items` (Items); options `n_factors` = None, `extraction` = 'paf', `rotation` = 'oblimin', `correlation` = 'pearson', `cutoff` = 0.3.
