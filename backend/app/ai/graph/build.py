"""Assemble the bounded Copilot graph with LangGraph and run it.

Flow (no cycles; bounded by step/tool/deadline counters inside the nodes):

    validate -> route -> [analytics] -> [rag] -> synthesize -> check -> END

``route`` picks which evidence nodes run via conditional edges:
- clarification / unsupported / rejected  -> straight to synthesize
- data templates (and/or free-form SQL)   -> analytics (then rag if a SOP query was planned)
- SOP only                                -> rag
A ``recursion_limit`` is also set when invoking, as defence in depth.
"""
from __future__ import annotations

from functools import lru_cache

from langgraph.graph import END, START, StateGraph

from app.ai.graph import nodes
from app.ai.graph.state import CopilotContext, GraphState


def _wrap(fn):
    def node(state: GraphState) -> GraphState:
        return {"ctx": fn(state["ctx"])}
    node.__name__ = fn.__name__
    return node


def _after_route(state: GraphState) -> str:
    ctx = state["ctx"]
    if ctx.status == "rejected" or ctx.intent in ("clarification", "unsupported"):
        return "synthesize"
    if ctx.plan_templates or ctx.freeform_sql:
        return "analytics"
    if ctx.rag_query:
        return "rag"
    return "synthesize"


def _after_analytics(state: GraphState) -> str:
    return "rag" if state["ctx"].rag_query else "synthesize"


@lru_cache
def build_graph():
    g = StateGraph(GraphState)
    g.add_node("validate", _wrap(nodes.validate_node))
    g.add_node("route", _wrap(nodes.route_node))
    g.add_node("analytics", _wrap(nodes.analytics_node))
    g.add_node("rag", _wrap(nodes.rag_node))
    g.add_node("synthesize", _wrap(nodes.synthesize_node))
    g.add_node("check", _wrap(nodes.check_node))

    g.add_edge(START, "validate")
    g.add_edge("validate", "route")
    g.add_conditional_edges("route", _after_route,
                            {"analytics": "analytics", "rag": "rag", "synthesize": "synthesize"})
    g.add_conditional_edges("analytics", _after_analytics, {"rag": "rag", "synthesize": "synthesize"})
    g.add_edge("rag", "synthesize")
    g.add_edge("synthesize", "check")
    g.add_edge("check", END)
    return g.compile()


def run_graph(ctx: CopilotContext) -> CopilotContext:
    """Execute the compiled graph for one question. Returns the mutated context."""
    recursion_limit = max(12, ctx.config.max_steps + 4)
    result = build_graph().invoke({"ctx": ctx}, config={"recursion_limit": recursion_limit})
    return result["ctx"]


__all__ = ["build_graph", "run_graph"]
