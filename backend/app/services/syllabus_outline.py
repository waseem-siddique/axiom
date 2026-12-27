"""Read syllabus PDFs and return a faculty-reviewable five-unit outline."""
from __future__ import annotations

from io import BytesIO
import base64
import re
import json

from app.core.config import Settings
from app.services import ai_progress
from app.services.llm import LLMError, chat_json_with_messages, is_configured
from app.services import rag as rag_service


class SyllabusOutlineError(ValueError):
    pass


_COURSE_HEADING_RE = re.compile(r"^\s*[0-9][A-Z0-9]{6,29}\s*[:\-]\s*[A-Z][^\n]{2,180}$", re.IGNORECASE)
_UNIT_HEADING_RE = re.compile(r"\b(?:unit\s*[-–:.]?\s*(?:i|ii|iii|iv|v|[1-5])|list\s+of\s+experiments)\b", re.IGNORECASE)


def _normal(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", value.upper())


def _clean(value: str) -> str:
    """Remove NUL and non-printable control bytes before prompts or storage."""
    text = (value or "").replace("\r\n", "\n").replace("\r", "\n").replace("\x00", " ")
    return re.sub(r"[\x01-\x08\x0b\x0e-\x1f\x7f]", " ", text)


def _subject_pages(pages: list[str], subject_code: str, subject_name: str) -> list[int]:
    """Locate a course section inside a multi-subject programme PDF."""
    code = _normal(subject_code)
    name = _normal(subject_name)
    candidates: list[tuple[int, int]] = []
    for index, text in enumerate(pages):
        for line in text.splitlines():
            stripped = line.strip()
            normalized_line = _normal(stripped)
            if code and code in normalized_line and (":" in stripped or "-" in stripped):
                title_match = bool(name and name in normalized_line)
                candidates.append((index, 2 if title_match else 1))
    if not candidates and name:
        for index, text in enumerate(pages):
            for line in text.splitlines():
                stripped = line.strip()
                normalized_line = _normal(stripped)
                if name in normalized_line and (":" in stripped or "-" in stripped):
                    candidates.append((index, 1))
    if not candidates:
        return []
    best_score = max(score for _, score in candidates)
    starts = [index for index, score in candidates if score == best_score]
    start = max(starts)
    end = len(pages)
    for index in range(start + 1, len(pages)):
        if any(_COURSE_HEADING_RE.match(line.strip()) for line in pages[index].splitlines()):
            end = index
            break
    return list(range(start, end))


def _trim_reference_only_pages(pages: list[str], selected: list[int]) -> list[int]:
    """Drop trailing textbook/reference-only pages when earlier pages hold all unit headings."""
    trimmed = list(selected)
    while len(trimmed) > 1:
        tail_text = pages[trimmed[-1]] or ""
        head_text = "\n".join(pages[i] or "" for i in trimmed[:-1])
        has_head_structure = bool(_UNIT_HEADING_RE.search(head_text))
        tail_has_units = bool(_UNIT_HEADING_RE.search(tail_text))
        tail_low = tail_text.lower()
        tail_is_refs = (
            not tail_has_units
            and ("text book" in tail_low or "reference book" in tail_low or "textbooks" in tail_low)
        )
        if has_head_structure and tail_is_refs:
            trimmed.pop()
        else:
            break
    return trimmed


def extract_subject_pdf_slice(
    raw_bytes: bytes,
    *,
    subject_code: str,
    subject_name: str,
) -> tuple[bytes, list[int], list[str], int]:
    """Extract only the subject's pages from a multi-subject syllabus PDF.

    Returns (sliced_pdf_bytes, selected_0based_indices, all_page_texts, original_page_count).
    """
    try:
        from pypdf import PdfReader, PdfWriter

        reader = PdfReader(BytesIO(raw_bytes), strict=False)
        pages = [_clean(rag_service.extract_pdf_page_text(page)).strip() for page in reader.pages]
        page_count = len(reader.pages)
    except Exception:
        return raw_bytes, [], [], 0

    text_pages = [page for page in pages if page]
    if not text_pages:
        return raw_bytes, list(range(page_count)), pages, page_count

    selected: list[int] = []
    if page_count > 2:
        matched = _subject_pages(pages, subject_code, subject_name)
        if matched:
            selected = _trim_reference_only_pages(pages, matched)

    if selected and len(selected) < page_count:
        try:
            writer = PdfWriter()
            for idx in selected:
                writer.add_page(reader.pages[idx])
            out = BytesIO()
            writer.write(out)
            sliced_bytes = out.getvalue()
            if sliced_bytes:
                return sliced_bytes, selected, pages, page_count
        except Exception:
            pass

    if not selected:
        selected = [idx for idx, page in enumerate(pages) if page] or list(range(page_count))
    return raw_bytes, selected, pages, page_count


def _page_images(raw_bytes: bytes, *, limit: int = 15) -> tuple[list[dict], int]:
    try:
        import fitz
    except ImportError:
        raise SyllabusOutlineError(
            "This PDF is scanned as images. Install the updated backend requirements so AXIOM can read scanned pages."
        ) from None
    try:
        document = fitz.open(stream=raw_bytes, filetype="pdf")
        page_count = len(document)
        images = []
        for page in document[:limit]:
            pixmap = page.get_pixmap(matrix=fitz.Matrix(1.25, 1.25), alpha=False)
            encoded = base64.b64encode(pixmap.tobytes("png")).decode("ascii")
            images.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}})
        document.close()
        return images, page_count
    except Exception as exc:
        raise SyllabusOutlineError(f"AXIOM could not render this PDF: {exc}") from None


