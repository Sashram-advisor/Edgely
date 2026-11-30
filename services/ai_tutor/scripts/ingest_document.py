"""Turn one PDF into a citable tutor document.

Reads the PDF, stores the file in the Supabase ``documents`` bucket, writes
``documents`` and ``document_chunks`` rows, then fills the 1536-dimension
embeddings. Retrieval only cites a document whose status is ``ready`` and whose
chunks have embeddings, so the status flips to ``ready`` after that write.

    ENV_FILE=../../backend/.env python scripts/ingest_document.py \
        --pdf guide.pdf --certification-id 1 --title "Exam guide"

Requires SUPABASE_URL, SUPABASE_SECRET_KEY, and the embedding key selected by
EMBEDDING_PROVIDER (GEMINI_API_KEY when the provider is gemini).
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path

from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.config import get_settings  # noqa: E402
from backend.app.db import get_db  # noqa: E402
from backend.app.embeddings import embed_documents  # noqa: E402

BUCKET = "documents"
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 150
MIN_CHUNK_CHARS = 40


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split one page into overlapping passages, breaking on whitespace when possible."""
    cleaned = " ".join(text.split())
    if len(cleaned) < MIN_CHUNK_CHARS:
        return []
    if len(cleaned) <= size:
        return [cleaned]

    passages: list[str] = []
    start = 0
    while start < len(cleaned):
        end = min(start + size, len(cleaned))
        if end < len(cleaned):
            split_at = cleaned.rfind(" ", start, end)
            if split_at > start + size // 2:
                end = split_at
        piece = cleaned[start:end].strip()
        if len(piece) >= MIN_CHUNK_CHARS:
            passages.append(piece)
        if end >= len(cleaned):
            break
        start = max(end - overlap, start + 1)
    return passages


def pages_of(pdf_path: Path) -> list[tuple[int, str]]:
    reader = PdfReader(str(pdf_path))
    pages: list[tuple[int, str]] = []
    for number, page in enumerate(reader.pages, start=1):
        for passage in chunk_text(page.extract_text() or ""):
            pages.append((number, passage))
    return pages


def _embedding_input(title: str, content: str) -> str:
    return f"{title}\n\n{content}"


def _ensure_bucket(db) -> None:
    existing = {bucket.id for bucket in db.storage.list_buckets()}
    if BUCKET not in existing:
        db.storage.create_bucket(BUCKET, options={"public": False})


def ingest(pdf_path: Path, certification_id: int, title: str, uploaded_by: int | None) -> int:
    passages = pages_of(pdf_path)
    if not passages:
        raise SystemExit(f"No extractable text in {pdf_path.name}. A scanned PDF needs a text layer first.")

    settings = get_settings()
    db = get_db()
    _ensure_bucket(db)

    object_path = f"certifications/{certification_id}/{pdf_path.name}"
    db.storage.from_(BUCKET).upload(
        object_path,
        pdf_path.read_bytes(),
        file_options={"content-type": "application/pdf", "upsert": "true"},
    )
    blob_path = f"{BUCKET}/{object_path}"

    document = (
        db.table("documents")
        .insert(
            {
                "certification_id": certification_id,
                "title": title,
                "blob_path": blob_path,
                "status": "processing",
                "uploaded_by": uploaded_by,
            }
        )
        .execute()
        .data[0]
    )
    document_id = document["id"]

    try:
        rows = [
            {
                "document_id": document_id,
                "chunk_index": index,
                "content": content,
                "metadata": {"page": page, "section": "ingest"},
                "exam_domain_id": None,
            }
            for index, (page, content) in enumerate(passages)
        ]
        inserted = db.table("document_chunks").insert(rows).execute().data

        vectors = embed_documents([_embedding_input(title, row["content"]) for row in inserted])
        now = datetime.now(timezone.utc).isoformat()
        for row, vector in zip(inserted, vectors):
            text = _embedding_input(title, row["content"])
            db.table("document_chunks").update(
                {
                    "embedding": vector,
                    "embedding_model": settings.embedding_model,
                    "content_hash": hashlib.sha256(text.encode()).hexdigest(),
                    "embedded_at": now,
                }
            ).eq("id", row["id"]).execute()

        db.table("documents").update({"status": "ready"}).eq("id", document_id).execute()
    except Exception:
        db.table("documents").update({"status": "failed"}).eq("id", document_id).execute()
        raise

    print(f"document id={document_id} status=ready chunks={len(inserted)} blob={blob_path}")
    return document_id


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest one PDF into the tutor corpus.")
    parser.add_argument("--pdf", required=True, type=Path)
    parser.add_argument("--certification-id", required=True, type=int)
    parser.add_argument("--title", default=None)
    parser.add_argument("--uploaded-by", type=int, default=None)
    args = parser.parse_args()
    pdf_path = args.pdf.expanduser().resolve()
    if not pdf_path.is_file():
        raise SystemExit(f"PDF not found: {pdf_path}")
    ingest(pdf_path, args.certification_id, args.title or pdf_path.stem, args.uploaded_by)


if __name__ == "__main__":
    main()
