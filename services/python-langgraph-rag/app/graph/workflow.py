from langgraph.graph import END, START, StateGraph

from app.constants import MAX_RETRIES, NodeName
from app.graph.nodes import generate, grade_documents, retrieve, rewrite_query
from app.graph.state import GraphState


def decide_to_generate(state: GraphState) -> str:
    """Route to generate if we have relevant docs or hit max retries; otherwise rewrite."""
    documents = state.get("documents", [])
    retry_count = state.get("retry_count", 0)

    if documents:
        return "generate"
    if retry_count >= MAX_RETRIES:
        return "generate"
    return "rewrite_query"


def build_crag_graph():
    workflow = StateGraph(GraphState)

    workflow.add_node(NodeName.RETRIEVE, retrieve)
    workflow.add_node(NodeName.GRADE_DOCUMENTS, grade_documents)
    workflow.add_node(NodeName.REWRITE_QUERY, rewrite_query)
    workflow.add_node(NodeName.GENERATE, generate)

    workflow.add_edge(START, NodeName.RETRIEVE)
    workflow.add_edge(NodeName.RETRIEVE, NodeName.GRADE_DOCUMENTS)
    workflow.add_conditional_edges(
        NodeName.GRADE_DOCUMENTS,
        decide_to_generate,
        {
            NodeName.REWRITE_QUERY: NodeName.REWRITE_QUERY,
            NodeName.GENERATE: NodeName.GENERATE,
        },
    )
    workflow.add_edge(NodeName.REWRITE_QUERY, NodeName.RETRIEVE)
    workflow.add_edge(NodeName.GENERATE, END)

    return workflow.compile()


crag_app = build_crag_graph()
