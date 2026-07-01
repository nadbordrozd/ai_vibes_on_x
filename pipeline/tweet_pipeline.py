"""
Two-stage pipeline for sentiment/topic analysis of AI tweets. The stages are
deliberately separate so an analysis bug NEVER forces a re-download (= re-pay):

  STAGE 1  fetch_month()    EXPENSIVE ($0.005/post), cached by xapi + appended to
                            data/ai_tweets_raw.jsonl, deduped by tweet id.
  STAGE 2  analyze()        CHEAP (Haiku), cached per-tweet-id, reads the raw store
                            and writes data/ai_tweets_analyzed.jsonl.

Stage 2 also acts as a PRECISION FILTER: it sets is_about_ai=false for keyword
false-positives (e.g. "AI" matched inside a @handle), so the sampled analysis can
correct the ~15% noise in the raw counts.

Run via:  zsh -ic 'export x_bearer_token ANTHROPIC_API_KEY; ../.venv/bin/python tweet_pipeline.py <cmd> ...'
"""
import os, sys, json, hashlib
from pathlib import Path

import xapi

ROOT = Path(__file__).parent
DATA = ROOT / "data"; DATA.mkdir(exist_ok=True)
RAW = DATA / "ai_tweets_raw.jsonl"
ANALYZED = DATA / "ai_tweets_analyzed.jsonl"
ACACHE = DATA / "tweet_analysis_cache"; ACACHE.mkdir(exist_ok=True)

AI_TERMS = ('AI OR "artificial intelligence" OR LLM OR "large language model" OR GPT OR ChatGPT OR '
            'OpenAI OR AGI OR chatbot OR Claude OR Anthropic OR Gemini OR Grok OR DeepSeek OR '
            'Llama OR Mistral OR Copilot OR Sora OR Veo OR "Nano Banana" OR Midjourney OR '
            'agentic OR "AI agent" OR "AI agents" OR "autonomous agents" OR '
            'openclaw OR clawd OR clawdbot OR moltbook')

# Final cohort (verified active in the X archive 2022). Mix of mainstream pundits +
# two AI-native econ writers. Some (Krugman, Yglesias, Zeynep, Mounk) quit X recently
# but were active earlier — their historical tweets are exactly the 2020-2024 signal.
COHORTS = {
    "econ3": ["Noahpinion", "mattyglesias", "tylercowen"],  # kept for the earlier probe
    "pundits13": [
        "paulkrugman", "mattyglesias", "DouthatNYT", "LHSummers", "ianbremmer",
        "FareedZakaria", "zeynep", "Yascha_Mounk", "jbarro", "NateSilver538",
        "DKThomp", "tylercowen", "Noahpinion",
    ],
}
DEFAULT_COHORT = "pundits13"

def from_group(handles): return "(" + " OR ".join(f"from:{h}" for h in handles) + ")"
def ai_query(handles):   return f"{from_group(handles)} ({AI_TERMS}) -is:retweet"

def month_window(y, m):
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"{y}-{m:02d}-01T00:00:00Z", f"{ny}-{nm:02d}-01T00:00:00Z"

def _raw_ids():
    ids = set()
    if RAW.exists():
        for l in open(RAW):
            try: ids.add(json.loads(l)["id"])
            except Exception: pass
    return ids

# ── STAGE 1: fetch (expensive, cached) ────────────────────────────────────────

def fetch_month(cohort, y, m, target=100, page_size=100):
    """Fetch up to `target` AI tweets for (cohort, month), paginating in fixed pages of
    `page_size` via next_token. Fixed page size => page 1 is reused across runs that ask
    for different targets, so deeper zooms never re-pay for shallow pages."""
    handles = COHORTS[cohort]
    s, e = month_window(y, m)
    q = ai_query(handles)
    tweets, next_token, any_live = [], None, False
    while len(tweets) < target:
        data, cached = xapi.search_all(q, s, e, max_results=page_size, next_token=next_token)
        any_live = any_live or not cached
        batch = data.get("data", [])
        tweets += batch
        next_token = data.get("meta", {}).get("next_token")
        if not next_token or not batch:
            break  # archive exhausted for this window
    seen = _raw_ids()
    n_new = 0
    with open(RAW, "a") as f:
        for t in tweets:
            if t["id"] in seen: continue
            seen.add(t["id"])
            f.write(json.dumps({
                "id": t["id"], "created_at": t.get("created_at"), "text": t["text"],
                "cohort": cohort, "month": f"{y}-{m:02d}",
                "metrics": t.get("public_metrics", {}),
            }) + "\n")
            n_new += 1
    print(f"  {cohort} {y}-{m:02d}: {len(tweets)} fetched (target {target}), {n_new} new  "
          f"[{'LIVE' if any_live else 'CACHE'}]  spent ${xapi.total_spent()}")
    return len(tweets), n_new

