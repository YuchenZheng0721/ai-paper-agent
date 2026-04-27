# CLI 命令参考（`paper-agent`）

CLI 入口在 `paper_agent/cli.py`。你可以用两种等价方式运行：

```bash
# 方式 A：模块入口
python -m paper_agent.cli --config config.toml <command> [args...]

# 方式 B：安装 console script 后
paper-agent --config config.toml <command> [args...]
```

全局参数：

- **`--config`**：配置文件路径，默认 `config.toml`

## `doctor`

自检：检查配置、数据库、外部 key/token 等，并给出下一步建议。

```bash
paper-agent --config config.toml doctor
```

## `status`

查看本地库统计信息（papers/scored/parsed/artifacts/feedback/triage/repro...）。

```bash
paper-agent --config config.toml status
```

## `fetch`

从配置启用的论文源抓取论文并入库。若开启 `search.llm_planning_enabled`，会先生成检索计划并保存到：

```text
<workspace>/search_plans/latest_search_plan.json
```

```bash
paper-agent --config config.toml fetch
```

## `rank`

对入库论文打分并写入 `scores` 表。支持启发式粗排与可选的 LLM 精排（由 `ranking.llm_rerank_enabled` 控制）。

```bash
paper-agent --config config.toml rank
paper-agent --config config.toml rank --top 200
```

## `queue`

输出阅读队列（带 paper_id 与下一步动作建议）。

```bash
paper-agent --config config.toml queue --top 20
```

## `brief`

生成指定日期的日报（Markdown；如果 `delivery.formats` 包含 `html`，会同时生成 HTML）。

```bash
paper-agent --config config.toml brief --date 2026-04-24 --top 10
```

输出目录由 `delivery.output_dir` 控制（默认 `briefs`）。

## `parse`

下载 PDF 并解析到 `<workspace>/<parser.output_dir>/...`。默认使用 MinerU 精准解析；若无 PDF 或下载失败，会降级为 metadata-only 解析。

```bash
paper-agent --config config.toml parse --paper-id "arxiv:2604.21816v1"
```

## `analyze`

对解析结果进行多角色分析并生成深度报告，写入：

```text
<workspace>/reports/<paper_id_safe>.md
<workspace>/reports/<paper_id_safe>.html
```

```bash
paper-agent --config config.toml analyze --paper-id "arxiv:2604.21816v1"
```

## `paper`

生成单篇 dossier（聚合元数据、分数、解析状态、角色分析、产物链接、反馈等），默认同时生成 HTML。

```bash
paper-agent --config config.toml paper --paper-id "arxiv:2604.21816v1"
paper-agent --config config.toml paper --paper-id "arxiv:2604.21816v1" --no-html
```

## `html`

把任意 Markdown 转成 HTML。

```bash
paper-agent --config config.toml html --input runs/reports/arxiv_2604.21816v1.md
paper-agent --config config.toml html --input runs/reports/arxiv_2604.21816v1.md --output /tmp/report.html
```

## `dashboard`

生成一个本地汇总 dashboard（HTML）。

```bash
paper-agent --config config.toml dashboard
paper-agent --config config.toml dashboard --output-dir /tmp/paper-agent-dashboard
```

## `feedback`

记录用户反馈（会写入 `feedback` 表，并在 dossier 中展示）。

```bash
paper-agent --config config.toml feedback --paper-id "arxiv:2604.21816v1" --signal more-like-this --note "repro + engineering heavy"
paper-agent --config config.toml feedback --paper-id "arxiv:2604.21816v1" --signal less-like-this --note "too incremental"
```

## `repro`

对可复现性风险做轻量评估（可选；依赖 GitHub 访问与 token 配置）。

```bash
paper-agent --config config.toml repro --paper-id "arxiv:2604.21816v1"
```

## `topk`

生成某一天的 top-k 推荐（写入 `recommendations` 表）。

```bash
paper-agent --config config.toml topk --date 2026-04-24 --k 10
```

## `export-annotations`

导出标注批次 JSONL，默认输出到：

```text
<workspace>/annotations/paper_triage_batch.jsonl
```

```bash
paper-agent --config config.toml export-annotations --limit 50
paper-agent --config config.toml export-annotations --limit 200 --output /tmp/paper_triage.jsonl
```

## `run`

一键闭环：`fetch → rank → triage → (parse/analyze/paper/repro)* → brief → topk → dashboard`。

```bash
paper-agent --config config.toml run --date 2026-04-24
paper-agent --config config.toml run --date 2026-04-24 --rank-top 300 --deep-dive-k 5
paper-agent --config config.toml run --date 2026-04-24 --skip-fetch
paper-agent --config config.toml run --date 2026-04-24 --triage-enter 72 --triage-skip 48
paper-agent --config config.toml run --date 2026-04-24 --no-triage-judge
```

