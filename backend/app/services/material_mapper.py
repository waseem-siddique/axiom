"""Detect subject, unit, and topic coverage for uploaded classroom study materials."""
from __future__ import annotations

from io import BytesIO
import json
import math
import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import Classroom, Subject, SyllabusTopic, TopicKind
from app.services import ai_progress
from app.services.llm import LLMError, chat_json_with_messages, is_configured

_STOPWORDS = frozenset({
    "and", "the", "for", "with", "into", "from", "using", "based", "unit", "module",
    "chapter", "topic", "topics", "notes", "lecture", "part", "overview", "introduction",
    "fundamentals", "basics", "concepts", "study", "material", "materials", "pdf",
    "page", "pages", "properties", "types", "applications", "examples", "methods",
    "system", "systems", "analysis", "design", "programming", "engineering",
})

_ROMAN_UNITS = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5}
_UNIT_RE = re.compile(
    r"\b(?:unit|module|ch(?:apter)?)\s*[-:.#]?\s*(?:([1-5])|(i|ii|iii|iv|v))\b",
    re.IGNORECASE,
)
_FILENAME_UNIT_RE = re.compile(r"\bu([1-5])\b", re.IGNORECASE)
_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


def _keywords(text: str) -> set[str]:
    return {
        tok
        for tok in _TOKEN_RE.findall((text or "").lower())
        if tok not in _STOPWORDS and not tok.isdigit()
    }


def _normalize_phrase(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _extract_pdf_title(raw_bytes: bytes) -> str:
    try:
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(raw_bytes), strict=False)
        meta = reader.metadata
        if meta and getattr(meta, "title", None):
            title = str(meta.title).strip()
            low = title.lower()
            if (
                title
                and not low.startswith("microsoft word")
                and not low.endswith(".docx")
                and low not in {"untitled", "presentation", "document"}
            ):
                return title[:200]
    except Exception:
        pass
    return ""


def _unit_mentions(text: str) -> dict[int, int]:
    counts: dict[int, int] = {}
    for match in _UNIT_RE.finditer(text or ""):
        digit = match.group(1)
        roman = match.group(2)
        num = int(digit) if digit else _ROMAN_UNITS.get((roman or "").lower())
        if num in {1, 2, 3, 4, 5}:
            counts[num] = counts.get(num, 0) + 1
    for match in _FILENAME_UNIT_RE.finditer(text or ""):
        num = int(match.group(1))
        counts[num] = counts.get(num, 0) + 1
    return counts


def extract_material_metadata_and_text(
    raw_bytes: bytes,
    *,
    filename: str,
    title: str,
) -> tuple[str, str]:
    """Read PDF internal /Title metadata and extract text without colliding step keys."""
    from app.services import rag

    ai_progress.emit_step(
        "material_inspect",
        f"Inspecting uploaded material · {(title or filename)[:70]}",
        detail="Reading title, PDF metadata, and document text",
    )
    is_pdf = filename.lower().endswith(".pdf") or raw_bytes.lstrip().startswith(b"%PDF")
    if is_pdf:
        pdf_title = _extract_pdf_title(raw_bytes)
        text = rag._extract_pdf_pages(raw_bytes)
    else:
        pdf_title = ""
        text = rag.sanitize_text(raw_bytes.decode("utf-8", errors="replace"))
    return pdf_title, text


