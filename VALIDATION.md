# Validation

Run all checks with `python tests/run_tests.py`; an installed program checks itself with
**Help > Check engines** (or `Xmetrica.exe --selftest report.txt`). The tests also run automatically
on GitHub for every change, on Windows and Linux.

Three kinds of evidence are required for every analysis:

1. **Independent reference values** - published results, certified data sets, or exact or
   high-precision computations that use neither engine.
2. **R = Python** - the two engines are separate implementations; they must agree. The measure is
   the true relative difference |x - y| / max(|x|, |y|), below 1e-8 (1e-6 for confidence limits
   found by root finding). p values are always compared relatively, so p = 1e-20 against 3e-20
   is a disagreement; other numbers that are both practically zero (absolute difference below
   1e-13, e.g. a mean difference of -2e-17 against 3e-17) count as equal. Tested also with
   p values below 1e-40.
3. **Edge cases** - missing values, constant variables, very small samples, extreme values.

In addition, the R and Python scripts that Xmetrica writes for each analysis are run and must give
the same numbers. For the t-tests these scripts use R's `t.test` and SciPy's `ttest_*` functions,
i.e. other code than the engines.

The table of analyses, engines and validation status is in [docs/analyses.md](docs/analyses.md).

## Descriptive statistics (0.1)

| Check | Result |
|---|---|
| NIST StRD univariate data sets NumAcc1-4 (certified mean and SD), both engines | mean: 15 correct digits; SD: 15 / 15 / 9.5 / 8.3 digits. NumAcc4 cannot reach more than about 8 digits from double-precision input; the required minimum is 9 digits for NumAcc1-3 and 8 for NumAcc4 |
| Exact rational arithmetic (mean, variance, skewness G1, kurtosis G2, percentiles of both methods) | agreement to 1e-12 |
| R engine = Python engine (example data, both percentile methods, edge cases: constant variable, 1, 2 and 3 values, all values missing, large negative values, one-column data) | agreement to 1e-10 (relative) |
| Generated R and Python scripts reproduce the engine numbers (CSV and .sav data) | agreement to 1e-9 |