def _outline_payload(value: dict) -> dict:
    units = value.get("units")
    if not isinstance(units, list) or len(units) != 5:
        raise SyllabusOutlineError("The AI did not return exactly five units. Check the syllabus and try again.")
    normalized = []
    for expected_no, unit in enumerate(units, start=1):
        if not isinstance(unit, dict):
            raise SyllabusOutlineError("A unit in the AI outline has an invalid shape. Try scanning again.")
        title = str(unit.get("title") or "").strip()
        topics = unit.get("topics")
        if not title or len(title) > 200 or not isinstance(topics, list) or not topics:
            raise SyllabusOutlineError(f"Unit {expected_no} needs a title and at least one topic.")
        normalized_topics = []
        seen = set()
        for topic in topics:
            if isinstance(topic, str):
                topic_title, summary = topic.strip(), ""
            elif isinstance(topic, dict):
                topic_title = str(topic.get("title") or "").strip()
                summary = str(topic.get("summary") or "").strip()
            else:
                continue
            if not topic_title or len(topic_title) > 200:
                continue
            key = topic_title.casefold()
            if key in seen:
                continue
            seen.add(key)
            normalized_topics.append({"title": topic_title, "summary": ""})
        if not normalized_topics:
            raise SyllabusOutlineError(f"Unit {expected_no} needs at least one named topic.")
        normalized.append({
            "unit_no": expected_no,
            "title": title,
            "summary": "",
            "topics": normalized_topics,
        })
    return {"units": normalized, "notes": str(value.get("notes") or "").strip()[:1000]}


_ROMAN_UNIT_MAP = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}
_UNIT_LINE_RE = re.compile(
    r"^\s*(?:unit|module)\s*[-–—:.]?\s*(I|II|III|IV|V|[1-5])\b\s*[-–—:.]?\s*(.*)$",
    re.IGNORECASE,
)
_SYLLABUS_STOP_RE = re.compile(
    r"^\s*(?:text\s*books?|reference\s*books?|l\s+t\s+p\s+c\b|course\s+outcomes?\s*:)",
    re.IGNORECASE,
)


