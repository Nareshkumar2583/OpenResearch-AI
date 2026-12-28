"""Public scholarly search. Only the question's keywords leave the machine."""
import html
import re
import time
from urllib.parse import urlsplit, urlunsplit

import httpx

ALLOWED_HOSTS = {"doi.org", "openalex.org", "semanticscholar.org", "arxiv.org"}
STOP_WORDS = set(
    "how what can could would should the from for with and are does why do in of a an to is on by my explain give about research me".split()
)


def keywords(question: str) -> str:
    words = re.findall(r"[\w-]+", question.lower())
    return " ".join(dict.fromkeys(w for w in words if w not in STOP_WORDS)) or question


def clean_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def normalize_url(url: str | None) -> str | None:
    if not isinstance(url, str) or not url.strip():
        return None
    link = urlsplit(url.strip())
    scheme = link.scheme.lower()
    host = (link.hostname or "").lower()
    if host == "dx.doi.org":
        host = "doi.org"
    elif host == "www.semanticscholar.org":
        host = "semanticscholar.org"
    if host == "doi.org" and scheme in {"http", "https"}:
        scheme = "https"
    if scheme != "https" or host not in ALLOWED_HOSTS:
        return None
    return urlunsplit((scheme, host, link.path, link.query, ""))


def extract(index) -> str:
    if not isinstance(index, dict):
        return ""
    pairs = []
    for word, positions in index.items():
        if not isinstance(word, str) or not isinstance(positions, list):
            continue
        for pos in positions:
            if isinstance(pos, int):
                pairs.append((pos, word))
    pairs.sort(key=lambda item: item[0])
    return " ".join(word for _, word in pairs)


def snippet(text: str, query: str, max_sentences: int = 2, max_chars: int = 520) -> str:
    clean = clean_text(text)
    if not clean:
        return ""
    terms = set(keywords(query).split())
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", clean) if s]
    if not sentences:
        return ""
    scored = sorted(
        enumerate(sentences),
        key=lambda item: (-len(terms.intersection(re.findall(r"\w+", item[1].lower()))), item[0]),
    )
    chosen_indices = sorted(idx for idx, _ in scored[:max_sentences])
    combined = " ".join(sentences[idx] for idx in chosen_indices)
    if len(combined) > max_chars:
        best = scored[0][1]
        return best if len(best) <= max_chars else best[: max_chars - 1] + "…"
    return combined


def _openalex_authors(row: dict) -> list[str]:
    names = []
    for auth in row.get("authorships") or []:
        if isinstance(auth, dict):
            author = auth.get("author") or {}
            name = author.get("display_name") if isinstance(author, dict) else None
            if isinstance(name, str) and name.strip():
                names.append(name.strip())
    return names[:5]


def _openalex_venue(row: dict) -> str | None:
    loc = row.get("primary_location")
    if isinstance(loc, dict):
        src = loc.get("source")
        if isinstance(src, dict):
            name = src.get("display_name")
            if isinstance(name, str) and name.strip():
                return clean_text(name)[:120]
    return None


def _crossref_authors(row: dict) -> list[str]:
    names = []
    for auth in row.get("author") or []:
        if isinstance(auth, dict):
            parts = [auth.get("given") or "", auth.get("family") or ""]
            full = " ".join(p.strip() for p in parts if isinstance(p, str) and p.strip())
            if full:
                names.append(full)
    return names[:5]


def _crossref_year(row: dict) -> int | None:
    issued = row.get("issued")
    if isinstance(issued, dict):
        parts = issued.get("date-parts")
        if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
            year = parts[0][0]
            if isinstance(year, int):
                return year
    return None


