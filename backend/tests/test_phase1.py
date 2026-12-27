"""Phase 1 checks: shared classification bands, local LLM tuning, native launcher."""
from datetime import datetime, timezone
from decimal import Decimal
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from app.core.config import Settings
from app.models import AssessmentType, ClassificationBand
from app.services import classification, llm, reports


ROOT = Path(__file__).resolve().parents[2]


def _settings(**overrides) -> Settings:
    values = {
        "environment": "test",
        "critical_percent": 50,
        "critical_quantile": 0.25,
        "classification_baseline_weight": 0.2,
        "classification_mid1_weight": 0.4,
        "classification_mid2_weight": 0.4,
    }
    values.update(overrides)
    return Settings(**values)


def _record(percent: float):
    return SimpleNamespace(marks=Decimal(str(percent)), max_marks=Decimal("100"))


def _subject():
    return SimpleNamespace(
        id=uuid.uuid4(), subject_code="23CS28PE633",
        subject_name="Scripting Languages", credits=Decimal("3"),
    )


class BandMappingTests(unittest.TestCase):
    def test_shared_score_bands_use_critical_and_watch_thresholds(self):
        cfg = _settings(critical_percent=50)
        self.assertEqual(classification.watch_percent(cfg), 65.0)
        self.assertEqual(classification.band_for_score(49.9, cfg)[0], ClassificationBand.CRITICAL)
        self.assertEqual(classification.band_for_score(50.0, cfg)[0], ClassificationBand.WATCH)
        self.assertEqual(classification.band_for_score(64.9, cfg)[0], ClassificationBand.WATCH)
        self.assertEqual(classification.band_for_score(65.0, cfg)[0], ClassificationBand.REGULAR)
        custom = _settings(critical_percent=40)
        self.assertEqual(classification.watch_percent(custom), 55.0)
        self.assertEqual(classification.band_for_score(39.9, custom)[0], ClassificationBand.CRITICAL)
        self.assertEqual(classification.band_for_score(40.0, custom)[0], ClassificationBand.WATCH)
        self.assertEqual(classification.band_for_score(55.0, custom)[0], ClassificationBand.REGULAR)

    def test_student_classification_emits_watch_band(self):
        cfg = _settings()
        subject = _subject()
        kwargs = {
            "student_id": uuid.uuid4(), "full_name": "Sample Student",
            "roll_number": "23CS000001", "subject": subject,
            "cohort_size": 10, "rank": 2, "in_bottom_quantile": False,
        }
        with patch.object(classification, "get_settings", return_value=cfg):
            watch = classification._one_student(
                record_map={
                    AssessmentType.MID_1: _record(60),
                    AssessmentType.MID_2: _record(60),
                },
                **kwargs,
            )
            regular = classification._one_student(
                record_map={
                    AssessmentType.MID_1: _record(70),
                    AssessmentType.MID_2: _record(70),
                },
                **kwargs,
            )
            critical = classification._one_student(
                record_map={
                    AssessmentType.MID_1: _record(45),
                    AssessmentType.MID_2: _record(45),
                },
                **kwargs,
            )
            insufficient = classification._one_student(
                record_map={AssessmentType.MID_1: _record(90)}, **kwargs,
            )
        self.assertEqual(watch["band"], ClassificationBand.WATCH)
        self.assertIn("watch threshold", watch["contributions"]["reason"])
        self.assertEqual(watch["contributions"]["subjects"][0]["subject_score"], 60.0)
        self.assertEqual(regular["band"], ClassificationBand.REGULAR)
        self.assertEqual(critical["band"], ClassificationBand.CRITICAL)
        self.assertEqual(insufficient["band"], ClassificationBand.INSUFFICIENT_DATA)


