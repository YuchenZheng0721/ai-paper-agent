from __future__ import annotations

import os
from typing import Iterable

import requests

from ..models import Paper


S2_SEARCH = "https://api.semanticscholar.org/graph/v1/paper/search"


class SemanticScholarSource:
    def __init__(self, api_key_env: str = "SEMANTIC_SCHOLAR_API_KEY", limit: int = 30):
        self.api_key_env = api_key_env
        self.limit = limit

    def fetch(self, topics: Iterable[str]) -> list[Paper]:
        papers: list[Paper] = []
        headers = {}
        api_key = os.environ.get(self.api_key_env, "")
        if api_key:
            headers["x-api-key"] = api_key
        for topic in topics:
            params = {
                "query": topic,
                "limit": self.limit,
                "fields": "title,abstract,authors,year,venue,url,openAccessPdf,externalIds,publicationDate,citationCount",
            }
            try:
                response = requests.get(S2_SEARCH, params=params, headers=headers, timeout=45)
                response.raise_for_status()
            except requests.RequestException:
                continue
            for item in response.json().get("data", []):
                paper_id = item.get("paperId")
                if not paper_id:
                    continue
                external = item.get("externalIds") or {}
                pdf_url = (item.get("openAccessPdf") or {}).get("url", "")
                papers.append(
                    Paper(
                        paper_id=f"s2:{paper_id}",
                        title=item.get("title") or "",
                        abstract=item.get("abstract") or "",
                        authors=[a.get("name", "") for a in item.get("authors", []) if a.get("name")],
                        source="semantic_scholar",
                        source_url=item.get("url") or "",
                        pdf_url=pdf_url,
                        venue=item.get("venue") or "",
                        published=str(item.get("publicationDate") or item.get("year") or ""),
                        doi=external.get("DOI", ""),
                        raw=item,
                    )
                )
        return [paper for paper in papers if paper.title]
