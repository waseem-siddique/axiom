# R23 CSE data in AXIOM

Source: the 205-page `R23 B.Tech. CSE` course structure and syllabus PDF for KITS
Singapur (Kamala Institute of Technology & Science), sent by Waseem on 13 December 2026.

## What is loaded

| Item | Count | Notes |
| --- | --- | --- |
| Courses | 101 | all eight semesters, including every professional and open elective option |
| Syllabus units | 346 | unit number, heading and the full unit text from the PDF |
| Lab experiments | 24 labs | the experiment list from each laboratory course |
| Assessment schemes | 6 | theory, laboratory, drawing, project, internal-only, mandatory |
| Assessment components | 22 | mid 1, mid 2, assignments, viva, end semester, lab write-up, lab viva, internal lab exam, lab report, external lab exam, drawing day-to-day, project guide/review/external |
| Faculty | 27 | from the department faculty page Waseem sent |

The extract lives in `backend/app/db/data/r23_subjects.json` and is loaded by
`backend/app/db/seed.py`. Each course keeps its code, title, L-T-P, credits, R23
category (BS / ES / PC / HS / MC / PE / OE), course type, semester, year, elective
group, units and experiments.

## How the extract was made

`pdftotext -layout` on the PDF, then the course structure tables were transcribed by
hand (they are the part a parser gets wrong), and the unit text was parsed from the
syllabus body by locating each course-code heading and reading the `UNIT - I ... V`
sections until the next heading or the "Text books" block. Labs have no units, so their
experiment lists were read instead. Two mandatory courses (Gender Sensitization,
Constitution of India) have no unit text in the PDF; their topics are left empty rather
than invented.

To regenerate after the department issues a revised PDF: run the same extraction, replace
`r23_subjects.json`, drop the schema and restart the API.

## Assessment pattern

The PDF states the course structure and the syllabus, but not the mark split. The split
in `assessment_schemes` follows the JNTUH pattern that autonomous colleges under JNTUH
use, which is also the pattern Waseem described (mid 1, mid 2, end semester, internal
lab exam, external lab exam):

- Theory: CIE 40 (mid 1 and mid 2 out of 30 each, averaged; assignments 5; viva 5) + SEE 60.
- Laboratory: CIE 40 (write-up 10, viva 10, internal lab exam 10, lab report 10) + SEE 60 (external lab exam).
- Drawing: CIE 40 (day-to-day 20, two mids out of 20 averaged) + SEE 60.
- Project: CIE 40 (guide 20, reviews 20) + SEE 60 (external viva).
- Internal-only course: CIE 50, no SEE.
- Mandatory course: CIE 30, satisfactory / unsatisfactory.

**Check this against the KITS exam branch.** The weights are rows in
`assessment_schemes` and `assessment_components`, so a correction is an UPDATE, not a
code change. Nothing in the code assumes 40/60.
