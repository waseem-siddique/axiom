# Academic catalogue

The clean bootstrap installs the eight supported branches, their R23 subjects,
and semester options 1 through 8. Catalogue data is not a roster: it creates no
student or faculty accounts and no classrooms.

Faculty setup uses this catalogue to choose a branch, academic year, semester,
subject, and subject code. Syllabus topics and teaching materials will be added
when faculty upload the files for a classroom.

The checked-in catalogue data is in `backend/app/db/data/campus.json` and
`backend/app/db/data/r23_subjects.json`. App startup installs missing catalogue
rows idempotently into the configured database.
