# The AI vibe shift, measured

An interactive report tracking how discourse about AI changed on X / Twitter, 2021–2026.

**Live report:** `index.html` (served at the site root — see *Hosting* below).

## What it measures
Take **13 prominent commentators**, and for every month measure **what share of their
tweets mention AI** using X's full-archive tweet *counts* (cheap: billed per request, not
per tweet). Then sample the matching tweets and have an LLM score each for **imminence**
(0 = hype/distant → 10 = "civilisation-scale, happening now") and label the month's
**headline story**. A second, account-agnostic view samples the most *viral* AI tweets
across all of X ("gen pop") for comparison.

The report has four charts: (1) weekly AI-share of the commentators' tweets, with a
hover panel of monthly headlines and milestone markers; (2) a 2025–2026 weekly zoom;
(3) the whole-platform AI volume; (4) imminence over time — pundits vs. gen-pop.

## Repository layout
```
index.html, app.js, data.js   the report (static; Plotly.js from CDN)
pipeline/                      the data pipeline
  xapi.py                      cache-first X API client (keys from env; per-request cost ledger)
  tweet_pipeline.py            cohort definition + AI keyword query + tweet fetch/analyze
  counts_series.py             monthly AI-share volume  -> data/fraction_monthly.jsonl
  weekly_series.py             weekly volume (re-aggregates cached daily counts)
  topai.py, weekly_top3.py     viral / gen-pop tweet sampling
  analyze_parallel.py          LLM scoring (imminence / sentiment / topic)
  summarize_months.py          punchy monthly + weekly headlines (LLM)
  summarize_weekly.py
  build_site.py                assembles ../data.js from data/
  data/                        committed, text-free: volume series, LLM scores (no tweet text),
                               summaries. (Raw tweets are never committed — see below.)
```

## Rebuild the report
```
python pipeline/build_site.py      # regenerates data.js from pipeline/data/  (no API keys needed)
```

## Reproduce from scratch (needs API access)
Keys are read from **environment variables** — nothing is hardcoded:
`x_bearer_token` (X API) and `ANTHROPIC_API_KEY` (LLM). Then, roughly:
```
python pipeline/counts_series.py     # volume (X counts)
python pipeline/weekly_series.py
python pipeline/tweet_pipeline.py fetch pundits13 <YYYY-MM>   # + topai.py / weekly_top3.py for gen-pop
python pipeline/analyze_parallel.py  # LLM scoring
python pipeline/summarize_months.py  # + summarize_weekly.py
python pipeline/build_site.py
```
`X_SPEND_CAP` (env, USD) hard-caps X API spend as a safety guard.

## Note on tweet content
Per X's terms, **no tweet text, handles, or IDs are published**. The committed data holds
only aggregates, per-tweet *scores* (with text stripped), and LLM-written theme summaries.

## Hosting (GitHub Pages)
`index.html` is at the repo root, so enable Pages with **Deploy from branch → root** and
the report renders at the site's main URL.

## The 13 commentators
Paul Krugman, Matt Yglesias, Ross Douthat, Larry Summers, Ian Bremmer, Fareed Zakaria,
Zeynep Tufekci, Yascha Mounk, Josh Barro, Nate Silver, Derek Thompson, Tyler Cowen, Noah Smith.
