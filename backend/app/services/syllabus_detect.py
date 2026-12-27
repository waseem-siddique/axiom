"""Detect R23 subject codes and semesters from an uploaded syllabus PDF.

Faculty upload a syllabus when creating a classroom. AXIOM reads the PDF text,
finds course codes that exist in the R23 catalogue, and reports the matching
subject(s) and semester(s). When the PDF contains several subjects or
semesters the caller asks the faculty member to choose; when one subject is
found its semester and academic term are determined automatically.
"""
from __future__ import annotations

import re
from io import BytesIO

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import AcademicTerm, Department, Programme, Subject
from app.services import ai_progress
from app.services.rag import _extract_pdf_pages, extract_pdf_page_text, sanitize_text

_CODE_TOKEN_RE = re.compile(r"(?<![A-Z0-9])([A-Z0-9]{6,14})(?![A-Z0-9])")
_SEMESTER_PATTERNS = (
    re.compile(r"\bsemester\s*[-:.#]?\s*(VIII|VII|VI|V|IV|III|II|I|[1-8])\b", re.IGNORECASE),
    re.compile(r"\b(VIII|VII|VI|V|IV|III|II|I|[1-8])\s*(?:st|nd|rd|th)?\s*semester\b", re.IGNORECASE),
)
_ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8}


def _normalize_code(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


def _semester_value(token: str) -> int | None:
    token = token.strip().upper()
    if token.isdigit():
        value = int(token)
        return value if 1 <= value <= 8 else None
    return _ROMAN.get(token)


def _explicit_semesters(text: str) -> list[int]:
    found: set[int] = set()
    for pattern in _SEMESTER_PATTERNS:
        for match in pattern.finditer(text):
            value = _semester_value(match.group(1))
            if value is not None:
                found.add(value)
    return sorted(found)


def extract_pdf_pages(raw_bytes: bytes) -> tuple[list[str], str]:
    """Return page texts and a page-marked combined text with NULs removed."""
    pages: list[str] = []
    try:
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(raw_bytes), strict=False)
        pages = [extract_pdf_page_text(page) for page in reader.pages]
    except Exception:
        pages = []
    text = "\n\n".join(
        f"[Page {index + 1}]\n{page}" for index, page in enumerate(pages) if page.strip()
    )
    if text.strip():
        return pages, text
    fallback = sanitize_text(_extract_pdf_pages(raw_bytes))
    if fallback.strip():
        page_count = len(re.findall(r"^\[Page \d+\]", fallback, re.MULTILINE))
        return [""] * page_count, fallback
    return pages, ""


def _catalogue_rows(db: Session) -> list[tuple[Subject, str, str]]:
    return [
        (subject, dept_code, programme_code)
        for subject, dept_code, programme_code in db.execute(
            select(Subject, Department.code, Programme.code)
            .join(Programme, Subject.programme_id == Programme.id)
            .join(Department, Programme.department_id == Department.id)
            .where(Subject.regulation == "R23")
            .order_by(Subject.semester, Subject.subject_code, Department.code)
        ).all()
    ]


def _term_options(db: Session, semester: int) -> list[dict]:
    rows = db.scalars(
        select(AcademicTerm)
        .where(AcademicTerm.semester_number == semester)
        .order_by(
            AcademicTerm.is_current.desc(),
            AcademicTerm.academic_year.desc(),
            AcademicTerm.name.asc(),
        )
    ).all()
    return [
        {
            "id": str(term.id),
            "name": term.name,
            "semester": term.semester_number,
            "academic_year": term.academic_year,
            "is_current": bool(term.is_current),
        }
        for term in rows
    ]


def _build_candidate(
    db: Session,
    subject: Subject,
    dept_code: str,
    programme_code: str,
    *,
    matched_by: str,
    occurrences: int,
    terms_cache: dict[int, list[dict]],
) -> dict:
    if subject.semester not in terms_cache:
        terms_cache[subject.semester] = _term_options(db, subject.semester)
    options = terms_cache[subject.semester]
    return {
        "subject_id": str(subject.id),
        "subject_code": subject.subject_code,
        "subject_name": subject.subject_name,
        "semester": subject.semester,
        "branch": dept_code,
        "programme_code": programme_code,
        "regulation": subject.regulation,
        "matched_by": matched_by,
        "occurrences": occurrences,
        "term_id": options[0]["id"] if options else None,
        "term_name": options[0]["name"] if options else None,
        "term_options": options,
    }


def _rows_for_code(
    rows: list[tuple[Subject, str, str]],
    normalized_code: str,
    department_code: str | None,
) -> list[tuple[Subject, str, str]]:
    matches = [
        row for row in rows if _normalize_code(row[0].subject_code) == normalized_code
    ]
    if not matches:
        return []
    if department_code:
        wanted = department_code.strip().upper()
        same_department = [row for row in matches if row[1].upper() == wanted]
        if same_department:
            matches = same_department
    seen: set[tuple[str, int]] = set()
    picked: list[tuple[Subject, str, str]] = []
    for row in matches:
        subject = row[0]
        key = (subject.subject_name.strip().casefold(), subject.semester)
        if key in seen:
            continue
        seen.add(key)
        picked.append(row)
    return picked


