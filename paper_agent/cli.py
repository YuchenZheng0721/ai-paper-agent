from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from .analysis import AnalysisOrchestrator, build_search_plan, rank_paper, rerank_with_llm, save_search_plan
from .analysis.llm import LLMClient, LLMConfig
from .config import Config, load_config
from .diagnostics import format_status, run_doctor
from .fetcher import download_pdf
from .output import write_daily_brief, write_dashboard, write_html_from_markdown, write_paper_dossier
from .parsers import LocalTextParser, MinerUPrecisionParser
from .research import export_annotation_batch
from .sources import ArxivSource, OpenReviewSource, SemanticScholarSource
from .storage import PaperStore


def main() -> None:
    parser = argparse.ArgumentParser(prog="paper-agent")
    parser.add_argument("--config", default="config.toml")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor")
    sub.add_parser("status")
    queue_cmd = sub.add_parser("queue")
    queue_cmd.add_argument("--top", type=int, default=20)
    sub.add_parser("fetch")
    rank_cmd = sub.add_parser("rank")
    rank_cmd.add_argument("--top", type=int, default=None)

    parse_cmd = sub.add_parser("parse")
    parse_cmd.add_argument("--paper-id", required=True)

    analyze_cmd = sub.add_parser("analyze")
    analyze_cmd.add_argument("--paper-id", required=True)

    paper_cmd = sub.add_parser("paper")
    paper_cmd.add_argument("--paper-id", required=True)
    paper_cmd.add_argument("--no-html", action="store_true")

    html_cmd = sub.add_parser("html")
    html_cmd.add_argument("--input", required=True)
    html_cmd.add_argument("--output", default=None)

    dashboard_cmd = sub.add_parser("dashboard")
    dashboard_cmd.add_argument("--output-dir", default=None)

    feedback_cmd = sub.add_parser("feedback")
    feedback_cmd.add_argument("--paper-id", required=True)
    feedback_cmd.add_argument("--signal", required=True)
    feedback_cmd.add_argument("--note", default="")

    brief_cmd = sub.add_parser("brief")
    brief_cmd.add_argument("--date", default=str(date.today()))
    brief_cmd.add_argument("--top", type=int, default=None)

    run_cmd = sub.add_parser("run")
    run_cmd.add_argument("--date", default=str(date.today()))
    run_cmd.add_argument("--rank-top", type=int, default=None)
    run_cmd.add_argument("--deep-dive-k", type=int, default=None)
    run_cmd.add_argument("--skip-fetch", action="store_true")

    export_cmd = sub.add_parser("export-annotations")
    export_cmd.add_argument("--output", default=None)
    export_cmd.add_argument("--limit", type=int, default=50)

    args = parser.parse_args()
    config = load_config(args.config)
    store = PaperStore(config.db_path)
    try:
        if args.cmd == "doctor":
            print(run_doctor(config, store))
        elif args.cmd == "status":
            print(format_status(store))
        elif args.cmd == "queue":
            print(cmd_queue(store, args.top))
        elif args.cmd == "fetch":
            print(f"fetched {cmd_fetch(config, store)} papers")
        elif args.cmd == "rank":
            print(f"ranked {cmd_rank(config, store, args.top)} papers")
        elif args.cmd == "parse":
            path = cmd_parse(config, store, args.paper_id)
            print(f"parsed: {path}")
        elif args.cmd == "analyze":
            path = cmd_analyze(config, store, args.paper_id)
            print(f"report: {path}")
        elif args.cmd == "paper":
            path = cmd_paper(config, store, args.paper_id, make_html=not args.no_html)
            print(f"paper dossier: {path}")
        elif args.cmd == "html":
            output = Path(args.output) if args.output else None
            path = write_html_from_markdown(Path(args.input), output)
            print(f"html: {path}")
        elif args.cmd == "dashboard":
            output_dir = Path(args.output_dir) if args.output_dir else None
            path = write_dashboard(store, config.workspace, output_dir)
            print(f"dashboard: {path}")
        elif args.cmd == "feedback":
            store.add_feedback(args.paper_id, args.signal, args.note)
            print(f"feedback saved for {args.paper_id}: {args.signal}")
        elif args.cmd == "brief":
            path = cmd_brief(config, store, args.date, args.top)
            print(f"brief: {path}")
        elif args.cmd == "run":
            fetched = 0 if args.skip_fetch else cmd_fetch(config, store)
            ranked = cmd_rank(config, store, args.rank_top)
            deep_dive_k = args.deep_dive_k or config.get("ranking.deep_dive_k", 3)
            top_papers = store.list_ranked(deep_dive_k)
            completed = []
            failed = []
            for paper, _ in top_papers:
                try:
                    cmd_parse(config, store, paper.paper_id)
                    cmd_analyze(config, store, paper.paper_id)
                    dossier = cmd_paper(config, store, paper.paper_id)
                    completed.append(f"{paper.paper_id} -> {dossier}")
                except Exception as exc:  # noqa: BLE001
                    failed.append(f"{paper.paper_id}: {exc}")
                    print(f"deep dive skipped for {paper.paper_id}: {exc}")
            brief = cmd_brief(config, store, args.date, None)
            dashboard = write_dashboard(store, config.workspace)
            print(
                "run complete: "
                f"fetched={fetched}, ranked={ranked}, "
                f"deep_dive_done={len(completed)}, deep_dive_failed={len(failed)}, "
                f"brief={brief}, dashboard={dashboard}"
            )
        elif args.cmd == "export-annotations":
            output = Path(args.output) if args.output else config.workspace / "annotations" / "paper_triage_batch.jsonl"
            path = export_annotation_batch(store, output, args.limit)
            print(f"annotation batch: {path}")
    finally:
        store.close()


