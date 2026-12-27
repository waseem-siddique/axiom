# AXIOM data model

> The application uses Alembic migrations and installs only the academic
> catalogue at startup. It does not seed accounts, classrooms, marks, or course
> materials. See [the current product flow](axiom-product-flow.md).

The schema covers all ten modules from the abstract, plus the assessment model and the
R23 course catalogue. Tables are created by SQLAlchemy on API startup;
`backend/sql/schema.sql` is a historical snapshot for reference; Alembic is the
source of truth for new databases.

## Module to table map

| Module | Tables | Notes |
| --- | --- | --- |
| 1. User Authentication & Role Access | `users`, `student_profiles`, `faculty_profiles`, `auth_sessions`, `departments`, `programmes` | Login identity is separate from role profiles. `auth_sessions` stores one hashed refresh token per login for session listing, rotation, and logout. |
| 2. Academic Dashboard & Student Monitoring | reads from `performance_snapshots`, `student_attention`, `study_tasks` | No new tables: the dashboard is a read model over Module 5 and Module 8 data. |
| 3. Academic Data Management & Import | `academic_records`, `attendance_records`, `academic_terms`, `subjects`, `import_batches`, `import_issues` | One `academic_records` row per student, subject, term and assessment component. `attendance_records` holds classes held and attended. `import_batches` keeps the column mapping, kind (marks or attendance) and row counts; `import_issues` keeps one row per rejected or flagged row with its original values. |
| 4. Syllabus & Academic Content Management | `syllabus_topics`, `resources`, `documents`, `document_chunks` | A faculty-uploaded syllabus is reviewed into five units and topic rows. Tagged PDFs and notes are extracted, token-counted, chunked, embedded, and indexed by topic; faculty can confirm automatic note matching. |
| 5. Student Performance Analysis & Attention Detection | `performance_snapshots`, `student_attention`, `data_quality_issues` | Snapshots hold the computed marks/attendance per subject and term with a trend and a band; `student_attention` holds the overall flag, score and human-readable reasons. Both are recomputed after every import. |
| 6. AI Academic Analysis & Intervention Planning | `intervention_plans`, `plan_priorities`, `plan_revisions` | A plan carries `evidence_summary`, `explanation`, `confidence` and `model_name`, plus a `parent_plan_id` chain and a revision log. |
| 7. Target Planner & Personalized Study Plan | `student_targets`, `study_plans`, `study_plan_items` | One target per student per term; weekly plans carry a revision number and per-day items with planned minutes. |
| 8. Daily Tasks, Check-ins & Progress Tracking | `study_tasks`, `task_check_ins` | Tasks carry status, difficulty and the student's note; every check-in is also stored as a row, so history survives edits. `study_tasks.rescheduled_from_date` keeps the day a recovered task came from, so a moved task never looks done on time. |
| 9. Reports, Notifications & Faculty Follow-up | `academic_reports`, `report_shares`, `notifications`, `follow_up_notes`, `periodic_tests`, `periodic_test_results` | A report can be individual, group, progress or data-quality; its `payload` keeps the evidence it was written from; sharing is a row in `report_shares`, so read state is tracked. A periodic test carries its audience (`ALL` or `TARGETED`), the units it covers and the rationale that picked the audience; each result row keeps `baseline_percent`, the marks that student had before the test, so improvement is measured rather than asserted. |
| 10. Feedback, Data Quality & Adaptive Recommendations | `feedback`, `data_quality_issues`, `plan_revisions`, `audit_log` | Feedback is rated 1-5 against a plan or a report. `plan_revisions.trigger` records whether a change came from feedback, new performance data or a data-quality problem. |
| Assessment model | `assessment_schemes`, `assessment_components` | One scheme per course type (theory, lab, drawing, project, internal-only, mandatory). Components carry the mark split: mid 1, mid 2, assignments, viva, end semester, lab write-up, lab viva, internal lab exam, lab report, external lab exam. Weights are data, not code. |

## The course catalogue

`subjects` now holds what the R23 course structure publishes: code, title, semester,
year of study, L-T-P hours, credits, R23 category (BS / ES / PC / HS / MC / PE / OE),
course type, regulation, and whether it is an elective and in which group. Elective
options are real rows; a student only "takes" the ones they have records for, which is
how the dashboard hides the rest of the menu.

## Relationships in one paragraph

A `User` has exactly one profile row (`student_profiles` or `faculty_profiles`) depending
on `role`. A student profile belongs to a programme and optionally names a faculty mentor.
Subjects belong to a programme, carry syllabus topics, and point at an assessment scheme
through their course type. Academic records join a student, a subject, a term and an
assessment type, and are unique on that combination, so a re-import updates rather than
duplicates. Attendance records are unique per student, subject and term. Performance
snapshots are derived per student, subject and term. An intervention plan belongs to a
student, references a target and a term, and owns priorities, revisions and study plans.
Study plans own weekly items, and study tasks can point at the item they came from.
Tasks own check-ins. Reports belong to a student (or none, for a group report), are
shared with specific users, and can be referenced by follow-up notes, notifications and
feedback.

## Enum types

Native PostgreSQL enums are used for closed value sets: `user_role`, `user_status`,
`course_type`, `course_category`, `assessment_type`, `component_category`,
`aggregation_rule`, `topic_kind`, `quality_status`, `import_status`, `import_kind`,
`coverage_status`, `resource_scope`, `performance_trend`, `performance_band`,
`attention_level`, `plan_status`, `study_plan_status`, `revision_trigger`, `task_status`,
`task_difficulty`, `report_type`, `notification_event`, `issue_type`. Adding a value later
needs `ALTER TYPE ... ADD VALUE`, so keep the set small and meaningful.

## Where the AI work plugs in

The current classroom flow uses `app/services/syllabus_outline.py` to scan the
selected subject section, `app/services/rag.py` to index topic-scoped materials,
`app/services/quizzes.py` to draft and score topic quizzes, and `app/services/planner.py`
to build critical-student support from observed quiz results. The seed process
installs only branches, subjects, and academic terms.
