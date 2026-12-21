"""Makes the invented example data set examples/students.(csv|sav). Not real data.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
import os

import numpy as np
import pandas as pd
import pyreadstat

rng = np.random.default_rng(20261221)
n = 120
faculty = rng.integers(1, 4, n)
gender = rng.integers(1, 3, n)
age = np.round(rng.normal(21.5, 1.8, n)).clip(18, 30)
hours = np.round(rng.gamma(3.0, 3.0, n), 1)
score = np.round(45 + 2.2 * hours + 4 * (faculty == 3) + rng.normal(0, 9, n)).clip(0, 100)
satisf = np.round(1 + 4 / (1 + np.exp(-(score - 65) / 10)) + rng.normal(0, 0.6, n)).clip(1, 5)
df = pd.DataFrame({"id": np.arange(1, n + 1), "faculty": faculty, "gender": gender, "age": age,
                   "study_hours": hours, "exam_score": score, "satisfaction": satisf})
df.loc[rng.choice(n, 4, replace=False), "study_hours"] = np.nan
df.loc[rng.choice(n, 3, replace=False), "exam_score"] = np.nan
here = os.path.join(os.path.dirname(__file__), "..", "examples")
df.to_csv(os.path.join(here, "students.csv"), index=False)

sav = df.copy()
sav.loc[rng.choice(n, 5, replace=False), "satisfaction"] = 99    # "no answer" code
pyreadstat.write_sav(
    sav, os.path.join(here, "students.sav"),
    column_labels=["Student ID", "Faculty", "Gender", "Age (years)", "Study hours per week",
                   "Exam score (0-100)", "Satisfaction with the course"],
    variable_value_labels={"faculty": {1: "Economics", 2: "Law", 3: "Engineering"},
                           "gender": {1: "Female", 2: "Male"},
                           "satisfaction": {1: "Very dissatisfied", 2: "Dissatisfied", 3: "Neutral",
                                            4: "Satisfied", 5: "Very satisfied", 99: "No answer"}},
    missing_ranges={"satisfaction": [99]},
    variable_measure={"id": "nominal", "faculty": "nominal", "gender": "nominal", "age": "scale",
                      "study_hours": "scale", "exam_score": "scale", "satisfaction": "ordinal"})
print("ok", df.shape)
