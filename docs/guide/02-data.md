# 2. Data and variables

## Opening data

On the **Data** page click **Open data file...** (or **File > Open data...**, Ctrl+D). Xmetrica
reads:

| Format | Notes |
|---|---|
| CSV and text (`.csv`, `.txt`, `.tsv`, `.dat`) | The separator (comma, semicolon, tab), the decimal sign and the text encoding are recognised automatically. The first row holds the variable names. |
| Excel (`.xlsx`, `.xlsm`, `.xls`) | The first sheet; the first row holds the variable names. Empty columns are left out. |
| SPSS (`.sav`, `.zsav`) | Variable labels, value labels, missing-value codes and measurement levels are read as well. |
| Stata (`.dta`) | Variable labels and value labels are read as well. |

The original file is never changed. The data are shown in a table, one row per case.

Xmetrica remembers the data file in the project together with a fingerprint of its contents.
When you reopen a project and the file has changed since the project was saved, Xmetrica warns
you that the stored results may not match the data any more; **Re-run all** on the Report page
updates them. When the file has been moved, Xmetrica asks where it is now.

## The Variables page

The measurement level of a variable decides which analyses fit, so check it before analysing.

| Column | Meaning |
|---|---|
| Name | The name in the data file (cannot be changed here). |
| Label | A readable name used in tables and texts, for example "Exam score (0-100)". |
| Type | numeric or text. |
| Measure | **nominal** = categories without order (faculty, gender); **ordinal** = ordered categories (agreement 1-5); **scale** = numbers that can be averaged (age, score). |
| Value labels | Names of codes, for example `1 = Female; 2 = Male`. |
| Missing codes | Codes that mean "no answer", for example `99`. They are treated as missing in every analysis. |

Double-click a cell to edit it. When a file has no measurement levels, Xmetrica makes a first
guess: text and whole numbers with at most 10 different values are taken as nominal, other numbers
as scale. Check this guess, above all for rating scales (which are usually ordinal) and for codes
such as postal numbers.

The changes are stored in the project, not in the data file.

## Missing values

Empty cells and the missing codes of a variable are missing values. Each analysis says how it
handles them (for example, variable by variable for descriptive statistics, or only complete
cases for regression), and the number of cases used is shown with every result.

## Saving the data

**File > Save data as...** saves the data as they are used, with all transformations and the
selection of cases applied, as a CSV file (comma-separated, decimal point, UTF-8) or an Excel
workbook. Missing codes are written as empty cells, so the new file means the same when it is
opened again. The Excel workbook has a second sheet, "Variables", with the labels, measurement
levels, value labels and missing codes. The original data file can never be overwritten this way.
