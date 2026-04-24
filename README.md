# AI Paper Agent

一个面向 AI 研究的论文情报 agent。它不是普通摘要器，而是把论文发现、PDF 精准解析、多角色判断、代码复现评估、趋势雷达和多受众输出串成一条流水线。

## Quick Start

```powershell
cd F:\文献\ai-paper-agent
py -m pip install -r requirements.txt
Copy-Item config.example.toml config.toml
$env:MINERU_TOKEN="your_mineru_token"
$env:GEMINI_API_KEY="your_gemini_key"
py -m paper_agent.cli --config config.toml run --date 2026-04-24
```

开发阶段可以不用模型和 MinerU，先跑发现与排序：

```powershell
py -m paper_agent.cli --config config.toml fetch
py -m paper_agent.cli --config config.toml rank --top 20
```

## Main Ideas

- `Paper Core`：先把论文变成统一核心卡片，再生成报告、日报、审稿、组会和传播内容。
- `Multi-role Judgement`：Scientist、Engineer、Skeptic、Trend Analyst、Teacher、Editor 多角色交叉分析。
- `Research Intelligence`：不仅总结“讲了什么”，还判断“为什么今天值得看”“是否过度宣传”“能不能复现”“适合谁”。
- `MinerU Precision`：默认使用 MinerU 精准 API 解析 PDF，保留公式、表格、图片和结构。
- `Gemini/OpenAI/Claude Ready`：LLM provider 支持 `gemini`、`openai`、`anthropic`，默认示例使用 Gemini。

## Commands

```powershell
py -m paper_agent.cli --config config.toml doctor
py -m paper_agent.cli --config config.toml status
py -m paper_agent.cli --config config.toml fetch
py -m paper_agent.cli --config config.toml rank
py -m paper_agent.cli --config config.toml queue --top 10
py -m paper_agent.cli --config config.toml parse --paper-id <id>
py -m paper_agent.cli --config config.toml analyze --paper-id <id>
py -m paper_agent.cli --config config.toml paper --paper-id <id>
py -m paper_agent.cli --config config.toml brief --date 2026-04-24
py -m paper_agent.cli --config config.toml run --date 2026-04-24
py -m paper_agent.cli --config config.toml export-annotations --limit 50
```

## Outputs

- `runs/papers.sqlite`：论文元数据、评分、分析结果、反馈记忆。
- `runs/pdfs/`：下载的论文 PDF。
- `runs/parsed/`：MinerU 解析后的 Markdown、图片和 JSON。
- `runs/briefs/`：每日研究简报。
- `runs/reports/`：单篇深度报告。
- `runs/dossiers/`：单篇论文工作台，包含元数据、评分、解析状态、角色分析、反馈记忆。

More examples:

- `docs/全流程案例.md`
- `docs/设计说明与实例.md`