# ── STAGE 2: analyze (cheap, cached, re-runnable) ─────────────────────────────

ANALYSIS_TOOL = {
    "name": "analyze_tweet",
    "description": "Record AI-relevance, sentiment, imminence, and topic of a tweet.",
    "input_schema": {
        "type": "object",
        "properties": {
            "is_about_ai": {"type": "boolean",
                "description": "True only if the tweet is genuinely ABOUT AI/machine intelligence. "
                               "False for keyword false-positives (e.g. 'AI' matched in a @handle, "
                               "unrelated acronyms, or pure noise)."},
            "sentiment": {"type": "integer", "enum": [-1, 0, 1],
                "description": "Author's stance toward AI: 1=positive/optimistic, 0=neutral/analytical, "
                               "-1=negative/alarmed/critical. 0 if not about AI."},
            "imminence": {"type": "integer", "minimum": 0, "maximum": 10,
                "description": "How urgently the tweet treats AI transformation as here-now/huge. "
                               "0=hype/distant/dismissive, 5=serious near-term, 10='holy shit it's "
                               "happening, civilisation-scale'. 0 if not about AI."},
            "topic": {"type": "string",
                "enum": ["capabilities_products", "jobs_economy", "existential_safety",
                         "geopolitics_policy", "everyday_tool", "skepticism_hype",
                         "creativity_media", "research_science", "other"],
                "description": "Primary topic of the AI discussion."},
            "reasoning": {"type": "string", "description": "<=20 words justification."},
        },
        "required": ["is_about_ai", "sentiment", "imminence", "topic", "reasoning"],
    },
}

SYSTEM = ("You classify tweets by elite commentators about AI. Be calibrated. Many tweets are "
          "casual or non-substantive even when they mention AI — score imminence low for those. "
          "Set is_about_ai=false for keyword false-positives.")

def _analyze_one(client, tweet):
    cp = ACACHE / (tweet["id"] + ".json")
    if cp.exists():
        return json.loads(cp.read_text())
    resp = client.messages.create(
        model="claude-haiku-4-5-20251001", max_tokens=300, system=SYSTEM,
        tools=[ANALYSIS_TOOL], tool_choice={"type": "tool", "name": "analyze_tweet"},
        messages=[{"role": "user", "content": f"Tweet:\n{tweet['text'][:500]}"}],
    )
    out = next(b.input for b in resp.content if b.type == "tool_use")
    cp.write_text(json.dumps(out))
    return out

def analyze():
    import anthropic
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    raw = [json.loads(l) for l in open(RAW)] if RAW.exists() else []
    done = set()
    if ANALYZED.exists():
        for l in open(ANALYZED):
            try: done.add(json.loads(l)["id"])
            except Exception: pass
    todo = [t for t in raw if t["id"] not in done]
    print(f"raw tweets: {len(raw)}, already analyzed: {len(done)}, to do: {len(todo)}")
    with open(ANALYZED, "a") as f:
        for t in todo:
            a = _analyze_one(client, t)
            f.write(json.dumps({**t, **{f"a_{k}": v for k, v in a.items()}}) + "\n")
    print(f"done. analyzed {len(todo)} tweets.")

# ── CLI ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "fetch":   # fetch <cohort> <YYYY-MM> [target]
        cohort = sys.argv[2]; y, m = map(int, sys.argv[3].split("-"))
        target = int(sys.argv[4]) if len(sys.argv) > 4 else 100
        fetch_month(cohort, y, m, target)
    elif cmd == "analyze":
        analyze()
    else:
        sys.exit(f"unknown cmd {cmd}")