def _deterministic_outline(line_text: str) -> dict | None:
    """Parse structured 5-unit R23 outlines deterministically from selectable text."""
    if not line_text or not line_text.strip():
        return None
    buckets: dict[int, dict] = {}
    current_unit: int | None = None
    for raw_line in line_text.splitlines():
        line = re.sub(r"[ \t]+", " ", raw_line).strip()
        if not line or line.startswith("[Page "):
            continue
        if re.match(r"^(?:R\d{2}\s+.*Syllabus|Pg\.\s*\d+|\d\s+\d\s+\d\s+\d)$", line, re.IGNORECASE):
            continue
        m = _UNIT_LINE_RE.match(line)
        if m:
            tok = m.group(1).upper()
            u_no = _ROMAN_UNIT_MAP.get(tok) or int(tok)
            current_unit = u_no
            heading = (m.group(2) or "").strip(" -–—:.")
            buckets[u_no] = {"heading": heading, "lines": []}
            continue
        if current_unit is not None:
            if _SYLLABUS_STOP_RE.match(line):
                break
            buckets[current_unit]["lines"].append(line)

    if any(u not in buckets for u in range(1, 6)):
        return None

    units_out: list[dict] = []
    for u_no in range(1, 6):
        entry = buckets[u_no]
        # Rejoin wrapped lines safely: lines without ":" whose previous line didn't end with ":" or period wrap cleanly.
        merged_lines: list[str] = []
        for ln in entry["lines"]:
            if not merged_lines:
                merged_lines.append(ln)
            elif ":" in ln and not ln.lower().startswith(("http:", "https:")):
                merged_lines.append(ln)
            else:
                merged_lines[-1] = f"{merged_lines[-1]} {ln}".strip()

        raw_topics: list[dict] = []
        section_names: list[str] = []
        for block in merged_lines:
            if ":" in block:
                head, tail = block.split(":", 1)
                head_clean = head.strip(" -–—•·")
                if head_clean:
                    section_names.append(head_clean)
                parts = [p.strip(" .;,-–—•·") for p in re.split(r"\s*[,;]\s*", tail) if p.strip(" .;,-–—•·")]
                if len(merged_lines) == 1 and len(parts) > 1:
                    raw_topics.extend({"title": p[:190], "summary": f"{head_clean}: {p}"[:400]} for p in parts)
                elif parts and len(parts) <= 4:
                    raw_topics.append({"title": f"{head_clean}: {', '.join(parts)}"[:195], "summary": block[:600]})
                elif parts:
                    # Split long subheadings into clean chunks of ~3 sub-items or discrete topics
                    for idx in range(0, len(parts), 3):
                        chunk = ", ".join(parts[idx:idx + 3])
                        raw_topics.append({"title": f"{head_clean}: {chunk}"[:195], "summary": chunk[:400]})
                else:
                    raw_topics.append({"title": block[:195], "summary": block[:600]})
            else:
                parts = [p.strip(" .;,-–—•·") for p in re.split(r"\s*[,;]\s*", block) if p.strip(" .;,-–—•·")]
                if len(parts) > 1:
                    raw_topics.extend({"title": p[:195], "summary": ""} for p in parts[:8])
                elif block.strip():
                    raw_topics.append({"title": block[:195], "summary": ""})

        unit_title = entry["heading"] or ", ".join(dict.fromkeys(section_names)) or (raw_topics[0]["title"] if raw_topics else f"Unit {u_no}")
        if not raw_topics:
            raw_topics = [{"title": unit_title[:195], "summary": ""}]
        units_out.append({
            "unit_no": u_no,
            "title": unit_title[:195],
            "summary": " ".join(merged_lines)[:900],
            "topics": raw_topics,
        })

    try:
        return _outline_payload({
            "units": units_out,
            "notes": "Extracted directly from selectable R23 UNIT headings.",
        })
    except SyllabusOutlineError:
        return None