class AcademicSearch:
    def __init__(self, mailto: str = "", cache_ttl: int = 300):
        self.mailto = mailto.strip()
        self.cache_ttl = cache_ttl
        self._cache: dict[tuple[str, int, int], tuple[float, list[dict]]] = {}

    def _headers(self) -> dict[str, str]:
        agent = "OpenResearchAI/1.0"
        if self.mailto:
            agent = f"{agent} (mailto:{self.mailto})"
        return {"User-Agent": agent}

    def _with_mailto(self, params: dict) -> dict:
        if self.mailto:
            return {**params, "mailto": self.mailto}
        return params

    def _parse_rows(self, rows: list[tuple[str, str, str, dict]], topic: str) -> list[dict]:
        results = []
        for raw_title, raw_url, abstract, meta in rows:
            url = normalize_url(raw_url)
            if not url:
                continue
            title = clean_text(raw_title)[:250]
            text = snippet(abstract, topic)
            if title and text:
                item = dict(title=title, url=url, snippet=text)
                for key, val in meta.items():
                    if val:
                        item[key] = val
                results.append(item)
        return results

    async def _search_openalex(self, client: httpx.AsyncClient, query: str, topic: str, limit: int) -> list[dict]:
        response = await client.get(
            "https://api.openalex.org/works",
            params=self._with_mailto({
                "search": query,
                "per_page": limit,
                "select": "id,title,doi,publication_year,authorships,primary_location,abstract_inverted_index",
                "filter": "has_abstract:true",
            }),
        )
        response.raise_for_status()
        items = response.json().get("results") or []
        rows = []
        for row in items[:limit]:
            if not isinstance(row, dict):
                continue
            meta = {
                "authors": _openalex_authors(row),
                "year": row.get("publication_year") if isinstance(row.get("publication_year"), int) else None,
                "venue": _openalex_venue(row),
                "provider": "OpenAlex",
            }
            rows.append((
                row.get("title") or "",
                row.get("doi") or row.get("id") or "",
                extract(row.get("abstract_inverted_index")),
                meta,
            ))
        return self._parse_rows(rows, topic)

    async def _search_crossref(self, client: httpx.AsyncClient, query: str, topic: str, limit: int) -> list[dict]:
        response = await client.get(
            "https://api.crossref.org/works",
            params=self._with_mailto({
                "query.bibliographic": query,
                "rows": limit,
                "filter": "has-abstract:true",
                "select": "title,URL,abstract,author,issued,container-title",
            }),
        )
        response.raise_for_status()
        message = response.json().get("message") or {}
        items = message.get("items") or []
        rows = []
        for row in items[:limit]:
            if not isinstance(row, dict):
                continue
            titles = row.get("title") or []
            venues = row.get("container-title") or []
            venue = clean_text(next(iter(venues), ""))[:120] if isinstance(venues, list) and venues else None
            meta = {
                "authors": _crossref_authors(row),
                "year": _crossref_year(row),
                "venue": venue,
                "provider": "Crossref",
            }
            rows.append((
                next(iter(titles), "") if isinstance(titles, list) else str(titles),
                row.get("URL") or "",
                row.get("abstract") or "",
                meta,
            ))
        return self._parse_rows(rows, topic)

    async def _search_semantic_scholar(self, client: httpx.AsyncClient, query: str, topic: str, limit: int) -> list[dict]:
        response = await client.get(
            "https://api.semanticscholar.org/graph/v1/paper/search",
            params={
                "query": query,
                "limit": limit,
                "fields": "title,url,abstract,authors,year,venue,externalIds",
            },
        )
        response.raise_for_status()
        items = response.json().get("data") or []
        rows = []
        for row in items[:limit]:
            if not isinstance(row, dict):
                continue
            ext = row.get("externalIds") or {}
            doi = ext.get("DOI") if isinstance(ext, dict) else None
            raw_url = f"https://doi.org/{doi}" if isinstance(doi, str) and doi.strip() else (row.get("url") or "")
            authors = [
                a.get("name").strip()
                for a in (row.get("authors") or [])
                if isinstance(a, dict) and isinstance(a.get("name"), str) and a.get("name").strip()
            ][:5]
            meta = {
                "authors": authors,
                "year": row.get("year") if isinstance(row.get("year"), int) else None,
                "venue": clean_text(row.get("venue") or "")[:120] or None,
                "provider": "Semantic Scholar",
            }
            rows.append((row.get("title") or "", raw_url, row.get("abstract") or "", meta))
        return self._parse_rows(rows, topic)

    async def search(self, topic, plan, iteration, limit):
        if limit <= 0:
            return []
        query = keywords(topic)
        cache_key = (query, iteration, limit)
        if self.cache_ttl > 0 and cache_key in self._cache:
            ts, cached = self._cache[cache_key]
            if time.monotonic() - ts < self.cache_ttl:
                return [dict(item) for item in cached]

        async with httpx.AsyncClient(
            timeout=httpx.Timeout(8, connect=4),
            trust_env=False,
            headers=self._headers(),
        ) as client:
            if iteration == 1:
                results = await self._search_openalex(client, query, topic, limit)
            else:
                try:
                    results = await self._search_crossref(client, query, topic, limit)
                except (httpx.HTTPError, ValueError, KeyError, TypeError):
                    results = []
                if not results:
                    try:
                        results = await self._search_semantic_scholar(client, query, topic, limit)
                    except (httpx.HTTPError, ValueError, KeyError, TypeError):
                        results = []

        if self.cache_ttl > 0 and results:
            self._cache[cache_key] = (time.monotonic(), [dict(item) for item in results])
        return results
