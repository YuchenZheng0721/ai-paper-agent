# 视频生成 + Agent 全流程说明

这份文档解释当前产品已经能实现的完整流程：从你输入“视频生成和 agent”这个主题开始，到最终得到中文论文日报、顶会优先清单、单篇精读报告。

## 一句话版本

你输入一个研究主题，比如：

```text
视频生成 + agent
```

系统会自动：

```text
配置主题
  -> Gemini 生成搜索计划
  -> 抓 arXiv / OpenReview / Semantic Scholar
  -> 本地粗排 + Gemini 中文精排
  -> 生成中文阅读队列
  -> 生成中文日报和 HTML
  -> 挑重点论文用 MinerU 精准解析 PDF
  -> 用 Gemini 做中文多角色深度分析
  -> 生成中文单篇报告和 dossier
```

## 哪些是 Gemini 生成的

不是所有东西都是 Gemini 生成的。

当前系统分工是：

```text
本地 Python 代码
  负责配置、抓取、本地粗排、下载、数据库、日报模板、HTML 转换、队列、dossier。

论文源 API
  arXiv / OpenReview / Semantic Scholar 负责返回论文元数据、摘要、PDF 链接。

MinerU API
  负责把 PDF 精准解析成 Markdown、图片、layout JSON、content list。

Gemini API
  负责搜索计划生成、候选论文精排、多角色深度分析和最终研究报告。

Codex
  当前负责帮你开发、运行、调试、解释结果。
```

所以：

```text
fetch / rank / queue / brief
  fetch 会先调用 Gemini 生成检索计划，再调用论文源 API；rank 会先本地粗排，再按配置调用 Gemini 精排。

parse
  用 MinerU，不用 Gemini。

analyze
  用 Gemini。

paper
  汇总已有结果，主要是本地代码。
```

## 当前视频生成 + Agent 配置

配置文件：

```text
config.video_agent.toml
```

主题包含：

```text
video generation agent
text-to-video generation
world model video generation
multimodal agent
video generation evaluation
video in-context learning
agentic video generation
tool use agent
multi-agent systems
LLM agents
```

工作区：

```text
runs_video_agent/
```

## 第 1 步：检查系统

命令：

```powershell
py -m paper_agent.cli --config config.video_agent.toml doctor
```

作用：

```text
检查配置文件
检查数据库
检查 MinerU token
检查 Gemini key
检查论文源开关
给出下一步建议
```

输出是中文诊断报告。

## 第 2 步：抓论文

命令：

```powershell
py -m paper_agent.cli --config config.video_agent.toml fetch
```

这一步现在会先让 Gemini 把主题扩展成更聪明的英文检索计划，例如：

```text
video generation agent
agentic video generation
LLM video generation agent
multi-agent video generation
world model video generation
text-to-video agent
video generation evaluation agent
long video generation agent
```

搜索计划会保存到：

```text
runs_video_agent/search_plans/latest_search_plan.json
```

当前这轮结果：

```text
抓取候选：489 篇
```

它会从这些地方抓：

```text
arXiv
OpenReview
Semantic Scholar
```

抓到的信息包括：

```text
标题
摘要
作者
来源
PDF 链接
会议/venue
分类
原始 metadata
```

这些会进入 SQLite：

```text
runs_video_agent/papers.sqlite
```

## 第 3 步：排序

命令：

```powershell
py -m paper_agent.cli --config config.video_agent.toml rank --top 100
```

排序现在分两层：

```text
第 1 层：本地粗排
  用关键词、摘要、来源、PDF/code 可用性快速筛掉明显不相关的论文。

第 2 层：Gemini 精排
  对粗排后的前 40 篇做中文研究判断，重新给出分数、优先级和理由。
```

Gemini 精排维度包括：

```text
新颖性
实验与证据强度
可复现性
工程/产品价值
趋势相关性
受众匹配度
风险分
```

输出的优先级会显示为中文：

```text
必读
值得略读
归档
忽略
```

对应配置在：

```toml
[ranking]
llm_rerank_enabled = true
llm_provider = "gemini"
llm_model = "gemini-2.5-flash"
llm_rerank_k = 40
llm_batch_size = 8
```

## 第 4 步：查看中文阅读队列

命令：

```powershell
py -m paper_agent.cli --config config.video_agent.toml queue --top 15
```

本轮 Top 结果包括：

```text
MultiWorld: Scalable Multi-Agent Multi-View Video World Models
Tool Attention Is All You Need
Agentic AI for Personalized Physiotherapy
IMPACT-CYCLE
```

