# Xmetrica validation report

Xmetrica 1.4.0, made on 2026-12-31 23:35 on Windows 11 (AMD64).

**All checks passed**: 111 checks.

Engines: R version 4.5.1 (2025-06-13 ucrt); Python 3.12.8 (NumPy 2.1.3, SciPy 1.14.1, statsmodels 0.14.4).

This report was computed by the program itself and can be repeated on any computer with **Help > Validation report** or `python -m xmetrica.validation`. A published value agrees when the result rounded to the published digits equals it; for certified data sets (NIST) the number of correct significant digits is given. The full test suite goes further (exact and high-precision computations, edge cases, the generated R and Python scripts); it is described in VALIDATION.md in the source code and runs on Windows and Linux for every change.

## 1. Published and certified reference values

### Descriptive statistics

#### NIST StRD NumAcc1

Source: NIST Statistical Reference Datasets, univariate summary statistics (certified values).

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| mean | 10000002.0 | 10000002 (15.0 digits) | 10000002 (15.0 digits) | agrees (at least 9 correct digits) |
| SD | 1.0 | 1 (15.0 digits) | 1 (15.0 digits) | agrees (at least 9 correct digits) |

#### NIST StRD NumAcc2

Source: NIST Statistical Reference Datasets, univariate summary statistics (certified values).

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| mean | 1.2 | 1.2 (15.0 digits) | 1.2 (15.0 digits) | agrees (at least 9 correct digits) |
| SD | 0.1 | 0.1 (15.0 digits) | 0.1 (15.0 digits) | agrees (at least 9 correct digits) |

#### NIST StRD NumAcc3

Source: NIST Statistical Reference Datasets, univariate summary statistics (certified values).

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| mean | 1000000.2 | 1000000.2 (15.0 digits) | 1000000.2 (15.0 digits) | agrees (at least 9 correct digits) |
| SD | 0.1 | 0.100000000034925 (9.5 digits) | 0.100000000034925 (9.5 digits) | agrees (at least 9 correct digits) |

#### NIST StRD NumAcc4

Source: NIST Statistical Reference Datasets, univariate summary statistics (certified values).

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| mean | 10000000.2 | 10000000.2 (15.0 digits) | 10000000.2 (15.0 digits) | agrees (at least 9 correct digits) |
| SD | 0.1 | 0.100000000558794 (8.3 digits) | 0.100000000558794 (8.3 digits) | agrees (at least 8 correct digits) |

### Independent-samples t-test

#### Student's sleep data, Welch's t-test

Source: Student (1908), Biometrika 6, 1-25; values as in R's t.test help page.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| t | -1.8608 | -1.860813467 | -1.860813467 | agrees (every published digit) |
| df | 17.776 | 17.77647352 | 17.77647352 | agrees (every published digit) |
| p | 0.07939 | 0.07939414019 | 0.07939414019 | agrees (every published digit) |
| 95% CI, lower | -3.3654832 | -3.365483231 | -3.365483231 | agrees (every published digit) |
| 95% CI, upper | 0.2054832 | 0.2054832307 | 0.2054832307 | agrees (every published digit) |

### Paired-samples t-test

#### Student's sleep data, paired t-test

Source: Student (1908); values as in R's t.test help page.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| t | -4.0621 | -4.062127683 | -4.062127683 | agrees (every published digit) |
| p | 0.002833 | 0.002832890197 | 0.002832890197 | agrees (every published digit) |
| 95% CI, lower | -2.4598858 | -2.459885763 | -2.459885763 | agrees (every published digit) |
| 95% CI, upper | -0.7001142 | -0.7001142367 | -0.7001142367 | agrees (every published digit) |

### Cross table and chi-square test

#### Gender and party identification

Source: Agresti (2007), An Introduction to Categorical Data Analysis, 2nd ed., Table 2.5.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| chi-square | 30.07 | 30.0701491 | 30.0701491 | agrees (every published digit) |
| p | 2.954e-07 | 2.953589e-07 | 2.953589e-07 | agrees (every published digit) |

#### Fisher's tea tasting

