from __future__ import annotations

from pathlib import Path

from ..models import Paper, PaperScore
from ..storage import PaperStore
from ..recommend import select_topk


def write_daily_brief(
    store: PaperStore,
    output_dir: Path,
    date: str,
    ranked: list[tuple[Paper, PaperScore | None]],
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"daily_brief_{date}.md"
    topk_section = _topk_section(store, date)
    must = [(p, s) for p, s in ranked if s and s.priority == "Must Read"]
    skim = [(p, s) for p, s in ranked if s and s.priority == "Worth Skimming"]
    archive = [(p, s) for p, s in ranked if not s or s.priority not in {"Must Read", "Worth Skimming"}]
    lines = [
        f"# AI 论文简报 - {date}",
        "",
        *topk_section,
        "",
        "## 编辑判断",
        "",
        _editorial_read(ranked),
        "",
        "## 必读",
        "",
        *_paper_lines(must),
        "",
        "## 值得略读",
        "",
        *_paper_lines(skim),
        "",
        "## 归档 / 暂不优先",
        "",
        *_paper_lines(archive[:10]),
        "",
        "## 趋势信号",
        "",
        *_trend_lines(ranked),
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    for paper, _ in ranked:
        store.add_artifact(paper.paper_id, "daily_brief", path)
    return path


def _topk_section(store: PaperStore, run_date: str) -> list[str]:
    items = store.list_recommendations(run_date, limit=10)
    if not items:
        # Fallback: compute if possible (requires config; we don't have it here), so just show empty.
        return ["## 🔥 Top-10 可复现高价值推荐", "", "（尚未生成 Top-K 推荐：请运行 `paper-agent topk --date ...` 或执行 `run`。）"]
    lines = ["## 🔥 Top-10 可复现高价值推荐", ""]
    for item in items:
        paper_id = str(item.get("paper_id") or "")
        paper = store.get_paper(paper_id)
        if not paper:
            continue
        value = float(item.get("value_score") or 0.0)
        ease = float(item.get("ease_score") or 0.0)
        reasons = item.get("reasons") or []
        reason_text = "; ".join(str(x) for x in (reasons[:2] if isinstance(reasons, list) else []))
        lines.extend(
            [
                f"### {int(item.get('rank') or 0)}. {paper.title}",
                "",
                f"- 价值分：`{value:.1f}`；易复现分：`{ease:.1f}`",
                f"- 理由：{reason_text or '—'}",
                f"- 论文页：{paper.source_url or 'not found'}",
                f"- 代码：{paper.code_url or 'not found'}",
                "",
            ]
        )
    return lines


def _paper_lines(items: list[tuple[Paper, PaperScore | None]]) -> list[str]:
    if not items:
        return ["这个分组暂无论文。", ""]
    lines: list[str] = []
    for idx, (paper, score) in enumerate(items, start=1):
        score_text = f"{score.final_score:.1f} / {_priority_zh(score.priority)}" if score else "未评分"
        reasons = "; ".join(score.reasons[:3]) if score else "not scored"
        lines.extend(
            [
                f"### {idx}. {paper.title}",
                "",
                f"- 分数：`{score_text}`",
                f"- 来源：`{paper.source}` {paper.source_url}",
                f"- PDF: {paper.pdf_url or 'not found'}",
                f"- 入选原因：{reasons}",
                f"- 摘要：{paper.abstract[:550]}{'...' if len(paper.abstract) > 550 else ''}",
                "",
            ]
        )
    return lines


def _editorial_read(ranked: list[tuple[Paper, PaperScore | None]]) -> str:
    if not ranked:
        return "今天没有发现论文。"
    top = ranked[0]
    score = top[1].final_score if top[1] else 0
    return (
        f"今天最值得优先关注的是 **{top[0].title}**，分数 `{score:.1f}`。"
        "如果它命中你的当前研究线，可以优先精读；否则先按“值得略读”列表排队。"
    )


def _trend_lines(ranked: list[tuple[Paper, PaperScore | None]]) -> list[str]:
    buckets: dict[str, int] = {}
    for paper, _ in ranked:
        for cat in paper.categories:
            buckets[cat] = buckets.get(cat, 0) + 1
    if not buckets:
        return ["- 暂时没有足够的类别信号。"]
    return [f"- `{key}` 出现在 {value} 篇候选论文中。" for key, value in sorted(buckets.items(), key=lambda x: x[1], reverse=True)[:8]]


def _priority_zh(priority: str) -> str:
    return {
        "Must Read": "必读",
        "Worth Skimming": "值得略读",
        "Archive": "归档",
        "Ignore": "忽略",
    }.get(priority, priority)
