#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""合并「有知有行」与「投资工作台」温度数据，产出页面/GitHub 共用的单一 JSON。"""

import json
import os
from datetime import datetime, timezone, timedelta

TZ = timezone(timedelta(hours=8))
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
YZY_CANDIDATES = [os.path.join(ROOT, "data", "latest.json"),
                  os.path.join(HERE, "data", "latest.json")]
EXTRA = os.path.join(HERE, "data", "extra_temperatures.json")
OUT = os.path.join(HERE, "data", "temperatures.json")


def main():
    yzy_path = next((p for p in YZY_CANDIDATES if os.path.exists(p)), YZY_CANDIDATES[0])
    with open(yzy_path, encoding="utf-8") as f:
        y = json.load(f)
    with open(EXTRA, encoding="utf-8") as f:
        e = json.load(f)

    indices = {}
    for it in y.get("indices", []):
        code = it["code"]
        indices[code] = {
            "name": it["name"], "t": it["temp"],
            "iir": it.get("earnings_yield", "--"), "dy": it.get("dividend_yield", "--"),
            "source": "youzhiyouxing",
            "url": "https://youzhiyouxing.cn/data/indices/" + code,
        }
    for code, it in e.get("indices", {}).items():
        indices[code] = {
            "name": it["name"], "t": it["temp"],
            "iir": "—", "dy": "—",
            "source": "whatsid",
            "source_detail": {
                "pe_ttm": it["pe_ttm"], "pb": it["pb"],
                "pe_pct_5y": it["pe_pct_5y"], "pb_pct_5y": it["pb_pct_5y"],
                "data_date": it["data_date"],
            },
            "url": it["source_url"],
            "method": it["method"],
        }

    out = {
        "meta": {
            "generated_at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
            "as_of": y.get("data_time", ""),
            "extra_as_of": max([v.get("data_date", "") for v in e.get("indices", {}).values()] or [""]),
            "sources": [
                "有知有行 · 知行温度计 https://youzhiyouxing.cn/data",
                "投资工作台 · 指数估值 https://etf.whatsid.me/indices/valuation",
            ],
            "note": "额外三只指数（上证指数/科创50/中证A500）为自建温度：5年PE分位与PB分位均值，非有知有行口径。",
        },
        "market": {
            "t": y.get("market_temp"), "zone": y.get("market_zone"),
            "trend": y.get("market_trend"), "time": y.get("data_time"),
            "probs": y.get("zones", {}),
        },
        "bond": {
            "t": y.get("bond_temp"), "yield": y.get("bond_yield"),
            "date": y.get("bond_date"),
        },
        "indices": indices,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("统一数据已生成：%s（%d 个指数，其中额外 %d 个）" % (
        OUT, len(indices), len(e.get("indices", {}))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
