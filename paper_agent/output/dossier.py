from __future__ import annotations

import html as html_lib
import os
from pathlib import Path

from ..models import Paper, PaperScore
from ..storage import PaperStore
from ..analysis.visual_evidence import extract_visual_evidence
from .html import write_html_from_markdown


def write_paper_dossier(
    store: PaperStore,
    paper: Paper,
    score: PaperScore | None,
    output_dir: Path,
    make_html: bool = True,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{_safe_id(paper.paper_id)}_dossier.md"
    parsed = store.get_parsed(paper.paper_id)
    triage = store.get_triage(paper.paper_id)
    repro = store.get_repro(paper.paper_id)
    roles = store.list_role_analysis(paper.paper_id)
    artifacts = store.list_artifacts(paper.paper_id)
    feedback = store.list_feedback(paper.paper_id)
    visual_lines = _visual_evidence_lines(parsed.markdown_path if parsed else "", output_dir)
    lines = [
        f"# {paper.title}",
        "",
        "## 论文身份",
        "",
        f"- Paper ID: `{paper.paper_id}`",
        f"- 来源：`{paper.source}`",
        f"- 会议/期刊：`{paper.venue or 'unknown'}`",
        f"- 作者：{', '.join(paper.authors[:12]) or 'unknown'}",
        f"- URL: {paper.source_url or 'not found'}",
        f"- PDF: {paper.pdf_url or 'not found'}",
        "",
        "## 产品判断",
        "",
        *_score_lines(score),
        "",
        "## 轻量筛选决策（Triage）",
        "",
        *_triage_lines(triage),
        "",
        "## 复现难度预测（Repro）",
        "",
        *_repro_lines(repro),
        "",
        "## 摘要",
        "",
        paper.abstract or "未找到摘要。",
        "",
        "## 解析状态",
        "",
        f"- Parser: `{parsed.parser}`" if parsed else "- Parser: not parsed yet",
        f"- Markdown: `{parsed.markdown_path}`" if parsed else "- Markdown: not available",
        f"- Images: `{parsed.images_dir or 'not available'}`" if parsed else "- Images: not available",
        "",
        "## 关键图表证据",
        "",
        *visual_lines,
        "",
        "## 多角色分析",
        "",
        *_role_lines(roles),
        "",
        "## 产物",
        "",
        *_artifact_lines(artifacts),
        "",
        "## 反馈记忆",
        "",
        *_feedback_lines(feedback),
        "",
        "## 建议下一步",
        "",
        *_next_actions(score, parsed is not None, bool(roles)),
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    store.add_artifact(paper.paper_id, "paper_dossier", path)
    if make_html:
        html_path = write_html_from_markdown(path)
        store.add_artifact(paper.paper_id, "paper_dossier_html", html_path)
    return path


def _triage_lines(triage: object) -> list[str]:
    if not triage:
        return ["- 尚未产生 triage 记录（可能未使用 `run` 或数据库为旧版本）。"]
    # duck-typing: TriageDecision
    decision = getattr(triage, "decision", "")
    score = getattr(triage, "score", 0.0)
    reasons = getattr(triage, "reasons", []) or []
    judge_provider = getattr(triage, "judge_provider", "")
    judge_model = getattr(triage, "judge_model", "")
    judge_verdict = (getattr(triage, "judge_verdict", "") or "").strip()
    lines = [
        f"- 决策：`{decision}`",
        f"- 参考分数：`{float(score):.1f}`",
        f"- 理由：{'; '.join(str(x) for x in reasons[:8]) or '暂无'}",
    ]
    if judge_provider or judge_model:
        lines.append(f"- 灰区裁决模型：`{judge_provider}` / `{judge_model}`")
    if judge_verdict:
        lines.append("")
        lines.append("### 灰区裁决原始输出（截断）")
        lines.append("")
        lines.append(judge_verdict[:1200])
    return lines


def _repro_lines(repro: object) -> list[str]:
    if not repro:
        return ["- 尚未产生复现难度评估（可运行 `paper-agent repro --paper-id ...` 或在 `run` 中启用）。"]
    overall = float(getattr(repro, "overall_risk", 0.0) or 0.0)
    risk_score = float(getattr(repro, "risk_score", 0.0) or 0.0)
    ease_score = float(getattr(repro, "ease_score", 0.0) or 0.0)
    code = float(getattr(repro, "code_risk", 0.0) or 0.0)
    data = float(getattr(repro, "data_risk", 0.0) or 0.0)
    compute = float(getattr(repro, "compute_risk", 0.0) or 0.0)
    deps = float(getattr(repro, "deps_risk", 0.0) or 0.0)
    reasons = getattr(repro, "reasons", []) or []
    return [
        f"- 总体风险（1-5）：`{overall:.2f}`（越高越难复现）",
        f"- 风险分（0-100）：`{risk_score:.1f}`；易复现分（0-100）：`{ease_score:.1f}`",
        f"- 四维：code=`{code:.2f}` data=`{data:.2f}` compute=`{compute:.2f}` deps=`{deps:.2f}`",
        f"- 关键理由：{'; '.join(str(x) for x in reasons[:8]) or '暂无'}",
    ]


def _score_lines(score: PaperScore | None) -> list[str]:
    if not score:
        return ["- 尚未评分。请先运行 `rank`。"]
    return [
        f"- 总分：`{score.final_score:.1f}` / `{_priority_zh(score.priority)}`",
        f"- 新意：`{score.novelty:.1f}`",
        f"- 证据：`{score.evidence:.1f}`",
        f"- 复现性：`{score.reproducibility:.1f}`",
        f"- 工程价值：`{score.engineering_value:.1f}`",
        f"- 趋势相关：`{score.trend_relevance:.1f}`",
        f"- 风险：`{score.risk:.1f}`",
        f"- 原因：{'; '.join(score.reasons) or '暂无'}",
    ]


def _visual_evidence_lines(markdown_path: str, output_dir: Path) -> list[str]:
    if not markdown_path:
        return ["- 尚未解析 PDF，暂无图表证据。"]
    path = Path(markdown_path)
    if not path.exists():
        return ["- 解析 Markdown 不存在，暂无图表证据。"]
    evidence = extract_visual_evidence(path.read_text(encoding="utf-8", errors="ignore"), path, max_figures=4, max_tables=3)
    lines: list[str] = []
    if evidence.figures:
        lines.append("### 关键图")
        lines.append("")
        for figure in evidence.figures:
            image_path = Path(figure["path"])
            image_rel = os.path.relpath(image_path, output_dir).replace("\\", "/")
            caption = html_lib.escape(figure["caption"] or "未找到图注")
            lines.append(
                f'<figure class="evidence-figure"><img src="{html_lib.escape(image_rel)}" alt="关键图"><figcaption>{caption}</figcaption></figure>'
            )
            lines.append("")
    if evidence.tables:
        lines.append("### 关键表")
        lines.append("")
        for table in evidence.tables:
            caption = html_lib.escape(table["caption"] or "未找到表题")
            lines.append(f'<p class="table-caption">{caption}</p>')
            lines.append(table["html"])
            lines.append("")
    if not lines:
        return ["- MinerU Markdown 中未发现图片或表格。"]
    return lines


def _role_lines(roles: list[object]) -> list[str]:
    if not roles:
        return ["暂无多角色分析。请在解析后运行 `analyze`。"]
    lines: list[str] = []
    for role in roles:
        lines.extend([f"### {_role_zh(role.role)}", "", role.verdict[:4000], ""])
    return lines


def _artifact_lines(artifacts: list[dict[str, str]]) -> list[str]:
    if not artifacts:
        return ["暂无产物。"]
    return [f"- `{item['artifact_type']}`: {item['path']}" for item in artifacts]


def _feedback_lines(feedback: list[dict[str, str]]) -> list[str]:
    if not feedback:
        return ["暂无反馈。"]
    return [f"- `{item['signal']}` {item['note']} ({item['created_at']})" for item in feedback]


def _next_actions(score: PaperScore | None, parsed: bool, analyzed: bool) -> list[str]:
    actions = []
    if not score:
        actions.append("- 先运行排序，再决定是否解析。")
    elif score.priority in {"Must Read", "Worth Skimming"} and not parsed:
        actions.append("- 用 MinerU 精准解析，并生成深度报告。")
    if parsed and not analyzed:
        actions.append("- 运行多角色分析，获得 scientist / engineer / skeptic / trend 等视角。")
    if analyzed:
        actions.append("- 添加反馈，让后续排序学习你的研究偏好。")
    if not actions:
        actions.append("- 如果不命中当前研究线，可以先归档。")
    return actions


def _safe_id(value: str) -> str:
    return value.replace(":", "_").replace("/", "_").replace("\\", "_")


def _priority_zh(priority: str) -> str:
    return {
        "Must Read": "必读",
        "Worth Skimming": "值得略读",
        "Archive": "归档",
        "Ignore": "忽略",
    }.get(priority, priority)


def _role_zh(role: str) -> str:
    return {
        "scientist": "科学贡献审查",
        "engineer": "工程复现审查",
        "skeptic": "反方审稿",
        "trend": "趋势判断",
        "teacher": "教学解释",
        "editor": "主编综合",
    }.get(role, role)
