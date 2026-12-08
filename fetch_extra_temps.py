#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
抓取有知有行未收录的三只宽基指数温度。

数据源：投资工作台（etf.whatsid.me）指数详情页，服务端渲染，公开可访问。
口径：温度 = 5 年 PE 分位与 5 年 PB 分位的均值（0–100，越高越贵）。
      这是自建温度，与有知有行「知行温度计」的算法不同，仅用于同尺度参考，
      页面需明确标注来源，不能混称为有知有行数据。
"""

import gzip
import html as htmlmod
import io
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone, timedelta

TZ = timezone(timedelta(hours=8))
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data", "extra_temperatures.json")

TARGETS = {
    "000001": "上证指数",
    "000688": "科创50",
    "000510": "中证A500",
}
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")


def get(url, timeout=25, attempts=3):
    last = None
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9",
                "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                if "gzip" in (r.headers.get("Content-Encoding") or "").lower():
                    raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
                return raw.decode("utf-8", errors="replace")
        except Exception as e:
            last = e
            if i < attempts - 1:
                time.sleep(2 * (2 ** i))
    raise last


def parse_one(code, name, page):
    # 去脚本/样式后取纯文本
    s = re.sub(r"<script.*?</script>", "", page, flags=re.S)
    s = re.sub(r"<style.*?</style>", "", s, flags=re.S)
    t = re.sub(r"\s+", " ", htmlmod.unescape(re.sub(r"<[^>]+>", " ", s)))
    i = t.find("当前估值")
    if i < 0:
        raise ValueError("未找到「当前估值」区块")

    m = re.search(
        r"PE-TTM\s+([\d.]+)\s+3年分位\s+([\d.]+)%\*?\s+5年\s+([\d.]+)%\*?\s+10年\s+([\d.]+)%\*?\s+"
        r"PB\s+([\d.]+)\s+3年分位\s+([\d.]+)%\*?\s+5年\s+([\d.]+)%\*?\s+10年\s+([\d.]+)%\*?",
        t[i:i + 260])
    if not m:
        raise ValueError("估值分位正则未命中：" + t[i:i + 180])
    pe, pe3, pe5, pe10, pb, pb3, pb5, pb10 = m.groups()
    d = re.search(r"数据日期\s*(\d{4}-\d{2}-\d{2})", t[i:i + 500])
    temp = round((float(pe5) + float(pb5)) / 2)
    return {
        "code": code, "name": name, "temp": temp,
        "pe_ttm": float(pe), "pb": float(pb),
        "pe_pct_5y": float(pe5), "pb_pct_5y": float(pb5),
        "pe_pct_3y": float(pe3), "pb_pct_3y": float(pb3),
        "pe_pct_10y": float(pe10), "pb_pct_10y": float(pb10),
        "data_date": d.group(1) if d else "",
        "source": "etf.whatsid.me",
        "source_url": "https://etf.whatsid.me/indices/" + code,
        "method": "5年PE分位与5年PB分位的均值；自建温度，非有知有行口径",
    }


def main():
    out = {"captured_at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
           "indices": {}, "errors": {}}
    for code, name in TARGETS.items():
        try:
            page = get("https://etf.whatsid.me/indices/" + code)
            out["indices"][code] = parse_one(code, name, page)
        except Exception as e:
            out["errors"][code] = str(e)[:160]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("额外温度 %d/%d 个：%s" % (
        len(out["indices"]), len(TARGETS),
        ", ".join("%s %s°" % (v["name"], v["temp"]) for v in out["indices"].values())))
    if out["errors"]:
        print("失败：", out["errors"])
    return 0 if out["indices"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