class ClassificationSummaryTests(unittest.TestCase):
    def test_summary_picks_worst_band_and_combines_reasons(self):
        student_id = uuid.uuid4()
        earlier = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
        later = datetime(2026, 1, 2, 10, 0, tzinfo=timezone.utc)

        def row(band, score, rank, reason, computed_at):
            return SimpleNamespace(
                student_id=student_id, term="2026-27 Semester 6", band=band,
                score=Decimal(str(score)), rank=rank,
                contributions={"reason": reason}, computed_at=computed_at,
            )

        rows = [
            (row(ClassificationBand.REGULAR, 72, 5, "on track", earlier), "SUB1", "Subject 1"),
            (row(ClassificationBand.WATCH, 58, 3, "watch reason", later), "SUB2", "Subject 2"),
            (row(ClassificationBand.CRITICAL, 42, 1, "critical reason", later), "SUB3", "Subject 3"),
        ]
        summary = classification.summarise_classification_rows(rows)[(student_id, "2026-27 Semester 6")]
        self.assertEqual(summary["level"], "CRITICAL")
        self.assertEqual(summary["score"], 42.0)
        self.assertEqual(summary["classroom_count"], 3)
        self.assertEqual(summary["computed_at"], later)
        self.assertEqual(summary["reasons"], [
            "SUB3: critical reason", "SUB2: watch reason", "SUB1: on track",
        ])

    def test_summary_ignores_insufficient_when_another_band_exists(self):
        student_id = uuid.uuid4()
        rows = [
            (SimpleNamespace(
                student_id=student_id, term="T", band=ClassificationBand.INSUFFICIENT_DATA,
                score=None, rank=None, contributions={}, computed_at=None,
            ), "SUB1", "Subject 1"),
            (SimpleNamespace(
                student_id=student_id, term="T", band=ClassificationBand.REGULAR,
                score=Decimal("80"), rank=2, contributions={"reason": "fine"},
                computed_at=None,
            ), "SUB2", "Subject 2"),
        ]
        summary = classification.summarise_classification_rows(rows)[(student_id, "T")]
        self.assertEqual(summary["level"], "REGULAR")
        self.assertEqual(summary["score"], 80.0)

    def test_group_report_treats_regular_and_insufficient_as_not_flagged(self):
        payload = {
            "term": "2026-27 Semester 6",
            "count": 4,
            "levels": {"CRITICAL": 1, "WATCH": 1, "REGULAR": 1, "INSUFFICIENT_DATA": 1},
            "weakest_subjects": [],
            "students": [
                {"roll_number": "R1", "attention_level": "REGULAR"},
                {"roll_number": "R2", "attention_level": "INSUFFICIENT_DATA"},
                {"roll_number": "R3", "attention_level": "WATCH"},
                {"roll_number": "R4", "attention_level": "CRITICAL"},
            ],
        }
        summary, _recommendations = reports.group_summary(payload)
        self.assertIn("1 on track", summary)
        self.assertIn("1 with insufficient data", summary)
        self.assertIn("Start the follow-up with R3, R4.", summary)


class FakeResponse(BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


class LocalModelTuningTests(unittest.TestCase):
    def test_local_attempt_uses_longer_timeout_and_optional_token_cap(self):
        settings = _settings(
            demo_mode=False, llm_timeout_seconds=10, llm_max_tokens=1200,
            local_llm_timeout_seconds=120, local_llm_max_tokens=800,
        )
        candidate = llm.Candidate("ollama", "http://localhost:11434/v1", "qwen2.5:3b", "ollama")
        success = FakeResponse(json.dumps({
            "choices": [{"message": {"content": "{\"ok\": true}"}}],
        }).encode())
        with patch.object(llm, "_provider_candidates", return_value=[candidate]), patch.object(
            llm.urllib.request, "urlopen", return_value=success,
        ) as request:
            parsed, used_model, _usage = llm.chat_json_with_messages(
                [{"role": "user", "content": "return json"}], settings,
            )
        self.assertEqual(parsed, {"ok": True})
        self.assertEqual(used_model, "ollama:qwen2.5:3b")
        self.assertEqual(request.call_args.kwargs["timeout"], 120)
        payload = json.loads(request.call_args.args[0].data)
        self.assertEqual(payload["max_tokens"], 800)

        success = FakeResponse(json.dumps({
            "choices": [{"message": {"content": "{\"ok\": true}"}}],
        }).encode())
        with patch.object(llm, "_provider_candidates", return_value=[candidate]), patch.object(
            llm.urllib.request, "urlopen", return_value=success,
        ) as request:
            llm.chat_json_with_messages(
                [{"role": "user", "content": "return json"}], settings,
                max_tokens=400, timeout=30,
            )
        self.assertEqual(request.call_args.kwargs["timeout"], 30)
        self.assertEqual(json.loads(request.call_args.args[0].data)["max_tokens"], 400)

    def test_local_preference_moves_local_models_before_cloud_models(self):
        settings = _settings(
            llm_provider="local", nvidia_api_key="key", nvidia_model="cloud-model",
            nvidia_fallback_models="", llm_api_key="",
            ollama_base_url="http://localhost:11434/v1",
            lm_studio_base_url="http://localhost:1234/v1",
            ollama_api_key="ollama", lm_studio_api_key="lm-studio",
            llm_timeout_seconds=1,
        )

        def local_models(_name, _base, _key, _timeout, *, kind="llm"):
            return ["qwen2.5:3b"] if _name == "ollama" and kind == "llm" else []

        with patch.object(llm, "_local_models", side_effect=local_models), patch.object(
            llm, "_cloud_catalog", return_value=["cloud-model"],
        ):
            local_first = llm._provider_candidates(settings, preflight=True)
            auto_settings = settings.model_copy(update={"llm_provider": "auto"})
            cloud_first = llm._provider_candidates(auto_settings, preflight=True)
        self.assertEqual([item.provider for item in local_first[:2]], ["ollama", "nvidia"])
        self.assertEqual([item.provider for item in cloud_first[:2]], ["nvidia", "ollama"])


class NativeLauncherTests(unittest.TestCase):
    def test_native_launcher_uses_isolated_cluster_and_keeps_docker_flow(self):
        script = (ROOT / "scripts" / "dev.ps1").read_text(encoding="utf-8")
        self.assertIn("initdb", script)
        self.assertIn("pg_ctl", script)
        self.assertIn("5434", script)
        self.assertIn("alembic", script)
        self.assertIn("AXIOM_NATIVE_DATABASE_URL", script)
        self.assertNotIn("docker compose", script.lower())
        self.assertTrue((ROOT / "scripts" / "start.ps1").is_file())


if __name__ == "__main__":
    unittest.main()
