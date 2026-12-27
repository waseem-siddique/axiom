# How AXIOM counts marks

Every course type has an **assessment scheme** (`assessment_schemes`), and each scheme
has **components** (`assessment_components`). A component says what it is worth, which
part of the course it belongs to (CIE or SEE), and how it combines with its neighbours.

| Column | Meaning |
| --- | --- |
| `code` | stable key, e.g. `MID_1`, `LAB_EXTERNAL_EXAM` |
| `assessment_type` | the enum value stored on `academic_records` |
| `category` | `CIE` (internal) or `SEE` (semester end) |
| `max_marks` | the most a student can score on this component |
| `weight` | marks this component contributes to the 100-mark course total |
| `aggregation_group` / `aggregation` | components in one group are combined; the two mids are `AVERAGE` |

## The arithmetic

For each component with a stored record:

```
share        = weight / (number of components in the group, when the group is averaged)
contribution = marks / max_marks * share
```

A missing record contributes zero and is flagged `recorded: false`, so an incomplete
import cannot inflate a total.

```
CIE   = sum of contributions where category = CIE
SEE   = sum of contributions where category = SEE
total = CIE + SEE
```

Then:

- `percent = total / (cie_max + see_max) * 100`
- grade: O 90+, A+ 80+, A 70+, B+ 60+, B 50+, C 40+, F below 40
- pass: CIE at or above `min_cie_percent`, SEE at or above `min_see_percent` (when the
  scheme has a SEE part) and total at or above `min_total_percent`
- remarks name the part that failed, e.g. "End semester 18/60 is below the 35% requirement"

## Worked example

Theory course, mid 1 = 21/30, mid 2 = 18/30, assignment 4/5, viva 3/5, end semester 38/60.

- Mid group: (21/30 + 18/30) / 2 = 0.65 → 0.65 x 30 = 19.5 of the 40 CIE marks
- Assignments: 4/5 x 5 = 4.0
- Viva: 3/5 x 5 = 3.0
- CIE = 26.5 / 40
- SEE = 38/60
- Total = 64.5 / 100 → 64.5%, grade B+

## Where this is used

- `GET /api/student/dashboard` and `GET /api/faculty/students/{id}` return every course
  with its components, CIE, SEE, total, grade, pass state and attendance.
- `app/services/analysis.py` recomputes `performance_snapshots` (percent, band, trend,
  evidence lines) and `student_attention` after every import, so the dashboards and the
  future planning engine read numbers that match the marks on file.
