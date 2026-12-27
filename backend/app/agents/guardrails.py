"""PII redaction, strict JSON protocol schemas, and D3/D5 evidence guardrails."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, Field, TypeAdapter

SUBJECT_CODE_RE = re.compile(r"\b23[A-Z]{2}\d{2}[A-Z]{2}\d{3}\b")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"\b(?:\+91[-\s]?)?[6-9]\d{9}\b")
ROLL_RE = re.compile(r"\b\d{2}[0-9A-Z]{2}1A\d{4}\b|\b\d{2}[0-9A-Z]{2}5A\d{4}\b", re.IGNORECASE)


class ToolCallAction(BaseModel):
    action: Literal["tool_call"]
    thought: str = Field(min_length=1, max_length=1200)
    tool: str = Field(min_length=1, max_length=64)
    args: dict[str, Any] = Field(default_factory=dict)


class FinalAnswerAction(BaseModel):
    action: Literal["answer"]
    thought: str = Field(min_length=1, max_length=1200)
    answer: str = Field(min_length=1, max_length=8000)
    structured: dict[str, Any] = Field(default_factory=dict)


AgentAction = Annotated[Union[ToolCallAction, FinalAnswerAction], Field(discriminator="action")]
AGENT_ACTION_ADAPTER = TypeAdapter(AgentAction)


@dataclass
class RedactionMap:
    """Reversible PII replacement table scoped to one model call chain."""

    replacements: list[tuple[str, str]] = field(default_factory=list)

    def add(self, value: str | None, placeholder: str) -> None:
        cleaned = (value or "").strip()
        if len(cleaned) >= 3 and all(existing != cleaned for existing, _ in self.replacements):
            self.replacements.append((cleaned, placeholder))

    def redact_text(self, text: str) -> str:
        result = text
        # Replace longest explicit PII strings first (names, emails, rolls).
        for real, token in sorted(self.replacements, key=lambda item: len(item[0]), reverse=True):
            result = result.replace(real, token)
        result = EMAIL_RE.sub("[EMAIL_REDACTED]", result)
        result = PHONE_RE.sub("[PHONE_REDACTED]", result)
        result = ROLL_RE.sub("[ROLL_REDACTED]", result)
        return result

    def redact_value(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.redact_text(value)
        if isinstance(value, list):
            return [self.redact_value(item) for item in value]
        if isinstance(value, dict):
            return {key: self.redact_value(item) for key, item in value.items()}
        return value

    def restore_text(self, text: str) -> str:
        result = text
        for real, token in self.replacements:
            result = result.replace(token, real)
        return result


def parse_agent_action(raw: dict[str, Any]) -> ToolCallAction | FinalAnswerAction:
    return AGENT_ACTION_ADAPTER.validate_python(raw)


def verify_grounding(
    *,
    answer: str,
    structured: dict[str, Any],
    observed_subject_codes: set[str],
    allowed_catalog_codes: set[str],
    observed_topic_test: bool,
) -> list[str]:
    """Verify the answer obeys D3/D5 and only cites observed/known subjects."""
    violations: list[str] = []
    combined = f"{answer}\n{structured}"
    mentioned_codes = set(SUBJECT_CODE_RE.findall(combined))
    valid_codes = observed_subject_codes or allowed_catalog_codes
    if valid_codes:
        unknown = sorted(code for code in mentioned_codes if code not in valid_codes)
        if unknown:
            violations.append(
                f"Response cited subject code(s) not present in the observed evidence: {', '.join(unknown)}"
            )

    lowered = answer.lower()
    if not observed_topic_test:
        forbidden_topic_claims = (
            "weak topic is",
            "weak topics are",
            "topic-level weakness in",
            "weakest topic is",
        )
        if any(phrase in lowered for phrase in forbidden_topic_claims):
            violations.append(
                "D5 guardrail: cannot claim a topic-level weakness without observed topic-wise test results."
            )

    if any(phrase in lowered for phrase in ("band changed to regular", "reclassified to regular", "overrode classification")):
        violations.append("D3 guardrail: AI output cannot claim to alter a deterministic classification band.")

    return violations


_GREETING_RE = re.compile(
    r"^(hi+|hello+|hey+|namaste|vanakkam|good\s+(morning|afternoon|evening)|greetings)"
    r"[\s!.,?]*$",
    re.IGNORECASE,
)
_CAPABILITY_RE = re.compile(
    r"^(who are you|what can you do|what do you do|help( me)?|how can you help|what are you)\b",
    re.IGNORECASE,
)
_ACADEMIC_RE = re.compile(
    r"\b(axiom|classroom|subject|courses?|syllabus|units?|topics?|quizzes?|quiz|tests?|exams?|"
    r"marks?|scores?|grades?|assignments?|attendance|study|studying|plans?|revision|notes?|"
    r"faculty|students?|semester|internal|mid\s*[12]|credits?|regulation|r23|lectures?|labs?|"
    r"practicals?|tutorials?|programs?|programming|code|coding|algorithm|data\s+structures?|"
    r"database|networks?|operating\s+systems?|maths?|mathematics|physics|chemistry|english|"
    r"engineering|computer|concepts?|explain|definition|examples?|formulas?|theorems?|questions?|"
    r"answers?|doubts?|homework|projects?|viva|lessons?|chapters?|learn|learning|teach|teaching|"
    r"mentor|mentoring|coach|career|placement|internships?|resume|interview|schedule|timetable|"
    r"results?|progress|classification|critical|regular|intervention|follow[- ]?up)\b",
    re.IGNORECASE,
)
_OFF_TOPIC_RE = re.compile(
    r"\b(weather|temperature|forecast|rain|storm|cricket|football|soccer|tennis|match\s+score|"
    r"who\s+won|movies?|films?|cinema|songs?|lyrics|poems?|jokes?|recipes?|cooking|restaurants?|"
    r"stocks?|share\s+market|bitcoin|crypto|politics|elections?|minister|president|celebrity|"
    r"actors?|actress|horoscope|astrology|dating|girlfriend|boyfriend|travel|flights?|hotels?|"
    r"holiday|shopping|price\s+of|capital\s+of|netflix|youtube|instagram|whatsapp|facebook|"
    r"tiktok|gaming|pubg|fortnite|memes?|joke|funny|horror|romance)\b",
    re.IGNORECASE,
)


def off_topic_reply(message: str, *, role: str = "STUDENT") -> str | None:
    """Return a friendly Ask AXIOM redirect for greetings or clearly off-topic asks.

    Academic questions return ``None`` so the normal evidence-grounded agent loop
    handles them. The redirect keeps both student and faculty chat inside the
    mentoring / learning-support context instead of answering unrelated topics.
    """
    text = (message or "").strip()
    if not text:
        return None
    lowered = text.lower()
    if _GREETING_RE.match(lowered):
        return (
            "### Hello! I'm Ask AXIOM\n\n"
            "I'm your academic and mentoring assistant inside AXIOM. I can help you:\n\n"
            "- explain syllabus units and topics from indexed course materials\n"
            "- review marks, quiz results, and assessment evidence\n"
            "- identify what to focus on next and plan your study week\n"
            "- help faculty review the cohort, weak areas, and follow-up actions\n\n"
            "What would you like to work on?"
        )
    if _ACADEMIC_RE.search(lowered):
        return None
    if _CAPABILITY_RE.match(lowered) or _OFF_TOPIC_RE.search(lowered):
        focus = (
            "your classroom cohort, syllabus units, quiz results, student progress, and teaching follow-up"
            if role == "FACULTY"
            else "your subjects, syllabus topics, marks, quiz results, study plan, and learning progress"
        )
        return (
            "### Let's keep this focused on your learning\n\n"
            "I'm Ask AXIOM, your academic and mentoring assistant. I can't help with that topic, "
            f"but I can help with {focus}.\n\n"
            "Try asking something like:\n\n"
            "- *Explain the key concepts of Unit 1 with an example*\n"
            "- *What should I study first based on my marks and quizzes?*\n"
            "- *Summarize the class's weak topics and next steps*\n"
        )
    return None
