"""Topic-scoped AI study sheets assembled from the classroom's indexed sources."""
from __future__ import annotations

from html import escape
import json
from io import BytesIO
import uuid

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable, Paragraph, SimpleDocTemplate, Spacer,
)
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import (
    Classroom, ClassroomResource, ClassroomResourceKind, Document, DocumentChunk, SyllabusTopic,
    TopicKind,
)
from app.services import ai_progress
from app.services.llm import LLMError, chat_json_with_messages


class RevisionGuideError(ValueError):
    pass


def create_topic_study_sheet(db: Session, classroom: Classroom, topic_id: uuid.UUID,
                             *, settings: Settings | None = None) -> tuple[bytes, str, str]:
    """Explain one registered topic from its own chunks and return a PDF study sheet."""
    cfg = settings or get_settings()
    topic = db.scalar(select(SyllabusTopic).where(
        SyllabusTopic.id == topic_id,
        SyllabusTopic.subject_id == classroom.subject_id,
        SyllabusTopic.kind == TopicKind.TOPIC,
    ))
    if topic is None:
        raise RevisionGuideError("Choose a topic from this classroom's registered syllabus")
    ai_progress.emit_step(
        "guide_retrieve",
        f"Retrieving topic sources · {topic.topic_title}",
        detail=f"Unit {topic.unit_no} · finding indexed syllabus & notes",
    )
    unit = db.scalar(select(SyllabusTopic).where(
        SyllabusTopic.subject_id == classroom.subject_id,
        SyllabusTopic.kind == TopicKind.UNIT,
        SyllabusTopic.unit_no == topic.unit_no,
    ))
    from app.services import rag as rag_service

    sources = rag_service.retrieve_topic_study_chunks(
        db, classroom_id=classroom.id, subject_id=classroom.subject_id, topic=topic, limit=8,
    )
    source_text = "\n\n".join(
        f"[Source {index}: {document.title}; page {chunk.page or 'not specified'}]\n{chunk.text[:2400]}"
        for index, (chunk, document) in enumerate(sources[:4], start=1)
    )
    if not sources or len(source_text.strip()) < 40:
        raise RevisionGuideError(
            f"Upload and index study notes covering Unit {topic.unit_no} ({topic.topic_title}) "
            "before preparing its study sheet."
        )

    subject = classroom.subject
    prompt = {
        "subject": f"{subject.subject_code} {subject.subject_name}",
        "unit": {"number": topic.unit_no, "title": unit.topic_title if unit else f"Unit {topic.unit_no}"},
        "topic": {"id": str(topic.id), "title": topic.topic_title},
        "indexed_sources": source_text[:13000],
    }
    try:
        result, model, _usage = chat_json_with_messages([
            {"role": "system", "content": _GUIDE_PROMPT},
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
        ], cfg, max_tokens=1800, timeout=180, total_timeout=300)
    except LLMError as exc:
        raise RevisionGuideError(f"No working AI model could prepare this study sheet: {exc}") from None

    explanation = str(result.get("explanation") or "").strip()
    points = _text_list(result.get("key_points"), 8)
    practice = _text_list(result.get("practice_questions"), 5)
    study_order = _text_list(result.get("study_order"), 5)
    if len(explanation) < 40 or not points or not practice:
        raise RevisionGuideError("The AI did not return a complete study sheet. Try again.")

    resources = db.scalars(select(ClassroomResource).where(
        ClassroomResource.classroom_id == classroom.id,
        ClassroomResource.kind != ClassroomResourceKind.SYLLABUS,
        or_(ClassroomResource.unit_ref == str(topic.id),
            ClassroomResource.unit_ref == str(topic.unit_no),
            ClassroomResource.unit_ref == f"Unit {topic.unit_no}"),
    )).all()
    ai_progress.emit_step(
        "guide_pdf",
        "Rendering downloadable study sheet PDF",
        detail=f"Formatting study order, key ideas, and practice questions for {topic.topic_title}",
    )
    pdf_bytes = _render_pdf(
        subject_code=subject.subject_code, subject_name=subject.subject_name,
        unit_no=topic.unit_no, unit_title=unit.topic_title if unit else f"Unit {topic.unit_no}",
        topic_title=topic.topic_title, explanation=explanation, key_points=points,
        study_order=study_order, practice=practice, sources=sources, resources=resources,
        model=model,
    )
    ai_progress.finish_operation(f"Prepared the {topic.topic_title} study sheet PDF using {model}.")
    return pdf_bytes, model, topic.topic_title


