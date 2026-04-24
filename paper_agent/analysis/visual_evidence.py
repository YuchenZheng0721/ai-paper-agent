from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class VisualEvidence:
    figures: list[dict[str, str]]
    tables: list[dict[str, str]]


def extract_visual_evidence(markdown: str, markdown_path: Path, max_figures: int = 6, max_tables: int = 6) -> VisualEvidence:
    return VisualEvidence(
        figures=_extract_figures(markdown, markdown_path, max_figures),
        tables=_extract_tables(markdown, max_tables),
    )


def evidence_markdown(evidence: VisualEvidence) -> str:
    lines = ["## 图表证据包", ""]
    if evidence.figures:
        lines.extend(["### 关键图", ""])
        for idx, figure in enumerate(evidence.figures, start=1):
            lines.extend(
                [
                    f"{idx}. 图片：`{figure['path']}`",
                    f"   图注：{figure['caption'] or '未找到图注'}",
                    "",
                ]
            )
    if evidence.tables:
        lines.extend(["### 关键表", ""])
        for idx, table in enumerate(evidence.tables, start=1):
            lines.extend(
                [
                    f"{idx}. {table['caption'] or '未找到表题'}",
                    "",
                    table["html"][:2500],
                    "",
                ]
            )
    if len(lines) == 2:
        lines.append("未从 MinerU Markdown 中发现图片或表格。")
    return "\n".join(lines)


def _extract_figures(markdown: str, markdown_path: Path, limit: int) -> list[dict[str, str]]:
    figures = []
    pattern = re.compile(r"!\[[^\]]*\]\(([^)]+)\)\s*(?:\n|\s{2,}\n)?([^\n]*(?:Figure|Fig\.)[^\n]*)?", re.IGNORECASE)
    for match in pattern.finditer(markdown):
        raw_path = match.group(1).strip()
        caption = _clean_caption((match.group(2) or "").strip())
        path = (markdown_path.parent / raw_path).resolve()
        figures.append({"path": str(path), "relative_path": raw_path, "caption": caption})
        if len(figures) >= limit:
            break
    return figures


def _extract_tables(markdown: str, limit: int) -> list[dict[str, str]]:
    tables = []
    pattern = re.compile(r"(?P<caption>[^\n]*(?:Table|表)\s*\d[^\n]*)?\s*(?P<table><table[\s\S]*?</table>)", re.IGNORECASE)
    for match in pattern.finditer(markdown):
        caption = _clean_caption((match.group("caption") or "").strip())
        table_html = match.group("table").strip()
        tables.append({"caption": caption, "html": table_html})
        if len(tables) >= limit:
            break
    return tables


def _clean_caption(text: str) -> str:
    text = text.replace("$=$", "=").replace("$", "")
    text = re.sub(r"\\mathrm\s*\{\s*([^}]+?)\s*\}", r"\1", text)
    text = re.sub(r"\\mathbf\s*\{\s*([^}]+?)\s*\}", r"\1", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()
