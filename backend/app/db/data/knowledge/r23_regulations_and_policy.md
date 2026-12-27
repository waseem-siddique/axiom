# AXIOM R23 Academic Regulations, Classification, and Study Policy

## 1. Deterministic Student Classification (D3)

AXIOM computes student classification deterministically using faculty-entered assessment marks across a subject classroom. AI agents explain the score and recommend study steps, and never modify a student's classification band.

### Subject Composite Score Formula
For each enrolled subject with assessments out of 100 normalized percentages:
- **Baseline Test**: 20% weight (`0.20 * baseline`)
- **Mid-1 Examination**: 40% weight (`0.40 * mid1`)
- **Mid-2 Examination**: 40% weight (`0.40 * mid2`)

When Baseline is absent, the remaining Mid-1 and Mid-2 weights renormalize proportionally (`0.50 * mid1 + 0.50 * mid2`).
The overall `student_score` is the credit-weighted mean of subject scores across the cohort.

### Classification Bands
- **CRITICAL**: Computed score is strictly below `CRITICAL_PERCENT` (default `50%`) **OR** the student ranks in the bottom `CRITICAL_QUANTILE` (default `25%`) of the cohort, provided the student has marks recorded in at least 2 of the 3 assessments (`BASELINE`, `MID_1`, `MID_2`).
- **INSUFFICIENT_DATA**: Assigned whenever fewer than 2 assessments have been recorded. A student with insufficient assessment evidence is never labeled CRITICAL silently.
- **WATCH**: Student scores near the cutoff band (`< 60%`) without tripping CRITICAL thresholds.
- **REGULAR**: Meets all expectations (`>= 60%` and outside bottom quartile).

### Improvement Trend
Trend is measured as `Mid-2 - Mid-1`. Trend is an explanatory signal shown to faculty and students and does not override threshold classification.

## 2. Subject Weakness vs. Topic Weakness (D5)

- **Subject & Unit Weakness**: Derived from exam percentages (`BASELINE`, `MID_1`, `MID_2`, and `UNIT` periodic tests).
- **Topic Weakness**: Derived strictly from **topic-wise periodic tests** (`PeriodicTestKind.TOPIC`). Exam marks never automatically claim that a specific fine-grained topic inside a unit is weak without topic-test evidence.

## 3. Attendance & Progression Policy

- Students must maintain at least **75% attendance** across lectures and laboratories per semester.
- Attendance between **65% and 74.9%** requires documented medical or academic condonation approval.
- Below **65%** places the student at high detention risk and triggers immediate faculty mentor notification.
- When a classroom term closes, completed classroom enrollments trigger academic term progression audits.

## 4. Weekly Study Plan Budget & Task Recovery

To avoid burnout and enforce realistic student pacing, generated study weeks follow system study caps:
- **Weekly Study Budget**: `WEEKLY_STUDY_MINUTES = 360` minutes per week.
- **Session Length**: `SESSION_MINUTES = 40` minutes per focused study task.
- **Daily Ceiling**: `MAX_MINUTES_PER_DAY = 120` minutes maximum per study day.
- **Study Days**: Up to `6` days per week.

If a student misses a planned session, they must record the difficulty and actual minutes spent and trigger missed-task recovery. Recovery reschedules missed work into upcoming days within daily caps while preserving completed history.
