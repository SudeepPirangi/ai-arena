import logging

from fastapi import APIRouter, FastAPI, File, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import settings
from app.constants import RATE_LIMIT_INGEST, RATE_LIMIT_QUERY, RATE_LIMIT_READ
from app.ingestion import (
    delete_all_documents,
    delete_document_by_source,
    ingest_pdf,
    list_ingested_documents,
)
from app.monitoring import RequestMonitoringMiddleware
from app.schemas import (
    DeleteAllDocumentsResponse,
    DeleteDocumentResponse,
    DocumentListResponse,
    IngestResponse,
    QueryRequest,
)
from app.streaming import stream_crag_events

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

limiter = Limiter(key_func=get_remote_address)

app = FastAPI(title="AI Arena - Corrective RAG Service", version="0.1.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(RequestMonitoringMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_router = APIRouter(prefix="/api")


@api_router.get("/health")
async def health_check():
    return {
        "status": "ok",
        "collection": settings.collection_name,
    }


@api_router.post(
    "/document/ingest",
    response_model=IngestResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit(RATE_LIMIT_INGEST)
async def upload_pdf(request: Request, file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            details="Only PDF files (.pdf) are supported.",
        )

    try:
        file_bytes = await file.read()
        if not file_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                details="Uploaded file is empty.",
            )
        result = await ingest_pdf(file.filename, file_bytes)
        return result
    except ValueError as exc:
        logger.exception("Unexpected error ingesting PDF '%s'", file.filename)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to ingest PDF.",
        ) from exc


@api_router.get("/documents", response_model=DocumentListResponse)
@limiter.limit(RATE_LIMIT_READ)
async def get_documents(request: Request):
    try:
        docs = await list_ingested_documents()
        return {
            "collection": settings.collection_name,
            "total_documents": len(docs),
            "documents": docs,
        }
    except Exception as exc:
        logger.exception("Failed to list ingested documents")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch ingested documents.",
        ) from exc


@api_router.delete("/document/{source}", response_model=DeleteDocumentResponse)
async def remove_document(source: str):
    try:
        deleted = await delete_document_by_source(source)
        if deleted == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No ingested chunks found for '{source}'.",
            )
        return {
            "status": "deleted",
            "source": source,
            "chunks_deleted": deleted,
            "collection": settings.collection_name,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to delete document '%s'", source)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete document.",
        ) from exc


@api_router.delete("/documents", response_model=DeleteAllDocumentsResponse)
async def remove_all_documents():
    try:
        deleted = await delete_all_documents()
        return {
            "status": "delete_all",
            "chunks_deleted": deleted,
            "collection": settings.collection_name,
        }
    except Exception as exc:
        logger.exception("Failed to delete all documents.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete all documents.",
        ) from exc


@api_router.post("/chat/stream")
@limiter.limit(RATE_LIMIT_QUERY)
async def chat_stream(request: Request, payload: QueryRequest):
    return StreamingResponse(
        stream_crag_events(payload.question),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            # Prevents Nginx / reverse proxies from buffering SSE chunks
            "X-Accel-Buffering": "no",
        },
    )


app.include_router(api_router)