队列会告诉你：

```text
分数
优先级
paper id
下一步是解析分析还是归档
论文链接
```

## 第 5 步：生成中文日报

命令：

```powershell
py -m paper_agent.cli --config config.video_agent.toml brief --date 2026-04-24 --top 15
```

输出：

```text
runs_video_agent/briefs/daily_brief_2026-04-24.md
runs_video_agent/briefs/daily_brief_2026-04-24.html
```

日报内容包括：

```text
编辑判断
必读
值得略读
归档 / 暂不优先
趋势信号
```

这是本地代码生成的中文模板，不需要 Gemini。

## 第 6 步：结合顶会来源做优先清单

我额外联网核验了顶会/官方来源，并写了：

```text
runs_video_agent/视频生成_agent_顶会优先清单_2026-04-24.md
runs_video_agent/视频生成_agent_顶会优先清单_2026-04-24.html
```

里面优先推荐：

```text
PresentAgent
  EMNLP 2025 Demo

Video In-context Learning
  ICLR 2025 Poster

Generative Video Propagation
  CVPR 2025

VF-Eval
  ACL 2025 Long Paper

VidCapBench
  Findings of ACL 2025

VideoGen-Eval
  Agent-based video generation evaluation
```

这一步目前是 Codex 辅助联网查证后写入的，不是自动管线完全生成。后续可以把 ACL Anthology / CVF / OpenReview 官方源接进代码。

## 第 7 步：MinerU 精准解析重点论文

命令示例：

```powershell
$env:MINERU_TOKEN="你的 MinerU token"
py -m paper_agent.cli --config config.video_agent.toml parse --paper-id "arxiv:2604.18564v2"
```

输出：

```text
runs_video_agent/pdfs/
runs_video_agent/parsed/<paper_id>/full.md
runs_video_agent/parsed/<paper_id>/images/
runs_video_agent/parsed/<paper_id>/layout.json
runs_video_agent/parsed/<paper_id>/content_list_v2.json
```

这一步使用 MinerU，不使用 Gemini。

## 第 8 步：Gemini 中文多角色分析

命令示例：

```powershell
$env:GEMINI_API_KEY="你的 Gemini key"
py -m paper_agent.cli --config config.video_agent.toml analyze --paper-id "arxiv:2604.18564v2"
```

Gemini 会扮演多个中文角色：

```text
科学贡献审查
工程复现审查
反方审稿
趋势判断
教学解释
主编综合
```

最终报告结构：

```text
一句话结论
为什么今天值得读
方法 5 步
证据核查
复现卡片
反方审稿意见
趋势位置
适合谁读
下一步行动
```

这一步是真正调用 Gemini API。

## 第 9 步：生成单篇中文 dossier

命令：

```powershell
py -m paper_agent.cli --config config.video_agent.toml paper --paper-id "arxiv:2604.18564v2"
```

输出：

```text
runs_video_agent/dossiers/<paper_id>_dossier.md
runs_video_agent/dossiers/<paper_id>_dossier.html
```

dossier 会汇总：

```text
论文身份
产品判断
摘要
解析状态
多角色分析
产物
反馈记忆
建议下一步
```

这一步主要是本地代码汇总。

## 第 10 步：记录你的偏好

命令：

```powershell
py -m paper_agent.cli --config config.video_agent.toml feedback `
  --paper-id "arxiv:2604.18564v2" `
  --signal more-like-this `
  --note "视频世界模型和多智能体结合，后续多推荐"
```

反馈会进入：

```text
runs_video_agent/papers.sqlite
```

后续可以用于训练个性化排序器。

## 目前能实现的完整闭环

当前已经能实现：

```text
中文主题配置
  -> 自动抓论文
  -> 自动排序
  -> 中文阅读队列
  -> 中文日报 + HTML
  -> 顶会优先清单
  -> MinerU 精准解析
  -> Gemini 中文多角色分析
  -> 中文 dossier + HTML
  -> 用户反馈记录
```

## 当前还不是完全自动的部分

这些目前还需要继续产品化：

```text
ACL Anthology / CVF / OpenReview 顶会官方源的专门爬取器
自动识别“顶会已接收”而不只是 arXiv 候选
自动把 PresentAgent / VF-Eval 等外部官方论文加入数据库
自动按会议层级加权排序
自动输出 slides / 播客 / 视频讲解
```

但基础管线已经跑通了。
