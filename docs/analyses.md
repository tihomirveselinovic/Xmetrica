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
| Cross table and chi-square test | Relationship | yes | yes | yes | 0.2 |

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
