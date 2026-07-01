"""
Monthly AI-share series for a cohort via counts/all (cheap: 2 requests/month).
  AI-share = counts(cohort, AI terms, -is:retweet) / counts(cohort, -is:retweet)
Writes data/fraction_monthly.jsonl. Cached + budget-guarded, so safe to re-run.
This is the SAME series the big run uses (big run just reuses the cache).
"""
import sys, json
from pathlib import Path
import xapi
from tweet_pipeline import COHORTS, AI_TERMS, from_group, month_window

DATA = Path(__file__).parent / "data"; DATA.mkdir(exist_ok=True)
OUT = DATA / "fraction_monthly.jsonl"

def months(start_y, start_m, end_y, end_m):
    y, m = start_y, start_m
    while (y, m) <= (end_y, end_m):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)

def run(cohort="pundits13", start=(2020, 1), end=(2026, 6)):
    handles = COHORTS[cohort]
    grp = from_group(handles)
    ai_q = f"{grp} ({AI_TERMS}) -is:retweet"
    tot_q = f"{grp} -is:retweet"
    rows = []
    for y, m in months(*start, *end):
        s, e = month_window(y, m)
        ai, _ = xapi.counts_all(ai_q, s, e, "day")
        tot, _ = xapi.counts_all(tot_q, s, e, "day")
        a = ai["meta"]["total_tweet_count"]; t = tot["meta"]["total_tweet_count"]
        share = a / t * 100 if t else 0.0
        rows.append({"month": f"{y}-{m:02d}", "ai": a, "total": t, "share": share})
        print(f"  {y}-{m:02d}  AI {a:5d} / {t:6d} = {share:5.2f}%   [spent ${xapi.total_spent()}]")
    with open(OUT, "w") as f:
        for r in rows: f.write(json.dumps(r) + "\n")
    print(f"\nwrote {OUT} ({len(rows)} months). total spent ${xapi.total_spent()}")

if __name__ == "__main__":
    run()