Formulas: skewness and kurtosis are the sample-adjusted G1 and G2 with standard errors
sqrt(6n(n-1)/((n-2)(n+1)(n+3))) and 2 SE(G1) sqrt((n^2-1)/((n-3)(n+5))).
Percentiles: `weighted` = weighted average at (n+1)p (R type 6, the default); `linear` = linear
interpolation (R type 7, R's default). The Python engine computes skewness and kurtosis
with SciPy, the R engine from the central moments, so the agreement test compares two different
computations.

## t-tests (0.2)

| Check | Result |
|---|---|
| Student's (1908) sleep data, published values: Welch t = -1.8608, df = 17.776, p = .07939, 95% CI [-3.3654832, 0.2054832]; paired t = -4.0621, p = .002833, 95% CI [-2.4598858, -0.7001142] | both engines agree with every published digit |
| Exact rational arithmetic for t (Welch and Student), Welch df and Cohen's d; p from the incomplete beta function | agreement to 1e-12 |
| Confidence limits of Cohen's d: the noncentral t distribution at those limits computed with 30 digits (mpmath, direct integration) must give 0.975 and 0.025 | agreement to 1e-9 |
| Hedges' g = d * J with the exact J (log-gamma, 30 digits) | agreement to 1e-12 |
| Levene's test (deviations from the means) against SciPy's `levene(center="mean")`; Shapiro-Wilk R = SciPy | 1e-10; 1e-6 |
| R = Python: missing values, constant outcome, text and numeric groups, a 3-level grouping variable with two groups chosen, one-sided tests, 90% confidence, very large effects (noncentrality > 37, where R's own `pt` is not exact: Xmetrica integrates directly) | agreement to 1e-12 (1e-6 allowed for effect-size limits) |
| Scripts with R's `t.test` and SciPy's `ttest_1samp / ttest_ind / ttest_rel` reproduce the engine numbers | agreement to 1e-7 |

Effect sizes: Cohen's d (one sample: (M - test value) / SD; independent: pooled SD; paired: d_z =
mean difference / SD of differences) and Hedges' g = d * J, J = Gamma(df/2) / (sqrt(df/2) Gamma((df-1)/2)).
Confidence intervals of d invert the noncentral t distribution (Steiger & Fouladi, 1997).

## Frequencies, cross tables and chi-square (0.2)

| Check | Result |
|---|---|
| Agresti (2007), Table 2.5, gender x party identification: X² = 30.07, df = 2, p = 2.954e-07 | both engines agree with every published digit |
| Fisher's tea tasting (Agresti 2007, Table 2.8): two-sided p = 0.4857; R's `fisher.test` 4 x 4 "Job satisfaction" example: p = 0.7827 | agreement to 1e-9 and 1e-8 |
| Pearson's X² and Cramér's V in exact rational arithmetic | agreement to 1e-12 |
| Fisher's exact test against complete enumeration of all tables with the same margins, probabilities as exact fractions (2 x 2 to 3 x 3 and 2 x 4 tables) | agreement to 1e-9 |
| Confidence limits of Cramér's V: the noncentral chi-square distribution at those limits computed with 40 digits (mpmath, Poisson series) must give 0.975 and 0.025 | agreement to 1e-7 |
| R = Python: text categories, user-defined missing codes, empty cells and categories, a table with one row (no test), all percentage options | agreement to 1e-12 (1e-6 allowed for the limits of V) |
| Scripts with R's `table / chisq.test / fisher.test` and pandas / SciPy's `chi2_contingency` reproduce the engine numbers and counts | agreement to 1e-9 |

Pearson's chi-square is computed without a continuity correction. Fisher's exact test (two-sided:
the sum of the probabilities of all tables not more likely than the observed one, with the relative
tolerance 1e-7 that R uses) is reported when more than 20% of the expected counts are below 5 or any is
below 1, for tables of any size. The Python engine uses the network algorithm (Mehta & Patel, 1983);
the R engine uses R's `fisher.test`. When a table is too large for an exact computation, the test is
not reported and the result says so. Cramér's V = sqrt(X² / (N (k - 1))), k = the smaller number of rows
or columns; its confidence interval inverts the noncentral chi-square distribution (Smithson, 2003).

## Correlations (0.3)

| Check | Result |
|---|---|
| Hollander & Wolfe (1973, p. 187), the example of R's `cor.test` help page: r = .5711816, t = 1.8411, df = 7, p = .1082, 95% CI [-.1497426, .8955795]; Spearman's rho = .6 | both engines agree with every published digit |
| r², t² and Spearman's rho with tied values (mean ranks) in exact rational arithmetic | agreement to 1e-14 (r²), 1e-12 (t²) |
| Fisher-z confidence intervals recomputed by hand (Pearson SE 1/sqrt(n-3); Spearman SE sqrt((1 + rho²/2)/(n-3)), Bonett & Wright, 2000), 90% level | agreement to 1e-12 |
| Holm and Bonferroni adjustment against R's `p.adjust` | exact |
| R = Python: ties, missing values (pairwise and listwise), a constant variable, a perfect correlation, all adjustment methods | agreement to 1e-12 (1e-9 for the interval limits) |
| Scripts with R's `cor.test` / `p.adjust` and SciPy's `pearsonr` / `spearmanr` reproduce the engine numbers | agreement to 1e-9 |

The p-value of Spearman's rho uses the t approximation (as R's `cor.test(exact = FALSE)`), also for
small samples, so that it is defined with ties. p-values are adjusted for the number of correlations
in the matrix with Holm's method by default (Bonferroni or none on request); unadjusted p-values are
shown as well.

## One-way ANOVA (0.3)

| Check | Result |
|---|---|
| Dobson's (1983) plant growth data (R's `PlantGrowth`): classic F(2, 27) = 4.846, p = .01591; Welch's F = 5.181, df = (2, 17.128), p = .01739; Tukey comparisons with intervals as R's `TukeyHSD`; Games-Howell p = .475, .113, .0237 | both engines agree with every published digit |
| Sums of squares, F, Welch's F and df, eta² and omega² in exact rational arithmetic (four unequal groups) | agreement to 1e-12 |
| Limits of eta² and omega²: the noncentral F distribution at those limits computed with 40 digits (mpmath) must give 0.975 and 0.025 | agreement to 1e-8 |
| Studentized range: for two means P(Q >= q) = 2 P(T >= q / sqrt(2)), checked down to p = 1e-100; for more means the direct integral equals SciPy's value | agreement to 1e-9 |
| R = Python: text groups, chosen groups in a chosen order, a group with one case (Welch not defined, classic F and Tukey still computed), missing values, a constant outcome, 90% level, very small post hoc p-values | agreement to 1e-8 (1e-7 for post hoc p-values and intervals, 1e-6 for effect-size limits) |
| Scripts with R's `oneway.test` / `aov` / `TukeyHSD` and SciPy's `f_oneway` / `tukey_hsd` reproduce the engine numbers | agreement to 1e-9 (F, p); 1e-7 (post hoc p) |

