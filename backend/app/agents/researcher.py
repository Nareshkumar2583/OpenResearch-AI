from app.providers import Search, pilot


class Researcher:
    def __init__(self, search: Search, rounds, limit):
        self.search, self.rounds, self.limit = search, rounds, limit

    async def run(self, state):
        step = state["iteration_count"] + 1
        remaining = self.limit - len(state["search_results"])
        count = remaining - 1 if step < self.rounds and remaining > 1 else remaining
        notes = await self.search.search(state["query"], state["research_plan"], step, count)
        # Candidate claims for the fictional adoption study, never evidence themselves.
        setup, outcome, caveat = pilot(state["query"])
        findings = [[setup], [outcome, caveat]]
        return dict(search_results=state["search_results"] + notes[:count],
                    research_findings=findings, iteration_count=step)
