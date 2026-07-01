"""
Weekly AI-share series. FREE: the monthly run already queried counts/all with
granularity=day, so the daily buckets are cached. We just re-call those same
(query, month-window) requests (cache hits) to pull the daily buckets, then
re-bin days into ISO weeks (Monday-starting). Writes data/fraction_weekly.jsonl
and charts/01b_ai_share_weekly.png.
"""
import json
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timedelta

import xapi
from tweet_pipeline import COHORTS, AI_TERMS, from_group, month_window

ROOT = Path(__file__).parent
DATA = ROOT / "data"
OUT = ROOT / "charts"; OUT.mkdir(exist_ok=True)
COHORT = "pundits13"

def months(sy, sm, ey, em):
    y, m = sy, sm
    while (y, m) <= (ey, em):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)

def daily_buckets(query, y, m):
    s, e = month_window(y, m)
    data, cached = xapi.counts_all(query, s, e, "day")
    if not cached:
        print(f"   (LIVE {y}-{m:02d} — was not cached)")
    return data.get("data", [])

def main(start=(2020, 1), end=(2026, 6)):
    handles = COHORTS[COHORT]; grp = from_group(handles)
    ai_q = f"{grp} ({AI_TERMS}) -is:retweet"
    tot_q = f"{grp} -is:retweet"

    day_ai, day_tot = defaultdict(int), defaultdict(int)
    for y, m in months(*start, *end):
        for b in daily_buckets(ai_q, y, m):
            day_ai[b["start"][:10]] += b["tweet_count"]
        for b in daily_buckets(tot_q, y, m):
            day_tot[b["start"][:10]] += b["tweet_count"]

    # bin days into Monday-starting weeks
    wk_ai, wk_tot = defaultdict(int), defaultdict(int)
    for d, c in day_ai.items():
        dt = datetime.strptime(d, "%Y-%m-%d"); mon = dt - timedelta(days=dt.weekday())
        wk_ai[mon.strftime("%Y-%m-%d")] += c
    for d, c in day_tot.items():
        dt = datetime.strptime(d, "%Y-%m-%d"); mon = dt - timedelta(days=dt.weekday())
        wk_tot[mon.strftime("%Y-%m-%d")] += c

    weeks = sorted(wk_tot)
    rows = [{"week": w, "ai": wk_ai[w], "total": wk_tot[w],
             "share": (wk_ai[w] / wk_tot[w] * 100 if wk_tot[w] else 0.0)} for w in weeks]
    with open(DATA / "fraction_weekly.jsonl", "w") as f:
        for r in rows: f.write(json.dumps(r) + "\n")
    print(f"{len(rows)} weeks. spent ${xapi.total_spent()} (should be unchanged if all cached)")

    # chart
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt, matplotlib.ticker as mticker, matplotlib.dates as mdates
    xs = [datetime.strptime(r["week"], "%Y-%m-%d") for r in rows]
    ys = [r["share"] for r in rows]
    fig, ax = plt.subplots(figsize=(15, 5))
    ax.fill_between(xs, 0, ys, alpha=0.15, color="#1565C0")
    ax.plot(xs, ys, color="#1565C0", lw=1.1)
    for lab, d in [("ChatGPT", "2022-11-30"), ("GPT-4", "2023-03-14"),
                   ("Feb-2026\nsurge", "2026-02-01")]:
        dt = datetime.strptime(d, "%Y-%m-%d")
        ax.axvline(dt, color="gray", ls=":", lw=0.9, alpha=0.7)
        ax.text(dt, max(ys) * 0.93, lab, fontsize=8, ha="right", color="gray")
    ax.set_title("Share of 13 top commentators' tweets that mention AI (WEEKLY)\n"
                 "original tweets only, full-archive X counts", fontsize=13, fontweight="bold")
    ax.set_ylabel("% of tweets about AI"); ax.set_ylim(bottom=0)
    ax.yaxis.set_major_formatter(mticker.PercentFormatter())
    ax.xaxis.set_major_locator(mdates.YearLocator()); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    fig.savefig(OUT / "01b_ai_share_weekly.png", dpi=150, bbox_inches="tight"); plt.close(fig)
    print("saved charts/01b_ai_share_weekly.png")

if __name__ == "__main__":
    main()
