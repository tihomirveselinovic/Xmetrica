# Validation

Run all checks with `python tests/run_tests.py`; an installed program checks itself with
**Help > Check engines** (or `Xmetrica.exe --selftest report.txt`).

## Descriptive statistics (0.1)

| Check | Result |
|---|---|
| NIST StRD univariate data sets NumAcc1-4 (certified mean and SD), both engines | mean: 15 correct digits; SD: 15 / 15 / 9.5 / 8.3 digits. NumAcc4 cannot reach more than about 8 digits from double-precision input; the required minimum is 9 digits for NumAcc1-3 and 8 for NumAcc4 |
| Exact rational arithmetic (mean, variance, skewness G1, kurtosis G2, percentiles of both methods) | agreement to 1e-12 |
| R engine = Python engine (example data, both percentile methods, edge cases: constant variable, 1, 2 and 3 values, all values missing, large negative values, one-column data) | agreement to 1e-10 (relative) |
| Generated R and Python scripts reproduce the engine numbers (CSV and .sav data) | agreement to 1e-9 |

Formulas: skewness and kurtosis are the sample-adjusted G1 and G2 with standard errors
sqrt(6n(n-1)/((n-2)(n+1)(n+3))) and 2 SE(G1) sqrt((n^2-1)/((n-3)(n+5))).
Percentiles: `weighted` = weighted average at (n+1)p (R type 6, the default); `linear` = linear
interpolation (R type 7, R's default). The Python engine computes skewness and kurtosis
with SciPy, the R engine from the central moments, so the agreement test compares two different
computations.
