"""Offline regression tests for AI progress rewind, material mapping, and notes-only generation."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from app.core.config import Settings
from app.models import ClassroomResourceKind, TopicKind
from app.services import ai_progress, classwork, material_mapper, quizzes, rag, revision_guides, syllabus_outline


ROOT = Path(__file__).resolve().parents[2]


class ProgressRewindTests(unittest.TestCase):
    def test_ai_progress_rewind_resets_downstream_steps_to_pending(self):
        op_id = f"test-rewind-{uuid.uuid4().hex}"
        ai_progress.ensure_operation(op_id, owner_id="u-1")
        token = ai_progress.set_current_op_id(op_id)
        try:
            ai_progress.emit_step("extract", "Extracting text", status="done", detail="Section 1")
            ai_progress.emit_step("chunk", "Splitting into chunks", status="done", detail="12 chunks")
            ai_progress.emit_step("llm_switch_local", "Using local model", status="done", detail="ok")
            ai_progress.emit_step("embed", "Creating embeddings", status="done", detail="Section 1 done")

            # Starting Section 2 rewinds "extract" back to running: downstream chunk/embed must reset.
            ai_progress.emit_step("extract", "Extracting text", status="running", detail="Section 2")
            snap = ai_progress.get_operation(op_id, owner_id="u-1")
            self.assertIsNotNone(snap)
            by_key = {step["key"]: step for step in snap["steps"]}
            self.assertEqual(by_key["extract"]["status"], "running")
            self.assertEqual(by_key["extract"]["detail"], "Section 2")
            self.assertEqual(by_key["chunk"]["status"], "pending")
            self.assertEqual(by_key["chunk"]["detail"], "")
            self.assertEqual(by_key["embed"]["status"], "pending")
            self.assertEqual(by_key["embed"]["detail"], "")
            # Provider switch milestones remain completed across rewinds.
            self.assertEqual(by_key["llm_switch_local"]["status"], "done")
        finally:
            ai_progress.reset_current_op_id(token)


class _FakeScalars:
    def __init__(self, rows):
        self._rows = list(rows)

    def all(self):
        return list(self._rows)


class _FakeExecResult:
    def __init__(self, rows):
        self._rows = list(rows)

    def all(self):
        return list(self._rows)


class MaterialMapperTests(unittest.TestCase):
    def _sample_syllabus(self, subject_id: uuid.UUID):
        u1 = SimpleNamespace(
            id=uuid.uuid4(),
            subject_id=subject_id,
            unit_no=1,
            position=0,
            kind=TopicKind.UNIT,
            topic_title="Introduction to Pointers and Recursion",
            content="",
        )
        t1 = SimpleNamespace(
            id=uuid.uuid4(),
            subject_id=subject_id,
            unit_no=1,
            position=1,
            kind=TopicKind.TOPIC,
            topic_title="Pointer arithmetic and arrays",
            content="",
        )
        t2 = SimpleNamespace(
            id=uuid.uuid4(),
            subject_id=subject_id,
            unit_no=1,
            position=2,
            kind=TopicKind.TOPIC,
            topic_title="Recursive functions and call stack",
            content="",
        )
        u2 = SimpleNamespace(
            id=uuid.uuid4(),
            subject_id=subject_id,
            unit_no=2,
            position=0,
            kind=TopicKind.UNIT,
            topic_title="Searching and Sorting Algorithms",
            content="",
        )
        t3 = SimpleNamespace(
            id=uuid.uuid4(),
            subject_id=subject_id,
            unit_no=2,
            position=1,
            kind=TopicKind.TOPIC,
            topic_title="Binary search complexity",
            content="",
        )
        t4 = SimpleNamespace(
            id=uuid.uuid4(),
            subject_id=subject_id,
            unit_no=2,
            position=2,
            kind=TopicKind.TOPIC,
            topic_title="Merge sort and quicksort partitioning",
            content="",
        )
        return [u1, t1, t2, u2, t3, t4]

    def test_material_mapper_identifies_specific_topic_and_unit_wide_notes(self):
        subject_id = uuid.uuid4()
        classroom = SimpleNamespace(id=uuid.uuid4(), subject_id=subject_id)
        subject = SimpleNamespace(
            id=subject_id,
            subject_code="23CS28ES103",
            subject_name="Programming for Problem Solving",
        )
        rows = self._sample_syllabus(subject_id)
        t_binary = rows[4]

        class FakeSession:
            def get(self, model, identity):
                return subject if identity == subject_id else None

            def scalars(self, _stmt):
                return _FakeScalars(rows)

        cfg = Settings(environment="test", demo_mode=True, llm_api_key="")
        db = FakeSession()

        topic_mapping = material_mapper.map_material_to_syllabus(
            db,
            classroom,
            title="Binary Search Lecture Notes",
            filename="binary_search_notes.pdf",
            pdf_title="Binary search complexity and divide-and-conquer",
            text=(
                "Unit 2 Lecture: Binary search complexity analysis.\n"
                "Binary search operates on sorted arrays by halving the search interval in O(log n)."
            ),
            settings=cfg,
        )
        self.assertEqual(topic_mapping["matched_unit_no"], 2)
        self.assertEqual(topic_mapping["scope"], "TOPICS")
        self.assertEqual(topic_mapping["covered_topic_ids"], [str(t_binary.id)])

        unit_mapping = material_mapper.map_material_to_syllabus(
            db,
            classroom,
            title="Unit 1 Complete Notes",
            filename="Unit_1_Complete_Notes.pdf",
            pdf_title="Unit 1 Introduction to Pointers and Recursion",
            text=(
                "Unit I Complete Study Material.\n"
                "Covers pointer arithmetic and arrays alongside recursive functions and call stack."
            ),
            settings=cfg,
        )
        self.assertEqual(unit_mapping["matched_unit_no"], 1)
        self.assertEqual(unit_mapping["scope"], "UNIT")
        self.assertEqual(len(unit_mapping["covered_topic_ids"]), 2)

        manual_mapping = material_mapper.map_material_to_syllabus(
            db,
            classroom,
            title="Supplemental Problem Sheet",
            explicit_unit_ref="2",
            settings=cfg,
        )
        self.assertEqual(manual_mapping["mapping_status"], "MANUAL")
        self.assertEqual(manual_mapping["scope"], "UNIT")
        self.assertEqual(manual_mapping["matched_unit_no"], 2)


class StudyMaterialGatingTests(unittest.TestCase):
    def test_syllabus_document_excluded_from_study_material_helpers(self):
        syl_doc = SimpleNamespace(source_kind="SYLLABUS", meta={"kind": "SYLLABUS"})
        legacy_syl_doc = SimpleNamespace(source_kind="RESOURCE", meta={"kind": "SYLLABUS"})
        note_doc = SimpleNamespace(source_kind="RESOURCE", meta={"kind": "NOTE"})

        self.assertFalse(rag._is_study_material_document(syl_doc))
        self.assertFalse(rag._is_study_material_document(legacy_syl_doc))
        self.assertTrue(rag._is_study_material_document(note_doc))

    def test_topic_material_availability_tracks_notes_and_ignores_syllabus(self):
        subject_id = uuid.uuid4()
        classroom_id = uuid.uuid4()
        u1 = SimpleNamespace(
            id=uuid.uuid4(),
            unit_no=1,
            kind=SimpleNamespace(value="UNIT"),
            topic_title="Unit 1",
        )
        t1 = SimpleNamespace(
            id=uuid.uuid4(),
            unit_no=1,
            kind=SimpleNamespace(value="TOPIC"),
            topic_title="Stacks",
        )
        t2 = SimpleNamespace(
            id=uuid.uuid4(),
            unit_no=1,
            kind=SimpleNamespace(value="TOPIC"),
            topic_title="Queues",
        )
        doc_stacks = SimpleNamespace(
            id=uuid.uuid4(),
            title="Stacks Handout",
            source_kind="RESOURCE",
            unit_no=1,
            chunk_count=3,
            meta={"kind": "NOTE", "coverage_scope": "TOPICS", "covered_topic_ids": [str(t1.id)]},
        )
        doc_syllabus = SimpleNamespace(
            id=uuid.uuid4(),
            title="Official Syllabus",
            source_kind="RESOURCE",
            unit_no=1,
            chunk_count=5,
            meta={"kind": "SYLLABUS", "coverage_scope": "UNIT", "covered_topic_ids": [str(t2.id)]},
        )

        class FakeSession:
            def scalars(self, _stmt):
                return _FakeScalars([doc_stacks, doc_syllabus])

            def execute(self, _stmt):
                return _FakeExecResult([(doc_stacks.id, t1.id, 1)])

        availability = rag.topic_material_availability(
            FakeSession(),
            classroom_id=classroom_id,
            subject_id=subject_id,
            topics=[u1, t1, t2],
        )
        self.assertTrue(availability[str(t1.id)]["has_notes"])
        self.assertEqual(availability[str(t1.id)]["note_count"], 1)
        self.assertEqual(availability[str(t1.id)]["note_titles"], ["Stacks Handout"])
        self.assertFalse(availability[str(t2.id)]["has_notes"])
        self.assertEqual(availability[str(u1.id)]["noted_topics_count"], 1)
        self.assertEqual(availability[str(u1.id)]["total_topics_count"], 2)

    def test_generate_topic_quiz_rejects_when_no_study_notes_exist(self):
        subject_id = uuid.uuid4()
        classroom = SimpleNamespace(id=uuid.uuid4(), subject_id=subject_id)
        subject = SimpleNamespace(
            id=subject_id,
            subject_code="CS201",
            subject_name="Data Structures",
        )
        topic = SimpleNamespace(
            id=uuid.uuid4(),
            subject_id=subject_id,
            subject=subject,
            unit_no=1,
            topic_title="Hash Tables",
            content="Syllabus outline text that must NOT be used for quizzes.",
        )

        class FakeSession:
            def scalar(self, _stmt):
                return topic

        with patch.object(rag, "retrieve_topic_study_chunks", return_value=[]):
            with self.assertRaisesRegex(quizzes.QuizError, "Upload and index study notes"):
                quizzes.generate_topic_quiz(
                    FakeSession(),
                    classroom,
                    faculty_id=uuid.uuid4(),
                    topic_id=topic.id,
                    settings=Settings(environment="test", demo_mode=True, llm_api_key=""),
                )

    def test_generate_resource_quiz_rejects_syllabus_pdf(self):
        classroom = SimpleNamespace(id=uuid.uuid4(), subject_id=uuid.uuid4())
        syllabus_res = SimpleNamespace(
            id=uuid.uuid4(),
            classroom_id=classroom.id,
            kind=SimpleNamespace(value="SYLLABUS"),
            title="Registered Syllabus",
        )

        class FakeSession:
            def scalar(self, _stmt):
                return syllabus_res

        with self.assertRaisesRegex(quizzes.QuizError, "syllabus PDF only defines course structure"):
            quizzes.generate_resource_quiz(
                FakeSession(),
                classroom,
                faculty_id=uuid.uuid4(),
                resource_id=syllabus_res.id,
                settings=Settings(environment="test", demo_mode=True, llm_api_key=""),
            )

    def test_revision_guide_rejects_syllabus_only_without_notes(self):
        subject_id = uuid.uuid4()
        classroom = SimpleNamespace(id=uuid.uuid4(), subject_id=subject_id)
        topic = SimpleNamespace(
            id=uuid.uuid4(),
            subject_id=subject_id,
            unit_no=1,
            topic_title="Trees",
            content="Syllabus topic outline only.",
        )
        subject = SimpleNamespace(id=subject_id, subject_code="CS201", subject_name="Data Structures")

        class FakeSession:
            def scalar(self, _stmt):
                return topic

            def get(self, _model, identity):
                return subject if identity == subject_id else None

        with patch.object(rag, "retrieve_topic_study_chunks", return_value=[]):
            with self.assertRaisesRegex(revision_guides.RevisionGuideError, "Upload and index study notes"):
                revision_guides.create_topic_study_sheet(
                    FakeSession(),
                    classroom,
                    topic.id,
                    settings=Settings(environment="test", demo_mode=True, llm_api_key=""),
                )

    def test_classwork_evidence_uses_uploaded_notes_only_and_rejects_missing_notes(self):
        subject_id = uuid.uuid4()
        classroom = SimpleNamespace(id=uuid.uuid4(), subject_id=subject_id)
        topic = SimpleNamespace(
            id=uuid.uuid4(),
            subject_id=subject_id,
            unit_no=1,
            kind=TopicKind.TOPIC,
            topic_title="Dynamic Programming",
            content="Syllabus outline text should never enter evidence.",
        )
        subject = SimpleNamespace(id=subject_id, subject_code="CS301", subject_name="Algorithms")
        task = SimpleNamespace(
            id=uuid.uuid4(),
            task_kind=SimpleNamespace(value="TOPIC"),
            topic_id=topic.id,
            unit_no=1,
            unit_ref="1",
            title="Practice Dynamic Programming",
            activity="Complete DP exercises",
            description="Complete DP exercises",
            classwork_payload=None,
        )

        class MissingNotesSession:
            def get(self, _model, identity):
                if identity == topic.id:
                    return topic
                if identity == subject_id:
                    return subject
                return None

            def scalar(self, _stmt):
                return None

        with patch.object(rag, "retrieve_topic_study_chunks", return_value=[]):
            with self.assertRaisesRegex(classwork.ClassworkError, "No uploaded study notes found"):
                classwork.generate_task_classwork(
                    MissingNotesSession(),
                    classroom,
                    task,
                    settings=Settings(environment="test", demo_mode=True, llm_api_key=""),
                )

        chunk = SimpleNamespace(
            text=(
                "Dynamic programming solves overlapping subproblems using memoization or tabulation "
                "to avoid exponential recomputation in Fibonacci and knapsack problems."
            ),
            heading="Unit 1 · Dynamic Programming Notes",
            page=4,
            unit_no=1,
            topic_id=topic.id,
        )
        doc = SimpleNamespace(
            id=uuid.uuid4(),
            title="Unit 1 Lecture Notes",
            source_kind="RESOURCE",
            unit_no=1,
        )
        with patch.object(rag, "retrieve_topic_study_chunks", return_value=[(chunk, doc)]):
            evidence = classwork._retrieve_evidence(
                MissingNotesSession(),
                classroom,
                task,
                actor=None,
                settings=Settings(environment="test", demo_mode=True, llm_api_key=""),
            )
        self.assertEqual(evidence["syllabus_notes"], "")
        self.assertEqual(evidence["sources"][0]["title"], "Unit 1 Lecture Notes")
        self.assertIn("overlapping subproblems", evidence["source_text"])


class PdfIsolationAndExtractionTests(unittest.TestCase):
    @unittest.skipUnless(
        (ROOT / "1796189780_1793583134_1770099858_CSE(DS).pdf").is_file(),
        "the CSE(DS) syllabus reference PDF is not present in this checkout",
    )
    def test_scripting_languages_syllabus_slices_to_relevant_page_only(self):
        from pypdf import PdfReader

        pdf_path = ROOT / "1796189780_1793583134_1770099858_CSE(DS).pdf"
        raw = pdf_path.read_bytes()
        sliced, selected_idxs, _pages, orig_count = syllabus_outline.extract_subject_pdf_slice(
            raw,
            subject_code="23DS28PE633",
            subject_name="SCRIPTING LANGUAGES",
        )
        self.assertEqual(orig_count, 179)
        self.assertEqual(selected_idxs, [124])  # 1-based Page 125 only (trailing textbook page trimmed)
        sliced_reader = PdfReader(BytesIO(sliced), strict=False)
        self.assertEqual(len(sliced_reader.pages), 1)
        page_txt = sliced_reader.pages[0].extract_text() or ""
        self.assertIn("SCRIPTING LANGUAGES", page_txt.upper())
        self.assertIn("RUBYGEMS", page_txt.upper())
        self.assertIn("UNIT – V", page_txt)

        # Selectable 5-unit R23 syllabus text extracts structure deterministically with 0 LLM calls
        # and no AI-generated topic descriptions/summaries even when an API key is configured.
        with patch.object(syllabus_outline, "chat_json_with_messages") as llm_mock:
            outline = syllabus_outline.extract_outline(
                raw_bytes=sliced,
                subject_code="23DS28PE633",
                subject_name="SCRIPTING LANGUAGES",
                settings=Settings(environment="test", demo_mode=False, llm_api_key="dummy"),
                original_page_count=orig_count,
                isolated_pages_1based=[125],
            )
            det_only = syllabus_outline.extract_outline_deterministic(
                _pages, selected_idxs, original_page_count=orig_count,
            )
        llm_mock.assert_not_called()
        self.assertEqual(outline["model"], "r23-unit-parser")
        self.assertEqual(len(outline["units"]), 5)
        self.assertEqual(outline["source_pages"], [125])
        self.assertIn("Ruby", str(outline["units"][0]))
        for u in outline["units"]:
            self.assertEqual(u["summary"], "")
            for t in u["topics"]:
                self.assertEqual(t["summary"], "")
        self.assertIsNotNone(det_only)
        self.assertEqual(len(det_only["units"]), 5)

    @unittest.skipUnless(
        (ROOT / "SL Notes(1stUnit).pdf").is_file(),
        "the SL Notes(1stUnit).pdf fixture is not present in this checkout",
    )
    def test_sl_notes_extraction_repairs_letter_spacing_and_maps_deterministically_to_unit_1(self):
        notes_path = ROOT / "SL Notes(1stUnit).pdf"
        extracted = rag._extract_pdf_pages(notes_path.read_bytes())
        self.assertIn("UNIT - 1", extracted)
        self.assertIn("Package Management with RUBYGEMS", extracted)
        self.assertNotIn("Pack a g e", extracted)

        subject_id = uuid.uuid4()
        classroom = SimpleNamespace(id=uuid.uuid4(), subject_id=subject_id)
        subject = SimpleNamespace(
            id=subject_id,
            subject_code="23DS28PE633",
            subject_name="SCRIPTING LANGUAGES",
        )
        rows = [
            SimpleNamespace(id=uuid.uuid4(), subject_id=subject_id, unit_no=1, position=0, kind=TopicKind.UNIT, topic_title="Introduction, Ruby and Web, RubyTk", content=""),
            SimpleNamespace(id=uuid.uuid4(), subject_id=subject_id, unit_no=1, position=1, kind=TopicKind.TOPIC, topic_title="Introduction: Ruby, Rails, The structure and Execution of Ruby Programs, Package Management with RUBYGEMS", content=""),
            SimpleNamespace(id=uuid.uuid4(), subject_id=subject_id, unit_no=1, position=2, kind=TopicKind.TOPIC, topic_title="Ruby and Web: Writing CGI scripts, cookies, Choice of Webservers, SOAP and web services", content=""),
            SimpleNamespace(id=uuid.uuid4(), subject_id=subject_id, unit_no=1, position=3, kind=TopicKind.TOPIC, topic_title="RubyTk: Simple Tk Application, widgets, Binding events, Canvas, scrolling", content=""),
            SimpleNamespace(id=uuid.uuid4(), subject_id=subject_id, unit_no=3, position=0, kind=TopicKind.UNIT, topic_title="Introduction to PERL and Scripting", content=""),
            SimpleNamespace(id=uuid.uuid4(), subject_id=subject_id, unit_no=3, position=1, kind=TopicKind.TOPIC, topic_title="PERL: Names and Values, Variables, Scalar Expressions, Control Structures, arrays, list, hashes", content=""),
        ]

        class FakeSession:
            def get(self, _model, identity):
                return subject if identity == subject_id else None

            def scalars(self, _stmt):
                return _FakeScalars(rows)

        # Ensure live LLM is NOT needed/called even when api keys exist!
        with patch.object(material_mapper, "chat_json_with_messages") as llm_call:
            mapping = material_mapper.map_material_to_syllabus(
                FakeSession(),
                classroom,
                title="SL Notes Unit 1",
                filename="SL Notes(1stUnit).pdf",
                text=extracted,
                settings=Settings(environment="test", demo_mode=False, llm_api_key="dummy"),
            )
        llm_call.assert_not_called()
        self.assertEqual(mapping["matched_unit_no"], 1)
        self.assertEqual(mapping["scope"], "UNIT")
        self.assertEqual(len(mapping["covered_topic_ids"]), 3)

    def test_syllabus_resource_skipped_and_purged_from_raw_rag_indexing(self):
        rid = uuid.uuid4()
        resource = SimpleNamespace(id=rid, kind=ClassroomResourceKind.SYLLABUS, unit_ref=None)
        classroom = SimpleNamespace(id=uuid.uuid4(), section="A", semester=6)
        subject = SimpleNamespace(id=uuid.uuid4(), subject_code="23DS28PE633", subject_name="SCRIPTING LANGUAGES")

        class FakeResult:
            def first(self):
                return (resource, classroom, subject)

        class FakeSession:
            def execute(self, _stmt):
                return FakeResult()

        with patch.object(rag, "delete_document_by_ref") as del_mock, patch.object(rag, "_upsert_document") as up_mock:
            changed, chunks = rag.ingest_classroom_resource(
                FakeSession(),
                rid,
                settings=Settings(environment="test", demo_mode=True, llm_api_key=""),
            )
        self.assertEqual((changed, chunks), (False, 0))
        del_mock.assert_called_once()
        up_mock.assert_not_called()


class UiSourceRegressionTests(unittest.TestCase):
    def test_frontend_processing_window_and_option_b_gating_present(self):
        floating = (ROOT / "frontend/src/components/FloatingAskAxiom.jsx").read_text(encoding="utf-8")
        ctx = (ROOT / "frontend/src/context/AxiomContext.jsx").read_text(encoding="utf-8")
        css = (ROOT / "frontend/src/index.css").read_text(encoding="utf-8")
        classroom_page = (ROOT / "frontend/src/pages/ClassroomPage.jsx").read_text(encoding="utf-8")
        drawer = (ROOT / "frontend/src/components/classroom/SyllabusDrawer.jsx").read_text(encoding="utf-8")

        self.assertIn("axiom-step-spinner-svg", floating)
        self.assertIn("axiom-tick-pop", floating)
        self.assertIn("rounded-br-[0.35rem]", floating)
        self.assertIn("MIN_STEP_MS = 1000", ctx)
        self.assertIn("axiom-think-pulse", css)
        self.assertIn("quizReadyTopics", classroom_page)
        self.assertIn("topic.has_notes", classroom_page)
        self.assertIn("No notes", classroom_page)
        self.assertIn("autoLoadedSyllabusRef", classroom_page)
        self.assertIn("has_notes", drawer)

    def test_register_syllabus_skips_rag_and_search_excludes_syllabus_chunks(self):
        from app.api.routes import classrooms as classrooms_route
        from app.models import Subject, User
        SyllabusRegisterIn = classrooms_route.SyllabusRegisterIn

        faculty_id = uuid.uuid4()
        classroom_id = uuid.uuid4()
        subject_id = uuid.uuid4()
        resource_id = uuid.uuid4()

        subject = SimpleNamespace(
            id=subject_id,
            subject_code="23DS28PE633",
            subject_name="SCRIPTING LANGUAGES",
        )
        classroom = SimpleNamespace(id=classroom_id, subject_id=subject_id)
        resource = SimpleNamespace(id=resource_id, classroom_id=classroom_id)
        added = []

        class FakeDb:
            def get(self, model, key):
                if model is Subject and key == subject_id:
                    return subject
                return None

            def scalar(self, _stmt):
                return resource

            def scalars(self, _stmt):
                return _FakeScalars([])

            def add(self, obj):
                added.append(obj)

            def flush(self):
                pass

            def commit(self):
                pass

        body = SyllabusRegisterIn(
            resource_id=resource_id,
            subject_code="23DS28PE633",
            subject_name="SCRIPTING LANGUAGES",
            replace_existing=False,
            units=[
                {
                    "unit_no": i,
                    "title": f"Unit {i}",
                    "summary": f"Generated summary {i}",
                    "topics": [{"title": f"Topic {i}.1", "summary": f"Topic filler {i}"}],
                }
                for i in range(1, 6)
            ],
        )
        user = SimpleNamespace(id=faculty_id, role=SimpleNamespace(value="FACULTY"))
        with (
            patch.object(classrooms_route, "_scope", return_value=classroom),
            patch.object(rag, "ingest_syllabus") as ingest_syl_mock,
        ):
            res = classrooms_route.register_syllabus(classroom_id, body, user=user, db=FakeDb())

        ingest_syl_mock.assert_not_called()
        self.assertEqual(res["rag_chunks"], 0)
        self.assertEqual(res["units"], 5)
        self.assertEqual(res["topics"], 5)
        self.assertTrue(all(row.content == "" for row in added))

        # Verify rag.ingest_all also skips syllabus topic indexing & search_syllabus excludes SYLLABUS chunks
        captured_stmts = []

        class SearchDb:
            def scalar(self, _stmt):
                return 1

            def execute(self, stmt):
                captured_stmts.append(str(stmt))
                return SimpleNamespace(all=lambda: [])

        with (
            patch.object(rag, "ingest_knowledge_files", return_value=(0, 0, 0)),
            patch.object(rag, "ingest_notes", return_value=(0, 0, 0)),
            patch.object(rag, "ingest_resources", return_value=(0, 0, 0)),
            patch.object(rag, "ingest_syllabus") as ingest_all_syl_mock,
        ):
            class CommitDb:
                def commit(self):
                    pass

                def scalar(self, _stmt):
                    return 0

            rag.ingest_all(CommitDb(), settings=Settings(environment="test", demo_mode=True, llm_api_key=""))
        ingest_all_syl_mock.assert_not_called()

        rag.search_syllabus(
            SearchDb(),
            query="RubyGems",
            actor=None,
            settings=Settings(environment="test", demo_mode=True, llm_api_key=""),
        )
        self.assertTrue(any("source_kind !=" in sql for sql in captured_stmts))

    def test_combined_cohort_eval_requires_marks_and_resource_edit_delete_pending(self):
        from datetime import date
        from decimal import Decimal
        from tempfile import TemporaryDirectory
        from app.api.routes import classrooms as classrooms_route
        from app.models import ClassroomResourceKind
        from app.services import quizzes

        classroom_id = uuid.uuid4()
        subject_id = uuid.uuid4()
        term_id = uuid.uuid4()
        student_id = uuid.uuid4()
        test_id = uuid.uuid4()

        classroom = SimpleNamespace(
            id=classroom_id,
            subject_id=subject_id,
            term_id=term_id,
            semester=6,
            section="A",
        )
        term = SimpleNamespace(id=term_id, name="Semester 6")
        student_profile = SimpleNamespace(user_id=student_id, roll_number="23R01A6701")
        student_user = SimpleNamespace(id=student_id, full_name="Demo Student")
        quiz = SimpleNamespace(
            id=test_id,
            classroom_id=classroom_id,
            max_marks=Decimal("10"),
            questions=[{"id": "q1"}],
        )
        quiz_res = SimpleNamespace(test_id=test_id, student_id=student_id, marks=Decimal("8"))

        class EvalDb:
            def __init__(self):
                self._scalars_calls = 0

            def get(self, model, _key):
                if getattr(model, "__name__", "") == "AcademicTerm":
                    return term
                return None

            def execute(self, _stmt):
                return SimpleNamespace(all=lambda: [(student_profile, student_user)])

            def scalars(self, _stmt):
                self._scalars_calls += 1
                if self._scalars_calls == 1:
                    return _FakeScalars([quiz])
                if self._scalars_calls == 2:
                    return _FakeScalars([quiz_res])
                return _FakeScalars([])  # No AcademicRecord marks uploaded!

        with self.assertRaises(quizzes.QuizError) as ctx:
            quizzes.evaluate_classroom(EvalDb(), classroom, method="TEST_AND_MARKS")
        self.assertIn("No marks have been uploaded", str(ctx.exception))

        # Pending unapproved upload must not be indexed by RAG until confirmed
        pending_res = SimpleNamespace(
            id=uuid.uuid4(),
            kind=ClassroomResourceKind.NOTE,
            unit_ref="1",
            title="Unconfirmed Notes",
            storage_path="",
            material_meta={"pending_index": True, "matched_unit_no": 1},
        )
        pending_sub = SimpleNamespace(id=subject_id, subject_code="23DS28PE633", subject_name="SL")

        class PendingDb:
            def execute(self, _stmt):
                return SimpleNamespace(first=lambda: (pending_res, classroom, pending_sub))

        with patch.object(rag, "delete_document_by_ref") as del_mock, patch.object(rag, "_upsert_document") as up_mock:
            changed, chunks = rag.ingest_classroom_resource(
                PendingDb(),
                pending_res.id,
                settings=Settings(environment="test", demo_mode=True, llm_api_key=""),
            )
        self.assertEqual((changed, chunks), (False, 0))
        del_mock.assert_called_once()
        up_mock.assert_not_called()

        # Edit (confirm) & Delete resource endpoints
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "notes.pdf"
            file_path.write_bytes(b"%PDF-1.4\n%test\n")
            res_obj = SimpleNamespace(
                id=uuid.uuid4(),
                classroom_id=classroom_id,
                kind=ClassroomResourceKind.NOTE,
                title="Draft Title",
                unit_ref=None,
                storage_path=str(file_path),
                material_meta={"pending_index": True},
            )
            post_obj = SimpleNamespace(title="Draft Title", attachment_ref=str(res_obj.id))

            class ResDb:
                def __init__(self):
                    self.deleted = []

                def scalar(self, stmt):
                    sql = str(stmt)
                    if "classroom_posts" in sql:
                        return post_obj
                    return res_obj

                def scalars(self, _stmt):
                    return _FakeScalars([])

                def get(self, _model, _key):
                    return None

                def execute(self, _stmt):
                    return None

                def delete(self, obj):
                    self.deleted.append(obj)

                def flush(self):
                    pass

                def commit(self):
                    pass

            db_res = ResDb()
            faculty = SimpleNamespace(id=uuid.uuid4(), role=SimpleNamespace(value="FACULTY"))
            body = classrooms_route.ResourceUpdateIn(title="Unit 1 Final Notes", unit_ref="1", confirm_index=True)
            with (
                patch.object(classrooms_route, "_scope", return_value=classroom),
                patch.object(classrooms_route, "_validate_unit_ref"),
                patch.object(rag, "ingest_classroom_resource", return_value=(True, 4)) as ingest_mock,
            ):
                updated = classrooms_route.update_resource(classroom_id, res_obj.id, body, user=faculty, db=db_res)
            self.assertEqual(updated["title"], "Unit 1 Final Notes")
            self.assertEqual(updated["rag_chunks"], 4)
            self.assertEqual(post_obj.title, "Unit 1 Final Notes")
            self.assertFalse(res_obj.material_meta.get("pending_index", False))
            ingest_mock.assert_called_once()

            with (
                patch.object(classrooms_route, "_scope", return_value=classroom),
                patch.object(rag, "delete_document_by_ref") as del_doc_mock,
            ):
                deleted = classrooms_route.delete_resource(classroom_id, res_obj.id, user=faculty, db=db_res)
            self.assertTrue(deleted["deleted"])
            del_doc_mock.assert_called_once()
            self.assertFalse(file_path.exists())
            self.assertIn(res_obj, db_res.deleted)


if __name__ == "__main__":
    unittest.main()
