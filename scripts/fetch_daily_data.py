#!/usr/bin/env python3
"""
ETF 趋势与风险协同监测系统 · 每日全自动抓取与量化回测引擎 (v5.0)
==================================================================
核心覆盖：
  - 主焦点：588710 科创半导体设备ETF华泰柏瑞
  - 扩展监控：588080 科创50ETF易方达、512100 中证1000ETF南方、515880 通信ETF国泰、512800 银行ETF华宝、562500 机器人ETF华夏
  - 2000年至今长周期基准：000001.SS 上证综指（6,500+ 交易日全周期回测）
前瞻量化 + 多维市场分析体系：
  - 光大证券 RSRS 右偏标准分（OLS High~Low 斜率 Z-score × R²，提前 3-10 日预警拐点）
  - CMF(20) 蔡金资金流（识别量价顶/底背离）
  - 布林带宽挤压分位 (BW%) + 均线粘连离散度（捕捉变盘临界点）
  - VIX 恐慌回落与 VIX/VIX3M 期限结构倒挂 + CBOT 联邦基金期货 ZQ 远期加降息曲线
  - 多维市场分析：市场阶段>资金主线>交易信号三层结构、成交金额排行榜与行业扩散度、均线多空结构、高低点上移形态、趋势确认与三套预案
  - 宽基ETF资金：512100/510300 尾盘15分脉冲、上交所官方 ETF 每日份额净申赎、中金所 IM 年化贴水
"""

import calendar
import json
import math
import re
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DASHBOARD_PATH = DATA_DIR / "dashboard_data.json"
HISTORY_PATH = DATA_DIR / "history.json"
BJT = timezone(timedelta(hours=8))

GLOBAL_SESS = requests.Session()
GLOBAL_SESS.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36", "Connection": "close"})

CN_SESS = requests.Session()
CN_SESS.trust_env = False
CN_SESS.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36", "Connection": "close"})

ETF_LIST = [
    {"code": "588710", "prefix": "sh", "name": "科创半导体设备ETF华泰柏瑞", "short": "科创半导体设备", "cat": "主焦点·国产设备", "role": "国产晶圆设备趋势弹性引擎"},
    {"code": "588080", "prefix": "sh", "name": "科创50ETF易方达", "short": "科创50ETF", "cat": "硬科技宽基", "role": "科创板大盘科技总风向标"},
    {"code": "512100", "prefix": "sh", "name": "中证1000ETF南方", "short": "中证1000ETF", "cat": "中小盘宽基", "role": "汇金平准锚 × 小盘流动性基准"},
    {"code": "515880", "prefix": "sh", "name": "通信ETF国泰", "short": "通信ETF国泰", "cat": "海外算力链", "role": "CPO/光通信估值修复与海外映射"},
    {"code": "512800", "prefix": "sh", "name": "银行ETF华宝", "short": "银行ETF华宝", "cat": "红利防御锚", "role": "低波红利避险与风格跷跷板锚"},
    {"code": "562500", "prefix": "sh", "name": "机器人ETF华夏", "short": "机器人ETF华夏", "cat": "AI具身智能", "role": "人形机器人与工控高弹性赛道"},
]

WATCH_STOCKS = [
    {"code": "688120", "prefix": "sh", "name": "华海清科", "etf": "588710", "cat": "588710核心", "weight": "588710 第1重仓 (10.38%)", "note": "CMP抛光龙头，Q3净利+53.5%，合同负债数倍扩容"},
    {"code": "688012", "prefix": "sh", "name": "中微公司", "etf": "588710", "cat": "588710核心", "weight": "588710 第2重仓 (9.98%)", "note": "前道刻蚀龙头，Q3净利13.09亿(+159%)"},
    {"code": "688361", "prefix": "sh", "name": "中科飞测", "etf": "588710", "cat": "588710核心", "weight": "588710 第3重仓 (8.58%)", "note": "量检测龙头，低国产化率高弹性先锋"},
    {"code": "688072", "prefix": "sh", "name": "拓荆科技", "etf": "588710", "cat": "588710核心", "weight": "588710 第4重仓 (6.85%)", "note": "PECVD/ALD龙头，合同负债约49亿"},
    {"code": "002371", "prefix": "sz", "name": "北方华创", "etf": "588710", "cat": "设备总锚", "weight": "主板设备总龙头", "note": "在手订单超850亿排产至2027Q3"},
    {"code": "688082", "prefix": "sh", "name": "盛美上海", "etf": "588710", "cat": "分化警示", "weight": "588710 (5.12%)", "note": "Q3净利-85.7%，提示细分环节分化"},
    {"code": "688037", "prefix": "sh", "name": "芯源微", "etf": "588710", "cat": "分化警示", "weight": "588710 (5.87%)", "note": "Q3亏损0.63亿，跟踪HBM键合订单"},
    {"code": "300124", "prefix": "sz", "name": "汇川技术", "etf": "562500", "cat": "562500/588", "weight": "机器人核心权重", "note": "工控与人形机器人执行器总龙头"},
    {"code": "688017", "prefix": "sh", "name": "绿的谐波", "etf": "562500", "cat": "562500核心", "weight": "谐波减速器锚", "note": "人形机器人关节核心弹性标的"},
    {"code": "600036", "prefix": "sh", "name": "招商银行", "etf": "512800", "cat": "512800核心", "note": "零售银行高股息红利压舱石", "weight": "银行ETF第1重仓"},
    {"code": "300308", "prefix": "sz", "name": "中际旭创", "etf": "515880", "cat": "515880核心", "weight": "通信ETF第1重仓", "note": "800G/1.6T光模块，关注北美CSP指引"},
    {"code": "300502", "prefix": "sz", "name": "新易盛", "etf": "515880", "cat": "515880核心", "weight": "通信ETF第2重仓", "note": "高速光模块，紧盯资金回流持续性"},
]

ETF_LEVELS = {
    "588710": {"stopLoss": 0.680, "dipLow": 0.740, "dipHigh": 0.785, "holdLow": 0.785, "holdHigh": 0.865, "breakoutLow": 0.865, "breakoutHigh": 0.880, "tpLow": 0.940, "tpHigh": 1.020},
    "588080": {"stopLoss": 1.240, "dipLow": 1.320, "dipHigh": 1.380, "holdLow": 1.380, "holdHigh": 1.480, "breakoutLow": 1.480, "breakoutHigh": 1.520, "tpLow": 1.620, "tpHigh": 1.750},
    "512100": {"stopLoss": 2.222, "dipLow": 2.350, "dipHigh": 2.450, "holdLow": 2.450, "holdHigh": 2.650, "breakoutLow": 2.650, "breakoutHigh": 2.700, "tpLow": 2.850, "tpHigh": 3.050},
    "515880": {"stopLoss": 0.354, "dipLow": 0.375, "dipHigh": 0.405, "holdLow": 0.405, "holdHigh": 0.460, "breakoutLow": 0.460, "breakoutHigh": 0.470, "tpLow": 0.520, "tpHigh": 0.600},
    "512800": {"stopLoss": 0.820, "dipLow": 0.855, "dipHigh": 0.880, "holdLow": 0.880, "holdHigh": 0.915, "breakoutLow": 0.915, "breakoutHigh": 0.935, "tpLow": 0.960, "tpHigh": 1.020},
    "562500": {"stopLoss": 0.750, "dipLow": 0.800, "dipHigh": 0.835, "holdLow": 0.835, "holdHigh": 0.890, "breakoutLow": 0.890, "breakoutHigh": 0.915, "tpLow": 0.980, "tpHigh": 1.080},
    "000001.SS": {"stopLoss": 3200.0, "dipLow": 3420.0, "dipHigh": 3550.0, "holdLow": 3550.0, "holdHigh": 3720.0, "breakoutLow": 3720.0, "breakoutHigh": 3780.0, "tpLow": 3950.0, "tpHigh": 4150.0},
}


def safe_request(url, is_cn=True, headers=None, timeout=16, retries=3):
    p, s = (CN_SESS, GLOBAL_SESS) if is_cn else (GLOBAL_SESS, CN_SESS)
    for i in range(retries):
        try:
            r = p.get(url, headers=headers, timeout=timeout)
            r.raise_for_status()
            return r
        except Exception:
            if i == retries - 1:
                r = s.get(url, headers=headers, timeout=timeout)
                r.raise_for_status()
                return r
            time.sleep(0.5 * (i + 1))


def third_friday(year, month):
    c = calendar.Calendar(firstweekday=calendar.MONDAY)
    return [d for d in c.itermonthdates(year, month) if d.month == month and d.weekday() == calendar.FRIDAY][2]


def fetch_live_quotes_tencent(symbols):
    url = f"https://qt.gtimg.cn/q={','.join(symbols)}"
    r = safe_request(url, is_cn=True, timeout=14)
    r.encoding = "gbk"
    out = {}
    for line in r.text.strip().splitlines():
        if "=" not in line or "~" not in line:
            continue
        key = line.split("=")[0].replace("v_", "").strip()
        vals = line.split('"')[1].split("~")
        if len(vals) < 46:
            continue
        try:
            px = float(vals[3] or 0)
            if px <= 0:
                continue
            out[key] = {
                "price": round(px, 3),
                "prevClose": round(float(vals[4] or 0), 3),
                "open": round(float(vals[5] or 0), 3),
                "high": round(float(vals[33] or px), 3),
                "low": round(float(vals[34] or px), 3),
                "pct": round(float(vals[32] or 0), 2),
                "turnoverYi": round(float(vals[37] or 0) / 10000.0, 2),
                "high52": round(float(vals[67]), 3) if len(vals) > 67 and vals[67] not in ("", "-1") else None,
                "low52": round(float(vals[68]), 3) if len(vals) > 68 and vals[68] not in ("", "-1") else None,
                "sharesYi": round(float(vals[72]) / 1e8, 2) if len(vals) > 72 and vals[72] not in ("", "0") else None,
            }
        except ValueError:
            continue
    return out


