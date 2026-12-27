"""Phase 0 checks: demo attempts, marks sheet round-trip, quiz marks lock."""
import uuid
import unittest
from decimal import Decimal
from types import SimpleNamespace

from app.models import AssessmentType
from app.services import imports as import_service
from app.services import marks_export
from app.services.periodic_tests import TestError, record_results
from app.services.quizzes import QuizError, update_quiz_marks
from scripts import seed_demo_data


class DemoAttemptTests(unittest.TestCase):
    def test_simulated_attempt_answers_every_question_and_respects_max_marks(self):
        test = SimpleNamespace(
            id=uuid.uuid4(), max_marks=Decimal("10"),
            questions=[
                {"id": f"q{index}", "options": ["a", "b", "c", "d"],
                 "correct_option": 1, "topic_id": None}
                for index in range(10)
            ],
        )
        student_id = uuid.uuid4()
        first = seed_demo_data.simulate_attempt(test, student_id, 0.7)
        second = seed_demo_data.simulate_attempt(test, student_id, 0.7)
        self.assertEqual(first, second)
        answers, marks = first
        self.assertEqual(len(answers), 10)
        self.assertTrue(all(0 <= item["selected_option"] < 4 for item in answers))
        self.assertGreaterEqual(marks, Decimal("0"))
        self.assertLessEqual(marks, Decimal("10"))

    def test_single_option_question_does_not_crash(self):
        test = SimpleNamespace(
            id=uuid.uuid4(), max_marks=Decimal("1"),
            questions=[{"id": "q0", "options": ["only"], "correct_option": 0, "topic_id": None}],
        )
        answers, marks = seed_demo_data.simulate_attempt(test, uuid.uuid4(), 0.2)
        self.assertTrue(answers[0]["is_correct"])
        self.assertEqual(marks, Decimal("1"))


class QuizMarksLockTests(unittest.TestCase):
    def test_update_quiz_marks_rejects_online_quiz(self):
        faculty_id = uuid.uuid4()
        test = SimpleNamespace(
            questions=[{"id": "q0", "options": ["a", "b"], "correct_option": 0}],
            classroom_id=uuid.uuid4(), max_marks=Decimal("2"),
        )
        classroom = SimpleNamespace(owner_id=faculty_id, archived_at=None)

        class FakeDb:
            def get(self, _model, _identity):
                return classroom

        with self.assertRaises(QuizError):
            update_quiz_marks(FakeDb(), test, [], faculty_id=faculty_id)

    def test_record_results_rejects_online_quiz(self):
        faculty_id = uuid.uuid4()
        test = SimpleNamespace(
            id=uuid.uuid4(), questions=[{"id": "q0", "options": ["a", "b"], "correct_option": 0}],
            created_by=faculty_id,
        )

        class FakeDb:
            def scalar(self, _query):
                return test

        with self.assertRaises(TestError):
            record_results(FakeDb(), test.id, [], faculty_id=faculty_id)


