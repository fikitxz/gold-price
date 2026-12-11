#!/usr/bin/env python3
"""由 data/gold_price.json 產生純靜態 index.html（零第三方依賴、無 CDN、無外部 JS）。

用法：
    python3 build.py
    python3 build.py --data data/gold_price.json --out index.html --recent 30
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATA = BASE_DIR / "data" / "gold_price.json"
DEFAULT_OUT = BASE_DIR / "index.html"
DEFAULT_RECENT = 30


def fmt_price(value: object) -> str:
    """價格格式化：整數加千分位，一位小數照原樣。"""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return "—"
    if float(value).is_integer():
        return f"{int(value):,}"
    return f"{value:,.1f}"


def fmt_date(record_date: str) -> str:
    """record_date -> 2026-12-10 09:46。"""
    return record_date[:16] if len(record_date) >= 16 else record_date


def record_last_seen(record: dict) -> str:
    """最後確認時間；舊資料未有 last_seen 時退回 record_date。"""
    value = record.get("last_seen")
    if isinstance(value, str) and value:
        return value
    return record["record_date"]


PRICE_LABELS = (
    ("gold_tael", "両"),
    ("gold_kei", "克"),
    ("investment_tael", "投資金"),
    ("gold_piece_tael", "金粒"),
)


def changed_labels(previous: dict | None, record: dict) -> str:
    """同上一筆比較，列出邊一組價格有變動。"""
    if previous is None:
        return "—"
    labels = []
    for field, label in PRICE_LABELS:
        before = previous.get(field) or {}
        after = record.get(field) or {}
        for key in ("sell", "buy"):
            if key in before and key in after and before[key] != after[key]:
                labels.append(label)
                break
    return "、".join(labels) if labels else "—"


def price_rows(latest: dict) -> str:
    """最新價格卡片。"""
    gold_tael = latest.get("gold_tael") or {}
    gold_kei = latest.get("gold_kei") or {}
    cards = [
        ("9999/999金（両）", "以両計價", gold_tael, "card--tael"),
        ("9999/999金（克）", "以克計價", gold_kei, "card--kei"),
    ]
    optional = [
        ("投資金（両）", "Investment", latest.get("investment_tael") or {}),
        ("9999金粒（両）", "Gold Piece", latest.get("gold_piece_tael") or {}),
    ]
    parts = ['<div class="cards">']
    for title, subtitle, row, css_class in cards:
        parts.append(
            f"""
      <article class="card {css_class}">
        <header class="card__head">
          <h2>{html.escape(title)}</h2>
          <span>{html.escape(subtitle)}</span>
        </header>
        <dl class="prices">
          <div class="price price--sell"><dt>賣出</dt><dd><span class="cur">HK$</span>{fmt_price(row.get("sell"))}</dd></div>
          <div class="price"><dt>買入</dt><dd><span class="cur">HK$</span>{fmt_price(row.get("buy"))}</dd></div>
        </dl>
      </article>"""
        )
    parts.append("</div>")
    optional_cards = []
    for title, subtitle, row in optional:
        if not row:
            continue
        optional_cards.append(
            f"""
      <article class="mini-card">
        <h3>{html.escape(title)} <small>{html.escape(subtitle)}</small></h3>
        <p><span>賣出</span>HK$ {fmt_price(row.get("sell"))}</p>
        <p><span>買入</span>HK$ {fmt_price(row.get("buy"))}</p>
      </article>"""
        )
    if optional_cards:
        parts.append('<div class="mini-cards">' + "".join(optional_cards) + "</div>")
    return "".join(parts)


def sparkline(records: list[dict], width: int = 760, height: int = 210) -> str:
    """以 inline SVG 畫 9999/999金（両）賣出價走勢。"""
    points = []
    for record in records:
        value = (record.get("gold_tael") or {}).get("sell")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            points.append((record["record_date"], float(value)))
    if not points:
        return '<p class="empty">暫無足夠數據繪製走勢。</p>'

    pad_left, pad_right, pad_top, pad_bottom = 14, 14, 26, 34
    plot_w = width - pad_left - pad_right
    plot_h = height - pad_top - pad_bottom
    values = [value for _, value in points]
    low, high = min(values), max(values)
    span = high - low
    n = len(points)

    def x_at(index: int) -> float:
        if n == 1:
            return pad_left + plot_w / 2
        return pad_left + plot_w * index / (n - 1)

    def y_at(value: float) -> float:
        if span == 0:
            return pad_top + plot_h / 2
        return pad_top + plot_h * (1 - (value - low) / span)

    coords = [(x_at(i), y_at(v)) for i, (_, v) in enumerate(points)]
    polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    area = (
        f"M {coords[0][0]:.1f} {pad_top + plot_h:.1f} "
        + " ".join(f"L {x:.1f} {y:.1f}" for x, y in coords)
        + f" L {coords[-1][0]:.1f} {pad_top + plot_h:.1f} Z"
    )
    last_x, last_y = coords[-1]
    first_label = fmt_date(points[0][0])[:10]
    last_label = fmt_date(points[-1][0])[:10]
    mid_label = fmt_date(points[n // 2][0])[:10]

    return f"""
    <figure class="chart">
      <svg viewBox="0 0 {width} {height}" role="img" aria-label="9999/999金（両）賣出價走勢，共 {n} 筆紀錄" preserveAspectRatio="xMidYMid meet">
        <defs>
          <linearGradient id="goldFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#c9992e" stop-opacity="0.34"/>
            <stop offset="100%" stop-color="#c9992e" stop-opacity="0.02"/>
          </linearGradient>
        </defs>
        <line x1="{pad_left}" y1="{pad_top}" x2="{width - pad_right}" y2="{pad_top}" class="grid"/>
        <line x1="{pad_left}" y1="{pad_top + plot_h / 2:.1f}" x2="{width - pad_right}" y2="{pad_top + plot_h / 2:.1f}" class="grid"/>
        <line x1="{pad_left}" y1="{pad_top + plot_h}" x2="{width - pad_right}" y2="{pad_top + plot_h}" class="grid"/>
        <path d="{area}" fill="url(#goldFill)"/>
        <polyline points="{polyline}" class="line"/>
        <circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="4.5" class="dot"/>
        <text x="{pad_left}" y="{pad_top - 8}" class="axis-label">高 HK$ {fmt_price(high)}</text>
        <text x="{pad_left}" y="{pad_top + plot_h + 22}" class="axis-label">{html.escape(first_label)}</text>
        <text x="{width / 2:.1f}" y="{pad_top + plot_h + 22}" class="axis-label" text-anchor="middle">{html.escape(mid_label)}</text>
        <text x="{width - pad_right}" y="{pad_top + plot_h + 22}" class="axis-label" text-anchor="end">{html.escape(last_label)}</text>
        <text x="{width - pad_right}" y="{pad_top - 8}" class="axis-label" text-anchor="end">低 HK$ {fmt_price(low)}</text>
      </svg>
      <figcaption>9999/999金（両）賣出價走勢（共 {n} 筆紀錄）</figcaption>
    </figure>"""


def history_table(records: list[dict], recent: int) -> str:
    """最近 N 筆紀錄（新到舊）。"""
    selected = records[-recent:]
    start = len(records) - len(selected)
    body = []
    for offset, record in enumerate(selected):
        tael = record.get("gold_tael") or {}
        kei = record.get("gold_kei") or {}
        previous = records[start + offset - 1] if start + offset > 0 else None
        body.append(
            f"""
        <tr>
          <th scope="row">{html.escape(fmt_date(record["record_date"]))}</th>
          <td class="changed">{html.escape(changed_labels(previous, record))}</td>
          <td>{fmt_price(tael.get("sell"))}</td>
          <td>{fmt_price(tael.get("buy"))}</td>
          <td>{fmt_price(kei.get("sell"))}</td>
          <td>{fmt_price(kei.get("buy"))}</td>
          <td class="confirmed">{html.escape(fmt_date(record_last_seen(record)))}</td>
        </tr>"""
        )
    body.reverse()
    return f"""
      <div class="table-wrap">
        <table>
          <caption>最近 {min(recent, len(records))} 筆紀錄（依紀錄時間，新到舊）</caption>
          <thead>
            <tr>
              <th scope="col">紀錄時間</th>
              <th scope="col">較上一筆變動</th>
              <th scope="col">両 賣出</th>
              <th scope="col">両 買入</th>
              <th scope="col">克 賣出</th>
              <th scope="col">克 買入</th>
              <th scope="col">最後確認</th>
            </tr>
          </thead>
          <tbody>{"".join(body)}
          </tbody>
        </table>
      </div>"""


def render_html(records: list[dict], recent: int) -> str:
    latest = records[-1]
    changed_at = fmt_date(latest["record_date"])
    confirmed_at = fmt_date(record_last_seen(latest))
    total = len(records)
    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>六福金價｜每日記錄</title>
<meta name="description" content="六福珠寶 9999/999 金價每日自動收集：每日首次抓取必記一筆，同日價錢有變才追加，含両與克的賣出、買入價及走勢。">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22%3E%3Ctext y=%22.9em%22 font-size=%2290%22%3E%F0%9F%AA%99%3C/text%3E%3C/svg%3E">
<style>
  :root {{
    --gold: #b8860b;
    --gold-deep: #7a5600;
    --gold-soft: #f6edd8;
    --ink: #1f2328;
    --muted: #6a6f76;
    --line: #e6e1d6;
    --bg: #fbfaf7;
    --card: #ffffff;
    --radius: 16px;
    --shadow: 0 1px 2px rgba(31, 35, 40, .05), 0 10px 28px rgba(122, 86, 0, .07);
  }}
  * {{ box-sizing: border-box; }}
  html {{ -webkit-text-size-adjust: 100%; }}
  body {{
    margin: 0;
    background: radial-gradient(1200px 480px at 50% -180px, #f3e6c4 0%, var(--bg) 62%) no-repeat, var(--bg);
    color: var(--ink);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang TC", "Noto Sans TC", "Microsoft JhengHei", sans-serif;
    line-height: 1.55;
  }}
  .wrap {{ width: min(1040px, 100% - 32px); margin: 0 auto; padding: 36px 0 56px; }}
  header.hero {{ text-align: center; margin-bottom: 28px; }}
  .kicker {{ display: inline-block; background: var(--gold-soft); color: var(--gold-deep); border: 1px solid #ecd9a8; border-radius: 999px; padding: 4px 14px; font-size: 13px; letter-spacing: .08em; }}
  h1 {{ font-size: clamp(28px, 6vw, 44px); margin: 14px 0 8px; letter-spacing: .02em; }}
  h1 .gold {{ color: var(--gold-deep); }}
  .hero p {{ margin: 0; color: var(--muted); font-size: 15px; }}
  .updated {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 8px 18px; margin-top: 16px; color: var(--muted); font-size: 13.5px; }}
  .updated strong {{ color: var(--ink); font-variant-numeric: tabular-nums; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 16px; }}
  .card {{ background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); padding: 20px 22px 18px; }}
  .card--tael {{ border-top: 4px solid #b8860b; }}
  .card--kei {{ border-top: 4px solid #8a6d3b; }}
  .card__head {{ display: flex; align-items: baseline; justify-content: space-between; gap: 10px; margin-bottom: 14px; }}
  .card__head h2 {{ margin: 0; font-size: 19px; }}
  .card__head span {{ color: var(--muted); font-size: 12.5px; white-space: nowrap; }}
  .prices {{ display: grid; grid-template-columns: 1.3fr 1fr; gap: 10px; margin: 0; }}
  .price {{ background: #fcfaf5; border: 1px solid #f0e9db; border-radius: 12px; padding: 10px 12px; min-width: 0; }}
  .price--sell {{ background: #fdf5e0; border-color: #efdfb5; }}
  .price dt {{ color: var(--muted); font-size: 12.5px; margin-bottom: 2px; }}
  .price dd {{ margin: 0; font-weight: 700; font-size: clamp(17px, 2.4vw, 22px); font-variant-numeric: tabular-nums; white-space: nowrap; }}
  .price--sell dd {{ color: var(--gold-deep); }}
  .cur {{ font-size: 12px; font-weight: 600; color: var(--muted); margin-right: 2px; }}
  .mini-cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; margin-top: 14px; }}
  .mini-card {{ background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px; box-shadow: 0 1px 2px rgba(31,35,40,.04); }}
  .mini-card h3 {{ margin: 0 0 8px; font-size: 15px; }}
  .mini-card h3 small {{ color: var(--muted); font-weight: 400; margin-left: 4px; }}
  .mini-card p {{ display: flex; justify-content: space-between; gap: 12px; margin: 4px 0; font-size: 14px; font-variant-numeric: tabular-nums; }}
  .mini-card p span {{ color: var(--muted); }}
  section {{ margin-top: 30px; }}
  section > h2 {{ font-size: 20px; margin: 0 0 12px; }}
  .rule {{ margin: 0; background: var(--gold-soft); border: 1px solid #ecd9a8; border-radius: var(--radius); padding: 14px 18px; color: #5b4a20; font-size: 14px; }}
  .rule b {{ color: var(--gold-deep); }}
  .chart {{ margin: 0; background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); padding: 16px 14px 12px; }}
  .chart svg {{ display: block; width: 100%; height: auto; overflow: visible; }}
  .chart .grid {{ stroke: #eee7d8; stroke-width: 1; stroke-dasharray: 3 4; }}
  .chart .line {{ fill: none; stroke: #b8860b; stroke-width: 2.5; stroke-linejoin: round; stroke-linecap: round; }}
  .chart .dot {{ fill: #b8860b; stroke: #fff; stroke-width: 2; }}
  .chart .axis-label {{ fill: #8a8171; font-size: 11px; font-family: inherit; }}
  .chart figcaption {{ color: var(--muted); font-size: 12.5px; text-align: center; margin-top: 6px; }}
  .table-wrap {{ overflow-x: auto; background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14px; min-width: 760px; font-variant-numeric: tabular-nums; }}
  caption {{ text-align: left; color: var(--muted); font-size: 13px; padding: 14px 16px 0; }}
  thead th {{ text-align: right; color: var(--muted); font-weight: 600; font-size: 12.5px; white-space: nowrap; padding: 12px 14px; border-bottom: 1px solid var(--line); }}
  thead th:first-child, tbody th {{ text-align: left; }}
  tbody th {{ font-weight: 600; white-space: nowrap; padding: 11px 16px; border-bottom: 1px solid #f2eee5; }}
  tbody td {{ text-align: right; padding: 11px 14px; border-bottom: 1px solid #f2eee5; }}
  tbody tr:last-child th, tbody tr:last-child td {{ border-bottom: 0; }}
  tbody tr:nth-child(even) {{ background: #fdfcf8; }}
  td.confirmed {{ color: var(--muted); white-space: nowrap; }}
  td.changed {{ color: var(--muted); font-size: 12.5px; white-space: nowrap; }}
  .empty {{ color: var(--muted); text-align: center; padding: 28px; }}
  footer {{ margin-top: 34px; padding-top: 18px; border-top: 1px solid var(--line); color: var(--muted); font-size: 12.5px; text-align: center; }}
  footer a {{ color: var(--gold-deep); }}
  @media (max-width: 520px) {{
    .wrap {{ width: calc(100% - 24px); padding-top: 24px; }}
    .prices {{ grid-template-columns: 1fr 1fr; gap: 8px; }}
    .price {{ padding: 9px 8px; }}
    .price dd {{ font-size: 16px; }}
    .cur {{ display: block; margin: 0; }}
    .card {{ padding: 16px 14px; }}
    thead th, tbody td {{ padding-left: 10px; padding-right: 10px; }}
  }}
</style>
</head>
<body>
<main class="wrap">
  <header class="hero">
    <span class="kicker">每日必記一筆・同日價變才追加・免責聲明見頁尾</span>
    <h1><span class="gold">六福</span>金價</h1>
    <p>9999 / 999 黃金買賣價（両及克），資料取自六福珠寶官網；每日首次抓取一定記一筆，同日價錢有變才再追加。</p>
    <div class="updated">
      <span>最新紀錄：<strong>{html.escape(changed_at)}</strong></span>
      <span>最後確認：<strong>{html.escape(confirmed_at)}</strong></span>
      <span>累積 <strong>{total}</strong> 筆紀錄</span>
    </div>
  </header>

  <section aria-labelledby="latest-title">
    <h2 id="latest-title" class="visually-hidden" hidden>最新金價</h2>
    {price_rows(latest)}
  </section>

  <section aria-labelledby="chart-title">
    <h2 id="chart-title">両價走勢</h2>
    {sparkline(records)}
  </section>

  <section aria-labelledby="rule-title">
    <h2 id="rule-title">記錄規則</h2>
    <p class="rule">每日第一次抓取一定新增一筆紀錄，就算價錢同昨日完全一樣都會記。同一日內再抓，會比對 <b>両、克、投資金、金粒</b> 的賣出及買入價：
    <b>任何一項與最新一筆不同</b>才追加一筆；<b>價錢完全冇變</b>就唔會新增，只更新最新一筆的「最後確認」時間。
    同一個紀錄時間重複抓取亦唔會重複記錄。</p>
  </section>

  <section aria-labelledby="history-title">
    <h2 id="history-title">歷史紀錄</h2>
    {history_table(records, recent)}
  </section>

  <footer>
    <p>資料來源：<a href="https://www.lukfook.com/tc/page/goldprice" rel="noopener noreferrer">六福珠寶官方金價頁</a>。
    本頁為自動存檔，價格僅供參考，一切以六福珠寶門市及官網公佈為準。</p>
    <p>每日首次抓取必記一筆；同日價錢有變才追加，價錢不變只更新「最後確認」時間。由 GitHub Actions 自動抓取及產生靜態頁面；最新紀錄：{html.escape(changed_at)}。</p>
  </footer>
</main>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="由金價 JSON 產生靜態 index.html")
    parser.add_argument("--data", default=str(DEFAULT_DATA), help="輸入 JSON 路徑")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="輸出 HTML 路徑")
    parser.add_argument("--recent", type=int, default=DEFAULT_RECENT, help="歷史表筆數")
    args = parser.parse_args()

    data_path = Path(args.data)
    out_path = Path(args.out)
    try:
        records = json.loads(data_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"[ERROR] 找不到資料檔：{data_path}，請先執行 python3 scrape.py", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"[ERROR] 資料檔不是合法 JSON：{data_path}：{exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"[ERROR] 讀取 {data_path} 失敗：{exc}", file=sys.stderr)
        return 1

    if not isinstance(records, list) or not records:
        print(f"[ERROR] 資料檔 {data_path} 是空的或不是 array", file=sys.stderr)
        return 1
    records = [
        record
        for record in records
        if isinstance(record, dict) and isinstance(record.get("record_date"), str)
    ]
    if not records:
        print(f"[ERROR] 資料檔 {data_path} 沒有可用紀錄", file=sys.stderr)
        return 1
    records.sort(key=lambda record: record["record_date"])
    recent = max(1, args.recent)

    content = render_html(records, recent)
    try:
        if out_path.exists() and out_path.read_text(encoding="utf-8") == content:
            print(f"內容無變更，未改動 {out_path}")
            return 0
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(content, encoding="utf-8")
    except OSError as exc:
        print(f"[ERROR] 寫入 {out_path} 失敗：{exc}", file=sys.stderr)
        return 1

    latest = records[-1]
    print(f"已產生 {out_path}（{len(records)} 筆紀錄，最新 {latest['record_date']}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
