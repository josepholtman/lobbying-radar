"""Combine saved quarter summaries into docs/data/dashboard.json for the site.

Growth = trailing 12 months (last 4 quarters) vs the 4 quarters before,
which removes seasonal swings between quarters.
"""
import datetime as dt
import json
from collections import defaultdict

import requests

from config import (API_BASE, DASHBOARD_FILE, ISSUE_NAMES_FILE, MIN_BASE_FOR_GROWTH,
                    PERIODS, QUARTER_DIR, SECTORS, quarter_label, sector_for)


def load_issue_names():
    try:
        r = requests.get(f"{API_BASE}/constants/filing/lobbyingactivityissues/", timeout=60)
        r.raise_for_status()
        rows = r.json()
        rows = rows.get("results", rows) if isinstance(rows, dict) else rows
        names = {(x.get("value") or x.get("code")): (x.get("name") or x.get("label"))
                 for x in rows if isinstance(x, dict)}
        names = {k: v for k, v in names.items() if k and v}
        if names:
            ISSUE_NAMES_FILE.write_text(json.dumps(names, indent=1, sort_keys=True))
            return names
    except Exception as e:
        print(f"Could not fetch issue names ({e}); using cache if present.")
    return json.loads(ISSUE_NAMES_FILE.read_text()) if ISSUE_NAMES_FILE.exists() else {}


def growth(now, prior):
    return round((now - prior) / prior * 100, 1) if prior else None


def main():
    files = sorted(QUARTER_DIR.glob("*.json"),
                   key=lambda p: (int(p.stem[:4]), PERIODS.index(p.stem[5:])))
    if not files:
        raise SystemExit("No quarter files yet. Run fetch_lda.py first.")
    quarters = [json.loads(f.read_text()) for f in files]
    labels = [quarter_label(q["year"], q["period"]) for q in quarters]
    n = len(quarters)
    names = load_issue_names()

    spend = defaultdict(lambda: [0.0] * n)
    for i, q in enumerate(quarters):
        for code, v in q["issues"].items():
            spend[code][i] = v["spend"]

    def ttm(series, offset=0):
        end = n - offset
        return sum(series[max(0, end - 4):end]) if end > 0 else 0.0

    has_prior = n >= 8

    def recent_clients(codes):
        tot = defaultdict(float)
        for q in quarters[-4:]:
            for c in codes:
                for name, x in q["issues"].get(c, {}).get("top_clients", {}).items():
                    tot[name] += x
        return [{"name": k, "ttm": round(v)} for k, v in sorted(tot.items(), key=lambda kv: -kv[1])[:8]]

    issue_rows = []
    for code, s in spend.items():
        now, prior = ttm(s), ttm(s, 4)
        issue_rows.append({"code": code, "name": names.get(code, code), "sector": sector_for(code),
                           "ttm": round(now), "ttm_prior": round(prior),
                           "growth": growth(now, prior) if has_prior else None})

    sectors = []
    groups = dict(SECTORS)
    other = [r["code"] for r in issue_rows if r["sector"] == "Other"]
    if other:
        groups["Other"] = other
    for name, codes in groups.items():
        series = [round(sum(spend[c][i] for c in codes if c in spend)) for i in range(n)]
        now, prior = ttm(series), ttm(series, 4)
        top = sorted([r for r in issue_rows if r["code"] in codes], key=lambda r: -r["ttm"])[:6]
        sectors.append({"name": name, "codes": codes, "series": series,
                        "ttm": round(now), "ttm_prior": round(prior),
                        "growth": growth(now, prior) if has_prior else None,
                        "top_issues": top, "top_clients": recent_clients(codes)})
    sectors.sort(key=lambda x: -x["ttm"])

    rising = sorted([r for r in issue_rows if r["growth"] is not None
                     and r["ttm_prior"] >= MIN_BASE_FOR_GROWTH],
                    key=lambda r: -r["growth"])[:15]

    total_now = sum(x["ttm"] for x in sectors)
    total_prior = sum(x["ttm_prior"] for x in sectors)
    DASHBOARD_FILE.parent.mkdir(parents=True, exist_ok=True)
    DASHBOARD_FILE.write_text(json.dumps({
        "sample": False,
        "as_of": labels[-1],
        "generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "quarters": labels,
        "min_base_for_growth": MIN_BASE_FOR_GROWTH,
        "totals": {"ttm": total_now, "growth": growth(total_now, total_prior) if has_prior else None},
        "sectors": sectors,
        "rising_issues": rising,
    }, indent=1))
    print(f"Wrote {DASHBOARD_FILE} ({n} quarters, latest {labels[-1]})")


if __name__ == "__main__":
    main()
