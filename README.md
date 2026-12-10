# 六福金價每日收集 + 靜態網頁

每日自動抓取六福珠寶官方金價，存成 JSON，再產生一個純靜態、手機可讀的繁體中文金價頁面。整個流程零第三方 Python 依賴、零 token、零伺服器。

Repo 已設為 **private**；GitHub Free 不支援私人 repo 的 Pages，因此原本的 GitHub Pages 網站已取消（<https://fikitxz.github.io/gold-price/> 已下線）。`index.html` 仍會每日產生並 commit，可 clone 後在本機開啟。

- **Repo**：<https://github.com/fikitxz/gold-price>（private）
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

`record_date` 是六福自己的更新時間，作為去重鍵：同一 `record_date` 只保留一筆，陣列依 `record_date` 由舊到新排序。每筆另存 `fetched_at`（本程式首次抓到此價格的 UTC 時間）。

`data/gold_price.json` 範例：

```json
[
  {
    "record_date": "2026-12-10 09:46:35",
    "fetched_at": "2026-12-10T03:03:48+00:00",
    "gold_kei": { "sell": 1163.8, "buy": 925 },
    "gold_tael": { "sell": 43560, "buy": 34622 },
    "investment_tael": { "sell": 41385, "buy": 34611 },
    "gold_piece_tael": { "sell": 38440, "buy": 34659 }
  }
]
```

## 檔案

```
scrape.py                       抓 API、去重、寫 data/gold_price.json（只用標準庫）
build.py                        讀 data/gold_price.json，產生 index.html（inline CSS/SVG，無外部 JS）
index.html                      產生出來的靜態頁（已 commit，方便直接開）
data/gold_price.json            歷史金價資料
.github/workflows/update.yml    GitHub Actions：定時抓取 → commit（不部署 Pages）
```

## 本地執行

需要 Python 3.10+，**不需要安裝任何套件**。

```bash
python3 scrape.py     # 抓最新金價，寫入 data/gold_price.json
python3 build.py      # 由 JSON 產生 index.html
python3 -m http.server 8000
# 開啟 http://localhost:8000/
```

`scrape.py` 失敗（網絡、API 格式錯誤、寫檔失敗）會以非零 exit code 結束，並在 stderr 印出清楚的 `[ERROR]` 訊息；連續失敗會自動重試 3 次。內容沒有變化時不會重寫檔案，避免無謂 commit。

`build.py` 只讀同目錄的 `data/gold_price.json`，可以自訂參數：

```bash
python3 build.py --data data/gold_price.json --out index.html --recent 30
```

## 自動更新（GitHub Actions）

`.github/workflows/update.yml`：

- **排程**：每日兩次 — `0 2 * * *` 與 `0 8 * * *`（UTC）＝ **香港時間每日 10:00 及 16:00**。
  六福下午 4 點左右可能調整金價，因此加開一次；以 `record_date` 去重，價格沒變動就不會新增紀錄、也不會產生 commit。
- **手動**：在 Actions 頁面按 *Run workflow*，或：

  ```bash
  gh workflow run update.yml --repo fikitxz/gold-price
  gh run list --repo fikitxz/gold-price --workflow update.yml
  ```

- 每次執行：`python3 scrape.py` → `python3 build.py` → 有變更才 `git commit` + `git push`。
- 權限：只需 `contents: write`；`concurrency` 設為 `gold-price-data`，避免兩次抓取同時 push 互相覆蓋。
- 由於 repo 已改為 private 且 GitHub Pages 已取消，workflow 不再包含 Pages 部署步驟。

> 如果日後升級 GitHub Pro / Team / Enterprise，想重新啟用 Pages，可以把 `pages: write`、`id-token: write` 權限及 `actions/configure-pages`、`actions/upload-pages-artifact`、`actions/deploy-pages` 步驟加回 `update.yml`，並執行
> `gh api --method POST repos/fikitxz/gold-price/pages -f build_type=workflow`。

## 產生的靜態頁內容（本機開啟）

- 9999/999金（両）與（克）的賣出／買入價
- 六福更新時間、本頁抓取時間、累積紀錄數
- 投資金（両）、9999金粒（両）（有資料時顯示）
- 両賣出價 inline SVG 走勢圖
- 最近 30 筆歷史表（可橫向滑動，手機可讀）
- 純 HTML/CSS/inline SVG，無 CDN、無外部 JavaScript

## 免責聲明

本專案只是自動存檔六福官網公開資料，價格僅供參考，一切以六福珠寶門市及官網公佈為準。請勿將本專案用於商業轉售或任何誤導用途。
