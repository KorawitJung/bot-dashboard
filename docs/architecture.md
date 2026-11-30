# Architecture

เอกสารนี้อธิบายว่าระบบทำงานอย่างไร มี 3 ภาพ

1. **Workflow** ลำดับขั้นตอนของงานดึงข้อมูลรายวัน
2. **System design** ระบบมีส่วนไหนบ้าง และข้อมูลไหลจากไหนไปไหน
3. **ER diagram** ไฟล์ข้อมูลแต่ละไฟล์เก็บอะไร และเกี่ยวข้องกันอย่างไร

ภาพเขียนด้วย [Mermaid](https://mermaid.js.org/) ซึ่ง GitHub แสดงเป็นรูปให้อัตโนมัติ แก้ภาพได้โดยแก้ข้อความในไฟล์นี้ ไม่ต้องใช้โปรแกรมวาดรูป

---

## 1. Workflow: งานดึงข้อมูลรายวัน

**อธิบายแบบง่าย:** ทุกเช้า 09:00 น. GitHub จะเปิดเครื่องคอมพิวเตอร์ชั่วคราวขึ้นมาหนึ่งเครื่อง ไปขอข้อมูลจากธนาคารแห่งประเทศไทย (ธปท.) บันทึกลงไฟล์ แล้วปิดเครื่อง หน้าเว็บจะเห็นข้อมูลใหม่ภายในไม่กี่นาที

ถ้า API ตัวไหนขอข้อมูลไม่สำเร็จ ข้อมูลเดิมของ API ตัวนั้นจะไม่หาย และงานจะขึ้นสีแดงให้รู้ว่ามีปัญหา

```mermaid
flowchart TD
    A["⏰ 09:00 Bangkok<br/>cron 0 2 * * *<br/>or Run workflow by hand"] --> B{"Another run<br/>in progress?"}
    B -- yes --> B2["Wait<br/>(concurrency: fetch-bot-data)"] --> C
    B -- no --> C["Checkout + Python 3.12"]
    C --> D["fetch.py<br/>(continue-on-error)"]

    subgraph FETCH["fetch.py: for each API in apis.json + series.json"]
        D1{"Key empty?"} -- yes --> D1s["skipped"]
        D1 -- no --> D2{"Layout"}
        D2 -- "daily series / records" --> D3["Request in 31-day windows<br/>(BOT limit)"]
        D2 -- "{year} in URL" --> D4["Request per year<br/>204/404 = not published"]
        D2 -- observations --> D5["Request 10 series codes at a time"]
        D3 & D4 & D5 --> D6{"HTTP OK?"}
        D6 -- "403 / 429 / other" --> D7["failed + BOT message<br/>old file kept"]
        D6 -- yes --> D8["Convert to rows + read unit"]
        D8 --> D9{"Statistics?"}
        D9 -- yes --> D10["Replace file"]
        D9 -- no --> D11["Merge by (date, series/id)<br/>re-run = same file"]
    end
    D --> FETCH --> E["Write data/index.json<br/>(last_run, has_catalog)"]

    E --> F{"Monday or<br/>run by hand?"}
    F -- yes --> G["catalog.py: 60 keywords<br/>backs off on 429<br/>(continue-on-error)"]
    F -- no --> H
    G --> H["git add data → commit<br/>→ pull --rebase → push"]
    H --> I{"Any API failed?"}
    I -- yes --> J["❌ Run marked red<br/>(data already committed)"]
    I -- no --> K["✅ Run green"]
    H --> L["GitHub Pages rebuilds<br/>korawitjung.github.io/bot-dashboard"]
```

| ขั้นตอน | ทำอะไร | ทำไม |
|---|---|---|
| รอถ้ามีงานอื่นรันอยู่ | ให้รันทีละงาน | สองงานบันทึกไฟล์พร้อมกันจะทับกัน |
| ขอข้อมูลครั้งละ 31 วัน | แบ่งช่วงวันที่เป็นท่อนๆ | ธปท. ไม่ให้ขอเกิน 31 วันต่อครั้ง |
| รวมข้อมูลใหม่กับของเดิม | ใช้วันที่ + ชื่อชุดข้อมูลเป็นตัวจับคู่ | รันซ้ำกี่ครั้งก็ได้ไฟล์เดิม ไม่มีแถวซ้ำ |
| แคตตาล็อกเฉพาะวันจันทร์ | ค้นรายชื่อชุดสถิติ 60 คำ | ธปท. จำกัดจำนวนครั้ง ถ้าทำทุกวันจะโดนบล็อก |
| บันทึกก่อน แล้วค่อยแจ้งแดง | commit ข้อมูลที่ได้มาก่อน | API ตัวเดียวพังไม่ควรทำให้ข้อมูลตัวอื่นหาย |

---

## 2. System design: ส่วนประกอบของระบบ

**อธิบายแบบง่าย:** ระบบมี 3 ส่วน

- **ธปท.** เป็นเจ้าของข้อมูล ต้องใช้กุญแจ (API key) ถึงจะขอข้อมูลได้
- **GitHub** เก็บกุญแจไว้ในตู้เซฟ (Secrets) ไปขอข้อมูลให้ทุกวัน และเปิดหน้าเว็บให้คนเข้าดู
- **เบราว์เซอร์ของผู้ใช้** เปิดหน้าเว็บ ดูตาราง และกดดาวน์โหลด Excel ไฟล์ Excel สร้างในเครื่องของผู้ใช้เอง

กุญแจไม่เคยไปถึงหน้าเว็บ คนที่เปิดหน้าเว็บจึงไม่มีทางเห็นกุญแจ

```mermaid
flowchart LR
    subgraph BOT["Bank of Thailand API gateway<br/>gateway.api.bot.or.th"]
        P1["Exchange Rates plan"]
        P2["Interest Rates plan"]
        P3["Debt Securities Auction plan"]
        P4["Statistics plan<br/>observations + search-series"]
        P5["Others plan<br/>FI holidays"]
        P6["BOTLicenseCheck plan<br/>(not used)"]
    end

    subgraph GH["GitHub (public repo)"]
        S["🔒 Secrets<br/>BOT_KEY_1..6"]
        W["Actions: fetch.yml<br/>daily 09:00 + Monday catalog"]
        R[("Repo main branch<br/>apis.json · series.json<br/>fetch.py · catalog.py<br/>index.html · data/*.json")]
        PG["GitHub Pages<br/>static hosting, ~10 min cache"]
    end

    subgraph USER["Browser"]
        UI["index.html<br/>tabs · period buttons<br/>catalog search"]
        X["SheetJS 0.20.3<br/>loaded from CDN on click"]
        XL["📊 .xlsx<br/>dates mm/dd/yy, units in headers"]
    end

    subgraph LOCAL["Your PC (optional)"]
        ENV["secrets/.env<br/>(gitignored)"]
        LP["python fetch.py<br/>python -m http.server"]
    end

    S -- "Authorization header" --> W
    W -- "HTTPS + key" --> BOT
    BOT -- JSON --> W
    W -- "commit data/" --> R
    R --> PG
    PG -- "index.json uncached<br/>data/*.json?v=updated" --> UI
    UI -- "Download click" --> X --> XL
    UI -. "Save series.json<br/>(you commit it)" .-> R
    ENV --> LP -- "HTTPS + key" --> BOT
```

| ส่วน | อยู่ที่ไหน | หน้าที่ |
|---|---|---|
| Secrets | GitHub | เก็บกุญแจ 6 ดอก ไม่มีใครเห็นค่าข้างใน แม้แต่เจ้าของ repo |
| Actions | GitHub | เครื่องที่รันงานรายวัน |
| Repo | GitHub | เก็บโค้ดและข้อมูล (ไฟล์ JSON) |
| Pages | GitHub | เปิดหน้าเว็บให้คนทั่วไปเข้าดู |
| SheetJS | เบราว์เซอร์ | สร้างไฟล์ Excel โหลดมาเฉพาะตอนกดดาวน์โหลด หน้าเว็บจึงเปิดเร็ว |
| `secrets/.env` | เครื่องของคุณ | กุญแจสำหรับทดสอบในเครื่อง ไม่ถูกส่งขึ้น GitHub |

---

## 3. ER diagram: โครงสร้างข้อมูล

**อธิบายแบบง่าย:** ระบบนี้ไม่มีฐานข้อมูล ทุกอย่างเก็บเป็นไฟล์ข้อความ (JSON) ใน repo กล่องแต่ละกล่องในภาพคือไฟล์หนึ่งไฟล์ หรือส่วนหนึ่งในไฟล์ เส้นที่ลากระหว่างกล่องบอกว่าไฟล์ไหนอ้างถึงไฟล์ไหน

ข้อมูลมี 2 แบบ

- **แบบตัวเลขรายวัน** (`SERIES_ROW`) เช่น อัตราแลกเปลี่ยน หนึ่งแถว = วันที่ + ชื่อชุดข้อมูล + ตัวเลขหนึ่งตัว
- **แบบรายการ** (`RECORD_ROW`) เช่น การประมูลพันธบัตร หนึ่งแถว = เหตุการณ์หนึ่งครั้ง มีหลายช่อง

ตัวเลขรายสัปดาห์ รายเดือน รายไตรมาส และรายปี **ไม่ได้เก็บในไฟล์** หน้าเว็บคำนวณให้ตอนกดปุ่ม

```mermaid
erDiagram
    APIS_JSON ||--o| DATA_FILE : "fetch.py writes"
    SERIES_JSON }o--|| STAT_API : "grouped by frequency into"
    STAT_API ||--|| DATA_FILE : "stat_frequency.json"
    CATALOG ||--o{ SERIES_JSON : "you tick series from"
    INDEX ||--|{ API_META : "lists"
    INDEX ||--|{ RUN_LOG : "last_run"
    API_META ||--|| DATA_FILE : "same api_id"
    DATA_FILE ||--o{ SERIES_ROW : "rows (series layout)"
    DATA_FILE ||--o{ RECORD_ROW : "rows (records layout)"

    APIS_JSON {
        string api_id PK "fx_daily_avg, ir_interbank, bond_auction, fi_holidays"
        string name
        string topic
        string api_type
        string key_env "BOT_KEY_2 to 6"
        string url "start, end or year placeholders"
        string layout "absent means series, or records"
        string unit "fallback when BOT gives none"
        object series_units "prefix to unit, e.g. JPY"
        string date_field "records only"
        string id_field "records only"
        object columns "records: field to label"
        object summary "records: sum, weighted_avg, avg"
    }
    SERIES_JSON {
        string code PK "e.g. EIMACROY00228"
        string frequency "Monthly, Quarterly, Annual"
        string name
    }
    STAT_API {
        string api_id PK "stat_annual, stat_monthly"
        string frequency
        string key_env "BOT_KEY_4"
        string layout "observations"
    }
    CATALOG {
        string code PK
        string name
        string name_th
        string frequency
        string unit
        string start
        string end "latest period"
    }
    INDEX {
        datetime updated "also the cache-buster"
        bool has_catalog
    }
    API_META {
        string api_id PK
        string name
        string topic
        string api_type
        string frequency "statistics only"
        string layout
    }
    RUN_LOG {
        string api_id FK
        string status "ok, failed, skipped"
        int rows_saved
        string error "HTTP code and BOT message"
    }
    DATA_FILE {
        string api_id PK
        string unit "table unit"
        object series_units "series to unit when different"
    }
    SERIES_ROW {
        date date PK "YYYY-MM-DD"
        string series PK "e.g. USD mid_rate"
        float value "finite only"
    }
    RECORD_ROW {
        date date PK
        string id PK "ISIN, or holiday name"
        object columns "fields named in apis.json columns"
    }
```

| ไฟล์ | เก็บอะไร | ใครเขียน |
|---|---|---|
| `apis.json` | รายชื่อ API ที่จะไปขอข้อมูล ใช้กุญแจดอกไหน หน่วยอะไร | คนดูแลระบบ |
| `series.json` | ชุดสถิติที่เลือกติดตาม | คุณ (บันทึกจากหน้าเว็บแล้ว commit) |
| `data/catalog.json` | รายชื่อชุดสถิติทั้งหมดที่ค้นได้ | `catalog.py` ทุกวันจันทร์ |
| `data/index.json` | รายการตารางบนหน้าเว็บ เวลาอัปเดตล่าสุด และผลรันรอบล่าสุด | `fetch.py` ทุกวัน |
| `data/<api_id>.json` | ข้อมูลจริงของแต่ละ API พร้อมหน่วย | `fetch.py` ทุกวัน |

**กุญแจของแต่ละแถว (Primary key)** คือ วันที่ + ชื่อชุดข้อมูล หรือ วันที่ + รหัสรายการ ระบบใช้กุญแจนี้จับคู่ข้อมูลใหม่กับข้อมูลเดิม ถ้าวันเดิมชุดเดิมมาอีก ระบบเขียนทับ ไม่เพิ่มแถวใหม่

---

## สิ่งที่ภาพเหล่านี้ไม่ได้แสดง

- คีย์ 1 (BOTLicenseCheck) ไม่มีข้อมูลในระบบ เพราะใช้ค้นบริษัททีละราย ไม่ใช่ข้อมูลที่ทำเป็นตาราง
- รายละเอียดของปุ่มต่างๆ บนหน้าเว็บ
- หน่วยของข้อมูลแต่ละชุด ดูได้ที่หัวข้อ [Units ใน README](../README.md#units)
