# Modules 9 and 10, notes and periodic tests

This is the design behind the last delivery: reports and follow-up, notifications, feedback
and adaptive recommendations, data quality, faculty notes, periodic tests, and the two
sign-in doors. Read it with `docs/schema-map.md` open.

## Module 9 - reports

A report is written by `app/services/reports.py` and stored in `academic_reports`:

| Field | What it holds |
| --- | --- |
| `report_type` | `INDIVIDUAL`, `GROUP`, `PROGRESS` |
| `summary` | Two or three sentences of plain English, every number taken from the analysis |
| `recommendations` | The actions, one per line, drawn from the plan priorities and the week |
| `payload` | The evidence as it stood: courses with components, attention and its reasons, target and gap, plan, week, periodic tests, follow-up notes |

The payload is stored, not recomputed on read. That is the point: a report shared with a
student in November has to read the same in January, even after the marks move.

Sharing writes a `report_shares` row and a notice. A class report has no single student, so
sharing one is refused with that reason rather than silently doing nothing.

## Module 9 - follow-up and notices

`follow_up_notes` records what was agreed with a student, by whom, and optionally when to
review it. `/api/faculty/follow-up` returns the notes whose review date has arrived
(`due`) separately from the ones still ahead (`upcoming`), so the page answers "who do I
owe a conversation" rather than "what have I written down".

`notifications` is written by the service that did the work, never by the browser:

| Event | Raised when |
| --- | --- |
| `REPORT` | A report is shared, or a periodic test result is recorded |
| `TASK` | A periodic test is scheduled for the student |
| `FOLLOW_UP` | A follow-up note is given a review date (to the faculty member) |

`GET /api/notifications` returns the list and the unread count; the rail shows that count.

## Module 10 - feedback and adaptive recommendations

Feedback is one row per rating in `feedback`, 1 to 5, against a plan or a report.
`app/services/adaptive.py` reads three things together:

1. **Check-ins** over the last 28 days, per subject: sessions due, finished, missed, and how
   many were reported difficult.
2. **Periodic test results** for that subject, against the `baseline_percent` kept on the
   result row.
3. **The student's own ratings** of the last plans.

From that it proposes subject weight factors and a length for the week. Each adjustment
names its evidence in a sentence, for example "2 of 6 sessions were finished in the last 28
days, so the week is asking for more than is happening".

Applying the recommendation does two writes:

- `planner.generate_plan(..., trigger=RevisionTrigger.FEEDBACK)` stores a new plan version.
- `study_plan.generate_week(..., settings=adjusted, weight_scale=scale)` stores a new week
  revision. `weight_scale` multiplies the risk-based weight per subject; the risk score
  stays the base, so an adjustment can nudge a subject but cannot invent one.

A low rating on the plan is treated as evidence about the plan: it shortens the week before
it makes anything harder.

## Module 10 - data quality

`app/services/data_quality.py` scans the term's `academic_records` and
`attendance_records`, and the per-student component coverage, and writes
`data_quality_issues`. A finding is deduplicated against the ones still open, so running the
scan twice does not produce the same complaint twice. Issues are resolved, never deleted, so
the history of what was wrong is still there.

Checks:

- a mark outside 0 to the component's maximum, or a negative mark
- a mark that is missing on a record that exists
- attendance with no classes conducted, attended above conducted, or negative
- a student with no records at all for the term
- a subject missing one of its weighted components
- attendance or marks not captured in 45 days

## Faculty notes

`subject_notes` holds a note for one unit (`unit_no` set, `topic_id` where the syllabus has
that unit) or for the whole subject (`unit_no` NULL). `published` starts false; students read
`/api/student/notes`, which only returns published notes for subjects in their semester.
Only `created_by` can edit or delete a note, so one faculty member cannot overwrite another's
work by accident.

## Periodic tests

A test belongs to a subject and a term, covers a unit range, and carries an audience:

- `TARGETED` - the students the analysis flags in that subject, computed by
  `periodic_tests.subject_snapshot` (below the pass mark, attendance under the rule, or
  currently failing the course), or an explicit list the faculty member ticks.
- `ALL` - the whole semester class.

Each `periodic_test_results` row keeps `baseline_percent`, the student's marks in that
subject before the test, so the screen shows a signed change rather than a bare number.
Test marks live in their own table on purpose: they are evidence for a mentor and for the
adaptive recommendations, not a component the exam branch has to accept.

## Separate sign-in doors

`POST /api/auth/login` accepts an optional `portal` of `STUDENT` or `FACULTY`. When it is
present and does not match the account's role, the request is refused with a message naming
the right door. The UI routes are `/login/student` and `/login/faculty`; `/login` is a
chooser. The check is on the server, so the split does not depend on the page that was used.

## The team, in one place

`frontend/src/lib/team.js` holds the four names, the guide and the department, taken from the
thesis title page. The landing page renders them under About us and `SiteFooter` renders them
on every signed-in page, so there is one place to change them.
