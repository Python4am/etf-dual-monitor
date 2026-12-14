#!/usr/bin/env python3
"""
ETF 趋势与风险协同监测系统 · 每日全自动抓取与量化回测引擎 (v8.1)
==================================================================
核心覆盖：
  - 主焦点：588710 科创半导体设备ETF华泰柏瑞
  - 扩展监控：588080 科创50ETF易方达、512100 中证1000ETF南方、515880 通信ETF国泰、512800 银行ETF华宝、562500 机器人ETF华夏
  - 2000年至今长周期基准：000001.SS 上证综指（6,500+ 交易日全周期回测）
v7.0 前瞻拐点预警与全动态体系：
  - 波动率归一化 Bias20/Bias60 滚动 Z-score（适配高波芯片到低波红利不同振幅）
  - 四维真顶底背离（RSI / MACD_DIF / RSRS / CMF）+ 狄马克 TD9 九转 + KDJ(9,3,3) + ATR14 破位尺
  - 底部背离超跌反转早捕 + 高位避雷针/反包破位预警 + 干净阳线主升保护盾 + 双向对称压制
  - 每日自适应五档价位（60日枢轴 + EMA20/60 + ATR14），彻底告别静态价位硬编码
  - 实盘当日日线自动拼接（解决收盘后复权历史源延迟），60 日结论演变档案 + 10 条经典投研规律自动匹配
"""

import bisect
import calendar
from concurrent.futures import ThreadPoolExecutor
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
    {"code": "588710", "prefix": "sh", "name": "科创半导体设备ETF华泰柏瑞", "short": "科创半导体设备", "cat": "主焦点·国产设备", "role": "国产晶圆设备趋势弹性引擎", "assetRole": "MOMENTUM_TREND"},
    {"code": "588080", "prefix": "sh", "name": "科创50ETF易方达", "short": "科创50ETF", "cat": "硬科技宽基", "role": "科创板大盘科技总风向标", "assetRole": "MOMENTUM_TREND"},
    {"code": "512100", "prefix": "sh", "name": "中证1000ETF南方", "short": "中证1000ETF", "cat": "中小盘宽基", "role": "汇金平准锚 × 小盘流动性基准", "assetRole": "MOMENTUM_TREND"},
    {"code": "515880", "prefix": "sh", "name": "通信ETF国泰", "short": "通信ETF国泰", "cat": "海外算力链", "role": "CPO/光通信估值修复与海外映射", "assetRole": "MOMENTUM_TREND"},
    {"code": "512800", "prefix": "sh", "name": "银行ETF华宝", "short": "银行ETF华宝", "cat": "红利防御锚", "role": "低波红利避险与风格跷跷板锚", "assetRole": "DIVIDEND_DEFENSE"},
    {"code": "562500", "prefix": "sh", "name": "机器人ETF华夏", "short": "机器人ETF华夏", "cat": "AI具身智能", "role": "人形机器人与工控高弹性赛道", "assetRole": "MOMENTUM_TREND"},
]

ASSET_ROLE_MAP = {item["code"]: item["assetRole"] for item in ETF_LIST}
ASSET_ROLE_MAP["000001.SS"] = "MOMENTUM_TREND"

WATCH_STOCKS = [
    # 588710 科创半导体设备ETF
    {"code": "688120", "prefix": "sh", "name": "华海清科", "etf": "588710", "cat": "核心权重", "weight": "第1重仓 (10.38%)", "note": "CMP抛光设备龙头，Q3净利+53.5%，合同负债扩容"},
    {"code": "688012", "prefix": "sh", "name": "中微公司", "etf": "588710", "cat": "核心权重", "weight": "第2重仓 (9.98%)", "note": "前道刻蚀龙头，Q3净利13.09亿(+159%)"},
    {"code": "688361", "prefix": "sh", "name": "中科飞测", "etf": "588710", "cat": "核心权重", "weight": "第3重仓 (8.58%)", "note": "半导体量检测龙头，低国产化率高弹性先锋"},
    {"code": "688072", "prefix": "sh", "name": "拓荆科技", "etf": "588710", "cat": "核心权重", "weight": "第4重仓 (6.85%)", "note": "薄膜沉积PECVD/ALD龙头，合同负债约49亿"},
    {"code": "002371", "prefix": "sz", "name": "北方华创", "etf": "588710", "cat": "行业总锚", "weight": "主板设备总龙头", "note": "全品类平台龙头，在手订单排产至2027Q3"},
    {"code": "688082", "prefix": "sh", "name": "盛美上海", "etf": "588710", "cat": "分化警示", "weight": "第8重仓 (5.12%)", "note": "清洗设备，Q3单季净利承压，观察业绩分化"},
    {"code": "688037", "prefix": "sh", "name": "芯源微", "etf": "588710", "cat": "分化警示", "weight": "第5重仓 (5.87%)", "note": "涂胶显影/键合，跟踪HBM临时键合订单兑现"},
    # 588080 科创50ETF易方达
    {"code": "688981", "prefix": "sh", "name": "中芯国际", "etf": "588080", "cat": "核心权重", "weight": "科创50第1重仓", "note": "晶圆代工总龙头，产能利用率与资本开支风向标"},
    {"code": "688041", "prefix": "sh", "name": "海光信息", "etf": "588080", "cat": "核心权重", "weight": "科创50前3重仓", "note": "国产AI算力DCU与高端CPU核心龙头"},
    {"code": "688256", "prefix": "sh", "name": "寒武纪", "etf": "588080", "cat": "核心权重", "weight": "科创50高弹性锚", "note": "国产AI芯片情绪与高估值弹性标杆"},
    {"code": "688008", "prefix": "sh", "name": "澜起科技", "etf": "588080", "cat": "核心权重", "weight": "科创50核心重仓", "note": "DDR5内存接口芯片全球龙头，业绩确定性强"},
    {"code": "688111", "prefix": "sh", "name": "金山办公", "etf": "588080", "cat": "核心权重", "weight": "科创50软件权重", "note": "AI应用与办公软件核心权重，反映软硬件轮动"},
    # 515880 通信ETF国泰
    {"code": "300308", "prefix": "sz", "name": "中际旭创", "etf": "515880", "cat": "核心权重", "weight": "通信ETF第1重仓", "note": "800G/1.6T光模块全球龙头，锚定北美CSP资本开支"},
    {"code": "300502", "prefix": "sz", "name": "新易盛", "etf": "515880", "cat": "核心权重", "weight": "通信ETF第2重仓", "note": "高速光模块核心弹性，紧盯主力资金回流持续性"},
    {"code": "300394", "prefix": "sz", "name": "天孚通信", "etf": "515880", "cat": "核心权重", "weight": "光器件上游龙头", "note": "光引擎与无源器件核心标的，高毛利验证景气度"},
    {"code": "000063", "prefix": "sz", "name": "中兴通讯", "etf": "515880", "cat": "核心权重", "weight": "国内算力+通信锚", "note": "国内运营商与政企服务器大市值压舱石"},
    {"code": "002384", "prefix": "sz", "name": "东山精密", "etf": "515880", "cat": "分化警示", "weight": "PCB/消费电子权重", "note": "关注现金短债比改善及H股折价锚修复"},
    # 512800 银行ETF华宝
    {"code": "600036", "prefix": "sh", "name": "招商银行", "etf": "512800", "cat": "核心权重", "weight": "银行ETF第1重仓", "note": "零售银行标杆，兼具高股息与顺周期弹性"},
    {"code": "601166", "prefix": "sh", "name": "兴业银行", "etf": "512800", "cat": "核心权重", "weight": "股份行核心权重", "note": "低估值高股息股份行代表，对宽信用敏感"},
    {"code": "601398", "prefix": "sh", "name": "工商银行", "etf": "512800", "cat": "红利压舱", "weight": "国有大行总锚", "note": "国家队与险资长期底仓，市场避险情绪风向标"},
    {"code": "601288", "prefix": "sh", "name": "农业银行", "etf": "512800", "cat": "红利压舱", "weight": "国有大行核心", "note": "息差韧性与高股息防守属性突出"},
    {"code": "600919", "prefix": "sh", "name": "江苏银行", "etf": "512800", "cat": "成长城商", "weight": "头部城商行权重", "note": "江浙高景气城商行代表，净利增速领先"},
    # 562500 机器人ETF华夏
    {"code": "300124", "prefix": "sz", "name": "汇川技术", "etf": "562500", "cat": "核心权重", "weight": "机器人第1重仓", "note": "工控自动化与人形机器人执行器总龙头"},
    {"code": "002230", "prefix": "sz", "name": "科大讯飞", "etf": "562500", "cat": "核心权重", "weight": "AI大脑核心权重", "note": "具身智能大模型与语音交互核心标的"},
    {"code": "688169", "prefix": "sh", "name": "石头科技", "etf": "562500", "cat": "核心权重", "weight": "服务机器人龙头", "note": "出海清洁机器人龙头，现金流与盈利质量高"},
    {"code": "688017", "prefix": "sh", "name": "绿的谐波", "etf": "562500", "cat": "核心权重", "weight": "谐波减速器龙头", "note": "人形机器人核心关节国产化高弹性标杆"},
    {"code": "601689", "prefix": "sh", "name": "拓普集团", "etf": "562500", "cat": "核心权重", "weight": "执行器总成龙头", "note": "机器人电驱执行器与热管理核心供应链"},
]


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
            raw_dt = str(vals[30] or "").strip()
            dt_str = None
            if len(raw_dt) >= 8 and raw_dt[:8].isdigit():
                dt_str = f"{raw_dt[:4]}-{raw_dt[4:6]}-{raw_dt[6:8]}"
            elif len(raw_dt) >= 10 and raw_dt[4] == "-":
                dt_str = raw_dt[:10]
            vol_lots = float(vals[6] or 0)
            turn_yi = float(vals[37] or 0) / 10000.0
            out[key] = {
                "date": dt_str,
                "price": round(px, 3),
                "prevClose": round(float(vals[4] or 0), 3),
                "open": round(float(vals[5] or px), 3),
                "high": round(float(vals[33] or px), 3),
                "low": round(float(vals[34] or px), 3),
                "vol": vol_lots,
                "pct": round(float(vals[32] or 0), 2),
                "turnoverYi": round(turn_yi, 2),
                "high52": round(float(vals[67]), 3) if len(vals) > 67 and vals[67] not in ("", "-1") else None,
                "low52": round(float(vals[68]), 3) if len(vals) > 68 and vals[68] not in ("", "-1") else None,
                "sharesYi": round(float(vals[72]) / 1e8, 2) if len(vals) > 72 and vals[72] not in ("", "0") else None,
            }
        except ValueError:
            continue
    return out


def stitch_live_bar(bars, live_q, is_index=False):
    """Ensure today's intraday/post-close OHLCV bar from qt.gtimg.cn is appended or updated."""
    if not live_q or not live_q.get("date") or not live_q.get("price"):
        return bars
    dt = live_q["date"]
    px = float(live_q["price"])
    o = float(live_q.get("open") or px)
    hi = max(float(live_q.get("high") or px), px, o)
    lo = min(float(live_q.get("low") or px), px, o)
    if o <= 0 or hi <= 0 or lo <= 0:
        return bars
    vol = float(live_q.get("vol") or 0.0)
    turn_yi = float(live_q.get("turnoverYi") or 0.0)
    amt = turn_yi * 1e8 if turn_yi > 0 else (vol * px if is_index else vol * 100.0 * px)
    new_bar = {"date": dt, "open": o, "close": px, "high": hi, "low": lo, "vol": vol, "amt": amt}
    if not bars:
        return [new_bar]
    last_dt = bars[-1]["date"]
    if dt > last_dt:
        bars.append(new_bar)
    elif dt == last_dt:
        bars[-1] = new_bar
    return bars


def fetch_kline_em_fqt(symbol, beg_date="20100101"):
    """Hot-fallback split-adjusted daily K-line source via Eastmoney push2his."""
    is_sh = symbol.startswith("sh")
    code = symbol[2:]
    secid = f"{1 if is_sh else 0}.{code}"
    url = (
        f"https://push2his.eastmoney.com/api/qt/stock/kline/get?"
        f"secid={secid}&klt=101&fqt=1&beg={beg_date}&end=20500101"
        f"&fields1=f1,f2&fields2=f51,f52,f53,f54,f55,f56,f57"
    )
    r = safe_request(url, is_cn=True, headers={"Referer": "https://quote.eastmoney.com/"}, timeout=12, retries=2)
    klines = (r.json().get("data") or {}).get("klines") or []
    out = []
    for row in klines:
        parts = row.split(",")
        if len(parts) < 7:
            continue
        try:
            o, c, h, l, v, a = float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4]), float(parts[5]), float(parts[6])
            if c > 0:
                out.append({"date": parts[0], "open": o, "close": c, "high": h, "low": l, "vol": v, "amt": a})
        except ValueError:
            continue
    return out


def fetch_stock_short_metrics(symbol, live_q=None):
    """Fetch 45 daily split-adjusted bars for constituent stocks + stitch today's live bar."""
    try:
        bar_dicts = []
        try:
            r = safe_request(
                f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={symbol},day,,,45,qfq",
                is_cn=True, headers={"Referer": "https://gu.qq.com/"}, timeout=8, retries=2
            )
            j = r.json().get("data")
            if isinstance(j, dict) and symbol in j:
                d = j[symbol]
                raw_bars = d.get("qfqday") or d.get("day") or []
                for it in raw_bars:
                    if len(it) >= 5 and float(it[2]) > 0:
                        bar_dicts.append({
                            "date": it[0], "open": float(it[1]), "close": float(it[2]),
                            "high": float(it[3]), "low": float(it[4]), "vol": float(it[5]) if len(it) > 5 else 0.0, "amt": 0.0
                        })
        except Exception:
            bar_dicts = []
        if len(bar_dicts) < 15:
            beg = (datetime.now(BJT) - timedelta(days=90)).strftime("%Y%m%d")
            bar_dicts = fetch_kline_em_fqt(symbol, beg)
        bar_dicts = stitch_live_bar(bar_dicts, live_q, is_index=False)
        closes = [x["close"] for x in bar_dicts]
        if len(closes) < 10:
            return {}
        e20 = ema_series(closes, 20)[-1]
        c = closes[-1]
        bias20 = (c / e20 - 1.0) * 100.0 if e20 > 0 else 0.0
        ret5d = (c / closes[max(0, len(closes) - 6)] - 1.0) * 100.0 if len(closes) >= 6 else 0.0
        ret20d = (c / closes[max(0, len(closes) - 21)] - 1.0) * 100.0 if len(closes) >= 21 else 0.0
        above_20 = c >= e20
        if above_20 and ret5d >= 3.0:
            tag = "强势领涨"
        elif above_20:
            tag = "多头稳步"
        elif bias20 >= -3.0:
            tag = "震荡整理"
        else:
            tag = "空头弱势"
        return {
            "ema20": round(e20, 2),
            "bias20": round(bias20, 2),
            "ret5d": round(ret5d, 2),
            "ret20d": round(ret20d, 2),
            "aboveEma20": above_20,
            "trendTag": tag,
        }
    except Exception:
        return {}


