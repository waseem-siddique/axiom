"""ReportLab PDF export for individual, cohort, progress, and classroom follow-up reports."""
from __future__ import annotations

from io import BytesIO
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

INK = colors.HexColor("#1F1D1A")
MUTED = colors.HexColor("#5C564E")
ACCENT = colors.HexColor("#9E4728")
LINE = colors.HexColor("#DDD6CC")
SURFACE = colors.HexColor("#FBF9F5")
BAND_LABELS = {
    "OK": "On track",
    "REGULAR": "On track",
    "WATCH": "Watch",
    "CRITICAL": "Critical",
    "INSUFFICIENT_DATA": "Insufficient data",
}


def _styles():
    base = getSampleStyleSheet()
    return {
        "eyebrow": ParagraphStyle(
            "AxiomEyebrow",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=ACCENT,
            spaceAfter=2,
        ),
        "title": ParagraphStyle(
            "AxiomTitle",
            parent=base["Heading1"],
            fontName="Times-Bold",
            fontSize=17,
            leading=21,
            textColor=INK,
            spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "AxiomSubtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            textColor=MUTED,
            spaceAfter=10,
        ),
        "h2": ParagraphStyle(
            "AxiomH2",
            parent=base["Heading2"],
            fontName="Times-Bold",
            fontSize=12.5,
            leading=16,
            textColor=INK,
            spaceBefore=10,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "AxiomBody",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=14,
            textColor=INK,
            spaceAfter=6,
        ),
        "small": ParagraphStyle(
            "AxiomSmall",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=12,
            textColor=MUTED,
        ),
    }


def _styled_table(rows: list[list[Any]], col_widths: list[float] | None = None) -> Table:
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.2),
                ("TEXTCOLOR", (0, 0), (-1, 0), INK),
                ("TEXTCOLOR", (0, 1), (-1, -1), INK),
                ("BACKGROUND", (0, 0), (-1, 0), SURFACE),
                ("LINEABOVE", (0, 0), (-1, 0), 0.8, INK),
                ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def render_academic_report_pdf(report: dict) -> bytes:
    """Render an AcademicReport dict (INDIVIDUAL, GROUP, PROGRESS, DATA_QUALITY) to PDF."""
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"AXIOM {report.get('report_type', 'Report')}",
    )
    st = _styles()
    story: list[Any] = []
    payload = report.get("payload") or {}

    story.append(Paragraph(f"AXIOM ACADEMIC REPORT · {report.get('report_type', '')}", st["eyebrow"]))
    story.append(
        Paragraph(
            f"{report.get('student_name') or 'Cohort Summary'} ({report.get('term', '')})",
            st["title"],
        )
    )
    story.append(
        Paragraph(
            f"Generated {report.get('generated_at', '')} · By {report.get('generated_by', 'Faculty')} · "
            f"Roll: {report.get('student_roll_number') or 'Class Register'}",
            st["subtitle"],
        )
    )

    story.append(Paragraph("Summary & Evidence", st["h2"]))
    story.append(Paragraph(report.get("summary") or "No summary.", st["body"]))

    if report.get("recommendations"):
        story.append(Paragraph("Recommendations", st["h2"]))
        for line in str(report["recommendations"]).splitlines():
            if line.strip():
                story.append(Paragraph(line.strip(), st["body"]))

    courses = payload.get("courses") or []
    if courses:
        story.append(Paragraph("Course Breakdown", st["h2"]))
        rows = [["Code", "Subject", "CIE", "SEE", "Total %", "Grade", "Att %"]]
        for c in courses:
            rows.append(
                [
                    c.get("subject_code", ""),
                    Paragraph(str(c.get("subject_name", "")), st["small"]),
                    "-" if c.get("cie_marks") is None else f"{c['cie_marks']}/{c.get('cie_max')}",
                    "-" if c.get("see_marks") is None else f"{c['see_marks']}/{c.get('see_max')}",
                    "-" if c.get("percent") is None else f"{c['percent']}%",
                    c.get("grade") or "-",
                    "-" if c.get("attendance_percent") is None else f"{c['attendance_percent']}%",
                ]
            )
        story.append(_styled_table(rows, [22 * mm, 56 * mm, 19 * mm, 19 * mm, 18 * mm, 15 * mm, 17 * mm]))

    students = payload.get("students") or []
    if students:
        story.append(Paragraph("Class Register", st["h2"]))
        rows = [["Roll", "Student", "Level", "Avg %", "Att %", "Below Pass"]]
        for s in students[:65]:
            rows.append(
                [
                    s.get("roll_number", ""),
                    Paragraph(str(s.get("full_name", "")), st["small"]),
                    BAND_LABELS.get(s.get("attention_level", ""), s.get("attention_level", "")),
                    "-" if s.get("average_percent") is None else f"{s['average_percent']}%",
                    "-" if s.get("attendance_percent") is None else f"{s['attendance_percent']}%",
                    ", ".join(s.get("failed_courses") or []) or "none",
                ]
            )
        story.append(_styled_table(rows, [26 * mm, 44 * mm, 22 * mm, 16 * mm, 16 * mm, 42 * mm]))

    story.append(Spacer(1, 8 * mm))
    story.append(
        Paragraph(
            "AXIOM · Evidence-backed deterministic assessment & intervention platform (KITS CSE).",
            st["small"],
        )
    )
    doc.build(story)
    return buf.getvalue()


