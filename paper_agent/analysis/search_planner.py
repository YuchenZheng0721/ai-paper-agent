from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .llm import LLMClient


@dataclass(slots=True)
class SearchPlan:
    user_intent: str
    search_queries: list[str] = field(default_factory=list)
    core_topics: list[str] = field(default_factory=list)
    negative_topics: list[str] = field(default_factory=list)
    venue_hints: list[str] = field(default_factory=list)
    rationale: list[str] = field(default_factory=list)


def build_search_plan(
    llm: LLMClient,
    topics: list[str],
    audience: list[str],
    negative_topics: list[str],
    max_queries: int = 18,
) -> SearchPlan:
    text = llm.complete(_planning_prompt(topics, audience, negative_topics, max_queries))
    plan = _parse_plan(text)
    if not plan.search_queries:
        return SearchPlan(
            user_intent="; ".join(topics),
            search_queries=topics,
            core_topics=topics,
            negative_topics=negative_topics,
            rationale=["Gemini 未返回可解析搜索计划，已回退到配置关键词。"],
        )
    return _trim_plan(plan, max_queries)


def save_search_plan(plan: SearchPlan, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "user_intent": plan.user_intent,
                "search_queries": plan.search_queries,
                "core_topics": plan.core_topics,
                "negative_topics": plan.negative_topics,
                "venue_hints": plan.venue_hints,
                "rationale": plan.rationale,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return path


def _planning_prompt(
    topics: list[str],
    audience: list[str],
    negative_topics: list[str],
    max_queries: int,
) -> str:
    return f"""
你是一个 AI 研究检索规划 agent。你的任务不是总结论文，而是把用户模糊的研究兴趣转成高召回、高精度的英文论文检索计划。

用户原始主题：
{json.dumps(topics, ensure_ascii=False, indent=2)}

用户画像：
{json.dumps(audience, ensure_ascii=False, indent=2)}

已有排除方向：
{json.dumps(negative_topics, ensure_ascii=False, indent=2)}

请生成适合 arXiv / OpenReview / Semantic Scholar 检索的计划。要求：
1. search_queries 必须是英文，适合直接搜索标题/摘要。
2. 不要只重复用户关键词，要扩展到相关说法，例如 world model、interactive video generation、embodied agent、video planning、multimodal agent、tool-use agent、long video memory、video evaluation agent。
3. query 要覆盖“视频生成 + agent”的交叉，也要覆盖能启发产品架构的 agent workflow / memory / tool routing / evaluation。
4. 不要过宽，例如单独 "agent" 或单独 "video" 禁止出现。
5. 每个 query 2-7 个词，最多 {max_queries} 条。
6. 输出必须是合法 JSON，不要 Markdown，不要 JSON 外文字。

JSON 格式：
{{
  "user_intent": "中文描述用户真实想找什么",
  "search_queries": ["query one", "query two"],
  "core_topics": ["英文核心主题"],
  "negative_topics": ["英文排除主题"],
  "venue_hints": ["ICLR", "NeurIPS", "CVPR", "ACL", "EMNLP"],
  "rationale": ["中文说明为什么这样扩展"]
}}
""".strip()


def _parse_plan(text: str) -> SearchPlan:
    try:
        data = json.loads(_extract_json_object(text))
    except json.JSONDecodeError:
        return SearchPlan(user_intent="")
    if not isinstance(data, dict):
        return SearchPlan(user_intent="")
    return SearchPlan(
        user_intent=str(data.get("user_intent") or ""),
        search_queries=_string_list(data.get("search_queries")),
        core_topics=_string_list(data.get("core_topics")),
        negative_topics=_string_list(data.get("negative_topics")),
        venue_hints=_string_list(data.get("venue_hints")),
        rationale=_string_list(data.get("rationale")),
    )


def _trim_plan(plan: SearchPlan, max_queries: int) -> SearchPlan:
    seen = set()
    queries = []
    for query in plan.search_queries:
        normalized = " ".join(query.lower().split())
        if normalized in seen:
            continue
        if normalized in {"agent", "agents", "video", "video generation"}:
            continue
        seen.add(normalized)
        queries.append(query)
    plan.search_queries = queries[:max_queries]
    return plan


def _extract_json_object(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    match = re.search(r"\{[\s\S]*\}", text)
    return match.group(0) if match else text


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]
