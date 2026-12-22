import json
import logging
import time
from collections.abc import AsyncGenerator

from app.constants import NodeName
from app.graph.workflow import crag_app

logger = logging.getLogger("crag.streaming")

NODE_STATUS_LABELS: dict[str, str] = {
    NodeName.RETRIEVE: "Retrieving relevant chunks from pgvector...",
    NodeName.GRADE_DOCUMENTS: "Grading document relevance...",
    NodeName.REWRITE_QUERY: "Documents irrelevant - rewriting search query...",
    NodeName.GENERATE: "Generating grounded answer...",
}


def _format_sse(event: str, data: dict) -> str:
    """Formats a Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def stream_crag_events(question: str) -> AsyncGenerator[str, None]:
    """Runs the CRAG StateGraph and yields multiplexed SSE frames for node updates and tokens."""
    initial_state = {
        "question": question,
        "original_question": question,
        "documents": [],
        "generation": "",
        "retry_count": 0,
    }
    start = time.perf_counter()

    try:
        async for mode, chunk in crag_app.astream(
            initial_state,
            stream_mode=["updates", "messages"],
        ):
            if mode == "updates":
                # chunk is a dict: {node_name: partial_state_update}
                for node_name, state_update in chunk.items():
                    label = NODE_STATUS_LABELS.get(node_name, f"Running {node_name}...")
                    payload: dict = {"node": node_name, "label": label}

                    # Attach lightweight observability metadata for the UI timeline
                    if node_name == NodeName.RETRIEVE:
                        payload["docs_count"] = len(state_update.get("documents", []))
                    elif node_name == NodeName.GRADE_DOCUMENTS:
                        payload["relevant_docs_count"] = len(
                            state_update.get("documents", [])
                        )
                    elif node_name == NodeName.REWRITE_QUERY:
                        payload["rewritten_query"] = state_update.get("question", "")
                        payload["retry_count"] = state_update.get("retry_count", 0)

                    yield _format_sse("node", payload)

            elif mode == "messages":
                # chunk is a tuple: (message_chunk, metadata)
                message_chunk, metadata = chunk
                current_node = metadata.get("langgraph_node")
                token = getattr(message_chunk, "content", "")

                # Only stream final answer tokens from the GENERATE node
                if current_node == NodeName.GENERATE and token:
                    yield _format_sse("token", {"content": token})

        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        yield _format_sse("done", {"status": "completed", "duration_ms": elapsed_ms})

    except Exception as exc:
        logger.exception("SSE stream failed for question='%s'", question)
        yield _format_sse("error", {"detail": str(exc)})
