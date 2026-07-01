"""
Punchy monthly headlines for the side panel. Anchored on the month's MOST-LIKED tweets
(so it captures the specific driver of a spike), written by Sonnet as a short concrete
headline that NAMES the actual product/event/meme (DeepSeek, Grok 3, etc.).
Tweets are PRIVATE INPUT; output names the real-world story but never quotes a tweet or
a handle. Cached per (scope, month, v3). -> site_data/summaries_{cohort,viral}.json
"""
import os, sys, json, hashlib
from pathlib import Path
from collections import defaultdict

sys.path.insert(0, str(Path(__file__).parent.parent))
import anthropic

DATA = Path(__file__).parent / "data"; DATA.mkdir(exist_ok=True)
OUT = DATA                                    # summaries_*.json live alongside the scored data
CACHE = DATA / "summary_cache"; CACHE.mkdir(exist_ok=True)
XDATA = DATA          # cohort tweets (with text) after the fetch+analyze step
BDATA = DATA          # viral tweets (with text) after the fetch+analyze step
MODEL = "claude-sonnet-4-6"

SYSTEM = (
    "You write ONE punchy headline (max 12 words) naming the SPECIFIC AI story that drove a "
    "month's most-popular tweets. Be concrete and specific to THAT month — name the actual "
    "model/product/company/event/meme (e.g. \"DeepSeek's cheap model shocks the AI world\", "
    "\"Grok 3 launches, claims to be smartest AI\", \"backlash over AI-generated Ghibli images\", "
    "\"GPT-5 disappoints\"). Rules: NEVER quote a tweet or use @handles; describe the real-world "
    "story, not the wording of any post. No surrounding quotation marks. Casual lowercase is fine. "
    "Avoid generic phrasing like 'discussion spanned X, Y and Z' — pick the dominant driver.")

client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

def headline(scope, month, top):
    key = hashlib.md5(f"v3|{scope}|{month}|{len(top)}".encode()).hexdigest()
    cp = CACHE / (key + ".txt")
    if cp.exists():
        return cp.read_text()
    texts = "\n".join(f"- ({t['_likes']:,} likes) {t['text'][:220]}" for t in top)
    topics = ", ".join(sorted({t.get("a_topic", "") for t in top}))
    msg = (f"Month {month}. The most-liked AI tweets this month are below (PRIVATE input — "
           f"describe the story, do not quote). Dominant topics: {topics}.\n\n{texts}\n\n"
           f"Headline:")
    r = client.messages.create(model=MODEL, max_tokens=60, system=SYSTEM,
                               messages=[{"role": "user", "content": msg}])
    s = r.content[0].text.strip().strip('"').replace("\n", " ")
    cp.write_text(s)
    return s

def run(scope, rows, likes, min_n=6, topk=10):
    rows = [r for r in rows if r.get("a_is_about_ai")]
    months = defaultdict(list)
    for r in rows:
        r["_likes"] = likes(r)
        months[r.get("month") or r["created_at"][:7]].append(r)
    out = {}
    for m in sorted(months):
        ts = sorted(months[m], key=lambda x: -x["_likes"])
        if len(ts) < min_n:
            continue
        out[m] = {"headline": headline(scope, m, ts[:topk]), "n": len(ts),
                  "top_likes": ts[0]["_likes"]}
        print(f"  {scope} {m} (n={len(ts)}, top {ts[0]['_likes']:,} likes): {out[m]['headline']}")
    (OUT / f"summaries_{scope}.json").write_text(json.dumps(out, indent=1))
    print(f"wrote summaries_{scope}.json ({len(out)} months)\n")

if __name__ == "__main__":
    cohort = [json.loads(l) for l in open(XDATA / "ai_tweets_analyzed.jsonl")
              if json.loads(l).get("cohort") == "pundits13"]
    run("cohort", cohort, likes=lambda r: r.get("metrics", {}).get("like_count", 0))
    # viral monthly summary from weekly top-3: merge expanded v2 (2025 H1) over v1, dedup by id
    seen = {}
    for fn in ["top3_weekly_analyzed.jsonl", "top3_weekly_analyzed_v2.jsonl"]:
        p = BDATA / fn
        if p.exists():
            for l in open(p):
                r = json.loads(l); seen[r["id"]] = r
    run("viral", list(seen.values()), likes=lambda r: r.get("likes", 0))