def _candidates_for_codes(
    db: Session,
    rows: list[tuple[Subject, str, str]],
    code_occurrences: list[tuple[str, int]],
    department_code: str | None,
    terms_cache: dict[int, list[dict]],
) -> list[dict]:
    candidates: list[dict] = []
    seen_ids: set = set()
    for normalized_code, occurrences in code_occurrences:
        for subject, dept_code, programme_code in _rows_for_code(
            rows, normalized_code, department_code
        ):
            if subject.id in seen_ids:
                continue
            seen_ids.add(subject.id)
            candidates.append(
                _build_candidate(
                    db, subject, dept_code, programme_code,
                    matched_by="code", occurrences=occurrences,
                    terms_cache=terms_cache,
                )
            )
    return candidates


def _name_candidates(
    db: Session,
    rows: list[tuple[Subject, str, str]],
    text: str,
    explicit_semesters: list[int],
    department_code: str | None,
    terms_cache: dict[int, list[dict]],
) -> list[dict]:
    compact = _normalize_code(text)
    if not compact:
        return []
    by_name: dict[str, list[tuple[Subject, str, str]]] = {}
    for row in rows:
        subject = row[0]
        if explicit_semesters and subject.semester not in explicit_semesters:
            continue
        name_key = _normalize_code(subject.subject_name)
        if len(name_key) < 10:
            continue
        by_name.setdefault(name_key, []).append(row)
    candidates: list[dict] = []
    seen_ids: set = set()
    for name_key, group in sorted(by_name.items(), key=lambda item: -len(item[0])):
        if name_key not in compact:
            continue
        pool = group
        if department_code:
            wanted = department_code.strip().upper()
            same_department = [row for row in group if row[1].upper() == wanted]
            if same_department:
                pool = same_department
        seen_names: set[tuple[str, int]] = set()
        for subject, dept_code, programme_code in pool:
            key = (subject.subject_name.strip().casefold(), subject.semester)
            if key in seen_names or subject.id in seen_ids:
                continue
            seen_names.add(key)
            seen_ids.add(subject.id)
            candidates.append(
                _build_candidate(
                    db, subject, dept_code, programme_code,
                    matched_by="name", occurrences=1,
                    terms_cache=terms_cache,
                )
            )
    return candidates


def _vision_codes(raw_bytes: bytes, settings: Settings | None) -> tuple[list[str], int | None]:
    """Best-effort cover-page read for image-only PDFs when a model is configured."""
    if settings is None:
        return [], None
    try:
        from app.services.llm import chat_json_with_messages
        from app.services.syllabus_outline import _page_images

        images, _page_count = _page_images(raw_bytes, limit=6)
    except Exception:
        return [], None
    if not images:
        return [], None
    try:
        result, _model, _usage = chat_json_with_messages(
            [
                {
                    "role": "system",
                    "content": (
                        "Read the syllabus cover pages and identify every course or subject code "
                        "printed on them, plus the semester number if shown. Return JSON only: "
                        '{"subject_codes": ["..."], "semester": 1-8 or null, "reason": "short"}.'
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Extract the subject code(s) and semester."},
                        *images,
                    ],
                },
            ],
            settings,
            max_tokens=500,
        )
    except Exception:
        return [], None
    raw_codes = result.get("subject_codes") or result.get("codes") or []
    if isinstance(raw_codes, str):
        raw_codes = [raw_codes]
    normalized = [
        code for code in (_normalize_code(str(item)) for item in raw_codes) if code
    ]
    semester = result.get("semester")
    try:
        semester = int(semester) if semester is not None else None
    except (TypeError, ValueError):
        semester = None
    if semester is not None and not 1 <= semester <= 8:
        semester = None
    return normalized, semester


