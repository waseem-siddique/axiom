"""Module 3 - CSV/XLSX import with column mapping and row-level validation.

The faculty file is read once, mapped column by column, checked row by row, and
only then written. Every rejected row keeps its original values in import_issues
so the faculty member can fix the file and upload it again.
"""
from __future__ import annotations

import csv
import io
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AcademicRecord, AcademicTerm, AssessmentType, AttendanceRecord, ImportBatch, ImportIssue,
    ImportKind, ImportStatus, IssueType, QualityStatus, StudentProfile, Subject, User,
)
from app.services.faculty_scope import student_ids
from app.services.analysis import recompute_for_students
from app.services.assessment import scheme_for

MAX_ROWS = 5000

FIELD_ALIASES: dict[str, list[str]] = {
    "roll_number": [
        "roll", "rollno", "roll number", "roll_number", "rollnumber", "regno", "reg no",
        "registration number", "regd no", "hall ticket", "htno", "ht no", "student roll",
        "student id", "roll no.",
    ],
    "subject_code": [
        "subject code", "subject_code", "course code", "course_code", "code", "sub code",
        "subject cd",
    ],
    "subject_name": ["subject name", "subject_name", "subject", "course", "course title", "subject title"],
    "term": ["term", "semester", "sem", "term name"],
    "assessment": [
        "assessment", "assessment type", "assessment_type", "exam", "exam type", "component",
        "component type", "test",
    ],
    "marks": ["marks", "mark", "score", "obtained marks", "marks obtained", "secured", "secured marks", "total"],
    "max_marks": ["max marks", "max_marks", "maximum marks", "out of", "outoff", "total marks"],
    "attendance_percent": ["attendance", "attendance %", "attendance percent", "attendance_percent", "attendance percentage"],
    "conducted": ["conducted", "classes conducted", "total classes", "held", "classes held"],
    "attended": ["attended", "classes attended", "present", "classes present"],
}

REQUIRED = {
    ImportKind.MARKS: ["roll_number", "assessment", "marks"],
    ImportKind.ATTENDANCE: ["roll_number"],
}

ASSESSMENT_ALIASES: dict[str, AssessmentType] = {
    "baseline": AssessmentType.BASELINE, "baseline test": AssessmentType.BASELINE,
    "diagnostic baseline": AssessmentType.BASELINE,
    "mid1": AssessmentType.MID_1, "mid 1": AssessmentType.MID_1, "mid-1": AssessmentType.MID_1,
    "midterm1": AssessmentType.MID_1, "mid term 1": AssessmentType.MID_1, "i mid": AssessmentType.MID_1,
    "first mid": AssessmentType.MID_1, "internal 1": AssessmentType.MID_1, "mid_1": AssessmentType.MID_1,
    "mid2": AssessmentType.MID_2, "mid 2": AssessmentType.MID_2, "mid-2": AssessmentType.MID_2,
    "midterm2": AssessmentType.MID_2, "mid term 2": AssessmentType.MID_2, "ii mid": AssessmentType.MID_2,
    "second mid": AssessmentType.MID_2, "internal 2": AssessmentType.MID_2, "mid_2": AssessmentType.MID_2,
    "assignment": AssessmentType.ASSIGNMENT, "assignments": AssessmentType.ASSIGNMENT,
    "viva": AssessmentType.VIVA, "viva voce": AssessmentType.VIVA, "quiz": AssessmentType.QUIZ,
    "end sem": AssessmentType.END_SEMESTER, "end semester": AssessmentType.END_SEMESTER,
    "semester end": AssessmentType.END_SEMESTER, "see": AssessmentType.END_SEMESTER,
    "external": AssessmentType.END_SEMESTER, "end exam": AssessmentType.END_SEMESTER,
    "end_sem": AssessmentType.END_SEMESTER, "end semester exam": AssessmentType.END_SEMESTER,
    "internal lab": AssessmentType.LAB_INTERNAL_EXAM, "lab internal": AssessmentType.LAB_INTERNAL_EXAM,
    "internal lab exam": AssessmentType.LAB_INTERNAL_EXAM, "lab_internal": AssessmentType.LAB_INTERNAL_EXAM,
    "external lab": AssessmentType.LAB_EXTERNAL_EXAM, "lab external": AssessmentType.LAB_EXTERNAL_EXAM,
    "external lab exam": AssessmentType.LAB_EXTERNAL_EXAM, "lab_external": AssessmentType.LAB_EXTERNAL_EXAM,
    "writeup": AssessmentType.LAB_WRITEUP, "write up": AssessmentType.LAB_WRITEUP,
    "lab writeup": AssessmentType.LAB_WRITEUP, "record": AssessmentType.LAB_WRITEUP,
    "lab report": AssessmentType.LAB_REPORT, "report": AssessmentType.LAB_REPORT,
    "lab viva": AssessmentType.LAB_VIVA,
    "day to day": AssessmentType.DRAWING_DAY_TO_DAY, "day-to-day": AssessmentType.DRAWING_DAY_TO_DAY,
    "project review": AssessmentType.PROJECT_REVIEW, "review": AssessmentType.PROJECT_REVIEW,
    "project guide": AssessmentType.PROJECT_GUIDE, "guide": AssessmentType.PROJECT_GUIDE,
    "project external": AssessmentType.PROJECT_EXTERNAL,
}


