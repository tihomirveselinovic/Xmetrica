# The Xmetrica project file (.xmetrica), version 1

A UTF-8 JSON file.

```json
{
  "format": "xmetrica.project",
  "version": 1,
  "created_by": "Xmetrica 0.1.0",
  "title": "Students: describing the data",
  "settings": { "engine": "r", "verify": false },
  "data": {
    "file": "students.sav",
    "format": "spss",
    "options": {},
    "fingerprint": { "sha256": "9c1f...e2", "size": 7935 },
    "variables": [
      { "name": "age", "type": "numeric", "measure": "scale", "label": "Age (years)" },
      { "name": "satisfaction", "type": "numeric", "measure": "ordinal",
        "label": "Satisfaction with the course",
        "value_labels": [ { "value": 1, "label": "Very dissatisfied" } ],
        "missing_values": [ 99 ] }
    ]
  },
  "plan": [
    { "id": "a1",
      "spec": { "analysis": "descriptives", "version": 1,
                "roles": { "variables": ["age"] },
                "options": { "percentile_method": "weighted" } },
      "result": { "schema": "xmetrica.result/1", "...": "..." } }
  ]
}
```

| Field | Meaning |
|---|---|
| `format`, `version` | Always `xmetrica.project`; a newer version is refused by older programs |
| `settings.engine` | `r` or `python` - the engine used when the plan runs |
| `settings.verify` | `true`: every result is also computed with the second engine and the numbers are compared |
| `data.file` | Data file, relative to the project file when possible. The data are not copied into the project |
| `data.format` | `csv`, `excel`, `spss` or `stata` |
| `data.options` | Reading options: `sep`, `decimal`, `encoding` (CSV), `sheet` (Excel) |
| `data.fingerprint` | SHA-256 and size of the data file the results were computed from. When the file changes, Xmetrica warns that the stored results may not match the data any more; when it is missing, Xmetrica asks where it is (command line: `--data FILE`) |
| `data.variables` | Variable descriptions that override what the data file says |
| `variables[].measure` | `nominal`, `ordinal` or `scale` |
| `variables[].guessed` | Since 1.4: `true` while the measure of few whole numbers is only the guess of the program |
| `variables[].missing_values` | Codes that mean "missing" (e.g. 99); they are left out of every analysis |
| `plan[].spec` | Analysis specification: analysis id, roles (which variables go where), options |
| `plan[].result` | Latest result (see result-format.md); may be missing if not run yet |
| `plan[].result.data` | Since 1.1: the data the result was computed from: `file`, `sha256`, `n_cases`, `n_total` (before cases were selected), `filters`, and `values`, a hash of the numbers the engine got |
| `plan[].result.language` | Since 1.3: the language of the texts and numbers in the result (`en` when missing). Opening a project writes the results in the language that is set |

## Analysis specifications

### descriptives (version 1)

| Role | Variables |
|---|---|
| `variables` | One or more numeric variables |

| Option | Values | Default |
|---|---|---|
| `percentile_method` | `weighted` (weighted average at (n+1)p; R type 6) or `linear` (linear interpolation at 1+(n-1)p; R type 7) | `weighted` |

### frequencies (version 1)

| Role | Variables |
|---|---|
| `variables` | One or more variables (numbers or text) |

| Option | Values | Default |
|---|---|---|
| `sort` | `value` (by value) or `count` (most frequent first) | `value` |

### ttest_one (version 1)

| Role | Variables |
|---|---|
| `variables` | One or more numeric variables |

| Option | Values | Default |
|---|---|---|
| `test_value` | number | `0` |
| `alternative` | `two-sided`, `greater` (mean > test value), `less` | `two-sided` |
| `ci_level` | between 0.5 and 1 | `0.95` |

### ttest_independent (version 1)

| Role | Variables |
|---|---|
| `outcomes` | One or more numeric variables |
| `group` | Exactly one grouping variable (numbers or text) |

| Option | Values | Default |
|---|---|---|
| `groups` | the two groups compared, e.g. `[1, 3]` or `["a", "b"]`; difference = first - second. May be left out when the variable has exactly two groups | `null` |
| `alternative` | `two-sided`, `greater` (first group greater), `less` | `two-sided` |
| `ci_level` | between 0.5 and 1 | `0.95` |

