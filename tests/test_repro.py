from pathlib import Path

from paper_agent.config import Config
from paper_agent.models import Paper
from paper_agent.repro.github import GitHubRepoRef, GitHubSnapshot, parse_github_repo
from paper_agent.repro.predictor import ReproDifficultyPredictor
from paper_agent.storage import PaperStore


def test_parse_github_repo():
    assert parse_github_repo("https://github.com/org/repo") == GitHubRepoRef("org", "repo")
    assert parse_github_repo("https://github.com/org/repo/") == GitHubRepoRef("org", "repo")
    assert parse_github_repo("https://github.com/org/repo.git") == GitHubRepoRef("org", "repo")
    assert parse_github_repo("git@github.com:org/repo.git") == GitHubRepoRef("org", "repo")
    assert parse_github_repo("https://example.com/notgithub") is None


def test_predictor_uses_github_signals():
    paper = Paper(paper_id="p1", title="Test", abstract="We release code and use public dataset.", code_url="https://github.com/org/repo")
    gh = GitHubSnapshot(
        repo=GitHubRepoRef("org", "repo"),
        default_branch="main",
        root_files=["README.md", "LICENSE", "requirements.txt", "Dockerfile"],
        readme_text="pip install -r requirements.txt\n",
        fetched_files={"requirements.txt": "\n".join(["torch==2.2.0"] * 10)},
    )
    pred = ReproDifficultyPredictor()
    assessment = pred.assess(paper, github=gh)
    # With repo+readme+deps file, code risk should be <= baseline 3.
    assert assessment.code_risk <= 3.0
    # Public dataset mention reduces data risk.
    assert assessment.data_risk < 3.5
    assert 0.0 <= assessment.risk_score <= 100.0
    assert 0.0 <= assessment.ease_score <= 100.0
    assert assessment.paper_id == "p1"


def test_repro_persistence_roundtrip(tmp_path: Path):
    cfg = Config(path=tmp_path / "config.toml", data={"agent": {"workspace": str(tmp_path)}})
    store = PaperStore(cfg.db_path)
    try:
        paper = Paper(paper_id="p1", title="X", abstract="Y", code_url="https://github.com/org/repo", pdf_url="http://x")
        store.upsert_papers([paper])
        gh = GitHubSnapshot(repo=GitHubRepoRef("org", "repo"), root_files=["README.md"], readme_text="hello", fetched_files={})
        assessment = ReproDifficultyPredictor().assess(paper, github=gh)
        store.upsert_repro(assessment)
        loaded = store.get_repro("p1")
        assert loaded is not None
        assert loaded.paper_id == "p1"
        assert loaded.risk_score == assessment.risk_score
        assert isinstance(loaded.evidence, dict)
    finally:
        store.close()