def cmd_fetch(config: Config, store: PaperStore) -> int:
    topics = config.get("profile.topics", [])
    if config.get("search.llm_planning_enabled", False):
        llm = LLMClient(
            LLMConfig(
                provider=config.get("search.llm_provider", config.get("llm.provider", "gemini")),
                model=config.get("search.llm_model", config.get("llm.model", "gemini-2.5-flash")),
                api_key=config.env("llm.api_key_env"),
                base_url=config.get("llm.base_url", "https://generativelanguage.googleapis.com/v1beta"),
                temperature=config.get("search.llm_temperature", 0.2),
                max_output_tokens=config.get("search.llm_max_output_tokens", 4000),
            )
        )
        plan = build_search_plan(
            llm,
            topics=topics,
            audience=config.get("profile.audience", []),
            negative_topics=config.get("profile.negative_topics", []),
            max_queries=int(config.get("search.max_queries", 18)),
        )
        save_search_plan(plan, config.workspace / "search_plans" / "latest_search_plan.json")
        topics = plan.search_queries or topics
    papers = []
    if config.get("sources.arxiv.enabled", True):
        papers.extend(
            ArxivSource(
                categories=config.get("sources.arxiv.categories", []),
                max_results=config.get("sources.arxiv.max_results", 80),
                days_back=config.get("sources.arxiv.days_back", 2),
            ).fetch(topics)
        )
    if config.get("sources.openreview.enabled", False):
        papers.extend(
            OpenReviewSource(
                venues=config.get("sources.openreview.venues", []),
                max_results=config.get("sources.openreview.max_results", 80),
            ).fetch()
        )
    if config.get("sources.semantic_scholar.enabled", False):
        papers.extend(
            SemanticScholarSource(
                api_key_env=config.get("sources.semantic_scholar.api_key_env", "SEMANTIC_SCHOLAR_API_KEY"),
                limit=20,
            ).fetch(topics)
        )
    return store.upsert_papers(papers)


def cmd_queue(store: PaperStore, top: int) -> str:
    rows = store.list_ranked(top)
    if not rows:
        return "暂无已排序论文。请先运行 `fetch` 和 `rank`。"
    lines = ["# 阅读队列", ""]
    for idx, (paper, score) in enumerate(rows, start=1):
        score_text = f"{score.final_score:.1f} / {_priority_zh(score.priority)}" if score else "未评分"
        next_action = "解析 + 分析" if score and score.priority in {"Must Read", "Worth Skimming"} else "归档"
        lines.extend(
            [
                f"{idx}. [{score_text}] {paper.title}",
               f"   id: {paper.paper_id}",
                f"   下一步: {next_action}",
                f"   链接: {paper.source_url}",
                "",
            ]
        )
    return "\n".join(lines)


def _priority_zh(priority: str) -> str:
    return {
        "Must Read": "必读",
        "Worth Skimming": "值得略读",
        "Archive": "归档",
        "Ignore": "忽略",
    }.get(priority, priority)