def extract_outline(
    *, raw_bytes: bytes,
    subject_code: str,
    subject_name: str,
    settings: Settings,
    original_page_count: int | None = None,
    isolated_pages_1based: list[int] | None = None,
) -> dict:
    """Use selectable text (isolated to this subject) or a vision model for scanned pages."""
    ai_progress.emit_step(
        "syllabus_extract",
        "Extracting pages from uploaded syllabus",
        detail=f"Inspecting PDF for {subject_code}",
    )
    _, selected_page_numbers, pages, detected_page_count = extract_subject_pdf_slice(
        raw_bytes,
        subject_code=subject_code,
        subject_name=subject_name,
    )
    page_count = original_page_count or detected_page_count
    text_pages = [page for page in pages if page]

    if text_pages:
        if detected_page_count > 30 and not isolated_pages_1based:
            ai_progress.emit_step(
                "syllabus_isolate",
                "Locating subject section in syllabus PDF",
                detail=f"Scanning {page_count} pages for {subject_code}",
            )
            matched = _subject_pages(pages, subject_code, subject_name)
            if not matched:
                raise SyllabusOutlineError(
                    "This looks like a multi-subject syllabus PDF, but AXIOM could not find the selected subject code or name. Check the classroom subject details or upload that subject's pages."
                )
            selected_page_numbers = _trim_reference_only_pages(pages, matched)
        elif len(selected_page_numbers) < detected_page_count:
            ai_progress.emit_step(
                "syllabus_isolate",
                "Isolated relevant subject page(s) from syllabus PDF",
                detail=f"Selected {len(selected_page_numbers)} of {page_count} page(s) for {subject_code}",
            )
        selected = [(idx, pages[idx]) for idx in selected_page_numbers if pages[idx]]
        raw_text = "\n\n".join(
            f"[Page {(isolated_pages_1based[pos] if isolated_pages_1based and pos < len(isolated_pages_1based) else idx + 1)}]\n{page}"
            for pos, (idx, page) in enumerate(selected)
        )
    else:
        raw_text = ""
    line_text = "\n".join(
        re.sub(r"[ \t]+", " ", ln).strip() for ln in raw_text.splitlines() if ln.strip()
    )
    text = re.sub(r"\s+", " ", line_text).strip()
    has_readable_text = len(re.findall(r"[A-Za-z]{2,}", text)) >= 20
    if has_readable_text:
        ai_progress.emit_step(
            "syllabus_text_ready",
            "Prepared extracted syllabus text",
            detail=f"{len(selected_page_numbers)} page(s) selected ({len(text):,} characters)",
        )
        content = line_text[:90000]
        user_content = (
            f"Subject code: {subject_code}\nSubject name: {subject_name}\n"
            "Extract the syllabus outline from the source text below.\n\n" + content
        )
        messages = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ]
        extraction_mode = "text"
    else:
        if detected_page_count > 15:
            raise SyllabusOutlineError(
                "This is a long scanned PDF with no selectable text. Upload a searchable PDF or split out the selected subject's pages so AXIOM does not confuse different subjects."
            )
        ai_progress.emit_step(
            "syllabus_render",
            "Rendering scanned syllabus pages",
            detail="Converting PDF pages into images for vision extraction",
        )
        images, rendered_page_count = _page_images(raw_bytes)
        page_count = rendered_page_count
        if not images:
            raise SyllabusOutlineError("No readable pages were found in this syllabus PDF.")
        prompt = (
            f"Subject code: {subject_code}\nSubject name: {subject_name}\n"
            f"Read the scanned syllabus pages in order. There are {page_count} pages total; "
            f"the first {len(images)} pages are attached. Extract the five syllabus units and topics. "
            "If a unit is beyond the attached pages, return a short note explaining that the scan is incomplete."
        )
        messages = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": [{"type": "text", "text": prompt}, *images]},
        ]
        extraction_mode = "vision"

    outline = None
    model = ""
    usage: dict = {}
    if has_readable_text:
        outline = _deterministic_outline(line_text)
        if outline is not None:
            model = "r23-unit-parser"

    if outline is None:
        try:
            result, model, usage = chat_json_with_messages(
                messages, settings, max_tokens=4000, timeout=240, total_timeout=360,
            )
            outline = _outline_payload(result)
        except (LLMError, SyllabusOutlineError) as exc:
            if outline is None:
                msg = str(exc) if isinstance(exc, SyllabusOutlineError) else f"No working AI provider could read the syllabus: {exc}"
                raise SyllabusOutlineError(msg) from None
    for unit_item in outline.get("units") or []:
        unit_item["summary"] = ""
        for topic_item in unit_item.get("topics") or []:
            topic_item["summary"] = ""
    topic_total = sum(len(unit["topics"]) for unit in outline["units"])
    ai_progress.emit_step(
        "syllabus_structured",
        "Identified five syllabus units and topics",
        status="done",
        detail=f"Extracted 5 units and {topic_total} topics ({extraction_mode} mode)",
    )
    outline.update({"model": model, "extraction_mode": extraction_mode,
                    "page_count": page_count,
                    "source_pages": (
                        list(isolated_pages_1based)
                        if isolated_pages_1based
                        else (
                            [number + 1 for number in selected_page_numbers]
                            if extraction_mode == "text"
                            else list(range(1, min(page_count, len(images)) + 1))
                        )
                    ),
                    "usage": usage,
                    "_source_text": text if extraction_mode == "text" else ""})
    return outline


