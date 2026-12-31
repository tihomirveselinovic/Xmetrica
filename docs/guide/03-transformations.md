# 3. Transforming data

Transformations make new variables or select cases. They are found in the **Transform** menu and
under **Add a transformation** on the Variables page.

Each transformation is a **step**. Steps are applied in order every time the data are read, they
are stored in the project, and the R and Python scripts repeat them, so the work stays
reproducible. The data file itself is never changed.

The list of steps is shown on the Variables page:

- **Change...** (or a double-click) opens a step in its dialog. After the change, the later steps
  are applied again. A change that would break a later step (for example renaming a variable that
  a later formula uses) is refused with a message.
- **Remove** deletes a step, unless a later step needs what it makes.

When a step is added, changed or removed, the results in the plan may no longer match the data.
Xmetrica says so in the status bar; re-run the plan to update them.

Every dialog shows a preview (the number of valid values and the first cases) before you confirm.

## Text answers to numbers

Turns answers given as text into numbers, for all questions with the same answers at once (from version 1.4). Tick the
questions; Xmetrica lists their answers. When every answer has a number of its own, such as "Agree (4)", "(4) Agree" or
"4 - Agree", the numbers are filled in. Otherwise put the answers in order with **Move up** and **Move down** and click
**Number them 1, 2, 3 ... from the top**, or type the numbers. An answer without a number becomes missing.

The new variables get short names (q1, q2, ...), the question as their label and the answers as value labels. The text
variables stay as they are. Spaces before, after or doubled inside an answer do not matter.

## Recode values

Gives new codes to the values of a variable, into a new variable or the same one.

- **Old values:** a value (`3`, or text such as `Mostar`), a range (`1 to 2`, `lowest to 2`,
  `4 to highest`) or `missing`.
- **New value:** a number or `missing`.
- The first rule that fits is used. **Other values** are kept as they are or set to missing.

Example: satisfaction 1-5 into three levels: `lowest to 2` -> 1, `3` -> 2, `4 to highest` -> 3.

## Reverse items

For negatively worded items of a questionnaire: new value = lowest + highest - old value. On a
1-5 scale, 1 becomes 5 and 2 becomes 4. Xmetrica fills in the lowest and highest value found in the
items; set them to the possible values of the scale if some were never used. New variables get the
ending `_r` (it can be changed), or the items themselves are changed.

## Compute a variable

A new variable from a formula, for example `(q1 + q2 + q3) / 3` or `log(income)`.

- Arithmetic: `+ - * / ^` and brackets.
- Comparisons and logic: `== != < <= > >=`, `and`, `or`, `not` (a comparison gives 1 or 0).
- Functions: `abs`, `sqrt`, `exp`, `log`, `log10`, `round(x, digits)`, `min`, `max`, `mean`, `sum`
  (across the values of one case), `z(x)` (standard scores) and `missing(x)` (1 when x is missing).
- A variable whose name has spaces or special characters is written `v("my variable")`.
  Double-click a variable in the list to insert it.
- A missing value in the formula gives a missing result; this holds for `mean` and `sum` as well.
  For scale scores that allow some unanswered items, use **Scale score**.

## Scale score

The score of a questionnaire scale for each case: the **mean** of the items it answered, if it
answered at least the given number of items. The **sum** is that mean times the number of items, so
a case with one unanswered item is not punished. The dialog shows Cronbach's alpha of the chosen
items. Reverse negatively worded items first.

## Factor scores

**Save factor scores...** under the result of a factor analysis (from version 1.2) makes a new variable for each
factor. The step keeps the weights, so the scores do not change when the analysis is run again; only the names can be
changed. Cases with a missing answer get no score.

## Select cases

Only the cases for which a condition is true are used, from now on. Examples: `faculty == 2`,
`age >= 20 and gender == 1`, `city != "Mostar"`. Cases where the condition is missing are left out.
Every result and the report say which cases were selected ("selected cases: faculty == 2, 44 of
120"). Remove the step to use all cases again.