def fetch_etf_full_gtimg(symbol, start_year=2016, live_q=None):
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
            r = safe_request(
                f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={symbol},day,{s_dt},{e_dt},640,qfq",
                is_cn=True, headers={"Referer": "https://gu.qq.com/"}, timeout=15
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
                    merged[dt] = {"date": dt, "open": o, "close": c, "high": h, "low": l, "vol": v, "amt": v * 100.0 * c}
        except Exception:
            continue

    rows = [merged[k] for k in sorted(merged.keys())]
    if len(rows) < 40:
        try:
            em_rows = fetch_kline_em_fqt(symbol, f"{start_year}0101")
            if len(em_rows) > len(rows):
                rows = em_rows
        except Exception:
            pass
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
    return stitch_live_bar(rows, live_q, is_index=False)


def fetch_index_full_gtimg(symbol="sh000001", start_year=2000):
    now_dt = datetime.now(BJT).date()
    merged = {}
    for y in range(start_year, now_dt.year + 1):
        s_dt = f"{y}-01-01"
        e_dt = f"{y}-12-31" if y < now_dt.year else now_dt.strftime("%Y-%m-%d")
        if s_dt > now_dt.strftime("%Y-%m-%d"):
            continue
        try:
            r = safe_request(
                f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={symbol},day,{s_dt},{e_dt},640,qfq",
                is_cn=True, headers={"Referer": "https://gu.qq.com/"}, timeout=20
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
    if len(rows) < 20:
        try:
            em_rows = fetch_kline_em_fqt(symbol, f"{start_year}0101")
            if len(em_rows) > len(rows):
                rows = em_rows
        except Exception:
            pass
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


def fetch_market_breadth_em():
    """Fetch real A-share advance/decline stock counts from Eastmoney index quote fields."""
    try:
        r = safe_request(
            "https://push2.eastmoney.com/api/qt/ulist.np/get?secids=1.000001,0.399001&fields=f12,f104,f105,f106",
            is_cn=True, timeout=8, retries=2
        )
        diff = r.json().get("data", {}).get("diff") or []
        up_cnt = sum(int(x.get("f104") or 0) for x in diff)
        dn_cnt = sum(int(x.get("f105") or 0) for x in diff)
        flat_cnt = sum(int(x.get("f106") or 0) for x in diff)
        tot = up_cnt + dn_cnt + flat_cnt
        if tot > 100:
            return {"upStocks": up_cnt, "downStocks": dn_cnt, "flatStocks": flat_cnt, "totalStocks": tot, "upStockPct": round(up_cnt / tot * 100.0, 1)}
    except Exception:
        pass
    return None


def fetch_sina_industry_board(as_of_date):
    """Fetch all A-share 49 Sina industry boards for '成交金额排行榜' & '全市场行业扩散指数'."""
    r = safe_request("https://vip.stock.finance.sina.com.cn/q/view/newSinaHy.php", is_cn=True, headers={"Referer": "https://finance.sina.com.cn/"}, timeout=12)
    r.encoding = "gbk"
    m = re.search(r"\{.*\}", r.text, re.S)
    if not m:
        return None
    raw = json.loads(m.group(0))
    boards = []
    for _, val in raw.items():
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
        "asOf": as_of_date,
        "sourceName": "新浪财经49个传统行业板块",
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


# ==================== QUANT LEADING + TECHNICAL ENGINE (V7.3) ====================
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
    e12 = ema_series(closes, 12)
    e26 = ema_series(closes, 26)
    dif = [a - b for a, b in zip(e12, e26)]
    dea = ema_series(dif, 9)
    return e12, e26, dif, dea, [(d - e) * 2.0 for d, e in zip(dif, dea)]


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
    n = len(bars)
    closes = [b["close"] for b in bars]
    highs = [b["high"] for b in bars]
    lows = [b["low"] for b in bars]
    amts = [b["amt"] for b in bars]

    e5, e10, e20, e30, e60, e120, e250 = (
        ema_series(closes, 5), ema_series(closes, 10), ema_series(closes, 20),
        ema_series(closes, 30), ema_series(closes, 60), ema_series(closes, 120), ema_series(closes, 250)
    )
    adx, pdi, ndi = adx_series(bars, 14)
    e12, e26, dif, dea, mh = macd_series(closes)
    bw, bw_pct = compute_bb_pct(closes, 20, 120)

    # ATR(14)
    trs = [highs[0] - lows[0]] + [max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])) for i in range(1, n)]
    atr14 = ema_series(trs, 14)

    # KDJ(9,3,3)
    k_arr, d_arr, j_arr = [50.0] * n, [50.0] * n, [50.0] * n
    for i in range(n):
        lo9 = min(lows[max(0, i - 8):i + 1])
        hi9 = max(highs[max(0, i - 8):i + 1])
        rsv = (closes[i] - lo9) / (hi9 - lo9) * 100.0 if hi9 > lo9 else 50.0
        k_arr[i] = (2.0 / 3.0) * (k_arr[i - 1] if i > 0 else 50.0) + (1.0 / 3.0) * rsv
        d_arr[i] = (2.0 / 3.0) * (d_arr[i - 1] if i > 0 else 50.0) + (1.0 / 3.0) * k_arr[i]
        j_arr[i] = 3.0 * k_arr[i] - 2.0 * d_arr[i]

    # DeMark TD Setup 9-count
    td_up, td_dn = [0] * n, [0] * n
    for i in range(4, n):
        td_up[i] = (td_up[i - 1] + 1) if closes[i] > closes[i - 4] else 0
        td_dn[i] = (td_dn[i - 1] + 1) if closes[i] < closes[i - 4] else 0

    # Volatility-normalized Bias20 & Bias60 rolling Z-scores (250d)
    b20 = [(closes[i] / e20[i] - 1.0) * 100.0 if e20[i] > 0 else 0.0 for i in range(n)]
    b60 = [(closes[i] / e60[i] - 1.0) * 100.0 if e60[i] > 0 else 0.0 for i in range(n)]
    b20_z, b60_z = [0.0] * n, [0.0] * n
    for i in range(n):
        w2 = b20[max(0, i - 249):i + 1]
        if len(w2) >= 30:
            mu2 = sum(w2) / len(w2)
            sd2 = math.sqrt(sum((x - mu2) ** 2 for x in w2) / len(w2))
            b20_z[i] = (b20[i] - mu2) / sd2 if sd2 > 0.3 else 0.0
        w6 = b60[max(0, i - 249):i + 1]
        if len(w6) >= 30:
            mu6 = sum(w6) / len(w6)
            sd6 = math.sqrt(sum((x - mu6) ** 2 for x in w6) / len(w6))
            b60_z[i] = (b60[i] - mu6) / sd6 if sd6 > 0.5 else 0.0

    return {
        "ema5": e5, "ema10": e10, "ema20": e20, "ema30": e30,
        "ema60": e60, "ema120": e120, "ema250": e250,
        "ema12": e12, "ema26": e26,
        "amt_ma5": sma_series(amts, 5), "amt_ma20": sma_series(amts, 20),
        "adx": adx, "pdi": pdi, "ndi": ndi,
        "dif": dif, "dea": dea, "macd_h": mh,
        "rsi": rsi_series(closes, 14),
        "rsrs": compute_rsrs(bars, 18, 250),
        "cmf": compute_cmf(bars, 20),
        "bw": bw, "bwPct": bw_pct,
        "atr14": atr14, "k": k_arr, "d": d_arr, "j": j_arr,
        "td_up": td_up, "td_dn": td_dn,
        "b20": b20, "b60": b60, "b20_z": b20_z, "b60_z": b60_z,
    }


def compute_dynamic_levels(bars, tech, code):
    """Compute adaptive 5-tier price levels daily using trailing 60d/20d pivots, EMA20/EMA60, and ATR14."""
    dec = 2 if code == "000001.SS" else 3
    rnd = lambda v: round(float(v), dec)
    c = bars[-1]["close"]
    e20 = tech["ema20"][-1]
    e60 = tech["ema60"][-1]
    atr = max(tech["atr14"][-1], c * 0.008)
    win60 = bars[max(0, len(bars) - 60):]
    win20 = bars[max(0, len(bars) - 20):]
    hi60 = max(x["high"] for x in win60)
    lo60 = min(x["low"] for x in win60)
    hi20 = max(x["high"] for x in win20)
    lo20 = min(x["low"] for x in win20)

    # Support / Dip band around EMA20 & trailing lows
    dip_high = min(max(e20, c * 0.90), max(lo20 * 1.01, e20 - 0.35 * atr))
    if dip_high > c * 0.992:
        dip_high = min(e20, c * 0.982)
    dip_low = max(lo60 * 0.985, dip_high - 1.5 * atr)
    if dip_low >= dip_high:
        dip_low = dip_high - 1.2 * atr

    stop_loss = min(dip_low - 1.2 * atr, lo60 * 0.96, e60 * 0.94 if code != "512800" else e60 * 0.96)
    stop_loss = min(stop_loss, dip_low - 0.8 * atr)

    hold_low = dip_high
    hold_high = max(hi20 * 0.995, e20 + 1.4 * atr, c * 1.018)
    if hold_high <= hold_low + 0.5 * atr:
        hold_high = hold_low + 1.4 * atr

    breakout_low = hold_high
    breakout_high = breakout_low + 0.9 * atr
    tp_low = max(hi60 * 1.015, breakout_high + 1.5 * atr)
    tp_high = tp_low + 2.5 * atr

    return {
        "stopLoss": rnd(stop_loss),
        "dipLow": rnd(dip_low),
        "dipHigh": rnd(dip_high),
        "holdLow": rnd(hold_low),
        "holdHigh": rnd(hold_high),
        "breakoutLow": rnd(breakout_low),
        "breakoutHigh": rnd(breakout_high),
        "tpLow": rnd(tp_low),
        "tpHigh": rnd(tp_high),
        "method": "动态自适应(60日枢轴+EMA20/60+ATR14)",
    }


