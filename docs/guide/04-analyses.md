# 4. Choosing and running an analysis

There are two ways to run an analysis: the guided steps, which help you choose, and the
**Analyze** menu, for when you already know what you want.

## The guided way

### Step 3: your question

Choose one of five questions:

| Question | What it answers | Analyses |
|---|---|---|
| **Describe data** | Averages, spread, counts and percentages | Descriptive statistics for scale variables, frequencies for nominal and ordinal ones (both are made when you choose both kinds); an overview of missing values on request |
| **Compare groups** | Do groups differ on an outcome? | t-tests, one-way, two-way and repeated-measures ANOVA, and rank-based alternatives |
| **Relationship** | Do two variables go together? | Correlations; cross table with the chi-square test |
| **Predict an outcome** | Which variables explain an outcome? | Linear regression; logistic regression for an outcome with two categories; mediation and moderation |
| **Check a scale** | Do the items of a questionnaire belong together? | Scale reliability: Cronbach's alpha and McDonald's omega; exploratory factor analysis (from version 1.2) |

Then describe your design and choose the variables. When the data have nine or more variables, a search field
above the list finds them by name or label (from version 1.2); Enter ticks the only match. For **Compare groups**:

| Design | Analysis | Rank-based alternative |
|---|---|---|
| Two groups of cases (e.g. women and men) | Independent-samples t-test | Mann-Whitney U test |
| Three or more groups of cases (e.g. three faculties) | One-way ANOVA | Kruskal-Wallis test |
| The same cases measured twice (before and after) | Paired-samples t-test | Wilcoxon signed-rank test |
| One group against a fixed value (a norm, the scale midpoint) | One-sample t-test | One-sample Wilcoxon signed-rank test |
| The same cases measured three or more times | Repeated-measures ANOVA (from version 1.4) | Friedman test |
| Groups by two variables at once (e.g. faculty and gender) | Two-way ANOVA (from version 1.4) | - |

Tick **Rank-based (non-parametric) test** to use the alternative. You can also choose a one-sided
test and the confidence level.

For **Predict an outcome**, Xmetrica uses linear regression when the outcome is a scale variable
and logistic regression when it has two categories; for logistic regression you choose which
category is the event (coded 1). Predictors can be entered in blocks, to see what each block
adds. Nominal predictors are turned into dummy variables automatically; ordinal ones (ratings) are used as numbers.
From version 1.4 you can also choose **Mediation** (does X act on Y through a third variable?) and **Moderation** (does the
effect of X depend on a third variable?).

The box at the bottom of the page names the analysis Xmetrica will run and why.

### Step 4: check assumptions

Before the analysis runs, Xmetrica checks whether it fits your data, for example:

- whether the measurement level of a variable was confirmed or only guessed (with a button to answer);
- enough cases, and enough cases in each group;
- whether the measurement level fits (a mean of an ordinal variable is flagged);
- normality where it matters (Shapiro-Wilk in small samples; with large samples the t-test and
  ANOVA are robust and this is said);
- equal variances (Levene's test) and which test version is used because of it;
- expected counts in a cross table, multicollinearity in a regression.

Each check is marked as fine, a warning or information. When an outcome is ordinal, or a small
sample is clearly not normal, Xmetrica suggests the rank-based test with a button such as
**Run the Mann-Whitney U test instead**. You can still run the analysis you chose with
**Run analysis**.

### Step 5: results

See [Results, charts and reports](06-results-reports.md).

## The Analyze menu

The **Analyze** menu opens each analysis in a dialog where you choose the variables and options
directly: descriptive statistics, frequencies, cross table and chi-square, correlations, linear or
logistic regression, scale reliability, exploratory factor analysis, **Compare means** (t-tests and ANOVA) and **Rank-based (non-parametric)
tests**. The analysis runs at once, without the checks of step 4; use the guided steps when you want
them.

## The analysis plan

Every analysis you run is added to the **analysis plan**, shown on the left below the
steps (on the right before version 1.2); click one to see its result again. The plan is saved in the project and can be re-run at any time with **Re-run all**, for example after you
corrected the data or added a transformation. Remove an analysis from the plan with **Remove**.
