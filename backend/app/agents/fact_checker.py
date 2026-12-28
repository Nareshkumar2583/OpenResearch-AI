def normalize(text):
    return " ".join(text.casefold().split())


def verify(parts, sources):
    matches = []
    for part in parts:
        refs = [n for n, source in enumerate(sources, 1)
                if normalize(part) == normalize(source["snippet"])]
        matches.append(dict(claim=part, references=refs))
    count = sum(bool(match["references"]) for match in matches)
    status = "unsupported"
    if count:
        status = "supported" if count == len(parts) else "partially supported"
    return dict(label="DEMO DATA", status=status, claims=matches,
                needs_research=status != "supported")


class FactChecker:
    async def run(self, state):
        return {"verification_results": [
            verify(parts, state["search_results"]) for parts in state["research_findings"]
        ]}
