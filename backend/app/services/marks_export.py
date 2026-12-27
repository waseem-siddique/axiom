"""Build a downloadable classroom marks sheet that can be uploaded back."""
from __future__ import annotations

import csv
import io
from decimal import Decimal

from app.models import AssessmentType

MARKS_BASE_HEADERS = ("Roll Number", "Full Name", "Subject Code", "Subject Name", "Term")
ASSESSMENT_LABELS = {
    AssessmentType.BASELINE: "Baseline",
    AssessmentType.MID_1: "Mid 1",
    AssessmentType.MID_2: "Mid 2",
    AssessmentType.ASSIGNMENT: "Assignment",
    AssessmentType.VIVA: "Viva",
    AssessmentType.END_SEMESTER: "End Sem",
    AssessmentType.LAB_INTERNAL_EXAM: "Internal Lab",
    AssessmentType.LAB_EXTERNAL_EXAM: "External Lab",
    AssessmentType.LAB_WRITEUP: "Writeup",
    AssessmentType.LAB_REPORT: "Lab Report",
    AssessmentType.LAB_VIVA: "Lab Viva",
    AssessmentType.DRAWING_DAY_TO_DAY: "Day to Day",
    AssessmentType.PROJECT_REVIEW: "Project Review",
    AssessmentType.PROJECT_GUIDE: "Project Guide",
    AssessmentType.PROJECT_EXTERNAL: "Project External",
}


def assessment_columns(scheme) -> list[tuple[str, AssessmentType, Decimal]]:
    """Return Baseline plus every component valid for this subject's scheme."""
    columns: list[tuple[str, AssessmentType, Decimal]] = [
        ("Baseline", AssessmentType.BASELINE, Decimal("100")),
    ]
    if scheme is None:
        return columns
    seen = {AssessmentType.BASELINE}
    for component in scheme.components:
        if component.assessment_type in seen:
            continue
        seen.add(component.assessment_type)
        label = ASSESSMENT_LABELS.get(component.assessment_type, component.name)
        columns.append((label, component.assessment_type, Decimal(str(component.max_marks))))
    return columns


def _mark_text(value: Decimal) -> str:
    quantized = value.quantize(Decimal("0.01"))
    text = format(quantized, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def build_marks_sheet(
    *,
    classroom_id,
    subject_code: str,
    subject_name: str,
    term: str,
    students: list[tuple[str, str, object]],
    scheme,
    existing_marks: dict[
        tuple[object, AssessmentType], Decimal | tuple[Decimal, Decimal | None]
    ] | None = None,
) -> tuple[list[str], list[list[str]]]:
    """Return wide-format headers and each student's recorded marks.

    Existing recorded marks are kept as they are (scaled to the sheet's maximum
    when the original maximum differs). Any mark that has not been entered is
    left blank so the sheet is an honest, editable template rather than a set
    of invented values.
    """
    columns = assessment_columns(scheme)
    headers = [*MARKS_BASE_HEADERS, *(label for label, _assessment, _max in columns)]
    existing_marks = existing_marks or {}
    rows: list[list[str]] = []
    for roll_number, full_name, student_id in students:
        row = [str(roll_number), str(full_name), subject_code, subject_name, term]
        for _label, assessment_type, max_marks in columns:
            stored = existing_marks.get((student_id, assessment_type))
            if stored is None:
                row.append("")
                continue
            if isinstance(stored, tuple):
                stored_marks, stored_max = stored
            else:
                stored_marks, stored_max = stored, None
            mark = Decimal(str(stored_marks))
            if stored_max is not None and Decimal(str(stored_max)) > 0:
                mark = mark * max_marks / Decimal(str(stored_max))
            mark = min(max(mark, Decimal("0")), max_marks).quantize(Decimal("0.01"))
            row.append(_mark_text(mark))
        rows.append(row)
    return headers, rows


def render_csv(headers: list[str], rows: list[list[str]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8-sig")


def render_xlsx(headers: list[str], rows: list[list[str]]) -> bytes:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Marks"
    sheet.append(headers)
    for row in rows:
        values = []
        for index, value in enumerate(row):
            if index >= len(MARKS_BASE_HEADERS):
                try:
                    values.append(float(value))
                except (TypeError, ValueError):
                    values.append(value)
            else:
                values.append(value)
        sheet.append(values)
    buffer = io.BytesIO()
    workbook.save(buffer)
    workbook.close()
    return buffer.getvalue()
