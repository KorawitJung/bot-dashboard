"""List every BOT statistics series into data/catalog.json.

search-series returns at most 100 matches, has no paging, and rate-limits
hard (429), so a full sweep is not practical. Search a list of topic words
instead and merge the hits into the existing catalog, so each run can only
add series. Progress is saved, so a rate-limited run resumes where it stopped.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from config import load_env
from fetch import find_records

URL = "https://gateway.api.bot.or.th/search-series/?keyword="
KEYWORDS = [
    "consumer price", "inflation", "producer price", "GDP", "gross domestic", "national income",
    "policy rate", "interest rate", "deposit", "loan", "credit", "money supply", "monetary base",
    "household debt", "NPL", "non-performing", "commercial bank", "financial institution",
    "export", "import", "trade balance", "current account", "balance of payments", "capital flow",
    "international reserves", "external debt", "foreign direct investment", "portfolio investment",
    "exchange rate", "NEER", "REER", "manufacturing production", "capacity utilization",
    "private consumption", "private investment", "business sentiment", "consumer confidence",
    "service production", "tourist", "employment", "unemployment", "labour", "wage",
    "fiscal", "government revenue", "government expenditure", "public debt",
    "property", "housing", "construction", "agricultural", "farm income", "oil", "energy",
    "stock", "SET index", "bond yield", "government bond", "payment", "e-payment",
]
OUT = Path(__file__).parent / "data" / "catalog.json"
PROGRESS = Path(__file__).parent / "data" / ".catalog-progress.json"
PAUSE = 1.0  # seconds between searches; BOT answers 429 when asked too fast


def search(prefix):
    req = urllib.request.Request(URL + urllib.parse.quote(prefix),
                                 headers={"Authorization": os.environ["BOT_KEY_4"]})
    for wait in (30, 60, 120, 240, 480):
        time.sleep(PAUSE)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return find_records(json.load(resp))
        except urllib.error.HTTPError as exc:
            if exc.code != 429:
                raise
            print(f"rate limited, waiting {wait}s", flush=True)
            time.sleep(wait)
    raise SystemExit("still rate limited; rerun later to resume")


def write_catalog(old, found):
    """Merge new hits into the saved catalog and write it, so a stopped run keeps its work."""
    catalog = old | {c["code"]: c for c in ({
        "code": s["series_code"],
        "name": s["series_name_eng"].strip(),
        "name_th": (s.get("series_name_th") or "").strip(),
        "frequency": s["frequency"],
        "unit": (s.get("unit_eng") or "").strip(),
        "start": s["observation_start"],
        "end": s["observation_end"],
    } for s in found.values())}
    catalog = sorted(catalog.values(), key=lambda s: s["code"])
    OUT.write_text(json.dumps(catalog, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(catalog)


def main():
    load_env()
    old = {s["code"]: s for s in json.loads(OUT.read_text(encoding="utf-8"))} if OUT.exists() else {}
    saved = json.loads(PROGRESS.read_text(encoding="utf-8")) if PROGRESS.exists() else {"found": {}, "done": []}
    found, done = saved["found"], saved["done"]
    for word in KEYWORDS:
        if word in done:
            continue
        for s in search(word):
            found[s["series_code"]] = s
        done.append(word)
        PROGRESS.write_text(json.dumps({"found": found, "done": done}), encoding="utf-8")
        print(f"{len(done)}/{len(KEYWORDS)} {word}: {len(found)} series so far", flush=True)
        write_catalog(old, found)
    total = write_catalog(old, found)
    PROGRESS.unlink(missing_ok=True)
    print(f"DONE {total} series in catalog")


if __name__ == "__main__":
    main()