FIELD_LABELS = {
    "roll_number": "Roll number",
    "subject_code": "Subject code",
    "subject_name": "Subject name",
    "term": "Term",
    "assessment": "Assessment",
    "marks": "Marks",
    "max_marks": "Max marks",
    "attendance_percent": "Attendance %",
    "conducted": "Classes conducted",
    "attended": "Classes attended",
}

# Values a faculty sheet uses for a student who did not sit the paper.
ABSENT_MARKERS = {"ab", "abs", "absent", "a", "na", "n/a", "x", "-", "--", "nil", "ne"}


class ImportError_(Exception):
    """Raised when the file itself cannot be used (wrong type, no rows, missing columns)."""


def normalize(text: str) -> str:
    text = (text or "").strip().lower()
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[^a-z0-9%._ -]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _header_keys(value: str) -> set[str]:
    """Header spellings to compare: 'Roll No.' and 'roll_number' match."""
    key = normalize(value)
    if not key:
        return set()
    loose = re.sub(r"[._-]+", " ", key)
    loose = re.sub(r"\s+", " ", loose).strip()
    return {key, loose}


def read_table(filename: str, data: bytes, *, preferred_headers: set[str] | None = None) -> tuple[list[str], list[list[str]], str]:
    name = (filename or "").lower()
    preferred_keys: set[str] = set()
    if preferred_headers:
        for header in preferred_headers:
            preferred_keys |= _header_keys(header)
    if name.endswith((".xlsx", ".xlsm")):
        try:
            from openpyxl import load_workbook
        except ImportError as exc:  # pragma: no cover - dependency is in requirements
            raise ImportError_("Reading .xlsx needs the openpyxl package on the server.") from exc
        try:
            workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception as exc:
            raise ImportError_("That file could not be opened as an Excel workbook.") from exc
        sheet = None
        if preferred_keys:
            best_name = None
            best_hits = 0
            fallback_name = None
            for candidate in workbook.sheetnames[:12]:
                probe = workbook[candidate]
                max_col = min(probe.max_column or 256, 256)
                probe_rows = [
                    [_cell(value) for value in row]
                    for row in probe.iter_rows(values_only=True, max_row=15, max_col=max_col)
                ]
                filled = sum(1 for row in probe_rows if any(row))
                if filled < 2:
                    continue
                if fallback_name is None:
                    fallback_name = candidate
                hits = sum(
                    1 for row in probe_rows for value in row
                    if value and (_header_keys(value) & preferred_keys)
                )
                if hits > best_hits:
                    best_hits = hits
                    best_name = candidate
            sheet = workbook[best_name or fallback_name or workbook.sheetnames[0]]
        else:
            for candidate in workbook.sheetnames:
                probe = workbook[candidate]
                filled = 0
                for row in probe.iter_rows(values_only=True, max_row=15):
                    if any(_cell(value) for value in row):
                        filled += 1
                if filled >= 2:
                    sheet = probe
                    break
            if sheet is None:
                sheet = workbook[workbook.sheetnames[0]]
        try:
            if preferred_headers and (sheet.max_row or 0) > MAX_ROWS + 12:
                raise ImportError_(f"Split this workbook into files of {MAX_ROWS} data rows or fewer.")
            if preferred_headers and (sheet.max_column or 0) > 256:
                raise ImportError_("This sheet has too many columns. Save just the roll column as CSV.")
            options = {"max_row": MAX_ROWS + 13, "max_col": min(sheet.max_column or 256, 256)} if preferred_headers else {}
            raw_rows = [[_cell(value) for value in row] for row in sheet.iter_rows(values_only=True, **options)]
        finally:
            workbook.close()
        file_type = "XLSX"
    elif name.endswith(".xls"):
        raise ImportError_("Old .xls files are not supported. Save the sheet as .xlsx or CSV and upload again.")
    else:
        if data.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = data.decode("utf-16", errors="replace")
        else:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("latin-1", errors="replace")
        if "\x00" in text:
            text = text.replace("\x00", "")
        sample = text[:8000]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        raw_rows = [[_cell(value) for value in row] for row in csv.reader(io.StringIO(text), dialect)]
        file_type = "CSV"

    rows = [row for row in raw_rows if any(cell for cell in row)]
    if not rows:
        raise ImportError_("The file has no rows in it.")
    header_index = next(
        (i for i, row in enumerate(rows[:12]) if preferred_keys and any(_header_keys(cell) & preferred_keys for cell in row)),
        _find_header_row(rows),
    )
    headers = [cell.strip() for cell in rows[header_index]]
    # A merged title cell leaves the first columns unnamed. Name them so the
    # mapping screen has something to show and nothing is silently dropped.
    headers = [
        (header if header else f"Column {index + 1}") for index, header in enumerate(headers)
    ]
    body = [row for row in rows[header_index + 1 :] if any(cell for cell in row)]
    if not body:
        raise ImportError_("The file has a header row but no data rows. Fill in at least one row and upload again.")
    if len(body) > MAX_ROWS:
        raise ImportError_(f"This file has {len(body)} rows. Split it into files of {MAX_ROWS} rows or fewer.")
    return headers, body, file_type