Post hoc p-values use the studentized range distribution. Where its upper tail is below 0.001, both
engines integrate it directly (the usual 1 - cdf loses its digits there), so that very small p-values
keep their relative accuracy. R's `ptukey` is accurate to about eight digits and R's `qtukey` to about
four, so the R engine finds the quantiles for the post hoc intervals by root finding on `ptukey`.

## Linear regression (0.4)

| Check | Result |
|---|---|
| NIST StRD Longley (1967) data, certified coefficients, standard errors, R², residual SD and F | at least 8 correct digits in both engines (R: about 13, Python: about 11) |
| Dobson's (1983) plant growth data as a regression on dummy variables: the published ANOVA F(2, 27) = 4.846 and mean differences (-0.371, +0.494; 0.865 with another reference category) | agreement to 1e-12 |
| B, R², F and the F of the change between two blocks in exact rational arithmetic | agreement to 1e-11 |
| HC3 standard errors, Breusch-Pagan (Koenker), Durbin-Watson and Cook's distance recomputed from their formulas | agreement to 1e-10 |
| R (base R, `lm.fit` and Xmetrica's own HC3 and diagnostics) = Python (statsmodels): three blocks, text and numeric categories with chosen reference categories, user-defined missing codes, missing values, HC3, 90% level | agreement to 1e-12 (1e-9 for VIF, 1e-6 for the Shapiro-Wilk p of the residuals) |
| Scripts with R's `lm` / `anova` / `confint` and statsmodels' formula interface reproduce the coefficients, intervals, HC3 results, R² and F | agreement to 1e-9 |

The two engines are independent implementations: the R engine uses base R only, the Python engine
uses statsmodels. All blocks are estimated on the same cases (listwise deletion over the outcome and
all predictors). Categorical predictors are dummy coded with a chosen reference category (by default
the first). The Breusch-Pagan test is Koenker's studentized version (R's `lmtest::bptest` default).

## Data transformations (0.5)

| Check | Result |
|---|---|
| Every operator and function of the expressions, missing values, R's three-valued logic, text comparisons; expressions that try anything else (imports, attributes, unknown functions) are refused | exact |
| Recode (values, ranges, missing, first rule wins, into the same or a new variable), reverse, scale scores (mean, prorated sum, minimum number of items), select cases | exact |
| Cronbach's alpha in exact rational arithmetic | agreement to 1e-14 |
| The R and Python scripts repeat six chained transformations (recode, reverse, compute with z, log, round and logic, scale score, select cases) on the example data and get the same value for every case | agreement to 1e-9 |
| A project with transformations, saved and opened again, gives the same results | identical |

## Logistic regression (0.6)

| Check | Result |
|---|---|
| Challenger O-ring data (Dalal, Fowlkes & Hoadley, 1989): published coefficients 15.043 and -0.2322 (SE 7.379, 0.1082), deviance 20.315, null deviance 28.267 | both engines agree with every published digit |
| The likelihood equations solved by Newton's method with 40 digits (mpmath), two predictors | agreement to 1e-9 (B), 1e-8 (SE) |
| Likelihood-ratio chi-square, Cox & Snell, Nagelkerke and McFadden R² from the deviances; Hosmer-Lemeshow (deciles of the fitted probabilities, as `ResourceSelection::hoslem.test`) and the classification table recomputed from their definitions | agreement to 1e-12 (1e-8 for Hosmer-Lemeshow) |
| R (base R, `glm.fit`) = Python (statsmodels): two blocks, a text outcome with a chosen event category, text predictors with a chosen reference category, missing values, 90% level | agreement to 1e-7 |
| Complete separation by a numeric predictor and by a category: detected by both engines, the predictor is named, no coefficients | as expected |
| Scripts with R's `glm` and statsmodels' formula interface reproduce B, SE, p, odds ratios with intervals, the model chi-square and Nagelkerke's R² | agreement to 1e-7 |

Both engines iterate until the deviance changes by less than 1e-12 (relative), so the standard errors
are those at the converged estimates. R's `glm` with its default tolerance stops one iteration earlier;
on the Challenger data its standard error of the intercept is 7.3786301 instead of 7.3786364. The
scripts therefore set the tolerance as well.

