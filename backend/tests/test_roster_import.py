import uuid
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.models import ClassroomEnrollment, Department, Programme, Subject, User
from app.services.classrooms import import_roll_list


class FakeSession:
    def __init__(self, subject, programme, department):
        self.catalogue = {Subject: subject, Programme: programme, Department: department}
        self.added = []

    def get(self, model, identity):
        if model in self.catalogue:
            return self.catalogue[model]
        return None

    def scalar(self, _query):
        return None

    def add(self, row):
        if isinstance(row, User) and row.id is None:
            row.id = uuid.uuid4()
        self.added.append(row)

    def flush(self):
        return None

    def commit(self):
        return None


class RosterImportTests(unittest.TestCase):
    def test_excel_style_roster_row_creates_student_and_classroom_enrollment(self):
        programme_id = uuid.uuid4()
        department_id = uuid.uuid4()
        subject = SimpleNamespace(
            id=uuid.uuid4(), programme_id=programme_id, year_of_study=1,
        )
        programme = SimpleNamespace(id=programme_id, department_id=department_id)
        department = SimpleNamespace(id=department_id, code="CSE")
        classroom = SimpleNamespace(
            id=uuid.uuid4(), subject_id=subject.id, semester=1,
            academic_year="2026-27", join_code="ABCDEFG2",
        )
        db = FakeSession(subject, programme, department)
        content = (
            "roll_number,full_name,phone,email,branch,year_of_study,semester\n"
            "23CS000001,Sample Student,9876543210,student@example.edu,CSE,1,1\n"
        ).encode("utf-8")

        with patch("app.services.classification.recompute_classroom"):
            result = import_roll_list(
                db, classroom, actor_id=uuid.uuid4(),
                filename="roster.csv", data=content,
            )

        self.assertEqual(result["created"], 1)
        self.assertEqual(result["added"], 1)
        self.assertEqual(result["join_code"], classroom.join_code)
        self.assertEqual(result["rows"][0]["status"], "created")
        self.assertEqual(sum(isinstance(row, User) for row in db.added), 1)
        self.assertEqual(sum(isinstance(row, ClassroomEnrollment) for row in db.added), 1)


if __name__ == "__main__":
    unittest.main()
