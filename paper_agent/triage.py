from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass

from .analysis.llm import LLMClient, LLMConfig
from .config import Config
from .models import Paper, PaperScore, TriageDecision, utc_now_iso
from .storage import PaperStore


@dataclass(slots=True)
class TriageOutcome:
    selected: list[TriageDecision]
    skipped: list[TriageDecision]


def triage_select(
    candidates: list[tuple[Paper, PaperScore | None]],
    *,
    config: Config,
    store: PaperStore,
    rng: random.Random | None = None,
) -> TriageOutcome:
    rng = rng or random.Random()
    budget = int(config.get("triage.deep_dive_budget", config.get("ranking.deep_dive_k", 5)))
    enter = float(config.get("triage.enter_threshold", 70))
    skip = float(config.get("triage.skip_threshold", 50))
    min_chars = int(config.get("triage.abstract_min_chars", 200))
    explore_rate = float(config.get("triage.explore_rate", 0.05))
    judge_enabled = bool(config.get("triage.gray_zone_llm_enabled", True))

    # Evaluate each candidate cheaply first.
    evaluated: list[TriageDecision] = []
    for paper, score in candidates:
        evaluated.append(_triage_one(paper, score, config=config, store=store))

    # Partition.
    eligible: list[TriageDecision] = []
    gray: list[TriageDecision] = []
    rejected: list[TriageDecision] = []
    for item, (paper, score) in zip(evaluated, candidates, strict=False):
        # Hard rejects already have decision=skip
        if item.decision == "skip":
            rejected.append(item)
            continue
        base_score = score.final_score if score else 0.0
        priority = score.priority if score else "Archive"
        item.score = float(base_score)
        if priority == "Must Read":
            eligible.append(item)
        elif base_score >= enter:
            eligible.append(item)
        elif base_score <= skip:
            item.decision = "skip"
            item.reasons.append(f"final_score <= {skip:.0f}")
            rejected.append(item)
        else:
            item.decision = "pending"
            item.reasons.append(f"gray_zone({skip:.0f}-{enter:.0f})")
            gray.append(item)

    # Sort eligible by score desc.
    eligible.sort(key=lambda x: x.score, reverse=True)

    selected: list[TriageDecision] = []
    skipped: list[TriageDecision] = []

    # Always take from eligible first, up to budget.
    for item in eligible:
        if len(selected) >= budget:
            item.decision = "skip"
            item.reasons.append(f"budget_exhausted({budget})")
            skipped.append(item)
            continue
        item.decision = "deep_dive"
        selected.append(item)

    # Gray-zone judge until budget is filled.
    if judge_enabled and len(selected) < budget and gray:
        llm = _build_judge_llm(config)
        # Judge higher score first (cheap heuristic).
        gray.sort(key=lambda x: x.score, reverse=True)
        for item in gray:
            if len(selected) >= budget:
                item.decision = "skip"
                item.reasons.append(f"budget_exhausted({budget})")
                skipped.append(item)
                continue
            paper = store.get_paper(item.paper_id)
            score = store.get_score(item.paper_id)
            if not paper:
                item.decision = "skip"
                item.reasons.append("paper_missing_in_store")
                skipped.append(item)
                continue
            verdict = _judge_with_llm(llm, config, paper, score)
            item.judge_provider = llm.config.provider
            item.judge_model = llm.config.model
            item.judge_verdict = verdict.raw
            item.reasons.extend(verdict.reasons[:4])
            if verdict.should_deep_dive:
                item.decision = "deep_dive"
                selected.append(item)
            else:
                item.decision = "skip"
                skipped.append(item)
    else:
        # No judge: everything gray gets skipped unless exploration picks them.
        for item in gray:
            item.decision = "skip"
            item.reasons.append("gray_zone_no_judge")
            skipped.append(item)

    # Exploration sampling (only if budget still available).
    if len(selected) < budget and explore_rate > 0:
        pool = [x for x in (rejected + skipped) if x.decision == "skip"]
        rng.shuffle(pool)
        for item in pool:
            if len(selected) >= budget:
                break
            if rng.random() <= explore_rate:
                item.decision = "sample"
                item.reasons.append("exploration_sample")
                selected.append(item)

    # Enforce min abstract chars: if too short, don't deep dive unless Must Read.
    # (This is checked in hard filters, but keep defensive.)
    final_selected: list[TriageDecision] = []
    for item in selected:
        paper = store.get_paper(item.paper_id)
        score = store.get_score(item.paper_id)
        if not paper:
            item.decision = "skip"
            item.reasons.append("paper_missing_in_store")
            skipped.append(item)
            continue
        priority = score.priority if score else "Archive"
        if priority != "Must Read" and len((paper.abstract or "").strip()) < min_chars:
            item.decision = "skip"
            item.reasons.append(f"abstract_too_short(<{min_chars})")
            skipped.append(item)
            continue
        if item.decision == "sample":
            # sampled papers are still deep-dived, but keep label for observability
            pass
        final_selected.append(item)

    # Include hard rejects in skipped output for observability.
    skipped.extend(rejected)
    return TriageOutcome(selected=final_selected, skipped=skipped)