def map_material_to_syllabus(
    db: Session,
    classroom: Classroom,
    *,
    title: str,
    filename: str = "",
    pdf_title: str = "",
    text: str = "",
    explicit_unit_ref: str | None = None,
    settings: Settings | None = None,
) -> dict:
    """Identify which unit and/or syllabus topics an uploaded study note covers."""
    cfg = settings or get_settings()
    subject = db.get(Subject, classroom.subject_id)
    rows = db.scalars(
        select(SyllabusTopic)
        .where(SyllabusTopic.subject_id == classroom.subject_id)
        .order_by(SyllabusTopic.unit_no, SyllabusTopic.position, SyllabusTopic.id)
    ).all()
    units_by_no: dict[int, SyllabusTopic] = {
        row.unit_no: row for row in rows if row.kind is TopicKind.UNIT
    }
    topics_by_unit: dict[int, list[SyllabusTopic]] = {}
    topics_by_id: dict[str, SyllabusTopic] = {}
    for row in rows:
        if row.kind is TopicKind.TOPIC:
            topics_by_unit.setdefault(row.unit_no, []).append(row)
            topics_by_id[str(row.id)] = row

    ai_progress.emit_step(
        "material_map",
        "Identifying subject, unit, and topic coverage",
        detail="Matching title, headings, and content against the registered syllabus map",
    )

    if not units_by_no and not topics_by_id:
        return {
            "mapping_status": "UNMAPPED",
            "scope": None,
            "matched_unit_no": None,
            "matched_unit_title": None,
            "covered_topic_ids": [],
            "covered_topic_titles": [],
            "pdf_title": pdf_title or None,
            "match_reason": "No registered syllabus outline found in this classroom yet.",
        }

    # 1. Explicit manual override (topic UUID or Unit 1..5).
    clean_ref = (explicit_unit_ref or "").strip()
    if clean_ref and clean_ref.lower() != "auto":
        if clean_ref in topics_by_id:
            topic = topics_by_id[clean_ref]
            unit_row = units_by_no.get(topic.unit_no)
            return {
                "mapping_status": "MANUAL",
                "scope": "TOPICS",
                "matched_unit_no": topic.unit_no,
                "matched_unit_title": unit_row.topic_title if unit_row else f"Unit {topic.unit_no}",
                "covered_topic_ids": [str(topic.id)],
                "covered_topic_titles": [topic.topic_title],
                "pdf_title": pdf_title or None,
                "match_reason": f"Mapped directly to Unit {topic.unit_no} · {topic.topic_title}.",
            }
        cleaned_u = clean_ref.lower().replace("unit", "").strip()
        if cleaned_u.isdigit() and int(cleaned_u) in {1, 2, 3, 4, 5}:
            u_no = int(cleaned_u)
            unit_row = units_by_no.get(u_no)
            u_topics = topics_by_unit.get(u_no, [])
            return {
                "mapping_status": "MANUAL",
                "scope": "UNIT",
                "matched_unit_no": u_no,
                "matched_unit_title": unit_row.topic_title if unit_row else f"Unit {u_no}",
                "covered_topic_ids": [str(t.id) for t in u_topics],
                "covered_topic_titles": [t.topic_title for t in u_topics],
                "pdf_title": pdf_title or None,
                "match_reason": f"Mapped to Unit {u_no} ({len(u_topics)} topics).",
            }

    # 2. Content & metadata matching across titles, PDF /Title, headings, and body.
    title_blob = " ".join(part for part in (title, filename, pdf_title) if part)
    title_norm = _normalize_phrase(title_blob)
    body_excerpt = (text or "")[:24000]
    head_excerpt = (text or "")[:2600]
    body_norm = _normalize_phrase(body_excerpt)
    head_norm = _normalize_phrase(head_excerpt)

    title_kw = _keywords(title_blob)
    head_kw = _keywords(head_excerpt)
    body_kw = _keywords(body_excerpt)

    title_unit_mentions = _unit_mentions(title_blob)
    head_unit_mentions = _unit_mentions(head_excerpt)
    body_unit_mentions = _unit_mentions(body_excerpt)

    unit_scores: dict[int, float] = {}
    topic_scores: dict[int, list[tuple[SyllabusTopic, float]]] = {}

    for u_no in sorted(set(units_by_no) | set(topics_by_unit)):
        score = 0.0
        if u_no in title_unit_mentions:
            score += 65.0 + min(20.0, (title_unit_mentions[u_no] - 1) * 10.0)
        if u_no in head_unit_mentions:
            score += min(45.0, head_unit_mentions[u_no] * 22.0)
        elif u_no in body_unit_mentions:
            score += min(24.0, body_unit_mentions[u_no] * 8.0)

        unit_row = units_by_no.get(u_no)
        if unit_row is not None:
            u_phrase = _normalize_phrase(unit_row.topic_title)
            if len(u_phrase) >= 4:
                if u_phrase in title_norm:
                    score += 55.0
                elif u_phrase in head_norm:
                    score += 36.0
                elif u_phrase in body_norm:
                    score += 20.0
            u_kw = _keywords(f"{unit_row.topic_title} {unit_row.content or ''}")
            if u_kw:
                title_overlap = len(u_kw & title_kw) / len(u_kw)
                body_overlap = len(u_kw & body_kw) / len(u_kw)
                score += title_overlap * 30.0 + body_overlap * 24.0

        t_scored: list[tuple[SyllabusTopic, float]] = []
        for topic in topics_by_unit.get(u_no, []):
            ts = 0.0
            t_phrase = _normalize_phrase(topic.topic_title)
            if len(t_phrase) >= 4:
                if t_phrase in title_norm:
                    ts += 70.0
                elif t_phrase in head_norm:
                    ts += 45.0
                elif t_phrase in body_norm:
                    ts += 32.0
            t_title_kw = _keywords(topic.topic_title)
            t_all_kw = _keywords(f"{topic.topic_title} {topic.content or ''}")
            if t_title_kw:
                ts += (len(t_title_kw & title_kw) / len(t_title_kw)) * 35.0
                ts += (len(t_title_kw & head_kw) / len(t_title_kw)) * 22.0
                ts += (len(t_title_kw & body_kw) / len(t_title_kw)) * 26.0
            elif t_all_kw:
                ts += (len(t_all_kw & body_kw) / len(t_all_kw)) * 20.0
            if ts >= 12.0:
                t_scored.append((topic, round(ts, 2)))
        t_scored.sort(key=lambda pair: (-pair[1], pair[0].position))
        topic_scores[u_no] = t_scored
        top_topic_sum = sum(pair[1] for pair in t_scored[:5])
        unit_scores[u_no] = score + top_topic_sum

    ranked_units = sorted(unit_scores.items(), key=lambda pair: -pair[1])
    best_u_no, best_u_score = ranked_units[0] if ranked_units else (None, 0.0)
    second_u_score = ranked_units[1][1] if len(ranked_units) > 1 else 0.0

    # When deterministic signals are ambiguous or close across units, consult live LLM once.
    ambiguous = (
        best_u_no is None
        or best_u_score < 28.0
        or (second_u_score > 0 and best_u_score - second_u_score < 20.0)
    )
    if ambiguous and not cfg.demo_mode and is_configured(cfg) and (title_blob or text):
        try:
            llm_match = _llm_classify_material(
                subject=subject,
                units_by_no=units_by_no,
                topics_by_unit=topics_by_unit,
                topics_by_id=topics_by_id,
                title=title,
                filename=filename,
                pdf_title=pdf_title,
                text=text,
                cfg=cfg,
            )
            if llm_match is not None:
                return llm_match
        except LLMError:
            pass

    if best_u_no is None or best_u_score < 16.0:
        return {
            "mapping_status": "UNMAPPED",
            "scope": None,
            "matched_unit_no": None,
            "matched_unit_title": None,
            "covered_topic_ids": [],
            "covered_topic_titles": [],
            "pdf_title": pdf_title or None,
            "match_reason": (
                "Could not confidently match this file to a specific syllabus unit or topic; "
                "you can select a unit manually or re-upload with a clearer unit title."
            ),
        }

    unit_row = units_by_no.get(best_u_no)
    u_topics = topics_by_unit.get(best_u_no, [])
    matched_pairs = topic_scores.get(best_u_no, [])
    has_unit_header = best_u_no in title_unit_mentions or (head_unit_mentions.get(best_u_no, 0) >= 1)

    strong_topics = [topic for topic, s in matched_pairs if s >= 18.0]
    unit_threshold = max(2, math.ceil(len(u_topics) * 0.45)) if u_topics else 1

    # Entire unit if unit-wide cues appear cleanly without a narrow single-topic title,
    # or if >= 45% of the unit's topics appear inside the material.
    narrow_title_topic = next(
        (t for t in u_topics if _normalize_phrase(t.topic_title) and _normalize_phrase(t.topic_title) in title_norm),
        None,
    )
    if (len(strong_topics) >= unit_threshold) or (has_unit_header and narrow_title_topic is None) or not strong_topics:
        scope = "UNIT"
        chosen_topics = u_topics
        reason = (
            f"Matched Unit {best_u_no} ({unit_row.topic_title if unit_row else f'Unit {best_u_no}'}) "
            f"across {len(chosen_topics)} topic(s) from title & content."
        )
    else:
        scope = "TOPICS"
        chosen_topics = strong_topics
        if narrow_title_topic and narrow_title_topic not in chosen_topics:
            chosen_topics = [narrow_title_topic, *chosen_topics]
        reason = (
            f"Matched Unit {best_u_no} specific topic(s): "
            + ", ".join(t.topic_title for t in chosen_topics[:4])
            + ("…" if len(chosen_topics) > 4 else "")
        )

    return {
        "mapping_status": "MAPPED",
        "scope": scope,
        "matched_unit_no": best_u_no,
        "matched_unit_title": unit_row.topic_title if unit_row else f"Unit {best_u_no}",
        "covered_topic_ids": [str(t.id) for t in chosen_topics],
        "covered_topic_titles": [t.topic_title for t in chosen_topics],
        "pdf_title": pdf_title or None,
        "match_reason": reason,
    }


