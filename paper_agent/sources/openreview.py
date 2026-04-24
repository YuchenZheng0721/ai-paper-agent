from __future__ import annotations

import requests

from ..models import Paper


OPENREVIEW_API = "https://api2.openreview.net/notes"


class OpenReviewSource:
    def __init__(self, venues: list[str], max_results: int = 80):
        self.venues = venues
        self.max_results = max_results

    def fetch(self) -> list[Paper]:
        papers: list[Paper] = []
        for venue in self.venues:
            invitation = f"{venue}/-/Submission"
            params = {"invitation": invitation, "limit": self.max_results}
            try:
                response = requests.get(OPENREVIEW_API, params=params, timeout=45)
                response.raise_for_status()
            except requests.RequestException:
                continue
            for note in response.json().get("notes", []):
                content = note.get("content", {})
                title = _content_value(content.get("title"))
                abstract = _content_value(content.get("abstract"))
                authors = _content_list(content.get("authors"))
                pdf_url = f"https://openreview.net/pdf?id={note.get('id')}" if note.get("id") else ""
                papers.append(
                    Paper(
                        paper_id=f"openreview:{note.get('id')}",
                        title=title,
                        abstract=abstract,
                        authors=authors,
                        source="openreview",
                        source_url=f"https://openreview.net/forum?id={note.get('id')}",
                        pdf_url=pdf_url,
                        venue=venue,
                        published=str(note.get("cdate") or ""),
                        updated=str(note.get("mdate") or ""),
                        raw=note,
                    )
                )
        return [paper for paper in papers if paper.title]


def _content_value(value: object) -> str:
    if isinstance(value, dict):
        value = value.get("value", "")
    return str(value or "").strip()


def _content_list(value: object) -> list[str]:
    if isinstance(value, dict):
        value = value.get("value", [])
    if isinstance(value, list):
        return [str(item) for item in value if item]
    return []
