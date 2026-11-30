# Bank of Thailand Data Dashboard

**Live dashboard: https://korawitjung.github.io/bot-dashboard/**

[![Fetch BOT data](https://github.com/KorawitJung/bot-dashboard/actions/workflows/fetch.yml/badge.svg)](https://github.com/KorawitJung/bot-dashboard/actions/workflows/fetch.yml)

Tables of Bank of Thailand (BOT) data, refreshed every day at 09:00 Bangkok time. Pick a topic, an API type and a period, then download the view as Excel. The Excel file is built in your browser when you click, so the repo stores only small JSON files.

| Topic | Data | BOT plan (key) |
|---|---|---|
| Exchange Rates | Daily average rates, 19 currencies | Exchange Rates (`BOT_KEY_2`) |
| Interest Rates | Interbank transaction rates | Interest Rates (`BOT_KEY_3`) |
| Debt Securities | One row per bond auction | Debt Securities Auction (`BOT_KEY_5`) |
| Statistics | Series chosen in `series.json`, plus a searchable catalog | Statistics (`BOT_KEY_4`) |
| Holidays | Financial institution holidays | Others (`BOT_KEY_6`) |

`BOT_KEY_1` (BOTLicenseCheck) is set but unused. It looks up one company at a time, so it has nothing to chart.

## How it works

1. The **Fetch BOT data** workflow runs `fetch.py` daily. The keys come from GitHub Secrets and never reach the page.
2. `fetch.py` calls each API and writes `data/<api_id>.json`. BOT allows 31 days per request, so long ranges are fetched in 31-day windows. Re-running gives the same files.
3. On Mondays, or when run by hand, `catalog.py` refreshes `data/catalog.json`, the list of statistics series you can search on the page.
4. `index.html` reads the JSON and draws the tables. Period buttons follow each table's data frequency: annual data shows only Year. Week, Month, Quarter and Year values are averages.

A failed API marks the run red but keeps that API's previous data.

## Add statistics series

1. On the dashboard, open **Statistics** and search the catalog.
2. Tick the series you want and click **Save series.json**.
3. Replace `series.json` in the repo with the saved file. The next daily run fetches them.

## Run locally

1. Copy `secrets/.env.example` to `secrets/.env` and paste your 6 keys. Git ignores this file.
2. Run `python fetch.py`.
3. Run `python -m http.server 8000` and open http://localhost:8000.

## Set up your own copy

1. Fork this repo.
2. Add `BOT_KEY_1` to `BOT_KEY_6` under Settings > Secrets and variables > Actions. To copy them from your `.env`, run `gh secret set -f secrets/.env`.
3. Turn on Pages under Settings > Pages, from the `main` branch, root folder.
4. Run **Fetch BOT data** once from the Actions tab.

## Files

| File | What it holds |
|---|---|
| `apis.json` | The APIs to call: URL, key, topic, type, and table layout |
| `series.json` | The statistics series to fetch |
| `fetch.py` | Fetches every API into `data/` |
| `catalog.py` | Builds `data/catalog.json` |
| `index.html` | The dashboard |
| `.github/workflows/fetch.yml` | The daily job |
