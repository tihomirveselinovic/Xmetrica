# 5. The analyses, one by one

A short guide to when each analysis fits and what it reports. The full description of each one,
with its assumptions, formulas, validation and references, is in the
[list of analyses](../analyses.md).

## Describe data

**Descriptive statistics** - for scale variables. N, missing, mean (M) with its standard error,
median, standard deviation, variance, minimum, maximum, range, sum, quartiles, skewness and kurtosis
with standard errors. Two methods for percentiles are available.

**Frequencies** - for nominal and ordinal variables. Frequency, percent, valid percent and
cumulative percent; missing codes and empty cells are listed separately.

## Compare groups

| Analysis | When | Reported |
|---|---|---|
| One-sample t-test | The mean of one variable against a fixed value | t, df, p, mean difference with CI, Cohen's d and Hedges' g with CI |
| Independent-samples t-test | Two independent groups | Welch's t (default) and Student's t, Levene's test, mean difference with CI, Cohen's d and Hedges' g with CI |
| Paired-samples t-test | Two measurements of the same cases | t, df, p, correlation of the pair, mean difference with CI, Cohen's d_z and Hedges' g_z with CI |
| One-way ANOVA | Three or more independent groups | Welch's F (default) and the classic F, Levene's test, eta squared and omega squared with CI, post hoc tests (Games-Howell by default, or Tukey-Kramer) |
| Mann-Whitney U test | Two groups, ordinal outcome or a clearly non-normal small sample | U, z, p, r = z / sqrt(N), rank-biserial correlation with CI |
| Wilcoxon signed-rank test | Two measurements of the same cases, rank-based | W+, z, p, r, rank-biserial correlation with CI |
| One-sample Wilcoxon signed-rank test | One variable against a fixed value, rank-based | W+, z, p, r, rank-biserial correlation with CI |
| Kruskal-Wallis test | Three or more groups, rank-based | H, df, p, epsilon squared, Dunn's post hoc tests with Holm-adjusted p |
| Friedman test | Three or more measurements of the same cases | chi-square, df, p, Kendall's W |

The rank-based tests use the normal (chi-square) approximation with a correction for ties, the
same as R's `wilcox.test(exact = FALSE, correct = FALSE)`, `kruskal.test` and `friedman.test`.

## Relationship

**Correlations** - Pearson's r for scale variables or Spearman's rho for ordinal ones, with
confidence intervals. When several correlations are tested, the p-values are adjusted (Holm by
default; Bonferroni or none on request). Missing values can be handled pairwise or listwise.

**Cross table and chi-square test** - for two categorical variables. Counts with row percentages
(column and total percentages and expected counts on request), Pearson's chi-square, Fisher's
exact test when expected counts are small, and Cramér's V with a confidence interval.

## Predict an outcome

**Linear regression** - for a scale outcome. Predictors can be entered in blocks; for each model
R, R squared, adjusted R squared and F, and the change in R squared for each block. For each
coefficient B, SE, beta, t, p, confidence interval and VIF. Optional HC3 robust standard errors.
Diagnostics: normality of the residuals, Breusch-Pagan test, Durbin-Watson, Cook's distance,
standardized residuals and leverage, with diagnostic charts.

**Logistic regression** - for an outcome with two categories. B, SE, Wald z, p and the odds ratio
with its confidence interval; the likelihood-ratio test of the model and of each block; Cox & Snell,
Nagelkerke and McFadden R squared; the Hosmer-Lemeshow test and a classification table. When the
outcome can be predicted perfectly (separation), Xmetrica warns and does not report coefficients
that would be meaningless.

## Check a scale

**Scale reliability** - for the items of one scale of a questionnaire, before you make a score from them.
Cronbach's alpha with Feldt's confidence interval, the standardized alpha and McDonald's omega (from three
items on); for two items the Spearman-Brown coefficient. For each item: mean, SD, item-total correlation,
alpha if the item is deleted and its loading.

How to work:

1. Reverse negatively worded items first (**Transform > Reverse items**). If you forget one, step 4 points
   it out, because it correlates negatively with the rest of the scale.
2. Variables that look like answers (whole numbers, up to 11 different ones) are first in the list. Check each
   scale of the questionnaire separately. A high alpha does not prove that the items measure one
   thing, and many items alone make alpha high.
3. When you are satisfied, click **Make the scale score...** under the result.

Omega is not reported when the one-factor model has no proper solution; the result says so. Only cases
that answered all items are used.

**Exploratory factor analysis** (from version 1.2) - which items of a questionnaire belong together, and how many
different things (factors) they measure. Choose "Which items belong together?" and tick all items.

| Choice | Meaning |
|---|---|
| Number of factors | *suggested*: parallel analysis keeps the factors whose eigenvalue is larger than that of random data of the same size (95th percentile). The scree plot shows both lines. You can enter another number, for example the one your theory expects. |
| Extraction | Principal axis factoring needs no normal distribution and suits questionnaires. Maximum likelihood also tests the fit (chi-square, RMSEA, TLI). |
| Rotation | Oblimin lets the factors be related, which is usual in the social sciences, and reports their correlations. Varimax keeps them unrelated. |
| Correlations | Pearson, or polychoric for items with up to ten ordered answers. |
| Hide loadings below | Smaller loadings are left blank in the table (.30 by default); 0 shows all. |

How to read the result:

1. **KMO** of at least .60 and a significant Bartlett test: the items are suitable.
2. The **loadings** show how strongly each item goes with each factor. Items with high loadings on the same factor
   measure something in common; you give the factor its name. A negative loading means that the item is worded in the
   opposite direction.
3. **Communality** is the share of an item that the factors explain. Items with a low one, or with no loading above
   the cut-off, do not fit the others.
4. If an item loads on two factors, or a factor has fewer than three items, Xmetrica points it out.

Next steps from the result: **Reliability of a factor** computes Cronbach's alpha for its items (reverse items with
opposite signs first). **Save factor scores...** adds a new variable for each factor (regression method). A simple
mean of the items (**Transform > Scale score**) is easier to explain and to compare between studies.

When a solution is not possible (a unique variance of zero, called a Heywood case), Xmetrica says so and does not
report loadings.

## Every result also gives

- a sentence **in plain words**, for example "Women scored higher than men, t(117.3) = 2.41,
  p = .018, d = 0.44";
- a **methods text** for the paper, naming the test and the options used;
- the **number of cases** used and which cases were selected.
