from __future__ import annotations

import json
import re

from ..models import Paper, PaperScore
from .llm import LLMClient


SCORE_KEYS = [
    "novelty",
    "evidence",
    "reproducibility",
    "engineering_value",
    "trend_relevance",
    "audience_fit",
    "risk",
]


def rerank_with_llm(
    llm: LLMClient,
    papers: list[Paper],
    heuristic_scores: dict[str, PaperScore],
    topics: list[str],
    audience: list[str],
    batch_size: int = 8,
) -> list[PaperScore]:
    output: list[PaperScore] = []
    for start in range(0, len(papers), batch_size):
        batch = papers[start : start + batch_size]
        prompt = _ranking_prompt(batch, heuristic_scores, topics, audience)
        output.extend(_parse_rankings(llm.complete(prompt), heuristic_scores, batch))
    return output


def _ranking_prompt(
    papers: list[Paper],
    heuristic_scores: dict[str, PaperScore],
    topics: list[str],
    audience: list[str],
) -> str:
    rows = []
    for idx, paper in enumerate(papers, start=1):
        score = heuristic_scores.get(paper.paper_id)
        rows.append(
            {
                "idx": idx,
                "paper_id": paper.paper_id,
                "title": paper.title,
                "abstract": _clip(paper.abstract, 1800),
                "source": paper.source,
                "venue": paper.venue,
                "published": paper.published,
                "categories": paper.categories,
                "pdf_url": paper.pdf_url,
                "code_url": paper.code_url,
                "heuristic_score": score.final_score if score else None,
                "heuristic_reasons": score.reasons if score else [],
            }
        )
    return f"""
你是一个非常挑剔的 AI 顶会论文雷达和产品研究负责人。请根据用户画像，对候选论文做中文精排。

用户关心主题：
{json.dumps(topics, ensure_ascii=False, indent=2)}

用户受众画像：
{json.dumps(audience, ensure_ascii=False, indent=2)}

评分维度必须是 0-100：
- novelty: 问题或方法的新颖性，不要被标题党骗。
- evidence: 摘要中体现的实验、基准、消融、真实比较是否强。
- reproducibility: 是否可能复现，有无代码、PDF、清晰任务或数据。
- engineering_value: 对做产品、系统、agent pipeline 是否有工程启发。
- trend_relevance: 对当前 AI/agent/video/多模态趋势的重要性。
- audience_fit: 是否适合该用户今天投入时间读。
- risk: 水分、过窄、只做 survey/position、只有数据集无方法、证据不足等风险，越高越危险。

请特别注意：
1. 不是看到关键词就高分，要判断“值得读”的真实研究密度。
2. 顶会或 OpenReview/ACL/CVF 等来源可加分，但不要压过论文内容。
3. 适合产品化论文分析 agent 的论文、可复现系统论文、能启发训练/评测/工作流的论文要加分。
4. final_score 请综合各维度，risk 要扣分。
5. 分数必须校准：90 分以上非常罕见，只给“今天必须精读”的论文；80-89 是强推荐；70-79 是值得读；55-69 是值得略读。
6. 如果论文只是泛 agent，而不涉及 video / world model / multimodal video / long video，只能给产品架构加分，不能因为 agent 关键词直接满分。
7. priority 只能是 Must Read / Worth Skimming / Archive / Ignore。
8. 输出必须是合法 JSON，不要 Markdown，不要解释 JSON 外的文字。

候选论文：
{json.dumps(rows, ensure_ascii=False, indent=2)}

输出 JSON 数组，每个元素格式：
{{
  "paper_id": "原 paper_id",
  "novelty": 0,
  "evidence": 0,
  "reproducibility": 0,
  "engineering_value": 0,
  "trend_relevance": 0,
  "audience_fit": 0,
  "risk": 0,
  "final_score": 0,
  "priority": "Must Read",
  "reasons": ["中文理由1", "中文理由2", "中文理由3"]
}}
""".strip()


def _parse_rankings(
    text: str,
    heuristic_scores: dict[str, PaperScore],
    papers: list[Paper],
) -> list[PaperScore]:
    try:
        data = json.loads(_extract_json(text))
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    paper_map = {paper.paper_id: paper for paper in papers}
    scores = []
    for item in data:
        if not isinstance(item, dict):
            continue
        paper_id = str(item.get("paper_id", "")).strip()
        if not paper_id:
            continue
        base = heuristic_scores.get(paper_id)
        paper = paper_map.get(paper_id)
        values = {key: _num(item.get(key), getattr(base, key, 0) if base else 0) for key in SCORE_KEYS}
        model_final = _num(item.get("final_score"), base.final_score if base else 0)
        computed_final = _weighted_final(values)
        cap = _topic_cap(paper) if paper else 88
        final_score = round(min(model_final, computed_final, cap), 1)
        priority = _priority_from_score(final_score)
        reasons = item.get("reasons", [])
        if not isinstance(reasons, list):
            reasons = [str(reasons)]
        scores.append(
            PaperScore(
                paper_id=paper_id,
                novelty=values["novelty"],
                evidence=values["evidence"],
                reproducibility=values["reproducibility"],
                engineering_value=values["engineering_value"],
                trend_relevance=values["trend_relevance"],
                risk=values["risk"],
                audience_fit=values["audience_fit"],
                final_score=final_score,
                priority=priority,
                reasons=[str(reason).strip() for reason in reasons if str(reason).strip()][:5],
            )
        )
    return scores


def _extract_json(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    match = re.search(r"\[[\s\S]*\]", text)
    return match.group(0) if match else text


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _num(value: object, default: float = 0) -> float:
    try:
        return round(max(0, min(100, float(value))), 1)
    except (TypeError, ValueError):
        return round(float(default or 0), 1)


def _weighted_final(values: dict[str, float]) -> float:
    score = (
        values["novelty"] * 0.18
        + values["evidence"] * 0.17
        + values["reproducibility"] * 0.12
        + values["engineering_value"] * 0.16
        + values["trend_relevance"] * 0.18
        + values["audience_fit"] * 0.19
        - values["risk"] * 0.15
    )
    return round(max(0, min(100, score)), 1)


def _topic_cap(paper: Paper) -> float:
    text = f"{paper.title}\n{paper.abstract}".lower()
    video_hit = any(
        term in text
        for term in [
            "video",
            "text-to-video",
            "long-video",
            "world model",
            "multi-view",
            "visual generation",
        ]
    )
    generation_hit = any(
        term in text
        for term in [
            "video generation",
            "text-to-video",
            "world model",
            "video world model",
            "generate video",
            "generative video",
            "video generator",
            "video training",
        ]
    )
    agent_hit = any(
        term in text
        for term in [
            "agent",
            "multi-agent",
            "agentic",
            "tool use",
            "tool-use",
            "workflow",
            "planning",
            "memory",
        ]
    )
    if video_hit and agent_hit and generation_hit:
        return 96
    if video_hit and agent_hit:
        return 82
    if video_hit:
        return 78
    if agent_hit:
        return 78
    return 72


def _priority_from_score(score: float) -> str:
    if score >= 80:
        return "Must Read"
    if score >= 55:
        return "Worth Skimming"
    if score >= 45:
        return "Archive"
    return "Ignore"