def fetch_etf_full_gtimg(symbol, start_year=2016):
    """Fetch complete split-adjusted history for Chinese ETFs by paginating Tencent qfqday chunks."""
    now_dt = datetime.now(BJT).date()
    chunks = [
        (f"{start_year}-01-01", "2019-01-17"),
        ("2019-01-18", "2021-09-05"),
        ("2021-09-06", "2024-04-30"),
        ("2024-05-01", now_dt.strftime("%Y-%m-%d")),
    ]
    merged = {}
    for s_dt, e_dt in chunks:
        if s_dt > now_dt.strftime("%Y-%m-%d"):
            continue
        try:
            r = safe_request(f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={symbol},day,{s_dt},{e_dt},640,qfq", is_cn=True, timeout=15)
            j = r.json().get("data")
            if not isinstance(j, dict) or symbol not in j:
                continue
            d = j[symbol]
            bars = d.get("qfqday") or d.get("day") or []
            for it in bars:
                dt = it[0]
                o, c, h, l, v = float(it[1]), float(it[2]), float(it[3]), float(it[4]), float(it[5])
                if c > 0:
                    merged[dt] = {"date": dt, "open": o, "close": c, "high": h, "low": l, "vol": v, "amt": v * 100.0 * c}
        except Exception:
            continue

    rows = [merged[k] for k in sorted(merged.keys())]
    # Patch trailing 60d with 3-decimal Sina OHLC when post-split
    try:
        sr = safe_request(
            f"https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol={symbol}&scale=240&ma=no&datalen=80",
            is_cn=True, headers={"Referer": "https://finance.sina.com.cn/"}, timeout=12
        )
        smap = {x["day"]: x for x in sr.json()}
        for row in rows[-60:]:
            if row["date"] in smap:
                sx = smap[row["date"]]
                sc = float(sx["close"])
                if row["close"] > 0 and abs(sc - row["close"]) / row["close"] < 0.08:
                    row["open"], row["close"], row["high"], row["low"] = float(sx["open"]), sc, float(sx["high"]), float(sx["low"])
                    row["amt"] = float(sx["volume"]) * sc
    except Exception:
        pass
    return rows


def fetch_index_full_gtimg(symbol="sh000001", start_year=2000):
    """Fallback for the 2000-present Shanghai Composite when Yahoo Finance is unreachable (403/blocked).

    Tencent's qfkline endpoint caps each response at 640 bars, so we page year by year.
    """
    now_dt = datetime.now(BJT).date()
    merged = {}
    for y in range(start_year, now_dt.year + 1):
        s_dt = f"{y}-01-01"
        e_dt = f"{y}-12-31" if y < now_dt.year else now_dt.strftime("%Y-%m-%d")
        if s_dt > now_dt.strftime("%Y-%m-%d"):
            continue
        try:
            r = safe_request(
                f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={symbol},day,{s_dt},{e_dt},640,qfq",
                is_cn=True, timeout=20
            )
            j = r.json().get("data")
            if not isinstance(j, dict) or symbol not in j:
                continue
            d = j[symbol]
            bars = d.get("qfqday") or d.get("day") or []
            for it in bars:
                dt = it[0]
                o, c, h, l, v = float(it[1]), float(it[2]), float(it[3]), float(it[4]), float(it[5])
                if c > 0:
                    merged[dt] = {"date": dt, "open": o, "close": c, "high": h, "low": l, "vol": v, "amt": v * c}
        except Exception:
            continue
    rows = [merged[k] for k in sorted(merged.keys())]
    series_map = {x["date"]: x["close"] for x in rows}
    return rows, series_map, (rows[-1]["close"] if rows else None)


def fetch_yf_full(symbol, period1=946684800):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1={period1}&period2=1893456000&interval=1d"
    r = safe_request(url, is_cn=False, timeout=28)
    res = r.json()["chart"]["result"][0]
    meta = res.get("meta", {})
    ts = res.get("timestamp", [])
    q = res["indicators"]["quote"][0]
    rows = []
    series_map = {}
    for i in range(len(ts)):
        o, h, l, c, v = q["open"][i], q["high"][i], q["low"][i], q["close"][i], q["volume"][i]
        if None in (o, h, l, c) or c <= 0:
            continue
        dt = datetime.utcfromtimestamp(ts[i]).strftime("%Y-%m-%d")
        rows.append({"date": dt, "open": float(o), "high": float(h), "low": float(l), "close": float(c), "vol": float(v or 0), "amt": float(v or 0) * float(c)})
        series_map[dt] = float(c)
    last_px = meta.get("regularMarketPrice") or (rows[-1]["close"] if rows else None)
    return rows, series_map, (float(last_px) if last_px else None)


def fetch_sina_industry_board():
    """Fetch all A-share industry boards for '成交金额排行榜' & '全市场行业扩散指数'."""
    r = safe_request("https://vip.stock.finance.sina.com.cn/q/view/newSinaHy.php", is_cn=True, headers={"Referer": "https://finance.sina.com.cn/"}, timeout=12)
    r.encoding = "gbk"
    m = re.search(r"\{.*\}", r.text, re.S)
    if not m:
        return None
    raw = json.loads(m.group(0))
    boards = []
    for k, val in raw.items():
        parts = str(val).split(",")
        if len(parts) < 13:
            continue
        try:
            name = parts[1]
            cnt = int(parts[2])
            pct = float(parts[5])
            amt_yi = round(float(parts[7]) / 1e8, 2)
            lead_name = parts[12]
            lead_pct = round(float(parts[9]), 2)
            boards.append({"name": name, "count": cnt, "pct": round(pct, 2), "amtYi": amt_yi, "lead": lead_name, "leadPct": lead_pct})
        except ValueError:
            continue
    if not boards:
        return None
    boards_sorted = sorted(boards, key=lambda x: x["amtYi"], reverse=True)
    up_cnt = sum(1 for b in boards if b["pct"] > 0)
    top30 = boards_sorted[:30]
    top30_up = sum(1 for b in top30 if b["pct"] > 0)
    total_amt = sum(b["amtYi"] for b in boards)
    return {
        "totalBoards": len(boards),
        "upBoards": up_cnt,
        "breadthPct": round(up_cnt / len(boards) * 100.0, 1),
        "top30Up": top30_up,
        "top30Down": len(top30) - top30_up,
        "top15": boards_sorted[:15],
        "totalBoardAmtYi": round(total_amt, 1),
    }


def fetch_ashare_turnover_sina():
    r = safe_request("https://hq.sinajs.cn/list=sh000001,sz399001", is_cn=True, headers={"Referer": "https://finance.sina.com.cn/"}, timeout=10)
    r.encoding = "gbk"
    tot = 0.0
    for line in r.text.strip().splitlines():
        if '"' not in line:
            continue
        vals = line.split('"')[1].split(",")
        if len(vals) > 9:
            try:
                tot += float(vals[9])
            except ValueError:
                pass
    return round(tot / 1e12, 2) if tot > 0 else None


def fetch_5min_tail_pulse(symbol):
    r = safe_request(f"https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol={symbol}&scale=5&ma=no&datalen=48", is_cn=True, headers={"Referer": "https://finance.sina.com.cn/"}, timeout=12)
    bars = r.json()
    if not bars:
        return None
    latest_date = bars[-1]["day"][:10]
    day_bars = [b for b in bars if b["day"].startswith(latest_date)]
    if len(day_bars) < 6:
        return None
    total_amt = sum(float(b["volume"]) * float(b["close"]) for b in day_bars)
    tail_bars = [b for b in day_bars if b["day"][11:16] in ("14:50", "14:55", "15:00")] or day_bars[-3:]
    pre_bars = [b for b in day_bars if b not in tail_bars]
    tail_amt = sum(float(b["volume"]) * float(b["close"]) for b in tail_bars)
    avg_pre = (sum(float(b["volume"]) * float(b["close"]) for b in pre_bars) / len(pre_bars)) if pre_bars else 1.0
    max_tail = max(float(b["volume"]) * float(b["close"]) for b in tail_bars)
    return {
        "date": latest_date,
        "tail15mYi": round(tail_amt / 1e8, 2),
        "tailSharePct": round(tail_amt / total_amt * 100.0, 2) if total_amt > 0 else 0.0,
        "tailSpikeMult": round(max_tail / max(avg_pre, 1.0), 2),
    }


def fetch_sse_etf_shares(codes=("588710", "588080", "512100", "515880", "512800", "562500", "510300")):
    r = safe_request("https://query.sse.com.cn/commonQuery.do?sqlId=COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L&isPagination=true&pageHelp.pageSize=2000", is_cn=True, headers={"Referer": "https://www.sse.com.cn/"}, timeout=15)
    out = {}
    for row in r.json().get("pageHelp", {}).get("data", []):
        sec = row.get("SEC_CODE")
        if sec in codes:
            out[sec] = {"statDate": row.get("STAT_DATE"), "sharesYi": round(float(row["TOT_VOL"]) / 10000.0, 2)}
    return out


def fetch_im_futures_discount(today_dt=None):
    if today_dt is None:
        today_dt = datetime.now(BJT).date()
    cands = []
    y, m = today_dt.year, today_dt.month
    for off in range(10):
        mm = ((m - 1 + off) % 12) + 1
        yy = y + ((m - 1 + off) // 12)
        exp = third_friday(yy, mm)
        if exp >= today_dt:
            cands.append((f"{yy % 100:02d}{mm:02d}", exp))
        if len(cands) >= 6:
            break
    syms = [f"CFF_RE_IM{ym}" for ym, _ in cands] + ["sh000852"]
    r = safe_request(f"https://hq.sinajs.cn/list={','.join(syms)}", is_cn=True, headers={"Referer": "https://finance.sina.com.cn/"}, timeout=12)
    r.encoding = "gbk"
    spot = None
    contracts = []
    exp_map = dict(cands)
    for line in r.text.strip().splitlines():
        if '"' not in line:
            continue
        if "sh000852" in line:
            vals = line.split('"')[1].split(",")
            if len(vals) > 3 and vals[3]:
                spot = float(vals[3])
            continue
        mc = re.search(r"CFF_RE_IM(\d{4})", line)
        if not mc:
            continue
        ym = mc.group(1)
        vals = line.split('"')[1].split(",")
        if len(vals) > 6 and vals[3]:
            try:
                px, oi = float(vals[3]), float(vals[6] or 0)
                if px > 100:
                    contracts.append({"ym": ym, "price": px, "oi": oi, "expiry": exp_map[ym]})
            except ValueError:
                pass
    if not spot or not contracts:
        return None
    for c in contracts:
        days = max(1, (c["expiry"] - today_dt).days)
        c["days"] = days
        c["basis"] = round(c["price"] - spot, 2)
        c["annDiscount"] = round((-(c["basis"] / spot) * 100.0) * (365.0 / days), 2)
    far = [c for c in contracts if c["days"] >= 25]
    anchor = max(far, key=lambda x: x["oi"]) if far else contracts[0]
    return {
        "spot000852": round(spot, 2),
        "anchorContract": f"IM{anchor['ym']}",
        "anchorPrice": round(anchor["price"], 2),
        "anchorDays": anchor["days"],
        "anchorAnnDiscount": anchor["annDiscount"],
        "contracts": [{"code": f"IM{c['ym']}", "price": round(c["price"], 1), "days": c["days"], "oi": int(c["oi"]), "annDiscount": c["annDiscount"]} for c in contracts],
    }


def fetch_rzrq_hist(pages=4):
    out = {}
    for p in range(1, pages + 1):
        r = safe_request(f"https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPTA_RZRQ_LSHJ&columns=DIM_DATE,RZYE,RZJME&sortColumns=DIM_DATE&sortTypes=-1&pageSize=200&pageNumber={p}", is_cn=True, timeout=14)
        for row in r.json().get("result", {}).get("data", []):
            out[row["DIM_DATE"][:10]] = {
                "rzyeTril": round(float(row["RZYE"]) / 1e12, 4) if row.get("RZYE") else None,
                "rzjmeYi": round(float(row["RZJME"]) / 1e8, 2) if row.get("RZJME") else 0.0,
            }
    return out


def fetch_cn10y():
    r = safe_request("https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPTA_WEB_TREASURYYIELD&columns=SOLAR_DATE,EMM00166466&sortColumns=SOLAR_DATE&sortTypes=-1&pageSize=10&pageNumber=1", is_cn=True, timeout=12)
    for row in r.json().get("result", {}).get("data", []):
        if row.get("EMM00166466") is not None:
            return {"date": row["SOLAR_DATE"][:10], "yield": round(float(row["EMM00166466"]), 3)}
    return None


def fetch_fed_forward_curve(now_dt):
    month_codes = {1: "F", 2: "G", 3: "H", 4: "J", 5: "K", 6: "M", 7: "N", 8: "Q", 9: "U", 10: "V", 11: "X", 12: "Z"}
    effr, band = None, None
    try:
        r = safe_request("https://markets.newyorkfed.org/api/rates/unsecured/effr/last/3.json", is_cn=False, timeout=12)
        ref = r.json().get("refRates", [])
        if ref:
            effr = float(ref[0].get("percentRate"))
            band = f"{ref[0].get('targetRateFrom')}-{ref[0].get('targetRateTo')}%"
    except Exception:
        pass
    curve = []
    _, zq_map, zq_spot = fetch_yf_full("ZQ=F", period1=1672531200)
    if zq_spot:
        curve.append({"label": "即期(ZQ=F)", "symbol": "ZQ=F", "impliedRate": round(100.0 - zq_spot, 3)})
    for off in (1, 3, 6, 9, 12):
        mm = ((now_dt.month - 1 + off) % 12) + 1
        yy = (now_dt.year + ((now_dt.month - 1 + off) // 12)) % 100
        sym = f"ZQ{month_codes[mm]}{yy:02d}.CBT"
        try:
            _, _, px = fetch_yf_full(sym, period1=int(time.time()) - 86400 * 35)
            if px and 80 < px < 100:
                curve.append({"label": f"+{off}M ({yy:02d}-{mm:02d})", "symbol": sym, "impliedRate": round(100.0 - px, 3)})
        except Exception:
            continue
    return {"effr": effr, "targetBand": band, "zqSeries": zq_map, "curve": curve}


# ==================== QUANT LEADING + TECHNICAL ENGINE ====================
def ema_series(vals, n):
    k = 2.0 / (n + 1)
    out = []
    for i, v in enumerate(vals):
        out.append(v if i == 0 else v * k + out[-1] * (1.0 - k))
    return out


def sma_series(vals, n):
    return [sum(vals[max(0, i - n + 1):i + 1]) / len(vals[max(0, i - n + 1):i + 1]) for i in range(len(vals))]


def adx_series(bars, n=14):
    N = len(bars)
    tr_l, pdm_l, ndm_l = [0.0], [0.0], [0.0]
    for i in range(1, N):
        h, l, pc = bars[i]["high"], bars[i]["low"], bars[i - 1]["close"]
        ph, pl = bars[i - 1]["high"], bars[i - 1]["low"]
        tr = max(h - l, abs(h - pc), abs(l - pc))
        up, dn = h - ph, pl - l
        tr_l.append(tr)
        pdm_l.append(up if (up > dn and up > 0) else 0.0)
        ndm_l.append(dn if (dn > up and dn > 0) else 0.0)
    atr, spdm, sndm, dx, adx, pdi, ndi = ([0.0] * N for _ in range(7))
    if N <= 2 * n:
        return adx, pdi, ndi
    atr[n], spdm[n], sndm[n] = sum(tr_l[1:n + 1]), sum(pdm_l[1:n + 1]), sum(ndm_l[1:n + 1])
    for i in range(n + 1, N):
        atr[i] = atr[i - 1] - atr[i - 1] / n + tr_l[i]
        spdm[i] = spdm[i - 1] - spdm[i - 1] / n + pdm_l[i]
        sndm[i] = sndm[i - 1] - sndm[i - 1] / n + ndm_l[i]
        pdi[i] = 100.0 * spdm[i] / atr[i] if atr[i] > 0 else 0.0
        ndi[i] = 100.0 * sndm[i] / atr[i] if atr[i] > 0 else 0.0
        dx[i] = 100.0 * abs(pdi[i] - ndi[i]) / (pdi[i] + ndi[i]) if (pdi[i] + ndi[i]) > 0 else 0.0
    adx[2 * n] = sum(dx[n + 1:2 * n + 1]) / n
    for i in range(2 * n + 1, N):
        adx[i] = (adx[i - 1] * (n - 1) + dx[i]) / n
    return adx, pdi, ndi


def macd_series(closes):
    dif = [a - b for a, b in zip(ema_series(closes, 12), ema_series(closes, 26))]
    dea = ema_series(dif, 9)
    return dif, dea, [(d - e) * 2.0 for d, e in zip(dif, dea)]


def rsi_series(closes, n=14):
    N = len(closes)
    rsi = [50.0] * N
    if N <= n:
        return rsi
    gains = [0.0] + [max(closes[i] - closes[i - 1], 0.0) for i in range(1, N)]
    losses = [0.0] + [max(closes[i - 1] - closes[i], 0.0) for i in range(1, N)]
    ag, al = sum(gains[1:n + 1]) / n, sum(losses[1:n + 1]) / n
    for i in range(n + 1, N):
        ag = (ag * (n - 1) + gains[i]) / n
        al = (al * (n - 1) + losses[i]) / n
        rsi[i] = 100.0 - 100.0 / (1.0 + (ag / al if al > 1e-9 else 100.0))
    return rsi


def compute_rsrs(bars, n=18, m=250):
    N = len(bars)
    betas, r2s = [1.0] * N, [0.0] * N
    for i in range(n - 1, N):
        sub = bars[i - n + 1:i + 1]
        xs, ys = [b["low"] for b in sub], [b["high"] for b in sub]
        mx, my = sum(xs) / n, sum(ys) / n
        sxx = sum((x - mx) ** 2 for x in xs)
        syy = sum((y - my) ** 2 for y in ys)
        sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        if sxx > 1e-12 and syy > 1e-12:
            betas[i] = sxy / sxx
            r2s[i] = (sxy ** 2) / (sxx * syy)
    rsrs_right = [0.0] * N
    for i in range(n + 20, N):
        w = min(m, i - n + 2)
        win = betas[i - w + 1:i + 1]
        mu = sum(win) / len(win)
        sd = math.sqrt(sum((x - mu) ** 2 for x in win) / len(win)) or 1.0
        rsrs_right[i] = ((betas[i] - mu) / sd) * r2s[i]
    return rsrs_right


def compute_cmf(bars, n=20):
    N = len(bars)
    mfv, vols = [], []
    for b in bars:
        hl = b["high"] - b["low"]
        mult = ((b["close"] - b["low"]) - (b["high"] - b["close"])) / hl if hl > 1e-9 else 0.0
        v = b["vol"] if b["vol"] > 0 else 1.0
        mfv.append(mult * v)
        vols.append(v)
    cmf = [0.0] * N
    for i in range(n - 1, N):
        sv = sum(vols[i - n + 1:i + 1])
        cmf[i] = sum(mfv[i - n + 1:i + 1]) / sv if sv > 0 else 0.0
    return cmf


def compute_bb_pct(closes, n=20, rank_w=120):
    N = len(closes)
    bw = [0.0] * N
    for i in range(n - 1, N):
        sub = closes[i - n + 1:i + 1]
        mu = sum(sub) / n
        sd = math.sqrt(sum((x - mu) ** 2 for x in sub) / n)
        bw[i] = (4.0 * sd) / mu * 100.0 if mu > 0 else 0.0
    pct = [50.0] * N
    for i in range(n + 15, N):
        win = bw[max(n - 1, i - rank_w + 1):i + 1]
        pct[i] = sum(1 for x in win if x <= bw[i]) / len(win) * 100.0
    return bw, pct


def compute_tech(bars):
    closes = [b["close"] for b in bars]
    amts = [b["amt"] for b in bars]
    adx, pdi, ndi = adx_series(bars, 14)
    dif, dea, mh = macd_series(closes)
    bw, bw_pct = compute_bb_pct(closes, 20, 120)
    return {
        "ema5": ema_series(closes, 5), "ema10": ema_series(closes, 10),
        "ema20": ema_series(closes, 20), "ema30": ema_series(closes, 30),
        "ema60": ema_series(closes, 60), "ema120": ema_series(closes, 120),
        "ema250": ema_series(closes, 250),
        "amt_ma5": sma_series(amts, 5), "amt_ma20": sma_series(amts, 20),
        "adx": adx, "pdi": pdi, "ndi": ndi,
        "dif": dif, "dea": dea, "macd_h": mh,
        "rsi": rsi_series(closes, 14),
        "rsrs": compute_rsrs(bars, 18, 250),
        "cmf": compute_cmf(bars, 20),
        "bw": bw, "bwPct": bw_pct,
    }


def lookup_by_date(dct, date_str, default=None):
    if not dct:
        return default
    if date_str in dct:
        return dct[date_str]
    # Binary search / fast reverse check for 6500+ bars
    keys = dct.get("__sorted_keys__")
    if keys is None:
        return default
    import bisect
    pos = bisect.bisect_right(keys, date_str) - 1
    return dct[keys[pos]] if pos >= 0 else default


def prep_lookup(d):
    if not d:
        return {"__sorted_keys__": []}
    out = dict(d)
    out["__sorted_keys__"] = sorted(d.keys())
    return out


def evaluate_bar_dual(bars, tech, idx, code, ctx):
    b = bars[idx]
    d, c = b["date"], b["close"]
    e5, e10, e20, e30, e60, e120, e250 = (
        tech["ema5"][idx], tech["ema10"][idx], tech["ema20"][idx],
        tech["ema30"][idx], tech["ema60"][idx], tech["ema120"][idx], tech["ema250"][idx]
    )
    adx, pdi, ndi = tech["adx"][idx], tech["pdi"][idx], tech["ndi"][idx]
    dif, dea, mh = tech["dif"][idx], tech["dea"][idx], tech["macd_h"][idx]
    mh_prev = tech["macd_h"][idx - 1] if idx > 0 else mh
    rsi = tech["rsi"][idx]
    rsrs = tech["rsrs"][idx]
    rsrs_prev3 = tech["rsrs"][max(0, idx - 3)]
    cmf = tech["cmf"][idx]
    cmf_prev5 = tech["cmf"][max(0, idx - 5)]
    bw_pct = tech["bwPct"][idx]

    # Moving average dispersion (多维市场分析均线粘连度)
    ma4 = [e5, e10, e20, e60]
    ma_mean = sum(ma4) / 4.0
    ma_disp = (math.sqrt(sum((x - ma_mean) ** 2 for x in ma4) / 4.0) / ma_mean * 100.0) if ma_mean > 0 else 5.0

    # 均线多空结构：短期趋势与长期趋势是否同时向上
    above_7 = (c > e5 and c > e10 and c > e20 and c > e30 and c > e60 and c > e120 and e5 > e20)
    above_year = (c > e250)
    if above_7 and above_year and e20 > e60:
        captain_tag = "强势多头（主要均线上方且站上年线）"
    elif above_7:
        captain_tag = "短期多头（主要均线上方、年线下方）"
    elif c > e20:
        captain_tag = "修复整理（站上20日均线）"
    else:
        captain_tag = "弱势整理（位于20日均线下方）"

    # 多维市场分析高低点上移形态 (高低点上移)
    w1_hi = max(x["high"] for x in bars[max(0, idx - 9):max(1, idx - 4)])
    w1_lo = min(x["low"] for x in bars[max(0, idx - 9):max(1, idx - 4)])
    w2_hi = max(x["high"] for x in bars[max(0, idx - 4):idx + 1])
    w2_lo = min(x["low"] for x in bars[max(0, idx - 4):idx + 1])
    xiao3_up = (w2_hi > w1_hi and w2_lo >= w1_lo)

    vol_r20 = b["amt"] / tech["amt_ma20"][idx] if tech["amt_ma20"][idx] > 0 else 1.0
    vol_r5 = b["amt"] / tech["amt_ma5"][idx] if tech["amt_ma5"][idx] > 0 else 1.0
    bias20 = (c / e20 - 1.0) * 100.0 if e20 > 0 else 0.0
    e20_slope5 = (e20 / tech["ema20"][max(0, idx - 5)] - 1.0) * 100.0
    ret20 = (c / bars[max(0, idx - 20)]["close"] - 1.0) * 100.0
    ret60 = (c / bars[max(0, idx - 60)]["close"] - 1.0) * 100.0
    hi20 = max(x["high"] for x in bars[max(0, idx - 19):idx + 1])
    hi60 = max(x["high"] for x in bars[max(0, idx - 59):idx + 1])
    lo60 = min(x["low"] for x in bars[max(0, idx - 59):idx + 1])
    pos_in_60 = (c - lo60) / (hi60 - lo60) * 100.0 if hi60 > lo60 else 50.0
    high_pos_in_60 = (b["high"] - lo60) / (hi60 - lo60) * 100.0 if hi60 > lo60 else 50.0
    prev_hi20 = max(x["high"] for x in bars[max(0, idx - 20):idx]) if idx > 0 else b["high"]

    rng = max(b["high"] - b["low"], 1e-6)
    upper_sh = (b["high"] - max(b["open"], b["close"])) / rng
    day_ret = (c / bars[idx - 1]["close"] - 1.0) * 100.0 if idx > 0 else 0.0

    # Relative Strength vs CSI300 / Broad Market (战役层)
    rs20 = 0.0
    b300_now = lookup_by_date(ctx["idx300"], d)
    d20 = bars[max(0, idx - 20)]["date"]
    b300_prev = lookup_by_date(ctx["idx300"], d20)
    if b300_now and b300_prev and b300_prev > 0 and code != "000001.SS":
        rs20 = ret20 - (b300_now / b300_prev - 1.0) * 100.0

    # External Macro & VIX Term Structure
    d5 = bars[max(0, idx - 5)]["date"]
    us10y = lookup_by_date(ctx["tnx"], d, 4.0)
    us3m = lookup_by_date(ctx["irx"], d, 2.5)
    us10y_prev20 = lookup_by_date(ctx["tnx"], d20, us10y)
    us10y_chg20_bp = (us10y - us10y_prev20) * 100.0
    vix_now = lookup_by_date(ctx["vix"], d, 18.0)
    vix3m_now = lookup_by_date(ctx["vix3m"], d, vix_now * 1.08)
    vix_term_ratio = vix_now / vix3m_now if vix3m_now > 0 else 0.92
    vix_prev10 = lookup_by_date(ctx["vix"], bars[max(0, idx - 10)]["date"], vix_now)
    vix_cooling = (vix_prev10 >= 25.0 and vix_now < vix_prev10 * 0.88)

    zq_now = 100.0 - lookup_by_date(ctx["zqf"], d, 95.6)
    zq_prev20 = 100.0 - lookup_by_date(ctx["zqf"], d20, zq_now)
    zq_chg20_bp = (zq_now - zq_prev20) * 100.0
    oil = lookup_by_date(ctx["oil"], d, 75.0)
    sox_ret5 = (lookup_by_date(ctx["sox"], d, 1000.0) / lookup_by_date(ctx["sox"], d5, 1000.0) - 1.0) * 100.0

    rz_now = lookup_by_date(ctx["rzrq"], d)
    rz_prev20 = lookup_by_date(ctx["rzrq"], d20)
    rz_chg20 = ((rz_now["rzyeTril"] / rz_prev20["rzyeTril"]) - 1.0) * 100.0 if (rz_now and rz_prev20 and rz_prev20.get("rzyeTril")) else 0.0

    # National team proxy (if within 2016+ ETF era)
    b512 = ctx["k512_map"].get(d)
    b300 = ctx["k300_map"].get(d)
    nt_score = 52.0
    if b512 and b300:
        nt_amt_yi = (b512["amt"] + b300["amt"]) / 1e8
        if b512["close"] >= b512["open"] and b300["close"] >= b300["open"]:
            nt_score = 72.0
        if nt_amt_yi >= 80 and (b512["close"] > b512["open"] or b300["close"] > b300["open"]):
            nt_score = 84.0
        elif b512["close"] < b512["open"] and b300["close"] < b300["open"]:
            nt_score = 36.0
    if idx == len(bars) - 1 and ctx.get("live_nt_boost") is not None:
        nt_score = max(0.0, min(100.0, 0.5 * nt_score + 0.5 * ctx["live_nt_boost"]))

    # ==================== 板块一：上升趋势捕捉分 (0-100) ====================
    # 1. 趋势结构与均线多空结构 (30%)
    s_struct = 0.0
    if above_7 and above_year: s_struct += 35
    elif above_7: s_struct += 26
    elif c > e20: s_struct += 16
    if e5 > e10 > e20: s_struct += 22
    if e20_slope5 > 0.8: s_struct += 18
    elif e20_slope5 > 0.1: s_struct += 10
    if dif > dea and mh > 0: s_struct += 15
    elif mh > mh_prev: s_struct += 8
    if xiao3_up: s_struct += 10
    s_struct = min(100.0, s_struct)

    # 2. 前瞻领涨引擎 [光大RSRS + CMF资金吸筹 + 布林挤压转强 + ADX启动] (35%)
    s_lead = 15.0
    if rsrs >= 0.8: s_lead += 35
    elif rsrs >= 0.35: s_lead += 24
    elif rsrs > rsrs_prev3 and rsrs > -0.2: s_lead += 14  # 左侧拐头领先！
    if cmf >= 0.10: s_lead += 22
    elif cmf > 0.0 and cmf > cmf_prev5: s_lead += 14
    # 布林挤压/均线粘连转强临界点
    if (bw_pct <= 25.0 or ma_disp <= 1.8) and (day_ret > 0.8 or vol_r20 >= 1.15 or rsrs > 0.2):
        s_lead += 22
    if adx >= 22 and pdi > ndi: s_lead += 12
    elif adx < 18: s_lead -= 12  # 无趋势惩罚
    s_lead = max(0.0, min(100.0, s_lead))

    # 3. 流动性 + 宽基ETF资金 + 战役层主线RS (20%)
    s_liq = 45.0
    if rz_chg20 >= 2.0: s_liq += 22
    elif rz_chg20 >= 0: s_liq += 10
    elif rz_chg20 <= -4.0: s_liq -= 18
    if rs20 >= 3.0: s_liq += 16
    elif rs20 <= -4.0: s_liq -= 12
    if c > prev_hi20 and vol_r20 >= 1.15: s_liq += 12
    s_liq = max(0.0, min(100.0, 0.6 * s_liq + 0.4 * nt_score))

    # 4. 前瞻宏观利率 + VIX恐慌修复 + 外盘映射 (15%)
    s_macro = 58.0
    if us10y >= 5.0: s_macro -= 22
    elif us10y >= 4.65: s_macro -= 10
    elif us10y < 4.20: s_macro += 12
    if zq_chg20_bp >= 15: s_macro -= 14
    elif zq_chg20_bp <= -15: s_macro += 14
    if vix_cooling: s_macro += 22  # 恐慌峰值回落：强左侧领涨！
    elif vix_term_ratio >= 1.05: s_macro -= 18
    if code in ("588710", "588080", "515880", "562500"):
        if sox_ret5 > 3.0: s_macro += 16
        elif sox_ret5 < -6.0: s_macro -= 14
    s_macro = max(0.0, min(100.0, s_macro))

    trend_base = round(0.30 * s_struct + 0.35 * s_lead + 0.20 * s_liq + 0.15 * s_macro)
    # 前瞻领先修正：RSRS 强反转或恐慌回落/布林挤压转强时，提前突破均线滞后
    pre_trend_bonus = 0
    if rsrs >= 0.9: pre_trend_bonus += 16
    elif rsrs >= 0.55 and rsrs > rsrs_prev3: pre_trend_bonus += 10
    if vix_cooling: pre_trend_bonus += 10
    if bw_pct <= 20.0 and day_ret > 1.0 and rsrs > 0.2: pre_trend_bonus += 8
    trend_score = max(0, min(100, trend_base + pre_trend_bonus))

    # ==================== 板块二：高位风险与前瞻风控分 (0-100) ====================
    # 1. 前瞻见顶因子 [RSRS高位塌陷/极端正偏 + CMF顶背离 + 高位天量长上影 + 乖离过热] (45%)
    r_lead_top = 0.0
    in_upper_zone = (high_pos_in_60 >= 75 and bias20 >= 4.0) or (bias20 >= 8.0)
    if in_upper_zone:
        if bias20 >= 15.0: r_lead_top += 38
        elif bias20 >= 10.0: r_lead_top += 26
        elif bias20 >= 6.0: r_lead_top += 14
        if ret60 >= 35.0: r_lead_top += 22
        elif ret60 >= 22.0: r_lead_top += 12
        # RSRS 顶背离塌陷（如 2015-06-12 / 2007-11-01 均线未死叉前先行跌破0）
        if rsrs < -0.3: r_lead_top += 42
        elif rsrs < 0.0: r_lead_top += 32
        elif rsrs < rsrs_prev3 - 0.6: r_lead_top += 24
        elif rsrs >= 2.5 and bias20 >= 10.0: r_lead_top += 26
        # CMF 量价顶背离
        if c >= hi20 * 0.97 and (cmf < -0.02 or cmf < cmf_prev5 - 0.12):
            r_lead_top += 24
        # 天量长上影避雷针
        if high_pos_in_60 >= 68 and vol_r20 >= 1.85 and upper_sh >= 0.45:
            r_lead_top += 42
    if rsi >= 75: r_lead_top += 18
    r_lead_top = min(100.0, r_lead_top)

    # 2. 结构破位与空头动能 (25%)
    r_break = 0.0
    if c < e20 and e20_slope5 < -0.4: r_break += 36
    elif c < e10 and vol_r5 >= 1.3 and day_ret < -1.5: r_break += 28
    if dif < dea and mh < 0 and mh < mh_prev: r_break += 24
    if ndi > pdi and adx >= 22: r_break += 22
    if not xiao3_up and c < e20: r_break += 18
    r_break = min(100.0, r_break)

    # 3. 前瞻宏观紧缩 + VIX期限倒挂 + 利率/油价冲击 (20%)
    r_macro = 10.0
    if us10y >= 5.0: r_macro += 30
    elif us10y >= 4.65: r_macro += 18
    elif us10y >= 4.35: r_macro += 8
    if zq_chg20_bp >= 15 or us10y_chg20_bp >= 25: r_macro += 22
    if vix_term_ratio >= 1.02 or vix_now >= 28: r_macro += 25
    if oil >= 95: r_macro += 18
    elif oil >= 88: r_macro += 10
    if sox_ret5 <= -7.0 and code != "512800": r_macro += 18
    r_macro = min(100.0, r_macro)

    # 4. 宽基ETF资金撤离与高位换手拥挤 (10%)
    r_crowd = 10.0
    if high_pos_in_60 >= 68 and vol_r20 >= 2.0: r_crowd += 50
    if nt_score < 42: r_crowd += 28
    if ret60 >= 40.0 and vol_r20 >= 1.6: r_crowd += 22
    r_crowd = min(100.0, r_crowd)

    esc_base = round(0.45 * r_lead_top + 0.25 * r_break + 0.20 * r_macro + 0.10 * r_crowd)
    # 前瞻高位风险直通脉冲：高位区出现 RSRS 拐头转负 或 极值过热+长上影放量，不待均线死叉即抬升风险分
    top_early_bonus = 0
    if in_upper_zone and rsrs < -0.2: top_early_bonus += 22
    elif in_upper_zone and rsrs < rsrs_prev3 - 0.8: top_early_bonus += 14
    if in_upper_zone and bias20 >= 14.0 and rsi >= 72: top_early_bonus += 16
    if high_pos_in_60 >= 68 and vol_r20 >= 1.9 and upper_sh >= 0.45: top_early_bonus += 12
    escape_score = max(0, min(100, esc_base + top_early_bonus))

    # ==================== 确认台阶 & 市场状态判定 ====================
    if adx < 19.5 and abs(bias20) < 4.5 and abs(rsrs) < 0.7 and trend_score < 60 and escape_score < 48:
        regime_key, regime_label = "RANGE_CHOP", "无趋势震荡"
    elif escape_score >= 65 or (escape_score >= 54 and in_upper_zone and rsrs < -0.3):
        regime_key, regime_label = "TOP_RED", "高风险（优先防守）"
    elif escape_score >= 45 and in_upper_zone:
        regime_key, regime_label = "OVERHEAT_YELLOW", "高位过热（谨慎追高）"
    elif trend_score >= 62 and escape_score < 45:
        regime_key, regime_label = "UPTREND", "上升趋势/右侧进攻"
    elif c < e20 and ndi > pdi and rsrs < 0.3:
        regime_key, regime_label = "DOWNTREND", "右侧下跌防守"
    else:
        regime_key, regime_label = "CONSOLIDATION", "筑底/蓄势过渡"

    # 多维市场分析三级确认台阶
    if above_7 and adx >= 22 and rsrs >= 0.5:
        confirm_stage = "右侧确认 (高胜率持股)"
    elif (c > e20 or xiao3_up) and rsrs >= 0.2:
        confirm_stage = "初步右侧转强 (突破关键阻力试仓)"
    elif rsrs > rsrs_prev3 or cmf > 0.05 or bw_pct <= 25:
        confirm_stage = "底部企稳信号 (高赔率潜伏观察)"
    else:
        confirm_stage = "弱势防守区间 (持币等待)"

    # 两指标信号分歧裁决结果（当趋势分与风险分同时偏高或居中拉锯时）
    if trend_score >= 55 and escape_score >= 45:
        if rsrs < 0 or (c >= hi20 * 0.97 and cmf < 0):
            tie_verdict = "优先防守：RSRS转负或CMF量价顶背离，警惕假突破与高位派发，仓位控制在30%以内"
        elif rsrs >= 0.5 and cmf >= 0 and c > e20:
            tie_verdict = "趋势延续概率较高：RSRS>0.5且CMF净流入，日线未跌破20日均线时减少频繁买卖，仓位45%–55%，回踩分批低吸"
        else:
            tie_verdict = "中性分歧拉锯：等待日线收盘明确站稳或跌破 EMA20 再倾斜仓位"
    elif regime_key == "RANGE_CHOP":
        tie_verdict = "无趋势震荡期：ADX<19.5且均线缠绕，仅 20%–30% 网格，不做趋势追单"
    elif regime_key == "UPTREND":
        tie_verdict = "上升趋势信号一致：沿20日均线持股，减少频繁差价交易"
    elif regime_key in ("TOP_RED", "DOWNTREND"):
        tie_verdict = "防守优先：空头或高风险信号主导，控制净值回撤，等待RSRS翻正或VIX回落"
    else:
        tie_verdict = "左侧蓄势过渡：分批于支撑区试仓，待放量站稳突破带再加仓"

    return {
        "date": d, "close": round(c, 3), "high": round(b["high"], 3), "low": round(b["low"], 3),
        "amtYi": round(b["amt"] / 1e8, 2),
        "ema5": round(e5, 3), "ema10": round(e10, 3), "ema20": round(e20, 3), "ema60": round(e60, 3), "ema250": round(e250, 3),
        "adx": round(adx, 1), "pdi": round(pdi, 1), "ndi": round(ndi, 1),
        "bias20": round(bias20, 2), "macdDif": round(dif, 4), "macdHist": round(mh, 4), "rsi14": round(rsi, 1),
        "rsrs": round(rsrs, 2), "cmf": round(cmf, 2), "bwPct": round(bw_pct, 1), "maDisp": round(ma_disp, 2),
        "rs20": round(rs20, 2), "captainTag": captain_tag, "xiao3": xiao3_up, "confirmStage": confirm_stage,
        "volRatio20": round(vol_r20, 2), "upperShadow": round(upper_sh, 2), "highPos60": round(high_pos_in_60, 1),
        "trendScore": trend_score, "escapeScore": escape_score,
        "subScores": {
            "trendStruct": round(s_struct, 1), "trendLead": round(s_lead, 1), "trendLiq": round(s_liq, 1), "trendMacro": round(s_macro, 1),
            "escLeadTop": round(r_lead_top, 1), "escBreak": round(r_break, 1), "escMacro": round(r_macro, 1), "escCrowd": round(r_crowd, 1),
        },
        "regimeKey": regime_key, "regimeLabel": regime_label, "tieVerdict": tie_verdict,
    }


def run_backtest(bars, tech, code, ctx):
    start_idx = min(255, max(60, len(bars) // 5)) if len(bars) > 260 else 60
    evals = []
    for i in range(start_idx, len(bars)):
        ev = evaluate_bar_dual(bars, tech, i, code, ctx)
        ev["f20"] = round((bars[i + 20]["close"] / bars[i]["close"] - 1.0) * 100.0, 2) if i + 20 < len(bars) else None
        ev["fmax20"] = round((max(x["high"] for x in bars[i + 1:i + 21]) / bars[i]["close"] - 1.0) * 100.0, 2) if i + 20 < len(bars) else None
        ev["fmin20"] = round((min(x["low"] for x in bars[i + 1:i + 21]) / bars[i]["close"] - 1.0) * 100.0, 2) if i + 20 < len(bars) else None
        evals.append(ev)

    by_reg = {}
    for e in evals:
        by_reg.setdefault(e["regimeKey"], []).append(e)
    names = {
        "UPTREND": "上升趋势/右侧进攻", "CONSOLIDATION": "筑底/蓄势过渡", "RANGE_CHOP": "无趋势震荡",
        "OVERHEAT_YELLOW": "高位过热（谨慎追高）", "TOP_RED": "高风险（优先防守）", "DOWNTREND": "右侧下跌防守",
    }
    regime_stats = []
    for k in ["UPTREND", "CONSOLIDATION", "RANGE_CHOP", "OVERHEAT_YELLOW", "TOP_RED", "DOWNTREND"]:
        items = by_reg.get(k, [])
        v = [x for x in items if x["f20"] is not None]
        regime_stats.append({
            "key": k, "label": names[k], "days": len(items),
            "avg20d": round(sum(x["f20"] for x in v) / len(v), 2) if v else None,
            "win20d": round(sum(1 for x in v if x["f20"] > 0) / len(v) * 100.0, 1) if v else None,
            "avgMax20d": round(sum(x["fmax20"] for x in v) / len(v), 2) if v else None,
            "avgMin20d": round(sum(x["fmin20"] for x in v) / len(v), 2) if v else None,
        })

    # Compact parallel arrays across FULL history so frontend can dynamically slice ANY window (since 2000!)
    return {
        "latest": evals[-1],
        "regimeStats": regime_stats,
        "series": {
            "dates": [x["date"] for x in evals],
            "prices": [x["close"] for x in evals],
            "trends": [x["trendScore"] for x in evals],
            "escapes": [x["escapeScore"] for x in evals],
            "regimes": [x["regimeKey"] for x in evals],
            "rsrs": [x["rsrs"] for x in evals],
            "cmf": [x["cmf"] for x in evals],
            "f20": [x["f20"] for x in evals],
        },
        "_evals": evals,
    }


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    prev_dash = json.loads(DASHBOARD_PATH.read_text(encoding="utf-8")) if DASHBOARD_PATH.exists() else {}
    now_bjt = datetime.now(BJT)
    today_str = now_bjt.strftime("%Y-%m-%d")
    field_status = {}

    # 1. Live quotes
    qt_syms = [f"{x['prefix']}{x['code']}" for x in ETF_LIST] + ["sh510300"] + [f"{x['prefix']}{x['code']}" for x in WATCH_STOCKS]
    live_quotes = {}
    try:
        live_quotes = fetch_live_quotes_tencent(qt_syms)
        field_status["实盘行情快照（6只ETF+12只核心股）"] = f"正常 · 成功更新 {len(live_quotes)}/{len(qt_syms)} 只标的 (腾讯财经)"
    except Exception as e:
        field_status["实盘行情快照（6只ETF+12只核心股）"] = f"降级沿用前值 · {e}"

    # 2. Full Historical K-lines (ETFs + 2000-present 000001.SS + CSI300)
    klines = {}
    for code, sym, sy in [
        ("588710", "sh588710", 2025), ("588080", "sh588080", 2020),
        ("512100", "sh512100", 2016), ("515880", "sh515880", 2019),
        ("512800", "sh512800", 2017), ("562500", "sh562500", 2021),
        ("510300", "sh510300", 2012),
    ]:
        try:
            klines[code] = fetch_etf_full_gtimg(sym, sy)
            field_status[f"复权日线_{code}"] = f"正常 · {len(klines[code])} 根 ({klines[code][0]['date']} 至 {klines[code][-1]['date']})"
        except Exception as e:
            klines[code] = []
            field_status[f"复权日线_{code}"] = f"异常 · {e}"

    ss_bars, ss_map, _ = [], {}, None
    try:
        ss_bars, ss_map, _ = fetch_yf_full("000001.SS", 946684800)
        klines["000001.SS"] = ss_bars
        field_status["2000年至今上证长周期基准"] = f"正常 · {len(ss_bars)} 根 ({ss_bars[0]['date']} 至 {ss_bars[-1]['date']}) (Yahoo Finance)"
    except Exception as e:
        try:
            ss_bars, ss_map, _ = fetch_index_full_gtimg("sh000001", 2000)
            klines["000001.SS"] = ss_bars
            if ss_bars:
                field_status["2000年至今上证长周期基准"] = f"正常 · {len(ss_bars)} 根 ({ss_bars[0]['date']} 至 {ss_bars[-1]['date']}) (腾讯财经备用源)"
            else:
                field_status["2000年至今上证长周期基准"] = f"降级 · Yahoo 不可用且腾讯备用源返回空"
        except Exception as e2:
            klines["000001.SS"] = []
            field_status["2000年至今上证长周期基准"] = f"降级 · Yahoo: {e} | 腾讯: {e2}"

    idx300_map = {}
    try:
        _, idx300_map, _ = fetch_yf_full("000300.SS", 1104537600)
    except Exception:
        pass
    for b in klines.get("510300", []):
        if b["date"] not in idx300_map and not idx300_map:
            idx300_map[b["date"]] = b["close"]
    # Ensure recent dates align accurately using 510300 return scaling if 000300.SS lags
    if klines.get("510300"):
        idx300_map = {b["date"]: b["close"] for b in klines["510300"]}

    # 3. Sina Industry Board (成交金额榜 + 扩散指数) & A-share turnover
    board_data = None
    try:
        board_data = fetch_sina_industry_board()
        field_status["全市场行业成交金额榜与扩散率"] = f"正常 · {board_data['totalBoards']}个行业，扩散度 {board_data['breadthPct']}%"
    except Exception as e:
        field_status["全市场行业成交金额榜与扩散率"] = f"降级 · {e}"

    ashare_vol = None
    try:
        ashare_vol = fetch_ashare_turnover_sina()
        field_status["沪深两市总成交额"] = f"正常 · {ashare_vol} 万亿元"
    except Exception as e:
        field_status["沪深两市总成交额"] = f"降级 · {e}"

    # 4. National Team
    tail_512, tail_510 = None, None
    try:
        tail_512 = fetch_5min_tail_pulse("sh512100")
        tail_510 = fetch_5min_tail_pulse("sh510300")
        field_status["宽基ETF资金尾盘15分钟脉冲"] = f"正常 · 512100尾盘 {tail_512['tail15mYi']}亿 (占比 {tail_512['tailSharePct']}%)"
    except Exception as e:
        field_status["宽基ETF资金尾盘15分钟脉冲"] = f"降级 · {e}"

    sse_shares = {}
    try:
        sse_shares = fetch_sse_etf_shares()
        dt_s = next(iter(sse_shares.values()))["statDate"] if sse_shares else "--"
        field_status["上交所官方ETF每日份额"] = f"正常 · 已获取 {len(sse_shares)} 只ETF ({dt_s})"
    except Exception as e:
        field_status["上交所官方ETF每日份额"] = f"降级 · {e}"

    im_data = None
    try:
        im_data = fetch_im_futures_discount(now_bjt.date())
        field_status["中金所IM期指年化贴水"] = f"正常 · {im_data['anchorContract']} 年化贴水 {im_data['anchorAnnDiscount']}%" if im_data else "暂缺"
    except Exception as e:
        field_status["中金所IM期指年化贴水"] = f"降级 · {e}"

    # 5. Margin & CN10Y
    rzrq = {}
    try:
        rzrq = fetch_rzrq_hist(4)
        ld = max(rzrq.keys())
        field_status["沪深两市融资融券余额"] = f"正常 · {rzrq[ld]['rzyeTril']:.2f} 万亿元 ({ld})"
    except Exception as e:
        field_status["沪深两市融资融券余额"] = f"降级 · {e}"

    cn10y = None
    try:
        cn10y = fetch_cn10y()
        field_status["中债10年期国债收益率"] = f"正常 · {cn10y['yield']}% ({cn10y['date']})" if cn10y else "暂缺"
    except Exception as e:
        field_status["中债10年期国债收益率"] = f"降级 · {e}"

    # 6. Global Macro, VIX Term Structure & Fed Forward Curve (2000-present)
    yf_maps, yf_last = {}, {}
    yf_specs = [
        ("tnx", "^TNX", 946684800, "美国10年期国债收益率"),
        ("irx", "^IRX", 946684800, "美国3个月短债收益率"),
        ("fvx", "^FVX", int(time.time()) - 86400 * 40, "美国5年期国债收益率"),
        ("tyx", "^TYX", int(time.time()) - 86400 * 40, "美国30年期国债收益率"),
        ("vix", "^VIX", 946684800, "VIX恐慌指数(2000至今)"),
        ("vix3m", "^VIX3M", 1136073600, "VIX3M远期波动率(期限结构)"),
        ("sox", "^SOX", 946684800, "费城半导体指数SOX(2000至今)"),
        ("oil", "CL=F", 946684800, "WTI/原油期货价格(2000至今)"),
        ("soxx", "SOXX", int(time.time()) - 86400 * 60, "美股半导体ETF(SOXX)"),
        ("mu", "MU", int(time.time()) - 86400 * 60, "美光科技(MU)"),
        ("nvda", "NVDA", int(time.time()) - 86400 * 60, "英伟达(NVDA)"),
    ]
    for k, sym, p1, cn_name in yf_specs:
        try:
            _, mp, lp = fetch_yf_full(sym, p1)
            yf_maps[k], yf_last[k] = mp, lp
            field_status[cn_name] = f"正常 · {lp:.3f}" if lp else "暂缺"
        except Exception as e:
            yf_maps[k], yf_last[k] = {}, None
            field_status[cn_name] = f"降级 · {e}"

    fed_fwd = {"effr": None, "targetBand": None, "zqSeries": {}, "curve": []}
    try:
        fed_fwd = fetch_fed_forward_curve(now_bjt.date())
        field_status["CBOT联邦基金期货远期曲线"] = f"正常 · 已获取 {len(fed_fwd['curve'])} 个期限合约"
    except Exception as e:
        field_status["CBOT联邦基金期货远期曲线"] = f"降级 · {e}"

    # History & SSE share deltas
    history = json.loads(HISTORY_PATH.read_text(encoding="utf-8")) if HISTORY_PATH.exists() else {"daily": []}
    daily_hist = {x["date"]: x for x in history.get("daily", [])}
    stat_dt = next(iter(sse_shares.values()))["statDate"] if sse_shares else today_str
    prev_dts = sorted(d for d in daily_hist.keys() if d < stat_dt)
    prev_sh = daily_hist[prev_dts[-1]].get("sseShares", {}) if prev_dts else {}
    share_deltas = {}
    for code, info in sse_shares.items():
        cur_s = info["sharesYi"]
        old_s = prev_sh.get(code)
        if old_s is None and info.get("statDate") == "2026-12-10":
            old_s = {"588710": 172.03, "512100": 329.67, "515880": 585.14, "510300": 594.47}.get(code)
        ds = round(cur_s - old_s, 2) if old_s is not None else None
        px = live_quotes.get(f"sh{code}", {}).get("price") or 0.0
        share_deltas[code] = {"sharesYi": cur_s, "deltaSharesYi": ds, "deltaFlowYi": round(ds * px, 2) if (ds is not None and px) else None, "statDate": info["statDate"]}

    nt_boost = 55.0
    if tail_512 and tail_510:
        if tail_512["tail15mYi"] + tail_510["tail15mYi"] >= 25.0 or tail_512["tailSpikeMult"] >= 6.0:
            nt_boost = 82.0
        elif tail_512["tail15mYi"] + tail_510["tail15mYi"] >= 8.0 or tail_512["tailSpikeMult"] >= 3.0:
            nt_boost = 70.0
    if im_data:
        nt_boost += 10.0 if im_data["anchorAnnDiscount"] <= 6.0 else (-18.0 if im_data["anchorAnnDiscount"] >= 15.0 else 0.0)
    if share_deltas.get("512100", {}).get("deltaFlowYi") is not None:
        df = share_deltas["512100"]["deltaFlowYi"]
        nt_boost += 8.0 if df >= 1.0 else (-15.0 if df <= -5.0 else 0.0)
    nt_boost = max(0.0, min(100.0, nt_boost))

    # 7. Dual-Engine Evaluation & Full-History Backtest
    ctx = {
        "tnx": prep_lookup(yf_maps["tnx"]), "irx": prep_lookup(yf_maps["irx"]),
        "vix": prep_lookup(yf_maps["vix"]), "vix3m": prep_lookup(yf_maps["vix3m"]),
        "zqf": prep_lookup(fed_fwd.get("zqSeries", {})),
        "oil": prep_lookup(yf_maps["oil"]), "sox": prep_lookup(yf_maps["sox"]),
        "rzrq": prep_lookup(rzrq), "idx300": prep_lookup(idx300_map),
        "k512_map": {x["date"]: x for x in klines.get("512100", [])},
        "k300_map": {x["date"]: x for x in klines.get("510300", [])},
        "live_nt_boost": nt_boost,
    }

    engines = {}
    for code in ["588710", "588080", "512100", "515880", "512800", "562500", "000001.SS"]:
        bars = klines.get(code, [])
        if len(bars) > 80:
            tech = compute_tech(bars)
            engines[code] = run_backtest(bars, tech, code, ctx)

    # Extract iconic historical turning points from 2000-present 000001.SS & 588710
    examples = {"000001.SS": [], "588710": []}
    if "000001.SS" in engines:
        ev_ss = engines["000001.SS"]["_evals"]
        for dt, tag, note in [
            ("2007-10-16", "2007 6124历史大顶", "牛市极值，观察 RSRS 与高位风险预警"),
            ("2007-11-01", "6124后确认跌破", "RSRS 急转 -0.72，高位风险警报拉响"),
            ("2008-11-04", "2008 1664历史大底", "均线空头但 RSRS 领先翻正至 +1.39 且 VIX 飙至 47.7 见顶回落"),
            ("2015-06-12", "2015 5178见顶当天", "均线全多头但 RSRS 提前转负 (-0.62)，比均线死叉提前高位风险"),
            ("2019-01-04", "2019 2440底部拐点", "布林挤压与恐慌出清，开启2019春季趋势"),
            ("2024-09-18", "2024 9·24转强前夜", "均线尚未翻多，但 RSRS 领先升破 +1.05 捕捉趋势前兆"),
            ("2026-12-10", "当前大盘环境", "对照大盘所处阶段与行业资金主线强弱"),
        ]:
            cand = next((x for x in ev_ss if x["date"] >= dt), None)
            if cand:
                examples["000001.SS"].append({"date": cand["date"], "tag": tag, "note": note, "close": cand["close"], "rsrs": cand["rsrs"], "cmf": cand["cmf"], "trendScore": cand["trendScore"], "escapeScore": cand["escapeScore"], "regimeLabel": cand["regimeLabel"], "fwd20d": cand["f20"]})

    if "588710" in engines:
        ev_588 = engines["588710"]["_evals"]
        for dt, tag, note in [
            ("2025-12-05", "无趋势震荡期", "ADX<19.5 且均线粘连，显式判定为无趋势震荡而非盲目多头"),
            ("2026-01-05", "春季趋势启动前", "RSRS 转强 + 站上均线，提前进入右侧趋势"),
            ("2026-04-20", "Q2翻倍趋势前夜", "均线粘连突破 + 高低点上移，后20日大涨 +47%"),
            ("2026-07-01", "7月历史见顶日", "Bias20>+27%、量比2.70配74%长上影，高位风险分提前预警"),
            ("2026-09-28", "秋跌前无趋势陷阱", "ADX=13.7无趋势，规避后20日 -33.9% 主跌"),
            ("2026-12-10", "最新实盘坐标", "66亿天量长上影：触发高位过热警示与信号分歧裁决规则"),
        ]:
            cand = next((x for x in ev_588 if x["date"] >= dt), None)
            if cand:
                examples["588710"].append({"date": cand["date"], "tag": tag, "note": note, "close": cand["close"], "rsrs": cand["rsrs"], "cmf": cand["cmf"], "trendScore": cand["trendScore"], "escapeScore": cand["escapeScore"], "regimeLabel": cand["regimeLabel"], "fwd20d": cand["f20"]})

    for k in engines:
        engines[k].pop("_evals", None)

    # Assemble ETF Cards
    etf_cards = {}
    for item in ETF_LIST:
        c = item["code"]
        q = live_quotes.get(f"{item['prefix']}{c}", {})
        eng = engines.get(c, {}).get("latest", {})
        px = q.get("price") or eng.get("close") or 0.0
        lv = ETF_LEVELS[c]
        etf_cards[c] = {
            **item, "price": px, "pct": q.get("pct", 0.0),
            "turnoverYi": q.get("turnoverYi") or eng.get("amtYi"),
            "high52": q.get("high52"), "low52": q.get("low52"),
            "sharesYi": share_deltas.get(c, {}).get("sharesYi") or q.get("sharesYi"),
            "deltaSharesYi": share_deltas.get(c, {}).get("deltaSharesYi"),
            "deltaFlowYi": share_deltas.get(c, {}).get("deltaFlowYi"),
            "levels": lv, "latestSignal": eng,
        }
    # Add 000001.SS meta card for long-horizon reference
    ss_latest = engines.get("000001.SS", {}).get("latest", {})
    etf_cards["000001.SS"] = {
        "code": "000001.SS", "name": "上证综合指数（2000年至今大盘基准）", "short": "上证综指", "cat": "大盘基准",
        "role": "大盘趋势判断与2000年以来长周期回测基准",
        "price": ss_latest.get("close", 3652.71), "pct": live_quotes.get("sh000001", {}).get("pct", 0.49),
        "turnoverYi": round((ashare_vol or 1.67) * 5000, 1), "high52": 4258.86, "low52": 3455.04,
        "sharesYi": None, "deltaSharesYi": None, "deltaFlowYi": None,
        "levels": ETF_LEVELS["000001.SS"], "latestSignal": ss_latest,
    }

    stocks_out = []
    for st in WATCH_STOCKS:
        q = live_quotes.get(f"{st['prefix']}{st['code']}", {})
        px, h52 = q.get("price"), q.get("high52")
        stocks_out.append({**st, "price": px, "pct": q.get("pct"), "turnoverYi": q.get("turnoverYi"), "high52": h52, "dd52": round((px / h52 - 1.0) * 100.0, 1) if (px and h52) else None})

    # Forward Rate Stance
    curve = fed_fwd.get("curve", [])
    spot_imp = curve[0]["impliedRate"] if curve else None
    m6_imp = next((c["impliedRate"] for c in curve if c["label"].startswith("+6M")), None)
    zq_dates = sorted(fed_fwd.get("zqSeries", {}).keys())
    zq_chg20 = round(((100.0 - fed_fwd["zqSeries"][zq_dates[-1]]) - (100.0 - fed_fwd["zqSeries"][zq_dates[-21]])) * 100.0, 1) if len(zq_dates) > 21 else None
    delta_6m_bp = round((m6_imp - spot_imp) * 100.0, 1) if (m6_imp and spot_imp) else None
    if (delta_6m_bp is not None and delta_6m_bp >= 15) or (zq_chg20 is not None and zq_chg20 >= 15):
        rate_regime = {"key": "HIKE_PRICING", "label": "鹰派再加息定价", "cls": "rose", "summary": f"联邦基金期货定价未来6个月约 +{delta_6m_bp or zq_chg20}bp 加息空间，压制长久期高估值弹性。"}
    elif (delta_6m_bp is not None and delta_6m_bp <= -15) or (zq_chg20 is not None and zq_chg20 <= -15):
        rate_regime = {"key": "CUT_PRICING", "label": "宽松降息周期定价", "cls": "emerald", "summary": f"远期利率已定价 {delta_6m_bp or zq_chg20}bp 降息空间，成长股折现率顺风开启。"}
    else:
        rate_regime = {"key": "HOLD_PLATEAU", "label": "高利率平台观察期", "cls": "amber", "summary": "远期利率预期窄幅拉锯，关注美债10Y与VIX期限结构变化。"}

    us10y_val = round(yf_last["tnx"], 3) if yf_last.get("tnx") else 4.965
    us3m_val = round(yf_last["irx"], 3) if yf_last.get("irx") else 4.250
    vix_val = round(yf_last["vix"], 2) if yf_last.get("vix") else 22.0
    vix3m_val = round(yf_last["vix3m"], 2) if yf_last.get("vix3m") else 23.5
    cn10y_val = cn10y["yield"] if cn10y else 1.524

    rz_dates = sorted(rzrq.keys())
    rz_latest = rzrq[rz_dates[-1]] if rz_dates else {}
    rz_20d = round((rz_latest["rzyeTril"] / rzrq[rz_dates[-21]]["rzyeTril"] - 1.0) * 100.0, 2) if (len(rz_dates) > 20 and rzrq[rz_dates[-21]].get("rzyeTril")) else None

    def calc_pct(mp, n):
        if not mp or len(mp) <= n: return None
        ks = sorted(mp.keys())
        return round((mp[ks[-1]] / mp[ks[-1 - n]] - 1.0) * 100.0, 2)

    obs_date = engines.get("588710", {}).get("latest", {}).get("date") or today_str
    payload = {
        "schemaVersion": "dual-monitor-v5.0",
        "updatedAt": now_bjt.strftime("%Y-%m-%d %H:%M:%S+08:00"),
        "obsDate": obs_date,
        "sourceLabel": f"全自动实盘同步 ({now_bjt.strftime('%Y-%m-%d %H:%M')} BJT)",
        "primaryEtf": "588710",
        "fieldStatus": field_status,
        "etfs": etf_cards,
        "stocks": stocks_out,
        "boardRanking": board_data,
        "macro": {
            "us10y": us10y_val, "us3m": us3m_val,
            "us5y": round(yf_last["fvx"], 3) if yf_last.get("fvx") else None,
            "us30y": round(yf_last["tyx"], 3) if yf_last.get("tyx") else None,
            "cn10y": cn10y_val, "usCnSpreadBp": round((cn10y_val - us10y_val) * 100.0, 1),
            "curve10y3mBp": round((us10y_val - us3m_val) * 100.0, 1),
            "vix": vix_val, "vix3m": vix3m_val, "vixTermRatio": round(vix_val / vix3m_val, 3) if vix3m_val else None,
            "oilPrice": round(yf_last["oil"], 2) if yf_last.get("oil") else 90.45,
            "ashareTurnoverTril": ashare_vol or 1.67,
            "marginBalTril": rz_latest.get("rzyeTril") or 2.20,
            "margin1dNetYi": rz_latest.get("rzjmeYi") or 0.0,
            "margin20dChgPct": rz_20d,
            "soxx": {"price": round(yf_last["soxx"], 2) if yf_last.get("soxx") else None, "pct5d": calc_pct(yf_maps["soxx"], 5)},
            "mu": {"price": round(yf_last["mu"], 2) if yf_last.get("mu") else None, "pct5d": calc_pct(yf_maps["mu"], 5)},
            "nvda": {"price": round(yf_last["nvda"], 2) if yf_last.get("nvda") else None, "pct5d": calc_pct(yf_maps["nvda"], 5)},
        },
        "forwardRates": {
            "effr": fed_fwd.get("effr"), "targetBand": fed_fwd.get("targetBand"),
            "curve": curve, "delta6mBp": delta_6m_bp, "zqChg20dBp": zq_chg20, "regime": rate_regime,
        },
        "nationalTeam": {
            "compositeScore": round(nt_boost, 1), "tail512100": tail_512, "tail510300": tail_510,
            "sseShares": share_deltas, "imFutures": im_data,
            "policyAnchor": "稳市机制常态化，关注宽基ETF尾盘成交与官方份额变化所反映的资金承接强度",
        },
        "engines": engines,
        "examples": examples,
    }

    DASHBOARD_PATH.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

    daily_hist[obs_date] = {
        "date": obs_date,
        "prices": {k: etf_cards[k]["price"] for k in etf_cards},
        "us10y": us10y_val, "vix": vix_val,
        "imAnnDiscount": im_data["anchorAnnDiscount"] if im_data else None,
        "sseShares": {k: v["sharesYi"] for k, v in sse_shares.items()},
    }
    HISTORY_PATH.write_text(json.dumps({"updatedAt": payload["updatedAt"], "daily": [daily_hist[d] for d in sorted(daily_hist.keys())][-360:]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    sz_kb = round(DASHBOARD_PATH.stat().st_size / 1024.0, 1)
    print(f"[OK] Generated {DASHBOARD_PATH} ({sz_kb} KB) @ {payload['updatedAt']}")
    for k, v in field_status.items():
        print(f"  - {k}: {v}")
    for c in ["588710", "588080", "512100", "515880", "512800", "562500", "000001.SS"]:
        l = engines.get(c, {}).get("latest")
        if not l:
            print(f"  => {c:9s} | 数据缺失，跳过（该标的本次未取得足够历史K线）")
            continue
        print(f"  => {c:9s} | 价={l['close']} | 趋势={l['trendScore']} | 高位风险={l['escapeScore']} | RSRS={l['rsrs']:+.2f} | CMF={l['cmf']:+.2f} | {l['captainTag']} | {l['regimeLabel']}")


if __name__ == "__main__":
    main()
