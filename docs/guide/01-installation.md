# 1. Installation and first start

## Windows

Download the installer (`Xmetrica-<version>-setup.exe`) from the
[Releases page](https://github.com/tihomirveselinovic/Xmetrica/releases) and run it. The installer
contains everything the program needs, including R and the Python engine; nothing else has to be
installed. Administrator rights are not required for an installation for your own user.

Start Xmetrica from the Start menu. A project file (`.xmetrica`) opens in Xmetrica with a
double-click.

## From the source code (Windows, macOS, Linux)

1. Install Python 3.11 or newer and R 4.x.
2. Install the Python packages:
   `pip install PySide6 pandas numpy scipy statsmodels openpyxl pyreadstat`
3. Install the R package used to exchange data with the program:
   `install.packages("jsonlite")`
4. Start the program with `python run_xmetrica.py`.

If R is installed in an unusual place, choose **Settings > Path to R...** and point to
`Rscript` (`Rscript.exe` on Windows). Without R, Xmetrica still works with the Python engine.

## First start

The window shows the six steps on the left. From version 1.2, the first page lists your
last projects and data files (also **File > Open recent**); the list is kept on your computer only and
**Clear the list** empties it. Click **Open example data** on the first page to try
the program with a small data set of 120 students (faculty, gender, age, study hours, exam score
and satisfaction with the course).

To check that both engines compute correctly on your computer, choose **Help > Check engines
(self-test)**. It runs known reference problems in R and in Python and reports "SELFTEST PASSED"
when every number is right.

## Language, look and keyboard

From version 1.2 the windows can also be in Bosnian: **Settings > Program language**. From version 1.3 the results can be
too: **Settings > Report language** sets the language of the checks of step 4, the results, the charts, the methods text and the
reports. The two are independent, so you can work in Bosnian and write the report in English. A Bosnian report has a decimal
comma (p = 0,032) and explains the symbols (M, SD, df, CI) below its tables. Changing the report language writes the results
again; nothing is computed again. A result whose data have changed since keeps its language until you run it again. This guide
and the R and Python scripts are in English. **Settings > Appearance** has a light and a dark look, or the same as in Windows;
saved charts and reports are always on white. Both are used at once and your project stays open.

| Keys | What they do |
|---|---|
| Ctrl+1 ... Ctrl+6 | Go to a step |
| Ctrl+Enter | The main (filled) button of the page |
| Ctrl+F | Search the variables, when the list has a search field |
| Tab, Space | Move between the controls, tick or press |
| Ctrl+D, Ctrl+O, Ctrl+S, Ctrl+E | Open data, open a project, save the project, export the report |
| F1 | This guide |

## Settings that are kept

Xmetrica remembers the language, the look, the engine, whether results are checked with both engines, whether charts are
shown, the path to R and the last folder you used.
