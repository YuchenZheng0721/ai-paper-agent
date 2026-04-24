# AI Paper Brief - Example

## Editorial Read

Today's lead candidate is **Memory-Augmented Web Agents for Long-Horizon Tasks**. It is not only about improving benchmark numbers; it touches a real bottleneck in agent systems: durable state, verifiable traces, and failure recovery.

## Must Read

### 1. Memory-Augmented Web Agents for Long-Horizon Tasks

- Score: `88.4 / Must Read`
- Source: `arxiv`
- PDF: `https://arxiv.org/pdf/xxxx.xxxxx`
- Why: topic match: agents, tool use, long context; evidence signals: benchmark, ablation; engineering signals: implementation, github
- Abstract: This paper studies long-horizon web navigation agents...

## Worth Skimming

### 1. Efficient Test-Time Reasoning via Adaptive Scratchpads

- Score: `71.2 / Worth Skimming`
- Why: useful for reasoning systems, but engineering cost is unclear.

## Papers That Look Overhyped

### Benchmark-only Agent Evaluation

- Reason: many tasks, little method, weak evidence of generalization.

## One Repo Worth Cloning

`github.com/example/web-agent-memory`

Reason: clean demo path and reproducible environment.

## One Idea Worth Trying

Add evidence-bound memory entries to your own agent logs: each memory should point to a webpage state, action, observation, and failure recovery note.