def _triage_one(paper: Paper, score: PaperScore | None, *, config: Config, store: PaperStore) -> TriageDecision:
    min_chars = int(config.get("triage.abstract_min_chars", 200))
    reasons: list[str] = []
    decision = "ok"

    abstract = (paper.abstract or "").strip()
    if not abstract or len(abstract) < min_chars:
        decision = "skip"
        reasons.append(f"abstract_too_short(<{min_chars})")

    # Avoid recomputation: if already parsed and has analysis artifact, skip.
    if store.get_parsed(paper.paper_id):
        # Parsed alone is not always enough to skip, but usually means we've spent cost already.
        reasons.append("already_parsed")
    artifacts = store.list_artifacts(paper.paper_id)
    if any(item.get("artifact_type") == "deep_report" for item in artifacts):
        decision = "skip"
        reasons.append("already_analyzed(deep_report)")

    # Negative topic veto (lightweight).
    negative_topics = config.get("profile.negative_topics", [])
    if negative_topics:
        text = f"{paper.title}\n{paper.abstract}".lower()
        hits = [topic for topic in negative_topics if _contains_topic(text, str(topic))]
        if hits:
            decision = "skip"
            reasons.append("negative_topics: " + ", ".join(hits[:3]))

    # PDF availability: if parser is precision mode, prefer having a pdf_url.
    parser_mode = str(config.get("parser.mode", "mineru_precision"))
    if parser_mode == "mineru_precision" and not (paper.pdf_url or "").strip():
        decision = "skip"
        reasons.append("no_pdf_url_for_mineru")

    base = float(score.final_score) if score else 0.0
    if score and score.priority == "Must Read":
        reasons.append("priority=Must Read")
    reasons.extend((score.reasons if score else [])[:3])
    return TriageDecision(
        paper_id=paper.paper_id,
        decision=decision,
        score=base,
        reasons=reasons,
        created_at=utc_now_iso(),
    )


def _contains_topic(text: str, topic: str) -> bool:
    words = [w for w in re.split(r"\W+", topic.lower()) if len(w) > 2]
    return all(word in text for word in words[:3]) if words else False


@dataclass(slots=True)
class _JudgeVerdict:
    should_deep_dive: bool
    confidence: float
    reasons: list[str]
    raw: str


def _build_judge_llm(config: Config) -> LLMClient:
    provider = str(config.get("triage.judge_provider", config.get("llm.provider", "gemini")))
    model = str(config.get("triage.judge_model", config.get("llm.model", "gemini-2.5-flash")))
    api_key = config.env("llm.api_key_env")
    base_url = str(config.get("llm.base_url", "https://generativelanguage.googleapis.com/v1beta"))
    temperature = float(config.get("triage.judge_temperature", 0.1))
    max_tokens = int(config.get("triage.judge_max_output_tokens", 700))
    return LLMClient(
        LLMConfig(
            provider=provider,
            model=model,
            api_key=api_key,
            base_url=base_url,
            temperature=temperature,
            max_output_tokens=max_tokens,
        )
    )


def _judge_with_llm(llm: LLMClient, config: Config, paper: Paper, score: PaperScore | None) -> _JudgeVerdict:
    topics = config.get("profile.topics", [])
    audience = config.get("profile.audience", [])
    negative = config.get("profile.negative_topics", [])
    baseline = {
        "final_score": score.final_score if score else 0.0,
        "priority": score.priority if score else "Archive",
        "reasons": score.reasons if score else [],
    }
    prompt = (
        "You are a lightweight paper triage judge. Decide whether to spend expensive PDF parsing + deep multi-role analysis.\n"
        "Return STRICT JSON with keys: should_deep_dive (boolean), confidence (0-1), reasons (array of short strings).\n"
        "Be conservative with cost: only recommend deep dive if likely high value for the user's topics.\n\n"
        f"User topics: {json.dumps(topics, ensure_ascii=False)}\n"
        f"User audience: {json.dumps(audience, ensure_ascii=False)}\n"
        f"Negative topics: {json.dumps(negative, ensure_ascii=False)}\n"
        f"Baseline score: {json.dumps(baseline, ensure_ascii=False)}\n\n"
        f"Title: {paper.title}\n"
        f"Abstract: {paper.abstract}\n"
    )
    raw = llm.complete(prompt).strip()
    try:
        data = json.loads(_extract_json(raw))
        should = bool(data.get("should_deep_dive", False))
        conf = float(data.get("confidence", 0.5))
        reasons = [str(x) for x in (data.get("reasons") or [])][:6]
        return _JudgeVerdict(should_deep_dive=should, confidence=max(0.0, min(1.0, conf)), reasons=reasons, raw=raw)
    except Exception:
        # Fallback: if we can't parse judge output, do not deep dive by default.
        return _JudgeVerdict(
            should_deep_dive=False,
            confidence=0.2,
            reasons=["judge_parse_failed_fallback_skip"],
            raw=raw,
        )


def _extract_json(text: str) -> str:
    # Try best-effort extraction for models that wrap JSON.
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text

