"""Fetch every API in apis.json and save daily rows to data/<api_id>.json."""
import json
import math
import os
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from config import load_env

ROOT = Path(__file__).parent
DATA = ROOT / "data"
FIRST_RUN_DAYS = 365
REFETCH_DAYS = 14
OBSERVATIONS_URL = ("https://gateway.api.bot.or.th/observations/"
                    "?series_code={codes}&start_period=2010-01-01&end_period={end}")


def statistics_apis():
    """One API entry per frequency for the series chosen in series.json."""
    path = ROOT / "series.json"
    chosen = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    by_freq = {}
    for s in chosen:
        by_freq.setdefault(s["frequency"], []).append(s["code"])
    return [{"api_id": f"stat_{freq.lower()}", "name": f"{freq} statistics", "topic": "Statistics",
             "api_type": freq, "frequency": freq, "key_env": "BOT_KEY_4", "layout": "observations",
             "url": OBSERVATIONS_URL, "codes": codes} for freq, codes in by_freq.items()]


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
        number = float(str(value).replace(",", ""))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def to_rows(records):
    rows = []
    for rec in records:
        date_key = next((k for k in rec if k == "period" or "date" in k.lower()), None)
        if not date_key:
            continue
        day = str(rec[date_key])[:10]
        labels = [v.strip() for k, v in rec.items()
                  if k != date_key and isinstance(v, str) and v.strip() and as_number(v) is None and len(v) <= 20]
        prefix = labels[0] if labels else ""
        for k, v in rec.items():
            num = as_number(v) if k != date_key else None
            if num is not None:
                rows.append({"date": day, "series": f"{prefix} {k}".strip(), "value": num})
    return rows


def to_auction_rows(api, records):
    """One row per record (e.g. one bond auction), keeping only the configured columns."""
    rows = []
    for rec in records:
        if not rec.get(api["date_field"]):
            continue
        row = {"date": rec[api["date_field"]][:10], "id": rec.get(api["id_field"], "")}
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


def to_observation_rows(payload, names, units):
    """Statistics API: series[] each holding observations[{period_start, value}].
    names maps code -> label and keeps labels unique when BOT reuses a name."""
    rows = []
    for series in payload["result"]["series"]:
        code, name = series["series_code"], series["series_name_eng"].strip()
        if names.setdefault(name, code) != code:
            name = f"{name} ({code})"
        units[name] = (series.get("unit_eng") or "").strip()
        for obs in series["observations"]:
            value = as_number(obs["value"]) if obs["value"] not in (None, "") else None
            if value is not None:
                rows.append({"date": period_to_date(obs["period_start"]), "series": name, "value": value})
    return rows


def find_unit(payload):
    """BOT puts a table's unit in data_header.report_uoq_name_eng, e.g.
    "(Unit: Baht / 1 Unit of Foreign Currency)". Empty or missing means none given."""
    stack = [payload]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            unit = str(node.get("report_uoq_name_eng") or "").strip().strip("()")
            if unit:
                return unit.removeprefix("Unit:").strip()
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return ""


def resolve_units(api, rows, reported):
    """Table unit: what BOT reports, else what apis.json sets. Series units: what BOT
    reports per series (statistics), plus apis.json overrides by series prefix."""
    unit = reported.get("unit") or api.get("unit", "")
    series_units = dict(reported.get("series", {}))
    for prefix, override in api.get("series_units", {}).items():
        for name in {r["series"] for r in rows if "series" in r}:
            if name.startswith(prefix):
                series_units[name] = override
    return unit, {k: v for k, v in sorted(series_units.items()) if v and v != unit}


def row_key(row):
    return row["date"], row.get("series") or row.get("id")


def fetch_api(api, start, end, reported):
    """Ask per year for yearly APIs; otherwise in 31-day windows, BOT's limit per request.
    Fills reported with the units BOT gives: "unit" for the table, "series" per series."""
    records = []
    if api.get("layout") == "observations":
        rows, names = [], {}
        reported["series"] = {}
        for i in range(0, len(api["codes"]), 10):
            url = OBSERVATIONS_URL.format(codes=",".join(api["codes"][i:i + 10]), end=end)
            req = urllib.request.Request(url, headers={
                "Authorization": os.environ[api["key_env"]], "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                rows += to_observation_rows(json.load(resp), names, reported["series"])
        return rows
    if "{year}" in api["url"]:
        for year in range(start.year, end.year + 2):
            req = urllib.request.Request(api["url"].format(year=year), headers={
                "Authorization": os.environ[api["key_env"]], "Accept": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    body = resp.read()
            except urllib.error.HTTPError as exc:
                if exc.code != 404:
                    raise
                body = b""
            if body:  # 204 or 404 means that year is not published yet
                payload = json.loads(body)
                reported["unit"] = reported.get("unit") or find_unit(payload)
                records += find_records(payload)
        start = end + timedelta(days=1)
    while start <= end:
        stop = min(start + timedelta(days=30), end)
        url = api["url"].format(start=start, end=stop)
        req = urllib.request.Request(url, headers={
            "Authorization": os.environ[api["key_env"]],
            "Accept": "application/json",
        })
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = json.load(resp)
        reported["unit"] = reported.get("unit") or find_unit(payload)
        records += find_records(payload)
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
    apis = json.loads((ROOT / "apis.json").read_text(encoding="utf-8")) + statistics_apis()
    # Drop statistics files for frequencies no longer chosen in series.json.
    wanted = {a["api_id"] for a in apis}
    for old in DATA.glob("stat_*.json"):
        if old.stem not in wanted:
            old.unlink()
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
                reported = {}
                new_rows = fetch_api(api, today - timedelta(days=days), today, reported)
                # Statistics are refetched in full, so replace them; others merge new days in.
                rows = new_rows if api.get("layout") == "observations" else merge(path, new_rows)
                if not new_rows:
                    print(f"warning: {api['api_id']} returned no rows")
                unit, series_units = resolve_units(api, rows, reported)
                path.write_text(json.dumps({"api_id": api["api_id"], "unit": unit,
                                            "series_units": series_units, "rows": rows},
                                           ensure_ascii=False), encoding="utf-8")
                entry.update(status="ok", rows_saved=len(new_rows))
            except urllib.error.HTTPError as exc:
                # Keep BOT's own reason: it tells a wrong key apart from a blocked caller.
                reason = " ".join(exc.read(200).decode("utf-8", "replace").split())
                entry.update(status="failed", error=f"HTTP {exc.code}: {reason}"[:300])
            except Exception as exc:
                entry.update(status="failed", error=str(exc)[:300])
        log.append(entry)
        print(f"{entry['api_id']}: {entry['status']} {entry['rows_saved']} {entry['error']}")

    index = {
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "apis": [{k: v for k, v in a.items() if k not in ("url", "key_env", "codes", "unit", "series_units")} for a in apis
                 if (DATA / f"{a['api_id']}.json").exists()],
        "last_run": log,
        "has_catalog": (DATA / "catalog.json").exists(),
    }
    (DATA / "index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    failed = [e["api_id"] for e in log if e["status"] == "failed"]
    if failed:
        sys.exit(f"failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
