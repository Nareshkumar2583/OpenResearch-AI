from datetime import datetime, timezone
from typing import TypedDict
from uuid import uuid4


class State(TypedDict, total=False):
    research_id: str
    query: str
    research_plan: str
    search_queries: list[str]
    search_results: list[dict]
    research_findings: list[list[str]]
    verification_results: list[dict]
    evidence_table: list[dict]
    final_report: str
    execution_status: str
    error_message: str | None
    iteration_count: int
    execution_mode: str
    warning: str | None
    created: str
    label: str


LABELS = {"web": "Internet · Academic abstracts", "ollama": "Local AI · Unverified",
          "ollama_web": "Internet + local AI · Unverified synthesis"}


def initial(query, mode="mock", warning=None, research_id=None) -> State:
    return State(research_id=research_id or str(uuid4()), query=query, research_plan="",
                 search_queries=[], search_results=[], research_findings=[], verification_results=[],
                 evidence_table=[], final_report="", execution_status="running", error_message=None,
                 iteration_count=0, execution_mode=mode, warning=warning,
                 created=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 label=LABELS.get(mode, "DEMO DATA"))


def public(state):
    notes = [f"{state['label']} [{n}] {s['title']}: {s['snippet']}"
             for n, s in enumerate(state["search_results"], 1)]
    return dict(state, topic=state["query"], plan=state["research_plan"],
                results=notes, iterations=state["iteration_count"], report=state["final_report"])
