import logging
import time

from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from app.config import settings
from app.constants import DEFAULT_LLM_MODEL, DEFAULT_LLM_TEMPERATURE, DEFAULT_TOP_K
from app.graph.state import GraphState
from app.vectorstore import get_retriever

logger = logging.getLogger(__name__)

# Lower temperature for deterministic grading & rewriting
llm = ChatOpenAI(
    model=DEFAULT_LLM_MODEL,
    temperature=DEFAULT_LLM_TEMPERATURE,
    api_key=settings.openai_api_key,
    streaming=True,
)


class GradeDocuments(BaseModel):
    """Binary score for relevance check on retrieved documents."""

    binary_score: str = Field(
        description="Documents are relevant to the question, 'yes' or 'no'"
    )


structured_llm_grader = llm.with_structured_output(GradeDocuments)

grade_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            """
            You are a grader assessing relevance of a retrieved document to a user question. 
            If the document contains keyword(s) or semantic meaning related to the question, 
            grade it as relevant. Give a binary score 'yes' or 'no'.
            """,
        ),
        (
            "human",
            "Retrieved document:\n\n{document}\n\nUser question: {question}",
        ),
    ]
)
retrieval_grader = grade_prompt | structured_llm_grader

rewrite_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            """
            You are a query rewriter that converts an input question into a cleaner, 
            more specific search query optimized for vectorstore retrieval.
            """,
        ),
        (
            "human",
            """
            Here is the initial question:\n\n{question}\n\n
            Formulate an improved standalone search query. Output only the rewritten query.
            """,
        ),
    ]
)
question_rewriter = rewrite_prompt | llm

generate_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            """
            You are a helpful AI assistant answering questions strictly based on the provided context. 
            If the context is empty or does not contain the answer, clearly say that the ingested documents 
            do not contain enough information to answer the question.
            """,
        ),
        (
            "human",
            """
            Question: {question}\n\nContext:\n{context}\n\nAnswer:
            """,
        ),
    ]
)
rag_chain = generate_prompt | llm


async def retrieve(state: GraphState) -> dict:
    """Retrieve documents from pgvector."""
    question = state["question"]
    retriever = get_retriever(k=DEFAULT_TOP_K)
    documents = await retriever.ainvoke(question)
    logger.info(
        "retrieve: fetched %d documents for query='%s'", len(documents), question
    )
    return {"documents": documents}


async def grade_documents(state: GraphState) -> dict:
    """Filter retrieved documents for relevance using structured LLM output."""
    question = state["question"]
    documents = state["documents"]

    filtered_docs: list[Document] = []
    for doc in documents:
        score = await retrieval_grader.ainvoke(
            {"question": question, "document": doc.page_content}
        )
        if score.binary_score.strip().lower() == "yes":
            filtered_docs.append(doc)

    logger.info(
        "grade_documents: kept %d/%d relevant documents",
        len(filtered_docs),
        len(documents),
    )
    return {"documents": filtered_docs}


async def rewrite_query(state: GraphState) -> dict:
    """Rewrite the query for a better retrieval attempt and increment retry_count."""
    question = state["question"]
    better_question = await question_rewriter.ainvoke({"question": question})
    rewritten = better_question.context.strip()
    retry_count = state.get("retry_count", 0) + 1
    logger.info(
        "rewrite_query (attempt %d): '%s' -> '%s'", retry_count, question, rewritten
    )
    return {"question": rewritten, "retry_count": retry_count}


async def generate(state: GraphState) -> dict:
    """Generate final answer grounded in filtered documents."""
    original_question = state["original_question"]
    documents = state["documents"]

    context = "\n\n---\n\n".join(
        f"[Source: {doc.metadata.get('source', 'unknown')}, Page: {doc.metadata.get('page', '?')}]\n{doc.page_content}"
        for doc in documents
    )

    response = await rag_chain.ainvoke(
        {"question": original_question, "context": context}
    )

    return {"generation": response.content}