def cmd_rank(config: Config, store: PaperStore, top: int | None) -> int:
    topics = config.get("profile.topics", [])
    negative = config.get("profile.negative_topics", [])
    limit = top or config.get("ranking.top_k", 10) * 5
    papers = store.list_papers(limit=limit)
    heuristic_scores = {}
    for paper in papers:
        score = rank_paper(
            paper,
            topics,
            negative,
            must_read_threshold=config.get("ranking.must_read_threshold", 75),
            skim_threshold=config.get("ranking.skim_threshold", 55),
        )
        heuristic_scores[paper.paper_id] = score
        store.upsert_score(score)
    if config.get("ranking.llm_rerank_enabled", False) and papers:
        rerank_k = min(len(papers), int(config.get("ranking.llm_rerank_k", config.get("ranking.top_k", 10))))
        candidates = sorted(
            papers,
            key=lambda item: heuristic_scores[item.paper_id].final_score,
            reverse=True,
        )[:rerank_k]
        llm = LLMClient(
            LLMConfig(
                provider=config.get("ranking.llm_provider", config.get("llm.provider", "gemini")),
                model=config.get("ranking.llm_model", config.get("llm.model", "gemini-2.5-flash")),
                api_key=config.env("llm.api_key_env"),
                base_url=config.get("llm.base_url", "https://generativelanguage.googleapis.com/v1beta"),
                temperature=config.get("ranking.llm_temperature", 0.1),
                max_output_tokens=config.get("ranking.llm_max_output_tokens", 12000),
            )
        )
        llm_scores = rerank_with_llm(
            llm,
            candidates,
            heuristic_scores,
            topics=topics,
            audience=config.get("profile.audience", []),
            batch_size=int(config.get("ranking.llm_batch_size", 8)),
        )
        for score in llm_scores:
            store.upsert_score(score)
    return len(papers)


def cmd_parse(config: Config, store: PaperStore, paper_id: str) -> Path:
    paper = store.get_paper(paper_id)
    if not paper:
        raise ValueError(f"unknown paper: {paper_id}")
    parsed = store.get_parsed(paper_id)
    if parsed:
        return Path(parsed.markdown_path)
    workspace = config.workspace
    pdf_dir = workspace / "pdfs"
    parsed_dir = workspace / config.get("parser.output_dir", "parsed")
    pdf_path = download_pdf(paper, pdf_dir) if paper.pdf_url else None
    if pdf_path:
        token = config.env("parser.mineru_token_env")
        parser = MinerUPrecisionParser(
            token=token,
            output_dir=parsed_dir,
            model_version=config.get("parser.model_version", "vlm"),
            enable_formula=config.get("parser.enable_formula", True),
            enable_table=config.get("parser.enable_table", True),
            language=config.get("parser.language", "en"),
            poll_seconds=config.get("parser.poll_seconds", 5),
            timeout_seconds=config.get("parser.timeout_seconds", 600),
        )
        parsed = parser.parse_file(paper.paper_id, pdf_path)
    else:
        parsed = LocalTextParser(parsed_dir).parse_metadata_only(paper.paper_id, paper.title, paper.abstract)
    store.upsert_parsed(parsed)
    return Path(parsed.markdown_path)


def cmd_analyze(config: Config, store: PaperStore, paper_id: str) -> Path:
    paper = store.get_paper(paper_id)
    if not paper:
        raise ValueError(f"unknown paper: {paper_id}")
    llm = LLMClient(
        LLMConfig(
            provider=config.get("llm.provider", "openai"),
            model=config.get("llm.model", "gpt-5.4"),
            api_key=config.env("llm.api_key_env"),
            base_url=config.get("llm.base_url", "https://api.openai.com/v1"),
            temperature=config.get("llm.temperature", 0.2),
            max_output_tokens=config.get("llm.max_output_tokens", 6000),
        )
    )
    orchestrator = AnalysisOrchestrator(store, llm, config.workspace / "reports")
    path = orchestrator.analyze(paper)
    html_path = write_html_from_markdown(path)
    store.add_artifact(paper.paper_id, "deep_report_html", html_path)
    return path


def cmd_paper(config: Config, store: PaperStore, paper_id: str, make_html: bool = True) -> Path:
    paper = store.get_paper(paper_id)
    if not paper:
        raise ValueError(f"unknown paper: {paper_id}")
    return write_paper_dossier(
        store,
        paper,
        store.get_score(paper_id),
        config.workspace / "dossiers",
        make_html=make_html,
    )


def cmd_brief(config: Config, store: PaperStore, brief_date: str, top: int | None) -> Path:
    ranked = store.list_ranked(top or config.get("ranking.top_k", 10))
    path = write_daily_brief(
        store,
        config.workspace / config.get("delivery.output_dir", "briefs"),
        brief_date,
        ranked,
    )
    if "html" in config.get("delivery.formats", []):
        html_path = write_html_from_markdown(path)
        store.add_artifact("daily", "daily_brief_html", html_path)
    return path


if __name__ == "__main__":
    main()
