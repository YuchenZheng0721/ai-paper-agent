from __future__ import annotations

import os
import importlib.util
from pathlib import Path

from .config import Config
from .storage import PaperStore


def run_doctor(config: Config, store: PaperStore) -> str:
    checks = [
        _check("Config file", config.path.exists(), str(config.path)),
        _check("Workspace", config.workspace.exists(), str(config.workspace)),
        _check("Database", config.db_path.exists(), str(config.db_path)),
        _check("requests package", _has_requests(), "required for all network sources"),
        _check("MinerU token", bool(config.env("parser.mineru_token_env")), config.get("parser.mineru_token_env", "MINERU_TOKEN")),
        _check("LLM API key", bool(config.env("llm.api_key_env")), config.get("llm.api_key_env", "OPENAI_API_KEY")),
        _check("arXiv source", bool(config.get("sources.arxiv.enabled", True)), "enabled in config"),
        _check("OpenReview source", bool(config.get("sources.openreview.enabled", False)), "optional"),
        _check("Semantic Scholar key", bool(os.environ.get(config.get("sources.semantic_scholar.api_key_env", "SEMANTIC_SCHOLAR_API_KEY"), "")), "optional but improves rate limits"),
    ]
    stats = store.stats()
    lines = ["# AI Paper Agent 诊断", "", "## 检查项", ""]
    lines.extend(checks)
    lines.extend(
        [
            "",
            "## 数据库状态",
            "",
            f"- 论文：`{stats['papers']}`",
            f"- 已评分：`{stats['scored']}`",
            f"- 已解析：`{stats['parsed']}`",
            f"- 多角色分析：`{stats['role_analyses']}`",
            f"- 产物：`{stats['artifacts']}`",
            f"- 反馈：`{stats['feedback']}`",
            "",
            "## 产品建议",
            "",
            *_advice(config, stats),
        ]
    )
    return "\n".join(lines)


def format_status(store: PaperStore) -> str:
    stats = store.stats()
    lines = [
        "# AI Paper Agent 状态",
        "",
        f"- 论文：`{stats['papers']}`",
        f"- 有 PDF：`{stats['with_pdf']}`",
        f"- 已评分：`{stats['scored']}`",
        f"- 必读：`{stats['must_read']}`",
        f"- 值得略读：`{stats['worth_skimming']}`",
        f"- 已解析：`{stats['parsed']}`",
        f"- 多角色分析：`{stats['role_analyses']}`",
        f"- 产物：`{stats['artifacts']}`",
        f"- 反馈：`{stats['feedback']}`",
    ]
    return "\n".join(lines)


def _check(name: str, ok: bool, detail: str) -> str:
    status = "OK" if ok else "缺失"
    return f"- `{status}` {name}: {detail}"


def _has_requests() -> bool:
    return importlib.util.find_spec("requests") is not None


def _advice(config: Config, stats: dict[str, int]) -> list[str]:
    advice: list[str] = []
    if not config.env("parser.mineru_token_env"):
        advice.append("- 深度解析 PDF 前请设置 `MINERU_TOKEN`。")
    if not config.env("llm.api_key_env"):
        advice.append("- 多角色分析前请设置 LLM API key。")
    if stats["papers"] == 0:
        advice.append("- 先运行 `fetch` 填充论文收件箱。")
    if stats["papers"] > 0 and stats["scored"] == 0:
        advice.append("- 运行 `rank` 把论文收件箱变成阅读队列。")
    if stats["scored"] > 0 and stats["parsed"] == 0:
        advice.append("- 对高优先级论文运行 MinerU 精准解析。")
    if stats["parsed"] > 0 and stats["role_analyses"] == 0:
        advice.append("- 对已解析论文运行 `analyze` 生成研究判断。")
    if not advice:
        advice.append("- 系统状态良好。阅读报告后继续添加反馈。")
    return advice
