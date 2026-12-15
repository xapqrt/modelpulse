# Prior art (consolidated Dec 12-14, 2026)

Checked Dec 12 (bigbets.md) and Dec 13 13:30 IST work-engine scan; sources read via live search excerpts Dec 13 1:47 PM IST.

- **OpenRouter Rankings + Data API**: strongest free data source; CC BY 4.0, public JSON at /api/v1/datasets/rankings-daily (top 50 public models per day by token usage + an aggregated other row), task-classification views. Usage only, not quality-over-time per model. DeepSeek V4.1 Flash led the weekly token board as of Dec 12.
- **llmrank** (github.com/cholf5/llmrank, MIT): builds on models.dev specs plus independent benchmarks; documents that Artificial Analysis publishes no public API or dataset for its index; notes that llm-stats and ZeroEval 800+ benchmark scores are mostly self-reported.
- **benchlm.ai**: aggregates published benchmarks (221+ models) but benchmarks plus paid pricing only.
- **pricepertoken.com**: benchmark and pricing trends over time, but sources from Artificial Analysis.
- **JonathanChavezTamales/llm-leaderboard**: benchmark scores plus provider prices, deprecated per its own README (demand signal for this niche).
- **Kaggle Open LLM Leaderboard History** (Weyaxi scraper): the longitudinal-snapshot precedent, for the paid and open-LLM world.
- **awesome-tracking-llms** (GitHub) and commercial monitors (Galileo, Arize), plus the documented GPT-4 84 percent to 51 percent silent drop: the space is active but mostly paid platforms or one-off studies.

## The gap modelpulse targets
Every tracker covers the paid world. Nobody scores the free-tier pool itself over time: (a) which free models exist per gateway (census), (b) availability and rate-limit survival (probes), (c) quality drift on a fixed battery. The differentiators: probes are nearly free to run and unpublished anywhere for free tiers; deterministic graders avoid judge-model cost; daily snapshots are cheap on a gateway whose calls bill at cost 0.


## Past-year scan (Dec 15-16, 2026)

Read this run (arXiv API itself was 429-throttled from fo-work, so titles + abstracts came via web search + arxiv.org/abs pages, abstracts fetched live Dec 16 00:44 IST):

- **arXiv 2611.33218, "Demystifying Real-world LLM Service Freeloading"** (2026): measurement of 513 open-source projects tracing 1,588 inference paths across 64 upstream LLM services; 93.0% of the repos were created in 2026, direct HTTP/WebSocket product-protocol reproduction dominates (83.2% of paths), account selection/rotation appears on 19.1% of paths, and 58 of 62 services with published terms explicitly prohibit at least one such practice. Takeaway for modelpulse: it confirms free-tier access is churn-heavy and policy-constrained, which is exactly why availability belongs in the scoreboard; it also draws the line we stay behind - modelpulse calls the official gateway with its own single API key, no rotation, no protocol reproduction, so it sits on the permitted side of every practice that paper catalogs.
- **arXiv 2605.02821, "When Is the Same Model Not the Same Service?"** (Q4 2025 data, AI Ping measurements): argues the operational unit is a time-varying service object (variant, protocol behavior, context capacity, price, latency/throughput, reliability, task feasibility), not the model artifact; demand concentrates (top family 32.0% of relative demand, top five 87.4%, Gini 0.693) and routing on measured service state cut Qwen3-32B cost 37.8% and lifted DeepSeek-V3.2 throughput about 90%. Methodology and reproduction artifacts open-sourced (github.com/haoruilee/llm_api_measurement_study). Same lens as modelpulse, pointed at paid/open-weight hosting: it validates measuring the service layer day over day - modelpulse applies it to the free tier with a fixed quality battery, which that paper does not run.
- **Anthropic postmortem, Sept 2025**: three infrastructure bugs degraded Claude quality between August and September 2025 with no announcement - the canonical silent-degradation incident, and the reason a fixed daily battery beats spot checks.
- **RWS benchmark-drift piece (Jun 18, 2026)**: benchmarks go stale and are task-specific; "silent shifts in performance: a model update changes behavior without a formal announcement."

Landscape trackers re-checked Dec 16 (limits only, no longitudinal quality on free tiers): plugsky.com/free-llm-api (54 providers, 66 model rows, verified 19 Nov 2026, CC BY 4.0), gravity.fast/data/free-llm-api-tiers (daily re-verified, 6 standing free tiers as of 25 Nov 2026), developersdigest.tech/models/free-api (17 providers, 18 Oct 2026), PE Collective (12 Dec 2026: only 3 of 6 major APIs keep an ongoing free developer tier). GitHub Models retired 30 Jul 2026 - a free-tier mortality datapoint for the census.

Gap, restated with the scan in hand: the freeloading paper measures how free inference is consumed, the hosted-API paper measures paid/open-weight service variance, and the trackers measure published limits. None of the sources found in this scan runs a fixed daily quality battery against free-tier gateways with deterministic graders; that stays the modelpulse lane.
