# 温度计数据仓库（GitHub 版）

把两路温度数据统一成一个 JSON，供 portfolio 仪表盘读取：

| 来源 | 覆盖 | 口径 |
|---|---|---|
| 有知有行 · 知行温度计 | 12 个指数 + 全市场 + 债市 | 官方温度 |
| 投资工作台 etf.whatsid.me | 上证指数、科创50、中证A500 | 自建温度 = 5 年 PE 分位与 PB 分位的均值 |

> 后者的算法与有知有行不同，页面展示时必须标注来源，不能混称「有知有行温度」。

## 文件

```
data/temperatures.json        —— 页面读取的统一数据（15 个指数）
data/latest.json              —— 有知有行原始解析结果
data/extra_temperatures.json  —— 额外三只指数的估值分位明细
fetch_temperature.py          —— 抓有知有行
fetch_extra_temps.py          —— 抓投资工作台
build_unified.py              —— 合并
run_all.sh                    —— 一键执行
.github/workflows/update-temperatures.yml —— 工作日 20:10（UTC 12:10）自动更新
```

## 统一 JSON 结构

```json
{
  "meta": {"generated_at": "...", "as_of": "...", "sources": [], "note": "..."},
  "market": {"t": 31, "zone": "中估", "trend": "温度不变", "time": "...", "probs": {}},
  "bond": {"t": 99, "yield": "1.55%", "date": "..."},
  "indices": {
    "000300.SH": {"name": "沪深300", "t": 11, "iir": "5.19%", "dy": "2.36%", "source": "youzhiyouxing", "url": "..."},
    "000510":    {"name": "中证A500", "t": 7, "source": "whatsid", "url": "...", "method": "..."}
  }
}
```

## 页面读取方式

仓库设为 Public 后，页面可直接读：

```
https://raw.githubusercontent.com/<owner>/<repo>/main/data/temperatures.json
```

加随机参数 `?t=Date.now()` 绕开 CDN 缓存。若仓库为 Private，raw 链接需要鉴权，页面无法匿名读取，需改为公开仓库或走其他数据出口。