### ttest_paired (version 1)

| Role | Variables |
|---|---|
| `first` | First measurements |
| `second` | Second measurements, paired with `first` by position (same length) |

| Option | Values | Default |
|---|---|---|
| `alternative` | `two-sided`, `greater` (first - second > 0), `less` | `two-sided` |
| `ci_level` | between 0.5 and 1 | `0.95` |

### crosstab (version 1)

| Role | Variables |
|---|---|
| `rows` | One or more row variables (numbers or text); one table for each |
| `columns` | Exactly one column variable (numbers or text) |

| Option | Values | Default |
|---|---|---|
| `percentages` | list of `row`, `column`, `total` | `["row"]` |
| `expected` | show expected counts: `true` or `false` | `false` |
| `ci_level` | confidence level of Cramér's V, between 0.5 and 1 | `0.95` |

### correlation (version 1)

| Role | Variables |
|---|---|
| `variables` | Two or more numeric variables (scale or ordinal); every pair is correlated |

| Option | Values | Default |
|---|---|---|
| `methods` | list of `pearson`, `spearman` | `["pearson"]` |
| `adjust` | `holm`, `bonferroni` or `none` (p-values adjusted for the number of correlations) | `holm` |
| `missing` | `pairwise` or `listwise` | `pairwise` |
| `ci_level` | between 0.5 and 1 | `0.95` |

### anova_oneway (version 1)

| Role | Variables |
|---|---|
| `outcomes` | One or more numeric variables |
| `group` | Exactly one grouping variable (numbers or text) |

| Option | Values | Default |
|---|---|---|
| `groups` | the groups compared, in this order, e.g. `[1, 2, 3]` or `["a", "c"]`; `null` = all groups | `null` |
| `ci_level` | between 0.5 and 1 (effect sizes and post hoc intervals) | `0.95` |

### regression_linear (version 1)

| Role | Variables |
|---|---|
| `outcome` | Exactly one numeric (scale) variable |
| `predictors` | One or more variables; nominal and text variables become dummy variables |

| Option | Values | Default |
|---|---|---|
| `blocks` | list of lists of predictors, entered one block after the other (each predictor exactly once); `null` = one block | `null` |
| `reference` | reference category of categorical predictors, e.g. `{"faculty": 2}`; others: the first category | `{}` |
| `robust` | HC3 robust standard errors: `true` or `false` | `false` |
| `ci_level` | between 0.5 and 1 | `0.95` |

### regression_logistic (version 1)

| Role | Variables |
|---|---|
| `outcome` | Exactly one variable with two categories (numbers or text) |
| `predictors` | One or more variables; nominal and text variables become dummy variables |

| Option | Values | Default |
|---|---|---|
| `event` | the outcome category coded 1, whose odds are modelled | the second category |
| `blocks` | as in `regression_linear` | `null` |
| `reference` | as in `regression_linear` | `{}` |
| `cutoff` | predicted probability from which a case is classified as the event | `0.5` |
| `ci_level` | between 0.5 and 1 | `0.95` |

### mannwhitney, wilcoxon_paired, wilcoxon_one, kruskal, friedman (version 1)

The rank-based tests use the roles of the t-tests and the one-way ANOVA they replace.

| Analysis | Roles | Options (defaults) |
|---|---|---|
| `mannwhitney` | `outcomes` (one or more), `group` (one) | `groups` (`null`: the two values present), `alternative` (`"two-sided"`), `ci_level` (`0.95`) |
| `wilcoxon_paired` | `first`, `second` (lists of the same length, paired in order) | `alternative`, `ci_level` |
| `wilcoxon_one` | `variables` (one or more) | `test_value` (`0`), `alternative`, `ci_level` |
| `kruskal` | `outcomes`, `group` | `groups` (`null`: all values present) |
| `friedman` | `measures` (three or more) | none |

`alternative` is `"two-sided"`, `"greater"` or `"less"` (the first group, or the first measurement, is
greater / smaller). `ci_level` is the level of the interval of the rank-biserial correlation.

### reliability (version 1)

Role `items` (two or more numeric variables). Option `ci_level` (`0.95`): the level of Feldt's interval for alpha.
In the raw numbers `omega_status` is `"ok"`, `"two_items"`, `"heywood"` (no proper solution) or `"failed"`; `omega` is
present only when it is `"ok"`.

