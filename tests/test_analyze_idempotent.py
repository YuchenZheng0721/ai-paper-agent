from pathlib import Path

from paper_agent.cli import cmd_analyze
from paper_agent.config import Config
from paper_agent.models import Paper
from paper_agent.storage import PaperStore


def test_cmd_analyze_reuses_existing_deep_report(tmp_path: Path):
    cfg = Config(path=tmp_path / "config.toml", data={"agent": {"workspace": str(tmp_path)}})
    store = PaperStore(cfg.db_path)
    try:
        paper_id = "arxiv:1234.5678v1"
        store.upsert_papers([Paper(paper_id=paper_id, title="T", abstract="A")])
        reports_dir = cfg.workspace / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        report_path = reports_dir / "arxiv_1234.5678v1.md"
        report_path.write_text("# existing\n", encoding="utf-8")
        store.add_artifact(paper_id, "deep_report", report_path)

        out = cmd_analyze(cfg, store, paper_id)
        assert out == report_path
    finally:
        store.close()

