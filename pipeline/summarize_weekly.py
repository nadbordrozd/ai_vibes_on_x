"""
Weekly punchy headlines for the 2025+ zoom panel (cohort + viral).
Same anchored-on-most-liked approach as summarize_months, but per ISO week (Monday).
  cohort: cohort AI tweets re-binned by created_at week (>=2025), top-by-likes.
  viral : the weekly top-3 set (already weekly); only if the week had a genuinely viral
          tweet (>=500 likes), else null ("no standout").
-> site_data/summaries_{cohort,viral}_weekly.json keyed by Monday date.
"""
import os, sys, json, hashlib
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent))
import anthropic
from summarize_months import SYSTEM, MODEL  # same punchy prompt + model

DATA = Path(__file__).parent / "data"
OUT = DATA
CACHE = DATA / "summary_cache"
XDATA = DATA
BDATA = DATA
client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

def monday(dstr):
    d = datetime.strptime(dstr[:10], "%Y-%m-%d").date()
    return (d - timedelta(days=d.weekday())).isoformat()

def headline(scope, week, top):
    key = hashlib.md5(f"v3w|{scope}|{week}|{len(top)}".encode()).hexdigest()
    cp = CACHE / (key + ".txt")
    if cp.exists():
        return cp.read_text()
    texts = "\n".join(f"- ({t['_likes']:,} likes) {t['text'][:220]}" for t in top)
    topics = ", ".join(sorted({t.get("a_topic", "") for t in top}))
    msg = (f"Week of {week}. The most-liked AI tweets this week are below (PRIVATE input — "
           f"describe the story, do not quote). Dominant topics: {topics}.\n\n{texts}\n\nHeadline:")
    r = client.messages.create(model=MODEL, max_tokens=60, system=SYSTEM,
                               messages=[{"role": "user", "content": msg}])
    s = r.content[0].text.strip().strip('"').replace("\n", " ")
    cp.write_text(s)
    return s

def run_cohort():
    rows = [json.loads(l) for l in open(XDATA / "ai_tweets_analyzed.jsonl")]
    rows = [r for r in rows if r.get("cohort") == "pundits13" and r.get("a_is_about_ai")
            and r.get("created_at", "")[:10] >= "2025-01-01"]
    wk = defaultdict(list)
    for r in rows:
        r["_likes"] = r.get("metrics", {}).get("like_count", 0)
        wk[monday(r["created_at"])].append(r)
    out = {}
    for w in sorted(wk):
        ts = sorted(wk[w], key=lambda x: -x["_likes"])
        if len(ts) < 5:
            continue
        out[w] = {"headline": headline("cohort", w, ts[:8]), "n": len(ts)}
        print(f"  cohort {w} (n={len(ts)}): {out[w]['headline']}")
    (OUT / "summaries_cohort_weekly.json").write_text(json.dumps(out, indent=1))
    print(f"wrote summaries_cohort_weekly.json ({len(out)} weeks)\n")

def run_viral():
    # merge expanded v2 (2025 H1, before credits ran out) over v1, dedup by id
    seen = {}
    for fn in ["top3_weekly_analyzed.jsonl", "top3_weekly_analyzed_v2.jsonl"]:
        p = BDATA / fn
        if p.exists():
            for l in open(p):
                r = json.loads(l)
                if r.get("a_is_about_ai"): seen[r["id"]] = r
    rows = list(seen.values())
    wk = defaultdict(list)
    for r in rows:
        r["_likes"] = r.get("likes", 0)
        wk[r["week"]].append(r)
    out = {}
    for w in sorted(wk):
        ts = sorted(wk[w], key=lambda x: -x["_likes"])
        if not ts or ts[0]["_likes"] < 500:        # no genuinely-viral tweet that week
            out[w] = {"headline": None, "top_likes": ts[0]["_likes"] if ts else 0}
            continue
        out[w] = {"headline": headline("viral", w, ts), "top_likes": ts[0]["_likes"]}
        print(f"  viral {w} (top {ts[0]['_likes']:,}): {out[w]['headline']}")
    (OUT / "summaries_viral_weekly.json").write_text(json.dumps(out, indent=1))
    print(f"wrote summaries_viral_weekly.json ({sum(1 for v in out.values() if v['headline'])} with headline)\n")

if __name__ == "__main__":
    run_cohort()
    run_viral()