def _header_score(row: list[str]) -> int:
    """How much a row looks like a header: known names, not numbers, not prose."""
    score = 0
    for cell in row:
        key = normalize(cell)
        if not key:
            continue
        if any(key == field or key in aliases for field, aliases in FIELD_ALIASES.items()):
            score += 3
        elif assessment_for_header(key) is not None:
            score += 3
        elif key.replace(".", "").isdigit():
            score -= 2
        elif len(key.split()) <= 4:
            score += 1
        else:
            score -= 1
    return score


def _find_header_row(rows: list[list[str]]) -> int:
    """The header is the row above the data, which is not always row one.

    Faculty sheets often start with a title, a term name or a blank row. The row
    that names the most known columns wins, with the earliest row breaking a tie,
    so a table without recognisable headers still reads from its first row.
    """
    best_index = 0
    best_score = -99
    for index, row in enumerate(rows[:12]):
        filled = sum(1 for cell in row if cell)
        if filled < 2:
            continue
        score = _header_score(row)
        if score > best_score:
            best_score = score
            best_index = index
    return best_index


CODE_LIKE = re.compile(r"^\d{2}[A-Z0-9]{6,}$")


def assessment_for_header(key: str) -> AssessmentType | None:
    """Read a column header as an assessment name, for sheets with one column per exam.

    Faculty sheets are often wide: Roll, Name, Subject, Mid 1, Mid 2, Assignment,
    End Sem. Each of those columns is marks for one component, so the header itself
    is the assessment. A header like "Mid 1 marks" is the same thing with a suffix.
    """
    if not key:
        return None
    direct = ASSESSMENT_ALIASES.get(key)
    if direct is not None:
        return direct
    for suffix in (" marks", " mark", " score", " obtained", " total", " out of 30", " out of 20"):
        if key.endswith(suffix):
            trimmed = ASSESSMENT_ALIASES.get(key[: -len(suffix)].strip())
            if trimmed is not None:
                return trimmed
    return None


