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
from .triage import triage_select
from .repro.github import GitHubLightFetcher
from .repro.predictor import ReproDifficultyPredictor
from .recommend import select_topk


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
    run_cmd.add_argument("--triage-enter", type=float, default=None)
    run_cmd.add_argument("--triage-skip", type=float, default=None)
    run_cmd.add_argument("--no-triage-judge", action="store_true")

    repro_cmd = sub.add_parser("repro")
    repro_cmd.add_argument("--paper-id", required=True)

    topk_cmd = sub.add_parser("topk")
    topk_cmd.add_argument("--date", default=str(date.today()))
    topk_cmd.add_argument("--k", type=int, default=10)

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
        elif args.cmd == "repro":
            assessment = cmd_repro(config, store, args.paper_id)
            print(
                "repro: "
                f"overall_risk={assessment.overall_risk:.2f}, "
                f"risk_score={assessment.risk_score:.1f}, "
                f"ease_score={assessment.ease_score:.1f}"
            )
        elif args.cmd == "topk":
            items = select_topk(store, config, run_date=args.date, k=args.k)
            print(f"topk: generated {len(items)} recommendations for {args.date}")
        elif args.cmd == "run":
            fetched = 0 if args.skip_fetch else cmd_fetch(config, store)
            ranked = cmd_rank(config, store, args.rank_top)
            # Deep dive selection is controlled by lightweight triage + budget.
            deep_dive_k = args.deep_dive_k or config.get("triage.deep_dive_budget", config.get("ranking.deep_dive_k", 3))
            # Optional CLI overrides.
            if args.triage_enter is not None:
                config.data.setdefault("triage", {})["enter_threshold"] = float(args.triage_enter)
            if args.triage_skip is not None:
                config.data.setdefault("triage", {})["skip_threshold"] = float(args.triage_skip)
            if args.no_triage_judge:
                config.data.setdefault("triage", {})["gray_zone_llm_enabled"] = False
            config.data.setdefault("triage", {})["deep_dive_budget"] = int(deep_dive_k)

            candidate_limit = args.rank_top or int(config.get("ranking.top_k", 10) * 5)
            candidates = store.list_ranked(candidate_limit)
            outcome = triage_select(candidates, config=config, store=store)
            for item in outcome.selected + outcome.skipped:
                store.upsert_triage(item)
            top_papers = [(store.get_paper(item.paper_id), store.get_score(item.paper_id)) for item in outcome.selected]
            top_papers = [(p, s) for p, s in top_papers if p is not None]
            completed = []
            failed = []
            for paper, _ in top_papers:
                try:
                    cmd_parse(config, store, paper.paper_id)
                    cmd_analyze(config, store, paper.paper_id)
                    dossier = cmd_paper(config, store, paper.paper_id)
                    if bool(config.get("repro.enabled", True)):
                        cmd_repro(config, store, paper.paper_id)
                    completed.append(f"{paper.paper_id} -> {dossier}")
                except Exception as exc:  # noqa: BLE001
                    failed.append(f"{paper.paper_id}: {exc}")
                    print(f"deep dive skipped for {paper.paper_id}: {exc}")
            brief = cmd_brief(config, store, args.date, None)
            try:
                select_topk(store, config, run_date=args.date, k=int(config.get("recommendation.top_k", 10)))
            except Exception as exc:  # noqa: BLE001
                print(f"topk skipped: {exc}")
            dashboard = write_dashboard(store, config.workspace)
            print(
                "run complete: "
                f"fetched={fetched}, ranked={ranked}, "
                f"triage_selected={len(outcome.selected)}, triage_skipped={len(outcome.skipped)}, "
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
    # Idempotency: if deep report already exists, reuse it.
    existing_artifacts = store.list_artifacts(paper_id)
    for item in existing_artifacts:
        if item.get("artifact_type") == "deep_report":
            path = Path(str(item.get("path") or ""))
            if path.exists():
                return path
    # Fallback: reuse expected report path if present.
    safe_id = paper_id.replace(":", "_").replace("/", "_").replace("\\", "_")
    report_path = config.workspace / "reports" / f"{safe_id}.md"
    if report_path.exists():
        if not any(a.get("artifact_type") == "deep_report" for a in existing_artifacts):
            store.add_artifact(paper.paper_id, "deep_report", report_path)
        html_path = report_path.with_suffix(".html")
        if html_path.exists() and not any(a.get("artifact_type") == "deep_report_html" for a in existing_artifacts):
            store.add_artifact(paper.paper_id, "deep_report_html", html_path)
        return report_path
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
    store.add_artifact(paper.paper_id, "deep_report", path)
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


def cmd_repro(config: Config, store: PaperStore, paper_id: str):
    paper = store.get_paper(paper_id)
    if not paper:
        raise ValueError(f"unknown paper: {paper_id}")
    parsed = store.get_parsed(paper_id)
    parsed_text = ""
    if parsed and parsed.markdown_path:
        try:
            parsed_text = Path(parsed.markdown_path).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            parsed_text = ""
    roles = store.list_role_analysis(paper_id)

    token_env = str(config.get("repro.github_token_env", "GITHUB_TOKEN"))
    token = config.env("repro.github_token_env") or config.env(token_env)  # tolerate either style
    timeout = int(config.get("repro.timeout_seconds", 10))
    fetcher = GitHubLightFetcher(token=token, timeout_seconds=timeout)
    snapshot = fetcher.fetch_snapshot(
        paper.code_url,
        extra_files=ReproDifficultyPredictor.KEY_DEP_FILES,
    )
    predictor = ReproDifficultyPredictor()
    assessment = predictor.assess(paper, parsed_markdown=parsed_text, roles=roles, github=snapshot)
    store.upsert_repro(assessment)
    return assessment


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
