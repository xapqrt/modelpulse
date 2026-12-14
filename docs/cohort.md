# Cohort v1 (planner pass pending; 3-day persistence rule)

Live Go gateway census Dec 14 11:05 IST: 37 model ids listed, 31 chat models after excluding embeddings (gemini-embedding-2, qwen3-embedding-8b, text-embedding-3-small).

Proposed v1 cohort (~9 models, balanced across families):
deepseek-v4.1-flash, glm-5.4, qwen3.8-max, gpt-6-luna, grok-4.7, minimax-m4, kimi-k3.1-pro, longcat-2.5, mimo-v2.6-flash.

Persistence rule: a model enters the cohort only after 3 consecutive successful probe days; exits after 3 consecutive failed census days. Every cohort version change is recorded in data/cohort_versions.json.
