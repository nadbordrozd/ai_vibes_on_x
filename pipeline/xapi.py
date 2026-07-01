"""
Minimal, cache-first X API v2 client for the vibe_tracker exploration.

Design rules (from CLAUDE.md): cache every request to disk so we NEVER pay twice,
and log every *billed* request to a cost ledger so spend is always visible.

Credentials: read from env vars x_bearer_token / x_consumer_key / x_secret_key.
These are only set as (non-exported) shell vars in ~/.zshrc, so run scripts via:

    zsh -ic 'export x_bearer_token x_consumer_key x_secret_key; .venv/bin/python ...'

Endpoints + prices (see x_api_docs/PRICING.md):
    counts/recent  $0.005/request    counts/all  $0.010/request
    search/recent / search/all       $0.005 PER POST returned (expensive!)
"""

import os
import sys
import json
import time
import hashlib
from pathlib import Path
from urllib.parse import urlencode

import requests
from datetime import date

def _clamp_end(e):
    """Clamp a future end_time (e.g. current partial month) to today 00:00Z so the API
    accepts it; today-midnight is in the past and stable within a day (cache-friendly)."""
    if not e:
        return e
    return min(e, date.today().isoformat() + "T00:00:00Z")

ROOT = Path(__file__).parent
CACHE_DIR = ROOT / "cache"
LEDGER = ROOT / "cost_ledger.jsonl"
CACHE_DIR.mkdir(exist_ok=True)

BASE = "https://api.x.com/2"
BEARER = os.environ.get("x_bearer_token", "")

# hard safety ceiling — refuse any billed request that would push total spend past this.
# override with env X_SPEND_CAP. Protects the budget against runaway loops/bugs.
SPEND_CAP = float(os.environ.get("X_SPEND_CAP", "10.0"))

# price per request ($) for endpoints billed per-request; search is per-post (handled separately)
REQUEST_PRICE = {
    "tweets/counts/recent": 0.005,
    "tweets/counts/all": 0.010,
}


def _http_get(url, params, max_retries=8):
    """GET with 429 backoff (honors x-rate-limit-reset) and a polite inter-call pause."""
    for attempt in range(max_retries):
        resp = requests.get(url, params=params,
                            headers={"Authorization": f"Bearer {BEARER}"}, timeout=30)
        if resp.status_code == 429:
            reset = resp.headers.get("x-rate-limit-reset")
            wait = (int(reset) - int(time.time()) + 2) if reset else 16
            wait = max(2, min(wait, 60))
            print(f"      429 rate-limited; sleeping {wait}s (attempt {attempt+1})")
            time.sleep(wait)
            continue
        return resp
    return resp  # give up; caller will raise on non-200


def _cache_key(path, params):
    blob = path + "?" + urlencode(sorted(params.items()))
    return hashlib.md5(blob.encode()).hexdigest()


def _log_cost(path, params, price, note):
    rec = {"ts": int(time.time()), "path": path, "price": price,
           "note": note, "params": params}
    with open(LEDGER, "a") as f:
        f.write(json.dumps(rec) + "\n")


def total_spent():
    if not LEDGER.exists():
        return 0.0
    return round(sum(json.loads(l)["price"] for l in open(LEDGER)), 4)