def extract_outline_deterministic(
    pages: list[str],
    selected_idxs: list[int],
    *,
    original_page_count: int | None = None,
) -> dict | None:
    """Extract a 5-unit structural outline deterministically without invoking an LLM."""
    selected = [(idx, pages[idx]) for idx in selected_idxs if 0 <= idx < len(pages) and pages[idx]]
    if not selected:
        return None
    raw_text = "\n\n".join(f"[Page {idx + 1}]\n{page}" for idx, page in selected)
    line_text = "\n".join(re.sub(r"[ \t]+", " ", ln).strip() for ln in raw_text.splitlines() if ln.strip())
    if len(re.findall(r"[A-Za-z]{2,}", line_text)) < 20:
        return None
    outline = _deterministic_outline(line_text)
    if outline is None:
        return None
    for unit_item in outline.get("units") or []:
        unit_item["summary"] = ""
        for topic_item in unit_item.get("topics") or []:
            topic_item["summary"] = ""
    outline.update({
        "model": "r23-unit-parser",
        "extraction_mode": "text",
        "page_count": original_page_count or len(pages),
        "source_pages": [idx + 1 for idx in selected_idxs],
    })
    return outline


def suggest_note_topic(*, text: str, topics: list[dict], settings: Settings) -> dict | None:
    """Suggest a registered syllabus topic for faculty review of an uploaded note."""
    if not text.strip() or not topics:
        return None
    candidates = [{"id": str(topic["id"]), "unit_no": int(topic["unit_no"]),
                  "title": topic["title"], "summary": topic.get("summary", "")}
                 for topic in topics]
    try:
        result, model, _usage = chat_json_with_messages([
            {"role": "system", "content": (
                "Match the uploaded course note to at most one syllabus topic. "
                "Use only one of the provided topic IDs. Return JSON with topic_id "
                "(or null), confidence from 0 to 1, and a short reason. Do not explain hidden reasoning."
            )},
            {"role": "user", "content": json.dumps({
                "note_text": text[:18000], "syllabus_topics": candidates,
            }, ensure_ascii=False)},
        ], settings, max_tokens=500)
    except LLMError:
        return None
    topic_id = str(result.get("topic_id") or "")
    selected = next((topic for topic in candidates if topic["id"] == topic_id), None)
    try:
        confidence = max(0.0, min(1.0, float(result.get("confidence") or 0)))
    except (TypeError, ValueError):
        confidence = 0.0
    if selected is None or confidence < 0.72:
        return {"matched": False, "confidence": confidence,
                "reason": str(result.get("reason") or "The topic match was not confident enough."),
                "model": model}
    return {"matched": True, "topic_id": selected["id"], "unit_no": selected["unit_no"],
            "topic_title": selected["title"], "confidence": confidence,
            "reason": str(result.get("reason") or "The note content matches this topic."),
            "model": model}


_SYSTEM_PROMPT = """You extract ONLY the structural unit and topic headings from a syllabus for AXIOM.
Return one JSON object with keys `units` and `notes`. `units` must contain exactly
five objects in order, numbered 1 through 5 by their position. Each unit has
`title`, `summary` (always set to `""`), and `topics` (a list of objects with
`title` and `summary` always set to `""`). Copy only exact unit headings and topic
titles present on the provided syllabus page(s). Do NOT write explanations, study
notes, descriptions, or invented topics. If a page is unclear, say so briefly in
`notes`. Return JSON only."""
