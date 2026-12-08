#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
抓取「有知有行 · 知行温度计」(https://youzhiyouxing.cn/data) 的最新温度数据。

数据来源说明：
  该页面由 Phoenix LiveView 服务端渲染，温度数值直接内嵌在 HTML 中，
  无需逆向 API，直接解析 HTML 即可；无登录、无 Cookie 依赖。

每次运行产出：
  data/市场温度.csv   —— 市场快照（按数据时间去重，一行一次真实更新）
  data/指数温度.csv   —— 指数温度长表（按 数据时间+指数代码 去重）
  data/runs.csv       —— 抓取运行日志（每次运行一行，用于确认定时任务健康）
  data/latest.json    —— 最新一次解析结果（供汇总/看板使用）
  data/raw/last.html  —— 最近一次原始页面（解析失败时用于排查）
"""

import csv
import gzip
import io
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone, timedelta

URL = "https://youzhiyouxing.cn/data"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
RAW = os.path.join(DATA, "raw")
TZ = timezone(timedelta(hours=8))


def now_cn():
    return datetime.now(TZ)


def fetch(url=URL, timeout=25):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Accept-Encoding": "gzip",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        enc = (r.headers.get("Content-Encoding") or "").lower()
        if "gzip" in enc:
            raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
        return raw.decode("utf-8", errors="replace")


def fetch_with_retry(url=URL, timeout=25, attempts=3):
    """网络抖动/DNS 瞬时失败时重试；退避 2s、4s。"""
    last = None
    for i in range(attempts):
        try:
            return fetch(url, timeout)
        except Exception as e:
            last = e
            if i < attempts - 1:
                time.sleep(2 * (2 ** i))
    raise last


def clean(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()


def parse(html):
    out = {"source": URL, "captured_at": now_cn().strftime("%Y-%m-%d %H:%M:%S")}

    m = re.search(r"温度更新时间：\s*(\d{4})年(\d{1,2})月(\d{1,2})日\s*(\d{1,2}:\d{2})", html)
    if not m:
        raise ValueError("未找到「温度更新时间」")
    out["data_time"] = "%04d-%02d-%02d %s" % (
        int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4))

    # 全市场温度 + 温带 + 趋势
    m = re.search(
        r'tw-text-\[40px\][^>]*>\s*(\d+)°\s*</div>\s*<div[^>]*class="tw-text-14"[^>]*>\s*'
        r'<div[^>]*>([^<]+)</div>\s*<div[^>]*>([^<]+)</div>', html)
    if not m:
        raise ValueError("未找到「全市场温度」数值")
    out["market_temp"] = int(m.group(1))
    out["market_zone"] = m.group(2).strip()
    out["market_trend"] = m.group(3).strip()

    # 三档概率表
    zones = {}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html, flags=re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S)
        if len(cells) >= 3:
            name = clean(cells[0])
            if name in ("低估", "中估", "高估"):
                zones[name] = {"prob": clean(cells[1]), "win5y": clean(cells[2])}
    out["zones"] = zones

    # 指数观察
    indices = []
    for tr in re.findall(r'<tr class="tw-cursor-pointer[^"]*"[^>]*>(.*?)</tr>', html, flags=re.S):
        cm = re.search(r'href="/data/indices/([A-Za-z0-9.\-]+)"', tr)
        if not cm:
            continue
        code = cm.group(1)
        nm = re.search(r'tw-leading-snug">\s*([^<]+?)\s*</span>', tr)
        name = clean(nm.group(1)) if nm else code

        cells = [clean(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)]
        # cells: [名称+代码, 温度, 内在收益率, 股息率]
        tcell = cells[1] if len(cells) > 1 else ""
        tm = re.search(r"(\d+)\s*°", tcell)
        temp = int(tm.group(1)) if tm else None
        earn = cells[2] if len(cells) > 2 else "--"
        div = cells[3] if len(cells) > 3 else "--"
        earn = earn or "--"
        div = div or "--"
        indices.append({"code": code, "name": name, "temp": temp,
                        "earnings_yield": earn, "dividend_yield": div})
    out["indices"] = indices

    # 债市温度 + 十年期国债
    bm = re.search(r"债市温度\s*<span[^>]*>\s*(\d+)°", html)
    out["bond_temp"] = int(bm.group(1)) if bm else None
    ym = re.search(r"10年期国债到期收益率\s*<span[^>]*>(.*?)</span>\s*</li>|<p>\s*10年期国债到期收益率\s*<span[^>]*>(.*?)</span>", html, flags=re.S)
    yield_val, yield_date = "--", "--"
    seg = html[bm.start():bm.start() + 1200] if bm else ""
    mm = re.search(r"([\d.]+\s*%)", clean(seg))
    if mm:
        yield_val = mm.group(1).replace(" ", "")
    md = re.search(r"<label[^>]*>\s*(\d{4}年\d{1,2}月\d{1,2}日)\s*</label>", seg)
    if md:
        yield_date = md.group(1)
    out["bond_yield"] = yield_val
    out["bond_date"] = yield_date
    return out


def read_last_row(path):
    if not os.path.exists(path):
        return None
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return rows[-1] if rows else None


def append_rows(path, fieldnames, rows):
    new_file = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        if new_file:
            w.writeheader()
        for r in rows:
            w.writerow(r)


MKT_FIELDS = ["data_time", "market_temp", "market_zone", "market_trend",
              "low_prob", "mid_prob", "high_prob", "bond_temp", "bond_yield",
              "bond_date", "captured_at"]
IDX_FIELDS = ["data_time", "code", "name", "temp", "earnings_yield",
              "dividend_yield", "captured_at"]
RUN_FIELDS = ["run_at", "status", "data_time", "changed", "market_temp", "note"]


def main():
    os.makedirs(DATA, exist_ok=True)
    os.makedirs(RAW, exist_ok=True)
    run_at = now_cn().strftime("%Y-%m-%d %H:%M:%S")
    market_csv = os.path.join(DATA, "市场温度.csv")
    idx_csv = os.path.join(DATA, "指数温度.csv")
    runs_csv = os.path.join(DATA, "runs.csv")

    try:
        html = fetch_with_retry()
    except Exception as e:
        append_rows(runs_csv, RUN_FIELDS, [{
            "run_at": run_at, "status": "fetch_error", "data_time": "",
            "changed": "0", "market_temp": "", "note": str(e)[:120]}])
        print("FETCH_ERROR:", e)
        return 1

    with open(os.path.join(RAW, "last.html"), "w", encoding="utf-8") as f:
        f.write(html)

    try:
        d = parse(html)
    except Exception as e:
        append_rows(runs_csv, RUN_FIELDS, [{
            "run_at": run_at, "status": "parse_error", "data_time": "",
            "changed": "0", "market_temp": "", "note": str(e)[:120]}])
        print("PARSE_ERROR:", e)
        return 2

    # 上一次市场快照
    last = read_last_row(market_csv)
    changed = 1 if (not last or last.get("data_time") != d["data_time"]
                    or last.get("market_temp") != str(d["market_temp"])) else 0

    z = d.get("zones", {})
    if changed:
        append_rows(market_csv, MKT_FIELDS, [{
            "data_time": d["data_time"],
            "market_temp": d["market_temp"],
            "market_zone": d["market_zone"],
            "market_trend": d["market_trend"],
            "low_prob": z.get("低估", {}).get("prob", ""),
            "mid_prob": z.get("中估", {}).get("prob", ""),
            "high_prob": z.get("高估", {}).get("prob", ""),
            "bond_temp": d.get("bond_temp", ""),
            "bond_yield": d.get("bond_yield", ""),
            "bond_date": d.get("bond_date", ""),
            "captured_at": run_at,
        }])

    # 指数：同一次数据时间只写一次
    seen = set()
    if os.path.exists(idx_csv):
        with open(idx_csv, newline="", encoding="utf-8-sig") as f:
            seen = {(r["data_time"], r["code"]) for r in csv.DictReader(f)}
    rows = [{
        "data_time": d["data_time"], "code": i["code"], "name": i["name"],
        "temp": i["temp"], "earnings_yield": i["earnings_yield"],
        "dividend_yield": i["dividend_yield"], "captured_at": run_at,
    } for i in d["indices"] if (d["data_time"], i["code"]) not in seen]
    if rows:
        append_rows(idx_csv, IDX_FIELDS, rows)

    d["changed"] = changed
    with open(os.path.join(DATA, "latest.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)

    append_rows(runs_csv, RUN_FIELDS, [{
        "run_at": run_at, "status": "ok", "data_time": d["data_time"],
        "changed": str(changed), "market_temp": str(d["market_temp"]),
        "note": "%d 个指数" % len(d["indices"])}])

    print("OK %s | 数据时间 %s | 全市场 %s° %s | 指数 %d 个 | 新增更新 %s" % (
        run_at, d["data_time"], d["market_temp"], d["market_zone"],
        len(d["indices"]), "是" if changed else "否（数据未变）"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
