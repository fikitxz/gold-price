#!/usr/bin/env python3
"""抓取六福珠寶官方金價 API，寫入 data/gold_price.json。

只用 Python 標準庫（urllib），零第三方依賴。

資料來源：
    https://www.lukfook.com/api/goldprice/page
    HTTP header: lang: tc

輸出格式（array，依 record_date 由舊到新排序；每筆代表一日的第一筆，
或同一日內價格有變動時的追加紀錄）：
    [
      {
        "record_date": "YYYY-MM-DD HH:MM:SS",   # 六福 API 的更新時間，亦係每日去重鍵
        "last_seen": "YYYY-MM-DD HH:MM:SS",     # 最後一次確認仍然係呢個價的時間
        "fetched_at": "YYYY-MM-DDTHH:MM:SS+00:00", # 本程式首次抓到呢個價的時間（UTC）
        "gold_kei":   {"sell": ..., "buy": ...},
        "gold_tael":  {"sell": ..., "buy": ...},
        "investment_tael": {...},   # 可選
        "gold_piece_tael": {...}    # 可選
      }, ...
    ]

去重規則（以「日」為單位）：
  1. 每日第一次抓取一定 append 一筆，就算價錢同昨日完全一樣都照記。
  2. 最新一筆係同一日（record_date 的 YYYY-MM-DD 相同）：
     - 両／克／投資金／金粒任一賣出或買入價有變 → append 一筆。
     - 價格完全一樣 → 唔 append，只把最新一筆的 last_seen 更新為今次 record_date。
  3. 同一個 record_date 重複抓取亦不會重複新增（只會就地更新該筆）。

失敗時以非零 exit code 結束，並在 stderr 印出清楚錯誤。
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API_URL = "https://www.lukfook.com/api/goldprice/page"
HTTP_HEADERS = {
    "lang": "tc",
    "Accept": "application/json, text/plain, */*",
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 gold-price-bot/1.0"
    ),
}
TIMEOUT_SECONDS = 30
RETRIES = 3

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "gold_price.json"

# 六福 API 的 group 索引
GROUP_GOLD_KEI = 0        # 9999/999金（克）GoldS 賣出 / GoldB 買入
GROUP_GOLD_TAEL = 1       # 9999/999金（両）GoldTS 賣出 / GoldTB 買入
GROUP_INVESTMENT_TAEL = 3 # 投資金（両）InvestmentTS / TB / TT
GROUP_GOLD_PIECE_TAEL = 7 # 9999金粒（両）GoldPieceTS / TB / TT


class ScrapeError(RuntimeError):
    """可預期的抓取／解析錯誤。"""


def log(message: str) -> None:
    print(message, flush=True)


def http_get(url: str) -> dict:
    """GET JSON，失敗自動重試，最終失敗時拋出 ScrapeError。"""
    last_error: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        request = urllib.request.Request(url, headers=HTTP_HEADERS, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                status = response.status
                raw = response.read()
            if status != 200:
                raise ScrapeError(f"HTTP {status}")
            if not raw:
                raise ScrapeError("回應內容為空")
            try:
                return json.loads(raw.decode("utf-8"))
            except UnicodeDecodeError as exc:
                raise ScrapeError(f"回應不是 UTF-8：{exc}") from exc
            except json.JSONDecodeError as exc:
                preview = raw[:200].decode("utf-8", "replace")
                raise ScrapeError(f"回應不是合法 JSON：{exc}；開頭：{preview!r}") from exc
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, ScrapeError) as exc:
            last_error = exc
            if attempt < RETRIES:
                wait = attempt * 3
                log(f"[WARN] 第 {attempt}/{RETRIES} 次抓取失敗（{exc}），{wait} 秒後重試…")
                time.sleep(wait)
    raise ScrapeError(f"連續 {RETRIES} 次抓取 {url} 失敗：{last_error}")


def normalize_record_date(value: object) -> str:
    """驗證並正規化 record_date（補零），同時作為排序與去重鍵。"""
    if not isinstance(value, str) or not value.strip():
        raise ScrapeError(f"record_date 缺失或格式錯誤：{value!r}")
    text = value.strip()
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    except ValueError as exc:
        raise ScrapeError(f"record_date 無法解析：{text!r}（{exc}）") from exc
    return parsed.strftime("%Y-%m-%d %H:%M:%S")


def pick_price(group: list, index: int, keys: tuple[str, ...], label: str) -> dict:
    """從 group[index] 取出賣出／買入價格。"""
    if index >= len(group) or not isinstance(group[index], dict):
        raise ScrapeError(f"API 回傳缺少 {label}（group[{index}]）")
    row = group[index]
    result: dict[str, float] = {}
    for target, key in zip(("sell", "buy"), keys):
        value = row.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ScrapeError(f"{label} 的 {key} 不是數字：{value!r}")
        result[target] = value
    return result


def parse_payload(payload: dict) -> dict:
    """把 API payload 轉成單筆金價紀錄。"""
    if not isinstance(payload, dict):
        raise ScrapeError("API 回應最外層不是 object")
    if payload.get("status") != 1:
        raise ScrapeError(f"API status 不是 1：{payload.get('status')!r}")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ScrapeError("API 回應缺少 data object")
    group = data.get("group")
    if not isinstance(group, list) or not group:
        raise ScrapeError("API 回應缺少 data.group array")

    record_date = normalize_record_date(data.get("record_date"))
    entry: dict = {
        "record_date": record_date,
        "last_seen": record_date,
        "fetched_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "gold_kei": pick_price(
            group, GROUP_GOLD_KEI, ("GoldS", "GoldB"), "9999/999金（克）"
        ),
        "gold_tael": pick_price(
            group, GROUP_GOLD_TAEL, ("GoldTS", "GoldTB"), "9999/999金（両）"
        ),
    }
    # 以下兩組是「可選」資料，缺少時不應讓整次抓取失敗。
    for field, index, keys, label in (
        ("investment_tael", GROUP_INVESTMENT_TAEL, ("InvestmentTS", "InvestmentTB"), "投資金（両）"),
        ("gold_piece_tael", GROUP_GOLD_PIECE_TAEL, ("GoldPieceTS", "GoldPieceTB"), "9999金粒（両）"),
    ):
        try:
            entry[field] = pick_price(group, index, keys, label)
        except ScrapeError as exc:
            log(f"[WARN] 略過可選資料：{exc}")
    return entry


def load_existing(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as handle:
            records = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ScrapeError(f"讀取既有資料 {path} 失敗：{exc}") from exc
    if not isinstance(records, list):
        raise ScrapeError(f"既有資料 {path} 不是 array")
    return [record for record in records if isinstance(record, dict) and record.get("record_date")]


PRICE_FIELDS = ("gold_kei", "gold_tael", "investment_tael", "gold_piece_tael")


def drop_trade_prices(records: list[dict]) -> None:
    """移除舊資料中的換貨價（用戶已取消顯示及收集換貨）。"""
    for record in records:
        for field in PRICE_FIELDS:
            row = record.get(field)
            if isinstance(row, dict):
                row.pop("trade", None)


def price_pairs(record: dict) -> dict[str, tuple]:
    """取出四組價格的 (sell, buy)；缺欄位或不是數字者略過。"""
    pairs: dict[str, tuple] = {}
    for field in PRICE_FIELDS:
        row = record.get(field)
        if not isinstance(row, dict):
            continue
        sell, buy = row.get("sell"), row.get("buy")
        if (
            isinstance(sell, (int, float))
            and not isinstance(sell, bool)
            and isinstance(buy, (int, float))
            and not isinstance(buy, bool)
        ):
            pairs[field] = (sell, buy)
    return pairs


def prices_differ(older: dict, newer: dict) -> bool:
    """兩筆紀錄有任何一組重疊價格的賣出或買入不同，即算價格有變動。"""
    older_pairs = price_pairs(older)
    newer_pairs = price_pairs(newer)
    for field in older_pairs.keys() & newer_pairs.keys():
        if older_pairs[field] != newer_pairs[field]:
            return True
    return False


def last_seen(record: dict) -> str:
    """最後確認時間；舊資料未有 last_seen 時退回 record_date。"""
    value = record.get("last_seen")
    if isinstance(value, str) and value:
        try:
            return normalize_record_date(value)
        except ScrapeError:
            pass
    return record["record_date"]


def record_day(record: dict) -> str:
    """由 record_date 取 YYYY-MM-DD，作為「每日一筆」的去重鍵。"""
    return record["record_date"][:10]


def merge_record(records: list[dict], entry: dict) -> str:
    """按「日」去重：每日第一筆必記，同日價變才追加，同日價同只更新 last_seen。

    回傳 new / seen / updated / unchanged：
      new       新一日首筆（價錢有冇變都記），或同日價格有變，已 append
      seen      最新一筆係同一日、價格冇變，只把 last_seen 推前
      updated   同一 record_date 的資料有變，已覆寫該筆
      unchanged 完全冇變，唔使寫檔
    """
    records.sort(key=lambda record: record["record_date"])
    by_date = {record["record_date"]: index for index, record in enumerate(records)}
    if entry["record_date"] in by_date:
        # 同一個 record_date 抽幾多次都只保留一筆；保留首次抓取時間。
        index = by_date[entry["record_date"]]
        existing = records[index]
        merged = dict(entry)
        merged["fetched_at"] = existing.get("fetched_at") or entry["fetched_at"]
        merged["last_seen"] = max(last_seen(existing), entry["record_date"])
        if merged == existing:
            return "unchanged"
        records[index] = merged
        return "updated"

    if not records:
        records.append(entry)
        return "new"

    latest = records[-1]
    if record_day(latest) == record_day(entry):
        if not prices_differ(latest, entry):
            # 同一日價錢同最新一筆完全一樣：唔加新紀錄，只更新最後確認時間。
            if entry["record_date"] > last_seen(latest):
                latest["last_seen"] = entry["record_date"]
                return "seen"
            return "unchanged"
        # 同一日但價錢有變：照樣 append。
    # 最新一筆係前一日或更早：每日第一筆，無論價錢有冇變都 append。
    records.append(entry)
    records.sort(key=lambda record: record["record_date"])
    return "new"


def write_json_atomic(path: Path, records: list[dict]) -> bool:
    """內容有變才寫入；回傳是否有變更。"""
    text = json.dumps(records, ensure_ascii=False, indent=2) + "\n"
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == text:
                return False
        except OSError as exc:
            raise ScrapeError(f"讀取 {path} 失敗：{exc}") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    try:
        tmp_path.write_text(text, encoding="utf-8")
        os.replace(tmp_path, path)
    except OSError as exc:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise ScrapeError(f"寫入 {path} 失敗：{exc}") from exc
    return True


def main() -> int:
    try:
        log(f"抓取 {API_URL} …")
        payload = http_get(API_URL)
        entry = parse_payload(payload)
        log(
            "六福更新時間 {record_date}｜9999/999金（両）賣出 {tael_sell}、"
            "（克）賣出 {kei_sell}".format(
                record_date=entry["record_date"],
                tael_sell=entry["gold_tael"]["sell"],
                kei_sell=entry["gold_kei"]["sell"],
            )
        )

        records = load_existing(DATA_FILE)
        drop_trade_prices(records)
        state = merge_record(records, entry)
        changed = write_json_atomic(DATA_FILE, records)
        total = len(records)
        if state == "new":
            log(f"新增一筆紀錄（每日首筆或同日價錢有變動）；共 {total} 筆。")
        elif state == "seen":
            log(f"同日價錢與最新一筆相同，只更新 last_seen；共 {total} 筆。")
        elif state == "updated":
            log(f"同一 record_date 的資料有更新；共 {total} 筆。")
        else:
            log(f"紀錄完全冇變，未新增；共 {total} 筆。")
        log(f"{'已寫入' if changed else '內容無變更，未改動'} {DATA_FILE}")
        return 0
    except ScrapeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr, flush=True)
        return 1
    except Exception as exc:  # 未預期錯誤也要有清楚訊息＋非零 exit code
        print(f"[ERROR] 未預期錯誤：{type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