## Rank-based (non-parametric) tests (0.7)

All p-values use the normal (chi-square) approximation, corrected for ties and without a continuity
correction, as `wilcox.test(exact = FALSE, correct = FALSE)`, `kruskal.test` and `friedman.test` in R.

| Check | Result |
|---|---|
| Mann-Whitney U on Hollander & Wolfe's example (R's `wilcox.test` help page): U = 35, p = .22067136192 | both engines, agreement to 1e-10 |
| Wilcoxon signed-rank (paired), Hollander & Wolfe's depression data: V = W+ = 40, p = .0381517101734 | both engines, agreement to 1e-12 |
| Kruskal-Wallis, Hollander & Wolfe's example (R's `kruskal.test` help page): H = 0.7714, df = 2 | agreement to 1e-12 |
| Friedman, the rounding-times data (R's `friedman.test` help page, 22 x 3): chi-square = 11.143, p = .003805 | agreement to 1e-10 |
| Tie-corrected z, r = z / sqrt(N), the rank-biserial correlation and its interval (Fisher z with the standard errors of `effectsize::rank_biserial`), epsilon squared, Kendall's W, Dunn's z with Holm-adjusted p recomputed from their definitions | agreement to 1e-12 |
| The one-sample Wilcoxon test equals the paired test against a constant column | agreement to 1e-12 |
| R (base R) = Python (NumPy/SciPy): many ties, zero differences, missing values, text groups, chosen groups in a chosen order, one-sided tests, 90% level | agreement to 1e-8 |
| Scripts with R's `wilcox.test`, `kruskal.test`, `friedman.test` and SciPy's `mannwhitneyu`, `wilcoxon`, `kruskal`, `friedmanchisquare` reproduce the statistics and p-values | agreement to 1e-9 |
| A rank-based test is suggested in "Check assumptions" for an ordinal outcome or for a small sample that is clearly not normal, and the suggested analysis keeps the variables and the one-sided hypothesis | as expected |

## Scale reliability (1.1)

| Check | Result |
|---|---|
| Alpha, standardized alpha, Feldt's interval, item-total correlations and alpha if deleted against the `psych` package in R (attitude data) | agreement to all printed digits (7-10) |
| McDonald's omega and the standardized loadings against a one-factor maximum likelihood model in `lavaan` (attitude data) | omega to 1e-7, loadings to all six printed digits |
| Alpha recomputed with exact rational arithmetic | agreement to 1e-14 |
| R (`factanal` as starting point, then Fisher scoring) = Python (Fisher scoring from the first principal component): negative alpha, two items, missing answers, 25 items, models without a proper solution | agreement to 1e-8, the same status |
| Scripts with base R (`factanal`) and SciPy (`minimize`) reproduce the coefficients; omega as closely as their optimisers stop | alpha 1e-9, omega 1e-6 |

## Exploratory factor analysis (1.2)

| Check | Result |
|---|---|
| Maximum likelihood with varimax against `factanal` and `varimax` in R (attitude data, two factors): loadings, chi-square and p | loadings to 1e-7, chi-square to 1e-9 |
| Principal axis factoring with oblimin against `psych::fa(fm = "pa")` iterated to convergence and `GPArotation::oblimin` with Kaiser normalization: loadings, communalities, correlation of the factors | agreement to 1e-7 |
| KMO and Bartlett's test against the `psych` package | agreement to 1e-9 |
| Principal axis factoring against a plain iteration of the communalities; the maximum likelihood minimum against SciPy's optimiser over loadings and unique variances | agreement to 1e-9 |
| Polychoric correlations against direct maximisation of the likelihood with SciPy's bivariate normal distribution, and against the exact value for a table cut at both medians | agreement to 1e-6 and 1e-12 |
| Parallel analysis (covariance matrices drawn from the Wishart distribution) against 4000 data sets of simulated cases | means within 0.012, 95th percentiles within 0.035 |
| Oblimin recovers a known simple structure with correlated factors | agreement to 1e-7 |
| R = Python: both extractions, all rotations, Pearson and polychoric correlations, missing answers, solutions that are not proper | agreement to 1e-6 or better (in practice about 1e-12), the same status |
| Scripts with `factanal`, `GPArotation`, `polycor` in R and with SciPy in Python reproduce the loadings | agreement to 1e-6 (polychoric: 1e-3, limited by `polycor`) |
| Factor scores against the regression formula; the scripts repeat them | agreement to 1e-9 |
