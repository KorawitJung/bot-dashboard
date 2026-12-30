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

## ภาพรวมระบบ (อ่านง่าย)

ระบบนี้ทำ 3 อย่าง: ทุกเช้าไปขอข้อมูลจากธนาคารแห่งประเทศไทย (ธปท.) เก็บไว้เป็นไฟล์ แล้วแสดงเป็นตารางบนหน้าเว็บให้ดาวน์โหลดเป็น Excel ได้ ภาพละเอียดและคำอธิบายทางเทคนิคอยู่ใน [docs/architecture.md](docs/architecture.md)

### 1. ทุกเช้าระบบทำอะไร (Workflow)

```mermaid
flowchart LR
    A["⏰ 09:00 น.<br/>GitHub เริ่มงานเอง"] --> B["🔑 ใช้กุญแจ<br/>ขอข้อมูลจาก ธปท."]
    B --> C{"ได้ข้อมูลไหม?"}
    C -- "ได้" --> D["💾 รวมกับข้อมูลเดิม<br/>ไม่มีแถวซ้ำ"]
    C -- "ไม่ได้" --> E["📁 เก็บข้อมูลเดิมไว้<br/>แจ้งเตือนสีแดง"]
    D --> F["🌐 หน้าเว็บอัปเดต<br/>ภายในไม่กี่นาที"]
    E --> F
```

ทุกเช้า 09:00 น. GitHub จะเปิดเครื่องคอมพิวเตอร์ชั่วคราวขึ้นมา ไปขอข้อมูลจาก ธปท. แล้วรวมเข้ากับข้อมูลเดิม ถ้าวันไหนขอไม่สำเร็จ ข้อมูลเดิมจะยังอยู่ครบ ไม่มีอะไรหาย และป้าย "Fetch BOT data" ด้านบนจะเป็นสีแดงให้รู้ว่ามีปัญหา

### 2. ระบบมีส่วนไหนบ้าง (System design)

```mermaid
flowchart LR
    BOT["🏦 ธปท.<br/>เจ้าของข้อมูล"]
    subgraph GH["GitHub"]
        S["🔒 ตู้เซฟเก็บกุญแจ"]
        W["⚙️ เครื่องรันงานรายวัน"]
        R["📁 ไฟล์ข้อมูล"]
        P["🌐 หน้าเว็บ"]
    end
    U["👤 คุณ<br/>เปิดเว็บ ดูตาราง<br/>กดดาวน์โหลด Excel"]
    S --> W
    W -- "ขอข้อมูล" --> BOT
    BOT -- "ส่งข้อมูล" --> W
    W --> R --> P --> U
```

- **ธปท.** เป็นเจ้าของข้อมูล ต้องมีกุญแจ (API key) ถึงจะขอได้
- **GitHub** เก็บกุญแจไว้ในตู้เซฟ ไปขอข้อมูลให้ทุกวัน แล้วเปิดหน้าเว็บให้คนเข้าดู
- **คุณ** เปิดหน้าเว็บผ่านเบราว์เซอร์ ไฟล์ Excel สร้างในเครื่องของคุณตอนกดดาวน์โหลด

กุญแจอยู่แค่ในตู้เซฟของ GitHub ไม่เคยไปถึงหน้าเว็บ คนที่เปิดหน้าเว็บจึงไม่เห็นกุญแจ

### 3. ข้อมูลเก็บอย่างไร (ER diagram)

```mermaid
erDiagram
    API_LIST ||--|| DATA_FILE : "1 API = 1 file"
    DATA_FILE ||--o{ ROW : "has many rows"
    ROW {
        date date "วันที่"
        string series "ชื่อชุดข้อมูล เช่น USD mid_rate"
        float value "ตัวเลข"
    }
    DATA_FILE {
        string api_id "ชื่อไฟล์"
        string unit "หน่วย เช่น บาท"
    }
    API_LIST {
        string api_id "รหัส API"
        string topic "หัวข้อบนหน้าเว็บ"
        string key "ใช้กุญแจดอกไหน"
    }
```

ระบบนี้ไม่มีฐานข้อมูล ข้อมูลทั้งหมดเก็บเป็นไฟล์ข้อความในโฟลเดอร์ `data/` หนึ่ง API ได้ไฟล์หนึ่งไฟล์ ข้างในเป็นแถวๆ แต่ละแถวคือ "วันที่ + ชื่อชุดข้อมูล + ตัวเลข" พร้อมบอกหน่วยของไฟล์นั้น

ตัวเลขรายสัปดาห์ รายเดือน รายไตรมาส และรายปีไม่ได้เก็บไว้ หน้าเว็บคำนวณให้ตอนกดปุ่ม ไฟล์จึงเล็ก และไม่มีโอกาสที่ตัวเลขรายเดือนจะไม่ตรงกับรายวัน

## How it works

1. The **Fetch BOT data** workflow runs `fetch.py` daily. The keys come from GitHub Secrets and never reach the page.
2. `fetch.py` calls each API and writes `data/<api_id>.json`. BOT allows 31 days per request, so long ranges are fetched in 31-day windows. Re-running gives the same files.
3. On Mondays, or when run by hand, `catalog.py` refreshes `data/catalog.json`, the list of statistics series you can search on the page.
4. `index.html` reads the JSON and draws the tables. Period buttons follow each table's data frequency: annual data shows only Year. Week, Month, Quarter and Year values are averages.

A failed API marks the run red but keeps that API's previous data.

## Units

Each table shows its unit under its title. A column names its own unit only when it differs from the table's. In Excel downloads every value column names its unit, because a sheet has no title. Dates in Excel are real date cells shown as `mm/dd/yy`.

| Data | Unit | Source |
|---|---|---|
| Exchange rates | Baht per 1 unit of foreign currency | BOT, in the API response |
| ↳ JPY | Baht per 100 JPY | Set in `apis.json`. BOT's header says per 1 unit, but JPY is about 21 baht in this data |
| ↳ IDR | Baht per 1,000 IDR | Set in `apis.json`, for the same reason (about 1.9 baht) |
| Interbank rates | Percent per annum | Set in `apis.json`. BOT leaves the unit empty and names it in the API title |
| Bond auction amounts | Million baht (THB mn) | Assumed. BOT gives no unit; values run from 6,000 to 65,000 |
| Bond auction yields | Percent | From the column names |
| Statistics | Per series, e.g. Billion of Baht, percent | BOT, per series. An index such as CPI (2015=100) has no unit |
| Holidays | None | No numbers |

How `fetch.py` picks a unit: the unit BOT reports in `data_header.report_uoq_name_eng` (or per series for statistics), else `unit` in `apis.json`, else none. `series_units` in `apis.json` overrides the unit for series whose name starts with a given prefix. The units are saved in each `data/<api_id>.json` as `unit` and `series_units`.

To set a unit BOT does not give, add `"unit": "..."` to that API in `apis.json`, or `"series_units": {"PREFIX ": "..."}` for some of its series.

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
| `key-rates.html` | The FM_RT_001_S4 page: charts and a table of the policy rate, MLR, savings and time deposit rates, monthly or quarterly, for any range of periods. A quarter shows its last month, because BOT publishes these as end-of-period rates |
| `.github/workflows/fetch.yml` | The daily job |
