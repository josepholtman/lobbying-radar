"""Shared settings for the pipeline.

LDA filings tag lobbying by *policy issue area* (e.g. TAX, ENG), not by
industry. SECTORS groups issue codes into broad sectors. This grouping is a
judgment call: it is documented on the site's FAQ and methodology page.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUARTER_DIR = ROOT / "data" / "quarters"
ISSUE_NAMES_FILE = ROOT / "data" / "issue_names.json"
DASHBOARD_FILE = ROOT / "docs" / "data" / "dashboard.json"
BRIEFS_FILE = ROOT / "docs" / "data" / "briefs.json"

API_BASE = "https://lda.gov/api/v1"
PERIODS = ["first_quarter", "second_quarter", "third_quarter", "fourth_quarter"]

# Issue areas whose prior-year spend is below this are excluded from the
# "fastest rising" list, so tiny bases don't produce misleading +900% growth.
MIN_BASE_FOR_GROWTH = 5_000_000

SECTORS = {
    "Health & Pharma": ["HCR", "MMM", "PHA", "MED", "ALC"],
    "Finance & Insurance": ["BAN", "FIN", "INS", "BNK", "ACC", "CDT", "RET"],
    "Technology & Telecom": ["CPI", "TEC", "COM", "CPT", "SCI", "MIA"],
    "Energy & Utilities": ["ENG", "FUE", "UTI"],
    "Environment & Natural Resources": ["ENV", "CAW", "WAS", "NAT", "MAR", "ANI"],
    "Defense & Security": ["DEF", "HOM", "INT", "AER", "FIR", "LAW"],
    "Transportation": ["TRA", "AVI", "AUT", "RRR", "ROD", "TRU", "TOU"],
    "Agriculture & Food": ["AGR", "FOO", "BEV", "TOB"],
    "Manufacturing & Trade": ["MAN", "TRD", "CHM", "APP"],
    "Tax & Budget": ["TAX", "BUD", "ECN"],
    "Labor & Immigration": ["LBR", "IMM", "UNM", "WEL"],
    "Real Estate & Housing": ["HOU", "RES", "URB", "DIS"],
    "Education": ["EDU"],
    "Consumer & Small Business": ["CSP", "ADV", "SMB", "GAM", "SPO", "ART"],
    "Government & Legal": ["GOV", "CON", "CIV", "TOR", "DOC", "POS", "MON",
                           "IND", "REL", "FAM", "FOR", "VET"],
}

CODE_TO_SECTOR = {c: s for s, codes in SECTORS.items() for c in codes}


def sector_for(code: str) -> str:
    return CODE_TO_SECTOR.get(code, "Other")


def quarter_label(year: int, period: str) -> str:
    return f"{year}Q{PERIODS.index(period) + 1}"
