from __future__ import annotations

import re

from ..models import Paper, PaperScore


ENGINEERING_TERMS = [
    "code",
    "github",
    "implementation",
    "open-source",
    "deployment",
    "inference",
    "latency",
    "efficient",
]
EVIDENCE_TERMS = ["benchmark", "dataset", "ablation", "experiments", "evaluation", "baseline"]
RISK_TERMS = ["survey", "position paper", "benchmark only", "preliminary", "without training"]


def rank_paper(
    paper: Paper,
    topics: list[str],
    negative_topics: list[str],
    must_read_threshold: float = 75,
    skim_threshold: float = 55,
) -> PaperScore:
    text = f"{paper.title}\n{paper.abstract}".lower()
    topic_hits = [topic for topic in topics if _contains_topic(text, topic)]
    negative_hits = [topic for topic in negative_topics if _contains_topic(text, topic)]
    evidence_hits = [term for term in EVIDENCE_TERMS if term in text]
    engineering_hits = [term for term in ENGINEERING_TERMS if term in text or term in paper.code_url.lower()]
    novelty = min(100, 35 + 10 * len(topic_hits) + _novelty_bonus(text))
    evidence = min(100, 30 + 9 * len(evidence_hits))
    reproducibility = 70 if paper.code_url else (55 if paper.pdf_url else 35)
    engineering_value = min(100, 25 + 10 * len(engineering_hits) + (20 if paper.code_url else 0))
    trend_relevance = min(100, 30 + 12 * len(topic_hits) + _trend_bonus(text))
    risk = min(100, 20 + 15 * len(negative_hits) + _risk_bonus(text))
    audience_fit = min(100, 35 + 12 * len(topic_hits) + 8 * bool(engineering_hits))
    final = (
        novelty * 0.22
        + evidence * 0.18
        + reproducibility * 0.13
        + engineering_value * 0.16
        + trend_relevance * 0.18
        + audience_fit * 0.13
        - risk * 0.12
    )
    if final >= must_read_threshold:
        priority = "Must Read"
    elif final >= skim_threshold:
        priority = "Worth Skimming"
    elif final >= 45:
        priority = "Archive"
    else:
        priority = "Ignore"
    reasons = []
    if topic_hits:
        reasons.append("topic match: " + ", ".join(topic_hits[:4]))
    if evidence_hits:
        reasons.append("evidence signals: " + ", ".join(evidence_hits[:4]))
    if engineering_hits:
        reasons.append("engineering signals: " + ", ".join(engineering_hits[:4]))
    if negative_hits:
        reasons.append("risk signals: " + ", ".join(negative_hits[:3]))
    return PaperScore(
        paper_id=paper.paper_id,
        novelty=round(novelty, 1),
        evidence=round(evidence, 1),
        reproducibility=round(reproducibility, 1),
        engineering_value=round(engineering_value, 1),
        trend_relevance=round(trend_relevance, 1),
        risk=round(risk, 1),
        audience_fit=round(audience_fit, 1),
        final_score=round(max(0, min(100, final)), 1),
        priority=priority,
        reasons=reasons,
    )


def _contains_topic(text: str, topic: str) -> bool:
    words = [w for w in re.split(r"\W+", topic.lower()) if len(w) > 2]
    return all(word in text for word in words[:3]) if words else False


def _novelty_bonus(text: str) -> int:
    return sum(token in text for token in ["novel", "new", "first", "unified", "agentic", "scalable"]) * 6


def _trend_bonus(text: str) -> int:
    return sum(token in text for token in ["agent", "reasoning", "multimodal", "long-context", "video", "rag"]) * 7


def _risk_bonus(text: str) -> int:
    return sum(token in text for token in ["survey", "position", "preliminary", "limited", "small-scale"]) * 8
