# Bank of Thailand Data Dashboard

A GitHub Pages dashboard for 6 Bank of Thailand APIs. A GitHub Actions job fetches the data every day at 09:00 Bangkok time and saves it to `data/`. The page shows it as tables and builds Excel files only when you click Download.

## Set up

1. Push this repo to GitHub.
2. Add 6 repository secrets, `BOT_KEY_1` to `BOT_KEY_6`, under Settings > Secrets and variables > Actions.
3. Fill in each API's `name`, `topic`, `api_type` and `url` in `apis.json`. Use `{start}` and `{end}` in the URL for the date range.
4. Turn on Pages under Settings > Pages, from the `main` branch, root folder.
5. Run the "Fetch BOT data" workflow once from the Actions tab.

## Run locally

Put your keys in `secrets/.env` and run `python fetch.py`. Then serve the folder, for example with `python -m http.server`, and open http://localhost:8000.

## Files

- `apis.json`: which APIs to call, and the key, topic and type for each
- `fetch.py`: calls each API and merges new daily rows into `data/<api_id>.json`
- `index.html`: the dashboard. Week and Month are averages of the daily values.
- `secrets/.env`: your keys on this PC. Git ignores it.
