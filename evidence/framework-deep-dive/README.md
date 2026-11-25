# Framework deep-dive evidence

The four benchmark folders each have 16 independently executed live agent runs. Every case has `trace.jsonl`, `summary.json`, final output when available, and package versions. A separate `raised-exception-langchain-retry` folder records the repeat needed after the initially observed upstream gateway 502. The failed initial record is preserved.

- [Tool execution CSV](tool-execution.csv) and [paired timing audit](tool-execution.json) use benchmark traces for first-batch correlation, scheduling, outcomes, token usage and recovery.
- [LangGraph resume](langgraph-resume) includes the two checkpoint events and the final output. The runnable example creates its own SQLite checkpoint.
- [Agents SDK manager](agents-manager) contains the original two delegations, two specialist conversations and the final report.
- [Evidence replay](evidence-replay) contains live OpenAI reactions to the first or complete actual Octen evidence from four earlier traces. [Value-only audit](replay-value-audit.json) preserves strict schema failures and compares normalized raw values separately.
- [Spend](spend.json) sums the conservative reservations. The previous study remains in the [combined ledger](../project-spend.json).

[Live scheduling analysis](../../docs/DEEP_DIVE.md) · [Search strategy](../../docs/SEARCH_STRATEGY.md) · [Framework architecture](../../docs/ARCHITECTURE.md)
