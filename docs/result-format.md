# The Xmetrica result format (xmetrica.result/1)

Every analysis returns the same structure, whichever engine computed it.

| Field | Meaning |
|---|---|
| `schema` | `xmetrica.result/1` |
| `analysis`, `title` | Analysis id and title |
| `engine` | `{name, label, version}` of the engine that computed the numbers |
| `created` | Time (UTC) |
| `tables` | List of tables: `id`, `title`, `columns` (`key`, `label`, `format`), `rows` (objects keyed by column key), `footnotes` |
| `interpretation` | Sentences in plain words |
| `methods` | Methods text for a paper |
| `notes`, `warnings` | Notes (e.g. which engine was used instead) and warnings about the data |
| `raw` | All numbers at full precision, as the engine returned them |
| `verification` | Only when "check with both engines" is on: `status` (`agree`, `disagree`, `skipped`), `engines`, `engine_names`, `max_relative_difference`, `max_absolute_difference`, `differences`, `text` |

Column formats: `text`, `int`, `f1`...`f4` (decimals), `p` (p value, APA style).

## raw for descriptives

`raw.variables` is a list with, per variable: `name`, `n`, `missing`, `mean`, `se_mean`, `median`,
`sd`, `variance`, `min`, `max`, `range`, `sum`, `p25`, `p75`, `skewness`, `se_skewness`,
`kurtosis`, `se_kurtosis`. Statistics that are not defined (e.g. skewness with fewer than three
values) are `null`.
