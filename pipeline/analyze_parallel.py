"""Parallel wrapper over tweet_pipeline analysis (cache-aware; safe to interrupt/resume)."""
import os, json, threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import anthropic
from tweet_pipeline import RAW, ANALYZED, _analyze_one

WORKERS = 12
lock = threading.Lock()

def main():
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    raw = [json.loads(l) for l in open(RAW)]
    done = set()
    if ANALYZED.exists():
        for l in open(ANALYZED):
            try: done.add(json.loads(l)["id"])
            except Exception: pass
    todo = [t for t in raw if t["id"] not in done]
    print(f"raw {len(raw)}, done {len(done)}, todo {len(todo)}")
    fh = open(ANALYZED, "a")
    n = 0
    def work(t):
        return t, _analyze_one(client, t)
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for fut in as_completed([ex.submit(work, t) for t in todo]):
            t, a = fut.result()
            with lock:
                fh.write(json.dumps({**t, **{f"a_{k}": v for k, v in a.items()}}) + "\n")
                fh.flush(); n += 1
                if n % 200 == 0: print(f"  {n}/{len(todo)}")
    fh.close(); print(f"done. {n} newly analyzed.")

if __name__ == "__main__":
    main()
