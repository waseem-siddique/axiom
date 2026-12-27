# Modules 7 and 8 - the target, the week and the check-ins

Module 6 writes the plan a mentor hands over. These two modules turn it into
something a student does on a Tuesday evening.

- **Module 7** - the student sets a target, AXIOM measures the gap between it and
  the marks on record, and builds a week of study sessions from the plan's
  priorities and that gap.
- **Module 8** - each session becomes a task on a day. The student checks it in
  (done or missed), says how hard it felt and how long it took, and a missed task
  can be moved into a day that still has room.

Three services own the rules: `app/services/targets.py`,
`app/services/study_plan.py` and `app/services/study_tasks.py`.

## The target and the gap

A target is one row per student per term in `student_targets`: a percentage, an
optional GPA and an optional note. Until a student sets one, the department
default from `DEFAULT_TARGET_PERCENT` applies, and the screen says so.

The gap is arithmetic on the marks already imported, never an estimate:

| Value | How it is computed |
| --- | --- |
| `current_percent` | credit-weighted average of the subject totals, the same number the analysis uses |
| `current_gpa` | grade points per subject (O=10, A+=9, A=8, B+=7, B=6, C=5, F=0) weighted by credits |
| `gap_points` | target minus the credit-weighted average, floored at zero |
| `weighted_points_needed` | `gap_points x credits` - the credit-weighted points still to be found |
| `room_points` per subject | `(100 - subject percent) x credits` - what that subject could still add |
| `points_needed_alone` per subject | `weighted_points_needed / credits` - what one subject alone would have to gain |

Two honest conclusions come out of that:

- if no single subject has enough room, the plan says so and spreads the work;
- attendance under the college rule is reported as a **blocker**, not as a route
  to marks. A student who cannot sit the paper does not have marks to gain, so
  the blocker comes before the study sessions.

The whole thing is deterministic: the same marks and the same target always give
the same gap.

## Building the week

`POST /api/student/study-plan` (or the faculty equivalent) writes one week.

1. **The week.** Monday to Sunday, from `week_start`. Days before today are never
   planned, so building on a Wednesday gives Wednesday to Saturday. On the rest
   day, with nothing left in the week, the next week is the useful target.
2. **What to study.** The intervention plan's priorities first, worst first. Each
   subject's weight is its risk score, floored at 10, so a priority is never
   planned away. When the target gap is still open, the subjects with the most
   room join at a lower weight (20, below the risk floor of 35), so the target
   influences the week instead of decorating the screen.
3. **How much.** `WEEKLY_STUDY_MINUTES` (360 by default) split across the subjects
   by weight, in sessions of `SESSION_MINUTES` (40), with a floor of one session
   each. A largest-remainder split keeps the totals exact.
4. **Which day.** Sessions are spread across the available days, not stacked on
   one, and no day takes more than `MAX_MINUTES_PER_DAY` (120). A day that would
   go over the limit moves the session to the nearest day with room.
5. **Which unit.** A session points at a syllabus unit, starting at the plan's
   unit and walking forward through the subject's units as the week goes on. AXIOM
   still does not track how far the class has reached, so the unit is a starting
   point, not a measurement. It is stated in the docs and on the plan screen.
6. **The tasks.** Each session becomes one `study_tasks` row on that day, with the
   subject, the activity, the estimate and the unit it came from.

Re-planning the same week stores a new revision: the previous `study_plans` row
moves to `ARCHIVED`, tasks already checked in are kept, and open tasks from the
old revision are withdrawn because they were replaced. Nothing is silently
rewritten.

## Check-ins, history and recovery

- **Check-in.** `POST /api/student/tasks/{id}/check-in` takes `DONE` or `MISSED`,
  an optional difficulty (`EASY`, `MODERATE`, `DIFFICULT`), an optional note and
  the minutes actually spent. The task row takes the new status; a
  `task_check_ins` row is appended, so history is never rewritten.
- **Recovered.** A task marked `MISSED` that is completed later becomes
  `RECOVERED`: the work was done, late, and the record says so.
- **Missed by the calendar.** A pending task whose day has passed is marked
  `MISSED` with a check-in row that says the day closed it, not the student.
- **Recovery.** `POST /api/student/tasks/recover` moves overdue tasks into the
  days of the week that still have room under the daily limit. The original date
  stays on the task (`rescheduled_from_date`) and in the check-in log, and
  anything that cannot be placed is returned with the reason instead of being
  dropped or double-booked.
- **Progress.** Completion is measured against the tasks that were due, not the
  whole plan, so a week that has not happened yet is never counted as failure.
  The response carries the week's minutes, the streak of days with everything
  done, and a per-subject breakdown.

## Configuration

```ini
# backend/.env
WEEKLY_STUDY_MINUTES=360   # how much study time a week the planner may spend
SESSION_MINUTES=40         # one session, and one task
STUDY_DAYS_PER_WEEK=6      # Monday to Saturday; the last day is the rest day
MAX_MINUTES_PER_DAY=120    # no day is planned above this
```

These are policy, not code: a department with 60-minute periods or a six-day week
changes them here.

## API

| Method | Path | Who |
| --- | --- | --- |
| GET | `/api/student/target` | student, target and gap |
| PUT | `/api/student/target` | student, body `{"target_percentage": 82, "target_gpa": 8.2, "note": "..."}` |
| GET | `/api/student/study-plan?week_start=YYYY-MM-DD` | student, one week |
| POST | `/api/student/study-plan` | student, build or re-plan a week |
| GET | `/api/student/tasks?start=&end=` | student, tasks in a range with counts |
| POST | `/api/student/tasks/{id}/check-in` | student, body `{"status": "DONE", "difficulty": "MODERATE", "minutes_spent": 45}` |
| POST | `/api/student/tasks/recover` | student, move overdue tasks into the free days |
| GET | `/api/student/tasks/history` | student, every check-in |
| GET | `/api/student/progress` | student, completion, streak, time, per subject |
| GET/PUT | `/api/faculty/students/{id}/target` | faculty |
| GET/POST | `/api/faculty/students/{id}/study-plan` | faculty, read or build the week |
| GET | `/api/faculty/students/{id}/tasks` | faculty |
| GET | `/api/faculty/students/{id}/progress` | faculty |

A student route never takes a student id: the token decides whose rows are read.
Faculty routes are guarded by role, and a check-in on another student's task is a
404 rather than a 403, so the endpoint does not confirm that the task exists.
