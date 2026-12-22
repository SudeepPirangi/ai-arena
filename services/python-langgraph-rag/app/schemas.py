from pydantic import BaseModel, Field


class IngestResponse(BaseModel):
    status: str
    filename: str
    pages: int
    chunks_replaced: int
    chunks_added: int
    collection: str


class DocumentMetadataSummary(BaseModel):
    source: str
    chunk_count: int
    total_pages: int | None = None
    ingested_at: str | None = None
    collection: str


class DocumentListResponse(BaseModel):
    collection: str
    total_documents: int
    documents: list[DocumentMetadataSummary]


class DeleteDocumentResponse(BaseModel):
    status: str
    source: str
    chunks_deleted: int
    collection: str


class DeleteAllDocumentsResponse(BaseModel):
    status: str
    chunks_deleted: int
    collection: str


class QueryRequest(BaseModel):
    question: str = Field(
        ..., min_length=2, max_length=1000, description="User question for CRAG"
    )
