"""Structured agri-supply-chain evidence comparison table extracted from retrieved snippets."""
import csv
import io
import re

FOCUS_GROUPS = [
    ("Cold chain / Storage", ("cold storage", "cold chain", "refrigeration", "cooling", "spoilage", "thermal")),
    ("Food waste / Forecasting", ("food waste", "forecast", "demand", "unsold", "inventory", "spoil")),
    ("Solar / Clean Energy", ("solar", "rooftop", "photovoltaic", "grid", "electricity", "energy")),
    ("Crop monitoring / Precision Ag", ("drone", "aerial", "crop", "scouting", "sensor", "iot", "harvest")),
    ("Supply chain / Logistics", ("farm", "cooperative", "delivery", "transport", "supply chain", "postharvest", "post-harvest")),
]

METRIC_RE = re.compile(
    r"(\b\d+(?:\.\d+)?%|\bfell\b|\breduced\b|\bincreased\b|\bimproved\b|\bsaved\b|\bdrop(?:ped)?\b|\bminutes\b|\bhours\b|\bcrates\b|\bcartons\b)",
    re.IGNORECASE,
)
CAVEAT_RE = re.compile(
    r"(\bexcluded\b|\bonly\b|\bno comparison\b|\blimited\b|\bsmall sample\b|\bwithout\b|\brequired\b|\bcaveat\b|\bseason\b)",
    re.IGNORECASE,
)


def _split_clauses(text: str) -> list[str]:
    return [c.strip() for c in re.split(r"(?<=[.!?])\s+|;\s*", text) if c.strip()]


def _detect_focus(text: str) -> str:
    lowered = text.casefold()
    for label, terms in FOCUS_GROUPS:
        if any(term in lowered for term in terms):
            return label
    return "General research"


def _extract_outcome(clauses: list[str]) -> str:
    matches = [c for c in clauses if METRIC_RE.search(c)]
    return " ".join(matches[:2]) if matches else "Not quantified in excerpt"


def _extract_caveat(clauses: list[str]) -> str:
    matches = [c for c in clauses if CAVEAT_RE.search(c)]
    return " ".join(matches[:2]) if matches else "Check full paper for study limitations"


def _extract_intervention(clauses: list[str], title: str) -> str:
    for clause in clauses:
        if not METRIC_RE.search(clause) and not CAVEAT_RE.search(clause):
            return clause if len(clause) <= 140 else clause[:137] + "…"
    return title if len(title) <= 120 else title[:117] + "…"


def build_comparison_table(sources: list[dict]) -> list[dict]:
    """Build structured comparison rows from retrieved search_results without inventing data."""
    rows = []
    for index, source in enumerate(sources, 1):
        title = (source.get("title") or "Untitled source").strip()
        snippet = (source.get("snippet") or "").strip()
        clauses = _split_clauses(snippet)
        combined = f"{title} {snippet}"
        year = source.get("year")
        label = f"[{index}] {title}" + (f" ({year})" if year else "")
        rows.append(
            {
                "index": index,
                "source": label,
                "url": source.get("url"),
                "focus": _detect_focus(combined),
                "intervention": _extract_intervention(clauses, title),
                "outcome": _extract_outcome(clauses),
                "caveats": _extract_caveat(clauses),
            }
        )
    return rows


def comparison_to_markdown(rows: list[dict]) -> str:
    if not rows:
        return ""
    header = "| Source | Focus | Intervention | Reported Outcome | Caveats |\n|---|---|---|---|---|"
    body = []
    for row in rows:
        cells = [
            str(row.get(k, "")).replace("|", "\\|").replace("\n", " ")
            for k in ("source", "focus", "intervention", "outcome", "caveats")
        ]
        body.append("| " + " | ".join(cells) + " |")
    return "\n".join([header, *body])


def comparison_to_csv(rows: list[dict]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Source", "URL", "Focus", "Intervention", "Reported Outcome", "Caveats"])
    for row in rows:
        writer.writerow([
            row.get("source", ""),
            row.get("url") or "",
            row.get("focus", ""),
            row.get("intervention", ""),
            row.get("outcome", ""),
            row.get("caveats", ""),
        ])
    return output.getvalue()
