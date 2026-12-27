"""Offline checks for the clean AXIOM bootstrap and its roster template."""
import json
import unittest
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "backend" / "app" / "db" / "data"


class CleanWorkspaceTests(unittest.TestCase):
    def test_catalogue_keeps_eight_branches_and_all_semesters(self):
        campus = json.loads((DATA / "campus.json").read_text(encoding="utf-8"))
        fallback = json.loads((DATA / "r23_subjects.json").read_text(encoding="utf-8"))["subjects"]
        branches = [row for row in campus if row.get("programme_code")]
        self.assertEqual(len(branches), 8)
        for branch in branches:
            subjects = branch.get("subjects") or fallback
            semesters = {subject["semester"] for subject in subjects}
            self.assertEqual(semesters, set(range(1, 9)), branch["programme_code"])
        self.assertTrue(all("faculty" not in row for row in campus))

    def test_bundled_person_and_class_list_fixtures_are_gone(self):
        self.assertFalse((DATA / "student_roster.json").exists())
        self.assertFalse((DATA / "faculty.json").exists())
        self.assertFalse((DATA / "class_lists").exists())

    def test_roster_template_has_sixty_empty_student_rows(self):
        path = ROOT / "backend" / "templates" / "60_student_roster_template.xlsx"
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            rows = list(workbook.active.iter_rows(values_only=True))
        finally:
            workbook.close()
        self.assertEqual(rows[0], ("roll_number", "full_name", "phone", "email", "branch", "year_of_study", "semester"))
        self.assertEqual(len(rows[1:]), 60)
        self.assertTrue(all(not any(value for value in row) for row in rows[1:]))

    def test_supplied_roster_photo_is_converted_to_an_uploadable_workbook(self):
        path = ROOT / "backend" / "templates" / "4CSEA_Student_Roster_2026-27.xlsx"
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            rows = list(workbook.active.iter_rows(values_only=True))
        finally:
            workbook.close()
        self.assertEqual(rows[0][:3], ("S.No", "Roll Number", "Full Name"))
        self.assertEqual(len(rows[1:]), 64)
        self.assertEqual(rows[1][1:], ("23281A0501", "Kasthuri Neha Gayathri", None, None))
        self.assertEqual(rows[-1][1:3], ("24285A0505", "T. Siddartha"))

    def test_compose_uses_a_new_isolated_postgres_volume(self):
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("axiom_flow_pgdata", compose)
        self.assertIn("axiom_flow_storage", compose)
        self.assertIn('"127.0.0.1:5433:5432"', compose)
        self.assertIn("postgresql+psycopg://axiom_flow:axiom_flow_local_dev@db:5432/axiom_flow", compose)
        self.assertIn('docker compose -f (Join-Path $Root "docker-compose.yml") -p "axiom-flow-demo"',
                      (ROOT / "scripts" / "start.ps1").read_text(encoding="utf-8"))
        self.assertIn('require a local Windows Docker Desktop context',
                      (ROOT / "scripts" / "start.ps1").read_text(encoding="utf-8"))
        self.assertNotIn("axiom_pgdata:/var/lib/postgresql/data", compose)
        self.assertNotIn("${POSTGRES_HOST_PORT", compose)

    def test_student_roster_claim_routes_are_registered(self):
        from app.main import app

        routes = {
            (method, route.path)
            for route in app.routes
            for method in getattr(route, "methods", set())
        }
        self.assertIn(("GET", "/api/auth/student-roster"), routes)
        self.assertIn(("POST", "/api/auth/signup/student"), routes)
        self.assertIn(("GET", "/api/classrooms/roster-template/download"), routes)
        self.assertIn(("GET", "/api/classrooms/provided-roster/download"), routes)
        self.assertIn(("GET", "/api/ai/providers"), routes)
        self.assertIn(("POST", "/api/classrooms/{classroom_id}/syllabus/scan"), routes)
        self.assertIn(("POST", "/api/classrooms/{classroom_id}/syllabus/register"), routes)
        self.assertIn(("POST", "/api/classrooms/{classroom_id}/topics/{topic_id}/study-sheet"), routes)
        self.assertIn(("POST", "/api/classrooms/{classroom_id}/topic-quizzes"), routes)
        self.assertIn(("POST", "/api/classrooms/{classroom_id}/critical-students/evaluate"), routes)


if __name__ == "__main__":
    unittest.main()