def _payload(
    *,
    filename: str,
    page_count: int,
    extraction_mode: str,
    codes_found: list[str],
    explicit_semesters: list[int],
    candidates: list[dict],
) -> dict:
    semesters = sorted({candidate["semester"] for candidate in candidates})
    terms: list[dict] = []
    seen_terms: set[str] = set()
    for candidate in candidates:
        for term in candidate.get("term_options") or []:
            if term["id"] in seen_terms:
                continue
            seen_terms.add(term["id"])
            terms.append(term)
    terms.sort(key=lambda term: (
        term["semester"], not term["is_current"], term["academic_year"], term["name"]
    ))
    detected = candidates[0] if len(candidates) == 1 else None
    if not candidates:
        if extraction_mode == "none":
            message = (
                "This PDF has no readable text. Upload a searchable syllabus PDF "
                "or enter the subject code printed on the syllabus."
            )
        else:
            message = (
                "No R23 subject code from the AXIOM catalogue matched this PDF. "
                "Enter the subject code printed on the syllabus to find it."
            )
    elif detected is not None:
        message = (
            f"Detected {detected['subject_code']} · {detected['subject_name']} · "
            f"Semester {detected['semester']} ({detected['branch']})."
        )
    elif len(semesters) > 1:
        message = (
            f"Found {len(candidates)} R23 subjects across Semesters "
            f"{', '.join(str(value) for value in semesters)}. "
            "Choose the semester, then the subject code."
        )
    else:
        message = (
            f"Found {len(candidates)} R23 subjects in Semester {semesters[0]}. "
            "Choose the subject code."
        )
    return {
        "filename": filename,
        "page_count": page_count,
        "extraction_mode": extraction_mode,
        "codes_found": codes_found,
        "explicit_semesters": explicit_semesters,
        "semesters": semesters,
        "candidates": candidates,
        "terms": terms,
        "detected_subject": detected,
        "needs_selection": detected is None,
        "message": message,
    }


def detect_subject_candidates(
    db: Session,
    *,
    raw_bytes: bytes,
    filename: str,
    department_code: str | None = None,
    settings: Settings | None = None,
) -> dict:
    ai_progress.emit_step(
        "detect_extract",
        "Reading uploaded syllabus PDF",
        detail=f"Extracting text from {filename}",
    )
    pages, text = extract_pdf_pages(raw_bytes)
    page_count = len(pages)
    explicit_semesters = _explicit_semesters(text)
    rows = _catalogue_rows(db)
    by_code: dict[str, list[tuple[Subject, str, str]]] = {}
    for row in rows:
        by_code.setdefault(_normalize_code(row[0].subject_code), []).append(row)

    ai_progress.emit_step(
        "detect_match",
        "Matching R23 subject codes and semesters",
        detail=f"Inspecting {page_count} page(s) against R23 catalogue",
    )
    order: dict[str, int] = {}
    counts: dict[str, int] = {}
    for match in _CODE_TOKEN_RE.finditer(text.upper()):
        token = match.group(1)
        if token not in by_code:
            continue
        if token not in order:
            order[token] = match.start()
        counts[token] = counts.get(token, 0) + 1
    code_occurrences = [
        (code, counts[code]) for code in sorted(order, key=lambda code: order[code])
    ]

    terms_cache: dict[int, list[dict]] = {}
    extraction_mode = "text" if text.strip() else "none"
    codes_found = [code for code, _ in code_occurrences]
    if code_occurrences:
        candidates = _candidates_for_codes(
            db, rows, code_occurrences, department_code, terms_cache
        )
    elif text.strip():
        candidates = _name_candidates(
            db, rows, text, explicit_semesters, department_code, terms_cache
        )
    else:
        ai_progress.emit_step(
            "detect_vision",
            "Reading scanned cover pages",
            detail="No selectable text found; checking PDF cover pages with vision model",
        )
        vision_codes, vision_semester = _vision_codes(raw_bytes, settings)
        if vision_codes:
            extraction_mode = "vision"
            if vision_semester is not None and vision_semester not in explicit_semesters:
                explicit_semesters = sorted({*explicit_semesters, vision_semester})
            codes_found = vision_codes
            candidates = _candidates_for_codes(
                db, rows, [(code, 1) for code in vision_codes], department_code, terms_cache
            )
        else:
            candidates = []

    payload = _payload(
        filename=filename,
        page_count=page_count,
        extraction_mode=extraction_mode,
        codes_found=codes_found,
        explicit_semesters=explicit_semesters,
        candidates=candidates,
    )
    ai_progress.finish_operation(payload["message"])
    return payload


def resolve_subject_code(
    db: Session,
    code: str,
    *,
    department_code: str | None = None,
) -> dict:
    normalized = _normalize_code(code)
    rows = _catalogue_rows(db)
    terms_cache: dict[int, list[dict]] = {}
    candidates: list[dict] = []
    seen_ids: set = set()
    if normalized:
        for subject, dept_code, programme_code in _rows_for_code(
            rows, normalized, department_code
        ):
            if subject.id in seen_ids:
                continue
            seen_ids.add(subject.id)
            candidates.append(
                _build_candidate(
                    db, subject, dept_code, programme_code,
                    matched_by="code", occurrences=1,
                    terms_cache=terms_cache,
                )
            )
    payload = _payload(
        filename="",
        page_count=0,
        extraction_mode="manual",
        codes_found=[normalized] if normalized else [],
        explicit_semesters=[],
        candidates=candidates,
    )
    if not candidates:
        label = code.strip().upper() if code and code.strip() else "(blank)"
        payload["message"] = f"Subject code {label} was not found in the R23 catalogue."
    return payload
