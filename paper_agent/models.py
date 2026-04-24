from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class Paper:
    paper_id: str
    title: str
    abstract: str = ""
    authors: list[str] = field(default_factory=list)
    source: str = ""
    source_url: str = ""
    pdf_url: str = ""
    venue: str = ""
    published: str = ""
    updated: str = ""
    doi: str = ""
    code_url: str = ""
    project_url: str = ""
    categories: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)
    discovered_at: str = field(default_factory=utc_now_iso)


@dataclass(slots=True)
class PaperScore:
    paper_id: str
    novelty: float = 0
    evidence: float = 0
    reproducibility: float = 0
    engineering_value: float = 0
    trend_relevance: float = 0
    risk: float = 0
    audience_fit: float = 0
    final_score: float = 0
    priority: str = "Archive"
    reasons: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ParsedPaper:
    paper_id: str
    markdown_path: str
    images_dir: str = ""
    json_path: str = ""
    parser: str = ""
    page_count: int | None = None
    created_at: str = field(default_factory=utc_now_iso)


@dataclass(slots=True)
class RoleAnalysis:
    paper_id: str
    role: str
    verdict: str
    confidence: float = 0.5
    evidence_refs: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=utc_now_iso)


@dataclass(slots=True)
class PaperCore:
    paper_id: str
    title: str
    one_liner: str
    problem: str
    why_hard: str
    main_idea: str
    method_steps: list[str]
    claimed_contributions: list[str]
    actual_contributions: list[str]
    datasets: list[str]
    metrics: list[str]
    key_results: list[str]
    limitations: list[str]
    code_status: str
    reproduction_plan: list[str]
    open_questions: list[str]
    created_at: str = field(default_factory=utc_now_iso)
