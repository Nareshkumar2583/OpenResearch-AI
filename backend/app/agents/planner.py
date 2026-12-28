from .base import GenerativeAgent


class Planner(GenerativeAgent):
    async def run(self, state):
        topic = state["query"]
        plan, warning = await self.generate(
            state, f"Briefly plan an adoption pilot review for {topic}.",
            f"Review the fictional pilot for this topic — {topic}\nCompare outcomes and check for bias.")
        return dict(research_plan=plan, warning=warning)
