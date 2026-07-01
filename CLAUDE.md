# Project

Measure and visualize how discourse about AI changed on X / Twitter over time — the
volume of AI talk and its "vibe" (dismissive vs. "holy shit, this is happening"). The
output is a static interactive report (`index.html` + `app.js` + `data.js`), built from a
Python pipeline in `pipeline/`. See `README.md` for the method and repo layout.

# Method (in one line)
For 13 prominent commentators, measure the monthly share of their tweets mentioning AI via
X full-archive **counts**; sample the matching tweets and score them with an LLM for
**imminence** and monthly **headlines**; add an account-agnostic "gen pop" view from the
most viral AI tweets. All keyword/query details live in `pipeline/tweet_pipeline.py`.

# Credentials (environment variables — never hardcode)
- `x_bearer_token` — X API
- `ANTHROPIC_API_KEY` — LLM scoring/headlines
- `X_SPEND_CAP` (optional, USD) — hard cap on X API spend, enforced in `pipeline/xapi.py`

X API docs: https://docs.x.com/llms.txt

# Ground rules
- Be careful with X API spend. Every request is cached to disk (`pipeline/cache/`) so it's
  never paid for twice, and each billed request is logged to `pipeline/cost_ledger.jsonl`.
- No large batches without explicit approval — explore at small scale first.
- Per X's terms, never publish tweet text/handles/IDs; the committed data and the report
  contain only aggregates, text-free scores, and LLM-written theme summaries.
