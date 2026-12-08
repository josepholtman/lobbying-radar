"""Download LDA quarterly lobbying reports and aggregate spend by issue code.

Only per-quarter summaries are saved (data/quarters/YYYY_period.json), never
raw filings, which keeps the repo small.

Usage:
  python pipeline/fetch_lda.py --test              # 1 page: check fields + volume
  python pipeline/fetch_lda.py --years 2016-2017   # backfill
  python pipeline/fetch_lda.py --latest            # last 2 complete quarters (re-fetched)

Method notes (also shown on the site):
  * Amount = `income` (outside firm) or `expenses` (in-house), whichever is set.
  * A filing listing N issue areas has its amount split evenly across them.
  * Amendments: only the most recently posted filing per (registrant, client,
    quarter) is kept, so an amendment replaces its original.
"""
import argparse
import datetime as dt
import json
import os
import sys
import time
from collections import defaultdict

import requests

from config import API_BASE, PERIODS, QUARTER_DIR


def make_session():
    s = requests.Session()
    s.headers["Accept"] = "application/json"
    key = os.environ.get("LDA_API_KEY")
    if key:
        s.headers["Authorization"] = f"Token {key}"
        delay = 0.55  # ~110 requests/min, under the 120/min keyed limit
    else:
        print("WARNING: no LDA_API_KEY set; using the slow anonymous limit.")
        delay = 4.1   # ~15 requests/min
    return s, delay


def get_json(s, url, params, delay):
    for attempt in range(8):
        try:
            r = s.get(url, params=params, timeout=90)
        except requests.RequestException as e:
            print(f"  network error ({e}); retrying")
            time.sleep(15 * (attempt + 1))
            continue
        if r.status_code == 429:
            wait = int(r.headers.get("Retry-After", 60))
            print(f"  rate limited; waiting {wait}s")
            time.sleep(wait)
            continue
        if r.status_code >= 500:
            time.sleep(15 * (attempt + 1))
            continue
        r.raise_for_status()
        time.sleep(delay)
        return r.json()
    raise RuntimeError(f"Gave up on {url}")


def iter_pages(s, delay, year, period, max_pages=None):
    url = f"{API_BASE}/filings/"
    params = {"filing_year": year, "filing_period": period, "page_size": 100}
    page = 0
    while url:
        data = get_json(s, url, params, delay)
        if page == 0:
            print(f"  {year} {period}: API reports {data.get('count')} filings")
        yield data.get("results", [])
        page += 1
        if page % 25 == 0:
            print(f"  ...page {page}")
        if max_pages and page >= max_pages:
            return
        url, params = data.get("next"), None  # `next` already has the params


def to_amount(filing):
    for field in ("income", "expenses"):
        v = filing.get(field)
        if v not in (None, ""):
            try:
                return float(v)
            except (TypeError, ValueError):
                pass
    return 0.0


def aggregate(filings):
    # Keep only the latest-posted filing per registrant/client pair.
    latest = {}
    for f in filings:
        reg = (f.get("registrant") or {}).get("id")
        cli = (f.get("client") or {}).get("id")
        key = (reg, cli)
        if key not in latest or (f.get("dt_posted") or "") > (latest[key].get("dt_posted") or ""):
            latest[key] = f

    issues = defaultdict(lambda: {"spend": 0.0, "filings": 0, "clients": defaultdict(float)})
    for f in latest.values():
        codes = sorted({a.get("general_issue_code") for a in (f.get("lobbying_activities") or [])
                        if a.get("general_issue_code")})
        if not codes:
            continue
        share = to_amount(f) / len(codes)
        client = ((f.get("client") or {}).get("name") or "Unknown").strip()
        for c in codes:
            issues[c]["spend"] += share
            issues[c]["filings"] += 1
            issues[c]["clients"][client] += share

    out = {}
    for code, v in issues.items():
        top = sorted(v["clients"].items(), key=lambda kv: -kv[1])[:10]
        out[code] = {"spend": round(v["spend"], 2), "filings": v["filings"],
                     "top_clients": {k: round(x, 2) for k, x in top}}
    return out, len(latest)


def fetch_quarter(s, delay, year, period, force=False):
    path = QUARTER_DIR / f"{year}_{period}.json"
    if path.exists() and not force:
        print(f"  {year} {period}: already saved, skipping")
        return
    started = time.time()
    filings = [f for page in iter_pages(s, delay, year, period) for f in page]
    issues, n = aggregate(filings)
    QUARTER_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "year": year, "period": period, "filings_kept": n,
        "filings_downloaded": len(filings),
        "fetched": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "issues": issues}, indent=1))
    print(f"  saved {path.name}: {n} filings in {(time.time() - started) / 60:.1f} min")


def latest_complete_quarters(n=2, today=None):
    today = today or dt.date.today()
    y, q = today.year, (today.month - 1) // 3  # q = index of current quarter
    out = []
    for _ in range(n):
        q -= 1
        if q < 0:
            y, q = y - 1, 3
        out.append((y, PERIODS[q]))
    return out


def run_test(s, delay):
    year = dt.date.today().year - 1
    pages = list(iter_pages(s, delay, year, "first_quarter", max_pages=1))
    rows = pages[0]
    print(f"Page size returned: {len(rows)}")
    if rows:
        f = rows[0]
        print("Fields on a filing:", sorted(f.keys()))
        print("income/expenses:", f.get("income"), f.get("expenses"))
        print("issue codes:", [a.get("general_issue_code") for a in f.get("lobbying_activities") or []])
        print("client:", (f.get("client") or {}).get("name"))
    print("If the fields above look right, the full run will work.")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--test", action="store_true")
    p.add_argument("--latest", action="store_true")
    p.add_argument("--years", help="e.g. 2016 or 2016-2018")
    p.add_argument("--force", action="store_true", help="re-download saved quarters")
    p.add_argument("--max-minutes", type=float, default=320,
                   help="stop before starting a new quarter after this long")
    a = p.parse_args()

    s, delay = make_session()
    if a.test:
        return run_test(s, delay)

    if a.latest:
        jobs, force = latest_complete_quarters(), True  # re-fetch to catch late amendments
    elif a.years:
        lo, _, hi = a.years.partition("-")
        done = set(latest_complete_quarters(n=200))  # only quarters that have ended
        jobs = [(y, per) for y in range(int(lo), int(hi or lo) + 1) for per in PERIODS
                if (y, per) in done]
        force = a.force
    else:
        p.error("use --test, --latest or --years")

    start = time.time()
    for year, period in jobs:
        if (time.time() - start) / 60 > a.max_minutes:
            print("Time budget reached; run again to continue (saved quarters are skipped).")
            break
        fetch_quarter(s, delay, year, period, force)


if __name__ == "__main__":
    sys.exit(main())
