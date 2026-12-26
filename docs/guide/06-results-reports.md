# 6. Results, charts and reports

## The Results page

Each result shows, from top to bottom:

- **In plain words**: each finding as a sentence with the statistics in APA format;
- **tables** in APA style, with notes that name the test version and corrections used;
- **charts**, where they help: histograms with a box plot for descriptive statistics, bar charts
  for frequencies, means with confidence intervals for group comparisons, scatter plots for
  correlations, and diagnostic plots (residuals against predicted values, normal Q-Q plot, Cook's
  distance) for linear regression;
- **Checks and more tables**: tables and charts that check or complete the main ones, for example Levene's
  test or the diagnostics of a regression; click to open them (from version 1.2);
- a **methods text** for the paper, also opened with a click;
- which engine computed the result and, when the result was checked with both engines, how
  closely they agree.

What you open stays open for the next results too. **Copy** puts the whole result as text on the clipboard,
also the parts that are closed. **Save as PNG** under a chart saves it as an
image at 300 dpi, ready for a paper. Charts can be turned off in
**Settings > Show charts with the results**.

## The Report page

The Report page lists the analyses of the whole **analysis plan** (all analyses run so far) with their
findings; **Show the result** opens one of them. Below is the combined **methods text** with its own **Copy**
button. The exported report always has all tables, charts and notes. The buttons:

| Button | What it does |
|---|---|
| Export report... | All results of the plan in one file (see below). Also **File > Export report...** (Ctrl+E). |
| Save script... | An R or Python script that reproduces the selected analysis without Xmetrica (see [Engines, checks and scripts](07-engines-scripts.md)). |
| Save project... | Saves the project with the data reference, variables, transformations, plan and results. |

The plan itself is on the left below the steps (on the right before version 1.2). Click an analysis to
show its result again. **Re-run all** runs every analysis of the plan again, for example after the data have changed; **Remove** takes the selected
one off the plan.

## Report formats

| Format | Content |
|---|---|
| Word (`.docx`) | APA 7 style: numbered tables with titles and notes, editable in Word; charts as figures; the plain-words findings and the methods text. Times New Roman throughout. |
| Excel (`.xlsx`) | One sheet per analysis, with real numbers (not text), so you can compute with them. |
| Web page (`.html`) | The whole report with charts, opens in any browser. |
| Text (`.txt`) | Plain text tables. |

The report names the data file and, when cases were selected, which ones. When the analyses of a plan
come from different data files, each analysis names its own. If you open other data or change a
transformation, an older result stays as it was, but its charts and its script are no longer offered,
because they would show the new data; run the analysis again.

## How to cite

**Help > How to cite** gives the reference with the version you use, in APA 7 style and as BibTeX, and a
sentence for the methods section. Each has a **Copy** button.