Source: Agresti (2007), Table 2.8.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| Fisher's exact p, two-sided | 0.4857 | 0.4857142857 | 0.4857142857 | agrees (every published digit) |

### Correlations

#### Hollander & Wolfe, Pearson and Spearman

Source: Hollander & Wolfe (1973), p. 187; values as in R's cor.test help page.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| r | 0.5711816 | 0.5711815576 | 0.5711815576 | agrees (every published digit) |
| p | 0.1082 | 0.1081730543 | 0.1081730543 | agrees (every published digit) |
| 95% CI, lower | -0.1497426 | -0.149742633 | -0.149742633 | agrees (every published digit) |
| 95% CI, upper | 0.8955795 | 0.8955794618 | 0.8955794618 | agrees (every published digit) |
| Spearman's rho | 0.6 | 0.6 | 0.6 | agrees (every published digit) |

### One-way ANOVA

#### Plant growth

Source: Dobson (1983); R's PlantGrowth data, values of oneway.test, aov and TukeyHSD.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| classic F | 4.846088 | 4.846087862 | 4.846087862 | agrees (every published digit) |
| classic p | 0.01590996 | 0.01590995833 | 0.01590995833 | agrees (every published digit) |
| Welch's F | 5.181 | 5.180972408 | 5.180972408 | agrees (every published digit) |
| Welch's p | 0.01739 | 0.01739282149 | 0.01739282149 | agrees (every published digit) |
| Tukey p, trt1 - trt2 | 0.0120064 | 0.01200642398 | 0.01200642398 | agrees (every published digit) |

### Two-way ANOVA

#### Tooth growth by supplement and dose

Source: Crampton (1947); R's ToothGrowth data, values of aov.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| SS, supplement | 205.4 | 205.35 | 205.35 | agrees (every published digit) |
| SS, dose | 2426.4 | 2426.434333 | 2426.434333 | agrees (every published digit) |
| SS, interaction | 108.3 | 108.319 | 108.319 | agrees (every published digit) |
| SS, error | 712.1 | 712.106 | 712.106 | agrees (every published digit) |
| F, supplement | 15.572 | 15.57197945 | 15.57197945 | agrees (every published digit) |
| p, supplement | 0.000231 | 0.0002311828098 | 0.0002311828098 | agrees (every published digit) |
| F, dose | 92.000 | 91.99996489 | 91.99996489 | agrees (every published digit) |
| F, interaction | 4.107 | 4.106991094 | 4.106991094 | agrees (every published digit) |
| p, interaction | 0.02186 | 0.02186026896 | 0.02186026896 | agrees (every published digit) |

### Repeated-measures ANOVA

#### Reaction times

Source: Maxwell & Delaney (1990); values as in R's mauchly.test and anova.mlm help pages.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| Mauchly's W | 0.031084 | 0.03108445938 | 0.03108445938 | agrees (every published digit) |
| p of Mauchly's test | 0.0476 | 0.04758466957 | 0.04758466957 | agrees (every published digit) |
| F | 38.028 | 38.02793296 | 38.02793296 | agrees (every published digit) |
| Greenhouse-Geisser epsilon | 0.4855 | 0.4854917648 | 0.4854917648 | agrees (every published digit) |
| Huynh-Feldt epsilon | 0.6778 | 0.6778074916 | 0.6778074916 | agrees (every published digit) |
| p, Greenhouse-Geisser | 2.532e-08 | 2.531992e-08 | 2.531992e-08 | agrees (every published digit) |
| p, Huynh-Feldt | 7.393e-11 | 7.393014e-11 | 7.393014e-11 | agrees (every published digit) |

### Linear regression

#### NIST StRD Longley

