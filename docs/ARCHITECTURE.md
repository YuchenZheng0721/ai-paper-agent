# AI Paper Agent 架构说明

## 目标

这个项目的目标不是把论文“压缩成摘要”，而是做一个能产生研究判断的 agent。它应该每天帮用户回答：

- 哪些论文不用读？
- 哪些论文今天必须读？
- 哪篇值得复现？
- 哪篇只是热闹？
- 哪个方向正在形成趋势？
- 这篇论文能不能变成组会、博客、产品实验或新研究 idea？

## 核心流程

```text
fetch
  从 arXiv / OpenReview / Semantic Scholar 拉取论文

rank
  用用户 profile + 启发式信号做第一轮排序

parse
  下载 PDF，优先用 MinerU 精准 API 解析成 Markdown / 图片 / JSON

analyze
  多角色 LLM 分析：scientist / engineer / skeptic / trend / teacher / editor

brief
  生成每日研究简报
```

## 为什么保留 MinerU 精准解析

AI 论文的 PDF 很难直接读干净，尤其是多栏排版、复杂表格、公式、图注、算法框。MinerU 精准解析承担的是“视觉到结构”的转换，把 PDF 变成更可靠的 Markdown 和结构化资源。

它在本系统里的位置：

```text
PDF 原文 -> MinerU 精准解析 -> Paper Markdown + figures -> LLM 多角色阅读
```

## 多角色分析

每篇论文会被多个角色从不同角度看：

- `scientist`：新意、科学贡献、实验是否支撑结论。
- `engineer`：代码、复现成本、部署路线和工程风险。
- `skeptic`：过度 claim、弱 baseline、缺消融、数据泄漏风险。
- `trend`：它属于哪个近期趋势，是真信号还是噪声。
- `teacher`：用清晰类比和前置知识降低理解门槛。
- `editor`：把所有角色结果合成最终报告。

## 别人不容易想到的能力

### 反方审稿人作为必选项

每篇论文都必须被质疑。很多论文工具默认在帮论文说好话，但研究者真正需要的是“哪里不可信”。

### 代码落地指数

论文摘要不够，工程师还需要知道：

- 有没有代码？
- 能不能跑？
- 训练成本多高？
- 最小 demo 路径是什么？
- 接入产品会卡在哪里？

### 论文值班编辑

日报不该是论文列表，而应该像编辑部产物：

```text
3 papers you should read
2 papers that look overhyped
1 repo worth cloning
1 trend worth tracking
1 idea worth trying
```

### 个性化研究品味

后续可以把用户反馈写进 `feedback` 表：

- more like this
- too theoretical
- too incremental
- code-first only
- ignore survey

之后排序会越来越像“懂你口味的研究同伴”。

## 示例

假设今天发现一篇论文：

```text
Title: Memory-Augmented Web Agents for Long-Horizon Tasks
```

系统会先给出启发式分数：

```text
Novelty: 83
Evidence: 72
Reproducibility: 55
Engineering Value: 78
Trend Relevance: 91
Risk: 34
Final: Must Read
```

深度报告会回答：

```text
TL;DR:
这篇论文把 web agent 的长期任务失败归因于可验证记忆轨迹不足，并提出一种把任务状态、工具调用和网页证据绑定的记忆机制。

Why Read Today:
如果你关注 agent、browser use、long-horizon task，它值得读；如果你只关心模型预训练，可以跳过。

Skeptical Review:
主要问题是 baseline 可能不够强，且真实网页环境的稳定性没有充分讨论。

Reproduction Card:
如果代码公开，建议先复现 5 个短任务，再扩展到长任务；最大风险是网页环境漂移和工具调用失败。
```

## 下一步增强

- GitHub repo 自动克隆与代码结构阅读。
- OpenReview 分数、review 和 rebuttal 解析。
- 引用图谱和近期相似论文聚类。
- 每周趋势雷达。
- 组会 slides、公众号长文、播客脚本、漫画版解读。
