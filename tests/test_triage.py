import random
from pathlib import Path

from paper_agent.config import Config
from paper_agent.models import Paper, PaperScore
from paper_agent.storage import PaperStore
from paper_agent.triage import triage_select


def _config(tmp_path: Path, **triage_overrides) -> Config:
    data = {
        "agent": {"workspace": str(tmp_path)},
        "profile": {"topics": ["agent"], "negative_topics": ["survey only"], "audience": ["engineer"]},
        "parser": {"mode": "mineru_precision"},
        "triage": {
            "deep_dive_budget": 2,
            "enter_threshold": 70,
            "skip_threshold": 50,
            "abstract_min_chars": 10,
            "explore_rate": 0.0,
            "gray_zone_llm_enabled": False,
        },
    }
    data["triage"].update(triage_overrides)
    return Config(path=tmp_path / "config.toml", data=data)


def test_triage_budget_selects_top_scored(tmp_path: Path):
    cfg = _config(tmp_path, deep_dive_budget=2, gray_zone_llm_enabled=False)
    store = PaperStore(cfg.db_path)
    try:
        papers = [
            Paper(paper_id="p1", title="A agent paper", abstract="x" * 50, pdf_url="http://x"),
            Paper(paper_id="p2", title="B agent paper", abstract="x" * 50, pdf_url="http://x"),
            Paper(paper_id="p3", title="C agent paper", abstract="x" * 50, pdf_url="http://x"),
        ]
        for p in papers:
            store.upsert_papers([p])
        store.upsert_score(PaperScore(paper_id="p1", final_score=90, priority="Must Read"))
        store.upsert_score(PaperScore(paper_id="p2", final_score=80, priority="Worth Skimming"))
        store.upsert_score(PaperScore(paper_id="p3", final_score=60, priority="Archive"))

        candidates = [(papers[0], store.get_score("p1")), (papers[1], store.get_score("p2")), (papers[2], store.get_score("p3"))]
        out = triage_select(candidates, config=cfg, store=store, rng=random.Random(0))
        assert len(out.selected) == 2
        assert {x.paper_id for x in out.selected} == {"p1", "p2"}
    finally:
        store.close()


def test_triage_hard_rejects_negative_topic(tmp_path: Path):
    cfg = _config(tmp_path, deep_dive_budget=3, gray_zone_llm_enabled=False)
    store = PaperStore(cfg.db_path)
    try:
        bad = Paper(paper_id="bad", title="Survey only: a study", abstract="survey only " * 20, pdf_url="http://x")
        good = Paper(paper_id="good", title="Agent method", abstract="agent method " * 20, pdf_url="http://x")
        store.upsert_papers([bad, good])
        store.upsert_score(PaperScore(paper_id="bad", final_score=95, priority="Must Read"))
        store.upsert_score(PaperScore(paper_id="good", final_score=55, priority="Worth Skimming"))
        out = triage_select([(bad, store.get_score("bad")), (good, store.get_score("good"))], config=cfg, store=store, rng=random.Random(0))
        assert "bad" not in {x.paper_id for x in out.selected}
        assert any(item.paper_id == "bad" and item.decision == "skip" for item in out.skipped)
    finally:
        store.close()


def test_triage_exploration_can_sample(tmp_path: Path):
    cfg = _config(tmp_path, deep_dive_budget=1, explore_rate=1.0, gray_zone_llm_enabled=False, enter_threshold=95, skip_threshold=94)
    store = PaperStore(cfg.db_path)
    try:
        p = Paper(paper_id="p", title="Low score", abstract="x" * 50, pdf_url="http://x")
        store.upsert_papers([p])
        store.upsert_score(PaperScore(paper_id="p", final_score=10, priority="Ignore"))
        out = triage_select([(p, store.get_score("p"))], config=cfg, store=store, rng=random.Random(0))
        assert len(out.selected) == 1
        assert out.selected[0].paper_id == "p"
        assert out.selected[0].decision in {"sample", "deep_dive"}
    finally:
        store.close()