def _llm_classify_material(
    *,
    subject: Subject | None,
    units_by_no: dict[int, SyllabusTopic],
    topics_by_unit: dict[int, list[SyllabusTopic]],
    topics_by_id: dict[str, SyllabusTopic],
    title: str,
    filename: str,
    pdf_title: str,
    text: str,
    cfg: Settings,
) -> dict | None:
    outline_units = []
    for u_no in sorted(set(units_by_no) | set(topics_by_unit)):
        u_row = units_by_no.get(u_no)
        outline_units.append({
            "unit_no": u_no,
            "unit_title": u_row.topic_title if u_row else f"Unit {u_no}",
            "topics": [
                {"id": str(t.id), "title": t.topic_title}
                for t in topics_by_unit.get(u_no, [])
            ],
        })
    prompt_payload = {
        "subject": f"{subject.subject_code} {subject.subject_name}" if subject else "",
        "uploaded_title": title,
        "filename": filename,
        "pdf_metadata_title": pdf_title,
        "content_excerpt": (text or "")[:5000],
        "syllabus_units": outline_units,
    }
    raw, _model, _usage = chat_json_with_messages(
        [
            {"role": "system", "content": _MAP_PROMPT},
            {"role": "user", "content": json.dumps(prompt_payload, ensure_ascii=False)},
        ],
        cfg,
        max_tokens=500,
        timeout=60,
        total_timeout=90,
    )
    if not isinstance(raw, dict):
        return None
    u_no = raw.get("unit_no")
    if not isinstance(u_no, int) or u_no not in set(units_by_no) | set(topics_by_unit):
        return None
    scope = str(raw.get("scope") or "").upper()
    u_topics = topics_by_unit.get(u_no, [])
    unit_row = units_by_no.get(u_no)
    valid_ids = {str(t.id) for t in u_topics}
    picked = [str(tid) for tid in (raw.get("topic_ids") or []) if str(tid) in valid_ids]
    if scope == "TOPICS" and picked:
        chosen = [topics_by_id[tid] for tid in picked]
    else:
        scope = "UNIT"
        chosen = u_topics
    return {
        "mapping_status": "MAPPED",
        "scope": scope,
        "matched_unit_no": u_no,
        "matched_unit_title": unit_row.topic_title if unit_row else f"Unit {u_no}",
        "covered_topic_ids": [str(t.id) for t in chosen],
        "covered_topic_titles": [t.topic_title for t in chosen],
        "pdf_title": pdf_title or None,
        "match_reason": str(raw.get("reason") or f"Matched Unit {u_no} from material content.").strip()[:300],
    }


_MAP_PROMPT = """Map an uploaded study material document to its classroom syllabus.
Return pure JSON matching:
{
  "unit_no": 1,
  "scope": "UNIT",
  "topic_ids": ["exact-uuid-from-syllabus_units"],
  "reason": "Brief explanation referencing title/content"
}
Rules:
- Use only exact unit_no (1..5) and exact topic IDs from syllabus_units.
- Set scope="UNIT" if the document covers most/all of a unit (e.g. unit lecture notes); set scope="TOPICS" if it focuses only on 1-2 specific topics.
- If the uploaded document does not match any syllabus unit in this subject, return {"unit_no": null, "scope": null, "topic_ids": [], "reason": "No unit match"}."""