Source: NIST Statistical Reference Datasets, linear regression, Longley (1967), certified values.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| B0 | -3482258.63459582 | -3482258.63459582 (15.0 digits) | -3482258.63459794 (12.2 digits) | agrees (at least 8 correct digits) |
| B1 | 15.0618722713733 | 15.0618722713749 (13.0 digits) | 15.0618722715499 (10.9 digits) | agrees (at least 8 correct digits) |
| B2 | -0.0358191792925910 | -0.0358191792925914 (13.9 digits) | -0.0358191792926712 (11.6 digits) | agrees (at least 8 correct digits) |
| B3 | -2.02022980381683 | -2.02022980381683 (15.0 digits) | -2.02022980381753 (12.5 digits) | agrees (at least 8 correct digits) |
| B4 | -1.03322686717359 | -1.03322686717359 (15.0 digits) | -1.03322686717371 (12.9 digits) | agrees (at least 8 correct digits) |
| B5 | -0.0511041056535807 | -0.0511041056535786 (13.4 digits) | -0.0511041056536499 (11.9 digits) | agrees (at least 8 correct digits) |
| B6 | 1829.15146461355 | 1829.15146461355 (15.0 digits) | 1829.15146461465 (12.2 digits) | agrees (at least 8 correct digits) |
| SE0 | 890420.383607373 | 890420.383607368 (14.3 digits) | 890420.383607935 (12.2 digits) | agrees (at least 8 correct digits) |
| SE1 | 84.9149257747669 | 84.9149257747667 (14.6 digits) | 84.9149257748177 (12.2 digits) | agrees (at least 8 correct digits) |
| SE2 | 0.0334910077722432 | 0.033491007772243 (14.2 digits) | 0.0334910077722651 (12.2 digits) | agrees (at least 8 correct digits) |
| SE3 | 0.488399681651699 | 0.488399681651696 (14.2 digits) | 0.488399681651956 (12.3 digits) | agrees (at least 8 correct digits) |
| SE4 | 0.214274163161675 | 0.214274163161674 (14.3 digits) | 0.214274163161792 (12.3 digits) | agrees (at least 8 correct digits) |
| SE5 | 0.226073200069370 | 0.226073200069368 (14.1 digits) | 0.226073200069483 (12.3 digits) | agrees (at least 8 correct digits) |
| SE6 | 455.478499142212 | 455.478499142209 (14.2 digits) | 455.478499142503 (12.2 digits) | agrees (at least 8 correct digits) |

### Logistic regression

#### Challenger O-rings

Source: Dalal, Fowlkes & Hoadley (1989), JASA 84, 945-957.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| B, intercept | 15.043 | 15.04290165 | 15.04290165 | agrees (every published digit) |
| B, temperature | -0.2322 | -0.2321627442 | -0.2321627442 | agrees (every published digit) |
| SE, intercept | 7.379 | 7.378636385 | 7.378636385 | agrees (every published digit) |
| SE, temperature | 0.1082 | 0.1082365216 | 0.1082365216 | agrees (every published digit) |
| deviance | 20.315 | 20.31519269 | 20.31519269 | agrees (every published digit) |
| null deviance | 28.267 | 28.26715273 | 28.26715273 | agrees (every published digit) |

### Mann-Whitney U test

#### Hollander & Wolfe, two samples

