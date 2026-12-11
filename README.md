# 六福金價每日收集 + 靜態網頁

每日自動抓取六福珠寶官方金價，存成 JSON，再產生一個純靜態、手機可讀的繁體中文金價頁面，透過 GitHub Pages 發佈。整個流程零第三方 Python 依賴、零 token、零伺服器。

- **網站**：<https://fikitxz.github.io/gold-price/>
- **原始資料**：<https://fikitxz.github.io/gold-price/data/gold_price.json>
- **Repo**：<https://github.com/fikitxz/gold-price>
- **資料來源**：六福珠寶 [官方金價頁](https://www.lukfook.com/tc/page/goldprice) 背後使用的 JSON API
  <https://www.lukfook.com/api/goldprice/page>（HTTP header `lang: tc`）

## 抓什麼資料

API 回傳 `{"status":1,"data":{"record_date":"YYYY-MM-DD H:MM:SS","rmb_buyprice":...,"group":[...]}}`。
本專案擷取：

| API `group` 索引 | 內容 | JSON 欄位 | 價格鍵 |
| --- | --- | --- | --- |
| `group[0]` | 9999/999金（克） | `gold_kei` | `GoldS` 賣出、`GoldB` 買入 |
| `group[1]` | 9999/999金（両） | `gold_tael` | `GoldTS` 賣出、`GoldTB` 買入 |
| `group[3]`（可選） | 投資金（両） | `investment_tael` | `InvestmentTS` 賣出、`InvestmentTB` 買入 |
| `group[7]`（可選） | 9999金粒（両） | `gold_piece_tael` | `GoldPieceTS` 賣出、`GoldPieceTB` 買入 |

`record_date` 是六福 API 回傳的更新時間。去重以**日**為單位：每日第一次抓取一定新增一筆（即使價錢與昨日完全一樣）；同一日內再抓，只有當両、克、投資金、金粒任一賣出或買入價與最新一筆不同，才會追加一筆，價錢冇變就只更新最新一筆的 `last_seen`。同一個 `record_date` 重複抓取亦不會重複新增。陣列依 `record_date` 由舊到新排序，每筆另存 `fetched_at`（本程式首次抓到此價格的 UTC 時間）。

`data/gold_price.json` 範例：

```json
[
  {
    "record_date": "2026-12-10 09:46:35",
    "last_seen": "2026-12-10 20:17:25",
    "fetched_at": "2026-12-10T03:03:48+00:00",
    "gold_kei": { "sell": 1163.8, "buy": 925 },
    "gold_tael": { "sell": 43560, "buy": 34622 },
    "investment_tael": { "sell": 41385, "buy": 34611 },
    "gold_piece_tael": { "sell": 38440, "buy": 34659 }
  }
]
```

## 記錄規則：每日必記一筆，同日價變才追加

- **每日第一筆一定記**：最新一筆的 `record_date` 日期（`YYYY-MM-DD`）與今次不同，無論價錢有冇變都 append 一筆，確保每日至少有一筆紀錄。
- **同一日內價錢有變**：與最新一筆比較，`gold_kei`、`gold_tael`、`investment_tael`、`gold_piece_tael` 任一組的 `sell` 或 `buy` 不同，才 append 一筆。
- **同一日內價錢冇變**：不新增紀錄，只更新最新一筆的 `last_seen`（最後一次確認呢個價仍然有效）；同一日重複抓取幾多次都唔會多一筆。
- **同一個 `record_date`**：重複抓取不會重複新增，只會就地更新該筆。
- **同一日可以有多筆**：只要日內價格變過幾次就會有幾筆；價錢冇變的同日重複抓取不會增加紀錄。
- **`last_seen`**：只在最新一筆係同一日、價格冇變但 `record_date` 有更新時推前；舊資料冇 `last_seen` 時，網頁會退回顯示 `record_date`。
- 2026-12-10 同日四次抓取價格相同，已合併為第一筆，並以 `last_seen: "2026-12-10 20:17:25"` 標示最後確認時間。
- 2026-12-11 有兩筆：12:22:49 的 9999 金粒（両）賣出／買入價與 09:33:39 不同（37,167／33,536 → 36,942／33,312），屬同日價錢有變，按規則保留，因此當時資料共 3 筆。

## 檔案

```
scrape.py                       抓 API、去重、寫 data/gold_price.json（只用標準庫）
build.py                        讀 data/gold_price.json，產生 index.html（inline CSS/SVG，無外部 JS）
index.html                      產生出來的靜態頁（已 commit，方便直接開）
data/gold_price.json            歷史金價資料
.github/workflows/update.yml    GitHub Actions：定時抓取 → commit → 部署 Pages
```

## 本地執行

需要 Python 3.10+，**不需要安裝任何套件**。

```bash
python3 scrape.py     # 抓最新金價，寫入 data/gold_price.json
python3 build.py      # 由 JSON 產生 index.html
python3 -m http.server 8000
# 開啟 http://localhost:8000/
```

`scrape.py` 失敗（網絡、API 格式錯誤、寫檔失敗）會以非零 exit code 結束，並在 stderr 印出清楚的 `[ERROR]` 訊息；連續失敗會自動重試 3 次。同一日價錢與最新一筆相同時不會新增紀錄、也不會重寫檔案，避免無謂 commit；跨日則一定新增當日第一筆。

`build.py` 只讀同目錄的 `data/gold_price.json`，可以自訂參數：

```bash
python3 build.py --data data/gold_price.json --out index.html --recent 30
```

## 自動更新（GitHub Actions）

`.github/workflows/update.yml`：

- **排程**：每小時一次 — `0 * * * *`（UTC，即香港時間每小時整點）。
  原本是每日兩次（`0 2 * * *`、`0 8 * * *` ＝ 10:00 / 16:00 HKT），但 2026-12-10 建立 repo 當日沒有按預期觸發，見下方疑難排解。
  GitHub Actions 的 `schedule` 屬 best-effort，可能延遲 15–60 分鐘甚至漏跑，改為每小時一次可增加捕捉機會；每日第一筆一定記錄，同一日內價錢冇變只更新 `last_seen`，因此多跑不會產生多餘紀錄或 commit。
- **手動**：在 Actions 頁面按 *Run workflow*，或：

  ```bash
  gh workflow run update.yml --repo fikitxz/gold-price
  gh run list --repo fikitxz/gold-price --workflow update.yml
  ```

- 每次執行：`python3 scrape.py` → `python3 build.py` → 有變更才 `git commit` + `git push` → 上傳 artifact → `actions/deploy-pages` 部署。
- 權限：`contents: write`、`pages: write`、`id-token: write`；`concurrency` 設為 `gold-price-pages`，避免多個部署互相覆蓋。

### 定時觸發疑難排解（2026-12-10）

- repo 於 **2026-12-10 03:04 UTC（11:04 HKT）** 建立；當日 `0 2 * * *`（10:00 HKT）在 repo 建立前已經過去，因此不可能有該次排程跑次。
- 第二個 cron `0 8 * * *`（16:00 HKT）在 workflow 已位於預設分支 `main` 數小時後仍未觸發：`gh run list --event schedule` 的 `total_count` 為 0，8 次跑次全部是 `workflow_dispatch`。
- 已排除設定問題：Actions `enabled: true`、`allowed_actions: all`、workflow `state: active`、預設分支為 `main`、非 fork／非 archive／非 disabled、沒有 ruleset／branch protection，而且當日 GitHub 狀態頁沒有 Actions 事故。
- 結論：屬 **GitHub 側 scheduler 對新建 repo 的延遲／未即時註冊**，不是 YAML、權限或分支寫錯。GitHub 官方亦說明 `schedule` 只在預設分支生效、且是 best-effort（高負載時可延遲或漏跑）。對策是把 cron 改為每小時一次增加觸發機會，並保留 `workflow_dispatch` 作即時補抓：

  ```bash
  gh workflow run update.yml --repo fikitxz/gold-price
  ```

GitHub Pages 已設定為 **從 GitHub Actions 部署**（Settings → Pages → Build and deployment → Source: GitHub Actions）。若要在別的 repo 重現，建立 repo 後執行：

```bash
gh api --method POST repos/<owner>/<repo>/pages -f build_type=workflow
```

## 網頁內容

- 9999/999金（両）與（克）的賣出／買入價
- 紀錄時間、最後確認時間、累積紀錄筆數
- 投資金（両）、9999金粒（両）（有資料時顯示）
- 両賣出價 inline SVG 走勢圖（用全部紀錄）
- 最近 30 筆紀錄的歷史表（列出與上一筆的價格變動、最後確認時間，可橫向滑動，手機可讀）
- 頁面列明「每日必記一筆、同日價變才追加」規則
- 純 HTML/CSS/inline SVG，無 CDN、無外部 JavaScript

## 免責聲明

本專案只是自動存檔六福官網公開資料，價格僅供參考，一切以六福珠寶門市及官網公佈為準。請勿將本專案用於商業轉售或任何誤導用途。
