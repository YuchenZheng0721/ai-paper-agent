from __future__ import annotations

import html
import json
import os
from pathlib import Path

from ..models import Paper, PaperScore
from ..storage import PaperStore
from ..analysis.visual_evidence import extract_visual_evidence


def write_dashboard(store: PaperStore, workspace: Path, output_dir: Path | None = None) -> Path:
    output_dir = output_dir or workspace / "dashboard"
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "index.html"
    path.write_text(_render(store, workspace, output_dir), encoding="utf-8")
    store.add_artifact("dashboard", "dashboard_html", path)
    return path


def _render(store: PaperStore, workspace: Path, output_dir: Path) -> str:
    stats = store.stats()
    ranked = store.list_ranked(60)
    deep_dives = _deep_dives(store, ranked, workspace)
    topk = store.list_recommendations(str(_latest_date_from_artifacts(store) or ""))
    plan = _load_search_plan(workspace)
    queue_cards = "\n".join(_paper_card(paper, score, idx, workspace, output_dir) for idx, (paper, score) in enumerate(ranked[:24], 1))
    dive_cards = "\n".join(_dive_card(item, workspace, output_dir) for item in deep_dives)
    topk_cards = "\n".join(_topk_card(store, item, workspace, output_dir) for item in topk)
    query_chips = "\n".join(f"<span>{html.escape(query)}</span>" for query in _list(plan.get("search_queries"))[:18])
    intent = html.escape(str(plan.get("user_intent") or "暂无搜索计划。"))
    must = sum(1 for _, score in ranked if score and score.priority == "Must Read")
    skim = sum(1 for _, score in ranked if score and score.priority == "Worth Skimming")
    triage_selected = stats.get("triage_deep_dive", 0) + stats.get("triage_sample", 0)
    triage_skipped = stats.get("triage_skip", 0)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>AI Paper Agent 研究驾驶舱</title>
  <style>
    :root {{
      --bg:#f4f1ea; --panel:#fffdf8; --ink:#20211f; --muted:#64645e; --line:#ddd6c9;
      --teal:#0f766e; --teal-soft:#dff3ef; --gold:#a16207; --gold-soft:#fff2cc;
      --coral:#b4533f; --coral-soft:#ffe7df; --shadow:0 10px 28px rgba(35,31,24,.08);
    }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; color:var(--ink); background:var(--bg); font-family:"Segoe UI","Microsoft YaHei",Arial,sans-serif; line-height:1.55; }}
    a {{ color:var(--teal); text-decoration:none; }} a:hover {{ text-decoration:underline; }}
    .shell {{ max-width:1320px; margin:0 auto; padding:28px 24px 56px; }}
    .topbar {{ display:flex; justify-content:space-between; align-items:center; gap:20px; padding:12px 0 24px; border-bottom:1px solid var(--line); }}
    .brand {{ display:flex; align-items:center; gap:12px; min-width:0; }}
    .mark {{ width:38px; height:38px; border-radius:8px; background:var(--ink); color:var(--panel); display:grid; place-items:center; font-weight:800; }}
    h1,h2,h3,h4 {{ letter-spacing:0; }} .brand h1 {{ margin:0; font-size:21px; line-height:1.2; }}
    .brand p {{ margin:2px 0 0; color:var(--muted); font-size:13px; }}
    .actions {{ display:flex; gap:10px; flex-wrap:wrap; justify-content:flex-end; }}
    .button {{ min-height:36px; padding:8px 12px; border:1px solid var(--line); background:var(--panel); color:var(--ink); border-radius:6px; font-size:13px; }}
    .button.primary {{ background:var(--ink); color:var(--panel); border-color:var(--ink); }}
    .hero {{ display:grid; grid-template-columns:minmax(0,1.4fr) minmax(320px,.8fr); gap:24px; padding:26px 0; }}
    .intro h2 {{ margin:0 0 10px; font-size:38px; line-height:1.12; max-width:760px; }}
    .intro p {{ margin:0; color:var(--muted); max-width:760px; }}
    .runbox {{ border:1px solid var(--line); border-radius:8px; background:var(--panel); padding:18px; box-shadow:var(--shadow); }}
    .runbox h3 {{ margin:0 0 10px; font-size:16px; }}
    .command {{ background:#2b2925; color:#fff8eb; border-radius:6px; padding:12px; font-family:"Cascadia Code",Consolas,monospace; font-size:12px; overflow-x:auto; white-space:nowrap; }}
    .stats {{ display:grid; grid-template-columns:repeat(6,minmax(0,1fr)); gap:12px; margin:8px 0 28px; }}
    .stat {{ background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:14px; min-height:86px; }}
    .stat b {{ display:block; font-size:26px; line-height:1.15; }} .stat span,.meta {{ color:var(--muted); font-size:13px; }}
    .layout {{ display:grid; grid-template-columns:300px minmax(0,1fr); gap:22px; align-items:start; }}
    .side {{ position:sticky; top:18px; border:1px solid var(--line); border-radius:8px; background:var(--panel); padding:16px; }}
    .side h3,.section h3 {{ margin:0 0 12px; font-size:17px; }} .intent {{ color:var(--muted); font-size:14px; margin-bottom:12px; }}
    .chips {{ display:flex; flex-wrap:wrap; gap:7px; }} .chips span {{ border:1px solid var(--line); background:#fbf7ed; border-radius:999px; padding:5px 9px; font-size:12px; color:#4e4a42; }}
    .section {{ margin-bottom:24px; }} .toolbar {{ display:flex; gap:10px; align-items:center; justify-content:space-between; margin-bottom:12px; flex-wrap:wrap; }}
    .tabs {{ display:flex; gap:8px; flex-wrap:wrap; }} .tab {{ border:1px solid var(--line); background:var(--panel); color:var(--ink); border-radius:6px; padding:7px 10px; font-size:13px; cursor:pointer; }}
    .tab.active {{ background:var(--teal); color:white; border-color:var(--teal); }}
    .search {{ min-width:260px; min-height:36px; border:1px solid var(--line); border-radius:6px; padding:7px 10px; background:var(--panel); }}
    .paper-grid {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; }}
    .paper {{ border:1px solid var(--line); border-radius:8px; background:var(--panel); padding:15px; min-height:260px; display:flex; flex-direction:column; gap:9px; }}
    .paper header {{ display:flex; justify-content:space-between; gap:12px; align-items:flex-start; }} .rank {{ color:var(--muted); font-weight:700; font-size:13px; }}
    .paper h4 {{ margin:0; font-size:16px; line-height:1.32; }} .paper-meta {{ color:var(--muted); font-size:12px; display:flex; gap:8px; flex-wrap:wrap; }}
    .badge {{ border-radius:999px; padding:4px 8px; font-size:12px; white-space:nowrap; }} .must {{ background:var(--coral-soft); color:var(--coral); }} .skim {{ background:var(--gold-soft); color:var(--gold); }} .archive {{ background:var(--teal-soft); color:var(--teal); }}
    .score {{ font-size:24px; font-weight:800; }} .abstract {{ color:#3f3d38; font-size:13px; max-height:82px; overflow:hidden; }} .reasons {{ color:var(--muted); font-size:13px; }}
    .links {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:auto; }} .links a,.filelink {{ border:1px solid var(--line); border-radius:6px; padding:6px 8px; background:#faf6ec; font-size:12px; }}
    .dive-list {{ display:grid; gap:12px; }} .dive {{ border:1px solid var(--line); border-radius:8px; background:var(--panel); padding:17px; }} .dive h4 {{ margin:0 0 8px; font-size:18px; }}
    .preview {{ color:#3f3d38; font-size:14px; margin:10px 0; }} .files {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; }}
    @media (max-width:980px) {{ .hero,.layout {{ grid-template-columns:1fr; }} .side {{ position:static; }} .stats {{ grid-template-columns:repeat(3,minmax(0,1fr)); }} .paper-grid {{ grid-template-columns:1fr; }} }}
    @media (max-width:620px) {{ .shell {{ padding:18px 14px 40px; }} .topbar {{ align-items:flex-start; flex-direction:column; }} .intro h2 {{ font-size:29px; }} .stats {{ grid-template-columns:repeat(2,minmax(0,1fr)); }} .files {{ grid-template-columns:1fr; }} .search {{ min-width:100%; width:100%; }} }}
  </style>
</head>
<body>
  <div class="shell">
    <nav class="topbar">
      <div class="brand"><div class="mark">PA</div><div><h1>AI Paper Agent</h1><p>视频生成与 Agent 研究驾驶舱</p></div></div>
      <div class="actions"><a class="button" href="{_href(workspace / 'briefs' / 'daily_brief_2026-04-24.html', output_dir)}">打开日报</a><a class="button" href="{_href(workspace / '试跑_agent_视频生成_完整流程结果_2026-04-24.html', output_dir)}">试跑总结</a><a class="button primary" href="#deep">查看精读</a></div>
    </nav>
    <section class="hero"><div class="intro"><h2>从一条研究兴趣，到一组可执行的精读判断。</h2><p>这里汇总 Gemini 搜索规划、论文队列、精排分数、MinerU 解析状态和中文深度报告。目标不是堆论文，而是让你每天知道先读什么、为什么读、下一步怎么用。</p></div><div class="runbox"><h3>一键闭环命令</h3><div class="command">python -m paper_agent.cli --config config.video_agent.toml run --date 2026-04-24 --rank-top 500 --deep-dive-k 4</div></div></section>
    <section class="stats"><div class="stat"><b>{stats.get("papers", 0)}</b><span>论文候选</span></div><div class="stat"><b>{stats.get("scored", 0)}</b><span>已评分</span></div><div class="stat"><b>{stats.get("must_read", 0)}</b><span>必读</span></div><div class="stat"><b>{stats.get("worth_skimming", 0)}</b><span>值得略读</span></div><div class="stat"><b>{triage_selected}</b><span>Triage 选入深挖</span></div><div class="stat"><b>{triage_skipped}</b><span>Triage 跳过</span></div></section>
    <div class="layout">
      <aside class="side"><h3>Gemini 搜索意图</h3><div class="intent">{intent}</div><div class="chips">{query_chips}</div></aside>
      <main>
        <section class="section"><div class="toolbar"><div><h3>阅读队列</h3><div class="meta">当前展示前 24 篇，含 {must} 篇必读、{skim} 篇值得略读</div></div><div class="tabs"><button class="tab active" data-filter="all">全部</button><button class="tab" data-filter="Must Read">必读</button><button class="tab" data-filter="Worth Skimming">值得略读</button></div><input class="search" id="search" placeholder="搜索标题、来源、理由"></div><div class="paper-grid" id="papers">{queue_cards}</div></section>
        <section class="section" id="topk"><h3>🔥 Top-10 可复现高价值推荐</h3><div class="dive-list">{topk_cards or '<div class="dive">尚未生成 Top-K 推荐（请运行 `paper-agent topk --date ...` 或执行 `run`）。</div>'}</div></section>
        <section class="section" id="deep"><h3>已完成精读</h3><div class="dive-list">{dive_cards or '<div class="dive">还没有完成精读报告。</div>'}</div></section>
        <section class="section"><h3>常用入口</h3><div class="files">{_recent_links(workspace, output_dir)}</div></section>
      </main>
    </div>
  </div>
  <script>
    const tabs=Array.from(document.querySelectorAll(".tab")); const cards=Array.from(document.querySelectorAll(".paper")); const search=document.getElementById("search"); let active="all";
    function applyFilter(){{ const q=(search.value||"").toLowerCase(); cards.forEach(card=>{{ const okTab=active==="all"||card.dataset.priority===active; const okText=card.innerText.toLowerCase().includes(q); card.style.display=okTab&&okText?"":"none"; }}); }}
    tabs.forEach(tab=>tab.addEventListener("click",()=>{{ tabs.forEach(item=>item.classList.remove("active")); tab.classList.add("active"); active=tab.dataset.filter; applyFilter(); }})); search.addEventListener("input",applyFilter);
  </script>
</body>
</html>"""


def _paper_card(paper: Paper, score: PaperScore | None, idx: int, workspace: Path, output_dir: Path) -> str:
    priority = score.priority if score else "Archive"
    cls = {"Must Read": "must", "Worth Skimming": "skim"}.get(priority, "archive")
    score_text = f"{score.final_score:.1f}" if score else "0.0"
    reasons = "；".join(score.reasons[:2]) if score and score.reasons else "暂无入选理由。"
    abstract = paper.abstract[:240] + ("..." if len(paper.abstract) > 240 else "")
    report = workspace / "reports" / f"{_safe_id(paper.paper_id)}.md"
    report_html = report.with_suffix(".html")
    dossier_html = workspace / "dossiers" / f"{_safe_id(paper.paper_id)}_dossier.html"
    links = [
        f'<a href="{html.escape(paper.source_url)}">论文页</a>' if paper.source_url else "",
        f'<a href="{html.escape(paper.pdf_url)}">PDF</a>' if paper.pdf_url else "",
        _local_link("报告", report_html if report_html.exists() else report, output_dir),
        _local_link("Dossier", dossier_html, output_dir),
    ]
    return f"""<article class="paper" data-priority="{html.escape(priority)}"><header><div><div class="rank">#{idx}</div><h4>{html.escape(paper.title)}</h4></div><div><div class="score">{score_text}</div><span class="badge {cls}">{_priority_zh(priority)}</span></div></header><div class="paper-meta"><span>{html.escape(paper.source or "unknown")}</span><span>{html.escape(paper.published[:10])}</span><span>{html.escape(paper.paper_id)}</span></div><div class="abstract">{html.escape(abstract)}</div><div class="reasons">{html.escape(reasons)}</div><div class="links">{''.join(link for link in links if link)}</div></article>"""


def _deep_dives(store: PaperStore, ranked: list[tuple[Paper, PaperScore | None]], workspace: Path) -> list[dict[str, object]]:
    items = []
    for paper, score in ranked:
        parsed = store.get_parsed(paper.paper_id)
        report = workspace / "reports" / f"{_safe_id(paper.paper_id)}.md"
        report_html = report.with_suffix(".html")
        dossier = workspace / "dossiers" / f"{_safe_id(paper.paper_id)}_dossier.md"
        dossier_html = workspace / "dossiers" / f"{_safe_id(paper.paper_id)}_dossier.html"
        figures = _figures(parsed.markdown_path if parsed else "", workspace)
        if parsed or report.exists() or dossier.exists():
            items.append({"paper": paper, "score": score, "parsed": parsed, "report": report_html if report_html.exists() else report, "dossier": dossier, "dossier_html": dossier_html, "preview": _preview(report), "figures": figures})
    return items[:12]


def _dive_card(item: dict[str, object], workspace: Path, output_dir: Path) -> str:
    paper = item["paper"]
    score = item["score"]
    assert isinstance(paper, Paper)
    score_text = f"{score.final_score:.1f} / {_priority_zh(score.priority)}" if isinstance(score, PaperScore) else "未评分"
    parsed = item.get("parsed")
    parsed_path = Path(parsed.markdown_path) if parsed else None
    links = [
        _local_link("深度报告", item.get("report"), output_dir),
        _local_link("Dossier Markdown", item.get("dossier"), output_dir),
        _local_link("Dossier HTML", item.get("dossier_html"), output_dir),
        _local_link("解析 Markdown", parsed_path, output_dir),
    ]
    figure_html = "".join(
        f'<figure style="margin:10px 0"><img src="{_href(Path(fig["path"]), output_dir)}" alt="{html.escape(fig["caption"] or "关键图")}" style="max-width:100%;border:1px solid var(--line);border-radius:6px"><figcaption class="meta">{html.escape(fig["caption"] or "未找到图注")}</figcaption></figure>'
        for fig in item.get("figures", [])[:2]
    )
    return f"""<article class="dive"><div class="meta">{html.escape(score_text)} · {html.escape(paper.paper_id)}</div><h4>{html.escape(paper.title)}</h4>{figure_html}<div class="preview">{html.escape(str(item.get("preview") or "暂无预览。"))}</div><div class="links">{''.join(link for link in links if link)}</div></article>"""


def _topk_card(store: PaperStore, item: dict[str, object], workspace: Path, output_dir: Path) -> str:
    paper_id = str(item.get("paper_id") or "")
    paper = store.get_paper(paper_id)
    if not paper:
        return ""
    rank = int(item.get("rank") or 0)
    value_score = float(item.get("value_score") or 0.0)
    ease_score = float(item.get("ease_score") or 0.0)
    reasons = item.get("reasons") or []
    reason_text = "；".join(str(x) for x in (reasons[:2] if isinstance(reasons, list) else []))
    dossier_html = workspace / "dossiers" / f"{_safe_id(paper.paper_id)}_dossier.html"
    links = [
        f'<a href="{html.escape(paper.source_url)}">论文页</a>' if paper.source_url else "",
        f'<a href="{html.escape(paper.code_url)}">代码</a>' if paper.code_url else "",
        _local_link("Dossier", dossier_html, output_dir),
    ]
    return f"""<article class="dive"><div class="meta">#{rank} · 价值 {value_score:.1f} · 易复现 {ease_score:.1f}</div><h4>{html.escape(paper.title)}</h4><div class="preview">{html.escape(reason_text or '—')}</div><div class="links">{''.join(link for link in links if link)}</div></article>"""


def _latest_date_from_artifacts(store: PaperStore) -> str | None:
    # Heuristic: use newest daily_brief artifact path to infer date.
    artifacts = store.list_artifacts("daily")
    for item in artifacts:
        path = str(item.get("path") or "")
        if "daily_brief_" in path:
            name = path.split("daily_brief_", 1)[-1]
            return name.split(".", 1)[0]
    return None


def _recent_links(workspace: Path, output_dir: Path) -> str:
    candidates = [
        ("中文日报", workspace / "briefs" / "daily_brief_2026-04-24.html"),
        ("搜索计划", workspace / "search_plans" / "latest_search_plan.json"),
        ("试跑总结", workspace / "试跑_agent_视频生成_完整流程结果_2026-04-24.html"),
        ("闭环总结", workspace / "闭环运行总结_2026-04-24.html"),
    ]
    return "\n".join(f'<a class="filelink" href="{_href(path, output_dir)}">{html.escape(label)}</a>' for label, path in candidates if path.exists())


def _load_search_plan(workspace: Path) -> dict[str, object]:
    path = workspace / "search_plans" / "latest_search_plan.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _preview(path: Path) -> str:
    if not path.exists():
        return ""
    lines = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("# "):
            lines.append(stripped.strip("#* ："))
    return " ".join(lines[:3])[:360]


def _figures(markdown_path: str, workspace: Path) -> list[dict[str, str]]:
    if not markdown_path:
        return []
    path = Path(markdown_path)
    if not path.exists():
        return []
    evidence = extract_visual_evidence(path.read_text(encoding="utf-8", errors="ignore"), path, max_figures=3, max_tables=0)
    return evidence.figures


def _local_link(label: str, path: object, output_dir: Path) -> str:
    if not isinstance(path, Path) or not path.exists():
        return ""
    return f'<a href="{_href(path, output_dir)}">{html.escape(label)}</a>'


def _href(path: Path, output_dir: Path) -> str:
    return html.escape(os.path.relpath(path.resolve(), output_dir.resolve()).replace("\\", "/"))


def _list(value: object) -> list[str]:
    return [str(item) for item in value] if isinstance(value, list) else []


def _safe_id(value: str) -> str:
    return value.replace(":", "_").replace("/", "_").replace("\\", "_")


def _priority_zh(priority: str) -> str:
    return {"Must Read": "必读", "Worth Skimming": "值得略读", "Archive": "归档", "Ignore": "忽略"}.get(priority, priority)