### factor (version 1)

Role `items` (three or more numeric variables). Since 1.2.

| Option | Values | Default |
|---|---|---|
| `n_factors` | whole number, or `null` = suggested by parallel analysis | `null` |
| `extraction` | `paf` (principal axis factoring) or `ml` (maximum likelihood) | `paf` |
| `rotation` | `oblimin`, `varimax` or `none` | `oblimin` |
| `correlation` | `pearson` or `polychoric` | `pearson` |
| `cutoff` | loadings below it are left blank in the table; from 0 to below 1 | `0.30` |

In the raw numbers `status` is `"ok"`, `"heywood"` (no proper solution) or `"failed"`; loadings, communalities and
weights are present only when it is `"ok"`. `phi` is `null` when the factors are not correlated.

### anova_twoway (version 1)

Roles `outcome`, `factor_a`, `factor_b` (one variable each). Option `ci_level` (0.95). Since 1.4. In the raw numbers the
effects are `a`, `b` and `ab`; groups are given by their order (1, 2, ...).

### anova_rm (version 1)

Role `measures` (three or more numeric variables). Option `ci_level` (0.95). Since 1.4.

### mediation, moderation (version 1)

Roles `outcome`, `predictor`, `mediator` or `moderator` (one variable each) and `covariates` (any number, may be empty). Since 1.4.

| Option | Values | Default |
|---|---|---|
| `samples` (mediation) | bootstrap samples, 1000 to 20000 | `5000` |
| `seed` (mediation) | whole number; the same seed gives the same samples in R and in Python | `12345` |
| `ci_level` | between 0.5 and 1 | `0.95` |

### missing_overview (version 1)

Role `variables` (any variables). No options. Since 1.4. A `pattern` has one character for each variable: `1` = missing.

## Transformations (`data.steps`)

Since 0.5 the `data` object can hold `steps`: transformations applied in order each time the data
are read. The data file itself is never changed, and the R and Python scripts repeat the steps.
The transformed data can be saved as a new file (File > Save data as..., .csv or .xlsx); user-defined
missing codes are written there as empty cells.
Variables made by the steps are described in `data.variables` like the others.

| Step | Fields | Meaning |
|---|---|---|
| `recode` | `source`, `target`, `rules`, `else` (`copy` or `missing`) | each rule `{"old": {"value": v} \| {"range": [lo, hi]} \| {"missing": true}, "new": number or null}`; the first rule that fits is used; `lo` or `hi` may be `null` (lowest / highest); `target` = `source` changes the variable itself |
| `reverse` | `variables`, `min`, `max`, `suffix` | new value = `min` + `max` - old value; the new variables are named old name + `suffix` (`""`: the variables themselves) |
| `compute` | `target`, `expression` | a new variable from a formula (see below) |
| `scale` | `target`, `items`, `method` (`mean` or `sum`), `min_items` | the mean of the answered items if at least `min_items` are answered; `sum` = that mean times the number of items |
| `scores` | `targets`, `items`, `means`, `sds`, `weights` (one list per target), `labels` | factor scores: the sum of weight * (item - mean) / sd, for cases that answered all items (since 1.2) |
| `answers` | `variables`, `targets`, `codes` (`[["Agree (4)", 4], ["Other", null], ...]`), `measure` | answers given as text become numbers with value labels; an answer without a number becomes missing (since 1.4) |
| `filter` | `expression` | only the cases for which the condition is true are used from here on (missing: left out) |

`recode`, `compute` and `scale` may also have `label` and `measure` for the new variable.

Expressions use numbers, `"text"`, variable names (or `v("name with spaces")`), `+ - * /`, `^`
(power), `== != < <= > >=`, `and`, `or`, `not`, parentheses and the functions `abs`, `sqrt`, `exp`,
`log` (natural), `log10`, `round(x, digits)` (half away from zero), `min`, `max`, `mean`, `sum`
(across their arguments, case by case), `z` (standard scores) and `missing(x)` (1 or 0). A missing
operand gives a missing result; `and` and `or` follow R's three-valued logic (FALSE and missing =
FALSE, TRUE or missing = TRUE). Nothing else is evaluated, so a project cannot run code.