Source: Hollander & Wolfe (1973), p. 69; R's wilcox.test help page (exact = FALSE, correct = FALSE).

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| U (R's W) | 35 | 35 | 35 | agrees (every published digit) |
| p | 0.2207 | 0.2206713619 | 0.2206713619 | agrees (every published digit) |

### Wilcoxon signed-rank test

#### Hollander & Wolfe, depression scale

Source: Hollander & Wolfe (1973), p. 29; R's wilcox.test help page (exact = FALSE, correct = FALSE).

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| V = W+ | 40 | 40 | 40 | agrees (every published digit) |
| p | 0.03815 | 0.03815171017 | 0.03815171017 | agrees (every published digit) |

### Kruskal-Wallis test

#### Hollander & Wolfe, three groups

Source: Hollander & Wolfe (1973), p. 116; R's kruskal.test help page.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| H | 0.7714 | 0.7714285714 | 0.7714285714 | agrees (every published digit) |
| p | 0.68 | 0.6799647736 | 0.6799647736 | agrees (every published digit) |

### Friedman test

#### Rounding first base

Source: Hollander & Wolfe (1973), p. 140; R's friedman.test help page.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| chi-square | 11.143 | 11.14285714 | 11.14285714 | agrees (every published digit) |
| p | 0.003805 | 0.003805040776 | 0.003805040776 | agrees (every published digit) |

### Scale reliability

#### Attitude survey of 30 departments

Source: Data: Chatterjee & Price (1977); alpha, Feldt's interval and item statistics of the psych package, omega from a one-factor model in lavaan.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| Cronbach's alpha | 0.8431427696 | 0.8431427696 | 0.8431427696 | agrees (every published digit) |
| 95% CI, lower | 0.7393757 | 0.7393756856 | 0.7393756856 | agrees (every published digit) |
| 95% CI, upper | 0.9157731 | 0.9157730722 | 0.9157730722 | agrees (every published digit) |
| standardized alpha | 0.8390838030 | 0.839083803 | 0.839083803 | agrees (every published digit) |
| McDonald's omega | 0.8563268 | 0.856326793 | 0.856326793 | agrees (every published digit) |

### Exploratory factor analysis

#### Attitude survey of 30 departments, two factors

Source: Data: Chatterjee & Price (1977); maximum likelihood with factanal and varimax in R, KMO and Bartlett's test of the psych package.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| KMO | 0.7632754322 | 0.7632754322 | 0.7632754322 | agrees (every published digit) |
| Bartlett's chi-square | 98.75277866 | 98.75277866 | 98.75277866 | agrees (every published digit) |
| chi-square of the solution | 5.474201194 | 5.474201194 | 5.474201194 | agrees (every published digit) |
| p of the solution | 0.7058965799 | 0.7058965799 | 0.7058965799 | agrees (every published digit) |
| loading of rating, factor 1 | 0.88202715 | 0.8820271474 | 0.8820271474 | agrees (every published digit) |
| loading of advance, factor 2 | 0.98008537 | 0.9800853708 | 0.9800853708 | agrees (every published digit) |

#### The same survey, principal axis factoring

Source: fa(fm = "pa") of the psych package iterated to convergence, oblimin of the GPArotation package with Kaiser normalization.

| Quantity | Published | R | Python | |
|---|---|---|---|---|
| loading of complaints, factor 1 | 0.97803038 | 0.9780303803 | 0.9780303803 | agrees (every published digit) |
| loading of advance, factor 2 | 1.00588642 | 1.005886422 | 1.005886422 | agrees (every published digit) |
| communality of rating | 0.77988487 | 0.7798848668 | 0.7798848668 | agrees (every published digit) |
| correlation of the factors | 0.45113385 | 0.4511338547 | 0.4511338547 | agrees (every published digit) |

## 2. R and Python give the same numbers

Each analysis of the example data (120 students) computed by both engines; numbers must agree to a relative difference of 1e-08 (a little more for confidence limits found by root finding).

| Analysis | Largest relative difference | Result |
|---|---|---|
| Descriptive statistics | 9.9e-16 | agree |
| Frequencies | 0.0e+00 | agree |
| One-sample t-test | 7.6e-10 | agree |
| Independent-samples t-test | 6.4e-09 | agree |
| Paired-samples t-test | 1.1e-10 | agree |
| One-way ANOVA | 8.5e-09 | agree |
| Two-way ANOVA | 5.5e-09 | agree |
| Repeated-measures ANOVA | 1.2e-09 | agree |
| Mann-Whitney U test | 0.0e+00 | agree |
| Wilcoxon signed-rank test | 2.4e-15 | agree |
| One-sample Wilcoxon signed-rank test | 1.1e-15 | agree |
| Kruskal-Wallis test | 6.0e-16 | agree |
| Friedman test | 8.6e-15 | agree |
| Cross table and chi-square test | 1.0e-15 | agree |
| Correlations | 3.1e-14 | agree |
| Linear regression | 6.4e-10 | agree |
| Logistic regression | 2.7e-15 | agree |
| Mediation | 6.4e-10 | agree |
| Moderation | 2.1e-09 | agree |
| Overview of missing values | 0.0e+00 | agree |
| Scale reliability | 0.0e+00 | agree |
| Exploratory factor analysis | 4.3e-14 | agree |

