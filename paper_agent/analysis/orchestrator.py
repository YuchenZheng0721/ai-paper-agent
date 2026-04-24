from __future__ import annotations

from pathlib import Path

from ..models import Paper, RoleAnalysis
from ..storage import PaperStore
from .llm import LLMClient
from .prompts import ROLES, editor_prompt, role_prompt
from .visual_evidence import evidence_markdown, extract_visual_evidence


class AnalysisOrchestrator:
    def __init__(self, store: PaperStore, llm: LLMClient, reports_dir: Path):
        self.store = store
        self.llm = llm
        self.reports_dir = reports_dir
        self.reports_dir.mkdir(parents=True, exist_ok=True)

    def analyze(self, paper: Paper) -> Path:
        parsed = self.store.get_parsed(paper.paper_id)
        if not parsed:
            raise ValueError(f"Paper is not parsed yet: {paper.paper_id}")
        markdown = Path(parsed.markdown_path).read_text(encoding="utf-8", errors="ignore")
        visual_context = evidence_markdown(extract_visual_evidence(markdown, Path(parsed.markdown_path)))
        role_outputs: list[RoleAnalysis] = []
        for role in ["scientist", "engineer", "skeptic", "trend", "teacher"]:
            prompt = role_prompt(role, paper, markdown, extra_context=visual_context)
            verdict = self.llm.complete(prompt)
            analysis = RoleAnalysis(paper_id=paper.paper_id, role=role, verdict=verdict)
            self.store.add_role_analysis(analysis)
            role_outputs.append(analysis)

        role_names = {
            "scientist": "科学贡献审查",
            "engineer": "工程复现审查",
            "skeptic": "反方审稿",
            "trend": "趋势判断",
            "teacher": "教学解释",
        }
        notes = "\n\n".join(f"## {role_names.get(item.role, item.role)}\n{item.verdict}" for item in role_outputs)
        final = self.llm.complete(editor_prompt(paper, notes))
        report_path = self.reports_dir / f"{_safe_id(paper.paper_id)}.md"
        report_path.write_text(final + "\n", encoding="utf-8")
        self.store.add_artifact(paper.paper_id, "deep_report", report_path)
        return report_path


def _safe_id(value: str) -> str:
    return value.replace(":", "_").replace("/", "_").replace("\\", "_")
