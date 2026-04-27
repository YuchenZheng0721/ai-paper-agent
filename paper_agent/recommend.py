from __future__ import annotations

from dataclasses import dataclass

from .config import Config
from .models import Paper, PaperScore, ReproAssessment
from .storage import PaperStore


@dataclass(slots=True)
class RecommendationItem:
    paper_id: str
    rank_score: float
    value_score: float
    ease_score: float
    risk_score: float
    reasons: list[str]


def compute_rank_score(
    *,
    value_score: float,
    ease_score: float,
    risk_score: float,
    w_value: float,
    w_ease: float,
    w_risk: float,
) -> float:
    return value_score * w_value + ease_score * w_ease - risk_score * w_risk


def select_topk(
    store: PaperStore,
    config: Config,
    *,
    run_date: str,
    k: int = 10,
) -> list[RecommendationItem]:
    w_value = float(config.get("recommendation.w_value", 0.70))
    w_ease = float(config.get("recommendation.w_ease", 0.25))
    w_risk = float(config.get("recommendation.w_risk", 0.05))
    value_floor = float(config.get("recommendation.value_floor", 60))
    require_repro = bool(config.get("recommendation.require_repro", True))

    # Candidate pool: use scored papers (join by list_ranked) for convenience.
    # We take a moderately large pool then filter.
    pool = store.list_ranked(limit=max(200, k * 30))

    items: list[RecommendationItem] = []
    for paper, score in pool:
        if not paper or not score:
            continue
        value = float(score.final_score or 0.0)
        priority = score.priority or "Archive"
        if not (priority in {"Must Read", "Worth Skimming"} or value >= value_floor):
            continue
        repro = store.get_repro(paper.paper_id)
        if require_repro and not repro:
            continue
        ease = float(repro.ease_score) if repro else 50.0
        risk = float(repro.risk_score) if repro else 50.0
        rank_score = compute_rank_score(
            value_score=value,
            ease_score=ease,
            risk_score=risk,
            w_value=w_value,
            w_ease=w_ease,
            w_risk=w_risk,
        )
        reasons = _reasons(paper, score, repro)
        items.append(
            RecommendationItem(
                paper_id=paper.paper_id,
                rank_score=round(rank_score, 3),
                value_score=round(value, 1),
                ease_score=round(ease, 1),
                risk_score=round(risk, 1),
                reasons=reasons,
            )
        )

    # Value-first ranking: prioritize value_score, then reproducibility.
    # rank_score is kept for display and as a soft final tiebreaker.
    items.sort(
        key=lambda x: (
            x.value_score,
            x.ease_score,
            -x.risk_score,
            x.rank_score,
        ),
        reverse=True,
    )
    items = items[:k]

    # Persist to DB for downstream brief/dashboard.
    store.upsert_recommendations(
        run_date,
        [
            {
                "paper_id": item.paper_id,
                "rank": idx,
                "rank_score": item.rank_score,
                "value_score": item.value_score,
                "ease_score": item.ease_score,
                "risk_score": item.risk_score,
                "reasons": item.reasons,
            }
            for idx, item in enumerate(items, start=1)
        ],
    )
    return items


def _reasons(paper: Paper, score: PaperScore, repro: ReproAssessment | None) -> list[str]:
    reasons: list[str] = []
    # Value-side short rationale.
    if score.reasons:
        reasons.append(score.reasons[0])
    if repro:
        # Prefer positive, compact signals.
        if repro.ease_score >= 70:
            reasons.append("易复现（ease≥70）")
        if repro.code_risk <= 2.2:
            reasons.append("代码风险低")
        if repro.deps_risk <= 2.2:
            reasons.append("依赖复杂度低")
        if repro.compute_risk >= 4.0:
            reasons.append("算力门槛高（注意）")
        if repro.data_risk >= 4.0:
            reasons.append("数据获取风险高（注意）")
    if (paper.code_url or "").strip():
        reasons.append("含代码链接")
    return reasons[:4]