def lookup_by_date(dct, date_str, default=None):
    if not dct:
        return default
    if date_str in dct:
        return dct[date_str]
    keys = dct.get("__sorted_keys__")
    if keys is None:
        return default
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
    d, c, o, hi, lo = b["date"], b["close"], b["open"], b["high"], b["low"]
    e5, e10, e20, e30, e60, e120, e250 = (
        tech["ema5"][idx], tech["ema10"][idx], tech["ema20"][idx],
        tech["ema30"][idx], tech["ema60"][idx], tech["ema120"][idx], tech["ema250"][idx]
    )
    adx, pdi, ndi = tech["adx"][idx], tech["pdi"][idx], tech["ndi"][idx]
    dif, dea, mh = tech["dif"][idx], tech["dea"][idx], tech["macd_h"][idx]
    mh_prev = tech["macd_h"][idx - 1] if idx > 0 else mh
    mh_prev2 = tech["macd_h"][idx - 2] if idx > 1 else mh_prev
    rsi = tech["rsi"][idx]
    rsrs = tech["rsrs"][idx]
    rsrs_prev1 = tech["rsrs"][max(0, idx - 1)]
    rsrs_prev3 = tech["rsrs"][max(0, idx - 3)]
    cmf = tech["cmf"][idx]
    cmf_prev5 = tech["cmf"][max(0, idx - 5)]
    bw_pct = tech["bwPct"][idx]
    atr = tech["atr14"][idx]
    kdj_k, kdj_d, kdj_j = tech["k"][idx], tech["d"][idx], tech["j"][idx]
    kdj_j_prev = tech["j"][max(0, idx - 1)]
    td_up, td_dn = tech["td_up"][idx], tech["td_dn"][idx]
    b20, b60, b20_z, b60_z = tech["b20"][idx], tech["b60"][idx], tech["b20_z"][idx], tech["b60_z"][idx]

    # 均线粘连离散度
    ma4 = [e5, e10, e20, e60]
    ma_mean = sum(ma4) / 4.0
    ma_disp = (math.sqrt(sum((x - ma_mean) ** 2 for x in ma4) / 4.0) / ma_mean * 100.0) if ma_mean > 0 else 5.0

    # 均线多空结构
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

    # 波段高低点上移形态
    w1_hi = max(x["high"] for x in bars[max(0, idx - 9):max(1, idx - 4)])
    w1_lo = min(x["low"] for x in bars[max(0, idx - 9):max(1, idx - 4)])
    w2_hi = max(x["high"] for x in bars[max(0, idx - 4):idx + 1])
    w2_lo = min(x["low"] for x in bars[max(0, idx - 4):idx + 1])
    hl_up = (w2_hi > w1_hi and w2_lo >= w1_lo)

    vol_r20 = b["amt"] / tech["amt_ma20"][idx] if tech["amt_ma20"][idx] > 0 else 1.0
    e20_slope5 = (e20 / tech["ema20"][max(0, idx - 5)] - 1.0) * 100.0
    ret20 = (c / bars[max(0, idx - 20)]["close"] - 1.0) * 100.0
    hi20 = max(x["high"] for x in bars[max(0, idx - 19):idx + 1])
    hi60 = max(x["high"] for x in bars[max(0, idx - 59):idx + 1])
    lo60 = min(x["low"] for x in bars[max(0, idx - 59):idx + 1])
    hi_pos60 = (hi - lo60) / (hi60 - lo60) * 100.0 if hi60 > lo60 else 50.0
    lo_pos60 = (lo - lo60) / (hi60 - lo60) * 100.0 if hi60 > lo60 else 50.0
    prev_hi20 = max(x["high"] for x in bars[max(0, idx - 20):idx]) if idx > 0 else hi
    prev3_lo = min(x["low"] for x in bars[max(0, idx - 3):idx]) if idx > 0 else lo
    dd20_atr = (hi20 - c) / atr if atr > 0 else 0.0

    rng = max(hi - lo, 1e-6)
    upper_sh = (hi - max(o, c)) / rng
    lower_sh = (min(o, c) - lo) / rng
    day_ret = (c / bars[idx - 1]["close"] - 1.0) * 100.0 if idx > 0 else 0.0
    day_drop_atr = (bars[idx - 1]["close"] - c) / atr if (idx > 0 and atr > 0) else 0.0

    recent_hi_rsi = max(tech["rsi"][max(0, idx - 5):idx + 1])
    recent_hi_b20z = max(tech["b20_z"][max(0, idx - 5):idx + 1])
    recent_at_high = (max(bars[k]["high"] for k in range(max(0, idx - 5), idx + 1)) >= hi60 * 0.985)

    # 四维真顶/底背离检测 (RSI / MACD_DIF / RSRS / CMF)
    top_div_cnt, bot_div_cnt = 0, 0
    if idx >= 30:
        rec_hi = max(bars[k]["high"] for k in range(idx - 7, idx + 1))
        pri_hi = max(bars[k]["high"] for k in range(idx - 30, idx - 7))
        if rec_hi >= pri_hi * 0.985 and hi_pos60 >= 72:
            if max(tech["rsi"][idx - 7:idx + 1]) < max(tech["rsi"][idx - 30:idx - 7]) - 3.0:
                top_div_cnt += 1
            if max(tech["dif"][idx - 7:idx + 1]) < max(tech["dif"][idx - 30:idx - 7]) * 0.92 and max(tech["dif"][idx - 30:idx - 7]) > 0:
                top_div_cnt += 1
            if max(tech["rsrs"][idx - 7:idx + 1]) < max(tech["rsrs"][idx - 30:idx - 7]) - 0.35:
                top_div_cnt += 1
            if max(tech["cmf"][idx - 7:idx + 1]) < max(tech["cmf"][idx - 30:idx - 7]) - 0.06:
                top_div_cnt += 1
        rec_lo = min(bars[k]["low"] for k in range(idx - 7, idx + 1))
        pri_lo = min(bars[k]["low"] for k in range(idx - 30, idx - 7))
        if rec_lo <= pri_lo * 1.018 and lo_pos60 <= 28:
            if min(tech["rsi"][idx - 7:idx + 1]) > min(tech["rsi"][idx - 30:idx - 7]) + 3.0:
                bot_div_cnt += 1
            if min(tech["dif"][idx - 7:idx + 1]) > min(tech["dif"][idx - 30:idx - 7]) * 0.92 and min(tech["dif"][idx - 30:idx - 7]) < 0:
                bot_div_cnt += 1
            if min(tech["rsrs"][idx - 7:idx + 1]) > min(tech["rsrs"][idx - 30:idx - 7]) + 0.30:
                bot_div_cnt += 1
            if min(tech["cmf"][idx - 7:idx + 1]) > min(tech["cmf"][idx - 30:idx - 7]) + 0.05:
                bot_div_cnt += 1

    # Relative Strength vs CSI300
    d20 = bars[max(0, idx - 20)]["date"]
    d5 = bars[max(0, idx - 5)]["date"]
    rs20 = 0.0
    b300_now = lookup_by_date(ctx["idx300"], d)
    b300_prev = lookup_by_date(ctx["idx300"], d20)
    if b300_now and b300_prev and b300_prev > 0 and code != "000001.SS":
        rs20 = ret20 - (b300_now / b300_prev - 1.0) * 100.0

    # External Macro: relative rate shock (US10Y vs its 60d MA) + VIX term structure
    us10y = lookup_by_date(ctx["tnx"], d, 4.0)
    us10y_ma60 = lookup_by_date(ctx["tnx_ma60"], d, us10y)
    rate_shock_bp = (us10y - us10y_ma60) * 100.0
    vix_now = lookup_by_date(ctx["vix"], d, 18.0)
    vix3m_now = lookup_by_date(ctx["vix3m"], d, vix_now * 1.08)
    vix_term = vix_now / vix3m_now if vix3m_now > 0 else 0.92
    vix_prev10 = lookup_by_date(ctx["vix"], bars[max(0, idx - 10)]["date"], vix_now)
    vix_prev5 = lookup_by_date(ctx["vix"], d5, vix_now)
    vix_cooling = (vix_prev10 >= 23.0 and vix_now < vix_prev10 * 0.88)
    vix_spike = (vix_term >= 1.03) or (vix_prev5 > 0 and vix_now / vix_prev5 >= 1.28 and vix_now >= 22.0)

    zq_now = 100.0 - lookup_by_date(ctx["zqf"], d, 95.6)
    zq_prev20 = 100.0 - lookup_by_date(ctx["zqf"], d20, zq_now)
    zq_chg20_bp = (zq_now - zq_prev20) * 100.0
    oil = lookup_by_date(ctx["oil"], d, 75.0)
    sox_ret5 = (lookup_by_date(ctx["sox"], d, 1000.0) / lookup_by_date(ctx["sox"], d5, 1000.0) - 1.0) * 100.0

    rz_now = lookup_by_date(ctx["rzrq"], d)
    rz_prev20 = lookup_by_date(ctx["rzrq"], d20)
    rz_chg20 = ((rz_now["rzyeTril"] / rz_prev20["rzyeTril"]) - 1.0) * 100.0 if (rz_now and rz_prev20 and rz_prev20.get("rzyeTril")) else 0.0

    # National team proxy (2016+)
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

    # --- 底部背离/超跌反转前瞻预警 ---
    in_lower_zone = (lo_pos60 <= 26.0) or (b20_z <= -1.25) or (b60_z <= -1.25)
    oversold_core = (rsi <= 35.0) or (kdj_j <= 12.0) or (td_dn >= 8) or (b20_z <= -1.65)
    turn_up = (
        (c > e5 and day_ret > 0.4) or
        (mh > mh_prev and mh_prev >= mh_prev2 and day_ret > 0.2) or
        (rsrs > rsrs_prev3 + 0.35 and rsrs > -0.30 and day_ret > 0.0) or
        (kdj_j > kdj_j_prev + 10.0 and kdj_j < 42.0 and day_ret > 0.2) or
        (lower_sh >= 0.48 and vol_r20 >= 1.25 and day_ret >= 0.0)
    )
    early_bottom_signal = (
        (in_lower_zone and (bot_div_cnt >= 1 or oversold_core) and turn_up) or
        (in_lower_zone and bot_div_cnt >= 2 and rsrs > rsrs_prev1 and day_ret >= 0.0) or
        (in_lower_zone and vix_cooling and c >= e5)
    )

    # --- 高位见顶与破位前瞻预警 (波动率归一化 + 干净阳线主升保护) ---
    in_upper_zone = (hi_pos60 >= 78.0 and (b20_z >= 0.95 or b60_z >= 1.00 or rsi >= 67.0)) or (b20_z >= 1.80) or (b60_z >= 1.80)
    extreme_overheat = (b20_z >= 2.25) or (b60_z >= 2.10) or (rsi >= 78.0 and b20_z >= 1.5) or (td_up >= 9 and b20_z >= 1.35)
    blowoff_climax = (hi_pos60 >= 82.0 and vol_r20 >= 1.85 and (upper_sh >= 0.44 or (c < o and b20_z >= 1.45 and day_ret <= -0.6)))
    high_engulf_crack = (
        recent_at_high and (recent_hi_rsi >= 68.0 or recent_hi_b20z >= 1.25) and
        c < prev3_lo and c < e5 and day_drop_atr >= 1.30 and vol_r20 >= 1.15
    )
    clean_green_breakout = (c > e5 and day_ret > 0.4 and c >= o and upper_sh < 0.42)
    momentum_crack = (not clean_green_breakout) and (
        (c < e5 and mh < mh_prev and day_ret < 0.0) or
        (c < e10 and day_ret < -0.6) or
        (rsrs < -0.10 and rsrs < rsrs_prev3 - 0.35 and day_ret <= 0.0) or
        (kdj_k < kdj_d and kdj_j < kdj_j_prev - 12.0 and kdj_j > 55.0 and day_ret < 0.0) or
        (dd20_atr >= 1.75 and c < e5)
    )
    was_bull_recently = any(bars[k]["close"] > tech["ema20"][k] for k in range(max(0, idx - 15), idx))
    struct_breakdown = (not clean_green_breakout) and (
        (c < e10 and c < prev3_lo and (rsrs < 0.05 or (dif < dea) or (e5 < e10)) and (dd20_atr >= 1.9 or day_drop_atr >= 1.35)) or
        (c < e20 and was_bull_recently and (rsrs < 0.0 or (ndi > pdi and adx >= 19.0)) and mh < mh_prev and day_ret < 0.0)
    )

    # ==================== 板块一：上升趋势捕捉分 (0-100) ====================
    s_struct = 0.0
    if above_7 and above_year: s_struct += 36
    elif above_7: s_struct += 28
    elif c > e20: s_struct += 18
    elif c > e10: s_struct += 10
    if e5 > e10 > e20: s_struct += 22
    elif e5 > e10: s_struct += 10
    if e20_slope5 > 0.6: s_struct += 16
    elif e20_slope5 > 0.05: s_struct += 10
    if dif > dea and mh > 0: s_struct += 16
    elif mh > mh_prev: s_struct += 10
    if hl_up: s_struct += 10
    s_struct = min(100.0, s_struct)

    s_lead = 14.0
    if rsrs >= 0.75: s_lead += 34
    elif rsrs >= 0.30: s_lead += 24
    elif rsrs > rsrs_prev3 + 0.20 and rsrs > -0.35: s_lead += 18
    if cmf >= 0.08: s_lead += 20
    elif cmf > 0.0 and cmf > cmf_prev5: s_lead += 14
    if (bw_pct <= 28.0 or ma_disp <= 2.0) and (c > e20 or day_ret > 0.8 or rsrs > 0.25): s_lead += 22
    if early_bottom_signal: s_lead += 34
    elif bot_div_cnt >= 1 and turn_up: s_lead += 18
    if adx >= 20 and pdi > ndi: s_lead += 12
    elif adx < 17 and not early_bottom_signal: s_lead -= 10
    s_lead = max(0.0, min(100.0, s_lead))

    s_liq = 48.0
    if rz_chg20 >= 2.0: s_liq += 14
    elif rz_chg20 <= -4.0: s_liq -= 12
    if rs20 >= 2.5: s_liq += 16
    elif rs20 <= -4.0: s_liq -= 10
    if c > prev_hi20 and vol_r20 >= 1.10: s_liq += 14
    if vol_r20 >= 1.15 and day_ret > 0.5: s_liq += 10
    s_liq = max(0.0, min(100.0, 0.7 * s_liq + 0.3 * nt_score))

    s_macro = 58.0
    if rate_shock_bp >= 45: s_macro -= 16
    elif rate_shock_bp <= -25: s_macro += 12
    if zq_chg20_bp >= 15: s_macro -= 10
    elif zq_chg20_bp <= -15: s_macro += 10
    if vix_cooling: s_macro += 22
    elif vix_spike: s_macro -= 20
    if code in ("588710", "588080", "515880", "562500"):
        if sox_ret5 > 3.0: s_macro += 12
        elif sox_ret5 < -6.0: s_macro -= 12
    s_macro = max(0.0, min(100.0, s_macro))

    trend_score = round(0.30 * s_struct + 0.40 * s_lead + 0.15 * s_liq + 0.15 * s_macro)
    if early_bottom_signal:
        trend_score = max(trend_score, 61 + min(11, bot_div_cnt * 5))
    elif rsrs >= 0.85 and c > e10:
        trend_score = min(100, trend_score + 10)
    if (bw_pct <= 22.0 or ma_disp <= 1.8) and c > e20 and vol_r20 >= 1.2 and rsrs > 0.2:
        trend_score = max(trend_score, 68)

    # ==================== 板块二：高位风险与前瞻风控分 (0-100) ====================
    r_lead_top = 0.0
    if in_upper_zone:
        if b20_z >= 2.2: r_lead_top += 34
        elif b20_z >= 1.5: r_lead_top += 24
        elif b20_z >= 0.95: r_lead_top += 14
        if b60_z >= 1.8: r_lead_top += 18
        elif b60_z >= 1.1: r_lead_top += 10
        if top_div_cnt >= 2: r_lead_top += 36
        elif top_div_cnt == 1: r_lead_top += 20
        if rsrs < -0.25: r_lead_top += 34
        elif rsrs < 0.05: r_lead_top += 20
        elif rsrs < rsrs_prev3 - 0.55: r_lead_top += 18
        if blowoff_climax: r_lead_top += 42
        if td_up >= 9 and momentum_crack: r_lead_top += 22
        if kdj_j >= 95 and momentum_crack: r_lead_top += 16
    elif top_div_cnt >= 2 and momentum_crack:
        r_lead_top += 36
    if high_engulf_crack:
        r_lead_top = max(r_lead_top, 82.0)
    r_lead_top = min(100.0, r_lead_top)

    r_break = 0.0
    if c < e20 and e20_slope5 < -0.2: r_break += 36
    elif c < e20: r_break += 24
    if c < e10 and c < prev3_lo: r_break += 28
    if dif < dea and mh < 0 and mh < mh_prev: r_break += 24
    if ndi > pdi and adx >= 20: r_break += 22
    if rsrs < -0.30: r_break += 22
    elif rsrs < 0.0 and c < e10: r_break += 14
    r_break = min(100.0, r_break)

    r_macro = 12.0
    if rate_shock_bp >= 45: r_macro += 26
    elif rate_shock_bp >= 25: r_macro += 12
    if zq_chg20_bp >= 15: r_macro += 12
    if vix_spike: r_macro += 30
    elif vix_term >= 0.99 or vix_now >= 25: r_macro += 14
    if oil >= 95: r_macro += 14
    elif oil >= 88: r_macro += 8
    if sox_ret5 <= -7.0 and code != "512800": r_macro += 14
    r_macro = min(100.0, r_macro)

    r_crowd = 10.0
    if hi_pos60 >= 75 and vol_r20 >= 1.85: r_crowd += 45
    if b60_z >= 1.8 and vol_r20 >= 1.5: r_crowd += 25
    if nt_score < 42: r_crowd += 18
    if cmf < -0.08 and c < e10: r_crowd += 20
    r_crowd = min(100.0, r_crowd)

    esc_score = round(0.45 * r_lead_top + 0.30 * r_break + 0.15 * r_macro + 0.10 * r_crowd)

    top_warn_pulse = False
    early_warning_tag = "常规跟踪"
    if blowoff_climax and (b20_z >= 1.3 or hi_pos60 >= 85):
        esc_score = max(esc_score, 72); top_warn_pulse = True; early_warning_tag = "高位天量见顶预警"
    elif high_engulf_crack:
        esc_score = max(esc_score, 70); top_warn_pulse = True; early_warning_tag = "高位放量反包破位预警"
    elif in_upper_zone and top_div_cnt >= 2 and momentum_crack:
        esc_score = max(esc_score, 72); top_warn_pulse = True; early_warning_tag = "高位多指标顶背离预警"
    elif in_upper_zone and (rsrs < -0.20 or (rsrs < 0.10 and c < e10)) and momentum_crack:
        esc_score = max(esc_score, 68); top_warn_pulse = True; early_warning_tag = "高位RSRS转弱预警"
    elif extreme_overheat and momentum_crack:
        esc_score = max(esc_score, 68); top_warn_pulse = True; early_warning_tag = "极端乖离过热折返预警"
    elif struct_breakdown and (top_div_cnt >= 1 or b60_z >= 0.5 or rsrs < -0.20 or vix_spike):
        esc_score = max(esc_score, 66); top_warn_pulse = True; early_warning_tag = "结构破位风控预警"

    if clean_green_breakout and not blowoff_climax:
        esc_score = min(esc_score, 60)
        if early_warning_tag == "常规跟踪" and in_upper_zone:
            early_warning_tag = "沿EMA5主升保护（暂防追高）"

    # 对称压制，防止大涨/大跌前双分打架
    if top_warn_pulse or esc_score >= 66:
        trend_score = min(trend_score, 52 if c > e20 else 38)
    if early_bottom_signal:
        esc_score = min(esc_score, 40)
        early_warning_tag = "底部背离/超跌反转前瞻预警" if bot_div_cnt >= 1 else "超跌企稳拐头前瞻预警"

    # 市场阶段分类（区分右侧主升 90% 与均线下方左侧底部预警 45%）
    steep_bear = (c < e20 and e20 < e60 and e20_slope5 < -0.8)
    if esc_score >= 65:
        regime_key, regime_label = "TOP_RED", "高风险（优先防守）"
    elif esc_score >= 48 and in_upper_zone:
        regime_key, regime_label = "OVERHEAT_YELLOW", "高位过热（谨慎追高）"
    elif trend_score >= 60 and esc_score < 48 and (c >= e20 or (c > e10 and rsrs > 0.15 and not steep_bear)):
        regime_key, regime_label = "UPTREND", "上升趋势/右侧进攻"
    elif early_bottom_signal and esc_score < 45:
        regime_key, regime_label = "CONSOLIDATION", "筑底/蓄势过渡（左侧预警）"
    elif adx < 19.0 and abs(b20_z) < 0.75 and abs(rsrs) < 0.65 and trend_score < 60 and esc_score < 48:
        regime_key, regime_label = "RANGE_CHOP", "无趋势震荡"
    elif c < e20 and (ndi > pdi or rsrs < 0.0):
        regime_key, regime_label = "DOWNTREND", "右侧下跌防守"
    else:
        regime_key, regime_label = "CONSOLIDATION", "筑底/蓄势过渡"

    # 三级确认台阶
    if above_7 and adx >= 20 and rsrs >= 0.45 and esc_score < 60:
        confirm_stage = "右侧确认 (高胜率持股)"
    elif (c > e20 or hl_up) and rsrs >= 0.15 and esc_score < 60:
        confirm_stage = "初步右侧转强 (突破关键阻力试仓)"
    elif early_bottom_signal or rsrs > rsrs_prev3 or cmf > 0.05 or bw_pct <= 24:
        confirm_stage = "底部企稳信号 (高赔率左侧潜伏)"
    else:
        confirm_stage = "弱势防守区间 (控仓等待)"

    # 信号分歧裁决
    if trend_score >= 55 and escape_score_chk(esc_score):
        if top_warn_pulse or rsrs < 0 or (c >= hi20 * 0.97 and cmf < 0):
            tie_verdict = f"优先防守（{early_warning_tag}）：警惕假突破或高位派发，仓位控制在 30% 以内"
        elif clean_green_breakout and rsrs >= 0.4 and cmf >= 0:
            tie_verdict = "主升保护延续：高位偏热但沿5日线干净阳线推进，持仓观望不提前猜顶，不追高加码"
        else:
            tie_verdict = "中性分歧拉锯：等待日线收盘明确站稳或跌破 EMA20 再倾斜仓位"
    elif early_bottom_signal:
        tie_verdict = "底部前瞻预警触发：超跌/底背离配合拐头，可于支撑区建 40%–50% 试探底仓，站稳 EMA20 再加至右侧"
    elif regime_key == "RANGE_CHOP":
        tie_verdict = "无趋势震荡期：ADX<19 且振幅收窄，仅 20%–30% 网格，不做趋势追单"
    elif regime_key == "UPTREND":
        tie_verdict = "上升趋势信号一致：沿20日均线持股，减少频繁差价交易"
    elif regime_key in ("TOP_RED", "DOWNTREND"):
        tie_verdict = f"防守优先（{early_warning_tag}）：高风险或空头主导，严控回撤，等 RSRS 翻正与波动率收敛"
    else:
        tie_verdict = "左侧蓄势过渡：分批于支撑区试仓，待放量站稳突破带再加仓"

    return {
        "date": d, "open": round(o, 3), "close": round(c, 3), "high": round(hi, 3), "low": round(lo, 3),
        "pct": round(day_ret, 2),
        "amtYi": round(b["amt"] / 1e8, 2),
        "ema5": round(e5, 3), "ema10": round(e10, 3), "ema20": round(e20, 3), "ema60": round(e60, 3), "ema250": round(e250, 3),
        "adx": round(adx, 1), "pdi": round(pdi, 1), "ndi": round(ndi, 1),
        "bias20": round(b20, 2), "bias20Z": round(b20_z, 2), "bias60Z": round(b60_z, 2),
        "macdDif": round(dif, 4), "macdHist": round(mh, 4), "rsi14": round(rsi, 1),
        "kdjK": round(kdj_k, 1), "kdjD": round(kdj_d, 1), "kdjJ": round(kdj_j, 1),
        "tdUp": td_up, "tdDn": td_dn,
        "topDivCount": top_div_cnt, "botDivCount": bot_div_cnt,
        "atr14": round(atr, 3),
        "rsrs": round(rsrs, 2), "cmf": round(cmf, 2), "bwPct": round(bw_pct, 1), "maDisp": round(ma_disp, 2),
        "rs20": round(rs20, 2), "captainTag": captain_tag, "xiao3": hl_up, "confirmStage": confirm_stage,
        "volRatio20": round(vol_r20, 2), "upperShadow": round(upper_sh, 2), "highPos60": round(hi_pos60, 1),
        "earlyBottomSignal": early_bottom_signal, "topWarnPulse": top_warn_pulse, "earlyWarningTag": early_warning_tag,
        "trendScore": trend_score, "escapeScore": esc_score,
        "subScores": {
            "trendStruct": round(s_struct, 1), "trendLead": round(s_lead, 1), "trendLiq": round(s_liq, 1), "trendMacro": round(s_macro, 1),
            "escLeadTop": round(r_lead_top, 1), "escBreak": round(r_break, 1), "escMacro": round(r_macro, 1), "escCrowd": round(r_crowd, 1),
        },
        "regimeKey": regime_key, "regimeLabel": regime_label, "tieVerdict": tie_verdict,
    }


