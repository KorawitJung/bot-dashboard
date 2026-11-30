"""Fetch every API in apis.json and save daily rows to data/<api_id>.json."""
import json
import os
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from config import load_env

ROOT = Path(__file__).parent
DATA = ROOT / "data"
FIRST_RUN_DAYS = 365
REFETCH_DAYS = 14


def find_records(payload):
    best = []
    stack = [payload]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            stack.extend(node.values())
        elif isinstance(node, list):
            if node and all(isinstance(x, dict) for x in node) and len(node) > len(best):
                best = node
            stack.extend(node)
    return best


def as_number(value):
    try:
        return float(str(value).replace(",", ""))
    except ValueError:
        return None


def to_rows(records):
    rows = []
    for rec in records:
        date_key = next((k for k in rec if k == "period" or "date" in k.lower()), None)
        if not date_key:
            continue
        day = str(rec[date_key])[:10]
        labels = [v.strip() for k, v in rec.items()
                  if k != date_key and isinstance(v, str) and v.strip() and as_number(v) is None and len(v) <= 20]
        prefix = " ".join(list(dict.fromkeys(labels))[:2])
        for k, v in rec.items():
            num = as_number(v) if k != date_key else None
            if num is not None:
                rows.append({"date": day, "series": f"{prefix} {k}".strip(), "value": num})
    return rows


def to_auction_rows(api, records):
    """One row per record (e.g. one bond auction), keeping only the configured columns."""
    rows = []
    for rec in records:
        row = {"date": rec[api["date_field"]][:10], "id": rec[api["id_field"]]}
        for field in api["columns"]:
            value = rec.get(field, "")
            row[field] = as_number(value) if as_number(value) is not None else value
        rows.append(row)
    return rows


def period_to_date(period):
    """BOT periods look like 2024, 2026-Q2, 2026-10 or 2026-10-31."""
    if len(period) == 4:
        return f"{period}-01-01"
    if "-Q" in period:
        year, q = period.split("-Q")
        return f"{year}-{(int(q) - 1) * 3 + 1:02d}-01"
    return (period + "-01")[:10]


def to_observation_rows(payload):
    """Statistics API: series[] each holding observations[{period_start, value}]."""
    rows = []
    for series in payload["result"]["series"]:
        name = series["series_name_eng"]
        for obs in series["observations"]:
            value = as_number(obs["value"]) if obs["value"] else None
            if value is not None:
                rows.append({"date": period_to_date(obs["period_start"]), "series": name, "value": value})
    return rows


def row_key(row):
    return row["date"], row.get("series") or row.get("id")


def fetch_api(api, start, end):
    """Ask per year for yearly APIs; otherwise in 31-day windows, BOT's limit per request."""
    records = []
    if api.get("layout") == "observations":
        req = urllib.request.Request(api["url"].format(end=end), headers={
            "Authorization": os.environ[api["key_env"]], "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            return to_observation_rows(json.load(resp))
    if "{year}" in api["url"]:
        for year in range(start.year, end.year + 2):
            req = urllib.request.Request(api["url"].format(year=year), headers={
                "Authorization": os.environ[api["key_env"]], "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read()
            if body:  # 204 with no body means that year is not published yet
                records += find_records(json.loads(body))
        start = end + timedelta(days=1)
    while start <= end:
        stop = min(start + timedelta(days=30), end)
        url = api["url"].format(start=start, end=stop)
        req = urllib.request.Request(url, headers={
            "Authorization": os.environ[api["key_env"]],
            "Accept": "application/json",
        })
        with urllib.request.urlopen(req, timeout=60) as resp:
            records += find_records(json.load(resp))
        start = stop + timedelta(days=1)
    return to_auction_rows(api, records) if api.get("layout") == "records" else to_rows(records)


def merge(path, new_rows):
    old = json.loads(path.read_text(encoding="utf-8"))["rows"] if path.exists() else []
    by_key = {row_key(r): r for r in old}
    by_key.update({row_key(r): r for r in new_rows})
    return sorted(by_key.values(), key=row_key)


def main():
    load_env()
    DATA.mkdir(exist_ok=True)
    apis = json.loads((ROOT / "apis.json").read_text(encoding="utf-8"))
    today = date.today()
    log = []
    for api in apis:
        path = DATA / f"{api['api_id']}.json"
        entry = {"api_id": api["api_id"], "status": "skipped", "rows_saved": 0, "error": ""}
        if not api["url"]:
            entry["error"] = "no endpoint set in apis.json"
        elif not os.environ.get(api["key_env"]):
            entry["error"] = f"{api['key_env']} is empty"
        else:
            days = REFETCH_DAYS if path.exists() else FIRST_RUN_DAYS
            try:
                new_rows = fetch_api(api, today - timedelta(days=days), today)
                rows = merge(path, new_rows)
                path.write_text(json.dumps({"api_id": api["api_id"], "rows": rows}), encoding="utf-8")
                entry.update(status="ok", rows_saved=len(new_rows))
            except Exception as exc:
                entry.update(status="failed", error=str(exc)[:300])
        log.append(entry)
        print(f"{entry['api_id']}: {entry['status']} {entry['rows_saved']} {entry['error']}")

    index = {
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "apis": [{k: v for k, v in a.items() if k not in ("url", "key_env")} for a in apis
                 if (DATA / f"{a['api_id']}.json").exists()],
        "last_run": log,
    }
    (DATA / "index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
