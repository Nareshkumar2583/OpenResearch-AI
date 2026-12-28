from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from .models import Research, ResearchResult, ResearchSource
from ..agents.comparison import build_comparison_table
from ..graph.state import initial, public


def serialize(row):
    state = initial(row.query, row.execution_mode, row.warning, row.id)
    state.update(created=row.created_at.replace(tzinfo=timezone.utc).isoformat(),
                 execution_status=row.status, error_message=row.error_message,
                 iteration_count=row.iterations)
    result = row.result
    if result:
        if result.final_report.startswith("DEMO DATA"):
            state["label"] = "DEMO DATA"
        sources = [dict(title=s.title, url=s.url, snippet=s.snippet) for s in result.sources]
        state.update(research_plan=result.research_plan, final_report=result.final_report,
                     research_findings=result.research_findings,
                     verification_results=result.verification_results,
                     search_results=sources,
                     evidence_table=build_comparison_table(sources))
    return public(state)


class SqlHistory:
    def __init__(self, engine):
        self.sessions = sessionmaker(engine)

    def get(self, research_id):
        with self.sessions() as session:
            row = session.get(Research, research_id)
            return serialize(row) if row else None

    def recent(self):
        with self.sessions() as session:
            query = select(Research).order_by(Research.created_at.desc(), Research.id.desc()).limit(30)
            return [serialize(row) for row in session.scalars(query)]

    def save(self, item):
        with self.sessions.begin() as session:
            row = session.get(Research, item["research_id"])
            if row is None:
                row = Research(id=item["research_id"], query=item["query"],
                               created_at=datetime.fromisoformat(item["created"]).replace(tzinfo=None))
                session.add(row)
            row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            row.status = item["execution_status"]
            row.execution_mode = item["execution_mode"]
            row.error_message = item["error_message"]
            row.warning = item["warning"]
            row.iterations = item["iteration_count"]
            if row.status != "running":
                result = row.result or ResearchResult(created_at=row.updated_at)
                result.research_plan = item["research_plan"]
                result.research_findings = item["research_findings"]
                result.verification_results = item["verification_results"]
                result.final_report = item["final_report"]
                result.sources = [
                    ResearchSource(title=s["title"], url=s.get("url"), snippet=s["snippet"])
                    for s in item["search_results"]
                ]
                row.result = result
