from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class PaperTriageLabel:
    priority: str = ""
    novelty: int | None = None
    evidence: int | None = None
    reproducibility: int | None = None
    engineering_value: int | None = None
    trend_relevance: int | None = None
    risk: int | None = None
    rationale: str = ""
    evidence_notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class PairwisePreference:
    better_paper_id: str
    worse_paper_id: str
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class AnnotationCandidate:
    paper_id: str
    title: str
    abstract: str
    source: str
    source_url: str
    pdf_url: str
    authors: list[str]
    model_score: float | None = None
    model_priority: str | None = None
    model_reasons: list[str] = field(default_factory=list)
    label: PaperTriageLabel = field(default_factory=PaperTriageLabel)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["annotation_instructions"] = {
            "priority": "Must Read | Worth Skimming | Archive | Ignore",
            "score_range": "Use integers 1-5 for novelty/evidence/reproducibility/engineering_value/trend_relevance/risk.",
            "rationale": "Explain what an expert reader should do next and cite paper evidence where possible.",
        }
        return data
