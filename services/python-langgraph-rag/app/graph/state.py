from typing import TypedDict

from langchain_core.documents import Document


class GraphState(TypedDict):
    question: str  # Current active query (may be rewritten)
    original_question: str  # Preserved so final generation answers what the user asked
    documents: list[Document]
    generation: str
    retry_count: int
