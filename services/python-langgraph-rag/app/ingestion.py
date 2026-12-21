import asyncio
import io
import logging
import time
from datetime import datetime, timezone

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from sqlalchemy import text

from app.config import settings
from app.vectorstore import async_engine, vectorstore

logger = logging.getLogger(__name__)


def _extract_and_chunk_pdf(
    filename: str, file_bytes: bytes
) -> tuple[int, list[Document]]:
    """CPU-bound PDF extraction and chunking, run in a worker thread."""
    reader = PdfReader(io.BytesIO(file_bytes))
    total_pages = len(reader.pages)
    if total_pages == 0:
        raise ValueError("Uploaded PDF contains no pages.")

    raw_docs: list[Document] = []
    ingested_at = datetime.now(timezone.utc).isoformat()

    for page_index, page in enumerate(reader.pages, start=1):
        extracted = (page.extract_text() or "").strip()
        if not extracted:
            continue
        raw_docs.append(
            Document(
                page_content=extracted,
                metadata={
                    "source": filename,
                    "page": page_index,
                    "total_pages": total_pages,
                    "file_type": "pdf",
                    "ingested_at": ingested_at,
                },
            )
        )

    if not raw_docs:
        raise ValueError(
            "No extractable text found in PDF (it may be scanned/image-only)."
        )

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=800,
        chunk_overlap=100,
    )
    chunks = splitter.split_documents(raw_docs)

    return total_pages, chunks


async def delete_document_by_source(source: str) -> int:
    """Deletes all chunks for a specific PDF source within the current collection."""
    query = text(
        """
        DELETE FROM langchain_pg_embedding e
        USING langchain_pg_collection c
        WHERE e.collection_id = c.uuid
            AND c.name = :collection_name
            AND e.cmetadata->>'source' = :source
        """
    )
    async with async_engine.begin() as conn:
        result = await conn.execute(
            query,
            {"collection_name": settings.collection_name, "source": source},
        )
        return result.rowcount or 0


async def delete_all_documents() -> int:
    """Deletes all chunks in the current collection."""
    query = text(
        """
        DELETE FROM langchain_pg_embedding e
        USING langchain_pg_collection c
        WHERE e.collection_id = c.uuid
            AND c.name = :collection_name
        """
    )
    async with async_engine.begin() as conn:
        result = await conn.execute(
            query,
            {"collection_name": settings.collection_name},
        )
        return result.rowcount or 0


async def ingest_pdf(filename: str, file_bytes: bytes) -> dict:
    """Extracts text from a PDF, overrides any existing chunks for that filename, and store new embeddings."""
    t0 = time.perf_counter()
    total_pages, chunks = await asyncio.to_thread(
        _extract_and_chunk_pdf, filename, file_bytes
    )
    t1 = time.perf_counter()

    chunks_replaced = await delete_document_by_source(filename)
    t2 = time.perf_counter()

    await vectorstore.aadd_documents(chunks)
    t3 = time.perf_counter()

    logger.info(
        "Ingested '%s': pages=%d, replaced=%d, added=%d | extract=%.2fs, delete=%.2fs, embed_store=%.2fs",
        filename,
        total_pages,
        chunks_replaced,
        len(chunks),
        t1 - t0,
        t2 - t1,
        t3 - t2,
    )

    return {
        "status": "ingested",
        "filename": filename,
        "pages": total_pages,
        "chunks_replaced": chunks_replaced,
        "chunks_added": len(chunks),
        "collection": settings.collection_name,
    }


async def list_ingested_documents() -> list[dict]:
    """Lists unique ingested PDFs and aggregated metadata from pgvector."""
    query = text(
        """
        SELECT
            e.cmetadata->>'source' AS source,
            COUNT(*) AS chunk_count,
            MAX(CAST(e.cmetadata->>'total_pages' AS INTEGER)) AS total_pages,
            MAX(e.cmetadata->>'ingested_at') AS ingested_at
        FROM langchain_pg_embedding e
        JOIN langchain_pg_collection c ON e.collection_id = c.uuid
        WHERE c.name = :collection_name
            AND e.cmetadata->>'source' IS NOT NULL
        GROUP BY e.cmetadata->>'source'
        ORDER BY MAX(e.cmetadata->>'ingested_at') DESC NULLS LAST
        """
    )

    async with async_engine.connect() as conn:
        result = await conn.execute(
            query, {"collection_name": settings.collection_name}
        )
        rows = result.mappings().all()

    return [
        {
            "source": row["source"],
            "chunk_count": row["chunk_count"],
            "total_pages": row["total_pages"],
            "ingested_at": row["ingested_at"],
            "collection": settings.collection_name,
        }
        for row in rows
    ]
