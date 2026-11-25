# What Octen contributes to the agent

The common framework tool calls Octen Web Search. It sends one model-selected query and returns up to four URLs, titles, bounded highlights, and available publication or crawl metadata. Retries, request limits, and model-facing text limits sit in the shared tool. The framework decides how to run the tool calls the model requests.

## API and SDK

| Capability | What to use it for | Evidence in this project |
|---|---|---|
| `POST /search` | Ranked Web Search with optional domain, language, and time filters, highlights, and full content | Live highlights, allowlisted domains, full content, and dynamic result mode. [Web Search reference](https://docs.octen.ai/api-reference/search) |
| `POST /broad-search` | Decompose one request into multiple provider-generated queries and retrieve grouped results concurrently | Live. `data.queries`, `data.search_results`, and `meta.usage.num_search_queries` expose provider work. [Broad Search reference](https://docs.octen.ai/api-reference/broad-search) |
| `POST /search-premier` | Deeper retrieval and reranking on the provider side | Six HTTP 403 responses requested a payment method. [Premier reference](https://docs.octen.ai/api-reference/search-premier.md) |
| `POST /extract` | Take known URLs and return cleaned page content or optional query-focused highlights | Four HTTP 403 responses requested a payment method for standard and advanced modes. [Extract reference](https://docs.octen.ai/api-reference/extract) |
| `POST /pulse-search` | Generate candidate URLs quickly. Standard mode can attach evidence fields | Live lite and standard tests. Some returned URLs lacked a scheme. [Pulse Search reference](https://docs.octen.ai/api-reference/pulse-search.md) |
| Answer, Search Agent, Deep Research | Provider-side synthesis or research orchestration | Reviewed as separate integration choices. The model comparison keeps synthesis inside each tested framework. [Answer](https://docs.octen.ai/capabilities/answer.md) · [Search Agent](https://docs.octen.ai/capabilities/search-agent.md) · [Deep Research](https://docs.octen.ai/capabilities/deep-research.md) |

REST calls use the `x-api-key` header at `https://api.octen.ai`. Web Search returns ranked items under `data.results` and publishes usage in `meta.usage`. The benchmark keeps the original response for inspection and passes a smaller, bounded payload to the model. Its retry policy covers retryable HTTP and network failures while returning terminal errors promptly. [Quickstart](https://docs.octen.ai/overview/quickstart) · [Error codes](https://docs.octen.ai/resources/error-codes)

The official `octen` SDK 0.13.1 Web Search call returned four rows. Its response has a `.results` property and a `data.results` field in the serialized envelope. The first smoke test completed the HTTP call, then failed when the harness tried to read `results` at the top level of the serialized object. The isolated rerun passed after the parser used the envelope. [Python SDK docs](https://docs.octen.ai/integrations/python-sdk) · [SDK rerun](../evidence/provider-live-sdk/summary.json)

## Matched live calls

Three fixed queries covered Linear, ClickUp, and a combined comparison. Each row below represents six successful calls. Client time includes transport and response handling. Octen time is the `meta.latency` the API reported. Official rows are those on the target vendor domains or their subdomains. Duplicates across queries, repeat runs, and Broad groups count as rows.

| Mode | Client median | Octen median | Official rows / total |
|---|---:|---:|---:|
| Web Search | 371 ms | 48.5 ms | 14 / 24 |
| Domain-filtered Web Search | 415 ms | 98.5 ms | 24 / 24 |
| Web Search with full content | 421 ms | 106 ms | 14 / 24 |
| Broad Search | 1,631 ms | 1,308 ms | 26 / 54 |

The filters removed third-party domains in this sample. Some results still came from localized pricing pages and general help or promotional pages. Domain filtering and claim-level relevance are separate criteria. Full content returned 44,372 characters over the six calls and kept the same URLs as ordinary search in the matching cases. The configured per-result cap still limits how much of a page the model could read. [Provider summary](../evidence/provider-live/summary.json)

Each Broad call reported three internal search queries. The same mixed query returned ten rows per repeat with angles focused on each vendor. Broad supplied more total candidates across the three tasks and added latency. Its flattening order follows sub-query groups, so a first-four cutoff would favor the leading group. The agent benchmark keeps ordinary Web Search as its tool configuration for all frameworks. [Raw Broad responses](../evidence/provider-live/trace.jsonl)

Dynamic Web Search returned four rows on each of four additional calls. Pulse Lite returned titles and 16 scheme-less candidate URLs. Ten candidates had vendor domains after parsing their hostnames. Pulse Standard returned highlights and also had four scheme-less URLs out of 16 rows. Pulse Lite and Standard reported median provider latencies of 2.5 ms and 10 ms, versus observed client medians of 392 ms and 444 ms. Treat a candidate URL from either mode as something to validate before using it in the citation contract. [Additional live traces](../evidence/provider-live-additional/trace.jsonl)

## How query choice affected evidence

- The targeted ClickUp query returned the official pricing card and third-party results quoting $12 per user per month. The card showed a $17 annual-billing promotional rate and a crossed-out $25 regular price. The combined query still returned the official page, but its highlight led with Enterprise. A URL allowlist alone cannot make the relevant plan visible in a limited highlight. [Pricing page](https://clickup.com/pricing) · [Matched data](../evidence/provider-live/trace.jsonl)
- A new follow-up query about monthly Workspace Automation Actions asked for the limit without supplying a number. Web Search, Web Search with full content, and Broad Search all ranked the dedicated ClickUp help page first in both repeats. Its Business row distinguished 10,000 monthly Actions from unlimited active Automations. The control demonstrates why a narrower query can improve the evidence for a single field. [ClickUp Help](https://help.clickup.com/hc/en-us/articles/23477062949911-Automations-feature-availability-and-limits) · [Follow-up results](../evidence/provider-live-followup/summary.json)
- Linear's original query surfaced the Business rate on the official pricing page and plan features on a parameterized version of the same page. Counting those as two URLs overstates evidence independence. Prefer the canonical page where its retrieved text covers the claim. [Linear pricing](https://linear.app/pricing) · [Search trace](../evidence/provider-live/trace.jsonl)

Provider-only responses establish what evidence was available under each query. The separate live framework study used ordinary Web Search and records what models did with that evidence. This provider study compares Octen modes using one task family. [Live framework results](LIVE_RESULTS.md)

## Spend accounting

The recorded provider sessions reserved $0.3826. The initial Octen probe and the live Web/Broad integration check add $0.025 at the same conservative rates, bringing total estimated reservations to $0.4076. Reservations cover failed premium requests, assumed possible full-content charges, and list-price search rates. Account billing and promotions may make the actual charge lower. OpenAI rejected the model gate before generation. [Octen pricing](https://docs.octen.ai/overview/pricing) · [OpenAI model gate](../evidence/live-agent-gate/trace.jsonl)

## Live retrieval recheck

The authentication follow-up repeated the provider-only suite once with the same three queries and the private Octen credential. It returned 13 successful cases out of 18, including the SDK call. Premier failed in all three cases and both Extract modes failed with HTTP 403. The responses gave a payment-method requirement. This recheck reserved $0.1265, taking combined project reservations at that stage to $0.5341. [New summary](../evidence/provider-live-auth-followup/summary.json) · [Raw recheck](../evidence/provider-live-auth-followup/trace.jsonl) · [Project spend](../evidence/project-spend.json)
