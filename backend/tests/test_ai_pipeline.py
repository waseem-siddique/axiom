"""Offline tests for subject-isolated syllabus extraction and AI failover."""
import json
from io import BytesIO
from pathlib import Path
from decimal import Decimal
import uuid
import urllib.error
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.core.config import Settings
from app.agents import runtime
from app.agents.guardrails import off_topic_reply
from app.services import llm, rag, study_tasks

from app.services.quizzes import submit_quiz_attempt
from app.services.revision_guides import _render_pdf
from app.services.syllabus_outline import (
    SyllabusOutlineError, _outline_payload, _subject_pages,
)


ROOT = Path(__file__).resolve().parents[2]


class FakeResponse(BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


class SyllabusPipelineTests(unittest.TestCase):
    def test_subject_section_stops_at_next_course_code(self):
        pages = [
            "front matter",
            "23CS28ES103 : PROGRAMMING FOR PROBLEM SOLVING\nUnit I\nUnit II",
            "Unit III\nUnit IV\nUnit V",
            "23EE28ES104: BASIC ELECTRICAL ENGINEERING\nUnit I",
        ]
        self.assertEqual(_subject_pages(pages, "23CS28ES103", "PROGRAMMING FOR PROBLEM SOLVING"), [1, 2])

    @unittest.skipUnless(
        (ROOT / "1796189780_1793583134_1770099858_CSE(DS).pdf").is_file(),
        "the supplied syllabus reference PDF is not present in this checkout",
    )
    def test_reference_programme_pdf_isolated_to_selected_subject(self):
        from pypdf import PdfReader

        pdf = ROOT / "1796189780_1793583134_1770099858_CSE(DS).pdf"
        pages = [(page.extract_text() or "") for page in PdfReader(str(pdf)).pages]
        selected = _subject_pages(pages, "23CS28ES103", "PROGRAMMING FOR PROBLEM SOLVING")
        self.assertEqual([page + 1 for page in selected], [8, 9])

    def test_outline_requires_five_named_units_with_topics(self):
        invalid = {"units": [{"title": "Unit 1", "topics": ["Topic"]}]}
        with self.assertRaises(SyllabusOutlineError):
            _outline_payload(invalid)

        units = [{"title": f"Unit {number}", "topics": [f"Topic {number}"]}
                 for number in range(1, 6)]
        self.assertEqual(len(_outline_payload({"units": units})["units"]), 5)


class ProviderFallbackTests(unittest.TestCase):
    def test_cloud_model_catalog_resolves_case_insensitive_id_to_endpoint_casing(self):
        response = FakeResponse(json.dumps({
            "data": [{"id": "qwen/qwen4-35b-a3b"}],
        }).encode())
        with patch.object(llm.urllib.request, "urlopen", return_value=response):
            model = llm._cloud_model_id(
                "https://integrate.api.nvidia.com/v1",
                "qwen/Qwen4-35B-A3B", "test-key", 1,
            )
        self.assertEqual(model, "qwen/qwen4-35b-a3b")

    def test_nvidia_embedding_uses_passage_or_query_mode(self):
        settings = Settings(
            environment="test", nvidia_api_key="test-key",
            embedding_provider="nvidia", llm_timeout_seconds=1,
            llm_api_key="", embedding_base_url="",
        )
        response = FakeResponse(json.dumps({"data": [{"index": 0, "embedding": [1.0, 0.0, 0.0]}]}).encode())
        with patch.object(llm, "local_models", return_value=[]), patch.object(
            rag.urllib.request, "urlopen", return_value=response,
        ) as request:
            vectors, provider, _reason = rag.embed_texts(["topic text"], settings=settings, input_type="query")
        payload = json.loads(request.call_args.args[0].data)
        self.assertEqual(provider, "nvidia")
        self.assertEqual(payload["input_type"], "query")
        self.assertEqual(len(vectors[0]), 3)

    def test_embedding_automatically_falls_back_to_discovered_local_model(self):
        settings = Settings(
            environment="test", nvidia_api_key="test-key",
            embedding_provider="nvidia", llm_timeout_seconds=1,
            llm_api_key="", embedding_base_url="",
        )
        response = FakeResponse(json.dumps({"data": [{"index": 0, "embedding": [0.0, 1.0, 0.0]}]}).encode())
        def models(_settings, provider, *, kind="llm"):
            return ["loaded-embed-model"] if provider == "ollama" and kind == "embedding" else []
        with patch.object(llm, "local_models", side_effect=models), patch.object(
            rag.urllib.request, "urlopen",
            side_effect=[urllib.error.URLError("NIM unavailable"), response],
        ):
            vectors, provider, _reason = rag.embed_texts(["topic text"], settings=settings)
        self.assertEqual(provider, "ollama")
        self.assertEqual(len(vectors[0]), 3)

    def test_chat_falls_back_after_a_live_checked_provider_fails(self):
        settings = Settings(environment="test", nvidia_api_key="test-key", llm_timeout_seconds=1,
                            nvidia_fallback_models="")
        success = FakeResponse(json.dumps({"choices": [{"message": {"content": "{\"ok\": true}"}}]}).encode())
        def live_models(provider, base_url, api_key, timeout, *, kind="llm"):
            return ["loaded-local-chat"] if provider == "ollama" else []
        def healthy(base_url, model, api_key, timeout):
            return model if base_url.startswith(settings.nvidia_base_url) else None
        with patch.object(llm, "_local_models", side_effect=live_models), patch.object(
            llm, "_cloud_model_id", side_effect=healthy,
        ), patch.object(
            llm.urllib.request, "urlopen",
            side_effect=[urllib.error.URLError("NIM failed after preflight"), success],
        ) as request:
            parsed, model, _usage = llm.chat_json_with_messages(
                [{"role": "user", "content": "make a sample object"}], settings,
            )
        self.assertEqual(parsed, {"ok": True})
        self.assertEqual(model, "ollama:loaded-local-chat")
        self.assertEqual(request.call_count, 2)


class TopicEvidenceTests(unittest.TestCase):
    def test_recorded_agent_step_stores_only_its_safe_action_label(self):
        class Session:
            def __init__(self):
                self.info = {}
                self.row = None

            def add(self, row):
                self.row = row

            def flush(self):
                pass

        db = Session()
        runtime._record_step(
            db, uuid.uuid4(), 1, "TOOL_CALL", "private model reasoning",
            tool_name="search_syllabus",
        )
        self.assertEqual(db.row.thought, "Searching the registered syllabus and notes")

    def test_agent_trace_exposes_action_labels_not_private_model_thought(self):
        actor_id = uuid.uuid4()
        step = SimpleNamespace(
            id=uuid.uuid4(), step_no=1, phase="TOOL_CALL", tool_name="search_syllabus",
            thought="private chain of thought", tool_args={}, tool_result={}, error=None,
            tokens_used=12, latency_ms=8, created_at=None,
        )
        run = SimpleNamespace(
            id=uuid.uuid4(), specialist="coach", goal="Explain this topic", actor_id=actor_id,
            actor_role="STUDENT", classroom_id=None, student_id=actor_id,
            configured_mode="auto", effective_mode="llm", model_name="test-model",
            fallback_reason=None, status="COMPLETED", final_answer="Grounded answer",
            citations=[], steps_count=1, tool_calls_count=1, prompt_tokens=10,
            completion_tokens=5, total_tokens=15, estimated_cost_usd=Decimal("0"),
            latency_ms=20, replay_of_run_id=None, created_at=None, completed_at=None,
            structured_output={},
        )

        class Rows:
            def __init__(self, rows):
                self.rows = rows

            def all(self):
                return self.rows

        class Session:
            calls = 0

            def get(self, _model, _identity):
                return None

            def scalars(self, _query):
                self.calls += 1
                return Rows([step] if self.calls == 1 else [])

        detail = runtime.run_detail(Session(), run)
        self.assertNotIn("thought", detail["steps"][0])
        self.assertEqual(detail["steps"][0]["activity"], "Searching the registered syllabus and notes")

    def test_topic_study_sheet_renders_a_downloadable_pdf(self):
        chunk = SimpleNamespace(page=12)
        document = SimpleNamespace(title="Course notes")
        content = _render_pdf(
            subject_code="23CS28ES103", subject_name="Programming",
            unit_no=1, unit_title="Fundamentals", topic_title="Variables",
            explanation="A variable stores a value that a program can use.",
            key_points=["A variable has a name and a value."],
            study_order=["Review data types, then practice declarations."],
            practice=["How would you store a student's age?"],
            sources=[(chunk, document)], resources=[], model="test:local",
        )
        self.assertTrue(content.startswith(b"%PDF-"))
        self.assertGreater(len(content), 1200)

    def test_syllabus_topics_are_indexed_with_exact_topic_scope(self):
        subject_id = uuid.uuid4()
        topic_id = uuid.uuid4()
        subject = type("SubjectRow", (), {
            "id": subject_id, "subject_code": "23CS28ES103",
            "subject_name": "Programming for Problem Solving", "semester": 1,
        })()
        unit = type("TopicRow", (), {
            "kind": type("Kind", (), {"value": "UNIT"})(), "unit_no": 2,
            "topic_title": "Control statements", "content": "Unit summary",
        })()
        topic = type("TopicRow", (), {
            "kind": type("Kind", (), {"value": "TOPIC"})(), "unit_no": 2,
            "topic_title": "Looping statements", "content": "For, while, and do-while loops.",
            "id": topic_id,
        })()

        class Result:
            def all(self):
                return [(unit, subject), (topic, subject)]

        class Session:
            def execute(self, _query):
                return Result()

        indexed = []
        def capture(_db, **kwargs):
            indexed.append(kwargs)
            return True, 1
        with patch.object(rag, "_upsert_document", side_effect=capture):
            processed, skipped, chunks = rag.ingest_syllabus(Session(), subject_id=subject_id)
        self.assertEqual((processed, skipped, chunks), (2, 0, 2))
        unit_doc, topic_doc = indexed
        self.assertIsNone(unit_doc.get("topic_id"))
        self.assertEqual(topic_doc["topic_id"], topic_id)
        self.assertIn(f"topic:{topic_id}", topic_doc["source_ref"])

    def test_topic_quiz_scoring_records_answered_topic_evidence(self):
        test_id = uuid.uuid4()
        student_id = uuid.uuid4()
        topic_id = uuid.uuid4()
        result_row = type("ResultRow", (), {"marks": None, "answers": [], "recorded_by": uuid.uuid4()})()
        quiz = type("Quiz", (), {
            "id": test_id, "max_marks": Decimal("5"),
            "questions": [
                {"id": "q1", "topic_id": str(topic_id), "options": ["a", "b", "c", "d"], "correct_option": 2, "explanation": "evidence"},
                {"id": "q2", "topic_id": str(topic_id), "options": ["a", "b", "c", "d"], "correct_option": 0, "explanation": "evidence"},
            ],
        })()

        class Session:
            def scalar(self, _query):
                return result_row

            def commit(self):
                pass

        response = submit_quiz_attempt(Session(), quiz, student_id, [
            {"question_id": "q1", "selected_option": 2},
            {"question_id": "q2", "selected_option": 1},
        ])
        self.assertEqual(response["percent"], 50.0)
        self.assertEqual(result_row.answers[0]["topic_id"], str(topic_id))

    def test_topic_study_task_cannot_be_marked_done_before_quiz_attempt(self):
        student_id, task_id, plan_id, topic_id, classroom_id = [uuid.uuid4() for _ in range(5)]
        task = type("StudyTaskRow", (), {
            "id": task_id, "student_id": student_id, "plan_id": plan_id,
            "topic_id": topic_id, "status": type("Status", (), {"value": "PENDING"})(),
        })()
        plan = type("InterventionPlanRow", (), {"id": plan_id, "classroom_id": classroom_id})()

        class Session:
            def get(self, model, identity):
                if identity == task_id:
                    return task
                if identity == plan_id:
                    return plan
                return None

            def scalar(self, _query):
                return None

        with self.assertRaisesRegex(ValueError, "Complete the AI quiz"):
            study_tasks.check_in(Session(), student_id, task_id, "DONE")


class GuardrailTests(unittest.TestCase):
    def test_greeting_gets_mentoring_redirect(self):
        reply = off_topic_reply("hello")
        self.assertIsNotNone(reply)
        self.assertIn("Ask AXIOM", reply)

    def test_off_topic_question_gets_polite_redirect(self):
        reply = off_topic_reply("What is the weather in Delhi tomorrow?")
        self.assertIsNotNone(reply)
        self.assertIn("###", reply)

    def test_academic_question_is_not_intercepted(self):
        self.assertIsNone(off_topic_reply("Explain Unit 1 concepts with an example"))
        self.assertIsNone(off_topic_reply("How can I improve my marks in Scripting Languages?", role="FACULTY"))


if __name__ == "__main__":
    unittest.main()
