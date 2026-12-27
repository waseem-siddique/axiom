"""Phase 2 checks: real-time AI progress tracking, local vs API detail levels, and unit quiz removal."""
from io import BytesIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.services import ai_progress, llm, planner, quizzes, runtime_modes


ROOT = Path(__file__).resolve().parents[2]


class FakeResponse(BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


class AIProgressTrackerTests(unittest.TestCase):
    def test_operation_lifecycle_notifies_subscriber_and_enforces_owner(self):
        op_id = "test-op-lifecycle"
        queue, initial = ai_progress.subscribe(op_id, owner_id="user-1")
        self.assertEqual(initial["status"], "running")

        token = ai_progress.set_current_op_id(op_id)
        try:
            ai_progress.emit_step("extract", "Extracting text", detail="5 pages")
            ai_progress.emit_step("embed", "Preparing embeddings", detail="12 chunks")
            ai_progress.finish_operation("Completed indexing 12 chunks.")
        finally:
            ai_progress.reset_current_op_id(token)
            ai_progress.unsubscribe(op_id, queue)

        snapshots = []
        while not queue.empty():
            item = queue.get_nowait()
            if item is not None:
                snapshots.append(item)

        self.assertGreaterEqual(len(snapshots), 3)
        final = snapshots[-1]
        self.assertEqual(final["status"], "completed")
        self.assertEqual(final["summary"], "Completed indexing 12 chunks.")
        self.assertEqual([s["status"] for s in final["steps"]], ["done", "done"])

        with self.assertRaises(PermissionError):
            ai_progress.get_operation(op_id, owner_id="user-2")

    def test_api_vs_local_provider_progress_detail_levels(self):
        settings = Settings(environment="test", demo_mode=False, llm_timeout_seconds=10)

        api_op = "test-op-api"
        ai_progress.ensure_operation(api_op, owner_id="u1")
        token = ai_progress.set_current_op_id(api_op)
        try:
            api_candidate = llm.Candidate("nvidia", "https://integrate.api.nvidia.com/v1", "meta/llama", "k")
            resp = FakeResponse(json.dumps({
                "choices": [{"message": {"content": "{\"ok\": true}"}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 18, "total_tokens": 138},
            }).encode())
            with patch.object(llm, "_provider_candidates", return_value=[api_candidate]), patch.object(
                llm.urllib.request, "urlopen", return_value=resp,
            ):
                llm.chat_json_with_messages([{"role": "user", "content": "hi"}], settings)
            ai_progress.finish_operation("Done")
        finally:
            ai_progress.reset_current_op_id(token)

        api_snap = ai_progress.get_operation(api_op, owner_id="u1")
        self.assertEqual(api_snap["provider_kind"], "api")
        api_keys = [s["key"] for s in api_snap["steps"]]
        self.assertNotIn("llm_load", api_keys)
        self.assertIn("llm_infer", api_keys)
        self.assertIn("llm_response", api_keys)

        local_op = "test-op-local"
        ai_progress.ensure_operation(local_op, owner_id="u1")
        token = ai_progress.set_current_op_id(local_op)
        try:
            local_1 = llm.Candidate("ollama", "http://localhost:11434/v1", "qwen2.5:3b", "ollama", loaded=False)
            local_2 = llm.Candidate("lmstudio", "http://localhost:1234/v1", "llama-3.2", "lm-studio", loaded=True)
            resp = FakeResponse(json.dumps({
                "choices": [{"message": {"content": "{\"ok\": true}"}}],
                "usage": {"prompt_tokens": 90, "completion_tokens": 15, "total_tokens": 105},
            }).encode())
            with patch.object(llm, "_provider_candidates", return_value=[local_1, local_2]), patch.object(
                llm.urllib.request, "urlopen", side_effect=[TimeoutError("timeout"), resp],
            ):
                parsed, used_model, _usage = llm.chat_json_with_messages(
                    [{"role": "user", "content": "hi"}], settings,
                )
            self.assertEqual(parsed, {"ok": True})
            self.assertEqual(used_model, "lmstudio:llama-3.2")
            ai_progress.finish_operation("Done local")
        finally:
            ai_progress.reset_current_op_id(token)

        local_snap = ai_progress.get_operation(local_op, owner_id="u1")
        self.assertEqual(local_snap["provider_kind"], "local")
        local_keys = [s["key"] for s in local_snap["steps"]]
        self.assertIn("llm_load", local_keys)
        self.assertIn("llm_prompt", local_keys)
        self.assertIn("llm_switch_1", local_keys)
        self.assertIn("llm_infer", local_keys)

    def test_operation_routes_and_unit_quiz_removal(self):
        from app.api.routes.classrooms import AIQuizIn
        from app.main import app

        routes = {
            (method, route.path)
            for route in app.routes
            for method in getattr(route, "methods", set())
        }
        self.assertIn(("GET", "/api/ai/operations/{op_id}"), routes)
        self.assertIn(("GET", "/api/ai/operations/{op_id}/stream"), routes)
        self.assertFalse(hasattr(quizzes, "generate_unit_quiz"))
        self.assertTrue(hasattr(quizzes, "generate_topic_quiz"))
        self.assertTrue(hasattr(quizzes, "generate_resource_quiz"))

        with self.assertRaises(ValidationError):
            AIQuizIn()

    def test_frontend_removed_native_confirm_and_bottom_classroom_copilot(self):
        classroom_jsx = (ROOT / "frontend" / "src" / "pages" / "ClassroomPage.jsx").read_text(encoding="utf-8")
        self.assertNotIn("window.confirm", classroom_jsx)
        self.assertNotIn("CopilotPanel", classroom_jsx)
        self.assertNotIn("generateAIUnitQuiz", classroom_jsx)
        self.assertNotIn("saveResourceTopic", classroom_jsx)


class RuntimeModesTests(unittest.TestCase):
    def setUp(self):
        runtime_modes.reset_for_tests()

    def tearDown(self):
        runtime_modes.reset_for_tests()

    def test_runtime_mode_overrides_apply_live_and_reset(self):
        runtime_modes.update_overrides({
            "demo_mode": True,
            "llm_provider": "local",
            "plan_engine": "rules",
            "agent_mode": "deterministic",
            "email_mode": "off",
        })
        cfg = get_settings()
        self.assertTrue(cfg.demo_mode)
        self.assertEqual(cfg.llm_provider, "local")
        self.assertEqual(cfg.plan_engine, "rules")
        self.assertEqual(cfg.agent_mode, "deterministic")
        self.assertEqual(cfg.email_mode, "off")

        info = planner.engine_info(cfg)
        self.assertEqual(info["mode"], planner.ENGINE_RULES)
        self.assertIn("DEMO_MODE=true", info["reason"])

        with self.assertRaises(ValueError):
            runtime_modes.update_overrides({"plan_engine": "invalid-engine"})

        runtime_modes.reset_overrides()
        self.assertEqual(runtime_modes.current_overrides(), {})

    def test_planner_engine_info_reports_configured_model_when_nvidia_active(self):
        cfg = Settings(environment="test", demo_mode=False, plan_engine="auto", nvidia_api_key="test-key", llm_api_key="")
        info = planner.engine_info(cfg)
        self.assertEqual(info["mode"], planner.ENGINE_LLM)
        self.assertTrue(info["configured"])
        self.assertEqual(info["model"], "nvidia:qwen/qwen4-35b-a3b")

    def test_mode_routes_and_native_launcher_demo_parity(self):
        from app.main import app

        routes = {
            (method, route.path)
            for route in app.routes
            for method in getattr(route, "methods", set())
        }
        self.assertIn(("GET", "/api/ai/modes"), routes)
        self.assertIn(("PUT", "/api/ai/modes"), routes)
        self.assertIn(("POST", "/api/ai/modes/reset"), routes)

        dev_ps1 = (ROOT / "scripts" / "dev.ps1").read_text(encoding="utf-8")
        self.assertIn("DemoData", dev_ps1)
        self.assertIn("ResetDemo", dev_ps1)
        self.assertIn("-DemoMode", dev_ps1)
        self.assertIn("AXIOM_LAUNCHER_DEMO_MODE", dev_ps1)
        self.assertIn("scripts.seed_demo_data", dev_ps1)


class CohortAndClassworkFixesTests(unittest.TestCase):
    def test_cohort_generation_is_manual_and_quiz_driven(self):
        imports_src = (ROOT / "backend" / "app" / "services" / "imports.py").read_text(encoding="utf-8")
        classrooms_svc_src = (ROOT / "backend" / "app" / "services" / "classrooms.py").read_text(encoding="utf-8")
        periodic_tests_src = (ROOT / "backend" / "app" / "services" / "periodic_tests.py").read_text(encoding="utf-8")
        quizzes_src = (ROOT / "backend" / "app" / "services" / "quizzes.py").read_text(encoding="utf-8")
        routes_src = (ROOT / "backend" / "app" / "api" / "routes" / "classrooms.py").read_text(encoding="utf-8")

        self.assertNotIn("recompute_imported_records", imports_src)
        self.assertNotIn("recompute_classroom", classrooms_svc_src)
        self.assertNotIn("recompute_classroom", periodic_tests_src)
        self.assertEqual(quizzes_src.count("evaluate_classroom("), 1)
        self.assertIn('evaluate_classroom(db, classroom, method="TEST_AND_MARKS")', routes_src)

    def test_classroom_ui_removed_duplicate_tabs_and_polished_sidebar(self):
        classroom_jsx = (ROOT / "frontend" / "src" / "pages" / "ClassroomPage.jsx").read_text(encoding="utf-8")
        appshell_jsx = (ROOT / "frontend" / "src" / "components" / "AppShell.jsx").read_text(encoding="utf-8")
        brandmark_jsx = (ROOT / "frontend" / "src" / "components" / "BrandMark.jsx").read_text(encoding="utf-8")

        self.assertNotIn('aria-label="Classroom sections"', classroom_jsx)
        self.assertIn("setActiveClassworkTaskId(task.id)", classroom_jsx)
        self.assertIn("overflow-x-hidden", appshell_jsx)
        self.assertIn("BrandMark", appshell_jsx)
        self.assertIn("<svg", brandmark_jsx)

        # Keep every hook above ClassroomPage's early loading/error returns.
        after_early_return = classroom_jsx.split("if (!classroom && !error)", 1)[1]
        for hook_name in ("useState(", "useMemo(", "useEffect(", "useCallback(", "useRef(", "useContext("):
            self.assertNotIn(hook_name, after_early_return)

    def test_study_task_unit_fallback_or_no_published_quiz_can_mark_done(self):
        import uuid
        from types import SimpleNamespace
        from app.models import SyllabusTopic, TaskStatus, TopicKind
        from app.services import study_tasks

        student_id, task_id, plan_id, topic_id, classroom_id = [uuid.uuid4() for _ in range(5)]
        task = SimpleNamespace(
            id=task_id, student_id=student_id, plan_id=plan_id,
            topic_id=topic_id, status=TaskStatus.PENDING, completed_at=None,
            difficulty=None, check_in_note=None, estimated_minutes=40,
        )
        plan = SimpleNamespace(id=plan_id, classroom_id=classroom_id)
        unit_topic = SimpleNamespace(id=topic_id, kind=TopicKind.UNIT)

        class UnitSession:
            def __init__(self, topic):
                self.topic = topic
                self.added = []

            def get(self, model, identity):
                if model is SyllabusTopic and identity == topic_id:
                    return self.topic
                if identity == task_id:
                    return task
                if identity == plan_id:
                    return plan
                return None

            def scalar(self, _query):
                return None

            def add(self, row):
                self.added.append(row)

            def commit(self):
                return None

            def refresh(self, _row):
                return None

        with patch.object(study_tasks, "task_rows", return_value=[{"id": task_id, "status": "DONE"}]):
            updated, _row = study_tasks.check_in(UnitSession(unit_topic), student_id, task_id, "DONE")
        self.assertEqual(updated.status, TaskStatus.DONE)

        task.status = TaskStatus.PENDING
        real_topic = SimpleNamespace(id=topic_id, kind=TopicKind.TOPIC)
        with patch.object(study_tasks, "task_rows", return_value=[{"id": task_id, "status": "DONE"}]):
            updated2, _row2 = study_tasks.check_in(UnitSession(real_topic), student_id, task_id, "DONE")
        self.assertEqual(updated2.status, TaskStatus.DONE)

    def test_dev_ps1_hides_child_windows_and_redirects_stdin(self):
        dev_ps1 = (ROOT / "scripts" / "dev.ps1").read_text(encoding="utf-8")
        self.assertIn("-WindowStyle Hidden -RedirectStandardInput $devStdin", dev_ps1)
        self.assertIn('$env:CI = "true"', dev_ps1)


class GuidedClassworkTests(unittest.TestCase):
    def test_classwork_routes_and_migration_registered(self):
        from app.main import app

        routes = {
            (method, route.path)
            for route in app.routes
            for method in getattr(route, "methods", set())
        }
        self.assertIn(
            ("GET", "/api/classrooms/{classroom_id}/students/{student_id}/tasks/{task_id}/classwork"),
            routes,
        )
        self.assertIn(
            ("POST", "/api/classrooms/{classroom_id}/students/{student_id}/tasks/{task_id}/classwork/generate"),
            routes,
        )
        self.assertIn(
            ("POST", "/api/classrooms/{classroom_id}/students/{student_id}/tasks/{task_id}/classwork/mastery-check"),
            routes,
        )
        mig = (ROOT / "backend" / "alembic" / "versions" / "0005_study_task_classwork.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('down_revision = "0004_ai_quiz_questions"', mig)
        self.assertIn("classwork_payload", mig)

    def test_generate_task_classwork_llm_redacts_student_keys_until_attempt(self):
        import uuid
        from types import SimpleNamespace
        from app.models import Role
        from app.services import classwork

        classroom = SimpleNamespace(id=uuid.uuid4(), subject_id=uuid.uuid4())
        student = SimpleNamespace(id=uuid.uuid4(), role=Role.STUDENT)
        faculty = SimpleNamespace(id=uuid.uuid4(), role=Role.FACULTY)
        task = SimpleNamespace(
            id=uuid.uuid4(),
            student_id=student.id,
            subject_id=classroom.subject_id,
            topic_id=uuid.uuid4(),
            unit_ref="2",
            activity="Review Unit 2: Looping statements",
            classwork_payload={},
        )
        evidence = {
            "subject_code": "23CS28ES103",
            "subject_name": "Programming for Problem Solving",
            "unit_no": 2,
            "unit_title": "Control statements",
            "focus_label": "Looping statements",
            "sources": [{"title": "Unit 2 Notes.pdf", "unit_no": 2, "page": 4, "snippet": "while loops test condition before entry"}],
            "source_text": "while loops check condition before executing the loop body. do-while executes at least once.",
            "syllabus_notes": "Looping constructs in C",
        }
        llm_json = {
            "title": "Micro-Lesson: Looping statements",
            "summary": "Entry-controlled loops (for, while) test the condition before executing the body, while do-while tests afterward.",
            "key_takeaways": ["while checks first", "do-while runs at least once", "for bundles init, check, step"],
            "worked_examples": [{
                "title": "Worked Example 1: Trace a while loop",
                "problem": "Trace i=1; while(i<4) i+=2;",
                "steps": ["Start at i=1", "Check 1<4 -> i becomes 3", "Check 3<4 -> i becomes 5", "Check 5<4 -> exit"],
                "answer": "Final value i=5",
            }],
            "mastery_questions": [
                {
                    "question": "Which loop always executes its body at least once?",
                    "options": ["while", "for", "do-while", "switch"],
                    "correct_option": 2,
                    "explanation": "do-while tests the condition at the bottom of the loop.",
                },
                {
                    "question": "When is a while loop condition checked?",
                    "options": ["After iteration", "Before each iteration", "Only at compile time", "Only on break"],
                    "correct_option": 1,
                    "explanation": "while is entry-controlled.",
                },
                {
                    "question": "Which parts sit in a standard for header?",
                    "options": ["Init, condition, update", "Only return type", "Macro only", "Pointer cast"],
                    "correct_option": 0,
                    "explanation": "A for loop groups initialization, loop condition, and update.",
                },
            ],
        }

        class FakeDb:
            def commit(self):
                return None

            def refresh(self, _obj):
                return None

        cfg = Settings(environment="test", demo_mode=False, llm_provider="nvidia", nvidia_api_key="k")
        with (
            patch.object(classwork, "_retrieve_evidence", return_value=evidence),
            patch.object(classwork, "chat_json_with_messages", return_value=(llm_json, "nvidia:qwen", {})),
        ):
            student_view = classwork.generate_task_classwork(FakeDb(), classroom, task, actor=student, settings=cfg)

        self.assertTrue(student_view["generated"])
        self.assertEqual(len(student_view["lesson"]["worked_examples"]), 1)
        self.assertEqual(len(student_view["mastery_questions"]), 3)
        self.assertNotIn("correct_option", student_view["mastery_questions"][0])
        self.assertNotIn("explanation", student_view["mastery_questions"][0])

        faculty_view = classwork.get_task_classwork(task, is_faculty=True)
        self.assertEqual(faculty_view["mastery_questions"][0]["correct_option"], 2)
        self.assertEqual(faculty.role, Role.FACULTY)

    def test_demo_deterministic_classwork_and_mastery_scoring(self):
        import uuid
        from types import SimpleNamespace
        from app.models import Role
        from app.services import classwork, study_tasks

        classroom = SimpleNamespace(id=uuid.uuid4(), subject_id=uuid.uuid4())
        student = SimpleNamespace(id=uuid.uuid4(), role=Role.STUDENT)
        task = SimpleNamespace(
            id=uuid.uuid4(),
            student_id=student.id,
            subject_id=classroom.subject_id,
            topic_id=None,
            unit_ref="1",
            activity="Review Unit 1: Variables, then solve two questions without notes",
            classwork_payload={},
        )
        evidence = {
            "subject_code": "23CS28ES103",
            "subject_name": "Programming for Problem Solving",
            "unit_no": 1,
            "unit_title": "Fundamentals",
            "focus_label": "Variables",
            "sources": [{"title": "Unit1.pdf", "unit_no": 1, "page": 2, "snippet": "Variables hold typed values in memory."}],
            "source_text": (
                "A variable binds an identifier to a typed storage location in memory. "
                "Local variables must be initialized before reading to avoid indeterminate values. "
                "Constants preserve read-only values across program execution."
            ),
            "syllabus_notes": "Identifiers, variables, data types.",
        }

        class FakeDb:
            def commit(self):
                return None

            def refresh(self, _obj):
                return None

        cfg = Settings(environment="test", demo_mode=True)
        with patch.object(classwork, "_retrieve_evidence", return_value=evidence):
            generated = classwork.generate_task_classwork(FakeDb(), classroom, task, actor=student, settings=cfg)

        self.assertTrue(generated["generated"])
        self.assertEqual(generated["lesson"]["mode"], "demo")
        self.assertGreaterEqual(len(generated["mastery_questions"]), 3)

        answers = [
            {"question_id": q["id"], "selected_option": q["correct_option"]}
            for q in task.classwork_payload["mastery_questions"]
        ]
        fake_task_row = {"id": task.id, "has_classwork": True, "mastery_passed": True, "mastery_percent": 100.0}
        with patch.object(study_tasks, "task_rows", return_value=[fake_task_row]):
            res = classwork.submit_mastery_check(FakeDb(), task, student.id, answers)

        self.assertTrue(res["attempt"]["passed"])
        self.assertEqual(res["attempt"]["percent"], 100.0)
        self.assertIn("explanation", res["classwork"]["mastery_questions"][0])
        self.assertTrue(res["task"]["mastery_passed"])

    def test_classwork_and_check_in_route_handlers_pass_task_id(self):
        import uuid
        from types import SimpleNamespace
        from app.api.routes import classrooms as routes
        from app.models import Role
        from app.services import classwork, study_tasks

        classroom_id, student_id, task_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        classroom = SimpleNamespace(id=classroom_id)
        task = SimpleNamespace(id=task_id, student_id=student_id)
        user = SimpleNamespace(id=student_id, role=Role.STUDENT)

        with (
            patch.object(routes, "_classroom_task", return_value=(classroom, task)) as scoped,
            patch.object(classwork, "get_task_classwork", return_value={"generated": False}),
            patch.object(classwork, "generate_task_classwork", return_value={"generated": True}),
            patch.object(classwork, "submit_mastery_check", return_value={"attempt": {"passed": True}}),
            patch.object(study_tasks, "check_in", return_value=(task, {"id": task_id, "status": "DONE"})),
            patch.object(study_tasks, "classroom_progress", return_value={"total": 1, "done": 1}),
        ):
            r1 = routes.read_classroom_task_classwork(classroom_id, student_id, task_id, user=user, db=None)
            r2 = routes.generate_classroom_task_classwork(classroom_id, student_id, task_id, None, user=user, db=None)
            r3 = routes.submit_classroom_task_mastery(
                classroom_id,
                student_id,
                task_id,
                routes.MasteryCheckIn(answers=[routes.MasteryAnswerIn(question_id="m1", selected_option=0)]),
                user=user,
                db=None,
            )
            r4 = routes.classroom_task_check_in(
                classroom_id,
                student_id,
                task_id,
                routes.ClassroomCheckInIn(status="DONE"),
                user=user,
                db=None,
            )

        self.assertEqual(scoped.call_count, 4)
        for call in scoped.call_args_list:
            self.assertEqual(call.args[4], task_id)
        self.assertEqual(r1["generated"], False)
        self.assertEqual(r2["generated"], True)
        self.assertTrue(r3["attempt"]["passed"])
        self.assertEqual(r4["task"]["status"], "DONE")


if __name__ == "__main__":
    unittest.main()
