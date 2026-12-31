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
as scale.

### Category, rating or number?

Three to ten different whole numbers can mean three things, and the values alone do not show which. From version 1.4 such
variables are marked in the table, and **Answer...** below it asks what they are:

| Answer | Measure | Example | In a regression |
|---|---|---|---|
| **Category** | nominal | 1 = economics, 2 = law; education in groups | dummy variables, each compared with a reference category |
| **Rating** | ordinal | agreement from 1 to 5 | used as a number: one step up is taken to mean the same everywhere |
| **Number** | scale | number of children, years | used as a number |

The answer changes results, not only labels: education in three groups is two dummy variables as a category, but one slope
as a number. You can answer later; the analysis then runs with the guess, and step 4 and the result say so. A level that
an SPSS file states is not asked about.

A count such as the number of children is a **number** although it takes only whole values. Means, t-tests and regression
treat it like any other number; its chart has one bar for each value. (Models made for counts, such as Poisson
regression, are not in Xmetrica yet.)

The changes are stored in the project, not in the data file.

## Answers given as text

Survey tools often save answers as text, for example "Agree (4)" or just "Agree". From version 1.4 the Variables page
notices such columns and offers **Turn into numbers...** (also in the **Transform** menu); see
[Transforming data](03-transformations.md).

## Missing values

Empty cells and the missing codes of a variable are missing values. Each analysis says how it
handles them (for example, variable by variable for descriptive statistics, or only complete
cases for regression), and the number of cases used is shown with every result.

**Analyze > Missing values...**, or the tick **Add an overview of the missing values** under "Describe data" in step 3
(from version 1.4), shows how much is missing in each variable and each case and which variables are missing together.
Nothing is filled in: Xmetrica does not impute missing values.

## Saving the data

**File > Save data as...** saves the data as they are used, with all transformations and the
selection of cases applied, as a CSV file (comma-separated, decimal point, UTF-8) or an Excel
workbook. Missing codes are written as empty cells, so the new file means the same when it is
opened again. The Excel workbook has a second sheet, "Variables", with the labels, measurement
levels, value labels and missing codes. The original data file can never be overwritten this way.
