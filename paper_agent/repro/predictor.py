from __future__ import annotations

import re
from dataclasses import dataclass

from ..models import Paper, ReproAssessment, RoleAnalysis, utc_now_iso
from .github import GitHubSnapshot


@dataclass(slots=True)
class ReproSignals:
    has_repo: bool = False
    root_files: list[str] = None  # type: ignore[assignment]
    has_readme: bool = False
    dep_files: dict[str, int] = None  # type: ignore[assignment]  # file->line_count
    keyword_hits: dict[str, list[str]] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.root_files is None:
            self.root_files = []
        if self.dep_files is None:
            self.dep_files = {}
        if self.keyword_hits is None:
            self.keyword_hits = {}


class ReproDifficultyPredictor:
    """
    Deterministic, explainable reproducibility difficulty predictor.
    Uses metadata + parsed text + role analyses + lightweight GitHub snapshot.
    """

    KEY_DEP_FILES = (
        "requirements.txt",
        "pyproject.toml",
        "environment.yml",
        "Dockerfile",
        "docker-compose.yml",
        "compose.yaml",
        "setup.py",
        "Makefile",
    )

    def assess(
        self,
        paper: Paper,
        *,
        parsed_markdown: str = "",
        roles: list[RoleAnalysis] | None = None,
        github: GitHubSnapshot | None = None,
    ) -> ReproAssessment:
        roles = roles or []
        text = "\n".join(
            part
            for part in [
                paper.title,
                paper.abstract,
                parsed_markdown[:200_000],
                "\n".join(r.verdict for r in roles if r.role in {"engineer", "skeptic"})[:80_000],
                github.readme_text[:200_000] if github else "",
            ]
            if part
        ).lower()

        signals = self._signals(github)
        hits = self._keyword_hits(text)
        signals.keyword_hits = hits

        code_risk, code_reasons = self._score_code(paper, signals)
        data_risk, data_reasons = self._score_data(hits)
        compute_risk, compute_reasons = self._score_compute(hits)
        deps_risk, deps_reasons = self._score_deps(signals, hits)

        overall = _clamp((code_risk + data_risk + compute_risk + deps_risk) / 4.0, 1.0, 5.0)
        risk_score = _risk_to_0_100(overall)
        ease_score = 100.0 - risk_score

        reasons = _dedupe_keep_order(
            [
                *code_reasons,
                *data_reasons,
                *compute_reasons,
                *deps_reasons,
            ]
        )[:10]

        evidence = {
            "github": {
                "has_repo": signals.has_repo,
                "default_branch": github.default_branch if github else "",
                "root_files": signals.root_files[:80],
                "dep_files": signals.dep_files,
                "has_readme": signals.has_readme,
            },
            "keyword_hits": {k: v[:8] for k, v in hits.items() if v},
        }

        return ReproAssessment(
            paper_id=paper.paper_id,
            code_risk=round(code_risk, 2),
            data_risk=round(data_risk, 2),
            compute_risk=round(compute_risk, 2),
            deps_risk=round(deps_risk, 2),
            overall_risk=round(overall, 2),
            risk_score=round(risk_score, 1),
            ease_score=round(ease_score, 1),
            reasons=reasons,
            evidence=evidence,
            created_at=utc_now_iso(),
        )

    def _signals(self, github: GitHubSnapshot | None) -> ReproSignals:
        signals = ReproSignals()
        if not github:
            return signals
        signals.has_repo = True
        signals.root_files = [f for f in github.root_files if f]
        signals.has_readme = bool((github.readme_text or "").strip())
        for key in self.KEY_DEP_FILES:
            if key in github.fetched_files:
                signals.dep_files[key] = len((github.fetched_files[key] or "").splitlines())
        return signals

    def _keyword_hits(self, text: str) -> dict[str, list[str]]:
        patterns: dict[str, list[str]] = {
            "code_ready": ["github", "open-source", "open source", "we release code", "code will be released"],
            "data_hard": ["proprietary", "private dataset", "request access", "non-public", "cannot release"],
            "data_easy": ["public dataset", "open dataset", "download", "available at", "released dataset"],
            "compute_hard": ["a100", "h100", "tpu", "multi-node", "distributed", "8x", "16x", "training days", "gpu-days"],
            "compute_easy": ["single gpu", "single a100", "consumer gpu", "laptop", "cpu-only"],
            "deps_hard": ["cuda", "cudnn", "triton", "xformers", "flash-attn", "deepspeed", "mpi", "nccl"],
            "deps_easy": ["pip install", "conda env create", "docker build", "docker run"],
        }
        hits: dict[str, list[str]] = {}
        for key, terms in patterns.items():
            found = [t for t in terms if t in text]
            if found:
                hits[key] = found
        return hits

    def _score_code(self, paper: Paper, signals: ReproSignals) -> tuple[float, list[str]]:
        risk = 3.0
        reasons: list[str] = []
        if not (paper.code_url or "").strip():
            risk = _clamp(risk + 1.3, 1, 5)
            reasons.append("缺少代码链接（code_url）")
            return risk, reasons

        if signals.has_repo:
            risk = _clamp(risk - 0.5, 1, 5)
            reasons.append("存在 GitHub 仓库")
        if signals.has_readme:
            risk = _clamp(risk - 0.4, 1, 5)
            reasons.append("README 可用（有安装/运行线索）")
        if "LICENSE" in signals.root_files:
            risk = _clamp(risk - 0.3, 1, 5)
            reasons.append("包含 LICENSE（开源可用性更强）")
        if any(name in signals.root_files for name in ["Dockerfile", "environment.yml", "pyproject.toml", "requirements.txt"]):
            risk = _clamp(risk - 0.2, 1, 5)
            reasons.append("存在环境/依赖描述文件")
        return risk, reasons

    def _score_data(self, hits: dict[str, list[str]]) -> tuple[float, list[str]]:
        risk = 3.0
        reasons: list[str] = []
        if "data_hard" in hits:
            risk = _clamp(risk + 1.2, 1, 5)
            reasons.append("数据可能不可公开获取/需要申请（风险）")
        if "data_easy" in hits:
            risk = _clamp(risk - 0.8, 1, 5)
            reasons.append("数据获取线索较明确（public/download 等）")
        return risk, reasons

    def _score_compute(self, hits: dict[str, list[str]]) -> tuple[float, list[str]]:
        risk = 3.0
        reasons: list[str] = []
        if "compute_hard" in hits:
            risk = _clamp(risk + 1.1, 1, 5)
            reasons.append("训练/算力门槛可能较高（A100/分布式等）")
        if "compute_easy" in hits:
            risk = _clamp(risk - 0.7, 1, 5)
            reasons.append("算力门槛可能较低（single GPU/CPU 等）")
        return risk, reasons

    def _score_deps(self, signals: ReproSignals, hits: dict[str, list[str]]) -> tuple[float, list[str]]:
        risk = 3.0
        reasons: list[str] = []
        if signals.dep_files:
            # Larger dep files often indicate heavier env complexity.
            size = max(signals.dep_files.values() or [0])
            if size >= 250:
                risk = _clamp(risk + 0.9, 1, 5)
                reasons.append("依赖/环境文件较大（潜在依赖复杂）")
            elif size >= 80:
                risk = _clamp(risk + 0.4, 1, 5)
                reasons.append("存在较多依赖项（中等复杂）")
            else:
                risk = _clamp(risk - 0.2, 1, 5)
                reasons.append("依赖文件较精简")
        if "deps_hard" in hits:
            risk = _clamp(risk + 0.8, 1, 5)
            reasons.append("依赖可能包含较重的系统栈（CUDA/DeepSpeed 等）")
        if "deps_easy" in hits:
            risk = _clamp(risk - 0.3, 1, 5)
            reasons.append("提供较直接的安装/运行方式（pip/conda/docker）")
        return risk, reasons


def _risk_to_0_100(risk_1_5: float) -> float:
    # Map 1..5 -> 0..100
    return _clamp((risk_1_5 - 1.0) / 4.0 * 100.0, 0.0, 100.0)


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(value)))


def _dedupe_keep_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if not item or item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out

