"""
APPROACH B — account-agnostic "top AI tweets".
No fixed cohort. For each sampled DAY, query the whole (verified, English) firehose for
AI tweets with sort_order=relevancy over a 1-DAY window — empirically this surfaces the
genuinely viral tweets (thousands+ likes). Keep the top-by-likes, analyze sentiment/topic/
imminence with the SAME Haiku schema as Approach A, so the two are directly comparable.

Why daily windows: relevancy over a month-long window returns junk (0-74 likes); over a
1-day window it returns that day's most-engaged AI tweets (median ~3k likes).

Run:  zsh -ic 'export x_bearer_token ANTHROPIC_API_KEY X_SPEND_CAP=40; ../../.venv/bin/python topai.py <cmd>'
"""
import sys, json
from pathlib import Path
from datetime import date, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent))  # reuse parent xapi + analyzer
import xapi
from tweet_pipeline import _analyze_one, AI_TERMS

ROOT = Path(__file__).parent
DATA = ROOT / "data"; DATA.mkdir(exist_ok=True)
RAW = DATA / "top_ai_raw.jsonl"
ANALYZED = DATA / "top_ai_analyzed.jsonl"

QUERY = f'({AI_TERMS}) lang:en -is:retweet is:verified'

def _raw_ids():
    s = set()
    if RAW.exists():
        for l in open(RAW):
            try: s.add(json.loads(l)["id"])
            except Exception: pass
    return s

def fetch_day(d, keep=40, fetch=None):
    """Fetch `fetch` relevancy-ranked tweets for day d, keep the `keep` most-liked.
    fetch defaults to keep (pay only for what we keep)."""
    fetch = fetch or keep
    s = f"{d}T00:00:00Z"; e = f"{(date.fromisoformat(d)+timedelta(days=1))}T00:00:00Z"
    data, cached = xapi.search_all(QUERY, s, e, max_results=fetch, sort_order="relevancy")
    ts = data.get("data", [])
    ts.sort(key=lambda t: -t.get("public_metrics", {}).get("like_count", 0))
    ts = ts[:keep]
    seen = _raw_ids(); n_new = 0
    with open(RAW, "a") as f:
        for t in ts:
            if t["id"] in seen: continue
            seen.add(t["id"])
            pm = t.get("public_metrics", {})
            f.write(json.dumps({
                "id": t["id"], "created_at": t.get("created_at"), "text": t["text"],
                "day": d, "month": d[:7], "likes": pm.get("like_count", 0),
                "retweets": pm.get("retweet_count", 0),
            }) + "\n")
            n_new += 1
    med = sorted(t.get("public_metrics", {}).get("like_count", 0) for t in ts)[len(ts)//2] if ts else 0
    print(f"  {d}: fetched {len(data.get('data',[]))}, kept {len(ts)} (median likes {med}), {n_new} new  "
          f"[{'CACHE' if cached else 'LIVE'}]  ${xapi.total_spent()}")
    return ts

def mid_months(sy, sm, ey, em, dom=15):
    y, m = sy, sm
    while (y, m) <= (ey, em):
        yield f"{y}-{m:02d}-{dom:02d}"
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)

def analyze():
    import os, threading, anthropic
    from concurrent.futures import ThreadPoolExecutor, as_completed
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    raw = [json.loads(l) for l in open(RAW)] if RAW.exists() else []
    done = set()
    if ANALYZED.exists():
        for l in open(ANALYZED):
            try: done.add(json.loads(l)["id"])
            except Exception: pass
    todo = [t for t in raw if t["id"] not in done]
    print(f"raw {len(raw)}, analyzed {len(done)}, todo {len(todo)}")
    lock = threading.Lock(); n = [0]
    with open(ANALYZED, "a") as f, ThreadPoolExecutor(max_workers=12) as ex:
        futs = {ex.submit(lambda t: (t, _analyze_one(client, t)), t): t for t in todo}
        for fut in as_completed(futs):
            t, a = fut.result()
            with lock:
                f.write(json.dumps({**t, **{f"a_{k}": v for k, v in a.items()}}) + "\n")
                n[0] += 1
                if n[0] % 200 == 0: print(f"  {n[0]}/{len(todo)}")
    print("analyze done.")

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "fetch":          # fetch <YYYY-MM-DD> [keep]
        fetch_day(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 40)
    elif cmd == "fetchmonths":  # fetchmonths <YYYY-MM> <YYYY-MM> [keep]
        s, e = sys.argv[2], sys.argv[3]; keep = int(sys.argv[4]) if len(sys.argv) > 4 else 40
        for d in mid_months(int(s[:4]), int(s[5:7]), int(e[:4]), int(e[5:7])):
            fetch_day(d, keep)
    elif cmd == "analyze":
        analyze()
