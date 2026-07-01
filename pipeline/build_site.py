"""
Build ../data.js (window.VIBE = {...}) for the report, from the text-free scored data
and the LLM headlines in ./data/. No tweet text is read or emitted — aggregates only.
Run: python pipeline/build_site.py
"""
import json
from pathlib import Path
from collections import defaultdict, Counter
from datetime import datetime, timedelta

DATA = Path(__file__).parent / "data"
ROOT = Path(__file__).parent.parent           # repo root -> data.js lives next to index.html

TOPIC_LABEL = {
    "capabilities_products": "Capabilities & products", "jobs_economy": "Jobs & economy",
    "geopolitics_policy": "Geopolitics & policy", "skepticism_hype": "Skepticism & hype",
    "existential_safety": "Existential / safety", "everyday_tool": "Everyday tool use",
    "creativity_media": "Creativity & media", "research_science": "Research & science", "other": "Other",
}

def jl(p): return [json.loads(l) for l in open(p)]
def quarter(m): y, mm = int(m[:4]), int(m[5:7]); return f"{y}Q{(mm-1)//3+1}"
def monday(s):
    d = datetime.strptime(s[:10], "%Y-%m-%d").date(); return (d - timedelta(days=d.weekday())).isoformat()

# volume + cohort scores
fm = [r for r in jl(DATA / "fraction_monthly.jsonl") if r["month"] >= "2021-01"]
fw = [r for r in jl(DATA / "fraction_weekly.jsonl") if r["week"] >= "2021-01"]
co = [r for r in jl(DATA / "scored_cohort.jsonl")
      if r.get("cohort") == "pundits13" and r.get("a_is_about_ai")]
co_by_month = defaultdict(list)
for r in co: co_by_month[r["month"]].append(r)

sumc = json.load(open(DATA / "summaries_cohort.json"))
sumv = json.load(open(DATA / "summaries_viral.json"))
sumcw = json.load(open(DATA / "summaries_cohort_weekly.json"))
sumvw = json.load(open(DATA / "summaries_viral_weekly.json"))

def agg(ts):
    n = len(ts); sc = Counter(t["a_sentiment"] for t in ts); tc = Counter(t["a_topic"] for t in ts)
    return {"sent": {"pos": round(100*sc.get(1,0)/n), "neu": round(100*sc.get(0,0)/n), "neg": round(100*sc.get(-1,0)/n)},
            "topics": [[TOPIC_LABEL[t], round(100*c/n)] for t, c in tc.most_common(4)],
            "imm7": round(100*sum(1 for t in ts if t["a_imminence"] >= 7)/n)}

# per-month panel data
months = {}
for r in fm:
    m = r["month"]; ts = co_by_month.get(m, [])
    rec = {"share": round(r["share"], 3), "ai": r["ai"], "total": r["total"], "n": len(ts)}
    if ts: rec.update(agg(ts))
    if m in sumc: rec["sum_cohort"] = sumc[m]["headline"]
    if m in sumv: rec["sum_viral"] = sumv[m]["headline"]
    months[m] = rec

# 2025+ weekly zoom
co_by_week = defaultdict(list)
for r in co:
    if r.get("created_at", "")[:10] >= "2025-01-01": co_by_week[monday(r["created_at"])].append(r)
weeks, zoom_w, zoom_s = {}, [], []
for r in fw:
    w = r["week"]
    if w < "2025-01-06": continue
    ts = co_by_week.get(w, [])
    rec = {"share": round(r["share"], 3), "n": len(ts)}
    if len(ts) >= 5: rec.update(agg(ts))
    if w in sumcw: rec["sum_cohort"] = sumcw[w]["headline"]
    if w in sumvw and sumvw[w]["headline"]: rec["sum_viral"] = sumvw[w]["headline"]
    weeks[w] = rec; zoom_w.append(w); zoom_s.append(round(r["share"], 3))

# imminence: pundits vs gen-pop (% scoring >=7), quarters with n>=30
gpv = {}
for fn in ["scored_viral.jsonl", "scored_viral_weekly.jsonl", "scored_viral_weekly_v2.jsonl"]:
    p = DATA / fn
    if p.exists():
        for r in jl(p):
            if r.get("a_is_about_ai") and r.get("likes", 0) >= 100: gpv[r["id"]] = r
def qbins(rows, mkey):
    d = defaultdict(list)
    for r in rows: d[quarter(mkey(r))].append(r["a_imminence"])
    return d
cod = qbins([r for r in co if r["month"] >= "2022-10"], lambda r: r["month"])
gpd = qbins(list(gpv.values()), lambda r: r.get("month") or r["created_at"][:7])
imm_qs = sorted(set(cod) | set(gpd))
def p7(d, q):
    v = d.get(q); return round(100*sum(1 for x in v if x >= 7)/len(v)) if v and len(v) >= 30 else None
imminence = {"quarters": imm_qs, "pundits": [p7(cod, q) for q in imm_qs], "genpop": [p7(gpd, q) for q in imm_qs]}

gv = jl(DATA / "global_ai_volume.jsonl")
DATA_OUT = {
    "volume_weekly": [{"week": r["week"], "share": round(r["share"], 3), "month": r["week"][:7]} for r in fw],
    "months": months, "weeks": weeks, "zoom": {"weeks": zoom_w, "share": zoom_s},
    "imminence": imminence,
    "global_volume": [{"month": r["month"], "ai": r["ai"]} for r in gv],
    "milestones": [["ChatGPT", "2022-11-30"], ["GPT-4", "2023-03-14"], ["Altman fired/rehired", "2023-11-17"],
                   ["DeepSeek R1", "2025-01-27"], ["Ghibli wave", "2025-03-24"],
                   ["GPT-5", "2025-08-07"], ["OpenClaw / Moltbook", "2026-02-09"]],
}
(ROOT / "data.js").write_text("window.VIBE = " + json.dumps(DATA_OUT) + ";")
print(f"wrote {ROOT/'data.js'}  ({len(months)} months, {len(fw)} weeks, {len(gv)} global months)")