def escape_score_chk(es):
    return es >= 45


def compute_execution_target(ev, asset_role, dec=3):
    """Unified causal execution layer: signal at T close, fill at T+1 open.

    Ex-ante role is fixed solely by asset class (no future data / no length thresholds):
    - DIVIDEND_DEFENSE (512800): 100% above EMA60, 50% below it; the same line governs the base position.
    - MOMENTUM_TREND (all other targets): T close >= EMA20 holds 100% at T+1 open, otherwise 0%.
      The extreme-top overlay was removed after it failed the net Sharpe/Calmar ablation.
    """
    c = ev["close"]
    e20 = ev["ema20"]
    e60 = ev["ema60"]
    if asset_role == "DIVIDEND_DEFENSE":
        trig = round(e60, dec) if e60 else round(e20, dec)
        buf = round((c / trig - 1.0) * 100.0, 2) if trig > 0 else 0.0
        defensive_w = 1.0 if c >= e60 else 0.5
        return {
            "assetRole": asset_role,
            "execWeight": defensive_w,
            "execReason": "红利防御底仓 · 站稳EMA60持有" if defensive_w == 1.0 else "低于EMA60 · 降至50%观察仓",
            "triggerPrice": trig,
            "triggerBufferPct": buf,
        }
    trig = round(e20, dec) if e20 else round(c, dec)
    buf = round((c / trig - 1.0) * 100.0, 2) if trig > 0 else 0.0
    if c < e20:
        w = 0.0
        reason = "跌破EMA20防线 · 空仓避险/切入红利盾"
    else:
        w = 1.0
        reason = "站稳EMA20趋势线上方 · 满仓持有"
    return {
        "assetRole": asset_role,
        "execWeight": w,
        "execReason": reason,
        "triggerPrice": trig,
        "triggerBufferPct": buf,
    }


def _calc_perf_stats(navs, daily_rets, cash_apy=0.0):
    n = len(daily_rets)
    if n < 2:
        return {"ret": 0.0, "maxDd": 0.0, "sharpe": 0.0, "calmar": 0.0}
    total_ret = (navs[-1] / navs[0] - 1.0) * 100.0
    pk = navs[0]
    mdd = 0.0
    for v in navs:
        if v > pk:
            pk = v
        dd = (v / pk - 1.0) * 100.0
        if dd < mdd:
            mdd = dd
    cash_daily = (1.0 + cash_apy) ** (1.0 / 252.0) - 1.0 if cash_apy > -1 else 0.0
    excess_rets = [r - cash_daily for r in daily_rets]
    mean_r = sum(excess_rets) / n
    var_r = sum((r - mean_r) ** 2 for r in excess_rets) / max(1, n - 1)
    std_r = math.sqrt(var_r)
    sharpe = (mean_r / std_r) * math.sqrt(252.0) if std_r > 1e-12 else 0.0
    years = max(n / 252.0, 1.0 / 252.0)
    cagr = ((navs[-1] / navs[0]) ** (1.0 / years) - 1.0) * 100.0 if navs[-1] > 0 else -100.0
    calmar = cagr / abs(mdd) if mdd < -1e-6 else 0.0
    return {
        "ret": round(total_ret, 1),
        "maxDd": round(mdd, 1),
        "sharpe": round(sharpe, 2),
        "calmar": round(calmar, 2),
    }


def _simulate_open_execution(evals, weight_fn, switch_cost=0.0005, cash_apy=0.018):
    """Trade at T+1 open using the signal fixed at T close, with unit/cash accounting."""
    if not evals:
        return _calc_perf_stats([100.0], [], cash_apy), 0.0
    cash_daily = (1.0 + cash_apy) ** (1.0 / 252.0) - 1.0
    first_w = max(0.0, min(1.0, weight_fn(evals[0])))
    first_close = evals[0]["close"]
    shares = 100.0 * first_w / first_close
    cash = 100.0 * (1.0 - first_w)
    navs = [100.0]
    daily_rets = []
    turnover = 0.0
    for k in range(1, len(evals)):
        prev = evals[k - 1]
        ev = evals[k]
        open_px = ev.get("open") if ev.get("open", 0.0) > 0 else prev["close"]
        close_px = ev["close"] if ev["close"] > 0 else open_px
        cash *= 1.0 + cash_daily
        asset_open = shares * open_px
        nav_open = asset_open + cash
        target_w = max(0.0, min(1.0, weight_fn(prev)))
        target_asset_open = target_w * nav_open
        trade_value = abs(target_asset_open - asset_open)
        cost_value = trade_value * switch_cost
        nav_after_cost = nav_open - cost_value
        shares = target_w * nav_after_cost / open_px
        cash = (1.0 - target_w) * nav_after_cost
        nav_close = shares * close_px + cash
        turnover += trade_value / nav_open if nav_open > 0 else 0.0
        daily_rets.append(nav_close / navs[-1] - 1.0)
        navs.append(nav_close)
    return _calc_perf_stats(navs, daily_rets, cash_apy), turnover


def compute_warning_audit(bars, evals, start_idx, asset_role="MOMENTUM_TREND", switch_cost=0.0005, cash_apy=0.018):
    """Audit warning recall with T-close signal -> T+1-open execution and a 20% holdout."""

    peaks, troughs = [], []
    for ie, ev in enumerate(evals):
        bi = start_idx + ie
        if bi < 25 or bi + 40 >= len(bars):
            continue
        c = bars[bi]["close"]
        if c >= max(bars[k]["close"] for k in range(bi - 25, bi + 26)):
            min_f = min(bars[k]["close"] for k in range(bi + 1, bi + 41))
            if (min_f / c - 1.0) <= -0.15:
                peaks.append((ie, ev["date"], round(c, 3), round((min_f / c - 1.0) * 100.0, 1)))
        if c <= min(bars[k]["close"] for k in range(bi - 25, bi + 26)):
            max_f = max(bars[k]["close"] for k in range(bi + 1, bi + 41))
            if (max_f / c - 1.0) >= 0.15:
                troughs.append((ie, ev["date"], round(c, 3), round((max_f / c - 1.0) * 100.0, 1)))

    p_hit, p_early = 0, 0
    for ie, _, _, _ in peaks:
        w5 = evals[max(0, ie - 10):min(len(evals), ie + 6)]
        w2 = evals[max(0, ie - 10):min(len(evals), ie + 3)]
        if any(x["escapeScore"] >= 65 or x["regimeKey"] in ("TOP_RED", "DOWNTREND") for x in w5):
            p_hit += 1
        if any(x["escapeScore"] >= 65 or x["regimeKey"] in ("TOP_RED", "DOWNTREND") for x in w2):
            p_early += 1

    t_hit, t_early = 0, 0
    for ie, _, _, _ in troughs:
        w10 = evals[max(0, ie - 5):min(len(evals), ie + 11)]
        w5 = evals[max(0, ie - 5):min(len(evals), ie + 6)]
        if any(x["trendScore"] >= 60 or x["regimeKey"] == "UPTREND" for x in w10):
            t_hit += 1
        if any(x["trendScore"] >= 60 or x["regimeKey"] == "UPTREND" for x in w5):
            t_early += 1

    def _sim_slice(sub_evals):
        bh, _ = _simulate_open_execution(sub_evals, lambda ev: 1.0, switch_cost, cash_apy)
        st, turnover = _simulate_open_execution(sub_evals, lambda ev: ev["execWeight"], switch_cost, cash_apy)
        if asset_role == "DIVIDEND_DEFENSE":
            ema_fn = lambda ev: 1.0 if ev["close"] >= ev["ema60"] else 0.0
        else:
            ema_fn = lambda ev: 1.0 if ev["close"] >= ev["ema20"] else 0.0
        ema, _ = _simulate_open_execution(sub_evals, ema_fn, switch_cost, cash_apy)
        return bh, st, ema, round(turnover, 2)

    bh_all, st_all, ema_all, turnover_all = _sim_slice(evals)
    oos_idx = max(0, int(len(evals) * 0.8))
    if len(evals) - oos_idx >= 15:
        bh_oos, st_oos, _, _ = _sim_slice(evals[oos_idx:])
        oos_start = evals[oos_idx]["date"]
    else:
        bh_oos, st_oos = bh_all, st_all
        oos_start = evals[0]["date"]

    mode_str = "DIVIDEND_DEFENSE" if asset_role == "DIVIDEND_DEFENSE" else "V8_UNIFIED_CAUSAL"
    rule_desc = (
        "红利防御锚：T日收盘≥EMA60则T+1开盘持有100%，低于EMA60降至50%；现金复利与5bp成本"
        if asset_role == "DIVIDEND_DEFENSE"
        else "T日收盘≥EMA20则T+1开盘持有100%，否则空仓；顶部盾因消融无增益已移除；现金复利与5bp成本"
    )

    return {
        "majorPeaks": len(peaks),
        "peakWarned": p_hit,
        "peakRecallPct": round(p_hit / len(peaks) * 100.0, 1) if peaks else 100.0,
        "peakEarlyWarned": p_early,
        "peakEarlyPct": round(p_early / len(peaks) * 100.0, 1) if peaks else 100.0,
        "majorTroughs": len(troughs),
        "troughWarned": t_hit,
        "troughRecallPct": round(t_hit / len(troughs) * 100.0, 1) if troughs else 100.0,
        "troughEarlyWarned": t_early,
        "troughEarlyPct": round(t_early / len(troughs) * 100.0, 1) if troughs else 100.0,
        "bhReturnPct": bh_all["ret"],
        "bhMaxDdPct": bh_all["maxDd"],
        "v7ReturnPct": st_all["ret"],
        "v7MaxDdPct": st_all["maxDd"],
        "excessPct": round(st_all["ret"] - bh_all["ret"], 1),
        "sharpe": st_all["sharpe"],
        "calmar": st_all["calmar"],
        "ema20OnlyReturnPct": ema_all["ret"],
        "ema20OnlyMaxDdPct": ema_all["maxDd"],
        "oos20StartDate": oos_start,
        "oos20ReturnPct": st_oos["ret"],
        "oos20BhReturnPct": bh_oos["ret"],
        "oos20ExcessPct": round(st_oos["ret"] - bh_oos["ret"], 1),
        "oos20MaxDdPct": st_oos["maxDd"],
        "switchCostBp": round(switch_cost * 10000, 2),
        "cashApyPct": round(cash_apy * 100, 3),
        "executionRule": rule_desc,
        "executionMode": mode_str,
        "strategyTurnover": turnover_all,
        "_peaks": peaks,
        "_troughs": troughs,
    }


def extract_turning_examples(evals, code, audit):
    """Build real historical turning-point examples for ANY target (000001.SS + all 6 ETFs)."""
    out = []
    if code == "000001.SS":
        landmarks = [
            ("2007-10-16", "2007 6124历史大顶", "极值区间，观察 Bias20_Z 与高位风控分"),
            ("2007-11-01", "6124后结构破位预警", "均线死叉前率先触发高位风险红灯"),
            ("2008-11-04", "2008 1664历史大底", "均线尚空但 RSRS 领先翻正 + VIX 回落捕捉大底"),
            ("2015-06-12", "2015 5178见顶预警", "均线全多头时顶背离+RSRS转负提前亮红灯"),
            ("2019-01-04", "2019 2440底部拐点", "极度超跌后底背离拐头触发左侧试仓信号"),
            ("2024-09-18", "2024 9·24转强前夜", "RSRS 与布林挤压率先转强捕捉起爆前夜"),
        ]
        for dt, tag, note in landmarks:
            cand = next((x for x in evals if x["date"] >= dt), None)
            if cand:
                out.append({
                    "date": cand["date"], "tag": tag, "note": note, "close": cand["close"],
                    "rsrs": cand["rsrs"], "cmf": cand["cmf"], "trendScore": cand["trendScore"],
                    "escapeScore": cand["escapeScore"], "regimeLabel": cand["regimeLabel"], "fwd20d": cand["f20"],
                })
    else:
        peaks = audit.get("_peaks", [])
        troughs = audit.get("_troughs", [])
        picked = []
        # Top 2 sharpest crashes -> show the warning bar within [t-2 .. t+3] or peak bar itself
        for ie, dt, px, dd in sorted(peaks, key=lambda x: x[3])[:2]:
            win = evals[max(0, ie - 2):min(len(evals), ie + 4)]
            best = max(win, key=lambda x: x["escapeScore"])
            picked.append((best, f"阶段大顶预警 (波段回撤 {dd}%)", f"预警标签：{best['earlyWarningTag']}；Bias20Z={best['bias20Z']:+.2f}σ，有效提前规避主跌"))
        # Top 2 strongest bottoms -> show the early-bottom warning bar within [t .. t+6]
        for ie, dt, px, uu in sorted(troughs, key=lambda x: x[3], reverse=True)[:2]:
            win = evals[ie:min(len(evals), ie + 7)]
            best = max(win, key=lambda x: x["trendScore"])
            picked.append((best, f"阶段大底启动 (波段上涨 +{uu}%)", f"预警标签：{best['earlyWarningTag']}；RSRS={best['rsrs']:+.2f}、KDJ_J={best['kdjJ']} 领先转强"))
        # Add 1 low-trend range example
        chop = next((x for x in reversed(evals[:-10]) if x["regimeKey"] == "RANGE_CHOP"), None)
        if chop:
            picked.append((chop, "无趋势震荡示例", f"ADX={chop['adx']}<19 且 Bias20Z={chop['bias20Z']:+.2f}σ，系统识别震荡控仓防磨损"))
        seen_dts = set()
        for item, tag, note in sorted(picked, key=lambda p: p[0]["date"]):
            if item["date"] in seen_dts:
                continue
            seen_dts.add(item["date"])
            out.append({
                "date": item["date"], "tag": tag, "note": note, "close": item["close"],
                "rsrs": item["rsrs"], "cmf": item["cmf"], "trendScore": item["trendScore"],
                "escapeScore": item["escapeScore"], "regimeLabel": item["regimeLabel"], "fwd20d": item["f20"],
            })

    # Always append latest live coordinate
    lat = evals[-1]
    out.append({
        "date": lat["date"], "tag": "最新实盘坐标",
        "note": f"{lat['earlyWarningTag']} · {lat['tieVerdict']}",
        "close": lat["close"], "rsrs": lat["rsrs"], "cmf": lat["cmf"],
        "trendScore": lat["trendScore"], "escapeScore": lat["escapeScore"],
        "regimeLabel": lat["regimeLabel"], "fwd20d": lat["f20"],
    })
    return out


