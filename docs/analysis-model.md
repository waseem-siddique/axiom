# Module 5 - performance analysis and attention detection

`backend/app/services/analysis.py` turns stored marks and attendance into a
verdict a mentor can defend in a meeting. It never guesses: every line it prints
comes from a component mark, an attendance register row, or a threshold written
down in `backend/.env`.

## What it reads

| Input | Table | Notes |
| --- | --- | --- |
| Component marks | `academic_records` | One row per component: mid 1, mid 2, assignments, viva, end semester, lab components |
| Attendance | `attendance_records` | Classes conducted and attended per subject |
| Assessment pattern | `assessment_schemes`, `assessment_components` | Weights, maximums and the pass percentages |
| Syllabus | `syllabus_topics` | Unit titles, used to name a starting point for each weak subject |
| Target | `student_targets` | Falls back to `DEFAULT_TARGET_PERCENT` (80) |

`app/services/assessment.py` does the arithmetic for one subject: CIE, SEE,
total, percentage, grade and pass state. The analysis service then judges the
result. Keeping those two apart means the analysis can change without touching
how a mark is counted.

## Signals

Each subject is checked against six things. Every signal carries a severity, a
sentence with the actual numbers, and the points it adds to the risk score.

| Code | Fires when | Severity | Points |
| --- | --- | --- | --- |
| `below_pass` | Total under the scheme's pass percentage | high | +18 |
| `internal_short` | CIE under `min_cie_percent` (35) | high | +10 |
| `semester_end_short` | SEE under `min_see_percent` (35) | high | +12 |
| `attendance_below_floor` | Attendance under `ATTENDANCE_FLOOR_PERCENT` (75) | high | up to +25 |
| `mid_declining` | Mid 2 more than 8 points below Mid 1 | medium | +8 |
| `component_missing` | A component of the scheme has no marks | medium | +4 each, max 12 |
| `narrow_margin` | Passing, but under 55% | low | +2 |
| `mid_improving` | Mid 2 more than 8 points above Mid 1 | low | -4 |

## Risk score

Subject risk, 0 to 100:

```
risk = (100 - total%) * 0.55
     + 18  if below the pass mark
     + 10  if the internals are under the requirement
     + 12  if the semester end paper is under the requirement
     + min(25, (floor - attendance) / floor * 100 * 0.25)   when attendance is short
     + min(12, 4 * missing components)
     +/- 8 for a falling or rising mid-term trend
```

Student risk is the **credit-weighted** average of the subject risks, plus 4
points for each failing subject after the first (max 16), plus 6 when the
average sits more than 10 points under target. Weighting by credits matters:
a three-credit core slipping hurts more than a one-credit lab.

## Attention level

| Level | When |
| --- | --- |
| `CRITICAL` | Risk at or above 55, or any subject under 35%, or average attendance under 65% |
| `WATCH` | Risk at or above 28, or any failing subject, or any subject under the 75% attendance rule, or the average more than 10 points under target |
| `OK` | None of the above |

The stored `student_attention.score` is `100 - risk`, so a higher number is
better and the dashboards can show it as a health score.

## Attendance arithmetic

`attendance_short_by` answers "how many classes in a row until this is fixed":

```
needed = (floor * conducted - attended) / (1 - floor)
```

For a subject at 57% after 46 classes that is 34 classes, which is more than a
student can recover by turning up. The planner says so instead of writing an
impossible task: past about a dozen classes the action becomes "take the register
to the mentor", which is what a department actually does.

## What is stored

* `performance_snapshots` - one row per student, subject and term: percentage,
  attendance, trend, band and the evidence lines.
* `student_attention` - one row per student and term: level, score, reasons.

Both are refreshed by `recompute_student`, after every import and whenever a
faculty member presses **Recompute**. The read endpoints compute the full
analysis live, so the screens never show a number the marks do not support.

## API

| Method | Path | Who |
| --- | --- | --- |
| GET | `/api/student/analysis` | student, own only |
| GET | `/api/faculty/students/{id}/analysis` | faculty |
| POST | `/api/faculty/analysis/recompute` | faculty |

The response carries the thresholds that were used (`rules`), so the UI can
print them under the table instead of hiding the policy in code.
