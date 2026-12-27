# Account setup in the clean AXIOM workspace

The clean database starts with no user accounts, classrooms, marks, or uploaded
documents. It installs the academic catalogue only.

Faculty can create an account from **Create a faculty account** on the sign-in
page. They provide their name, email, password, profession, and department.
After signing in, they create classrooms using the catalogue's subject and
semester choices.

Student accounts are not prefilled. Faculty can upload the blank 60-row workbook
at `backend/templates/60_student_roster_template.xlsx` or the converted workbook
from the supplied class list at
`backend/templates/4CSEA_Student_Roster_2026-27.xlsx` (64 students). Each row
needs a roll number and full name; email and phone are optional. New students
use the room's join code, select their roll number, and set their own email and
password.

Each person chooses their own password. Settings lets an authenticated user
change that password later. There is no shared demo password or bundled account
list.