def run_backtest(bars, tech, code, ctx):
    start_idx = min(255, max(60, len(bars) // 5)) if len(bars) > 260 else 60
    asset_role = ASSET_ROLE_MAP.get(code, "MOMENTUM_TREND")
    dec = 2 if code == "000001.SS" else 3
    evals = []
    for i in range(start_idx, len(bars)):
        ev = evaluate_bar_dual(bars, tech, i, code, ctx)
        ev["f20"] = round((bars[i + 20]["close"] / bars[i]["close"] - 1.0) * 100.0, 2) if i + 20 < len(bars) else None
        ev["fmax20"] = round((max(x["high"] for x in bars[i + 1:i + 21]) / bars[i]["close"] - 1.0) * 100.0, 2) if i + 20 < len(bars) else None
        ev["fmin20"] = round((min(x["low"] for x in bars[i + 1:i + 21]) / bars[i]["close"] - 1.0) * 100.0, 2) if i + 20 < len(bars) else None
        ev.update(compute_execution_target(ev, asset_role, dec))
        evals.append(ev)

    lat = evals[-1]
    prev_ev = evals[-2] if len(evals) >= 2 else lat
    lat["deltaTrend"] = lat["trendScore"] - prev_ev["trendScore"]
    lat["deltaEscape"] = lat["escapeScore"] - prev_ev["escapeScore"]
    lat["deltaRsrs"] = round(lat["rsrs"] - prev_ev["rsrs"], 2)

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

    audit = compute_warning_audit(bars, evals, start_idx, asset_role=asset_role)
    examples = extract_turning_examples(evals, code, audit)
    audit.pop("_peaks", None)
    audit.pop("_troughs", None)

    return {
        "latest": lat,
        "regimeStats": regime_stats,
        "warningAudit": audit,
        "examples": examples,
        "series": {
            "dates": [x["date"] for x in evals],
            "prices": [x["close"] for x in evals],
            "opens": [x["open"] for x in evals],
            "ema20": [x["ema20"] for x in evals],
            "ema60": [x["ema60"] for x in evals],
            "execWeights": [x["execWeight"] for x in evals],
            "trends": [x["trendScore"] for x in evals],
            "escapes": [x["escapeScore"] for x in evals],
            "regimes": [x["regimeKey"] for x in evals],
            "rsrs": [x["rsrs"] for x in evals],
            "cmf": [x["cmf"] for x in evals],
            "f20": [x["f20"] for x in evals],
        },
    }


def _legacy_compute_portfolio_rotation_backtest_close(engines, etf_cards, switch_cost=0.0005, cash_apy=0.018):
    """6-ETF multi-asset rotation backtest: Equal B&H vs V8->Cash vs V8->Bank Shield (512800)."""
    codes_6 = ["588710", "588080", "512100", "515880", "512800", "562500"]
    maps = {}
    all_dates_set = set()
    for c in codes_6:
        ser = (engines.get(c) or {}).get("series") or {}
        dts = ser.get("dates") or []
        pxs = ser.get("prices") or []
        ews = ser.get("execWeights") or []
        e60s = ser.get("ema60") or []
        escs = ser.get("escapes") or []
        if not dts:
            continue
        mp = {}
        for idx, dt in enumerate(dts):
            mp[dt] = {
                "close": pxs[idx],
                "execW": ews[idx] if idx < len(ews) else 1.0,
                "ema60": e60s[idx] if idx < len(e60s) else pxs[idx],
                "esc": escs[idx] if idx < len(escs) else 30,
            }
            all_dates_set.add(dt)
        maps[c] = mp

    if "512800" not in maps:
        return {}

    # Anchor start when at least 5 of 6 ETFs have active engine series (typically 2022-12-26)
    sorted_dates = [d for d in sorted(all_dates_set) if sum(1 for c in codes_6 if d in maps.get(c, {})) >= 5]
    if len(sorted_dates) < 20:
        return {}

    cash_daily = cash_apy / 252.0
    bh_nav, cash_nav, bank_nav = [100.0], [100.0], [100.0]
    bh_rets, cash_rets, bank_rets = [], [], []
    prev_w_bh, prev_w_cash, prev_w_bank = {}, {}, {}

    for i in range(len(sorted_dates)):
        d = sorted_dates[i]
        active = [c for c in codes_6 if d in maps[c]]
        if i == 0:
            base = 1.0 / len(active)
            prev_w_bh = {c: base for c in active}
            prev_w_cash = {c: base * maps[c][d]["execW"] for c in active}
            idle0 = sum(base * (1.0 - maps[c][d]["execW"]) for c in active if c != "512800")
            bank_ok0 = (maps["512800"][d]["close"] >= maps["512800"][d]["ema60"]) and (maps["512800"][d]["esc"] < 65)
            prev_w_bank = dict(prev_w_cash)
            if bank_ok0:
                prev_w_bank["512800"] = prev_w_bank.get("512800", 0.0) + 0.5 * idle0
            continue

        d_prev = sorted_dates[i - 1]
        pair_active = [c for c in codes_6 if d in maps[c] and d_prev in maps[c]]
        if not pair_active:
            bh_nav.append(bh_nav[-1])
            cash_nav.append(cash_nav[-1])
            bank_nav.append(bank_nav[-1])
            bh_rets.append(0.0)
            cash_rets.append(0.0)
            bank_rets.append(0.0)
            continue

        base = 1.0 / len(pair_active)
        w_bh = {c: base for c in pair_active}
        w_cash = {c: base * maps[c][d_prev]["execW"] for c in pair_active}
        idle = sum(base * (1.0 - maps[c][d_prev]["execW"]) for c in pair_active if c != "512800")
        bank_prev = maps.get("512800", {}).get(d_prev)
        bank_ok = bool(bank_prev and bank_prev["close"] >= bank_prev["ema60"] and bank_prev["esc"] < 65 and "512800" in pair_active)
        w_bank = dict(w_cash)
        if bank_ok:
            w_bank["512800"] = w_bank.get("512800", 0.0) + 0.5 * idle

        def _step(w_now, prev_w_map, nav_list, rets_list, cost_mult=1.0):
            r_port = 0.0
            sum_w = 0.0
            for c in pair_active:
                wc = w_now.get(c, 0.0)
                sum_w += wc
                r_port += wc * (maps[c][d]["close"] / maps[c][d_prev]["close"] - 1.0)
            cash_w = max(0.0, 1.0 - sum_w)
            turn = sum(abs(w_now.get(c, 0.0) - prev_w_map.get(c, 0.0)) for c in set(w_now) | set(prev_w_map))
            net_r = r_port + cash_w * cash_daily - turn * switch_cost * cost_mult
            rets_list.append(net_r)
            nav_list.append(nav_list[-1] * (1.0 + net_r))
            return dict(w_now)

        # Equal-weight B&H holds static passive weights (no active timing churn)
        r_bh_day = sum(w_bh[c] * (maps[c][d]["close"] / maps[c][d_prev]["close"] - 1.0) for c in pair_active)
        bh_rets.append(r_bh_day)
        bh_nav.append(bh_nav[-1] * (1.0 + r_bh_day))
        prev_w_bh = dict(w_bh)

        prev_w_cash = _step(w_cash, prev_w_cash, cash_nav, cash_rets)
        prev_w_bank = _step(w_bank, prev_w_bank, bank_nav, bank_rets)

    # Today's live allocation weights (for next-day portfolio positioning)
    lat_map = {c: (engines.get(c) or {}).get("latest") or {} for c in codes_6}
    avail = [c for c in codes_6 if lat_map.get(c)]
    n_avail = max(1, len(avail))
    base_now = 1.0 / n_avail
    w_now_cash = {c: base_now * lat_map[c].get("execWeight", 0.0) for c in avail}
    idle_now = sum(base_now * (1.0 - lat_map[c].get("execWeight", 0.0)) for c in avail if c != "512800")
    l512 = lat_map.get("512800", {})
    bank_shield_on = bool(l512 and l512.get("close", 0.0) >= l512.get("ema60", 1e9) and l512.get("escapeScore", 100) < 65)
    w_now_bank = dict(w_now_cash)
    if bank_shield_on and "512800" in w_now_bank:
        w_now_bank["512800"] += 0.5 * idle_now

    today_weights = {}
    for c in avail:
        today_weights[c] = {
            "short": etf_cards.get(c, {}).get("short", c),
            "cashModePct": round(w_now_cash.get(c, 0.0) * 100.0, 1),
            "bankShieldPct": round(w_now_bank.get(c, 0.0) * 100.0, 1),
            "execWeightPct": round(lat_map[c].get("execWeight", 0.0) * 100.0, 0),
        }
    cash_rem_cash = round(max(0.0, 1.0 - sum(w_now_cash.values())) * 100.0, 1)
    cash_rem_bank = round(max(0.0, 1.0 - sum(w_now_bank.values())) * 100.0, 1)

    return {
        "startDate": sorted_dates[0],
        "endDate": sorted_dates[-1],
        "days": len(sorted_dates),
        "switchCostBp": round(switch_cost * 10000, 2),
        "cashApyPct": round(cash_apy * 100, 3),
        "bankShieldActive": bank_shield_on,
        "strategies": {
            "equalBh": _calc_perf_stats(bh_nav, bh_rets),
            "rotCash": _calc_perf_stats(cash_nav, cash_rets),
            "rotBankShield": _calc_perf_stats(bank_nav, bank_rets),
        },
        "series": {
            "dates": sorted_dates,
            "eqBhNav": [round(x, 2) for x in bh_nav],
            "rotCashNav": [round(x, 2) for x in cash_nav],
            "rotBankShieldNav": [round(x, 2) for x in bank_nav],
        },
        "todayWeights": {
            "items": today_weights,
            "cashPctOnly": cash_rem_cash,
            "cashPctBankShield": cash_rem_bank,
        },
    }


def compute_portfolio_rotation_backtest(engines, etf_cards, switch_cost=0.0005, cash_apy=0.018):
    """T-close signal -> T+1-open fills with actual shares, cash and weight drift."""
    codes_6 = ["588710", "588080", "512100", "515880", "512800", "562500"]
    maps = {}
    all_dates_set = set()
    for code in codes_6:
        ser = (engines.get(code) or {}).get("series") or {}
        dts, pxs = ser.get("dates") or [], ser.get("prices") or []
        opens = ser.get("opens") or []
        ews = ser.get("execWeights") or []
        e20s, e60s, escs = ser.get("ema20") or [], ser.get("ema60") or [], ser.get("escapes") or []
        mp = {}
        for idx, dt in enumerate(dts):
            close = pxs[idx]
            mp[dt] = {
                "open": opens[idx] if idx < len(opens) and opens[idx] > 0 else close,
                "close": close,
                "execW": ews[idx] if idx < len(ews) else 1.0,
                "ema20": e20s[idx] if idx < len(e20s) else close,
                "ema60": e60s[idx] if idx < len(e60s) else close,
                "esc": escs[idx] if idx < len(escs) else 30,
            }
            all_dates_set.add(dt)
        if mp:
            maps[code] = mp
    if "512800" not in maps:
        return {}

    sorted_dates = [d for d in sorted(all_dates_set) if sum(1 for c in codes_6 if d in maps.get(c, {})) >= 5]
    if len(sorted_dates) < 20:
        return {}
    cash_daily = (1.0 + cash_apy) ** (1.0 / 252.0) - 1.0

    def rotation_weights(mode, active, d_prev):
        base = 1.0 / len(active)
        if mode == "equalRebalanced":
            return {c: base for c in active}
        w = {}
        for c in active:
            sig = maps[c][d_prev]
            if mode == "emaCash":
                # Same EMA60 bank role; only the momentum top shield is removed.
                ew = sig["execW"] if c == "512800" else (1.0 if sig["close"] >= sig["ema20"] else 0.0)
            else:
                ew = sig["execW"]
            w[c] = base * ew
        if mode != "rotBankShield" or "512800" not in active:
            return w
        idle = sum(base * (1.0 - maps[c][d_prev]["execW"]) for c in active if c != "512800")
        bank = maps["512800"][d_prev]
        bank_ok = bank["close"] >= bank["ema60"] * 1.005 and bank["esc"] < 65
        if bank_ok:
            transfer = min(0.5 * idle, max(0.0, 0.35 - w.get("512800", 0.0)))
            w["512800"] = w.get("512800", 0.0) + transfer
        return w

    def run(mode):
        first = sorted_dates[0]
        active0 = [c for c in codes_6 if c in maps and first in maps[c]]
        if mode in ("equalBh", "equalRebalanced"):
            target0 = {c: 1.0 / len(active0) for c in active0}
        else:
            target0 = rotation_weights(mode, active0, first)
        invested0 = sum(target0.values())
        shares = {c: 100.0 * target0[c] / maps[c][first]["close"] for c in active0}
        cash = 100.0 * (1.0 - invested0)
        navs, rets = [100.0], []
        turnover = 0.0
        max_bank_w = 0.0
        prev_active = set(active0)
        for i in range(1, len(sorted_dates)):
            dt, d_prev = sorted_dates[i], sorted_dates[i - 1]
            pair_active = [c for c in codes_6 if dt in maps[c] and d_prev in maps[c]]
            if not pair_active:
                navs.append(navs[-1])
                rets.append(0.0)
                continue
            cash *= 1.0 + cash_daily
            open_values = {c: shares.get(c, 0.0) * maps[c][dt]["open"] for c in pair_active}
            nav_open = sum(open_values.values()) + cash
            active_now = set(pair_active)
            needs_universe_reset = active_now != prev_active
            if mode == "equalBh" and not needs_universe_reset:
                trade_value = 0.0
            else:
                if mode in ("equalBh", "equalRebalanced"):
                    target = {c: 1.0 / len(pair_active) for c in pair_active}
                else:
                    target = rotation_weights(mode, pair_active, d_prev)
                target_values = {c: target[c] * nav_open for c in pair_active}
                trade_value = sum(abs(target_values[c] - open_values[c]) for c in pair_active)
                cost_value = trade_value * switch_cost
                nav_after = nav_open - cost_value
                shares = {c: target[c] * nav_after / maps[c][dt]["open"] for c in pair_active}
                cash = (1.0 - sum(target.values())) * nav_after
                if mode == "rotBankShield":
                    max_bank_w = max(max_bank_w, target.get("512800", 0.0))
            nav_close = sum(shares.get(c, 0.0) * maps[c][dt]["close"] for c in pair_active) + cash
            turnover += trade_value / nav_open if nav_open > 0 else 0.0
            rets.append(nav_close / navs[-1] - 1.0)
            navs.append(nav_close)
            prev_active = active_now
        return navs, rets, turnover, max_bank_w

    results = {}
    for mode in ("equalBh", "equalRebalanced", "emaCash", "rotCash", "rotBankShield"):
        navs, rets, turnover, max_bank_w = run(mode)
        st = _calc_perf_stats(navs, rets, cash_apy)
        st["turnover"] = round(turnover, 2)
        results[mode] = {"stats": st, "navs": navs, "maxBankW": max_bank_w}

    def slice_stats(navs, start):
        vals = [100.0]
        for i in range(start + 1, len(navs)):
            vals.append(vals[-1] * navs[i] / navs[i - 1])
        rets = [vals[i] / vals[i - 1] - 1.0 for i in range(1, len(vals))]
        return _calc_perf_stats(vals, rets, cash_apy)

    common_idx = next(i for i, d in enumerate(sorted_dates) if all(d in maps[c] for c in codes_6))
    oos_idx = int(len(sorted_dates) * 0.8)
    common_stats = {mode: slice_stats(v["navs"], common_idx) for mode, v in results.items()}
    oos_stats = {mode: slice_stats(v["navs"], oos_idx) for mode, v in results.items()}

    lat_map = {c: (engines.get(c) or {}).get("latest") or {} for c in codes_6}
    avail = [c for c in codes_6 if lat_map.get(c)]
    base_now = 1.0 / max(1, len(avail))
    w_now_cash = {c: base_now * lat_map[c].get("execWeight", 0.0) for c in avail}
    idle_now = sum(base_now * (1.0 - lat_map[c].get("execWeight", 0.0)) for c in avail if c != "512800")
    l512 = lat_map.get("512800", {})
    bank_shield_on = bool(l512 and l512.get("close", 0.0) >= l512.get("ema60", 1e9) * 1.005 and l512.get("escapeScore", 100) < 65)
    w_now_bank = dict(w_now_cash)
    if bank_shield_on and "512800" in w_now_bank:
        transfer = min(0.5 * idle_now, max(0.0, 0.35 - w_now_bank["512800"]))
        w_now_bank["512800"] += transfer

    today_weights = {
        c: {
            "short": etf_cards.get(c, {}).get("short", c),
            "cashModePct": round(w_now_cash.get(c, 0.0) * 100.0, 1),
            "bankShieldPct": round(w_now_bank.get(c, 0.0) * 100.0, 1),
            "execWeightPct": round(lat_map[c].get("execWeight", 0.0) * 100.0, 0),
        } for c in avail
    }
    return {
        "startDate": sorted_dates[0],
        "endDate": sorted_dates[-1],
        "days": len(sorted_dates),
        "commonStartDate": sorted_dates[common_idx],
        "commonDays": len(sorted_dates) - common_idx,
        "executionTiming": "T日收盘信号 -> T+1开盘成交",
        "universeRule": "至少5只启动；固定份额基准仅在新增标的首次进入时等权纳入一次，之后份额漂移",
        "switchCostBp": round(switch_cost * 10000, 2),
        "cashApyPct": round(cash_apy * 100, 3),
        "bankShieldActive": bank_shield_on,
        "bankCapPct": 35.0,
        "bankShieldBufferPct": 0.5,
        "maxBankWeightPct": round(results["rotBankShield"]["maxBankW"] * 100.0, 1),
        "strategies": {mode: v["stats"] for mode, v in results.items()},
        "commonStrategies": common_stats,
        "oos20StartDate": sorted_dates[oos_idx],
        "oos20Strategies": oos_stats,
        "series": {
            "dates": sorted_dates,
            "eqBhNav": [round(x, 2) for x in results["equalBh"]["navs"]],
            "eqRebalancedNav": [round(x, 2) for x in results["equalRebalanced"]["navs"]],
            "emaCashNav": [round(x, 2) for x in results["emaCash"]["navs"]],
            "rotCashNav": [round(x, 2) for x in results["rotCash"]["navs"]],
            "rotBankShieldNav": [round(x, 2) for x in results["rotBankShield"]["navs"]],
        },
        "todayWeights": {
            "items": today_weights,
            "cashPctOnly": round(max(0.0, 1.0 - sum(w_now_cash.values())) * 100.0, 1),
            "cashPctBankShield": round(max(0.0, 1.0 - sum(w_now_bank.values())) * 100.0, 1),
        },
    }


def zone_name_for_price(px, lv):
    if px < lv["stopLoss"]:
        return "破位硬止损区"
    if px <= lv["dipHigh"]:
        return "核心低吸支撑区"
    if px < lv["breakoutLow"]:
        return "震荡持有观察区"
    if px < lv["tpLow"]:
        return "右侧突破进攻区"
    return "筹码密集止盈区"


def build_daily_conclusions_and_rules(obs_date, etf_cards, engines, board_data, macro, fwd_rates, nt, constituent_summary):
    """Generate dynamic daily conclusions per ETF + overall market + live classic rule matching."""
    codes_6 = ["588710", "588080", "512100", "515880", "512800", "562500"]
    avail_6 = [c for c in codes_6 if c in engines and engines[c].get("latest")]
    all_codes = codes_6 + ["000001.SS"]

    sorted_by_trend = sorted(avail_6, key=lambda c: engines[c]["latest"].get("trendScore", 0), reverse=True)
    sorted_by_risk = sorted(avail_6, key=lambda c: engines[c]["latest"].get("escapeScore", 0), reverse=True)
    leader_c = sorted_by_trend[0] if sorted_by_trend else None
    top_risk_c = sorted_by_risk[0] if sorted_by_risk else None
    leader_l = engines[leader_c]["latest"] if leader_c else {}
    risk_l = engines[top_risk_c]["latest"] if top_risk_c else {}

    b_pct = board_data.get("breadthPct") if board_data else None
    top3_str = "、".join(f"{x['name']}({x['amtYi']}亿/{x['pct']:+.2f}%)" for x in (board_data or {}).get("top15", [])[:3]) or "--"
    if b_pct is not None:
        if b_pct >= 70.0:
            board_tone = f"全市场赚钱效应扩散强劲（{board_data['upBoards']}/{board_data['totalBoards']} 行业上涨，{b_pct}%），资金顺风支持主线趋势持有。"
        elif b_pct >= 45.0:
            board_tone = f"行业呈结构性轮动分化（上涨 {b_pct}%，前30大行业红{board_data['top30Up']}绿{board_data['top30Down']}），宜聚焦成交前三核心主线，避免跟风后排。"
        else:
            board_tone = f"行业扩散度偏冷（仅 {b_pct}% 上涨），按『市场阶段>资金主线>个股信号』框架应主动收紧总仓位上限。"
    else:
        board_tone = "行业扩散数据暂缺，请参考成交额与各 ETF 双引擎评分。"
    board_conclusion = f"{board_tone} 今日新浪49行业成交前三主线：{top3_str}。"

    ss_l = engines.get("000001.SS", {}).get("latest", {})
    fr_lbl = fwd_rates.get("regime", {}).get("label", "--")
    nt_s = nt.get("compositeScore", "--")
    im_disc = (nt.get("imFutures") or {}).get("anchorAnnDiscount")
    market_summary = (
        f"【{obs_date} 实盘总评】全A日成交 {macro.get('ashareTurnoverTril', '--')} 万亿元，两融 {macro.get('marginBalTril', '--')} 万亿元；"
        f"上证 {ss_l.get('close', '--')} 点（{ss_l.get('regimeLabel', '--')}），49行业扩散度 {b_pct if b_pct is not None else '--'}%。"
        + (
            f"6只追踪ETF中，趋势最强为 {leader_c} {etf_cards[leader_c]['short']}（趋势{leader_l.get('trendScore', '--')}/风险{leader_l.get('escapeScore', '--')}），"
            f"风险最高为 {top_risk_c} {etf_cards[top_risk_c]['short']}（趋势{risk_l.get('trendScore', '--')}/风险{risk_l.get('escapeScore', '--')}，{risk_l.get('earlyWarningTag', '--')}）。"
            if leader_c and top_risk_c else ""
        )
        + f"外部美债10Y {macro.get('us10y', '--')}%、VIX {macro.get('vix', '--')}（{fr_lbl}），国家队/宽基承接综合 {nt_s} 分"
        + (f"（IM年化贴水 {im_disc}%）。" if im_disc is not None else "。")
    )

    etf_conclusions = {}
    for c in all_codes:
        card = etf_cards.get(c, {})
        lat = engines.get(c, {}).get("latest", {})
        if not lat:
            continue
        px = card.get("price", lat["close"])
        lv = card.get("levels", {})
        zone = zone_name_for_price(px, lv) if lv else "--"
        d_tr = lat.get("deltaTrend", 0)
        d_es = lat.get("deltaEscape", 0)
        cs = constituent_summary.get(c)
        cs_txt = f" 成分股{cs['above20Count']}/{cs['total']}只站稳20日线（{cs['resonanceLabel']}）。" if cs else "（宽基指数不单列个股，结合行业扩散与基差评估。）"
        exec_pct = int(round(lat.get("execWeight", 0.0) * 100))
        trig_px = lat.get("triggerPrice", "--")
        trig_buf = lat.get("triggerBufferPct", 0.0)
        etf_conclusions[c] = (
            f"【{c} {card.get('short', '')}】收盘 {px}（{card.get('pct', lat['pct']):+.2f}%），处于「{zone}」。"
            f"趋势分 {lat['trendScore']}（较上日 {d_tr:+d}）/ 风险分 {lat['escapeScore']}（较上日 {d_es:+d}），判定：{lat['regimeLabel']}。"
            f"前瞻读数：RSRS {lat['rsrs']:+.2f}、CMF {lat['cmf']:+.2f}、Bias20Z {lat['bias20Z']:+.2f}σ、KDJ_J {lat['kdjJ']}、TD上/下 {lat['tdUp']}/{lat['tdDn']}，触发「{lat['earlyWarningTag']}」。{cs_txt}"
            f" 严格执行目标仓位 {exec_pct}%（{lat.get('execReason', '--')}；关键均线触发位 {trig_px}，安全垫 {trig_buf:+.2f}%）。操作纲领：{lat['tieVerdict']}"
        )

    # Classic rules + live daily matching
    high_blow = [c for c in avail_6 if engines[c]["latest"]["topWarnPulse"]]
    overheat_c = [c for c in avail_6 if abs(engines[c]["latest"]["bias20Z"]) >= 1.6 and engines[c]["latest"]["bias20Z"] > 0]
    bull_ride = [c for c in avail_6 if engines[c]["latest"]["regimeKey"] == "UPTREND" and engines[c]["latest"]["close"] > engines[c]["latest"]["ema5"]]
    bot_early = [c for c in avail_6 if engines[c]["latest"]["earlyBottomSignal"]]
    chop_c = [c for c in avail_6 if engines[c]["latest"]["regimeKey"] == "RANGE_CHOP"]
    weak_res = [c for c in ("588710", "588080", "515880", "512800", "562500") if c in engines and engines[c].get("latest") and constituent_summary.get(c, {}).get("above20Pct", 100) < 50.0 and engines[c]["latest"]["bias20"] > 0]

    tail_512 = nt.get("tail512100") or {}
    nt_active = (tail_512.get("tailSpikeMult", 0) >= 3.0) or ((im_disc or 99) <= 6.0)
    vix_risk = (macro.get("vixTermRatio") or 0.9) >= 1.03 or (macro.get("vix") or 0) >= 26

    classic_rules = [
        {
            "id": "rule_climax", "category": "逃顶风控",
            "title": "高位天量避雷针 / 放量反包破位必减仓",
            "rule": "60日高位区出现量比≥1.85倍+长上影线≥44%，或高位后放量跌破3日低点与EMA5，均线未死叉前直接抬升风险分至70+压降仓位。",
            "basis": "2000–2026全样本验证（精准命中 588710 7·01大顶与 12·10 天量冲高回落）。",
            "triggered": len(high_blow) > 0, "matchedCodes": high_blow,
            "liveDetail": f"今日触发：{', '.join(high_blow)}" if high_blow else "今日暂无ETF触发天量见顶/反包脉冲。",
        },
        {
            "id": "rule_zscore", "category": "前瞻归一化",
            "title": "用 250 日滚动 Z-score 替代固定乖离率阈值",
            "rule": "低波指数（上证/银行）与高波芯片（588710）天然振幅悬殊，按各自1年标准差（σ）归一化后，>1.8σ 警惕过热、<-1.3σ 盯紧超跌拐点。",
            "basis": "使 000001.SS（2007/2015顶）与 588710 共用同一标尺，消除高波误报与低波漏报。",
            "triggered": len(overheat_c) > 0, "matchedCodes": overheat_c,
            "liveDetail": f"今日 Bias20Z≥1.6σ 偏热：{', '.join(overheat_c)}" if overheat_c else "当前各ETF均未出现极端 >1.6σ 过热。",
        },
        {
            "id": "rule_bull_hold", "category": "主升纪律",
            "title": "上升期沿 5/20 日线干净阳线推进，少做频繁差价",
            "rule": "当价格站在 EMA5/EMA20 上方且日内非长上影放量出货时，启动主升保护盾（封顶风险分≤60），防止震荡洗盘被甩下主升浪。",
            "basis": "一杆清手册核心纪律：上升趋势持股待涨，减少过早下车。",
            "triggered": len(bull_ride) > 0, "matchedCodes": bull_ride,
            "liveDetail": f"今日稳居上升趋势通道：{', '.join(bull_ride)}" if bull_ride else "今日无ETF处于纯上升通道稳态持仓区。",
        },
        {
            "id": "rule_bottom_div", "category": "左侧先手",
            "title": "底背离 + 超跌 + 拐头确认：提前布局左侧试探仓",
            "rule": "60日低位区出现 RSI/MACD/RSRS/CMF 任一底背离或 KDJ_J≤12/TD下九转，一旦收复 EMA5 或 MACD 柱转升，先建 45% 底仓，站稳 EMA20 再加满右侧。",
            "basis": "7标的2000–2026实测 82/82 (100%) 重大底部实现提前或5日内捕获。",
            "triggered": len(bot_early) > 0, "matchedCodes": bot_early,
            "liveDetail": f"今日触发左侧底部前瞻：{', '.join(bot_early)}" if bot_early else "今日暂无ETF触发底部超跌背离反转。",
        },
        {
            "id": "rule_chop_grid", "category": "震荡防损",
            "title": "ADX<19 均线粘连震荡期：只做 20%–30% 网格",
            "rule": "无趋势阶段频繁追涨杀跌是净值磨损主因；在布林挤压 BW%<22% 未放量选方向前，绝不重仓赌方向。",
            "basis": "588710 2025年末/2026年9月末震荡期实证，规避反复假突破损耗。",
            "triggered": len(chop_c) > 0, "matchedCodes": chop_c,
            "liveDetail": f"今日无趋势震荡：{', '.join(chop_c)}" if chop_c else "当前各ETF均有明确波段方向或过渡倾向。",
        },
        {
            "id": "rule_breadth_cap", "category": "大盘择时",
            "title": "市场阶段 > 资金主线 > 交易信号：扩散度定总仓位",
            "rule": "全市场行业上涨占比 <40% 或上证处于下跌防守态时，即便个别板块活跃也应压低整体总仓位上限；唯有扩散度>60%才适宜进攻。",
            "basis": "三层战略-战役-战术研究框架核心第一铁律。",
            "triggered": b_pct is not None and (b_pct < 45.0 or b_pct >= 65.0), "matchedCodes": ["000001.SS"],
            "liveDetail": f"当前行业扩散度 {b_pct if b_pct is not None else '--'}%（{'顺风高扩散' if (b_pct or 0)>=65 else ('逆风偏冷' if (b_pct or 100)<45 else '结构分化')}）。",
        },
        {
            "id": "rule_nt_tail", "category": "资金博弈",
            "title": "宽基尾盘15分钟放量 + IM 贴水收敛验证国家队托底",
            "rule": "当 512100/510300 尾盘15分钟脉冲 ≥3倍 且 IM 远季年化贴水收敛至 ≤6% 时，大盘向下深跌概率显著收敛；反之贴水 >15% 需防系统性对冲压盘。",
            "basis": "中央稳市机制下宽基平准资金与股指期货基差微观结构共振规律。",
            "triggered": nt_active, "matchedCodes": ["512100"],
            "liveDetail": f"512100 尾盘脉冲 {tail_512.get('tailSpikeMult', '--')}x · IM年化贴水 {im_disc if im_disc is not None else '--'}%。",
        },
        {
            "id": "rule_barbell", "category": "资产配置",
            "title": "高波成长靠控仓降回撤，低波红利（512800）做组合压舱锚",
            "rule": "高波动赛道（科创设备/机器人/通信）用双引擎逃顶可将最大回撤从 -56%~-61% 压降至 -20%~-34%；银行红利低回撤特性适合作为哑铃组合另一端底仓。",
            "basis": "全周期回测对比与哑铃配置风险平价原则。",
            "triggered": engines.get("512800", {}).get("latest", {}).get("escapeScore", 0) < 40, "matchedCodes": ["512800"],
            "liveDetail": f"512800 当前风险分 {engines.get('512800', {}).get('latest', {}).get('escapeScore', '--')}，可发挥防御压舱作用。",
        },
        {
            "id": "rule_macro_shock", "category": "宏观风控",
            "title": "看美债相对 60 日均线斜率与 VIX 期限倒挂，不机械刻舟绝对利率",
            "rule": "决定估值杀伤的是利率上行加速度（US10Y - MA60）和 VIX/VIX3M 期限结构倒挂（≥1.03），而非静态绝对利率水平。",
            "basis": "修复固定5%阈值误伤2006–2007牛市，并在历次流动性危机精准报警。",
            "triggered": vix_risk, "matchedCodes": ["515880", "588710"],
            "liveDetail": f"美债10Y={macro.get('us10y', '--')}% ｜ VIX/VIX3M={macro.get('vixTermRatio', '--')}。",
        },
        {
            "id": "rule_constituent", "category": "微观验证",
            "title": "ETF 强拉但成分股过半失守 20 日线：警惕权重失真假突破",
            "rule": "除全市场宽基（512100/上证）外，行业 ETF 若前五大重仓与分化股站上 EMA20 比例低于 50%，上涨持续性存疑，不盲目追高。",
            "basis": "通过 27 只核心成分股内部宽度交叉验证 ETF 指数表层强弱。",
            "triggered": len(weak_res) > 0, "matchedCodes": weak_res,
            "liveDetail": f"今日指数偏强但成分股共振<50%：{', '.join(weak_res)}" if weak_res else "今日各行业ETF成分股内部宽度与指数方向基本一致。",
        },
    ]

    return {
        "marketSummary": market_summary,
        "boardConclusion": board_conclusion,
        "etfConclusions": etf_conclusions,
    }, classic_rules


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    prev_dash = json.loads(DASHBOARD_PATH.read_text(encoding="utf-8")) if DASHBOARD_PATH.exists() else {}
    prev_macro = prev_dash.get("macro", {})
    now_bjt = datetime.now(BJT)
    today_str = now_bjt.strftime("%Y-%m-%d")
    field_status = {}

    # 1. Live quotes (6 ETFs + 510300 + sh000001 + 27 WATCH_STOCKS)
    qt_syms = [f"{x['prefix']}{x['code']}" for x in ETF_LIST] + ["sh510300", "sh000001"] + [f"{x['prefix']}{x['code']}" for x in WATCH_STOCKS]
    live_quotes = {}
    try:
        live_quotes = fetch_live_quotes_tencent(qt_syms)
        sh_q_dt = live_quotes.get("sh000001", {}).get("date") or today_str
        field_status["实盘行情快照（6只ETF+上证+27只重点成分股）"] = f"正常 · 成功更新 {len(live_quotes)}/{len(qt_syms)} 只标的 (腾讯财经 @ {sh_q_dt})"
    except Exception as e:
        field_status["实盘行情快照（6只ETF+上证+27只重点成分股）"] = f"降级沿用前值 · {e}"

    # 2. Full Historical K-lines (stitched with today's live quote OHLCV!)
    klines = {}
    for code, sym, sy in [
        ("588710", "sh588710", 2025), ("588080", "sh588080", 2020),
        ("512100", "sh512100", 2016), ("515880", "sh515880", 2019),
        ("512800", "sh512800", 2017), ("562500", "sh562500", 2021),
        ("510300", "sh510300", 2012),
    ]:
        try:
            klines[code] = fetch_etf_full_gtimg(sym, sy, live_q=live_quotes.get(sym))
            field_status[f"复权日线_{code}"] = f"正常 · {len(klines[code])} 根 ({klines[code][0]['date']} 至 {klines[code][-1]['date']})"
        except Exception as e:
            klines[code] = []
            field_status[f"复权日线_{code}"] = f"异常 · {e}"

    # 000001.SS 2000-present: merge Yahoo long history + Tencent recent years + today's live bar
    ss_bars = []
    ss_src = []
    try:
        yf_ss, _, _ = fetch_yf_full("000001.SS", 946684800)
        if yf_ss:
            ss_bars = yf_ss
            ss_src.append("Yahoo Finance")
    except Exception:
        pass
    try:
        patch_start = max(2025, now_bjt.year - 1) if ss_bars else 2000
        gt_ss, _, _ = fetch_index_full_gtimg("sh000001", patch_start)
        if gt_ss:
            merged_ss = {b["date"]: b for b in ss_bars}
            for b in gt_ss:
                merged_ss[b["date"]] = b
            ss_bars = [merged_ss[k] for k in sorted(merged_ss.keys())]
            ss_src.append("腾讯财经日线")
    except Exception:
        pass
    if ss_bars:
        ss_bars = stitch_live_bar(ss_bars, live_quotes.get("sh000001"), is_index=True)
        klines["000001.SS"] = ss_bars
        field_status["2000年至今上证长周期基准"] = f"正常 · {len(ss_bars)} 根 ({ss_bars[0]['date']} 至 {ss_bars[-1]['date']}) ({'+'.join(ss_src)})"
    else:
        klines["000001.SS"] = []
        field_status["2000年至今上证长周期基准"] = "降级 · 未能获取上证历史K线"

    idx300_map = {}
    try:
        _, idx300_map, _ = fetch_yf_full("000300.SS", 1104537600)
    except Exception:
        pass
    if klines.get("510300"):
        idx300_map = {b["date"]: b["close"] for b in klines["510300"]}

    # 3. Sina Industry Board + A-share turnover + optional EM stock advance/decline breadth
    ashare_dt = live_quotes.get("sh000001", {}).get("date") or today_str
    board_data = None
    try:
        board_data = fetch_sina_industry_board(ashare_dt)
        em_breadth = fetch_market_breadth_em()
        if board_data and em_breadth:
            board_data.update(em_breadth)
        extra_s = f"，个股红{board_data['upStocks']}/绿{board_data['downStocks']}" if (board_data and "upStocks" in board_data) else ""
        field_status["全市场行业成交金额榜与扩散率"] = f"正常 · {board_data['totalBoards']}个行业，扩散度 {board_data['breadthPct']}%{extra_s} ({board_data['asOf']})"
    except Exception as e:
        board_data = prev_dash.get("boardRanking")
        field_status["全市场行业成交金额榜与扩散率"] = f"降级沿用前值 · {e}"

    ashare_vol = None
    try:
        ashare_vol = fetch_ashare_turnover_sina()
        field_status["沪深两市总成交额"] = f"正常 · {ashare_vol} 万亿元 ({ashare_dt})"
    except Exception as e:
        ashare_vol = prev_macro.get("ashareTurnoverTril")
        field_status["沪深两市总成交额"] = f"降级沿用前值 · {e}"

    # 4. National Team / Broad ETF Funds
    tail_512, tail_510 = None, None
    try:
        tail_512 = fetch_5min_tail_pulse("sh512100")
        tail_510 = fetch_5min_tail_pulse("sh510300")
        field_status["宽基ETF资金尾盘15分钟脉冲"] = f"正常 · 512100尾盘 {tail_512['tail15mYi']}亿 (占比 {tail_512['tailSharePct']}% @ {tail_512['date']})"
    except Exception as e:
        field_status["宽基ETF资金尾盘15分钟脉冲"] = f"降级 · {e}"

    sse_shares = {}
    try:
        sse_shares = fetch_sse_etf_shares()
        dt_s = next(iter(sse_shares.values()))["statDate"] if sse_shares else "--"
        field_status["上交所官方ETF每日份额"] = f"正常 · 已获取 {len(sse_shares)} 只ETF (统计日 {dt_s})"
    except Exception as e:
        field_status["上交所官方ETF每日份额"] = f"降级 · {e}"

    im_data = None
    try:
        im_data = fetch_im_futures_discount(now_bjt.date())
        field_status["中金所IM期指年化贴水"] = f"正常 · {im_data['anchorContract']} 年化贴水 {im_data['anchorAnnDiscount']}%" if im_data else "暂缺"
    except Exception as e:
        im_data = prev_dash.get("nationalTeam", {}).get("imFutures")
        field_status["中金所IM期指年化贴水"] = f"降级沿用前值 · {e}"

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

    # 6. Global Macro, VIX Term Structure, Fed Forward Curve & Overseas Stock Mappings
    yf_maps, yf_last = {}, {}
    yf_specs = [
        ("tnx", "^TNX", 946684800, "美国10年期国债收益率"),
        ("irx", "^IRX", 946684800, "美国3个月短债收益率"),
        ("fvx", "^FVX", int(time.time()) - 86400 * 40, "美国5年期国债收益率"),
        ("tyx", "^TYX", int(time.time()) - 86400 * 40, "美国30年期国债收益率"),
        ("vix", "^VIX", 946684800, "VIX恐慌指数(2000至今)"),
        ("vix3m", "^VIX3M", 1136073600, "VIX3M远期波动率(期限结构)"),
        ("sox", "^SOX", 946684800, "费城半导体指数SOX(2000至今)"),
        ("oil", "CL=F", 946684800, "WTI原油期货(2000至今)"),
        ("soxx", "SOXX", int(time.time()) - 86400 * 60, "美股半导体ETF(SOXX)"),
        ("mu", "MU", int(time.time()) - 86400 * 60, "美光科技(MU)"),
        ("nvda", "NVDA", int(time.time()) - 86400 * 60, "英伟达(NVDA)"),
        ("tsla", "TSLA", int(time.time()) - 86400 * 60, "特斯拉(TSLA·机器人映射)"),
    ]
    def _fetch_one_yf(spec):
        k, sym, p1, cn_name = spec
        try:
            _, mp, lp = fetch_yf_full(sym, p1)
            ld_k = max(mp.keys()) if mp else "--"
            st_msg = f"正常 · {lp:.3f} ({ld_k})" if lp else "暂缺"
            return k, mp, lp, cn_name, st_msg
        except Exception as e:
            return k, {}, None, cn_name, f"降级 · {e}"

    with ThreadPoolExecutor(max_workers=6) as pool:
        for k, mp, lp, cn_name, st_msg in pool.map(_fetch_one_yf, yf_specs):
            yf_maps[k], yf_last[k] = mp, lp
            field_status[cn_name] = st_msg

    fed_fwd = {"effr": None, "targetBand": None, "zqSeries": {}, "curve": []}
    try:
        fed_fwd = fetch_fed_forward_curve(now_bjt.date())
        field_status["CBOT联邦基金期货远期曲线"] = f"正常 · 已获取 {len(fed_fwd['curve'])} 个期限合约"
    except Exception as e:
        fed_fwd = prev_dash.get("forwardRates", fed_fwd)
        field_status["CBOT联邦基金期货远期曲线"] = f"降级沿用前值 · {e}"

    # Precompute US10Y 60d rolling average map
    tnx_items = sorted(yf_maps.get("tnx", {}).items())
    tnx_ma60_map, tnx_buf = {}, []
    for dt_k, v_k in tnx_items:
        tnx_buf.append(v_k)
        w_buf = tnx_buf[-60:]
        tnx_ma60_map[dt_k] = sum(w_buf) / len(w_buf)

    # History & SSE share deltas
    history = json.loads(HISTORY_PATH.read_text(encoding="utf-8")) if HISTORY_PATH.exists() else {"daily": [], "conclusionLog": []}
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

    # 7. Dual-Engine Evaluation, Adaptive Levels, Warning Audit & Examples
    ctx = {
        "tnx": prep_lookup(yf_maps["tnx"]), "tnx_ma60": prep_lookup(tnx_ma60_map),
        "irx": prep_lookup(yf_maps["irx"]),
        "vix": prep_lookup(yf_maps["vix"]), "vix3m": prep_lookup(yf_maps["vix3m"]),
        "zqf": prep_lookup(fed_fwd.get("zqSeries", {})),
        "oil": prep_lookup(yf_maps["oil"]), "sox": prep_lookup(yf_maps["sox"]),
        "rzrq": prep_lookup(rzrq), "idx300": prep_lookup(idx300_map),
        "k512_map": {x["date"]: x for x in klines.get("512100", [])},
        "k300_map": {x["date"]: x for x in klines.get("510300", [])},
        "live_nt_boost": nt_boost,
    }

    engines = {}
    dynamic_levels = {}
    examples_all = {}
    warning_audit = {}
    live_ohlcv = {}
    live_seeds = {}
    for code in ["588710", "588080", "512100", "515880", "512800", "562500", "510300", "000001.SS"]:
        bars = klines.get(code, [])
        if len(bars) > 80:
            tech = compute_tech(bars)
            win_start = max(0, len(bars) - 300)
            live_ohlcv[code] = [
                [
                    b["date"], round(b["open"], 3), round(b["high"], 3),
                    round(b["low"], 3), round(b["close"], 3),
                    round(b["vol"], 2), round(b["amt"], 1)
                ]
                for b in bars[win_start:]
            ]
            if win_start > 0:
                si = win_start - 1
                live_seeds[code] = {
                    "ema5": round(tech["ema5"][si], 6), "ema10": round(tech["ema10"][si], 6),
                    "ema20": round(tech["ema20"][si], 6), "ema30": round(tech["ema30"][si], 6),
                    "ema60": round(tech["ema60"][si], 6), "ema120": round(tech["ema120"][si], 6),
                    "ema250": round(tech["ema250"][si], 6), "ema12": round(tech["ema12"][si], 6),
                    "ema26": round(tech["ema26"][si], 6), "dea": round(tech["dea"][si], 6),
                    "atr14": round(tech["atr14"][si], 6),
                }
            else:
                live_seeds[code] = None
            if code != "510300":
                res = run_backtest(bars, tech, code, ctx)
                examples_all[code] = res.pop("examples", [])
                warning_audit[code] = res.pop("warningAudit", {})
                engines[code] = res
                dynamic_levels[code] = compute_dynamic_levels(bars, tech, code)

    # Assemble ETF Cards
    etf_cards = {}
    for item in ETF_LIST:
        c = item["code"]
        q = live_quotes.get(f"{item['prefix']}{c}", {})
        eng = engines.get(c, {}).get("latest", {})
        bars_c = klines.get(c, [])
        px = q.get("price") or eng.get("close") or 0.0
        h52 = q.get("high52") or (round(max(x["high"] for x in bars_c[-252:]), 3) if bars_c else None)
        l52 = q.get("low52") or (round(min(x["low"] for x in bars_c[-252:]), 3) if bars_c else None)
        etf_cards[c] = {
            **item, "price": px, "pct": q.get("pct", eng.get("pct", 0.0)),
            "turnoverYi": q.get("turnoverYi") or eng.get("amtYi"),
            "high52": h52, "low52": l52,
            "sharesYi": share_deltas.get(c, {}).get("sharesYi") or q.get("sharesYi"),
            "deltaSharesYi": share_deltas.get(c, {}).get("deltaSharesYi"),
            "deltaFlowYi": share_deltas.get(c, {}).get("deltaFlowYi"),
            "levels": dynamic_levels.get(c, {}), "latestSignal": eng,
        }

    ss_bars_c = klines.get("000001.SS", [])
    ss_latest = engines.get("000001.SS", {}).get("latest", {})
    ss_q = live_quotes.get("sh000001", {})
    ss_h52 = round(max(x["high"] for x in ss_bars_c[-252:]), 2) if ss_bars_c else ss_q.get("high52")
    ss_l52 = round(min(x["low"] for x in ss_bars_c[-252:]), 2) if ss_bars_c else ss_q.get("low52")
    etf_cards["000001.SS"] = {
        "code": "000001.SS", "name": "上证综合指数（2000年至今大盘基准）", "short": "上证综指", "cat": "大盘基准",
        "role": "大盘趋势判断与2000年以来长周期回测基准",
        "price": ss_q.get("price") or ss_latest.get("close", 0.0),
        "pct": ss_q.get("pct", ss_latest.get("pct", 0.0)),
        "turnoverYi": ss_q.get("turnoverYi") or ss_latest.get("amtYi"),
        "high52": ss_h52, "low52": ss_l52,
        "sharesYi": None, "deltaSharesYi": None, "deltaFlowYi": None,
        "levels": dynamic_levels.get("000001.SS", {}), "latestSignal": ss_latest,
    }

    # Constituent Stocks (excluding 512100) - parallel fetch for fast reliable updates
    def _fetch_one_stock(st):
        sym = f"{st['prefix']}{st['code']}"
        q = live_quotes.get(sym, {})
        px, h52 = q.get("price"), q.get("high52")
        sm = fetch_stock_short_metrics(sym, live_q=q)
        return st, px, h52, q, sm

    stocks_out = []
    tech_ok_cnt = 0
    with ThreadPoolExecutor(max_workers=6) as pool:
        for st, px, h52, q, sm in pool.map(_fetch_one_stock, WATCH_STOCKS):
            if sm:
                tech_ok_cnt += 1
            stocks_out.append({
                **st, "price": px, "pct": q.get("pct"), "turnoverYi": q.get("turnoverYi"), "high52": h52,
                "dd52": round((px / h52 - 1.0) * 100.0, 1) if (px and h52) else None,
                **sm,
            })
    if tech_ok_cnt == len(WATCH_STOCKS):
        field_status["重点成分股20日趋势共振"] = f"正常 · {tech_ok_cnt}/{len(WATCH_STOCKS)} 只成分股完成EMA20与5日动量计算"
    elif tech_ok_cnt > 0:
        field_status["重点成分股20日趋势共振"] = f"部分正常 · {tech_ok_cnt}/{len(WATCH_STOCKS)} 只成分股完成趋势计算"
    else:
        field_status["重点成分股20日趋势共振"] = "降级 · 未能拉取成分股日线序列"

    constituent_summary = {}
    for etf_code in ("588710", "588080", "515880", "512800", "562500"):
        items = [s for s in stocks_out if s["etf"] == etf_code]
        total = len(items)
        up_cnt = sum(1 for s in items if s.get("pct") is not None and s["pct"] > 0)
        ab20_items = [s for s in items if s.get("aboveEma20") is not None]
        ab20_cnt = sum(1 for s in ab20_items if s["aboveEma20"])
        ab20_pct = round(ab20_cnt / len(ab20_items) * 100.0, 1) if ab20_items else 0.0
        r5_vals = [s["ret5d"] for s in items if s.get("ret5d") is not None]
        avg_r5 = round(sum(r5_vals) / len(r5_vals), 2) if r5_vals else 0.0
        if ab20_pct >= 70.0:
            res_lbl = "成分股强共振"
        elif ab20_pct >= 40.0:
            res_lbl = "权重结构分化"
        else:
            res_lbl = "成分股普遍走弱"
        constituent_summary[etf_code] = {
            "total": total, "upCount": up_cnt, "above20Count": ab20_cnt,
            "above20Pct": ab20_pct, "avgRet5d": avg_r5, "resonanceLabel": res_lbl,
        }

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
        rate_regime = {"key": "HOLD_PLATEAU", "label": "高利率平台观察期", "cls": "amber", "summary": "远期利率预期窄幅拉锯，关注美债10Y相对均线斜率与VIX期限结构变化。"}

    us10y_val = round(yf_last["tnx"], 3) if yf_last.get("tnx") else prev_macro.get("us10y", 4.5)
    us3m_val = round(yf_last["irx"], 3) if yf_last.get("irx") else prev_macro.get("us3m", 4.2)
    vix_val = round(yf_last["vix"], 2) if yf_last.get("vix") else prev_macro.get("vix", 20.0)
    vix3m_val = round(yf_last["vix3m"], 2) if yf_last.get("vix3m") else prev_macro.get("vix3m", 21.5)
    cn10y_val = cn10y["yield"] if cn10y else prev_macro.get("cn10y", 1.55)

    rz_dates = sorted(rzrq.keys())
    rz_latest = rzrq[rz_dates[-1]] if rz_dates else {}
    rz_20d = round((rz_latest["rzyeTril"] / rzrq[rz_dates[-21]]["rzyeTril"] - 1.0) * 100.0, 2) if (len(rz_dates) > 20 and rzrq[rz_dates[-21]].get("rzyeTril")) else prev_macro.get("margin20dChgPct")

    def calc_pct(mp, n):
        if not mp or len(mp) <= n:
            return None
        ks = sorted(mp.keys())
        return round((mp[ks[-1]] / mp[ks[-1 - n]] - 1.0) * 100.0, 2)

    obs_date = engines.get("588710", {}).get("latest", {}).get("date") or today_str
    macro_obj = {
        "us10y": us10y_val, "us3m": us3m_val,
        "us5y": round(yf_last["fvx"], 3) if yf_last.get("fvx") else prev_macro.get("us5y"),
        "us30y": round(yf_last["tyx"], 3) if yf_last.get("tyx") else prev_macro.get("us30y"),
        "cn10y": cn10y_val, "usCnSpreadBp": round((cn10y_val - us10y_val) * 100.0, 1),
        "curve10y3mBp": round((us10y_val - us3m_val) * 100.0, 1),
        "vix": vix_val, "vix3m": vix3m_val, "vixTermRatio": round(vix_val / vix3m_val, 3) if vix3m_val else None,
        "oilPrice": round(yf_last["oil"], 2) if yf_last.get("oil") else prev_macro.get("oilPrice"),
        "ashareTurnoverTril": ashare_vol or prev_macro.get("ashareTurnoverTril"),
        "marginBalTril": rz_latest.get("rzyeTril") or prev_macro.get("marginBalTril"),
        "margin1dNetYi": rz_latest.get("rzjmeYi") if rz_latest.get("rzjmeYi") is not None else prev_macro.get("margin1dNetYi"),
        "margin20dChgPct": rz_20d,
        "soxx": {"price": round(yf_last["soxx"], 2) if yf_last.get("soxx") else None, "pct5d": calc_pct(yf_maps["soxx"], 5)},
        "mu": {"price": round(yf_last["mu"], 2) if yf_last.get("mu") else None, "pct5d": calc_pct(yf_maps["mu"], 5)},
        "nvda": {"price": round(yf_last["nvda"], 2) if yf_last.get("nvda") else None, "pct5d": calc_pct(yf_maps["nvda"], 5)},
        "tsla": {"price": round(yf_last["tsla"], 2) if yf_last.get("tsla") else None, "pct5d": calc_pct(yf_maps["tsla"], 5)},
    }
    fwd_obj = {
        "effr": fed_fwd.get("effr"), "targetBand": fed_fwd.get("targetBand"),
        "curve": curve, "delta6mBp": delta_6m_bp, "zqChg20dBp": zq_chg20, "regime": rate_regime,
    }
    nt_obj = {
        "compositeScore": round(nt_boost, 1), "tail512100": tail_512, "tail510300": tail_510,
        "sseShares": share_deltas, "imFutures": im_data,
        "policyAnchor": "稳市机制常态化，结合宽基ETF尾盘15分钟放量、上交所份额净申赎与IM贴水收敛度追踪承接强度",
    }

    daily_conclusions, classic_rules = build_daily_conclusions_and_rules(
        obs_date, etf_cards, engines, board_data, macro_obj, fwd_obj, nt_obj, constituent_summary
    )

    # Persist conclusion log (keep 60 trading days)
    clog_map = {x["date"]: x for x in history.get("conclusionLog", [])}
    codes_6 = [c for c in ["588710", "588080", "512100", "515880", "512800", "562500"] if c in engines and engines[c].get("latest")]
    leader_c = max(codes_6, key=lambda c: engines[c]["latest"]["trendScore"]) if codes_6 else None
    risk_c = max(codes_6, key=lambda c: engines[c]["latest"]["escapeScore"]) if codes_6 else None
    clog_map[obs_date] = {
        "date": obs_date,
        "marketSummary": daily_conclusions["marketSummary"],
        "ashareTurnoverTril": macro_obj["ashareTurnoverTril"],
        "breadthPct": board_data.get("breadthPct") if board_data else None,
        "leaderCode": leader_c,
        "topRiskCode": risk_c,
        "etfSnapshots": {
            c: {
                "price": etf_cards[c]["price"], "pct": etf_cards[c]["pct"],
                "trend": engines[c]["latest"]["trendScore"], "escape": engines[c]["latest"]["escapeScore"],
                "regime": engines[c]["latest"]["regimeLabel"], "tag": engines[c]["latest"]["earlyWarningTag"],
            } for c in codes_6
        },
    }
    conclusion_log = [clog_map[d] for d in sorted(clog_map.keys())[-60:]]

    # Macro context snapshot for exact browser-side V7.3 parity
    ref_bars = klines.get("588710") or klines.get("000001.SS") or []
    ref_d = ref_bars[-1]["date"] if ref_bars else obs_date
    ref_d5 = ref_bars[max(0, len(ref_bars) - 6)]["date"] if ref_bars else ref_d
    ref_d10 = ref_bars[max(0, len(ref_bars) - 11)]["date"] if ref_bars else ref_d
    ref_d20 = ref_bars[max(0, len(ref_bars) - 21)]["date"] if ref_bars else ref_d
    vix_l_ctx = lookup_by_date(ctx["vix"], ref_d, vix_val)
    sox_now_ctx = lookup_by_date(ctx["sox"], ref_d, 1000.0)
    sox_p5_ctx = lookup_by_date(ctx["sox"], ref_d5, sox_now_ctx)
    zq_now_ctx = 100.0 - lookup_by_date(ctx["zqf"], ref_d, 95.6)
    zq_p20_ctx = 100.0 - lookup_by_date(ctx["zqf"], ref_d20, zq_now_ctx)
    rz_now_ctx = lookup_by_date(ctx["rzrq"], ref_d)
    rz_p20_ctx = lookup_by_date(ctx["rzrq"], ref_d20)
    live_macro_ctx = {
        "us10y": round(lookup_by_date(ctx["tnx"], ref_d, us10y_val), 4),
        "us10yMa60": round(lookup_by_date(ctx["tnx_ma60"], ref_d, us10y_val), 4),
        "vix": round(vix_l_ctx, 3),
        "vix3m": round(lookup_by_date(ctx["vix3m"], ref_d, vix_l_ctx * 1.08), 3),
        "vixPrev10": round(lookup_by_date(ctx["vix"], ref_d10, vix_l_ctx), 3),
        "vixPrev5": round(lookup_by_date(ctx["vix"], ref_d5, vix_l_ctx), 3),
        "zqChg20Bp": round((zq_now_ctx - zq_p20_ctx) * 100.0, 2),
        "oil": round(lookup_by_date(ctx["oil"], ref_d, 75.0), 2),
        "soxRet5": round((sox_now_ctx / sox_p5_ctx - 1.0) * 100.0, 2) if sox_p5_ctx else 0.0,
        "rzChg20": round(((rz_now_ctx["rzyeTril"] / rz_p20_ctx["rzyeTril"]) - 1.0) * 100.0, 2) if (rz_now_ctx and rz_p20_ctx and rz_p20_ctx.get("rzyeTril")) else 0.0,
        "ntBoost": round(nt_boost, 2),
    }

    portfolio_backtest = compute_portfolio_rotation_backtest(engines, etf_cards)

    payload = {
        "schemaVersion": "dual-monitor-v8.1",
        "updatedAt": now_bjt.strftime("%Y-%m-%d %H:%M:%S+08:00"),
        "obsDate": obs_date,
        "sourceLabel": f"全自动实盘同步 ({now_bjt.strftime('%Y-%m-%d %H:%M')} BJT)",
        "primaryEtf": "588710",
        "fieldStatus": field_status,
        "etfs": etf_cards,
        "stocks": stocks_out,
        "constituentSummary": constituent_summary,
        "boardRanking": board_data,
        "macro": macro_obj,
        "forwardRates": fwd_obj,
        "nationalTeam": nt_obj,
        "engines": engines,
        "warningAudit": warning_audit,
        "portfolioBacktest": portfolio_backtest,
        "examples": examples_all,
        "dailyConclusions": daily_conclusions,
        "classicConclusions": classic_rules,
        "conclusionLog": list(reversed(conclusion_log)),
        "liveOhlcv": live_ohlcv,
        "liveSeeds": live_seeds,
        "liveMacroCtx": live_macro_ctx,
    }

    DASHBOARD_PATH.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

    daily_hist[obs_date] = {
        "date": obs_date,
        "prices": {k: etf_cards[k]["price"] for k in etf_cards},
        "us10y": us10y_val, "vix": vix_val,
        "imAnnDiscount": im_data["anchorAnnDiscount"] if im_data else None,
        "sseShares": {k: v["sharesYi"] for k, v in sse_shares.items()},
    }
    HISTORY_PATH.write_text(
        json.dumps({"updatedAt": payload["updatedAt"], "daily": [daily_hist[d] for d in sorted(daily_hist.keys())][-360:], "conclusionLog": conclusion_log}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )

    sz_kb = round(DASHBOARD_PATH.stat().st_size / 1024.0, 1)
    print(f"[OK] Generated {DASHBOARD_PATH} ({sz_kb} KB) @ {payload['updatedAt']} (obsDate={obs_date})")
    for k, v in field_status.items():
        print(f"  - {k}: {v}")
    for c in ["588710", "588080", "512100", "515880", "512800", "562500", "000001.SS"]:
        l = engines.get(c, {}).get("latest")
        au = warning_audit.get(c, {})
        if not l:
            print(f"  => {c:9s} | 数据缺失")
            continue
        print(
            f"  => {c:9s} | 价={l['close']} ({l['pct']:+.2f}%) | 趋势={l['trendScore']}({l['deltaTrend']:+d}) | 风险={l['escapeScore']}({l['deltaEscape']:+d}) "
            f"| ExecW={int(round(l['execWeight']*100))}% (Trig={l['triggerPrice']}, {l['triggerBufferPct']:+.2f}%) "
            f"| {l['regimeLabel']} | ALL {au.get('v7ReturnPct')}% vs BH {au.get('bhReturnPct')}% (Sh={au.get('sharpe')}, OOS20={au.get('oos20ExcessPct'):+.1f}pp)"
        )
    if portfolio_backtest:
        ps = portfolio_backtest["strategies"]
        print(
            f"  [6-ETF Portfolio {portfolio_backtest['startDate']}~{portfolio_backtest['endDate']}, {portfolio_backtest['days']}d] "
            f"EqBH={ps['equalBh']['ret']}% (DD {ps['equalBh']['maxDd']}%) | "
            f"V8->Cash={ps['rotCash']['ret']}% (DD {ps['rotCash']['maxDd']}%) | "
            f"V8->BankShield={ps['rotBankShield']['ret']}% (DD {ps['rotBankShield']['maxDd']}%)"
        )


if __name__ == "__main__":
    main()
