"""Write one AI briefing per sector with Claude, from dashboard numbers only.

Runs only when there is a new quarter (or with --force), so scheduled runs
don't spend API credits for nothing. Roughly 16 short API calls per quarter.
"""
import argparse
import datetime as dt
import json
import os
import re

import anthropic

from config import BRIEFS_FILE, DASHBOARD_FILE

MODEL = os.environ.get("BRIEF_MODEL", "claude-haiku-5-5")

SYSTEM = """You are a strategy consultant writing a short quarterly briefing on US federal lobbying activity for one sector.

Rules:
- Use only the figures in the data provided. Do not invent bills, regulations, agencies, companies, dates or numbers.
- Lobbying spend signals political attention; it does not prove regulation will change. Use hedged wording ("may", "suggests") for any inference.
- Issue areas are policy topics, not industries, and each filing's spend is split evenly across its issue areas. Don't overstate precision.
- Write plainly for a business reader. No hype, no filler.

Return only a JSON object (no markdown fences) with exactly these keys:
"headline": one sentence stating the main takeaway, including one number from the data,
"summary": 2-3 sentences,
"opportunities": list of 2-3 short strings,
"risks": list of 2-3 short strings,
"watch": list of 2-3 short strings naming issue areas or clients from the data worth monitoring."""

KEYS = {"headline": str, "summary": str, "opportunities": list, "risks": list, "watch": list}


def sector_payload(sector, quarters):
    return {
        "sector": sector["name"],
        "latest_quarter": quarters[-1],
        "quarterly_spend_last_8": dict(zip(quarters[-8:], sector["series"][-8:])),
        "trailing_12m_spend_usd": sector["ttm"],
        "prior_12m_spend_usd": sector["ttm_prior"],
        "growth_pct": sector["growth"],
        "top_issue_areas": [{k: r[k] for k in ("name", "ttm", "growth")} for r in sector["top_issues"]],
        "top_clients_trailing_12m": sector["top_clients"],
    }


def parse(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    obj = json.loads(text)
    for k, t in KEYS.items():
        if not isinstance(obj.get(k), t):
            raise ValueError(f"missing or bad key: {k}")
    return {k: obj[k] for k in KEYS}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    dash = json.loads(DASHBOARD_FILE.read_text())
    if dash.get("sample"):
        raise SystemExit("Dashboard still holds sample data; fetch real data first.")
    old = json.loads(BRIEFS_FILE.read_text()) if BRIEFS_FILE.exists() else {}
    if not a.force and not old.get("sample") and old.get("as_of") == dash["as_of"]:
        print(f"Briefs already cover {dash['as_of']}; skipping (no API cost).")
        return

    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    briefs = {}
    for sector in dash["sectors"]:
        if sector["ttm"] <= 0:
            continue
        payload = json.dumps(sector_payload(sector, dash["quarters"]))
        for attempt in range(2):
            try:
                msg = client.messages.create(
                    model=MODEL, max_tokens=800, system=SYSTEM,
                    messages=[{"role": "user", "content": payload}])
                briefs[sector["name"]] = parse("".join(b.text for b in msg.content if b.type == "text"))
                print(f"  wrote brief: {sector['name']}")
                break
            except (ValueError, json.JSONDecodeError) as e:
                print(f"  bad output for {sector['name']} ({e}); retrying" if attempt == 0
                      else f"  skipped {sector['name']}")

    BRIEFS_FILE.write_text(json.dumps({
        "sample": False, "as_of": dash["as_of"], "model": MODEL,
        "generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "briefs": briefs}, indent=1))
    print(f"Wrote {len(briefs)} briefs to {BRIEFS_FILE}")


if __name__ == "__main__":
    main()
