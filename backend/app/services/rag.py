"""RAG ingestion, Ollama/API embeddings, and scope-safe cosine retrieval."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import logging
import math
from pathlib import Path
import re
import struct
import threading
import time
import urllib.error
import urllib.request
import uuid
import zlib
from io import BytesIO
from functools import lru_cache

import numpy as np
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.academics import Subject
from app.models.classrooms import (
    Classroom,
    ClassroomEnrollment,
    ClassroomPost,
    ClassroomResource,
)
from app.models.enums import ClassroomPostKind, ClassroomResourceKind, Role
from app.models.notes import SubjectNote
from app.models.rag import Document, DocumentChunk
from app.models.syllabus import SyllabusTopic
from app.models.user import User
from app.services import ai_progress, llm

logger = logging.getLogger("axiom.rag")

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "db" / "data" / "knowledge"
_WORD_RE = re.compile(r"[a-z0-9]{2,}")
_HEADING_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*$")
_PAGE_MARKER_RE = re.compile(r"^\[Page\s+(\d+)\]\s*$", re.IGNORECASE)
_UNIT_NUM_RE = re.compile(r"(\d+)")


@dataclass(frozen=True)
class ChunkSpec:
    heading: str
    page: int | None
    text: str
    token_count: int


def embedding_status(settings: Settings | None = None) -> dict[str, str | int]:
    """Report the best live embedding route or the deterministic fallback."""
    cfg = settings or get_settings()
    if cfg.demo_mode:
        return {
            "mode": "deterministic-tfidf",
            "reason": "DEMO_MODE=true; using deterministic offline hashed TF-IDF embeddings.",
            "model": "hashed-tfidf-v1",
            "dim": cfg.embedding_dim,
        }
    provider = cfg.embedding_provider.strip().lower()
    if provider == "nvidia" and cfg.nvidia_api_key.strip():
        return {"mode": "nvidia", "reason": "NVIDIA NIM embeddings are selected.",
                "model": cfg.nvidia_embedding_model, "dim": cfg.embedding_dim}
    if provider == "auto" and cfg.nvidia_api_key.strip():
        return {"mode": "nvidia", "reason": "NVIDIA NIM embeddings are first in the fallback chain.",
                "model": cfg.nvidia_embedding_model, "dim": cfg.embedding_dim}
    if provider in {"api", "openai"} and cfg.llm_api_key.strip():
        return {"mode": "openai", "reason": "Hosted embeddings are selected.",
                "model": cfg.embedding_model, "dim": cfg.embedding_dim}
    if provider == "auto" and cfg.llm_api_key.strip():
        return {"mode": "openai", "reason": "Hosted embeddings are first in the fallback chain.",
                "model": cfg.embedding_model, "dim": cfg.embedding_dim}
    for name in ("ollama", "lmstudio"):
        models = llm.local_models(cfg, name, kind="embedding")
        if models:
            return {"mode": name, "reason": f"Discovered local embedding model {models[0]}.",
                    "model": models[0], "dim": cfg.embedding_dim}
    if cfg.nvidia_api_key.strip():
        return {"mode": "nvidia", "reason": "NVIDIA NIM embeddings are the available hosted fallback.",
                "model": cfg.nvidia_embedding_model, "dim": cfg.embedding_dim}
    if cfg.llm_api_key.strip():
        return {"mode": "openai", "reason": "Hosted embeddings are the available fallback.",
                "model": cfg.embedding_model, "dim": cfg.embedding_dim}
    return {"mode": "deterministic-tfidf",
            "reason": "No reachable local embedding model or hosted embedding key; using deterministic hashed TF-IDF.",
            "model": "hashed-tfidf-v1", "dim": cfg.embedding_dim}


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sanitize_text(value: str) -> str:
    """Remove NUL and non-printable control bytes PostgreSQL text columns reject.

    PDF extractors occasionally emit NUL (0x00) or other control characters in
    ligatures and broken font maps. Postgres text/jsonb cannot store 0x00, so
    clean extracted text before chunking, embedding, and indexing. Newlines,
    tabs, and form feeds are preserved because chunking relies on them.
    """
    if not value:
        return ""
    text = value.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", " ")
    return re.sub(r"[\x01-\x08\x0b\x0e-\x1f\x7f]", " ", text)


def sanitize_json(value):
    """Recursively sanitize strings destined for JSONB metadata columns."""
    if isinstance(value, str):
        return sanitize_text(value)
    if isinstance(value, dict):
        return {sanitize_text(str(key)): sanitize_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_json(item) for item in value]
    return value


def _tokenize_count(text: str) -> int:
    if not text:
        return 0
    try:
        return len(_tokenizer().encode(text, disallowed_special=()))
    except (ImportError, ValueError):
        words = re.findall(r"\S+", text)
        return max(1, int(math.ceil(len(words) * 1.25))) if words else 0


@lru_cache(maxsize=1)
def _tokenizer():
    import tiktoken

    return tiktoken.get_encoding("cl100k_base")


def _parse_unit_no(unit_ref: str | None) -> int | None:
    if not unit_ref:
        return None
    try:
        uuid.UUID(unit_ref)
        return None
    except ValueError:
        pass
    match = _UNIT_NUM_RE.search(unit_ref)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def extract_pdf_page_text(page) -> str:
    """Extract clean text from one pypdf page, repairing letter-spaced Skia/Chrome glyphs."""
    page_text = sanitize_text(page.extract_text() or "").strip()
    tokens = page_text.split()
    if len(tokens) >= 12 and (sum(1 for tok in tokens if len(tok) == 1) / len(tokens)) > 0.25:
        try:
            layout_raw = sanitize_text(page.extract_text(extraction_mode="layout") or "")
            layout_lines = [
                re.sub(r"[ \t]{2,}", " ", line).strip()
                for line in layout_raw.splitlines()
            ]
            repaired = "\n".join(line for line in layout_lines if line).strip()
            if repaired:
                rep_tokens = repaired.split()
                if (sum(1 for tok in rep_tokens if len(tok) == 1) / max(1, len(rep_tokens))) < 0.22:
                    return repaired
        except Exception:
            pass
    return page_text


def _extract_pdf_pages(raw_bytes: bytes) -> str:
    """Extract selectable PDF text page by page, retaining page citations."""
    try:
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(raw_bytes), strict=False)
        ai_progress.emit_step(
            "rag_extract_pdf",
            "Extracting text from PDF",
            detail=f"Reading {len(reader.pages)} page(s)",
        )
        extracted = []
        for page_no, page in enumerate(reader.pages, start=1):
            page_text = extract_pdf_page_text(page)
            if page_text:
                extracted.append(f"[Page {page_no}]\n{page_text}")
        if extracted:
            return "\n\n".join(extracted)
    except Exception as exc:  # retain the previous best-effort path for malformed PDFs
        logger.warning("pypdf extraction failed; trying the legacy PDF reader: %s", exc)

    # Legacy fallback handles a few malformed/uncompressed PDFs that pypdf rejects.
    streams: list[bytes] = [raw_bytes]
    for match in re.finditer(rb"stream[\r\n]+(.*?)[\r\n]+endstream", raw_bytes, re.DOTALL):
        blob = match.group(1)
        try:
            streams.append(zlib.decompress(blob))
        except zlib.error:
            streams.append(blob)

    lines: list[str] = []
    text_op_re = re.compile(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)\s*(?:Tj|')")
    for stream in streams:
        decoded_parts: list[str] = []
        for lit in text_op_re.findall(stream):
            clean = (
                lit.replace(rb"\(", b"(")
                .replace(rb"\)", b")")
                .replace(rb"\\", b"\\")
                .decode("latin-1", errors="ignore")
                .strip()
            )
            clean = sanitize_text(clean)
            if clean:
                decoded_parts.append(clean)
        if decoded_parts:
            lines.append(" ".join(decoded_parts))

    if lines:
        return "\n\n".join(f"[Page {idx + 1}]\n{page}" for idx, page in enumerate(lines))
    printable = re.findall(rb"[A-Za-z0-9][A-Za-z0-9 ,.:;()\-/%]{8,}", raw_bytes)
    return sanitize_text(" ".join(part.decode("latin-1", errors="ignore") for part in printable[:120]))


def chunk_document(
    text: str,
    *,
    default_heading: str = "",
    chunk_tokens: int = 700,
    chunk_overlap: int = 100,
) -> list[ChunkSpec]:
    """Split text into heading-aware, page-tracking overlapping chunks."""
    cleaned = sanitize_text(text or "").strip()
    if not cleaned:
        return []

    word_budget = max(80, int(chunk_tokens / 1.25))
    overlap_words = min(word_budget // 2, max(0, int(chunk_overlap / 1.25)))

    heading_stack: list[tuple[int, str]] = []
    sections: list[tuple[str, int | None, str]] = []
    current_lines: list[str] = []
    current_page: int | None = 1 if "[Page " in cleaned or "\f" in cleaned else None

    def current_heading() -> str:
        titles = [h for _, h in heading_stack]
        if default_heading and titles:
            return f"{default_heading} > " + " > ".join(titles)
        if titles:
            return " > ".join(titles)
        return default_heading

    def flush_section() -> None:
        body = "\n".join(current_lines).strip()
        if body:
            sections.append((current_heading(), current_page, body))
        current_lines.clear()

    for raw_line in cleaned.split("\n"):
        if "\f" in raw_line:
            parts = raw_line.split("\f")
            for idx, part in enumerate(parts):
                if idx > 0:
                    flush_section()
                    current_page = (current_page or 1) + 1
                if part.strip():
                    current_lines.append(part.strip())
            continue

        page_match = _PAGE_MARKER_RE.match(raw_line.strip())
        if page_match:
            flush_section()
            current_page = int(page_match.group(1))
            continue

        heading_match = _HEADING_RE.match(raw_line.strip())
        if heading_match:
            flush_section()
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip()
            heading_stack = [(lvl, lbl) for lvl, lbl in heading_stack if lvl < level]
            heading_stack.append((level, title))
            continue

        current_lines.append(raw_line)

    flush_section()

    chunks: list[ChunkSpec] = []
    for heading, page, body in sections:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        if not paragraphs:
            continue

        window_words: list[str] = []
        for para in paragraphs:
            p_words = re.findall(r"\S+", para)
            if not p_words:
                continue
            if len(window_words) + len(p_words) <= word_budget:
                window_words.extend(p_words)
                continue

            if window_words:
                chunk_text = " ".join(window_words)
                chunks.append(
                    ChunkSpec(
                        heading=heading,
                        page=page,
                        text=chunk_text,
                        token_count=_tokenize_count(chunk_text),
                    )
                )
                tail = window_words[-overlap_words:] if overlap_words else []
                window_words = list(tail)

            if len(p_words) > word_budget:
                step = max(40, word_budget - overlap_words)
                for start in range(0, len(p_words), step):
                    slice_words = p_words[start : start + word_budget]
                    if not slice_words:
                        break
                    chunk_text = " ".join(slice_words)
                    chunks.append(
                        ChunkSpec(
                            heading=heading,
                            page=page,
                            text=chunk_text,
                            token_count=_tokenize_count(chunk_text),
                        )
                    )
                    if start + word_budget >= len(p_words):
                        window_words = slice_words[-overlap_words:] if overlap_words else []
                        break
            else:
                window_words.extend(p_words)

        if window_words:
            chunk_text = " ".join(window_words)
            chunks.append(
                ChunkSpec(
                    heading=heading,
                    page=page,
                    text=chunk_text,
                    token_count=_tokenize_count(chunk_text),
                )
            )

    return chunks


def _feature_tokens(text: str) -> list[tuple[str, float]]:
    words = _WORD_RE.findall(text.lower())
    if not words:
        return []
    feats: list[tuple[str, float]] = [(w, 1.0) for w in words]
    for w in words:
        if len(w) >= 5:
            feats.append((f"pfx:{w[:4]}", 0.45))
    for i in range(len(words) - 1):
        feats.append((f"bg:{words[i]}_{words[i + 1]}", 0.7))
    return feats


def _hash_slot(feature: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    raw = struct.unpack("<Q", digest)[0]
    idx = raw % dim
    sign = 1.0 if ((raw >> 63) & 1) == 0 else -1.0
    return int(idx), sign


def _embed_hashed_tfidf(texts: list[str], *, dim: int) -> list[list[float]]:
    """Deterministic L2-normalized signed feature-hashing TF-IDF vectors."""
    if not texts:
        return []
    matrix = np.zeros((len(texts), dim), dtype=np.float32)
    doc_freq: dict[str, int] = {}
    per_doc_counts: list[dict[str, float]] = []

    for text in texts:
        counts: dict[str, float] = {}
        for feat, weight in _feature_tokens(text):
            counts[feat] = counts.get(feat, 0.0) + weight
        per_doc_counts.append(counts)
        for feat in counts:
            doc_freq[feat] = doc_freq.get(feat, 0) + 1

    n_docs = len(texts)
    for row_idx, counts in enumerate(per_doc_counts):
        if not counts:
            continue
        vec = matrix[row_idx]
        for feat, tf in counts.items():
            idf = 1.0 + math.log((1.0 + n_docs) / (1.0 + doc_freq.get(feat, 1))) if n_docs > 1 else 1.0
            slot, sign = _hash_slot(feat, dim)
            vec[slot] += sign * (1.0 + math.log(max(1.0, tf))) * idf
        norm = float(np.linalg.norm(vec))
        if norm > 0.0:
            vec /= norm

    return [[round(float(x), 6) for x in row] for row in matrix]


def embed_texts(
    texts: list[str],
    *,
    settings: Settings | None = None,
    force_deterministic: bool = False,
    dim_override: int | None = None,
    provider_override: str | None = None,
    input_type: str = "passage",
    status_override: dict | None = None,
) -> tuple[list[list[float]], str, str]:
    """Embed text with live hosted/local models, then hashed TF-IDF fallback."""
    cfg = settings or get_settings()
    dim = dim_override or cfg.embedding_dim
    status = status_override or embedding_status(cfg)

    if force_deterministic or status["mode"] == "deterministic-tfidf":
        reason = (
            "Matched existing deterministic index mode."
            if force_deterministic and status["mode"] == "openai"
            else str(status["reason"])
        )
        if input_type != "query":
            ai_progress.emit_step(
                "rag_embed",
                "Preparing offline TF-IDF vectors",
                detail=f"{len(texts)} chunk(s) · dim {dim}",
                provider_kind="deterministic",
            )
        return _embed_hashed_tfidf(texts, dim=dim), "deterministic-tfidf", reason

    preferred = (provider_override or cfg.embedding_provider).strip().lower()
    nvidia = ("nvidia", cfg.nvidia_embedding_base_url, cfg.nvidia_embedding_model, cfg.nvidia_api_key)
    api = ("openai", cfg.embedding_base_url or cfg.llm_base_url, cfg.embedding_model, cfg.llm_api_key)
    local = []
    local_order = ["ollama", "lmstudio"]
    if preferred in {"ollama", "lmstudio"}:
        local_order = [preferred] + [name for name in local_order if name != preferred]
    for provider in local_order:
        base = cfg.ollama_base_url if provider == "ollama" else cfg.lm_studio_base_url
        key = cfg.ollama_api_key if provider == "ollama" else cfg.lm_studio_api_key
        local.extend((provider, base, model, key)
                     for model in llm.local_models(cfg, provider, kind="embedding"))
    if preferred == "nvidia":
        candidates = [nvidia, api, *local]
    elif preferred in {"api", "openai"}:
        candidates = [api, nvidia, *local]
    elif preferred in {"ollama", "lmstudio"}:
        candidates = [*local, nvidia, api]
    else:
        candidates = [nvidia, api, *local]

    failures = []
    batch_size = 32
    for provider, base_url, model, api_key in candidates:
        if not base_url.strip() or (provider in {"openai", "nvidia"} and not api_key.strip()):
            continue
        try:
            if input_type != "query":
                embed_kind = "local" if provider in {"ollama", "lmstudio"} else "api"
                ai_progress.emit_step(
                    "rag_embed",
                    f"Generating embeddings via {provider}",
                    detail=f"Model: {model} · {len(texts)} chunk(s)",
                    provider_kind=embed_kind,
                )
            all_vectors: list[list[float]] = []
            for start in range(0, len(texts), batch_size):
                batch = texts[start:start + batch_size]
                payload = {"model": model, "input": batch}
                if provider == "nvidia":
                    payload.update({"input_type": "query" if input_type == "query" else "passage",
                                    "encoding_format": "float", "truncate": "END"})
                request = urllib.request.Request(
                    url=f"{base_url.rstrip('/')}/embeddings",
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
                    method="POST",
                )
                with urllib.request.urlopen(request, timeout=cfg.llm_timeout_seconds) as response:
                    body = json.loads(response.read().decode("utf-8"))
                rows = sorted(body.get("data") or [], key=lambda item: item.get("index", 0))
                vectors = [[round(float(v), 6) for v in row["embedding"]] for row in rows]
                if len(vectors) != len(batch) or not vectors or not vectors[0]:
                    raise ValueError("Unexpected embeddings response size")
                all_vectors.extend(vectors)
            arr = np.asarray(all_vectors, dtype=np.float32)
            norms = np.linalg.norm(arr, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            normalized = [[round(float(x), 6) for x in vec] for vec in (arr / norms)]
            mode = "openai" if provider == "openai" else provider
            return normalized, mode, f"{provider} embeddings ({model})."
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError, json.JSONDecodeError) as exc:
            failures.append(f"{provider} {model}: {exc}")
            logger.warning("%s embeddings unavailable: %s", provider, exc)

    reason = " | ".join(failures) if failures else "No embedding provider configured"
    return (
        _embed_hashed_tfidf(texts, dim=dim),
        "deterministic-tfidf",
        f"Embedding provider fallback ({reason}); used deterministic hashed TF-IDF.",
    )


def _upsert_document(
    db: Session,
    *,
    source_kind: str,
    source_ref: str,
    title: str,
    text: str,
    subject_id: uuid.UUID | None = None,
    classroom_id: uuid.UUID | None = None,
    term: str | None = None,
    unit_no: int | None = None,
    topic_id: uuid.UUID | None = None,
    meta: dict | None = None,
    settings: Settings | None = None,
    status: dict | None = None,
) -> tuple[bool, int]:
    """Idempotently chunk, embed, and store a document when its content hash changes."""
    cfg = settings or get_settings()
    clean_text = sanitize_text(text or "").strip()
    title = sanitize_text(title or "").strip() or "Untitled source"
    meta = sanitize_json(meta or {})
    if not clean_text:
        return False, 0

    status = status or embedding_status(cfg)
    payload_hash = _sha256(
        f"{source_kind}|{title}|{subject_id}|{classroom_id}|{term}|{unit_no}|{topic_id}|{status['mode']}|{cfg.embedding_dim}|{clean_text}"
    )

    existing = db.scalar(select(Document).where(Document.source_ref == source_ref))
    if existing is not None and existing.content_hash == payload_hash:
        # Keep bookkeeping metadata (file hash, index signature) fresh even when
        # the extracted text is unchanged so repeat syncs skip PDF extraction.
        if meta and existing.meta != meta:
            existing.meta = meta
            db.flush()
        return False, 0

    chunks = chunk_document(
        clean_text,
        default_heading=title,
        chunk_tokens=cfg.rag_chunk_tokens,
        chunk_overlap=cfg.rag_chunk_overlap,
    )
    if not chunks:
        return False, 0

    total_tokens = sum(c.token_count for c in chunks)
    ai_progress.emit_step(
        "rag_chunk",
        "Chunking and tokenizing content",
        detail=f"{len(chunks)} chunk(s) · {total_tokens} tokens · {title[:60]}",
    )

    vectors, embed_mode, _reason = embed_texts(
        [f"{c.heading}\n{c.text}" for c in chunks],
        settings=cfg,
        status_override=status,
    )

    ai_progress.emit_step(
        "rag_store",
        "Storing vectors in knowledge index",
        detail=f"Saving {len(chunks)} vectorized chunk(s) ({embed_mode})",
    )

    if existing is None:
        doc = Document(
            source_kind=source_kind,
            source_ref=source_ref,
            title=title[:200],
            subject_id=subject_id,
            classroom_id=classroom_id,
            term=term,
            unit_no=unit_no,
            content_hash=payload_hash,
            chunk_count=len(chunks),
            embedding_mode=embed_mode,
            meta=meta or {},
        )
        db.add(doc)
        db.flush()
    else:
        doc = existing
        doc.title = title[:200]
        doc.subject_id = subject_id
        doc.classroom_id = classroom_id
        doc.term = term
        doc.unit_no = unit_no
        doc.content_hash = payload_hash
        doc.chunk_count = len(chunks)
        doc.embedding_mode = embed_mode
        doc.meta = meta or {}
        doc.chunks.clear()
        db.flush()

    for idx, (chunk, vector) in enumerate(zip(chunks, vectors)):
        db.add(
            DocumentChunk(
                document_id=doc.id,
                chunk_index=idx,
                heading=chunk.heading[:300],
                page=chunk.page,
                text=chunk.text,
                token_count=chunk.token_count,
                content_hash=_sha256(chunk.text),
                embedding=vector,
                subject_id=subject_id,
                classroom_id=classroom_id,
                term=term,
                unit_no=unit_no,
                topic_id=topic_id,
                meta=meta or {},
            )
        )
    db.flush()
    return True, len(chunks)


def delete_document_by_ref(db: Session, source_ref: str) -> None:
    doc = db.scalar(select(Document).where(Document.source_ref == source_ref))
    if doc is not None:
        db.delete(doc)
        db.flush()


def ingest_knowledge_files(
    db: Session,
    *,
    settings: Settings | None = None,
    status: dict | None = None,
) -> tuple[int, int, int]:
    if not KNOWLEDGE_DIR.exists():
        return 0, 0, 0
    cfg = settings or get_settings()
    status = status or embedding_status(cfg)
    processed = skipped = written = 0
    for path in sorted(KNOWLEDGE_DIR.glob("*")):
        if path.suffix.lower() not in {".md", ".txt"} or not path.is_file():
            continue
        raw = path.read_text(encoding="utf-8", errors="replace")
        title_match = re.search(r"^#\s+(.+)$", raw, re.MULTILINE)
        title = title_match.group(1).strip() if title_match else path.stem.replace("_", " ").title()
        changed, n_chunks = _upsert_document(
            db,
            source_kind="KNOWLEDGE",
            source_ref=f"knowledge:{path.name}",
            title=title,
            text=raw,
            meta={"filename": path.name},
            settings=cfg,
            status=status,
        )
        if changed:
            processed += 1
            written += n_chunks
        else:
            skipped += 1
    return processed, skipped, written


def ingest_syllabus(
    db: Session,
    *,
    subject_id: uuid.UUID | None = None,
    settings: Settings | None = None,
    status: dict | None = None,
) -> tuple[int, int, int]:
    cfg = settings or get_settings()
    status = status or embedding_status(cfg)
    query = (select(SyllabusTopic, Subject)
             .join(Subject, Subject.id == SyllabusTopic.subject_id)
             .order_by(Subject.subject_code, SyllabusTopic.unit_no,
                       SyllabusTopic.position, SyllabusTopic.id))
    if subject_id is not None:
        query = query.where(SyllabusTopic.subject_id == subject_id)
    rows = db.execute(query).all()

    grouped: dict[tuple[uuid.UUID, int], dict] = {}
    for topic, subject in rows:
        key = (subject.id, topic.unit_no)
        entry = grouped.setdefault(
            key,
            {
                "subject": subject,
                "unit_no": topic.unit_no,
                "unit": None,
                "topics": [],
            },
        )
        if topic.kind.value == "UNIT":
            entry["unit"] = topic
        elif topic.kind.value == "TOPIC":
            entry["topics"].append(topic)

    processed = skipped = written = 0
    for (subj_id, unit_no), entry in grouped.items():
        subject = entry["subject"]
        unit = entry["unit"]
        unit_title = unit.topic_title if unit is not None else f"Unit {unit_no}"
        unit_summary = unit.content if unit is not None else ""
        title = f"{subject.subject_code} {subject.subject_name} - Unit {unit_no}: {unit_title}"
        unit_text = f"# {title}\n\n{unit_summary}".strip()
        changed, n_chunks = _upsert_document(
            db,
            source_kind="SYLLABUS",
            source_ref=f"syllabus:{subj_id}:unit:{unit_no}",
            title=title,
            text=unit_text,
            subject_id=subj_id,
            term=f"Semester {subject.semester}",
            unit_no=unit_no,
            meta={"subject_code": subject.subject_code, "subject_name": subject.subject_name,
                  "unit_title": unit_title},
            settings=cfg,
            status=status,
        )
        if changed:
            processed += 1
            written += n_chunks
        else:
            skipped += 1

        for topic in entry["topics"]:
            topic_title = f"{subject.subject_code} Unit {unit_no} - {topic.topic_title}"
            topic_text = (
                f"# {subject.subject_code} {subject.subject_name}\n\n"
                f"## Unit {unit_no}: {unit_title}\n\n"
                f"### {topic.topic_title}\n\n{topic.content or topic.topic_title}"
            )
            changed, n_chunks = _upsert_document(
                db,
                source_kind="SYLLABUS",
                source_ref=f"syllabus:{subj_id}:topic:{topic.id}",
                title=topic_title,
                text=topic_text,
                subject_id=subj_id,
                term=f"Semester {subject.semester}",
                unit_no=unit_no,
                topic_id=topic.id,
                meta={"subject_code": subject.subject_code, "subject_name": subject.subject_name,
                      "unit_title": unit_title, "topic_title": topic.topic_title},
                settings=cfg,
                status=status,
            )
            if changed:
                processed += 1
                written += n_chunks
            else:
                skipped += 1
    return processed, skipped, written


def ingest_note(
    db: Session,
    note_id: uuid.UUID,
    *,
    settings: Settings | None = None,
    status: dict | None = None,
) -> tuple[bool, int]:
    row = db.execute(
        select(SubjectNote, Subject)
        .join(Subject, Subject.id == SubjectNote.subject_id)
        .where(SubjectNote.id == note_id)
    ).first()
    if row is None or not row[0].published:
        delete_document_by_ref(db, f"note:{note_id}")
        return False, 0

    note, subject = row
    unit_suffix = f" (Unit {note.unit_no})" if note.unit_no is not None else " (Complete Subject)"
    title = f"{subject.subject_code}: {note.title}{unit_suffix}"
    body = f"# {title}\n\n{note.body}"
    return _upsert_document(
        db,
        source_kind="NOTE",
        source_ref=f"note:{note.id}",
        title=title,
        text=body,
        subject_id=subject.id,
        term=f"Semester {subject.semester}",
        unit_no=note.unit_no,
        topic_id=note.topic_id,
        meta={"subject_code": subject.subject_code, "note_id": str(note.id)},
        settings=settings,
        status=status,
    )


def ingest_notes(
    db: Session,
    *,
    subject_id: uuid.UUID | None = None,
    settings: Settings | None = None,
    status: dict | None = None,
) -> tuple[int, int, int]:
    cfg = settings or get_settings()
    status = status or embedding_status(cfg)
    query = select(SubjectNote.id).where(SubjectNote.published.is_(True))
    if subject_id is not None:
        query = query.where(SubjectNote.subject_id == subject_id)
    note_ids = db.scalars(query).all()
    processed = skipped = written = 0
    for nid in note_ids:
        changed, n_chunks = ingest_note(db, nid, settings=cfg, status=status)
        if changed:
            processed += 1
            written += n_chunks
        else:
            skipped += 1
    return processed, skipped, written


def ingest_classroom_resource(
    db: Session,
    resource_id: uuid.UUID,
    *,
    settings: Settings | None = None,
    status: dict | None = None,
) -> tuple[bool, int]:
    row = db.execute(
        select(ClassroomResource, Classroom, Subject)
        .join(Classroom, Classroom.id == ClassroomResource.classroom_id)
        .join(Subject, Subject.id == Classroom.subject_id)
        .where(ClassroomResource.id == resource_id)
    ).first()
    if row is None:
        delete_document_by_ref(db, f"resource:{resource_id}")
        return False, 0

    cfg = settings or get_settings()
    status = status or embedding_status(cfg)
    resource, classroom, subject = row
    source_ref = f"resource:{resource.id}"
    if resource.kind is ClassroomResourceKind.SYLLABUS:
        # Syllabus PDFs define academic structure via `ingest_syllabus` only;
        # purge any stale raw-PDF chunks without re-embedding all syllabus pages.
        delete_document_by_ref(db, source_ref)
        return False, 0
    if dict(getattr(resource, "material_meta", None) or {}).get("pending_index"):
        delete_document_by_ref(db, source_ref)
        return False, 0
    source_kind = "RESOURCE"

    path = Path(resource.storage_path) if resource.storage_path else None
    body = ""
    pdf_title = ""
    if path is not None and path.exists():
        if path.suffix.lower() == ".pdf":
            try:
                from pypdf import PdfReader

                reader = PdfReader(BytesIO(path.read_bytes()), strict=False)
                meta_obj = reader.metadata
                if meta_obj and getattr(meta_obj, "title", None):
                    pdf_title = str(meta_obj.title).strip()[:200]
            except Exception:
                pdf_title = ""
            body = _extract_pdf_pages(path.read_bytes())
        else:
            body = sanitize_text(path.read_text(encoding="utf-8", errors="replace"))

    topic_id = None
    unit_no = _parse_unit_no(resource.unit_ref)
    covered_topic_ids: list[str] = []
    coverage_scope: str | None = None

    if resource.kind is not ClassroomResourceKind.SYLLABUS:
        mat_meta = dict(getattr(resource, "material_meta", None) or {})
        if not mat_meta.get("mapping_status") or mat_meta.get("mapping_status") == "UNMAPPED":
            from app.services import material_mapper

            mat_meta = material_mapper.map_material_to_syllabus(
                db,
                classroom,
                title=resource.title,
                filename=path.name if path else resource.title,
                pdf_title=pdf_title,
                text=body,
                explicit_unit_ref=resource.unit_ref,
                settings=cfg,
            )
            resource.material_meta = mat_meta
        if mat_meta.get("matched_unit_no") is not None:
            unit_no = int(mat_meta["matched_unit_no"])
        covered_topic_ids = [str(tid) for tid in (mat_meta.get("covered_topic_ids") or []) if tid]
        coverage_scope = mat_meta.get("scope")
        if len(covered_topic_ids) == 1 and coverage_scope == "TOPICS":
            try:
                topic_id = uuid.UUID(covered_topic_ids[0])
            except ValueError:
                topic_id = None
        if not resource.unit_ref and unit_no is not None:
            if topic_id is not None:
                resource.unit_ref = str(topic_id)
            else:
                resource.unit_ref = str(unit_no)
    elif resource.unit_ref:
        try:
            parsed_topic_id = uuid.UUID(resource.unit_ref)
        except ValueError:
            parsed_topic_id = None
        if parsed_topic_id is not None:
            topic = db.scalar(select(SyllabusTopic).where(
                SyllabusTopic.id == parsed_topic_id,
                SyllabusTopic.subject_id == subject.id,
            ))
            if topic is not None:
                topic_id = topic.id
                unit_no = topic.unit_no

    file_hash = None
    index_signature = None
    if path is not None and path.exists() and path.is_file():
        file_hash = _sha256_file(path)
        sig_topics = ",".join(sorted(covered_topic_ids))
        index_signature = _sha256(
            f"{file_hash}|{source_kind}|{resource.title}|{subject.subject_code}|{classroom.section}"
            f"|{unit_no}|{topic_id}|{coverage_scope}|{sig_topics}|{status['mode']}|{cfg.embedding_dim}"
        )
        existing = db.scalar(select(Document).where(Document.source_ref == source_ref))
        if (
            existing is not None
            and existing.source_kind == source_kind
            and (existing.meta or {}).get("index_signature") == index_signature
        ):
            return False, 0

    if not body.strip():
        parts = [f"Classroom {subject.subject_code} ({subject.subject_name}) Section {classroom.section}"]
        if resource.unit_ref:
            parts.append(f"Unit focus: {resource.unit_ref}")
        if resource.url:
            parts.append(f"Reference link: {resource.url}")
        body = f"# {resource.title}\n\n" + "\n".join(parts)
    else:
        body = f"# {resource.title}\n\n{body}"

    meta = {
        "subject_code": subject.subject_code,
        "resource_id": str(resource.id),
        "kind": resource.kind.value,
        "file_sha256": file_hash,
        "covered_topic_ids": covered_topic_ids,
        "coverage_scope": coverage_scope,
        "matched_unit_no": unit_no,
    }
    if index_signature:
        meta["index_signature"] = index_signature
    return _upsert_document(
        db,
        source_kind=source_kind,
        source_ref=source_ref,
        title=f"{subject.subject_code}: {resource.title}",
        text=body,
        subject_id=subject.id,
        classroom_id=classroom.id,
        term=f"Semester {classroom.semester}",
        unit_no=unit_no,
        topic_id=topic_id,
        meta=meta,
        settings=cfg,
        status=status,
    )


def ingest_classroom_post(
    db: Session,
    post_id: uuid.UUID,
    *,
    settings: Settings | None = None,
    status: dict | None = None,
) -> tuple[bool, int]:
    row = db.execute(
        select(ClassroomPost, Classroom, Subject)
        .join(Classroom, Classroom.id == ClassroomPost.classroom_id)
        .join(Subject, Subject.id == Classroom.subject_id)
        .where(ClassroomPost.id == post_id)
    ).first()
    if row is None:
        delete_document_by_ref(db, f"post:{post_id}")
        return False, 0
    post, classroom, subject = row
    if post.kind not in {ClassroomPostKind.NOTE, ClassroomPostKind.ANNOUNCEMENT} or not (post.body or "").strip():
        return False, 0
    return _upsert_document(
        db,
        source_kind="RESOURCE",
        source_ref=f"post:{post.id}",
        title=f"{subject.subject_code} {post.kind.value.title()}: {post.title}",
        text=f"# {post.title}\n\n{post.body}",
        subject_id=subject.id,
        classroom_id=classroom.id,
        term=f"Semester {classroom.semester}",
        meta={"subject_code": subject.subject_code, "post_id": str(post.id), "post_kind": post.kind.value},
        settings=settings,
        status=status,
    )


def ingest_resources(
    db: Session,
    *,
    classroom_id: uuid.UUID | None = None,
    settings: Settings | None = None,
    status: dict | None = None,
    progress=None,
) -> tuple[int, int, int]:
    cfg = settings or get_settings()
    status = status or embedding_status(cfg)
    res_q = select(ClassroomResource.id, ClassroomResource.title).where(
        ClassroomResource.kind != ClassroomResourceKind.SYLLABUS
    )
    post_q = select(ClassroomPost.id).where(
        ClassroomPost.kind.in_([ClassroomPostKind.NOTE, ClassroomPostKind.ANNOUNCEMENT])
    )
    if classroom_id is not None:
        res_q = res_q.where(ClassroomResource.classroom_id == classroom_id)
        post_q = post_q.where(ClassroomPost.classroom_id == classroom_id)
    # Remove any legacy raw full-syllabus resource documents so they don't bloat vector search.
    syl_q = select(ClassroomResource.id).where(ClassroomResource.kind == ClassroomResourceKind.SYLLABUS)
    if classroom_id is not None:
        syl_q = syl_q.where(ClassroomResource.classroom_id == classroom_id)
    for syl_rid in db.scalars(syl_q).all():
        delete_document_by_ref(db, f"resource:{syl_rid}")
    resource_rows = db.execute(res_q).all()
    processed = skipped = written = 0
    total = len(resource_rows)
    for index, (rid, resource_title) in enumerate(resource_rows, start=1):
        if progress is not None:
            try:
                progress({
                    "phase": "resources",
                    "message": f"Indexing material {index} of {total}: {resource_title}",
                    "progress": 45 + int(40 * (index - 1) / max(1, total)),
                })
            except Exception:  # noqa: BLE001 - progress reporting must never break indexing
                pass
        changed, n_chunks = ingest_classroom_resource(db, rid, settings=cfg, status=status)
        if changed:
            processed += 1
            written += n_chunks
        else:
            skipped += 1
    for pid in db.scalars(post_q).all():
        changed, n_chunks = ingest_classroom_post(db, pid, settings=cfg, status=status)
        if changed:
            processed += 1
            written += n_chunks
        else:
            skipped += 1
    return processed, skipped, written


def ingest_all(
    db: Session,
    *,
    classroom_id: uuid.UUID | None = None,
    subject_id: uuid.UUID | None = None,
    settings: Settings | None = None,
    progress=None,
) -> dict:
    """Ingest knowledge docs, syllabus units, published notes, and classroom resources."""
    cfg = settings or get_settings()
    status = embedding_status(cfg)

    def report(phase: str, message: str, pct: int) -> None:
        ai_progress.emit_step(f"ingest_{phase}", message, detail=f"{pct}% complete")
        if progress is None:
            return
        try:
            progress({"phase": phase, "message": message, "progress": pct})
        except Exception:  # noqa: BLE001 - progress reporting must never break indexing
            pass

    totals = [0, 0, 0]
    steps = (
        ("knowledge", "Indexing AXIOM knowledge files", 15,
         lambda: ingest_knowledge_files(db, settings=cfg, status=status)),
        ("notes", "Indexing published notes", 35,
         lambda: ingest_notes(db, subject_id=subject_id, settings=cfg, status=status)),
    )
    for phase, message, pct, fn in steps:
        report(phase, message, pct)
        p, s, w = fn()
        totals[0] += p
        totals[1] += s
        totals[2] += w

    report("resources", "Indexing classroom materials and PDFs", 45)
    p, s, w = ingest_resources(db, classroom_id=classroom_id, settings=cfg,
                               status=status, progress=progress)
    totals[0] += p
    totals[1] += s
    totals[2] += w
    report("finalizing", "Saving the knowledge index", 95)
    db.commit()

    total_docs = int(db.scalar(select(func.count(Document.id))) or 0)
    total_chunks = int(db.scalar(select(func.count(DocumentChunk.id))) or 0)
    return {
        "documents_processed": totals[0],
        "documents_skipped": totals[1],
        "chunks_written": totals[2],
        "total_documents": total_docs,
        "total_chunks": total_chunks,
        "embedding_mode": status["mode"],
        "mode_reason": status["reason"],
    }


# --- Background indexing jobs ------------------------------------------------
# Embedding a large PDF can take longer than a proxy request timeout, so the
# API starts the work in a daemon thread and the classroom UI polls progress.
_INGEST_JOBS: dict[str, dict] = {}
_INGEST_ACTIVE: dict[str, str] = {}
_INGEST_LOCK = threading.Lock()
_INGEST_JOB_LIMIT = 50


def _ingest_key(classroom_id: uuid.UUID | None, subject_id: uuid.UUID | None) -> str:
    if classroom_id is not None:
        return f"classroom:{classroom_id}"
    if subject_id is not None:
        return f"subject:{subject_id}"
    return "all"


def _public_job(job: dict) -> dict:
    return {key: value for key, value in job.items() if not key.startswith("_")}


def _trim_ingest_jobs() -> None:
    if len(_INGEST_JOBS) <= _INGEST_JOB_LIMIT:
        return
    finished = sorted(
        (job for job in _INGEST_JOBS.values() if job.get("status") != "running"),
        key=lambda job: job.get("started_at") or 0,
    )
    for job in finished[: max(0, len(_INGEST_JOBS) - _INGEST_JOB_LIMIT)]:
        _INGEST_JOBS.pop(job["job_id"], None)


def start_ingest_job(
    *,
    classroom_id: uuid.UUID | None = None,
    subject_id: uuid.UUID | None = None,
) -> dict:
    key = _ingest_key(classroom_id, subject_id)
    with _INGEST_LOCK:
        active_id = _INGEST_ACTIVE.get(key)
        active = _INGEST_JOBS.get(active_id) if active_id else None
        if active is not None and active.get("status") == "running":
            return _public_job(active)
        job_id = uuid.uuid4().hex
        job = {
            "job_id": job_id,
            "status": "running",
            "phase": "queued",
            "message": "Preparing the knowledge index",
            "progress": 0,
            "classroom_id": str(classroom_id) if classroom_id else None,
            "subject_id": str(subject_id) if subject_id else None,
            "result": None,
            "error": None,
            "started_at": time.time(),
            "finished_at": None,
        }
        _INGEST_JOBS[job_id] = job
        _INGEST_ACTIVE[key] = job_id
        _trim_ingest_jobs()
    thread = threading.Thread(
        target=_run_ingest_job,
        args=(job_id, key, classroom_id, subject_id),
        name=f"axiom-ingest-{job_id[:8]}",
        daemon=True,
    )
    thread.start()
    return _public_job(job)


def _run_ingest_job(
    job_id: str,
    key: str,
    classroom_id: uuid.UUID | None,
    subject_id: uuid.UUID | None,
) -> None:
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        def report(update: dict) -> None:
            with _INGEST_LOCK:
                job = _INGEST_JOBS.get(job_id)
                if job is None:
                    return
                if update.get("phase"):
                    job["phase"] = str(update["phase"])
                if update.get("message"):
                    job["message"] = str(update["message"])
                if isinstance(update.get("progress"), (int, float)):
                    job["progress"] = max(int(job.get("progress") or 0), int(update["progress"]))

        report({"phase": "queued", "message": "Preparing the knowledge index", "progress": 2})
        result = ingest_all(db, classroom_id=classroom_id, subject_id=subject_id, progress=report)
        with _INGEST_LOCK:
            job = _INGEST_JOBS.get(job_id)
            if job is not None:
                job.update({
                    "status": "completed",
                    "phase": "done",
                    "message": "Knowledge index is ready",
                    "progress": 100,
                    "result": result,
                    "finished_at": time.time(),
                })
    except Exception:  # noqa: BLE001 - keep the worker alive and report a safe message
        db.rollback()
        logger.exception("Knowledge index job %s failed", job_id)
        with _INGEST_LOCK:
            job = _INGEST_JOBS.get(job_id)
            if job is not None:
                job.update({
                    "status": "failed",
                    "phase": "failed",
                    "message": "Knowledge indexing failed",
                    "error": "AXIOM could not finish building the knowledge index. Check the uploaded files and try again.",
                    "finished_at": time.time(),
                })
    finally:
        db.close()
        with _INGEST_LOCK:
            if _INGEST_ACTIVE.get(key) == job_id:
                _INGEST_ACTIVE.pop(key, None)


def get_ingest_job(job_id: str) -> dict | None:
    with _INGEST_LOCK:
        job = _INGEST_JOBS.get(job_id)
        return _public_job(job) if job is not None else None


def latest_ingest_job(
    *,
    classroom_id: uuid.UUID | None = None,
    subject_id: uuid.UUID | None = None,
) -> dict | None:
    def matches(job: dict) -> bool:
        if classroom_id is not None:
            return job.get("classroom_id") == str(classroom_id)
        if subject_id is not None:
            return job.get("subject_id") == str(subject_id) and job.get("classroom_id") is None
        return job.get("classroom_id") is None and job.get("subject_id") is None

    with _INGEST_LOCK:
        active_id = _INGEST_ACTIVE.get(_ingest_key(classroom_id, subject_id))
        active = _INGEST_JOBS.get(active_id) if active_id else None
        if active is not None and active.get("status") == "running":
            return _public_job(active)
        candidates = [job for job in _INGEST_JOBS.values() if matches(job)]
        if not candidates:
            return None
        return _public_job(max(candidates, key=lambda job: job.get("started_at") or 0))


def stats(db: Session, *, settings: Settings | None = None) -> dict:
    cfg = settings or get_settings()
    status = embedding_status(cfg)
    return {
        "total_documents": int(db.scalar(select(func.count(Document.id))) or 0),
        "total_chunks": int(db.scalar(select(func.count(DocumentChunk.id))) or 0),
        "embedding_mode": status["mode"],
        "mode_reason": status["reason"],
        "pgvector_enabled": bool(cfg.rag_use_pgvector),
    }


def _accessible_classroom_ids(db: Session, actor: User | None) -> list[uuid.UUID] | None:
    if actor is None or actor.role.value == "ADMIN":
        return None
    if actor.role is Role.FACULTY:
        return list(db.scalars(select(Classroom.id).where(Classroom.owner_id == actor.id)).all())
    return list(
        db.scalars(
            select(ClassroomEnrollment.classroom_id).where(ClassroomEnrollment.student_id == actor.id)
        ).all()
    )


def search_syllabus(
    db: Session,
    *,
    query: str,
    actor: User | None = None,
    subject_id: uuid.UUID | None = None,
    classroom_id: uuid.UUID | None = None,
    term: str | None = None,
    top_k: int | None = None,
    settings: Settings | None = None,
) -> dict:
    """Scope-safe cosine retrieval with deterministic TF-IDF fallback and citations."""
    cfg = settings or get_settings()
    limit = max(1, min(20, top_k or cfg.rag_top_k))
    clean_query = (query or "").strip()
    ai_progress.emit_step(
        "rag_retrieve",
        "Searching indexed course evidence",
        detail="Scanning permitted notes and uploaded classroom materials",
    )

    if int(db.scalar(select(func.count(DocumentChunk.id))) or 0) == 0:
        ingest_all(db, settings=cfg)

    stmt = (
        select(DocumentChunk, Document, Subject)
        .join(Document, Document.id == DocumentChunk.document_id)
        .outerjoin(Subject, Subject.id == DocumentChunk.subject_id)
        .where(Document.source_kind != "SYLLABUS")
    )

    allowed_classrooms = _accessible_classroom_ids(db, actor)
    if allowed_classrooms is not None:
        if allowed_classrooms:
            stmt = stmt.where(
                or_(Document.classroom_id.is_(None), Document.classroom_id.in_(allowed_classrooms))
            )
        else:
            stmt = stmt.where(Document.classroom_id.is_(None))

    if classroom_id is not None:
        classroom = db.get(Classroom, classroom_id)
        if classroom is not None:
            if subject_id is None:
                subject_id = classroom.subject_id
            stmt = stmt.where(
                or_(
                    DocumentChunk.classroom_id == classroom_id,
                    DocumentChunk.subject_id == classroom.subject_id,
                    Document.source_kind == "KNOWLEDGE",
                )
            )

    if subject_id is not None:
        stmt = stmt.where(
            or_(DocumentChunk.subject_id == subject_id, Document.source_kind == "KNOWLEDGE")
        )

    if term:
        stmt = stmt.where(or_(DocumentChunk.term == term, DocumentChunk.term.is_(None)))

    rows = db.execute(stmt).all()
    if not rows:
        status = embedding_status(cfg)
        return {
            "embedding_mode": status["mode"],
            "mode_reason": status["reason"],
            "citations": [],
        }

    # Optional pgvector fast-path guard: fall back seamlessly to numpy on stock Postgres.
    if cfg.rag_use_pgvector:
        logger.debug("RAG_USE_PGVECTOR requested; executing validated numpy cosine filter.")

    sample_vec = rows[0][0].embedding or []
    vec_dim = len(sample_vec) if isinstance(sample_vec, list) and sample_vec else cfg.embedding_dim
    stored_mode = rows[0][1].embedding_mode
    use_deterministic_query = stored_mode == "deterministic-tfidf"
    q_vecs, q_mode, q_reason = embed_texts(
        [clean_query or "academic policy"],
        settings=cfg,
        force_deterministic=use_deterministic_query,
        dim_override=vec_dim,
        provider_override=("api" if stored_mode == "openai" else stored_mode),
        input_type="query",
    )
    q_vec = np.asarray(q_vecs[0], dtype=np.float32)

    query_terms = set(_WORD_RE.findall(clean_query.lower()))
    valid_rows: list[tuple[DocumentChunk, Document, Subject | None, np.ndarray]] = []
    provider_mismatch = q_mode != stored_mode
    if provider_mismatch:
        q_vec = np.asarray(_embed_hashed_tfidf([clean_query or "academic policy"], dim=vec_dim)[0], dtype=np.float32)
    for chunk, doc, subject in rows:
        vec = chunk.embedding if isinstance(chunk.embedding, list) else []
        if provider_mismatch or len(vec) != len(q_vec):
            vec = _embed_hashed_tfidf([f"{chunk.heading}\n{chunk.text}"], dim=len(q_vec))[0]
        valid_rows.append((chunk, doc, subject, np.asarray(vec, dtype=np.float32)))

    mat = np.vstack([item[3] for item in valid_rows])
    cos_scores = mat @ q_vec

    scored: list[tuple[float, DocumentChunk, Document, Subject | None]] = []
    for idx, (chunk, doc, subject, _) in enumerate(valid_rows):
        score = float(cos_scores[idx])
        if query_terms:
            hay = f"{doc.title} {chunk.heading} {chunk.text}".lower()
            hits = sum(1 for tok in query_terms if tok in hay)
            score += min(0.18, 0.04 * hits)
        if subject_id is not None and chunk.subject_id == subject_id:
            score += 0.06
        if classroom_id is not None and chunk.classroom_id == classroom_id:
            score += 0.08
        score = max(0.0, min(1.0, score))
        scored.append((score, chunk, doc, subject))

    scored.sort(key=lambda item: (-item[0], item[2].title, item[1].chunk_index))
    citations = []
    for score, chunk, doc, subject in scored[:limit]:
        snippet = chunk.text[:320].strip()
        if len(chunk.text) > 320:
            snippet += "..."
        citations.append(
            {
                "document": doc.title,
                "document_id": str(doc.id),
                "source_kind": doc.source_kind,
                "subject_id": str(chunk.subject_id) if chunk.subject_id else None,
                "subject_code": subject.subject_code if subject else "",
                "classroom_id": str(chunk.classroom_id) if chunk.classroom_id else None,
                "unit_no": chunk.unit_no,
                "topic_id": str(chunk.topic_id) if chunk.topic_id else None,
                "page": chunk.page,
                "heading": chunk.heading or doc.title,
                "snippet": snippet,
                "score": round(score, 4),
            }
        )

    ai_progress.emit_step(
        "rag_retrieve",
        "Retrieved matching course evidence",
        status="done",
        detail=f"Found {len(citations)} relevant passage(s) across {len(valid_rows)} indexed chunks",
    )
    return {
        "embedding_mode": q_mode,
        "mode_reason": q_reason,
        "citations": citations,
    }


def _is_study_material_document(doc: Document) -> bool:
    """True only for teacher study materials/notes—never syllabus structure documents."""
    if doc.source_kind not in {"RESOURCE", "NOTE"}:
        return False
    doc_kind = str((doc.meta or {}).get("kind") or "").upper()
    return doc_kind != "SYLLABUS"


def _doc_topic_relevance(doc: Document, chunk: DocumentChunk, topic: SyllabusTopic) -> int:
    """Rank how specifically a non-syllabus document covers a target SyllabusTopic."""
    if not _is_study_material_document(doc):
        return 0
    topic_str = str(topic.id)
    doc_meta = doc.meta or {}
    chunk_meta = chunk.meta or {}
    covered_ids = {str(x) for x in (chunk_meta.get("covered_topic_ids") or doc_meta.get("covered_topic_ids") or [])}
    scope = str(chunk_meta.get("coverage_scope") or doc_meta.get("coverage_scope") or "").upper()

    if chunk.topic_id == topic.id:
        return 3
    if topic_str in covered_ids:
        return 3 if scope == "TOPICS" else 2
    chunk_unit = chunk.unit_no if chunk.unit_no is not None else doc.unit_no
    if chunk_unit == topic.unit_no:
        if scope == "UNIT" or (chunk.topic_id is None and not covered_ids):
            return 2
    return 0


def retrieve_topic_study_chunks(
    db: Session,
    *,
    classroom_id: uuid.UUID,
    subject_id: uuid.UUID,
    topic: SyllabusTopic,
    limit: int = 12,
) -> list[tuple[DocumentChunk, Document]]:
    """Return uploaded study-material chunks (never syllabus outline) covering `topic`."""
    rows = db.execute(
        select(DocumentChunk, Document)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.subject_id == subject_id,
            or_(DocumentChunk.classroom_id.is_(None), DocumentChunk.classroom_id == classroom_id),
            Document.source_kind.in_(["RESOURCE", "NOTE"]),
        )
        .order_by(Document.created_at.desc(), DocumentChunk.chunk_index)
    ).all()
    scored = []
    for chunk, doc in rows:
        rel = _doc_topic_relevance(doc, chunk, topic)
        if rel > 0:
            scored.append((rel, chunk, doc))
    scored.sort(key=lambda item: (-item[0], item[1].chunk_index))
    return [(chunk, doc) for _, chunk, doc in scored[:limit]]


def retrieve_unit_study_chunks(
    db: Session,
    *,
    classroom_id: uuid.UUID,
    subject_id: uuid.UUID,
    unit_no: int | None,
    limit: int = 12,
) -> list[tuple[DocumentChunk, Document]]:
    """Return uploaded study-material chunks (never syllabus outline) for a unit/classroom."""
    stmt = (
        select(DocumentChunk, Document)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.subject_id == subject_id,
            or_(DocumentChunk.classroom_id.is_(None), DocumentChunk.classroom_id == classroom_id),
            Document.source_kind.in_(["RESOURCE", "NOTE"]),
        )
    )
    if unit_no is not None:
        stmt = stmt.where(or_(DocumentChunk.unit_no == unit_no, Document.unit_no == unit_no))
    rows = db.execute(stmt.order_by(Document.created_at.desc(), DocumentChunk.chunk_index)).all()
    filtered = [(chunk, doc) for chunk, doc in rows if _is_study_material_document(doc)]
    return filtered[:limit]


def topic_material_availability(
    db: Session,
    *,
    classroom_id: uuid.UUID,
    subject_id: uuid.UUID,
    topics: list[SyllabusTopic],
) -> dict[str, dict]:
    """Compute which syllabus topics and units have indexed teacher study notes."""
    docs = db.scalars(
        select(Document).where(
            Document.subject_id == subject_id,
            or_(Document.classroom_id.is_(None), Document.classroom_id == classroom_id),
            Document.source_kind.in_(["RESOURCE", "NOTE"]),
            Document.chunk_count > 0,
        )
    ).all()
    study_docs = [doc for doc in docs if _is_study_material_document(doc)]
    chunk_rows = (
        db.execute(
            select(DocumentChunk.document_id, DocumentChunk.topic_id, DocumentChunk.unit_no)
            .where(DocumentChunk.document_id.in_([d.id for d in study_docs]))
        ).all()
        if study_docs
        else []
    )
    chunk_topics_by_doc: dict[uuid.UUID, set[uuid.UUID]] = {}
    chunk_units_by_doc: dict[uuid.UUID, set[int]] = {}
    for doc_id, c_topic_id, c_unit_no in chunk_rows:
        if c_topic_id is not None:
            chunk_topics_by_doc.setdefault(doc_id, set()).add(c_topic_id)
        if c_unit_no is not None:
            chunk_units_by_doc.setdefault(doc_id, set()).add(c_unit_no)

    availability: dict[str, dict] = {}
    for row in topics:
        if row.kind.value != "TOPIC":
            continue
        matched_titles: list[str] = []
        topic_id_str = str(row.id)
        for doc in study_docs:
            meta = doc.meta or {}
            covered = {str(x) for x in (meta.get("covered_topic_ids") or [])}
            scope = str(meta.get("coverage_scope") or "").upper()
            doc_units = chunk_units_by_doc.get(doc.id, set())
            if doc.unit_no is not None:
                doc_units.add(doc.unit_no)
            doc_topics = chunk_topics_by_doc.get(doc.id, set())

            covers = (
                row.id in doc_topics
                or topic_id_str in covered
                or (row.unit_no in doc_units and (scope == "UNIT" or (not doc_topics and not covered)))
            )
            if covers and doc.title not in matched_titles:
                matched_titles.append(doc.title)
        availability[topic_id_str] = {
            "has_notes": bool(matched_titles),
            "note_count": len(matched_titles),
            "note_titles": matched_titles,
        }

    # Summarize per-unit coverage counts for convenience.
    for row in topics:
        if row.kind.value != "UNIT":
            continue
        unit_topic_items = [t for t in topics if t.kind.value == "TOPIC" and t.unit_no == row.unit_no]
        noted_titles: list[str] = []
        noted_topics = 0
        for item in unit_topic_items:
            info = availability.get(str(item.id), {})
            if info.get("has_notes"):
                noted_topics += 1
                for title in info.get("note_titles") or []:
                    if title not in noted_titles:
                        noted_titles.append(title)
        availability[str(row.id)] = {
            "has_notes": noted_topics > 0,
            "note_count": len(noted_titles),
            "noted_topics_count": noted_topics,
            "total_topics_count": len(unit_topic_items),
            "note_titles": noted_titles,
        }
    return availability
