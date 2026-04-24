from __future__ import annotations

from ..models import Paper


ROLES = {
    "scientist": """你是顶级 AI 会议的 Area Chair。请严格判断论文的科学贡献、新意、证据强度、缺失的相关工作和实验漏洞。要具体，不要客套。""",
    "engineer": """你是资深 ML 系统工程师。请判断代码可用性、复现难度、算力成本、部署路径、工程陷阱和产品落地风险。""",
    "skeptic": """你是反方审稿人。请主动寻找过度声明、弱 baseline、cherry-picking、数据泄漏、缺失消融和证据不足。""",
    "trend": """你是 AI 研究趋势分析师。请把论文放到最近 30-180 天的研究脉络里，判断它是真趋势信号还是噪声。""",
    "teacher": """你是非常会讲论文的研究导师。请用清晰类比解释核心思想，并指出读懂它需要哪些前置知识。""",
    "editor": """你是 AI 研究日报的主编。请综合所有角色意见，给出有判断力的最终研究情报报告。""",
}


def role_prompt(role: str, paper: Paper, paper_markdown: str, extra_context: str = "") -> str:
    return f"""
{ROLES[role]}

论文元信息：
标题：{paper.title}
作者：{", ".join(paper.authors[:12])}
会议/来源：{paper.venue or paper.source}
URL：{paper.source_url}
PDF：{paper.pdf_url}

论文正文：
{paper_markdown[:60000]}

额外上下文：
{extra_context}

请用中文 Markdown 输出，并严格包含这些部分：
- 判断结论
- 论文证据
- 缺失内容
- 评分信号
- 置信度

规则：
- 明确区分“论文事实”和“你的判断”。
- 不要编造数字；正文没有的数字写“未找到”。
- 只在必要时短引用原文。
- 输出要服务一个 AI 研究者：帮他决定是否精读、是否复现、是否忽略。
- 如果额外上下文里有图表证据包，请必须引用关键图和关键表来支撑判断。
""".strip()


def editor_prompt(paper: Paper, role_notes: str) -> str:
    return f"""
你正在为一位要求很高的 AI 研究者生成最终研究情报报告。请全程使用中文。

论文：
{paper.title}

多角色分析记录：
{role_notes}

请输出中文 Markdown。除论文标题、专有名词、代码名、模型名、数据集名之外，所有解释性文字都必须是中文。结构如下：

# {paper.title}

## 一句话结论
一段非常锋利的总结。

## 为什么今天值得读
解释它为什么及时、重要，或者为什么可以跳过。

## 方法 5 步
用 5 个具体步骤解释方法，不要空泛。

## 证据核查
哪些实验支撑了 claim，哪些证据缺失。

## 关键图表怎么读
挑出最重要的图和表，用中文解释它们说明了什么、支持了哪个 claim、有没有误导或证据不足。

## 复现卡片
代码状态、复现难度、最小复现路径、阻碍。

## 反方审稿意见
最强质疑点。

## 趋势位置
它属于哪个研究簇，后续可能发生什么。

## 适合谁读
研究者、工程师、产品、内容创作者，还是建议跳过。

## 下一步行动
读者可以立刻做什么。
""".strip()
