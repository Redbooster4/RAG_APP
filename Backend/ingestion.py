"""Small deterministic ingestion primitives usable from an n8n Code node or Python.

This module does not call Qdrant or Google Drive. Orchestration and credentials remain
in n8n; callers should only switch registry state after all new points are written.
"""
import hashlib
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

REGISTRY_NAMESPACE = uuid.UUID("499f528e-3dd9-4a2d-a9b7-8c956ce39ec2")


def extract_pdf_pages(pdf_bytes: bytes) -> list[dict]:
    """Extract text one physical PDF page at a time, with real 1-based page indexes."""
    import pymupdf

    if not pdf_bytes:
        raise ValueError("PDF content is empty")
    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
            return [{"page_number": index + 1, "text": page.get_text("text")}
                    for index, page in enumerate(document)]
    except Exception as exc:
        raise ValueError("Could not parse PDF bytes") from exc


def document_checksum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stable_chunk_id(file_id: str, checksum: str, chunk_index: int) -> str:
    identity = f"{file_id}:{checksum}:{chunk_index}"
    return str(uuid.uuid5(REGISTRY_NAMESPACE, identity))


def page_aware_chunks(pages: list[dict], *, file_name: str, file_id: str,
                      checksum: str, document_version: str | None = None,
                      max_chars: int = 1800, overlap: int = 200) -> list[dict]:
    """Split extracted per-page text while preserving actual 1-based PDF pages.

    Each input page must provide its real `page_number` and text. This function
    never guesses pages from PDF line metadata. Cross-page chunks retain a range.
    """
    if max_chars <= 0 or overlap < 0 or overlap >= max_chars:
        raise ValueError("Require max_chars > overlap >= 0")
    segments = []
    for page in pages:
        page_number = page.get("page_number")
        text = page.get("text")
        if not isinstance(page_number, int) or page_number < 1:
            raise ValueError("Every extracted page requires its real positive page_number")
        if isinstance(text, str) and text.strip():
            segments.append((page_number, text.strip(), page.get("section") or page.get("article")))
    # Character windows are constructed from text in PDF order. Store source spans
    # as the min/max page intersecting each window, including page-boundary chunks.
    joined_parts, spans = [], []
    cursor = 0
    refs_by_page = {}
    for page_number, text, reference in segments:
        if joined_parts:
            joined_parts.append("\n")
            cursor += 1
        start = cursor
        joined_parts.append(text)
        cursor += len(text)
        spans.append((start, cursor, page_number))
        if reference:
            refs_by_page[page_number] = str(reference)
    whole = "".join(joined_parts)
    chunks, start, index = [], 0, 0
    while start < len(whole):
        end = min(start + max_chars, len(whole))
        relevant = [page for left, right, page in spans if right > start and left < end]
        if whole[start:end].strip() and relevant:
            record = {"id": stable_chunk_id(file_id, checksum, index),
                "text": whole[start:end].strip(), "file_name": file_name, "file_id": file_id,
                "page_start": min(relevant), "page_end": max(relevant), "chunk_index": index,
                "document_version": document_version, "checksum": checksum,
                "ingested_at": datetime.now(timezone.utc).isoformat()}
            # A section/article is included only if the extraction supplied a
            # reliable explicit reference for every intersecting page segment.
            intersecting_pages = {page_no for left, right, page_no in spans if right > start and left < end}
            refs = {refs_by_page[page_no] for page_no in intersecting_pages if page_no in refs_by_page}
            if len(refs) == 1 and all(page_no in refs_by_page for page_no in intersecting_pages):
                record["section"] = next(iter(refs))
            chunks.append(record)
            index += 1
        if end == len(whole):
            break
        start = end - overlap
    return chunks


class IngestionRegistry:
    """SQLite registry for local pipelines; use a shared store for multi-worker n8n."""
    def __init__(self, path: str | Path = "ingestion_registry.sqlite3"):
        self.path = str(path)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS documents (
                file_id TEXT PRIMARY KEY, file_name TEXT NOT NULL, checksum TEXT NOT NULL,
                document_version TEXT, point_ids_json TEXT NOT NULL, updated_at TEXT NOT NULL)""")

    def _connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def get(self, file_id: str) -> dict | None:
        import json
        with self._connect() as db:
            row = db.execute("SELECT * FROM documents WHERE file_id=?", (file_id,)).fetchone()
        if not row:
            return None
        value = dict(row)
        value["point_ids"] = json.loads(value.pop("point_ids_json"))
        return value

    def needs_ingestion(self, file_id: str, checksum: str) -> bool:
        current = self.get(file_id)
        return current is None or current["checksum"] != checksum

    def record_success(self, *, file_id: str, file_name: str, checksum: str,
                       document_version: str | None, point_ids: list[str]) -> None:
        import json
        with self._connect() as db:
            db.execute("""INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(file_id) DO UPDATE SET file_name=excluded.file_name,
                checksum=excluded.checksum, document_version=excluded.document_version,
                point_ids_json=excluded.point_ids_json, updated_at=excluded.updated_at""",
                (file_id, file_name, checksum, document_version,
                 json.dumps(point_ids), datetime.now(timezone.utc).isoformat()))
