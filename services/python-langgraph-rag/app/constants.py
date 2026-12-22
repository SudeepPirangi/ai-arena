from enum import StrEnum


class NodeName(StrEnum):
    RETRIEVE = "retrieve"
    GRADE_DOCUMENTS = "grade_documents"
    REWRITE_QUERY = "rewrite_query"
    GENERATE = "generate"


# LLM & RAG Configuration
DEFAULT_LLM_MODEL = "gpt-4o-mini"
DEFAULT_LLM_TEMPERATURE = 0.0
DEFAULT_TOP_K = 4
MAX_RETRIES = 2

# Rate limiting Defaults
RATE_LIMIT_INGEST = "5/minute"
RATE_LIMIT_QUERY = "20/minute"
RATE_LIMIT_READ = "60/minute"