def get(path, params, billed_price=None, force=False):
    """
    GET {BASE}/{path}?{params}, cache the JSON response, log cost on a real (billed) call.
    Returns (data, from_cache: bool). Raises on HTTP error (after caching nothing).
    """
    if not BEARER:
        sys.exit("ERROR: x_bearer_token not in env. Run via: zsh -ic 'export x_bearer_token ...; python ...'")

    key = _cache_key(path, params)
    cpath = CACHE_DIR / (key + ".json")
    if cpath.exists() and not force:
        return json.loads(cpath.read_text()), True

    # budget guard: estimate this call's max cost and refuse if it would breach the cap
    est = billed_price if billed_price is not None else REQUEST_PRICE.get(path, 0.0)
    if path == "tweets/search/all":
        est = 0.005 * int(params.get("max_results", 10))  # worst case (full page)
    if total_spent() + est > SPEND_CAP + 1e-9:
        raise RuntimeError(f"SPEND CAP ${SPEND_CAP} would be exceeded "
                           f"(spent ${total_spent()}, this call ~${est}). Aborting.")

    url = f"{BASE}/{path}"
    resp = _http_get(url, params)
    time.sleep(0.4)  # polite throttle

    # log cost regardless of success only if the server actually processed (2xx). Errors aren't billed.
    if resp.status_code == 200:
        price = billed_price if billed_price is not None else REQUEST_PRICE.get(path, 0.0)
        _log_cost(path, params, price, "ok")
        data = resp.json()
        cpath.write_text(json.dumps(data))
        return data, False

    # surface the error body for learning (rate limit, access tier, syntax, etc.)
    raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:800]}")


# ── convenience wrappers ──────────────────────────────────────────────────────

def counts_all(query, start_time=None, end_time=None, granularity="day", next_token=None, force=False):
    end_time = _clamp_end(end_time)
    p = {"query": query, "granularity": granularity}
    if start_time: p["start_time"] = start_time
    if end_time:   p["end_time"] = end_time
    if next_token: p["next_token"] = next_token
    return get("tweets/counts/all", p, force=force)


def counts_recent(query, granularity="day", force=False):
    return get("tweets/counts/recent", {"query": query, "granularity": granularity}, force=force)


def search_all(query, start_time=None, end_time=None, max_results=10, next_token=None,
               sort_order=None, force=False):
    """Full-archive search — returns actual posts. BILLED $0.005 PER POST returned.
    next_token paginates; each page is cached separately so re-fetching page 1 is free.
    sort_order: 'recency' or 'relevancy' (relevancy ~ surfaces popular tweets, if supported)."""
    end_time = _clamp_end(end_time)
    p = {"query": query, "max_results": max_results,
         "tweet.fields": "created_at,public_metrics"}
    if start_time: p["start_time"] = start_time
    if end_time:   p["end_time"] = end_time
    if next_token: p["next_token"] = next_token
    if sort_order: p["sort_order"] = sort_order
    # price estimated up front by max_results; logged exactly by returned count below
    key = _cache_key("tweets/search/all", p)
    cpath = CACHE_DIR / (key + ".json")
    if cpath.exists() and not force:
        return json.loads(cpath.read_text()), True
    est = 0.005 * max_results
    if total_spent() + est > SPEND_CAP + 1e-9:
        raise RuntimeError(f"SPEND CAP ${SPEND_CAP} would be exceeded "
                           f"(spent ${total_spent()}, this call ~${est}). Aborting.")
    resp = _http_get(f"{BASE}/tweets/search/all", p)
    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:800]}")
    time.sleep(1.1)  # search/all is rate-limited harder than counts
    data = resp.json()
    n = len(data.get("data", []))
    _log_cost("tweets/search/all", p, round(0.005 * n, 4), f"{n} posts")
    cpath.write_text(json.dumps(data))
    return data, False


if __name__ == "__main__":
    # tiny CLI: python xapi.py counts_all '<query>' [start] [end] [granularity]
    fn = sys.argv[1]
    if fn == "spent":
        print(f"Total billed so far: ${total_spent()}")
        sys.exit(0)
    query = sys.argv[2]
    if fn == "counts_all":
        start = sys.argv[3] if len(sys.argv) > 3 else None
        end = sys.argv[4] if len(sys.argv) > 4 else None
        gran = sys.argv[5] if len(sys.argv) > 5 else "day"
        data, cached = counts_all(query, start, end, gran)
    elif fn == "counts_recent":
        data, cached = counts_recent(query)
    else:
        sys.exit(f"unknown fn {fn}")
    print(f"[{'CACHE' if cached else 'LIVE'}]  spent so far: ${total_spent()}")
    print(json.dumps(data, indent=2)[:2000])