def _text_list(value, limit: int) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip()[:700] for item in value
            if str(item).strip()][:limit]


def _render_pdf(*, subject_code: str, subject_name: str, unit_no: int,
                unit_title: str, topic_title: str, explanation: str,
                key_points: list[str], study_order: list[str],
                practice: list[str], sources: list[tuple], resources: list,
                model: str) -> bytes:
    buffer = BytesIO()
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="AxiomTitle", parent=styles["Title"], alignment=TA_CENTER,
        textColor=colors.HexColor("#1c4778"), fontSize=21, leading=25,
    ))
    styles.add(ParagraphStyle(
        name="AxiomMeta", parent=styles["Normal"], alignment=TA_CENTER,
        textColor=colors.HexColor("#5d6b7b"), fontSize=9, leading=13,
    ))
    styles.add(ParagraphStyle(
        name="AxiomSection", parent=styles["Heading2"],
        textColor=colors.HexColor("#1c4778"), spaceBefore=10, spaceAfter=5,
    ))
    styles.add(ParagraphStyle(
        name="AxiomBody", parent=styles["BodyText"], fontSize=10.5,
        leading=15, spaceAfter=5,
    ))
    story = [
        Paragraph("AXIOM Topic Study Sheet", styles["AxiomTitle"]),
        Spacer(1, 3 * mm),
        Paragraph(escape(f"{subject_code} · {subject_name}"), styles["AxiomMeta"]),
        Paragraph(escape(f"Unit {unit_no}: {unit_title}"), styles["AxiomMeta"]),
        Spacer(1, 5 * mm),
        Paragraph(escape(topic_title), styles["Heading1"]),
        HRFlowable(width="100%", color=colors.HexColor("#cad5e3")),
        Paragraph("Topic explanation", styles["AxiomSection"]),
        Paragraph(escape(explanation).replace("\n", "<br/>"), styles["AxiomBody"]),
    ]
    _add_bullets(story, "Key ideas", key_points, styles)
    if study_order:
        _add_bullets(story, "Suggested study order", study_order, styles)
    _add_bullets(story, "Check your understanding", practice, styles)
    if sources:
        story.append(Paragraph("Course sources used", styles["AxiomSection"]))
        for index, (chunk, document) in enumerate(sources[:4], start=1):
            page = f", page {chunk.page}" if chunk.page else ""
            story.append(Paragraph(
                f"{index}. {escape(document.title)}{escape(page)}",
                styles["AxiomBody"],
            ))
    links = [resource for resource in resources if resource.url]
    if links:
        story.append(Paragraph("Related links", styles["AxiomSection"]))
        for resource in links[:8]:
            url = escape(resource.url, quote=True)
            label = escape(resource.title)
            story.append(Paragraph(f'<link href="{url}" color="#1c4778">{label}</link>', styles["AxiomBody"]))
    story.extend([
        Spacer(1, 5 * mm),
        Paragraph(escape(f"Prepared from classroom materials · {model}"), styles["AxiomMeta"]),
        Paragraph("Find faculty-uploaded PDFs and notes in your AXIOM classroom materials.", styles["AxiomMeta"]),
    ])
    document = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=20 * mm, leftMargin=20 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"AXIOM Study Sheet - {topic_title}", author="AXIOM",
    )
    document.build(story)
    return buffer.getvalue()


def _add_bullets(story: list, title: str, items: list[str], styles) -> None:
    if not items:
        return
    story.append(Paragraph(escape(title), styles["AxiomSection"]))
    for item in items:
        story.append(Paragraph(f"• {escape(item)}", styles["AxiomBody"]))


_GUIDE_PROMPT = """Create a concise, accurate student study sheet from the supplied syllabus and notes.
Return JSON with `explanation` (clear teaching prose), `key_points` (3-8 strings),
`study_order` (optional 2-5 ordered steps from prerequisite/easier to harder), and
`practice_questions` (2-5 short questions without answers). Use only supplied
course evidence. If a detail is not supported, omit it. Do not provide hidden
reasoning; return the finished teaching content only."""
