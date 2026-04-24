from __future__ import annotations

import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Iterable

import requests

from ..models import Paper


ARXIV_API = "https://export.arxiv.org/api/query"
ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV_NS = "{http://arxiv.org/schemas/atom}"


class ArxivSource:
    def __init__(self, categories: list[str], max_results: int = 80, days_back: int = 2):
        self.categories = categories
        self.max_results = max_results
        self.days_back = days_back

    def fetch(self, topics: Iterable[str]) -> list[Paper]:
        query_parts = [f"cat:{cat}" for cat in self.categories]
        topic_terms = [f'all:"{topic}"' for topic in topics]
        search_query = "(" + " OR ".join(query_parts) + ")"
        if topic_terms:
            search_query += " AND (" + " OR ".join(topic_terms) + ")"

        params = {
            "search_query": search_query,
            "start": 0,
            "max_results": self.max_results,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
        response = requests.get(ARXIV_API, params=params, timeout=45)
        response.raise_for_status()
        time.sleep(3)
        return self._parse(response.text)

    def _parse(self, xml_text: str) -> list[Paper]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.days_back + 1)
        root = ET.fromstring(xml_text)
        papers: list[Paper] = []
        for entry in root.findall(f"{ATOM}entry"):
            arxiv_id = entry.findtext(f"{ATOM}id", default="").rsplit("/", 1)[-1]
            title = " ".join(entry.findtext(f"{ATOM}title", default="").split())
            abstract = " ".join(entry.findtext(f"{ATOM}summary", default="").split())
            published = entry.findtext(f"{ATOM}published", default="")
            updated = entry.findtext(f"{ATOM}updated", default="")
            published_dt = _parse_datetime(published)
            if published_dt and published_dt < cutoff:
                continue
            authors = [
                node.findtext(f"{ATOM}name", default="")
                for node in entry.findall(f"{ATOM}author")
            ]
            categories = [
                node.attrib.get("term", "")
                for node in entry.findall(f"{ATOM}category")
                if node.attrib.get("term")
            ]
            pdf_url = ""
            source_url = ""
            doi = entry.findtext(f"{ARXIV_NS}doi", default="")
            for link in entry.findall(f"{ATOM}link"):
                if link.attrib.get("title") == "pdf":
                    pdf_url = link.attrib.get("href", "")
                if link.attrib.get("rel") == "alternate":
                    source_url = link.attrib.get("href", "")
            papers.append(
                Paper(
                    paper_id=f"arxiv:{arxiv_id}",
                    title=title,
                    abstract=abstract,
                    authors=[a for a in authors if a],
                    source="arxiv",
                    source_url=source_url,
                    pdf_url=pdf_url,
                    published=published,
                    updated=updated,
                    doi=doi,
                    categories=categories,
                    raw={"arxiv_id": arxiv_id, "query_url": f"{ARXIV_API}?{urllib.parse.urlencode({'id_list': arxiv_id})}"},
                )
            )
        return papers


def _parse_datetime(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