class MarksSheetTests(unittest.TestCase):
    def _scheme(self):
        return SimpleNamespace(components=[
            SimpleNamespace(assessment_type=AssessmentType.MID_1, max_marks=30, name="Mid Term 1"),
            SimpleNamespace(assessment_type=AssessmentType.MID_2, max_marks=30, name="Mid Term 2"),
            SimpleNamespace(assessment_type=AssessmentType.END_SEMESTER, max_marks=60, name="Semester end exam"),
        ])

    def _sheet(self):
        student_id = uuid.uuid4()
        return marks_export.build_marks_sheet(
            classroom_id=uuid.uuid4(),
            subject_code="23CS28PE633",
            subject_name="Scripting Languages",
            term="2026-27 Semester 7",
            students=[("23CS000001", "Sample Student", student_id)],
            scheme=self._scheme(),
            existing_marks={(student_id, AssessmentType.MID_1): Decimal("24")},
        )

    def test_marks_sheet_keeps_existing_marks_and_blank_remaining_cells(self):
        headers, rows = self._sheet()
        self.assertEqual(headers[:5], ["Roll Number", "Full Name", "Subject Code", "Subject Name", "Term"])
        self.assertEqual(headers[5:], ["Baseline", "Mid 1", "Mid 2", "End Sem"])
        # The recorded Mid 1 mark is preserved.
        self.assertEqual(rows[0][6], "24")
        # Unrecorded marks stay blank, so the sheet is an honest editable template.
        self.assertEqual(rows[0][5], "")
        self.assertEqual(rows[0][7], "")
        self.assertEqual(rows[0][8], "")

    def test_existing_baseline_marks_keep_their_percentage(self):
        student_id = uuid.uuid4()
        headers, rows = marks_export.build_marks_sheet(
            classroom_id=uuid.uuid4(),
            subject_code="23CS28PE633",
            subject_name="Scripting Languages",
            term="2026-27 Semester 7",
            students=[("23CS000001", "Sample Student", student_id)],
            scheme=self._scheme(),
            existing_marks={(student_id, AssessmentType.BASELINE): (Decimal("20"), Decimal("25"))},
        )
        self.assertEqual(headers[5], "Baseline")
        self.assertEqual(rows[0][5], "80")

    def test_csv_and_xlsx_sheets_map_back_to_assessment_columns(self):
        headers, rows = self._sheet()
        for filename, content in (
            ("marks.csv", marks_export.render_csv(headers, rows)),
            ("marks.xlsx", marks_export.render_xlsx(headers, rows)),
        ):
            inspected = import_service.inspect_file(filename, content)
            mapping = inspected["suggested_mapping"]
            self.assertEqual(mapping["Roll Number"], "roll_number")
            self.assertEqual(mapping["Subject Code"], "subject_code")
            self.assertEqual(mapping["Term"], "term")
            self.assertEqual(mapping["Baseline"], f"assessment:{AssessmentType.BASELINE.value}")
            self.assertEqual(mapping["Mid 1"], f"assessment:{AssessmentType.MID_1.value}")
            self.assertEqual(mapping["End Sem"], f"assessment:{AssessmentType.END_SEMESTER.value}")

    def test_marks_template_route_is_registered(self):
        from app.main import app

        routes = {
            (method, route.path)
            for route in app.routes
            for method in getattr(route, "methods", set())
        }
        self.assertIn(("GET", "/api/classrooms/{classroom_id}/marks/template"), routes)


class SchemeSeedingTests(unittest.TestCase):
    class FakeDb:
        def __init__(self, existing=False):
            self.existing = existing
            self.added = []

        def scalar(self, _statement):
            return uuid.uuid4() if self.existing else None

        def add(self, value):
            self.added.append(value)

        def flush(self):
            for value in self.added:
                if getattr(value, "id", None) is None:
                    value.id = uuid.uuid4()

    def test_missing_r23_schemes_are_installed_with_components(self):
        from app.db.seed import ensure_assessment_schemes
        from app.models import AssessmentScheme, CourseType

        db = self.FakeDb()
        ensure_assessment_schemes(db)
        schemes = [item for item in db.added if isinstance(item, AssessmentScheme)]
        components = [item for item in db.added if not isinstance(item, AssessmentScheme)]
        self.assertEqual({scheme.course_type for scheme in schemes}, set(CourseType))
        self.assertEqual(len(schemes), len(CourseType))
        self.assertEqual(len(components), 22)
        scheme_ids = {scheme.id for scheme in schemes}
        self.assertTrue(all(component.scheme_id in scheme_ids for component in components))
        self.assertTrue(all(component.id for component in components))

    def test_existing_schemes_are_left_untouched(self):
        from app.db.seed import ensure_assessment_schemes

        db = self.FakeDb(existing=True)
        ensure_assessment_schemes(db)
        self.assertEqual(db.added, [])


if __name__ == "__main__":
    unittest.main()
