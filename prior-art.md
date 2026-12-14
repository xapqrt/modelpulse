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
