# Cohort v1 (planner pass pending; 3-day persistence rule)

Live Go gateway census Dec 14 11:05 IST: 37 model ids listed, 31 chat models after excluding embeddings (gemini-embedding-2, qwen3-embedding-8b, text-embedding-3-small).

Proposed v1 cohort (~9 models, balanced across families):
deepseek-v4.1-flash, glm-5.4, qwen3.8-max, gpt-6-luna, grok-4.7, minimax-m4, kimi-k3.1-pro, longcat-2.5, mimo-v2.6-flash.

Persistence rule: a model enters the cohort only after 3 consecutive successful probe days; exits after 3 consecutive failed census days. Every cohort version change is recorded in data/cohort_versions.json.


## Cohort v1 table (drafted Dec 14 2:40 PM IST, CPU lane; planner pass still pending)

One availability-probe row per candidate. Evidence on disk cites what this repo or ops logs actually recorded; everything else is pending the first probe day.

| model | family | census id present (Dec 14 11:05) | evidence on disk | probe row |
|---|---|---|---|---|
| deepseek-v4.1-flash | DeepSeek | yes | scored run Dec 12: 6/6 battery v1, $0 (results/deepseek-v4.1-flash.jsonl) | daily battery + census row from day 1 |
| glm-5.4 | Zhipu | yes | census list only | availability probe day 1; battery day 2 if up |
| qwen3.8-max | Alibaba | yes | census list only | availability probe day 1; battery day 2 if up |
| gpt-6-luna | OpenAI | yes | our Go-window monthly quota hit ~Dec 30 in ops run_log (our quota state, not the model availability) | availability probe day 1, batched inside the Go window |
| grok-4.7 | xAI | yes | census list only | availability probe day 1 |
| minimax-m4 | MiniMax | yes | census list only | availability probe day 1 |
| kimi-k3.1-pro | Moonshot | yes | census list only | availability probe day 1 |
| longcat-2.5 | Meituan | yes | census list only | availability probe day 1 |
| mimo-v2.6-flash | Xiaomi | yes | HTTP 403 (Cloudflare) on the free pool during Dec 14 ops runs ~1:20 PM IST | availability probe day 1; expect the 403 to re-test |

Notes:
- Exclusions carried over from the census: embedding models (gemini-embedding-2, qwen3-embedding-8b, text-embedding-3-small) and any non-chat id.
- Family balance is the design goal: 9 families, one model each, so a single vendor regression cannot move the whole scoreboard.
- Persistence rule unchanged: 3 consecutive successful probe days to enter, 3 consecutive failed census days to exit; every cohort version change lands in data/cohort_versions.json.
