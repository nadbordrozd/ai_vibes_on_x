"""
Top-3 most-liked AI tweets per WEEK (2025-2026), analyzed.
Per week: one relevancy query over the 7-day window (works for 2025-26; fails for older
years where relevancy degrades), fetch 25 candidates, keep the top 3 by like_count.
Stores to data/top3_weekly_{raw,analyzed}.jsonl. Reuses the shared analysis cache.
"""
import sys, json
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import xapi
from tweet_pipeline import _analyze_one, AI_TERMS

ROOT = Path(__file__).parent; DATA = ROOT / "data"
# v2 = expanded keyword list (fresh files so old-query results aren't reused)
RAW = DATA / "top3_weekly_raw_v2.jsonl"; ANALYZED = DATA / "top3_weekly_analyzed_v2.jsonl"
AI = f'({AI_TERMS}) lang:en -is:retweet is:verified'

def weeks(start_monday, end):
    d = date.fromisoformat(start_monday)
    while d <= date.fromisoformat(end):
        yield d
        d += timedelta(days=7)

def fetch():
    have = set()
    if RAW.exists():
        for l in open(RAW):
            try: have.add(json.loads(l)["week"])
            except Exception: pass
    f = open(RAW, "a")
    for mon in weeks("2025-01-06", "2026-06-22"):
        wk = mon.isoformat()
        if wk in have:
            continue
        s = f"{mon}T00:00:00Z"; e = f"{mon+timedelta(days=7)}T00:00:00Z"
        d, _ = xapi.search_all(AI, s, e, max_results=18, sort_order="relevancy")
        ts = sorted(d.get("data", []), key=lambda t: -t.get("public_metrics", {}).get("like_count", 0))[:3]
        for rank, t in enumerate(ts, 1):
            pm = t.get("public_metrics", {})
            f.write(json.dumps({"id": t["id"], "week": wk, "rank": rank,
                                "created_at": t.get("created_at"), "text": t["text"],
                                "likes": pm.get("like_count", 0), "retweets": pm.get("retweet_count", 0)}) + "\n")
        print(f"  {wk}: top3 likes {[t.get('public_metrics',{}).get('like_count',0) for t in ts]}  ${xapi.total_spent()}")
    f.close()

def analyze():
    import os, anthropic
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    raw = [json.loads(l) for l in open(RAW)]
    done = set()
    if ANALYZED.exists():
        for l in open(ANALYZED):
            try: done.add(json.loads(l)["id"])
            except Exception: pass
    todo = [t for t in raw if t["id"] not in done]
    print(f"raw {len(raw)}, todo {len(todo)}")
    with open(ANALYZED, "a") as fo:
        for t in todo:
            a = _analyze_one(client, t)
            fo.write(json.dumps({**t, **{f"a_{k}": v for k, v in a.items()}}) + "\n")
    print("analyze done.")

if __name__ == "__main__":
    {"fetch": fetch, "analyze": analyze}[sys.argv[1]]()