def render_classroom_follow_up_pdf(classroom: dict, report: dict) -> bytes:
    """Render a classroom weekly FollowUpReport dict and its stored evidence payload."""
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"AXIOM Classroom Follow-Up · {classroom.get('subject_code', '')}",
    )
    st = _styles()
    story: list[Any] = []
    payload = report.get("payload") or {}

    story.append(
        Paragraph(
            f"AXIOM CLASSROOM FOLLOW-UP · {classroom.get('subject_code', '')} SECTION {classroom.get('section', '')}",
            st["eyebrow"],
        )
    )
    story.append(
        Paragraph(
            f"{classroom.get('subject_name', 'Classroom')} — {report.get('period', 'Weekly Report')}",
            st["title"],
        )
    )
    story.append(
        Paragraph(
            f"Generated {report.get('generated_at', '')} · Cohort size: {payload.get('cohort_size', 0)} · "
            f"Mode: {payload.get('mode', 'deterministic')}",
            st["subtitle"],
        )
    )

    story.append(Paragraph("Weekly Executive Summary", st["h2"]))
    story.append(Paragraph(report.get("summary") or "", st["body"]))

    dist = payload.get("distribution") or {}
    base_prog = payload.get("progress_since_baseline") or {}
    tasks = payload.get("weekly_task_progress") or {}
    kpi_rows = [
        ["Metric", "Value", "Detail"],
        [
            "Band distribution",
            f"CRITICAL={dist.get('CRITICAL', 0)} / REGULAR={dist.get('REGULAR', 0)}",
            f"WATCH={dist.get('WATCH', 0)}, INSUFFICIENT={dist.get('INSUFFICIENT_DATA', 0)}",
        ],
        [
            "Average current score",
            f"{payload['average_score']}%" if payload.get("average_score") is not None else "n/a",
            f"{payload.get('classified_count', 0)} students classified",
        ],
        [
            "Progress since baseline",
            f"{base_prog['average_change_points']:+.1f} pts"
            if base_prog.get("average_change_points") is not None
            else "n/a",
            f"{base_prog.get('students_with_baseline', 0)} student(s) with baseline",
        ],
        [
            "Weekly study tasks",
            f"{tasks.get('done_or_recovered', 0)} completed",
            f"{tasks.get('missed', 0)} missed, {tasks.get('pending', 0)} pending",
        ],
    ]
    story.append(_styled_table(kpi_rows, [45 * mm, 45 * mm, 78 * mm]))

    improvements = [*(payload.get("topic_improvement") or []), *(payload.get("unit_improvement") or [])]
    if improvements:
        story.append(Paragraph("Topic & Unit Before / After Improvement", st["h2"]))
        imp_rows = [["Roll", "Kind", "Focus", "Before %", "After %", "Gap Closed"]]
        for r in improvements[:40]:
            imp_rows.append(
                [
                    r.get("roll_number", ""),
                    r.get("kind", ""),
                    Paragraph(str(r.get("focus", "")), st["small"]),
                    f"{r.get('before_percent', '')}%",
                    f"{r.get('after_percent', '')}%",
                    "Yes" if r.get("gap_closed") else "Not yet",
                ]
            )
        story.append(_styled_table(imp_rows, [26 * mm, 18 * mm, 56 * mm, 22 * mm, 22 * mm, 24 * mm]))

    remaining = payload.get("remaining_weak_areas") or []
    if remaining:
        story.append(Paragraph("Remaining Weak Areas", st["h2"]))
        rem_rows = [["Roll", "Level", "Focus", "Latest Score %"]]
        for w in remaining[:40]:
            rem_rows.append(
                [
                    w.get("roll_number", ""),
                    w.get("kind", ""),
                    Paragraph(str(w.get("focus", "")), st["small"]),
                    f"{w.get('latest_percent', '')}%",
                ]
            )
        story.append(_styled_table(rem_rows, [28 * mm, 22 * mm, 88 * mm, 30 * mm]))

    story.append(Spacer(1, 8 * mm))
    story.append(
        Paragraph(
            payload.get("mode_reason")
            or "Generated deterministically from stored classroom evidence.",
            st["small"],
        )
    )
    doc.build(story)
    return buf.getvalue()
