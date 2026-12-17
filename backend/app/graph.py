"""Builds the LangGraph that connects the four agents.

    START -> planner -> researcher -> writer -> critic --approved or limit reached--> END
                                        ^          |
                                        +-- not approved (revise) --+

Run one topic from the command line (from the backend folder):
    .\\.venv\\Scripts\\python.exe -m app.graph "Impact of electric vehicles on India's power grid"
"""

import sys
import time

from langgraph.graph import END, START, StateGraph

from app.agents.critic import find_citations, run_critic
from app.agents.planner import run_planner
from app.agents.researcher import run_researcher
from app.agents.writer import run_writer
from app.config import settings
from app.state import ResearchState, initial_state
from app.tools.fetch import fetch_text
from app.tools.search import web_search


def route_after_critic(state: ResearchState, max_revisions: int) -> str:
    """The conditional edge: the decision that makes this an agent loop, not a fixed pipeline.

    The revision limit is what guarantees the loop always ends, even if the
    Critic never approves.
    """
    if state["critique"].get("approved"):
        return "end"
    if state["revision_count"] >= max_revisions:
        return "end"
    return "revise"


def build_graph(llm=None, search_fn=web_search, fetch_fn=fetch_text,
                max_revisions: int = settings.max_revisions, max_pages: int = settings.max_pages):
    """Wire the agents into a compiled LangGraph. Tests pass a fake llm / search / fetch."""
    if llm is None:
        from app.llm import get_llm  # imported here so tests never need a Groq key
        llm = get_llm()

    graph = StateGraph(ResearchState)
    # Each node is a function: state in, partial state update out.
    # The lambdas hand each agent its tools, so the agents stay plain, testable functions.
    graph.add_node("planner", lambda s: run_planner(s, llm))
    graph.add_node("researcher", lambda s: run_researcher(s, search_fn, fetch_fn, max_pages))
    graph.add_node("writer", lambda s: run_writer(s, llm))
    graph.add_node("critic", lambda s: run_critic(s, llm, max_revisions))

    graph.add_edge(START, "planner")
    graph.add_edge("planner", "researcher")
    graph.add_edge("researcher", "writer")
    graph.add_edge("writer", "critic")
    graph.add_conditional_edges(
        "critic",
        lambda s: route_after_critic(s, max_revisions),
        {"revise": "writer", "end": END},
    )
    return graph.compile()


def cited_sources(draft: str, sources: list[dict]) -> list[dict]:
    """Only the sources the final report actually cites. Ids are kept so [n] still matches."""
    cited = set(find_citations(draft))
    return [s for s in sources if s["id"] in cited]


def build_markdown(topic: str, draft: str, sources: list[dict]) -> str:
    """The full downloadable report: title, body and a numbered sources list."""
    lines = [f"# {topic}", "", draft, "", "## Sources", ""]
    lines += [f"{s['id']}. [{s['title']}]({s['url']})" for s in sources]
    return "\n".join(lines) + "\n"


def main(topic: str) -> None:
    start = time.time()
    graph = build_graph()
    seen = 0
    state = None
    # stream_mode="values" yields the whole state after every node, so we can
    # print each new event as soon as its agent finishes.
    for state in graph.stream(initial_state(topic), stream_mode="values"):
        for event in state["events"][seen:]:
            print(f"{time.time() - start:5.0f}s [{event['agent']:>10}] {event['message']}")
            for issue in event["data"].get("issues", []):
                print(f"{'':>19}- {issue}")
        seen = len(state["events"])

    sources = cited_sources(state["draft"], state["sources"])
    print("\n" + "=" * 80 + "\n")
    print(build_markdown(topic, state["draft"], sources))
    print(f"Revisions: {state['revision_count']} | Approved: {state['critique'].get('approved')} "
          f"| Time: {time.time() - start:.0f}s")


if __name__ == "__main__":
    main(" ".join(sys.argv[1:]) or "Impact of electric vehicles on India's power grid")
