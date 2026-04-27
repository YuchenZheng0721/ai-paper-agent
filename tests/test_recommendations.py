from pathlib import Path

from paper_agent.config import Config
from paper_agent.models import Paper, PaperScore, ReproAssessment
from paper_agent.recommend import select_topk
from paper_agent.storage import PaperStore


def _cfg(tmp_path: Path) -> Config:
    return Config(
        path=tmp_path / "config.toml",
        data={
            "agent": {"workspace": str(tmp_path)},
            "recommendation": {"top_k": 10, "value_floor": 60, "w_value": 0.7, "w_ease": 0.25, "w_risk": 0.05, "require_repro": True},
        },
    )


def test_select_topk_value_first_prefers_value(tmp_path: Path):
    cfg = _cfg(tmp_path)
    store = PaperStore(cfg.db_path)
    try:
        p_hi_value = Paper(paper_id="p1", title="High value", abstract="a", source_url="u1", code_url="https://github.com/o/r")
        p_mid_value_easy = Paper(paper_id="p2", title="Medium value easy", abstract="a", source_url="u2", code_url="https://github.com/o/r")
        store.upsert_papers([p_hi_value, p_mid_value_easy])
        store.upsert_score(PaperScore(paper_id="p1", final_score=90, priority="Must Read", reasons=["topic match"]))
        store.upsert_score(PaperScore(paper_id="p2", final_score=70, priority="Worth Skimming", reasons=["engineering signals"]))
        store.upsert_repro(ReproAssessment(paper_id="p1", ease_score=40, risk_score=60))
        store.upsert_repro(ReproAssessment(paper_id="p2", ease_score=90, risk_score=10))

        items = select_topk(store, cfg, run_date="2026-04-27", k=2)
        assert [x.paper_id for x in items] == ["p1", "p2"]
        saved = store.list_recommendations("2026-04-27", limit=10)
        assert len(saved) == 2
        assert saved[0]["paper_id"] == "p1"
        assert saved[0]["rank"] == 1
    finally:
        store.close()


def test_select_topk_requires_repro_when_enabled(tmp_path: Path):
    cfg = _cfg(tmp_path)
    store = PaperStore(cfg.db_path)
    try:
        p = Paper(paper_id="p1", title="No repro", abstract="a", source_url="u1")
        store.upsert_papers([p])
        store.upsert_score(PaperScore(paper_id="p1", final_score=95, priority="Must Read"))
        items = select_topk(store, cfg, run_date="2026-04-27", k=10)
        assert items == []
    finally:
        store.close()