def suggest_mapping(headers: list[str], samples: list[list[str]] | None = None) -> dict[str, str]:
    """Guess what each column is. The faculty member can correct every guess."""
    mapping: dict[str, str] = {}
    used: set[str] = set()
    samples = samples or []
    for header in headers:
        key = normalize(header)
        assessment = assessment_for_header(key)
        if assessment is not None:
            mapping[header] = f"assessment:{assessment.value}"
            continue
        field_name = ""
        for field_key, aliases in FIELD_ALIASES.items():
            if field_key in used:
                continue
            if key == field_key or key in aliases:
                field_name = field_key
                break
        if not field_name:
            for field_key, aliases in FIELD_ALIASES.items():
                if field_key in used:
                    continue
                if any(alias in key for alias in aliases if len(alias) > 3):
                    field_name = field_key
                    break
        # A column called "subject" may hold either a code or a title. The values decide.
        if field_name in ("subject_name", "subject_code") and samples:
            column = headers.index(header)
            values = [row[column].strip() for row in samples if column < len(row) and row[column].strip()]
            if values and sum(1 for value in values if CODE_LIKE.match(value.replace(" ", "").upper())) >= max(1, len(values) // 2):
                field_name = "subject_code"
            elif values:
                field_name = "subject_name"
        if field_name:
            used.add(field_name)
        mapping[header] = field_name
    return mapping


def mapping_notes(headers: list[str], mapping: dict[str, str], samples: list[list[str]] | None = None) -> list[dict]:
    """Say, column by column, what AXIOM thinks it is reading and why."""
    samples = samples or []
    notes: list[dict] = []
    for header in headers:
        field_name = mapping.get(header, "")
        column = headers.index(header)
        values = [row[column] for row in samples if column < len(row) and row[column].strip()][:3]
        if field_name.startswith("assessment:"):
            code = field_name.split(":", 1)[1]
            notes.append(
                {
                    "column": header,
                    "field": field_name,
                    "label": f"{code.replace('_', ' ').title()} marks",
                    "why": "the column header is an assessment name, so each row here is a mark for it",
                    "examples": values,
                }
            )
        elif field_name:
            notes.append(
                {
                    "column": header,
                    "field": field_name,
                    "label": FIELD_LABELS.get(field_name, field_name.replace("_", " ").title()),
                    "why": f"the header reads as {FIELD_LABELS.get(field_name, field_name)}",
                    "examples": values,
                }
            )
        else:
            notes.append(
                {
                    "column": header,
                    "field": "",
                    "label": "Not read",
                    "why": "no field matched this header, so the column is left out of the import",
                    "examples": values,
                }
            )
    return notes


def inspect_file(filename: str, data: bytes) -> dict:
    headers, body, file_type = read_table(filename, data)
    sample = [
        {header: row[index] if index < len(row) else "" for index, header in enumerate(headers)}
        for row in body[:8]
    ]
    guessed = suggest_mapping(headers, body[:8])
    wide = any(value.startswith("assessment:") for value in guessed.values())
    return {
        "file_type": file_type,
        "columns": headers,
        "row_count": len(body),
        "sample_rows": sample,
        "suggested_mapping": guessed,
        "fields": list(FIELD_ALIASES.keys()),
        "assessment_columns": {
            header: value.split(":", 1)[1] for header, value in guessed.items() if value.startswith("assessment:")
        },
        "layout": "one column per assessment" if wide else "one row per assessment",
        "mapping_notes": mapping_notes(headers, guessed, body[:8]),
    }


def normalize_roll(value: str) -> str:
    """Roll numbers survive Excel: spaces, hyphens and a trailing .0 are noise."""
    text = (value or "").strip().upper()
    text = re.sub(r"\.0+$", "", text)
    return re.sub(r"[^A-Z0-9]", "", text)


def normalize_code(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (value or "").strip().upper())


def _is_absent(text: str) -> bool:
    return (text or "").strip().lower() in ABSENT_MARKERS


def _parse_marks(text: str) -> tuple[Decimal | None, Decimal | None, str | None]:
    """Read a marks cell the way faculty write it: 18, 18/20, 18 out of 20, 18 (20)."""
    raw = (text or "").strip()
    if not raw:
        return None, None, "empty"
    if raw.endswith("%"):
        return None, None, f"'{raw}' is a percentage, not marks out of a total"
    cleaned = raw.replace(",", ".").replace(" ", " ")
    stated_max: Decimal | None = None
    match = re.match(r"^(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)$", cleaned)
    if match:
        return Decimal(match.group(1)), Decimal(match.group(2)), None
    match = re.match(r"^(\d+(?:\.\d+)?)\s*(?:out\s*of|of|/)\s*(\d+(?:\.\d+)?)$", cleaned, re.I)
    if match:
        return Decimal(match.group(1)), Decimal(match.group(2)), None
    match = re.match(r"^(\d+(?:\.\d+)?)\s*\(\s*(\d+(?:\.\d+)?)\s*\)$", cleaned)
    if match:
        return Decimal(match.group(1)), Decimal(match.group(2)), None
    number = _decimal(cleaned)
    if number is None:
        return None, None, f"'{raw}' is not a number"
    return number, stated_max, None


def _clean_mapping(
    headers: list[str], mapping: dict[str, str] | None
) -> tuple[dict[str, str], dict[str, AssessmentType], list[str]]:
    """Split the mapping into plain fields and one-column-per-assessment columns.

    A column mapped to the same field as another is an error rather than a silent
    last-one-wins, because that is how a whole term's marks get filed under the
    wrong component.
    """
    cleaned: dict[str, str] = {}
    assessment_columns: dict[str, AssessmentType] = {}
    problems: list[str] = []
    used: dict[str, str] = {}
    for header, raw in (mapping or {}).items():
        if header not in headers:
            continue
        value = str(raw or "").strip()
        if not value:
            continue
        if value.startswith("assessment:"):
            code = value.split(":", 1)[1].strip().upper()
            try:
                assessment_columns[header] = AssessmentType(code)
            except ValueError:
                problems.append(f"Column '{header}' names an unknown assessment ({code}).")
            continue
        if value not in FIELD_ALIASES:
            problems.append(f"Column '{header}' is mapped to '{value}', which is not a field AXIOM reads.")
            continue
        if value in used:
            problems.append(
                f"Both '{used[value]}' and '{header}' are mapped to {value}. Map one of them to nothing."
            )
            continue
        used[value] = header
        cleaned[header] = value
    return cleaned, assessment_columns, problems


def _find_subject(
    by_code: dict[str, Subject], by_name: dict[str, list[Subject]], code: str, name: str, semester: int
):
    """Match a subject on its code, then on an unambiguous tail, then on its name."""
    if code:
        hit = by_code.get(normalize_code(code))
        if hit is not None:
            return hit
        # A sheet that drops the regulation prefix (CS702 for 23CS28PC702) is common.
        needle = normalize_code(code)
        tail_hits = {
            id(subject): subject
            for key, subject in by_code.items()
            if key.endswith(needle) and len(needle) >= 4
        }
        if len(tail_hits) == 1:
            return next(iter(tail_hits.values()))
    if name:
        hits = by_name.get(normalize(name), [])
        current = [subject for subject in hits if subject.semester == semester]
        if len(current) == 1:
            return current[0]
        if not current and len(hits) == 1:
            return hits[0]
    return None


@dataclass
class RowOutcome:
    row_number: int
    status: str = "VALID"
    issue_type: str | None = None
    detail: str | None = None
    raw: dict = field(default_factory=dict)
    student_id: uuid.UUID | None = None
    subject_id: uuid.UUID | None = None
    assessment_type: AssessmentType | None = None
    marks: Decimal | None = None
    max_marks: Decimal | None = None
    attendance_percent: Decimal | None = None
    conducted: int | None = None
    attended: int | None = None
    term: str | None = None


def _reject(outcome: RowOutcome, issue: IssueType, detail: str) -> RowOutcome:
    outcome.status = "REJECTED"
    outcome.issue_type = issue.value
    outcome.detail = detail
    return outcome


def _warn(outcome: RowOutcome, issue: IssueType, detail: str) -> RowOutcome:
    if outcome.status != "REJECTED":
        outcome.status = "WARNING"
        outcome.issue_type = issue.value
        outcome.detail = detail
    return outcome


def _decimal(value: str) -> Decimal | None:
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None


def _fresh(base: RowOutcome) -> RowOutcome:
    """A new outcome for one assessment on a row that already passed the row checks."""
    item = RowOutcome(row_number=base.row_number, raw=dict(base.raw))
    item.student_id = base.student_id
    item.subject_id = base.subject_id
    item.term = base.term
    if base.status == "WARNING":
        item.status = "WARNING"
        item.issue_type = base.issue_type
        item.detail = base.detail
    return item


def _marks_outcomes(
    *,
    db: Session,
    row: list[str],
    cell,
    value_for,
    subject,
    term: str,
    schemes: dict,
    seen: set,
    existing_records: dict,
    assessment_columns: dict[str, AssessmentType],
    base: RowOutcome,
) -> list[RowOutcome]:
    """One outcome per assessment on this row: one, or one per marks column."""
    pairs: list[tuple[AssessmentType | None, str]] = []
    if assessment_columns:
        for header, assessment_type in assessment_columns.items():
            text = cell(header)
            if text.strip():
                pairs.append((assessment_type, text))
    else:
        pairs.append((None, value_for(row, "marks")))
    if not pairs:
        return [
            _reject(
                _fresh(base),
                IssueType.MISSING,
                "No marks in any of the assessment columns on this row",
            )
        ]

    valid_names = "baseline, mid 1, mid 2, assignment, viva, end sem, internal lab, external lab"
    produced: list[RowOutcome] = []
    for assessment_type, marks_text in pairs:
        outcome = _fresh(base)
        if assessment_type is None:
            raw_name = value_for(row, "assessment")
            assessment_type = ASSESSMENT_ALIASES.get(normalize(raw_name))
            if assessment_type is None:
                produced.append(
                    _reject(
                        outcome,
                        IssueType.UNKNOWN_COMPONENT,
                        f"Assessment '{raw_name}' is not one of {valid_names}",
                    )
                )
                continue
        outcome.assessment_type = assessment_type

        key = f"{subject.regulation}:{subject.course_type.value}"
        if key not in schemes:
            schemes[key] = scheme_for(db, subject.course_type, subject.regulation)
        scheme = schemes[key]
        component = None
        if scheme is not None:
            component = next(
                (item for item in scheme.components if item.assessment_type == assessment_type), None
            )
        is_baseline = assessment_type is AssessmentType.BASELINE
        if component is None and not is_baseline:
            valid = ", ".join(item.name for item in scheme.components) if scheme else "none"
            produced.append(
                _reject(
                    outcome,
                    IssueType.UNKNOWN_COMPONENT,
                    f"{assessment_type.value} does not apply to {subject.subject_code} "
                    f"({subject.course_type.value}). Valid components: {valid}",
                )
            )
            continue

        component_name = component.name if component is not None else "Baseline"
        if component is not None:
            component_max = Decimal(str(component.max_marks))
        else:
            provided_max = value_for(row, "max_marks").replace("%", "").strip()
            explicit_max = _decimal(provided_max) if provided_max else None
            _parsed_mark, stated_max, _parse_error = _parse_marks(marks_text)
            component_max = explicit_max or stated_max or Decimal("100")
            if component_max <= 0:
                produced.append(_reject(outcome, IssueType.OUT_OF_RANGE, "Baseline maximum marks must be positive"))
                continue
        if not marks_text.strip():
            produced.append(
                _reject(outcome, IssueType.MISSING, f"{component_name} is empty on this row")
            )
            continue
        if _is_absent(marks_text):
            outcome.marks = Decimal("0")
            outcome.max_marks = component_max
            _warn(outcome, IssueType.INVALID, f"Marked absent in {component_name}; stored as 0")
        else:
            marks, stated_max, error = _parse_marks(marks_text)
            if marks is None:
                produced.append(
                    _reject(
                        outcome,
                        IssueType.INVALID,
                        error or f"Marks '{marks_text}' cannot be read",
                    )
                )
                continue
            if component is not None and stated_max is not None and stated_max != component_max:
                _warn(
                    outcome,
                    IssueType.INVALID,
                    f"The file says {component_name} is out of {stated_max:g} but the scheme says "
                    f"{component_max:g}; the mark is read against {component_max:g}",
                )
            if marks < 0 or marks > component_max:
                produced.append(
                    _reject(
                        outcome,
                        IssueType.OUT_OF_RANGE,
                    f"Marks {marks:g} are outside 0 to {component_max:g} for {component_name}",
                    )
                )
                continue
            provided_max = value_for(row, "max_marks")
            if provided_max:
                provided = _decimal(provided_max.replace("%", ""))
                if component is not None and provided is not None and provided != component_max:
                    _warn(
                        outcome,
                        IssueType.INVALID,
                        f"File says max {provided:g} but {component_name} is out of {component_max:g}; "
                        f"using {component_max:g}",
                    )
            outcome.marks = marks
            outcome.max_marks = component_max

        percent_raw = value_for(row, "attendance_percent").replace("%", "").strip()
        if percent_raw:
            percent = _decimal(percent_raw)
            if percent is None or percent < 0 or percent > 100:
                _warn(
                    outcome,
                    IssueType.OUT_OF_RANGE,
                    f"Attendance {percent_raw} ignored; not a percentage",
                )
            else:
                outcome.attendance_percent = percent

        identity = (outcome.student_id, subject.id, assessment_type)
        if identity in seen:
            produced.append(
                _reject(
                    outcome,
                    IssueType.DUPLICATE,
                    "This student, subject and assessment appears twice in the file",
                )
            )
            continue
        seen.add(identity)
        if identity in existing_records:
            _warn(
                outcome,
                IssueType.DUPLICATE,
                "Marks already stored for this component; the file value replaces them",
            )
        produced.append(outcome)
    return produced


def run_import(
    db: Session,
    *,
    uploaded_by: uuid.UUID,
    filename: str,
    data: bytes,
    mapping: dict[str, str],
    term: str,
    kind: str,
    dry_run: bool = False,
    permitted_student_ids: set[uuid.UUID] | None = None,
    subject_id: uuid.UUID | None = None,
) -> dict:
    kind_enum = ImportKind.ATTENDANCE if str(kind).upper() == "ATTENDANCE" else ImportKind.MARKS
    headers, body, file_type = read_table(filename, data)

    cleaned_mapping, assessment_columns, problems = _clean_mapping(headers, mapping)
    if problems:
        raise ImportError_(" ".join(problems))
    mapped_fields = set(cleaned_mapping.values())
    required = list(REQUIRED[kind_enum])
    if kind_enum is ImportKind.MARKS and assessment_columns:
        # One column per assessment: the assessment and the mark come from the
        # column header, so those two fields are already satisfied.
        required = [name for name in required if name not in ("assessment", "marks")]
    missing = [name for name in required if name not in mapped_fields]
    if kind_enum is ImportKind.ATTENDANCE and not (
        {"conducted", "attended"} <= mapped_fields or "attendance_percent" in mapped_fields
    ):
        missing.append("conducted and attended, or attendance_percent")
    if kind_enum is ImportKind.MARKS and not assessment_columns and "assessment" not in mapped_fields:
        missing.append("assessment")
    if "subject_code" not in mapped_fields and "subject_name" not in mapped_fields:
        missing.append("subject_code")
    if missing:
        raise ImportError_(
            "Map these columns before importing: " + ", ".join(missing)
        )

    index_of = {header: index for index, header in enumerate(headers)}
    field_column = {field_name: header for header, field_name in cleaned_mapping.items()}

    def value_for(row: list[str], field_name: str) -> str:
        header = field_column.get(field_name)
        if header is None:
            return ""
        index = index_of[header]
        return row[index].strip() if index < len(row) else ""

    # Lookups
    permitted = (student_ids(uploaded_by) if permitted_student_ids is None else
                 select(StudentProfile.user_id).where(StudentProfile.user_id.in_(permitted_student_ids)))
    students_query = select(StudentProfile.roll_number, StudentProfile.user_id, StudentProfile.semester, StudentProfile.programme_id)
    if permitted_student_ids is None:
        students_query = students_query.where(StudentProfile.mentor_id == uploaded_by)
    else:
        students_query = students_query.where(StudentProfile.user_id.in_(permitted_student_ids))
    if not dry_run:
        students_query = students_query.order_by(StudentProfile.user_id).with_for_update(read=True)
    students = db.execute(students_query).all()
    student_by_roll = {normalize_roll(roll): (user_id, semester, programme_id) for roll, user_id, semester, programme_id in students}
    codes: dict[uuid.UUID, dict[str, Subject]] = {}
    names: dict[uuid.UUID, dict[str, list[Subject]]] = {}
    subject_query = select(Subject)
    if subject_id is not None:
        subject_query = subject_query.where(Subject.id == subject_id)
    for subject in db.scalars(subject_query):
        codes.setdefault(subject.programme_id, {})[normalize_code(subject.subject_code)] = subject
        names.setdefault(subject.programme_id, {}).setdefault(normalize(subject.subject_name), []).append(subject)

    schemes: dict[str, object] = {}
    existing_records = {
        (record.student_id, record.subject_id, record.assessment_type): record
        for record in db.scalars(select(AcademicRecord).where(AcademicRecord.term == term, AcademicRecord.student_id.in_(permitted))).all()
    }
    existing_attendance = {
        (record.student_id, record.subject_id): record
        for record in db.scalars(select(AttendanceRecord).where(AttendanceRecord.term == term, AttendanceRecord.student_id.in_(permitted))).all()
    }

    outcomes: list[RowOutcome] = []
    seen: set[tuple] = set()
    affected: set[uuid.UUID] = set()

    for offset, row in enumerate(body, start=1):
        row_number = offset
        raw = {header: (row[index] if index < len(row) else "") for index, header in enumerate(headers)}
        outcome = RowOutcome(row_number=row_number, raw=raw)

        roll = value_for(row, "roll_number").strip()
        if not roll:
            outcomes.append(_reject(outcome, IssueType.MISSING, "Roll number is empty"))
            continue
        student_hit = student_by_roll.get(normalize_roll(roll))
        if student_hit is None:
            outcomes.append(
                _reject(outcome, IssueType.UNKNOWN_STUDENT, f"Roll number {roll} is not on your student roster")
            )
            continue
        outcome.student_id, student_semester, programme_id = student_hit

        code = value_for(row, "subject_code").strip()
        name_value = value_for(row, "subject_name").strip()
        subject = _find_subject(codes.get(programme_id, {}), names.get(programme_id, {}), code, name_value, student_semester)
        if subject is None:
            label = code or name_value or "(empty)"
            outcomes.append(
                _reject(outcome, IssueType.UNKNOWN_SUBJECT, f"Subject {label} does not uniquely match any R23 subject in the student's branch")
            )
            continue
        outcome.subject_id = subject.id

        row_term = value_for(row, "term").strip() or term
        if row_term != term:
            _warn(
                outcome,
                IssueType.STALE,
                f"Row says term {row_term}; it will be stored under {term}",
            )
        outcome.term = term

        if student_semester and subject.semester != student_semester:
            _warn(
                outcome,
                IssueType.INVALID,
                f"{subject.subject_code} is a semester {subject.semester} subject but the student is in semester {student_semester}",
            )

        if kind_enum is ImportKind.ATTENDANCE:
            conducted_raw = value_for(row, "conducted")
            attended_raw = value_for(row, "attended")
            percent_raw = value_for(row, "attendance_percent").replace("%", "").strip()
            if conducted_raw or attended_raw:
                try:
                    conducted = int(float(conducted_raw))
                    attended = int(float(attended_raw))
                except ValueError:
                    outcomes.append(_reject(outcome, IssueType.INVALID, "Conducted and attended classes must be whole numbers"))
                    continue
                if conducted < 0 or attended < 0:
                    outcomes.append(_reject(outcome, IssueType.OUT_OF_RANGE, "Attendance counts cannot be negative"))
                    continue
                if attended > conducted:
                    outcomes.append(
                        _reject(outcome, IssueType.OUT_OF_RANGE, f"Attended ({attended}) is more than conducted ({conducted})")
                    )
                    continue
                outcome.conducted = conducted
                outcome.attended = attended
            elif percent_raw:
                percent = _decimal(percent_raw)
                if percent is None or percent < 0 or percent > 100:
                    outcomes.append(_reject(outcome, IssueType.OUT_OF_RANGE, f"Attendance {percent_raw} is not a percentage between 0 and 100"))
                    continue
                outcome.conducted = 100
                outcome.attended = int(round(float(percent)))
            else:
                outcomes.append(_reject(outcome, IssueType.MISSING, "No conducted/attended or attendance percent on this row"))
                continue
        else:
            produced = _marks_outcomes(
                db=db,
                row=row,
                cell=lambda header: (row[index_of[header]].strip() if header in index_of and index_of[header] < len(row) else ""),
                value_for=value_for,
                subject=subject,
                term=term,
                schemes=schemes,
                seen=seen,
                existing_records=existing_records,
                assessment_columns=assessment_columns,
                base=outcome,
            )
            for item in produced:
                if item.student_id:
                    affected.add(item.student_id)
                outcomes.append(item)
            continue

        if outcome.student_id:
            affected.add(outcome.student_id)
        outcomes.append(outcome)

    valid = [item for item in outcomes if item.status in ("VALID", "WARNING")]
    rejected = [item for item in outcomes if item.status == "REJECTED"]
    warnings = [item for item in outcomes if item.status == "WARNING"]
    status = ImportStatus.VALIDATED
    if not valid:
        status = ImportStatus.FAILED
    elif rejected:
        status = ImportStatus.PARTIAL

    batch_id = None
    if not dry_run:
        batch = ImportBatch(
            uploaded_by=uploaded_by,
            original_filename=filename,
            file_type=file_type,
            kind=kind_enum,
            term=term,
            status=status,
            column_mapping={
                **cleaned_mapping,
                **{header: f"assessment:{atype.value}" for header, atype in assessment_columns.items()},
            },
            total_rows=len(outcomes),
            valid_rows=len(valid),
            warning_rows=len(warnings),
            rejected_rows=len(rejected),
            completed_at=datetime.now(timezone.utc),
        )
        db.add(batch)
        db.flush()
        batch_id = batch.id

        now = datetime.now(timezone.utc)
        for outcome in valid:
            if kind_enum is ImportKind.ATTENDANCE:
                record = existing_attendance.get((outcome.student_id, outcome.subject_id))
                if record is None:
                    record = AttendanceRecord(
                        student_id=outcome.student_id,
                        subject_id=outcome.subject_id,
                        term=term,
                    )
                    db.add(record)
                    existing_attendance[(outcome.student_id, outcome.subject_id)] = record
                record.conducted_classes = outcome.conducted or 0
                record.attended_classes = outcome.attended or 0
                record.source_file_id = batch.id
                record.captured_at = now
            else:
                identity = (outcome.student_id, outcome.subject_id, outcome.assessment_type)
                record = existing_records.get(identity)
                if record is None:
                    record = AcademicRecord(
                        student_id=outcome.student_id,
                        subject_id=outcome.subject_id,
                        term=term,
                        assessment_type=outcome.assessment_type,
                    )
                    db.add(record)
                    existing_records[identity] = record
                record.marks = outcome.marks
                record.max_marks = outcome.max_marks
                record.source_file_id = batch.id
                record.captured_at = now
                record.quality_status = (
                    QualityStatus.WARNING if outcome.status == "WARNING" else QualityStatus.VALID
                )
                if outcome.attendance_percent is not None:
                    record.attendance_percent = outcome.attendance_percent

        for outcome in outcomes:
            if outcome.status == "VALID":
                continue
            db.add(
                ImportIssue(
                    batch_id=batch.id,
                    row_number=outcome.row_number,
                    issue_type=IssueType(outcome.issue_type or IssueType.INVALID.value),
                    issue_detail=outcome.detail or "",
                    raw_row=outcome.raw,
                )
            )
        db.commit()

        if affected:
            recompute_for_students(db, sorted(affected), term)

    return {
        "batch_id": str(batch_id) if batch_id else None,
        "status": status.value,
        "kind": kind_enum.value,
        "term": term,
        "file_type": file_type,
        "layout": "one column per assessment" if assessment_columns else "one row per assessment",
        "column_mapping": cleaned_mapping,
        "assessment_columns": {
            header: assessment_type.value for header, assessment_type in assessment_columns.items()
        },
        "dry_run": dry_run,
        "total_rows": len(outcomes),
        "valid_rows": len(valid),
        "warning_rows": len(warnings),
        "rejected_rows": len(rejected),
        "affected_students": len(affected),
        "issues": [
            {
                "row_number": item.row_number,
                "issue_type": item.issue_type,
                "detail": item.detail,
                "status": item.status,
                "raw": item.raw,
            }
            for item in outcomes
            if item.status != "VALID"
        ][:200],
        "preview": [
            {
                "row_number": item.row_number,
                "student_id": str(item.student_id),
                "subject_id": str(item.subject_id),
                "assessment_type": item.assessment_type.value if item.assessment_type else None,
                "marks": float(item.marks) if item.marks is not None else None,
                "max_marks": float(item.max_marks) if item.max_marks is not None else None,
            }
            for item in valid[:10]
        ],
    }


def list_batches(db: Session, faculty_id: uuid.UUID, limit: int = 20) -> list[dict]:
    rows = db.execute(
        select(ImportBatch, User)
        .join(User, User.id == ImportBatch.uploaded_by)
        .where(ImportBatch.uploaded_by == faculty_id)
        .order_by(ImportBatch.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": str(batch.id),
            "filename": batch.original_filename,
            "file_type": batch.file_type,
            "kind": batch.kind.value,
            "term": batch.term,
            "status": batch.status.value,
            "uploaded_by": user.full_name,
            "created_at": batch.created_at.isoformat() if batch.created_at else None,
            "total_rows": batch.total_rows,
            "valid_rows": batch.valid_rows,
            "warning_rows": batch.warning_rows,
            "rejected_rows": batch.rejected_rows,
        }
        for batch, user in rows
    ]
