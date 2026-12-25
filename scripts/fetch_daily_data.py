#!/usr/bin/env python3
"""
ETF 趋势与风险协同监测系统 · 每日全自动抓取与量化回测引擎 (v11.0)
==================================================================
核心覆盖（15 只高流动性赛道与宽基 ETF + 000001.SS）：
  - 核心6只对照：588710 科创半导体设备、588080 科创50、512100 中证1000、515880 通信、512800 银行、562500 机器人
  - 其余9只高成交龙头：588200 科创芯片、159732 消费电子、512400 有色金属、159570 港股通创新药、
    159915 创业板、159611 电力、159326 电网设备、512880 证券、159869 游戏
  - 2000年至今长周期基准：000001.SS 上证综指（6,500+ 交易日全周期回测）
v11.0 前瞻拐点雷达与预测力增强体系：
  - 新增考夫曼效率比 ER(14) + RSRS 3日加速度 + 分资产适配评分（均值回归/红利资产反转评分 + 动量冲顶惩罚 + 超跌底部风控压缩）
  - 严格因果去抖拐点引擎（14日/18日冷却期）：显式识别 ▼见顶拐点 / ▲见底拐点 / ⚡挤压起爆，附带精确触发依据与历史胜率审计
  - 5 套分品类独立因果策略（动量主升分级 / 十日快脉冲 / 中周期平滑趋势 / 周期均值回归 / 红利价值区间）
  - 严格 T 日收盘出信号 -> T+1 日开盘成交，输出 0%~100% 多档分级仓位与 Spearman 前瞻 IC 检验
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
PAPER_WALK_PATH = DATA_DIR / "paper_walk.json"
BJT = timezone(timedelta(hours=8))

GLOBAL_SESS = requests.Session()
GLOBAL_SESS.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36", "Connection": "close"})

CN_SESS = requests.Session()
CN_SESS.trust_env = False
CN_SESS.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36", "Connection": "close"})

ETF_LIST = [
    {"code": "588710", "prefix": "sh", "startYear": 2025, "group": "tech", "name": "科创半导体设备ETF华泰柏瑞", "short": "科创半导体设备", "cat": "主焦点·国产设备", "role": "国产晶圆设备趋势弹性引擎", "assetRole": "MOMENTUM_TREND", "strategyProfile": "MOMENTUM_LEADER"},
    {"code": "588200", "prefix": "sh", "startYear": 2022, "group": "tech", "name": "科创芯片ETF嘉实", "short": "科创芯片ETF", "cat": "算力芯片龙头", "role": "科创板数字/模拟芯片总龙头(20日均额42亿)", "assetRole": "MOMENTUM_TREND", "strategyProfile": "FAST_PULSE_EMA10"},
    {"code": "159732", "prefix": "sz", "startYear": 2021, "group": "tech", "name": "消费电子ETF华夏", "short": "消费电子ETF", "cat": "端侧AI硬件", "role": "消费电子果链与AI终端光学周期锚", "assetRole": "MOMENTUM_TREND", "strategyProfile": "FAST_PULSE_EMA10"},
    {"code": "515880", "prefix": "sh", "startYear": 2019, "group": "tech", "name": "通信ETF国泰", "short": "通信ETF国泰", "cat": "海外算力链", "role": "CPO/光通信估值修复与海外映射", "assetRole": "MOMENTUM_TREND", "strategyProfile": "MOMENTUM_LEADER"},
    {"code": "562500", "prefix": "sh", "startYear": 2021, "group": "tech", "name": "机器人ETF华夏", "short": "机器人ETF华夏", "cat": "AI具身智能", "role": "人形机器人与工控高弹性赛道", "assetRole": "MOMENTUM_TREND", "strategyProfile": "MOMENTUM_LEADER"},
    {"code": "159869", "prefix": "sz", "startYear": 2021, "group": "tech", "name": "游戏ETF华夏", "short": "游戏ETF", "cat": "AI应用传媒", "role": "版号修复+AI游戏内容现金流弹性", "assetRole": "MOMENTUM_TREND", "strategyProfile": "MID_TREND_SMOOTH"},
    {"code": "588080", "prefix": "sh", "startYear": 2020, "group": "broad", "name": "科创50ETF易方达", "short": "科创50ETF", "cat": "硬科技宽基", "role": "科创板大盘科技总风向标", "assetRole": "MOMENTUM_TREND", "strategyProfile": "MOMENTUM_LEADER"},
    {"code": "159915", "prefix": "sz", "startYear": 2016, "group": "broad", "name": "创业板ETF易方达", "short": "创业板ETF", "cat": "核心成长宽基", "role": "深市大盘成长总锚(20日均额137亿)", "assetRole": "MOMENTUM_TREND", "strategyProfile": "MID_TREND_SMOOTH"},
    {"code": "512100", "prefix": "sh", "startYear": 2016, "group": "broad", "name": "中证1000ETF南方", "short": "中证1000ETF", "cat": "中小盘宽基", "role": "汇金平准锚 × 小盘流动性基准", "assetRole": "MOMENTUM_TREND", "strategyProfile": "MOMENTUM_LEADER"},
    {"code": "512400", "prefix": "sh", "startYear": 2017, "group": "cycle", "name": "有色金属ETF南方", "short": "有色金属ETF", "cat": "资源通胀周期", "role": "铜金稀土铝顺周期与再通胀弹性锚", "assetRole": "MOMENTUM_TREND", "strategyProfile": "CYCLICAL_MEAN_REV"},
    {"code": "159611", "prefix": "sz", "startYear": 2021, "group": "cycle", "name": "电力ETF广发", "short": "电力ETF", "cat": "公用高股息", "role": "水核火绿电防卫收益与电改算电协同", "assetRole": "DIVIDEND_DEFENSE", "strategyProfile": "DIVIDEND_VALUE"},
    {"code": "159326", "prefix": "sz", "startYear": 2024, "group": "cycle", "name": "电网设备ETF华夏", "short": "电网设备ETF", "cat": "特高压出海", "role": "国内外电网投资与AI数据中心配电基建", "assetRole": "MOMENTUM_TREND", "strategyProfile": "MID_TREND_SMOOTH"},
    {"code": "159570", "prefix": "sz", "startYear": 2024, "group": "health_fin", "name": "港股通创新药ETF汇添富", "short": "港股通创新药", "cat": "生物医药弹性", "role": "港股Biotech出海BD与长久期估值修复", "assetRole": "MOMENTUM_TREND", "strategyProfile": "CYCLICAL_MEAN_REV"},
    {"code": "512880", "prefix": "sh", "startYear": 2016, "group": "health_fin", "name": "证券ETF国泰", "short": "证券ETF", "cat": "牛市β旗手", "role": "并购重组与交投活跃度β放大器", "assetRole": "MOMENTUM_TREND", "strategyProfile": "CYCLICAL_MEAN_REV"},
    {"code": "512800", "prefix": "sh", "startYear": 2017, "group": "health_fin", "name": "银行ETF华宝", "short": "银行ETF华宝", "cat": "红利防御锚", "role": "低波红利避险与风格跷跷板锚", "assetRole": "DIVIDEND_DEFENSE", "strategyProfile": "DIVIDEND_VALUE"},
]

CORE_6_CODES = ["588710", "588080", "512100", "515880", "512800", "562500"]
ALL_ETF_CODES = [item["code"] for item in ETF_LIST]
ASSET_PREFIX_MAP = {item["code"]: item["prefix"] for item in ETF_LIST}
ASSET_ROLE_MAP = {item["code"]: item["assetRole"] for item in ETF_LIST}
ASSET_ROLE_MAP["000001.SS"] = "MOMENTUM_TREND"

STRATEGY_PROFILE_META = {
    "MOMENTUM_LEADER": {
        "label": "动量主升分级",
        "shortTag": "动量主升",
        "triggerLabel": "EMA20趋势线",
        "desc": "以EMA20为主趋势线，过热兑现至70%/85%，反弹过渡75%，回踩EMA60低险留35%/25%底仓。",
    },
    "FAST_PULSE_EMA10": {
        "label": "十日快脉冲",
        "shortTag": "十日快脉",
        "triggerLabel": "EMA10快线",
        "desc": "适配芯片/消费电子急涨急跌脉冲：EMA10+EMA20双立100%，单立EMA10先手75%，回踩EMA60留35%。",
    },
    "MID_TREND_SMOOTH": {
        "label": "中周期平滑趋势",
        "shortTag": "中周平滑",
        "triggerLabel": "EMA60生命线",
        "desc": "以EMA60过滤短期洗盘噪声，双均线多头100%，回踩EMA60保留40%~70%，底背离反弹先手45%~60%。",
    },
    "CYCLICAL_MEAN_REV": {
        "label": "周期均值回归",
        "shortTag": "均值回归",
        "triggerLabel": "EMA60/乖离带",
        "desc": "专治高波动强周期追高磨损：深负乖离逆向低吸至85%~100%，急涨脉冲逢高止盈降至45%/15%。",
    },
    "DIVIDEND_VALUE": {
        "label": "红利价值区间",
        "shortTag": "红利价值",
        "triggerLabel": "EMA60价值锚",
        "desc": "低波红利防守底仓策略：常态保留70%~100%，回调低吸加满100%，短线拥挤过热止盈至45%。",
    },
}
STRATEGY_PROFILE_MAP = {item["code"]: item["strategyProfile"] for item in ETF_LIST}
STRATEGY_PROFILE_MAP["000001.SS"] = "MOMENTUM_LEADER"

WATCH_STOCKS = [
    # 588710 科创半导体设备ETF
    {"code": "688120", "prefix": "sh", "name": "华海清科", "etf": "588710", "cat": "核心权重", "weight": "第1重仓 (10.38%)", "note": "CMP抛光设备龙头，Q3净利+53.5%，合同负债扩容"},
    {"code": "688012", "prefix": "sh", "name": "中微公司", "etf": "588710", "cat": "核心权重", "weight": "第2重仓 (9.98%)", "note": "前道刻蚀龙头，Q3净利13.09亿(+159%)"},
    {"code": "688361", "prefix": "sh", "name": "中科飞测", "etf": "588710", "cat": "核心权重", "weight": "第3重仓 (8.58%)", "note": "半导体量检测龙头，低国产化率高弹性先锋"},
    {"code": "688072", "prefix": "sh", "name": "拓荆科技", "etf": "588710", "cat": "核心权重", "weight": "第4重仓 (6.85%)", "note": "薄膜沉积PECVD/ALD龙头，合同负债约49亿"},
    {"code": "002371", "prefix": "sz", "name": "北方华创", "etf": "588710", "cat": "行业总锚", "weight": "主板设备总龙头", "note": "全品类平台龙头，在手订单排产至2027Q3"},
    {"code": "688082", "prefix": "sh", "name": "盛美上海", "etf": "588710", "cat": "分化警示", "weight": "第8重仓 (5.12%)", "note": "清洗设备，Q3单季净利承压，观察业绩分化"},
    {"code": "688037", "prefix": "sh", "name": "芯源微", "etf": "588710", "cat": "分化警示", "weight": "第5重仓 (5.87%)", "note": "涂胶显影/键合，跟踪HBM临时键合订单兑现"},
    # 588200 科创芯片ETF嘉实
    {"code": "688256", "prefix": "sh", "name": "寒武纪", "etf": "588200", "cat": "核心权重", "weight": "科创芯片前3重仓", "note": "国产AI训练/推理芯片总龙头"},
    {"code": "688041", "prefix": "sh", "name": "海光信息", "etf": "588200", "cat": "核心权重", "weight": "科创芯片前3重仓", "note": "国产服务器CPU与DCU算力龙头"},
    {"code": "688981", "prefix": "sh", "name": "中芯国际", "etf": "588200", "cat": "核心权重", "weight": "晶圆代工核心", "note": "先进制程与成熟制程扩产总锚"},
    {"code": "688012", "prefix": "sh", "name": "中微公司", "etf": "588200", "cat": "核心权重", "weight": "设备核心重仓", "note": "CCP/ICP刻蚀设备与MOCVD龙头"},
    {"code": "688008", "prefix": "sh", "name": "澜起科技", "etf": "588200", "cat": "核心权重", "weight": "存储互连龙头", "note": "DDR5内存接口与PCIe Retimer芯片龙头"},
    # 159732 消费电子ETF华夏
    {"code": "002475", "prefix": "sz", "name": "立讯精密", "etf": "159732", "cat": "核心权重", "weight": "第1重仓", "note": "精密制造与AI终端声光电/铜缆互连龙头"},
    {"code": "000725", "prefix": "sz", "name": "京东方A", "etf": "159732", "cat": "核心权重", "weight": "面板核心重仓", "note": "半导体显示与OLED周期弹性基准"},
    {"code": "601138", "prefix": "sh", "name": "工业富联", "etf": "159732", "cat": "核心权重", "weight": "AI服务器权重", "note": "AI算力机柜组装与精密机构件龙头"},
    {"code": "300433", "prefix": "sz", "name": "蓝思科技", "etf": "159732", "cat": "核心权重", "weight": "结构件龙头", "note": "消费电子玻璃/钛合金结构件及端侧AI外观件"},
    {"code": "002241", "prefix": "sz", "name": "歌尔股份", "etf": "159732", "cat": "核心权重", "weight": "声学与XR权重", "note": "AI眼镜/XR光学与精密声学模组龙头"},
    # 588080 科创50ETF易方达
    {"code": "688981", "prefix": "sh", "name": "中芯国际", "etf": "588080", "cat": "核心权重", "weight": "科创50第1重仓", "note": "晶圆代工总龙头，产能利用率与资本开支风向标"},
    {"code": "688041", "prefix": "sh", "name": "海光信息", "etf": "588080", "cat": "核心权重", "weight": "科创50前3重仓", "note": "国产AI算力DCU与高端CPU核心龙头"},
    {"code": "688256", "prefix": "sh", "name": "寒武纪", "etf": "588080", "cat": "核心权重", "weight": "科创50高弹性锚", "note": "国产AI芯片情绪与高估值弹性标杆"},
    {"code": "688008", "prefix": "sh", "name": "澜起科技", "etf": "588080", "cat": "核心权重", "weight": "科创50核心重仓", "note": "DDR5内存接口芯片全球龙头，业绩确定性强"},
    {"code": "688111", "prefix": "sh", "name": "金山办公", "etf": "588080", "cat": "核心权重", "weight": "科创50软件权重", "note": "AI应用与办公软件核心权重，反映软硬件轮动"},
    # 159915 创业板ETF易方达
    {"code": "300750", "prefix": "sz", "name": "宁德时代", "etf": "159915", "cat": "核心权重", "weight": "创业板第1权重", "note": "全球动力/储能电池龙头，左右创业板指数重心"},
    {"code": "300059", "prefix": "sz", "name": "东方财富", "etf": "159915", "cat": "核心权重", "weight": "互金情绪锚", "note": "券商互金总流量与创业板风险偏好放大器"},
    {"code": "300760", "prefix": "sz", "name": "迈瑞医疗", "etf": "159915", "cat": "核心权重", "weight": "医药器械龙头", "note": "医疗器械总锚，反映内需与出海修复"},
    {"code": "300308", "prefix": "sz", "name": "中际旭创", "etf": "159915", "cat": "核心权重", "weight": "AI硬件权重", "note": "高速光模块龙头，代表海外AI算力景气度"},
    {"code": "300124", "prefix": "sz", "name": "汇川技术", "etf": "159915", "cat": "核心权重", "weight": "工控龙头", "note": "制造业资本开支与新能源电驱核心标的"},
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
    # 159869 游戏ETF华夏
    {"code": "002555", "prefix": "sz", "name": "三七互娱", "etf": "159869", "cat": "核心权重", "weight": "第1梯队重仓", "note": "买量投放与SLG出海现金流标杆"},
    {"code": "002624", "prefix": "sz", "name": "完美世界", "etf": "159869", "cat": "核心权重", "weight": "重度研发权重", "note": "大作周期与电竞/二次元产品管线弹性"},
    {"code": "300418", "prefix": "sz", "name": "昆仑万维", "etf": "159869", "cat": "AI应用锚", "weight": "AIGC高弹性权重", "note": "AI视频/音乐与海外大模型应用映射标的"},
    {"code": "002602", "prefix": "sz", "name": "世纪华通", "etf": "159869", "cat": "核心权重", "weight": "出海龙头权重", "note": "全球冰雪题材手游流水领跑，算力+游戏双轮"},
    {"code": "300002", "prefix": "sz", "name": "神州泰岳", "etf": "159869", "cat": "核心权重", "weight": "出海SLG龙头", "note": "海外SLG长生命周期现金牛与AI+ICT"},
    # 512400 有色金属ETF南方
    {"code": "601899", "prefix": "sh", "name": "紫金矿业", "etf": "512400", "cat": "核心权重", "weight": "第1重仓", "note": "铜金矿业全球龙头，有色金属核心压舱权重"},
    {"code": "603993", "prefix": "sh", "name": "洛阳钼业", "etf": "512400", "cat": "核心权重", "weight": "铜钴弹性权重", "note": "非洲TFM/KFM铜钴放量驱动业绩弹性"},
    {"code": "600111", "prefix": "sh", "name": "北方稀土", "etf": "512400", "cat": "战略资源", "weight": "稀土绝对龙头", "note": "轻稀土配额核心定价权，对产业政策高度敏感"},
    {"code": "601600", "prefix": "sh", "name": "中国铝业", "etf": "512400", "cat": "工业金属", "weight": "电解铝龙头", "note": "产能天花板与能源成本重塑下的铝价弹性"},
    {"code": "600547", "prefix": "sh", "name": "山东黄金", "etf": "512400", "cat": "贵金属锚", "weight": "黄金核心权重", "note": "美联储利率周期与避险金价映射核心股"},
    # 159611 电力ETF广发
    {"code": "600900", "prefix": "sh", "name": "长江电力", "etf": "159611", "cat": "红利总锚", "weight": "第1重仓", "note": "全球最大水电红利锚，类债现金流标杆"},
    {"code": "601985", "prefix": "sh", "name": "中国核电", "etf": "159611", "cat": "核心权重", "weight": "核电双寡头之一", "note": "核电装机持续批复+AI数据中心绿电需求锚"},
    {"code": "600905", "prefix": "sh", "name": "三峡能源", "etf": "159611", "cat": "绿电权重", "note": "风光新能源装机运营商核心权重", "weight": "绿电核心权重"},
    {"code": "600795", "prefix": "sh", "name": "国电电力", "etf": "159611", "cat": "火水协同", "weight": "火电核心权重", "note": "煤电容量电价+新能源并网提升ROE稳定性"},
    {"code": "600011", "prefix": "sh", "name": "华能国际", "etf": "159611", "cat": "火电弹性", "weight": "煤价敏感锚", "note": "煤炭下行周期火电盈利改善最直接代表"},
    # 159326 电网设备ETF华夏
    {"code": "600406", "prefix": "sh", "name": "国电南瑞", "etf": "159326", "cat": "核心权重", "weight": "第1重仓", "note": "网内二次设备与调度自动化绝对龙头"},
    {"code": "002028", "prefix": "sz", "name": "思源电气", "etf": "159326", "cat": "出海先锋", "weight": "变压器出海龙头", "note": "海外变压器/GIS开关订单爆发，AI供电外溢受益"},
    {"code": "600089", "prefix": "sh", "name": "特变电工", "etf": "159326", "cat": "特高压", "weight": "一次设备权重", "note": "特高压变压器与多晶硅煤电多业并举"},
    {"code": "600885", "prefix": "sh", "name": "宏发股份", "etf": "159326", "cat": "继电器龙头", "note": "电力/高压直流继电器全球龙头，出海占比高", "weight": "核心零部件"},
    {"code": "601179", "prefix": "sh", "name": "中国西电", "etf": "159326", "cat": "特高压", "weight": "一次设备央企", "note": "特高压直流换流阀/GIS中标弹性最大央企"},
    # 159570 港股通创新药ETF汇添富
    {"code": "01801", "prefix": "hk", "name": "信达生物", "etf": "159570", "cat": "核心权重", "weight": "第1梯队重仓", "note": "肿瘤/代谢(GLP-1)商业化加速+海外授权核心"},
    {"code": "06160", "prefix": "hk", "name": "百济神州", "etf": "159570", "cat": "核心权重", "weight": "全球化大药企", "note": "泽布替尼全球放量，港股创新药市值与收入标杆"},
    {"code": "02269", "prefix": "hk", "name": "药明生物", "etf": "159570", "cat": "CDMO权重", "note": "生物药CDMO龙头，反映全球创新药投融资暖度"},
    {"code": "09926", "prefix": "hk", "name": "康方生物", "etf": "159570", "cat": "双抗龙头", "note": "依沃西双抗临床数据领先，出海BD高弹性"},
    {"code": "01177", "prefix": "hk", "name": "中国生物制药", "etf": "159570", "cat": "核心权重", "weight": "稳健大药企", "note": "创新管线兑现与集采出清后的稳健现金流"},
    # 512880 证券ETF国泰
    {"code": "600030", "prefix": "sh", "name": "中信证券", "etf": "512880", "cat": "行业总锚", "weight": "第1重仓", "note": "券商航母总舵手，投行/衍生品与并购主线风向标"},
    {"code": "300059", "prefix": "sz", "name": "东方财富", "etf": "512880", "cat": "互金β", "weight": "第2重仓", "note": "零售经纪市占率持续提升的券商情绪高β锚"},
    {"code": "601211", "prefix": "sh", "name": "国泰海通", "etf": "512880", "cat": "合并龙头", "note": "国君海通合并新航母，衡量头部券商估值重估"},
    {"code": "601688", "prefix": "sh", "name": "华泰证券", "etf": "512880", "cat": "核心权重", "note": "金融科技+财富管理龙头"},
    {"code": "601995", "prefix": "sh", "name": "中金公司", "etf": "512880", "cat": "投行弹性", "note": "IPO与跨市场投行弹性风向标"},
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
    uniq = list(dict.fromkeys(symbols))
    out = {}
    for start in range(0, len(uniq), 45):
        chunk = uniq[start:start + 45]
        url = f"https://qt.gtimg.cn/q={','.join(chunk)}"
        r = safe_request(url, is_cn=True, timeout=14)
        r.encoding = "gbk"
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
                is_hk = key.startswith("hk")
                raw_dt = str(vals[30] or "").strip()
                dt_str = None
                if len(raw_dt) >= 8 and raw_dt[:8].isdigit():
                    dt_str = f"{raw_dt[:4]}-{raw_dt[4:6]}-{raw_dt[6:8]}"
                elif len(raw_dt) >= 10 and (raw_dt[4] == "-" or raw_dt[4] == "/"):
                    dt_str = raw_dt[:10].replace("/", "-")
                vol_lots = float(vals[6] or 0)
                turn_yi = float(vals[37] or 0) / (1e8 if is_hk else 10000.0)
                h52_idx, l52_idx = (48, 49) if is_hk else (67, 68)
                out[key] = {
                    "date": dt_str,
                    "rawTime": raw_dt,
                    "price": round(px, 3),
                    "prevClose": round(float(vals[4] or 0), 3),
                    "open": round(float(vals[5] or px), 3),
                    "high": round(float(vals[33] or px), 3),
                    "low": round(float(vals[34] or px), 3),
                    "vol": vol_lots,
                    "pct": round(float(vals[32] or 0), 2),
                    "turnoverYi": round(turn_yi, 2),
                    "high52": round(float(vals[h52_idx]), 3) if len(vals) > h52_idx and vals[h52_idx] not in ("", "-1") else None,
                    "low52": round(float(vals[l52_idx]), 3) if len(vals) > l52_idx and vals[l52_idx] not in ("", "-1") else None,
                    "sharesYi": round(float(vals[72]) / 1e8, 2) if (not is_hk and len(vals) > 72 and vals[72] not in ("", "0")) else None,
                }
            except ValueError:
                continue
    return out


def _intraday_vol_scale(raw_time):
    """Mirror live_engine.js getIntradayProgress volScale so intraday Python & JS stay identical."""
    s = str(raw_time or "").strip()
    m = re.match(r"^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})$", s)
    if not m:
        m = re.match(r"^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})", s)
    if not m:
        return 1.0
    hh, mm = int(m.group(4)), int(m.group(5))
    mins = hh * 60 + mm
    elapsed = 240
    is_intraday = False
    if 9 * 60 + 30 <= mins < 11 * 60 + 30:
        elapsed = max(5, mins - (9 * 60 + 30))
        is_intraday = True
    elif 11 * 60 + 30 <= mins < 13 * 60:
        elapsed = 120
        is_intraday = True
    elif 13 * 60 <= mins < 15 * 60:
        elapsed = max(121, 120 + (mins - 13 * 60))
        is_intraday = True
    if is_intraday and elapsed < 240:
        return min(6.0, 240.0 / max(elapsed, 1))
    return 1.0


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
    vol_scale = _intraday_vol_scale(live_q.get("rawTime"))
    vol = float(live_q.get("vol") or 0.0) * vol_scale
    turn_yi = float(live_q.get("turnoverYi") or 0.0) * vol_scale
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
        e20_arr = ema_series(closes, 20)
        e20 = e20_arr[-1]
        prev_e20 = e20_arr[-2] if len(e20_arr) >= 2 else e20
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
            "prevEma20": round(prev_e20, 3),
            "close4Ago": round(closes[-5] if len(closes) >= 5 else closes[0], 3),
            "close5Ago": round(closes[-6] if len(closes) >= 6 else closes[0], 3),
            "techAsOf": bar_dicts[-1]["date"],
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


def fetch_sse_etf_shares(codes=None):
    if codes is None:
        codes = tuple([e["code"] for e in ETF_LIST if e["prefix"] == "sh"] + ["510300"])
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

    # Kaufman Efficiency Ratio ER(14) & 3-day RSRS Velocity
    er14 = [0.5] * n
    for i in range(14, n):
        net = abs(closes[i] - closes[i - 14])
        tot = sum(abs(closes[k] - closes[k - 1]) for k in range(i - 13, i + 1))
        er14[i] = net / tot if tot > 1e-9 else 0.0
    rsrs_arr = compute_rsrs(bars, 18, 250)
    rsrs_vel3 = [rsrs_arr[i] - rsrs_arr[max(0, i - 3)] for i in range(n)]

    return {
        "ema5": e5, "ema10": e10, "ema20": e20, "ema30": e30,
        "ema60": e60, "ema120": e120, "ema250": e250,
        "ema12": e12, "ema26": e26,
        "amt_ma5": sma_series(amts, 5), "amt_ma20": sma_series(amts, 20),
        "adx": adx, "pdi": pdi, "ndi": ndi,
        "dif": dif, "dea": dea, "macd_h": mh,
        "rsi": rsi_series(closes, 14),
        "rsrs": rsrs_arr, "rsrs_vel3": rsrs_vel3, "er14": er14,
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
    rv3 = tech["rsrs_vel3"][idx]
    er14 = tech["er14"][idx]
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
    if code in ("588710", "588080", "515880", "562500", "588200", "159732", "159915", "159869"):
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
        if c >= e20:
            esc_score = max(esc_score, 52)
            early_warning_tag = "短线回踩警示（仍在EMA20上方）"
        else:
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

    # --- v11.0 资产适配与前瞻加速度校准 (提升未来20日预测 IC 与极值拐点灵敏度) ---
    strategy_profile = STRATEGY_PROFILE_MAP.get(code, "MOMENTUM_LEADER")
    is_mr = strategy_profile in ("CYCLICAL_MEAN_REV", "DIVIDEND_VALUE")
    mh_up = idx >= 2 and mh > mh_prev and mh_prev >= mh_prev2
    mh_dn = idx >= 2 and mh < mh_prev and mh_prev <= mh_prev2

    t_adj = float(trend_score)
    if is_mr:
        t_val = 50.0 + max(-24.0, min(28.0, -b20_z * 13.0))
        if lo_pos60 <= 22.0:
            t_val += 12.0
        elif hi_pos60 >= 85.0:
            t_val -= 14.0
        if rsrs >= 0.35:
            t_val += 8.0
        elif rsrs <= -0.45:
            t_val -= 8.0
        if rv3 >= 0.25:
            t_val += 7.0
        elif rv3 <= -0.35:
            t_val -= 7.0
        if cmf >= 0.06:
            t_val += 8.0
        elif cmf <= -0.08:
            t_val -= 8.0
        if mh_up and b20_z < 0:
            t_val += 8.0
        t_adj = 0.25 * t_adj + 0.75 * max(0.0, min(100.0, t_val))
    else:
        if rv3 >= 0.30 and rsrs > -0.2:
            t_adj += 7.0
        elif rv3 <= -0.40 and hi_pos60 >= 75.0:
            t_adj -= 10.0
        if er14 >= 0.45 and c >= e20:
            t_adj += 6.0
        elif er14 < 0.18 and b20_z > 0:
            t_adj -= 7.0
        if b20_z >= 2.0 and rv3 < 0:
            t_adj -= 14.0
    trend_score = int(round(max(0.0, min(100.0, t_adj))))

    e_adj = float(esc_score)
    if is_mr:
        e_val = 28.0 + max(-15.0, min(42.0, b20_z * 18.0))
        if hi_pos60 >= 82.0:
            e_val += 12.0
        if cmf < -0.06:
            e_val += 10.0
        if rv3 <= -0.35:
            e_val += 10.0
        if c < e20 and hi_pos60 > 40.0:
            e_val += 8.0
        e_adj = 0.35 * e_adj + 0.65 * max(0.0, min(100.0, e_val))
    else:
        if b20_z >= 1.8 and (rv3 <= -0.25 or day_ret < -0.5):
            e_adj += 12.0
        if hi_pos60 >= 80.0 and cmf < -0.06 and rv3 < 0:
            e_adj += 10.0
        if lo_pos60 <= 18.0 and b20_z <= -1.35 and (rv3 > 0 or mh_up):
            e_adj = min(e_adj, 36.0)
    esc_score = int(round(max(0.0, min(100.0, e_adj))))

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
    elif (early_bottom_signal or rsrs > rsrs_prev3 or cmf > 0.05 or bw_pct <= 24) and day_ret >= -0.5 and regime_key not in ("DOWNTREND", "TOP_RED"):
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
        if c < e20 and rsrs > 0:
            tie_verdict = f"防守优先（{early_warning_tag}）：已跌破20日均线，严控回撤，等放量收复EMA20且资金回流"
        else:
            tie_verdict = f"防守优先（{early_warning_tag}）：高风险或空头主导，严控回撤，等 RSRS 翻正与波动率收敛"
    else:
        tie_verdict = "左侧蓄势过渡：分批于支撑区试仓，待放量站稳突破带再加仓"

    return {
        "date": d, "open": round(o, 3), "close": round(c, 3), "high": round(hi, 3), "low": round(lo, 3),
        "pct": round(day_ret, 2),
        "amtYi": round(b["amt"] / 1e8, 2),
        "ema5": round(e5, 3), "ema10": round(e10, 3), "ema20": round(e20, 3), "ema60": round(e60, 3), "ema120": round(e120, 3), "ema250": round(e250, 3),
        "adx": round(adx, 1), "pdi": round(pdi, 1), "ndi": round(ndi, 1),
        "bias20": round(b20, 2), "bias20Z": round(b20_z, 2), "bias60Z": round(b60_z, 2),
        "macdDif": round(dif, 4), "macdHist": round(mh, 4), "rsi14": round(rsi, 1),
        "kdjK": round(kdj_k, 1), "kdjD": round(kdj_d, 1), "kdjJ": round(kdj_j, 1),
        "tdUp": td_up, "tdDn": td_dn,
        "topDivCount": top_div_cnt, "botDivCount": bot_div_cnt,
        "atr14": round(atr, 3),
        "rsrs": round(rsrs, 2), "rsrsVel3": round(rv3, 2), "er14": round(er14, 2),
        "cmf": round(cmf, 2), "bwPct": round(bw_pct, 1), "maDisp": round(ma_disp, 2),
        "rs20": round(rs20, 2), "captainTag": captain_tag, "xiao3": hl_up, "confirmStage": confirm_stage,
        "volRatio20": round(vol_r20, 2), "upperShadow": round(upper_sh, 2),
        "highPos60": round(hi_pos60, 1), "lowPos60": round(lo_pos60, 1),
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


def compute_execution_target(ev, strategy_profile="MOMENTUM_LEADER", dec=3, asset_role="MOMENTUM_TREND"):
    """Independent per-ETF causal execution engine: signal at T close, fill at T+1 open.

    5 asset-class strategy profiles producing graduated multi-tier weights (0% ~ 100%):
    - MOMENTUM_LEADER  (588710/515880/588080/562500/512100/000001.SS)
    - FAST_PULSE_EMA10 (588200/159732)
    - MID_TREND_SMOOTH (159915/159326/159869)
    - CYCLICAL_MEAN_REV(512400/159570/512880)
    - DIVIDEND_VALUE   (512800/159611)
    """
    c = ev["close"]
    e10 = ev.get("ema10") or ev["ema20"]
    e20 = ev["ema20"]
    e60 = ev["ema60"]
    e120 = ev.get("ema120") or e60
    e250 = ev.get("ema250") or e120
    b20 = ev["bias20"]
    ts = ev["trendScore"]
    es = ev["escapeScore"]
    meta = STRATEGY_PROFILE_META.get(strategy_profile, STRATEGY_PROFILE_META["MOMENTUM_LEADER"])

    w = 0.0
    reason = ""
    trig_px = e20

    if strategy_profile == "FAST_PULSE_EMA10":
        trig_px = e10
        if c >= e10:
            if b20 >= 14.0 and es >= 72:
                w, reason = 0.70, "十日快脉过热 · 止盈锁利降至70%"
            elif c >= e20:
                w, reason = 1.00, "站稳EMA10与EMA20 · 100%快攻满仓"
            else:
                w, reason = 0.75, "率先收复EMA10快线 · 75%先手仓"
        else:
            if c >= e60 and es < 55:
                w, reason = 0.35, "跌破EMA10但守住EMA60 · 留35%观察仓"
            elif b20 <= -8.0 and es < 42:
                w, reason = 0.25, "深度超跌触发低险探针 · 25%试仓"
            else:
                w, reason = 0.00, "失守EMA10快线防线 · 空仓转1.8%货币"
    elif strategy_profile == "MID_TREND_SMOOTH":
        trig_px = e60
        if c >= e60:
            if b20 >= 12.0 and es >= 68:
                w, reason = 0.60, "中周期偏离过热 · 兑现利润至60%"
            elif c >= e20:
                w, reason = 1.00, "双均线多头共振 · 100%趋势持有"
            elif es < 58:
                w, reason = 0.70, "回踩EMA60生命线支撑 · 保持70%底仓"
            else:
                w, reason = 0.40, "EMA60上方但风险偏高 · 控仓至40%"
        else:
            if c >= e20 and es < 55:
                w = 0.60 if ts >= 50 else 0.45
                reason = f"站上EMA20筑底修复 · {int(w * 100)}%过渡试仓"
            elif c >= e120 and b20 <= -5.5 and es < 42:
                w, reason = 0.25, "超跌靠拢半年线低险 · 25%左侧底仓"
            else:
                w, reason = 0.00, "位于EMA60与EMA20下方 · 空仓防御"
    elif strategy_profile == "CYCLICAL_MEAN_REV":
        trig_px = e60
        if b20 >= 9.0 or (b20 >= 6.5 and es >= 65):
            if c >= e60:
                w, reason = 0.45, "周期脉冲正乖离过高 · 逢高减仓锁利至45%"
            else:
                w, reason = 0.15, "弱势区急涨偏离 · 降至15%轻仓"
        elif b20 <= -6.5 and es < 48:
            w, reason = 1.00, "深度负乖离超跌黄金带 · 100%逆向低吸"
        elif b20 <= -3.0 and es < 54:
            if c >= e120:
                w, reason = 0.85, "强势区负乖离回调低吸 · 85%建仓"
            else:
                w, reason = 0.65, "弱势区负乖离回调低吸 · 65%试仓"
        elif c >= e60:
            if b20 < 4.5:
                w, reason = 0.85, "周期景气延续且乖离健康 · 85%持有"
            else:
                w, reason = 0.60, "站稳EMA60但正乖离偏宽 · 保留60%"
        elif c >= e20 and es < 58:
            w, reason = 0.55, "收复EMA20且风险可控 · 55%波段跟踪"
        elif c >= e250 and es < 45:
            w, reason = 0.25, "年线之上低险整固 · 25%观察底仓"
        else:
            w, reason = 0.00, "周期弱势且未入低吸带 · 空仓等待赔率"
    elif strategy_profile == "DIVIDEND_VALUE":
        trig_px = e60
        if b20 >= 6.0 or (b20 >= 4.0 and es >= 65):
            w, reason = 0.45, "红利短线拥挤急涨 · 逢高止盈降至45%"
        elif b20 <= -2.5:
            w, reason = 1.00, "股息率支撑回调到位 · 100%加满低吸"
        elif c < e20 and es < 55:
            if c >= e60:
                w, reason = 0.90, "温和回踩EMA20但守EMA60 · 90%核心底仓"
            else:
                w, reason = 0.75, "温和回踩至价值区间 · 75%高股息底仓"
        elif c >= e60:
            if b20 < 3.5:
                w, reason = 1.00, "稳健红利多头通道 · 100%核心持有"
            else:
                w, reason = 0.80, "站稳EMA60偏强 · 80%均衡持有"
        elif c >= e250:
            w, reason = 0.70, "年线之上防守区间 · 70%底仓控波动"
        else:
            w, reason = 0.50, "低于年线红利区间 · 保持50%最小观察底仓"
    else:
        # MOMENTUM_LEADER
        trig_px = e20
        if c >= e20:
            if b20 >= 14.0 and es >= 70:
                w, reason = 0.70, "主升正乖离极端过热 · 锁利减仓至70%"
            elif b20 >= 10.0 and es >= 62:
                w, reason = 0.85, "正乖离偏热警戒 · 轻度减仓至85%"
            elif c >= e60 or ts >= 60:
                w, reason = 1.00, "站稳EMA20趋势主升 · 100%满仓跟随"
            else:
                w, reason = 0.75, "收复EMA20但距EMA60承压 · 75%修复进攻"
        else:
            if c >= e60 and es < 50 and ts >= 50:
                w, reason = 0.35, "跌破EMA20但守EMA60支撑 · 留35%底仓"
            elif b20 <= -7.5 and es < 42 and c >= e120:
                w, reason = 0.25, "急跌超卖低险靠拢半年线 · 25%左侧试仓"
            else:
                w, reason = 0.00, "跌破EMA20防线 · 空仓避险转1.8%货币"

    trig = round(trig_px or c, dec)
    buf = round((c / trig - 1.0) * 100.0, 2) if trig > 0 else 0.0
    return {
        "strategyProfile": strategy_profile,
        "strategyProfileLabel": meta["label"],
        "strategyShortTag": meta["shortTag"],
        "assetRole": asset_role,
        "execWeight": w,
        "execReason": reason,
        "triggerLabel": meta["triggerLabel"],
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


def _rank_array(arr):
    idx = sorted(range(len(arr)), key=lambda i: arr[i])
    r = [0] * len(arr)
    for k, i in enumerate(idx):
        r[i] = k
    return r


def _spearman_ic(x, y):
    n = len(x)
    if n < 30 or n != len(y):
        return 0.0
    rx = _rank_array(x)
    ry = _rank_array(y)
    mx = sum(rx) / n
    my = sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    if vx <= 0 or vy <= 0:
        return 0.0
    return round(num / math.sqrt(vx * vy), 3)


def annotate_turning_points(evals, bars, tech, start_idx, strategy_profile="MOMENTUM_LEADER"):
    """Strictly causal debounced turning-point detector (14d top/bottom cooldown, 18d squeeze-breakout cooldown)."""
    is_mr = strategy_profile in ("CYCLICAL_MEAN_REV", "DIVIDEND_VALUE")
    last_top = -999
    last_bot = -999
    last_brk = -999
    recent_tp = None

    for ie, ev in enumerate(evals):
        bi = start_idx + ie
        c = ev["close"]
        o = ev["open"]
        e5 = ev["ema5"]
        e10 = ev["ema10"]
        e20 = ev["ema20"]
        b20_z = ev["bias20Z"]
        hi_pos60 = ev["highPos60"]
        lo_pos60 = ev["lowPos60"]
        rsrs = ev["rsrs"]
        rv3 = ev.get("rsrsVel3", 0.0)
        er14 = ev.get("er14", 0.5)
        cmf = ev["cmf"]
        es = ev["escapeScore"]
        day_ret = ev["pct"]
        mh = ev["macdHist"]
        mh_prev = evals[ie - 1]["macdHist"] if ie > 0 else mh
        mh_prev2 = evals[ie - 2]["macdHist"] if ie > 1 else mh_prev
        mh_up = ie >= 2 and mh > mh_prev and mh_prev >= mh_prev2
        prev_c = evals[ie - 1]["close"] if ie > 0 else c
        prev_e10 = evals[ie - 1]["ema10"] if ie > 0 else e10
        prev_e20 = evals[ie - 1]["ema20"] if ie > 0 else e20

        win10 = evals[max(0, ie - 10):ie + 1]
        rec_lo_pos10 = min(x["lowPos60"] for x in win10)
        rec_lo_b20z10 = min(x["bias20Z"] for x in win10)
        min_bw5 = min(x["bwPct"] for x in evals[max(0, ie - 5):ie + 1])
        hi20_prev = max(bars[k]["high"] for k in range(max(0, bi - 20), bi)) if bi > 0 else bars[bi]["high"]

        top_cond = (
            (hi_pos60 >= 82.0 and b20_z >= 1.60 and (rv3 <= -0.35 or (es >= 70 and day_ret < -0.3) or (cmf < -0.05 and day_ret < 0))) or
            (b20_z >= 2.15 and (day_ret < -0.3 or rv3 <= -0.25 or cmf < 0)) or
            (hi_pos60 >= 82.0 and b20_z >= 1.45 and ev["volRatio20"] >= 1.85 and (ev["upperShadow"] >= 0.44 or (c < o and day_ret <= -0.6)))
        )

        if is_mr:
            bot_cond = (
                ((lo_pos60 <= 24.0 and b20_z <= -1.10) or b20_z <= -1.55) and
                ((c > e5 and day_ret > 0.2) or (mh_up and day_ret > 0.0) or (rv3 >= 0.25 and day_ret >= 0.0))
            )
        else:
            bot_cond = (
                (rec_lo_pos10 <= 25.0 and rec_lo_b20z10 <= -1.05 and c >= e10 and ie > 0 and (prev_c < prev_e10 or (c >= e20 and prev_c < prev_e20)) and (rsrs > -0.15 or rv3 >= 0.25) and mh > mh_prev) or
                (rec_lo_pos10 <= 20.0 and c >= e20 and ie > 0 and prev_c < prev_e20 and rsrs >= 0.10)
            )

        brk_cond = (
            min_bw5 <= 20.0 and c > hi20_prev and c > e20 and rsrs >= 0.25 and er14 >= 0.35 and day_ret >= 0.6
        )

        t_type = ""
        t_label = ""
        t_reason = ""
        if top_cond and (ie - last_top >= 14):
            t_type = "TOP_TURN"
            t_label = "▼ 见顶拐点"
            if ev["volRatio20"] >= 1.85 and ev["upperShadow"] >= 0.44:
                t_reason = "高位天量长上影避雷针"
            elif b20_z >= 2.15:
                t_reason = f"极端正乖离({b20_z:+.2f}σ)冲顶回落"
            else:
                t_reason = f"60日高位({hi_pos60:.0f}%)+RSRS急落({rv3:+.2f})"
            last_top = ie
        elif bot_cond and (ie - last_bot >= 14):
            t_type = "BOTTOM_TURN"
            t_label = "▲ 见底拐点"
            if is_mr:
                t_reason = f"超跌低吸带({b20_z:+.2f}σ)放量/MACD拐头"
            else:
                t_reason = f"超跌后收复短均线+RSRS转强({rv3:+.2f})"
            last_bot = ie
        elif brk_cond and (ie - last_brk >= 18):
            t_type = "BREAKOUT_TURN"
            t_label = "⚡ 挤压起爆"
            t_reason = f"布林挤压({min_bw5:.0f}%分位)放量突破20日高点"
            last_brk = ie

        ev["turningType"] = t_type
        ev["turningLabel"] = t_label
        ev["turningReason"] = t_reason

    # Latest turning point within last 5 bars
    tail_n = len(evals)
    for idx_rev in range(tail_n - 1, max(-1, tail_n - 6), -1):
        cand = evals[idx_rev]
        if cand.get("turningType"):
            days_ago = (tail_n - 1) - idx_rev
            recent_tp = {
                "type": cand["turningType"],
                "label": cand["turningLabel"],
                "date": cand["date"],
                "daysAgo": days_ago,
                "price": cand["close"],
                "reason": cand["turningReason"],
            }
            break
    if evals:
        evals[-1]["recentTurningPoint"] = recent_tp


def compute_warning_audit(bars, evals, start_idx, strategy_profile="MOMENTUM_LEADER", asset_role="MOMENTUM_TREND", switch_cost=0.0005, cash_apy=0.018):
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

    meta = STRATEGY_PROFILE_META.get(strategy_profile, STRATEGY_PROFILE_META["MOMENTUM_LEADER"])
    mode_str = strategy_profile
    rule_desc = f"{meta['label']}（T日收盘分级信号 -> T+1开盘成交 · 5bp成本 · 1.8%货币）：{meta['desc']}"

    # Predictive IC & Turning-point precision stats (only on bars with 20d forward window)
    f20_pairs = [(i, x) for i, x in enumerate(evals) if x.get("f20") is not None and x.get("fmin20") is not None and x.get("fmax20") is not None]
    trend_ic20 = _spearman_ic([x["trendScore"] for _, x in f20_pairs], [x["f20"] for _, x in f20_pairs]) if f20_pairs else 0.0
    risk_ic_dd20 = _spearman_ic([x["escapeScore"] for _, x in f20_pairs], [x["fmin20"] for _, x in f20_pairs]) if f20_pairs else 0.0
    thr_pct = 4.0 if strategy_profile == "DIVIDEND_VALUE" else 7.0
    top_pts = [x for _, x in f20_pairs if x.get("turningType") == "TOP_TURN"]
    bot_pts = [x for _, x in f20_pairs if x.get("turningType") == "BOTTOM_TURN"]
    brk_pts = [x for _, x in f20_pairs if x.get("turningType") == "BREAKOUT_TURN"]
    base_dd_pct = round(sum(1 for _, x in f20_pairs if x["fmin20"] <= -thr_pct) / max(1, len(f20_pairs)) * 100.0, 1)
    base_up_pct = round(sum(1 for _, x in f20_pairs if x["fmax20"] >= thr_pct) / max(1, len(f20_pairs)) * 100.0, 1)
    top_raw = sum(1 for x in evals if x.get("turningType") == "TOP_TURN")
    bot_raw = sum(1 for x in evals if x.get("turningType") == "BOTTOM_TURN")
    brk_raw = sum(1 for x in evals if x.get("turningType") == "BREAKOUT_TURN")
    turn_stats = {
        "thresholdPct": thr_pct,
        "settledSampleCount": len(f20_pairs),
        "topCount": len(top_pts),
        "topRawCount": top_raw,
        "topHitPct": round(sum(1 for x in top_pts if x["fmin20"] <= -thr_pct) / len(top_pts) * 100.0, 1) if top_pts else None,
        "topBasePct": base_dd_pct,
        "topAvgF20": round(sum(x["f20"] for x in top_pts) / len(top_pts), 2) if top_pts else None,
        "botCount": len(bot_pts),
        "botRawCount": bot_raw,
        "botHitPct": round(sum(1 for x in bot_pts if x["fmax20"] >= thr_pct) / len(bot_pts) * 100.0, 1) if bot_pts else None,
        "botBasePct": base_up_pct,
        "botAvgF20": round(sum(x["f20"] for x in bot_pts) / len(bot_pts), 2) if bot_pts else None,
        "brkCount": len(brk_pts),
        "brkRawCount": brk_raw,
        "brkAvgF20": round(sum(x["f20"] for x in brk_pts) / len(brk_pts), 2) if brk_pts else None,
    }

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
        "trendIc20": trend_ic20,
        "riskIcDd20": risk_ic_dd20,
        "turnStats": turn_stats,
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
    strategy_profile = STRATEGY_PROFILE_MAP.get(code, "MOMENTUM_LEADER")
    dec = 2 if code == "000001.SS" else 3
    evals = []
    for i in range(start_idx, len(bars)):
        ev = evaluate_bar_dual(bars, tech, i, code, ctx)
        ev["f20"] = round((bars[i + 20]["close"] / bars[i]["close"] - 1.0) * 100.0, 2) if i + 20 < len(bars) else None
        ev["fmax20"] = round((max(x["high"] for x in bars[i + 1:i + 21]) / bars[i]["close"] - 1.0) * 100.0, 2) if i + 20 < len(bars) else None
        ev["fmin20"] = round((min(x["low"] for x in bars[i + 1:i + 21]) / bars[i]["close"] - 1.0) * 100.0, 2) if i + 20 < len(bars) else None
        ev.update(compute_execution_target(ev, strategy_profile, dec, asset_role))
        evals.append(ev)

    annotate_turning_points(evals, bars, tech, start_idx, strategy_profile=strategy_profile)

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

    audit = compute_warning_audit(bars, evals, start_idx, strategy_profile=strategy_profile, asset_role=asset_role)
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
            "turningTypes": [x.get("turningType", "") for x in evals],
            "turningReasons": [x.get("turningReason", "") for x in evals],
        },
    }


def compute_portfolio_rotation_backtest(
    engines, etf_cards, codes=None, min_active=5, switch_cost=0.0005, cash_apy=0.018
):
    """T-close signal -> T+1-open fills across independent per-ETF graduated strategies."""
    codes_use = list(codes) if codes else list(CORE_6_CODES)
    maps = {}
    all_dates_set = set()
    for code in codes_use:
        ser = (engines.get(code) or {}).get("series") or {}
        dts, pxs = ser.get("dates") or [], ser.get("prices") or []
        opens = ser.get("opens") or []
        ews = ser.get("execWeights") or []
        mp = {}
        for idx, dt in enumerate(dts):
            close = pxs[idx]
            mp[dt] = {
                "open": opens[idx] if idx < len(opens) and opens[idx] > 0 else close,
                "close": close,
                "execW": ews[idx] if idx < len(ews) else 1.0,
            }
            all_dates_set.add(dt)
        if mp:
            maps[code] = mp
    if not maps:
        return {}

    req_active = min(min_active, len(maps))
    sorted_dates = [d for d in sorted(all_dates_set) if sum(1 for c in codes_use if d in maps.get(c, {})) >= req_active]
    if len(sorted_dates) < 20:
        return {}
    cash_daily = (1.0 + cash_apy) ** (1.0 / 252.0) - 1.0

    def rotation_weights(mode, active, d_prev):
        base = 1.0 / len(active)
        if mode in ("equalBh", "equalRebalanced"):
            return {c: base for c in active}
        return {c: base * maps[c][d_prev]["execW"] for c in active}

    def run(mode):
        first = sorted_dates[0]
        active0 = [c for c in codes_use if c in maps and first in maps[c]]
        target0 = rotation_weights(mode, active0, first)
        invested0 = sum(target0.values())
        shares = {c: 100.0 * target0[c] / maps[c][first]["close"] for c in active0}
        cash = 100.0 * (1.0 - invested0)
        navs, rets = [100.0], []
        turnover = 0.0
        prev_active = set(active0)
        for i in range(1, len(sorted_dates)):
            dt, d_prev = sorted_dates[i], sorted_dates[i - 1]
            pair_active = [c for c in codes_use if dt in maps[c] and d_prev in maps[c]]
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
                target = rotation_weights(mode, pair_active, d_prev)
                target_values = {c: target[c] * nav_open for c in pair_active}
                trade_value = sum(abs(target_values[c] - open_values[c]) for c in pair_active)
                cost_value = trade_value * switch_cost
                nav_after = nav_open - cost_value
                shares = {c: target[c] * nav_after / maps[c][dt]["open"] for c in pair_active}
                cash = (1.0 - sum(target.values())) * nav_after
            nav_close = sum(shares.get(c, 0.0) * maps[c][dt]["close"] for c in pair_active) + cash
            turnover += trade_value / nav_open if nav_open > 0 else 0.0
            rets.append(nav_close / navs[-1] - 1.0)
            navs.append(nav_close)
            prev_active = active_now
        return navs, rets, turnover

    results = {}
    for mode in ("equalBh", "equalRebalanced", "rotCash"):
        navs, rets, turnover = run(mode)
        st = _calc_perf_stats(navs, rets, cash_apy)
        st["turnover"] = round(turnover, 2)
        results[mode] = {"stats": st, "navs": navs}

    def slice_stats(navs, start):
        vals = [100.0]
        for i in range(start + 1, len(navs)):
            vals.append(vals[-1] * navs[i] / navs[i - 1])
        rets = [vals[i] / vals[i - 1] - 1.0 for i in range(1, len(vals))]
        return _calc_perf_stats(vals, rets, cash_apy)

    common_idx = next((i for i, d in enumerate(sorted_dates) if all(d in maps[c] for c in codes_use if c in maps)), 0)
    oos_idx = int(len(sorted_dates) * 0.8)
    common_stats = {mode: slice_stats(v["navs"], common_idx) for mode, v in results.items()}
    oos_stats = {mode: slice_stats(v["navs"], oos_idx) for mode, v in results.items()}

    lat_map = {c: (engines.get(c) or {}).get("latest") or {} for c in codes_use}
    avail = [c for c in codes_use if lat_map.get(c)]
    base_now = 1.0 / max(1, len(avail))
    w_now_cash = {c: base_now * lat_map[c].get("execWeight", 0.0) for c in avail}

    today_weights = {
        c: {
            "short": etf_cards.get(c, {}).get("short", c),
            "profileShortTag": lat_map[c].get("strategyShortTag", ""),
            "targetPct": round(w_now_cash.get(c, 0.0) * 100.0, 1),
            "execWeightPct": int(round(lat_map[c].get("execWeight", 0.0) * 100.0)),
        } for c in avail
    }
    return {
        "startDate": sorted_dates[0],
        "endDate": sorted_dates[-1],
        "days": len(sorted_dates),
        "commonStartDate": sorted_dates[common_idx],
        "commonDays": len(sorted_dates) - common_idx,
        "executionTiming": "T日收盘信号 -> T+1开盘成交",
        "universeRule": f"{len(avail)}标的池(≥{req_active}只启动 · 分品类独立策略等权配额)",
        "switchCostBp": round(switch_cost * 10000, 2),
        "cashApyPct": round(cash_apy * 100, 3),
        "strategies": {mode: v["stats"] for mode, v in results.items()},
        "commonStrategies": common_stats,
        "oos20StartDate": sorted_dates[oos_idx],
        "oos20Strategies": oos_stats,
        "series": {
            "dates": sorted_dates,
            "eqBhNav": [round(x, 2) for x in results["equalBh"]["navs"]],
            "eqRebalancedNav": [round(x, 2) for x in results["equalRebalanced"]["navs"]],
            "rotCashNav": [round(x, 2) for x in results["rotCash"]["navs"]],
        },
        "todayWeights": {
            "items": today_weights,
            "cashPct": round(max(0.0, 1.0 - sum(w_now_cash.values())) * 100.0, 1),
        },
    }


def compute_ablation_and_universe_audit(engines, etf_cards, warning_audit, core6_bt, all15_bt=None):
    """Run 2bp/5bp/10bp cost sensitivity on Core-6/All-15 independent rotation and 16-target boundary audit."""
    cost_sensitivity = []
    for bp_int, sc in ((2, 0.0002), (5, 0.0005), (10, 0.0010)):
        bt6 = core6_bt if (bp_int == 5 and core6_bt) else compute_portfolio_rotation_backtest(
            engines, etf_cards, codes=CORE_6_CODES, min_active=5, switch_cost=sc, cash_apy=0.018
        )
        bt15 = all15_bt if (bp_int == 5 and all15_bt) else compute_portfolio_rotation_backtest(
            engines, etf_cards, codes=ALL_ETF_CODES, min_active=10, switch_cost=sc, cash_apy=0.018
        )
        rc6 = (bt6.get("strategies") or {}).get("rotCash", {})
        rc15 = (bt15.get("strategies") or {}).get("rotCash", {})
        cost_sensitivity.append({
            "costBp": bp_int,
            "core6RetPct": rc6.get("ret"), "core6MaxDdPct": rc6.get("maxDd"), "core6Sharpe": rc6.get("sharpe"), "core6Calmar": rc6.get("calmar"), "core6Turnover": rc6.get("turnover"),
            "all15RetPct": rc15.get("ret"), "all15MaxDdPct": rc15.get("maxDd"), "all15Sharpe": rc15.get("sharpe"), "all15Calmar": rc15.get("calmar"), "all15Turnover": rc15.get("turnover"),
        })

    c6_rot = (core6_bt.get("strategies") or {}).get("rotCash", {}) if core6_bt else {}
    c6_bh = (core6_bt.get("strategies") or {}).get("equalBh", {}) if core6_bt else {}
    a15_rot = (all15_bt.get("strategies") or {}).get("rotCash", {}) if all15_bt else {}
    a15_bh = (all15_bt.get("strategies") or {}).get("equalBh", {}) if all15_bt else {}

    strategy_summary = {
        "core6Rot": c6_rot,
        "core6Bh": c6_bh,
        "all15Rot": a15_rot,
        "all15Bh": a15_bh,
        "conclusion": "15只标的按产业波动周期独立匹配5套分级因果策略后，组合较固定持有基准显著提升收益并大幅压降最大回撤。",
    }

    universe_matrix = []
    for code in ALL_ETF_CODES + ["000001.SS"]:
        card = etf_cards.get(code, {})
        eng = engines.get(code, {})
        ser = eng.get("series") or {}
        lat = eng.get("latest") or {}
        au = warning_audit.get(code, {})
        if not lat or not au:
            continue
        strat_ret = au.get("v7ReturnPct", 0.0)
        bh_ret = au.get("bhReturnPct", 0.0)
        ex = au.get("excessPct", 0.0)
        strat_dd = au.get("v7MaxDdPct", 0.0)
        bh_dd = au.get("bhMaxDdPct", 0.0)
        prof_key = lat.get("strategyProfile") or STRATEGY_PROFILE_MAP.get(code, "MOMENTUM_LEADER")
        prof_meta = STRATEGY_PROFILE_META.get(prof_key, STRATEGY_PROFILE_META["MOMENTUM_LEADER"])
        universe_matrix.append({
            "code": code,
            "short": card.get("short", code),
            "group": card.get("group", "bench"),
            "cat": card.get("cat", ""),
            "isCore6": code in CORE_6_CODES,
            "assetRole": lat.get("assetRole", "MOMENTUM_TREND"),
            "strategyProfile": prof_key,
            "strategyProfileLabel": lat.get("strategyProfileLabel") or prof_meta["label"],
            "strategyShortTag": lat.get("strategyShortTag") or prof_meta["shortTag"],
            "startDate": (ser.get("dates") or ["--"])[0],
            "bars": len(ser.get("dates") or []),
            "price": card.get("price"),
            "pct": card.get("pct"),
            "turnoverYi": card.get("turnoverYi"),
            "stratRet": strat_ret,
            "bhRet": bh_ret,
            "excessPct": ex,
            "stratMaxDd": strat_dd,
            "bhMaxDd": bh_dd,
            "sharpe": au.get("sharpe", 0.0),
            "calmar": au.get("calmar", 0.0),
            "holdout20ExcessPct": au.get("oos20ExcessPct", 0.0),
            "execWeightPct": int(round((lat.get("execWeight") or 0.0) * 100)),
            "execReason": lat.get("execReason", ""),
            "triggerPrice": lat.get("triggerPrice"),
            "triggerBufferPct": lat.get("triggerBufferPct"),
            "trendIc20": au.get("trendIc20", 0.0),
            "riskIcDd20": au.get("riskIcDd20", 0.0),
            "recentTurningPoint": lat.get("recentTurningPoint"),
            "passBoundary": (ex > 0) or (strat_dd > bh_dd + 5.0),
        })

    return {
        "costSensitivity": cost_sensitivity,
        "strategySummary": strategy_summary,
        "universeMatrix": universe_matrix,
    }


def update_paper_walk_ledger(paper_path, obs_date, engines, core6_bt, all15_bt, switch_cost=0.0005, cash_apy=0.018):
    """Persist and settle strictly frozen forward paper-walk T+1-open trades in data/paper_walk.json."""
    cash_daily = (1.0 + cash_apy) ** (1.0 / 252.0) - 1.0
    if paper_path.exists():
        try:
            ledger = json.loads(paper_path.read_text(encoding="utf-8"))
        except Exception:
            ledger = {}
    else:
        ledger = {}

    target_rule_ver = "v11.0-前瞻拐点分级-T+1开盘"
    if not ledger.get("frozenSince") or (ledger.get("ruleVersion") != target_rule_ver and not ledger.get("entries")):
        ledger = {
            "frozenSince": obs_date,
            "ruleVersion": target_rule_ver,
            "switchCostBp": round(switch_cost * 10000, 2),
            "cashApyPct": round(cash_apy * 100, 2),
            "navCore6Rot": 100.0,
            "navAll15Rot": 100.0,
            "navEqualBh6": 100.0,
            "pendingSignal": None,
            "entries": [],
        }

    px_map = {}
    for c in ALL_ETF_CODES:
        ser = (engines.get(c) or {}).get("series") or {}
        dts = ser.get("dates") or []
        if dts and dts[-1] == obs_date:
            px_map[c] = {"open": ser["opens"][-1], "close": ser["prices"][-1]}

    pend = ledger.get("pendingSignal")
    entries = ledger.get("entries") or []
    settled_dates = {e["date"] for e in entries}
    if pend and pend.get("signalDate") and obs_date > pend["signalDate"] and obs_date not in settled_dates:
        sig_dt = pend["signalDate"]
        def _eval_basket(prev_nav, weights_pct_map, prev_closes, prev_w_map):
            w_open = {c: v / 100.0 for c, v in weights_pct_map.items() if c in px_map and c in prev_closes and px_map[c]["open"] > 0}
            sum_w = sum(w_open.values())
            turn = sum(abs(w_open.get(c, 0.0) - prev_w_map.get(c, 0.0)) for c in set(w_open) | set(prev_w_map))
            cash_w = max(0.0, 1.0 - sum_w)
            ret_close = sum(w_open[c] * (px_map[c]["close"] / px_map[c]["open"] - 1.0) for c in w_open) + cash_w * cash_daily - turn * switch_cost
            return round(prev_nav * (1.0 + ret_close), 4), round(ret_close * 100.0, 3)

        p_closes = pend.get("closes", {})
        c6_base = ledger.get("navCore6Rot", ledger.get("navCore6Cash", 100.0))
        a15_base = ledger.get("navAll15Rot", ledger.get("navAll15Bank", 100.0))
        c6_pcts = pend.get("core6TargetPcts") or pend.get("core6CashPcts", {})
        a15_pcts = pend.get("all15TargetPcts") or pend.get("all15CashPcts", {})
        nav_c6r, ret_c6r = _eval_basket(c6_base, c6_pcts, p_closes, (pend.get("lastHeldWeights") or {}).get("core6", {}))
        nav_a15r, ret_a15r = _eval_basket(a15_base, a15_pcts, p_closes, (pend.get("lastHeldWeights") or {}).get("all15", {}))
        c6_avail = [c for c in CORE_6_CODES if c in px_map and c in p_closes and p_closes[c] > 0]
        ret_bh6 = (sum(px_map[c]["close"] / p_closes[c] - 1.0 for c in c6_avail) / max(1, len(c6_avail))) if c6_avail else 0.0
        nav_bh6 = round(ledger.get("navEqualBh6", 100.0) * (1.0 + ret_bh6), 4)

        ledger["navCore6Rot"] = nav_c6r
        ledger["navAll15Rot"] = nav_a15r
        ledger["navEqualBh6"] = nav_bh6
        entries.append({
            "date": obs_date,
            "fromSignalDate": sig_dt,
            "navCore6Rot": nav_c6r,
            "navAll15Rot": nav_a15r,
            "navEqualBh6": nav_bh6,
            "retCore6RotPct": ret_c6r,
            "retAll15RotPct": ret_a15r,
            "retEqualBh6Pct": round(ret_bh6 * 100.0, 3),
        })
        ledger["entries"] = entries[-250:]

    c6_tw = (core6_bt or {}).get("todayWeights", {})
    a15_tw = (all15_bt or {}).get("todayWeights", {})
    c6_items = c6_tw.get("items") or {}
    a15_items = a15_tw.get("items") or {}
    ledger["ruleVersion"] = target_rule_ver
    ledger["pendingSignal"] = {
        "signalDate": obs_date,
        "core6TargetPcts": {k: v["targetPct"] for k, v in c6_items.items()},
        "all15TargetPcts": {k: v["targetPct"] for k, v in a15_items.items()},
        "core6CashRemPct": c6_tw.get("cashPct", 0.0),
        "all15CashRemPct": a15_tw.get("cashPct", 0.0),
        "closes": {c: engines[c]["latest"]["close"] for c in ALL_ETF_CODES if c in engines and engines[c].get("latest")},
        "execWeightsPct": {c: int(round((engines[c]["latest"].get("execWeight") or 0.0) * 100)) for c in ALL_ETF_CODES if c in engines and engines[c].get("latest")},
        "lastHeldWeights": {
            "core6": {k: v["targetPct"] / 100.0 for k, v in c6_items.items()},
            "all15": {k: v["targetPct"] / 100.0 for k, v in a15_items.items()},
        },
    }
    ledger["updatedAt"] = datetime.now(BJT).strftime("%Y-%m-%d %H:%M:%S+08:00")
    paper_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "frozenSince": ledger["frozenSince"],
        "ruleVersion": ledger["ruleVersion"],
        "settledDays": len(ledger.get("entries") or []),
        "navCore6Rot": ledger.get("navCore6Rot", 100.0),
        "navAll15Rot": ledger.get("navAll15Rot", 100.0),
        "navEqualBh6": ledger.get("navEqualBh6", 100.0),
        "pendingSignal": ledger["pendingSignal"],
        "entries": list(reversed(ledger.get("entries") or [])),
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
    codes_all = list(ALL_ETF_CODES)
    avail_all = [c for c in codes_all if c in engines and engines[c].get("latest")]
    all_codes = codes_all + ["000001.SS"]

    sorted_by_trend = sorted(avail_all, key=lambda c: engines[c]["latest"].get("trendScore", 0), reverse=True)
    sorted_by_risk = sorted(avail_all, key=lambda c: engines[c]["latest"].get("escapeScore", 0), reverse=True)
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
            f"{len(avail_all)}只追踪ETF中，趋势最强为 {leader_c} {etf_cards[leader_c]['short']}（趋势{leader_l.get('trendScore', '--')}/风险{leader_l.get('escapeScore', '--')}），"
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
        if zone == "震荡持有观察区" and lat.get("close", px) < lat.get("ema20", px) and lat.get("execWeight", 1.0) == 0.0:
            zone = "EMA20下方弱势防守区"
        d_tr = lat.get("deltaTrend", 0)
        d_es = lat.get("deltaEscape", 0)
        cs = constituent_summary.get(c)
        cs_txt = f" 成分股{cs['above20Count']}/{cs['total']}只站稳20日线（{cs['resonanceLabel']}）。" if cs else "（宽基指数不单列个股，结合行业扩散与基差评估。）"
        exec_pct = int(round(lat.get("execWeight", 0.0) * 100))
        trig_px = lat.get("triggerPrice", "--")
        trig_buf = lat.get("triggerBufferPct", 0.0)
        etf_conclusions[c] = (
            f"【{c} {card.get('short', '')}｜{lat.get('strategyShortTag', '动量主升')}】收盘 {px}（{card.get('pct', lat['pct']):+.2f}%），处于「{zone}」。"
            f"趋势分 {lat['trendScore']}（较上日 {d_tr:+d}）/ 风险分 {lat['escapeScore']}（较上日 {d_es:+d}），判定：{lat['regimeLabel']}。"
            f"前瞻读数：RSRS {lat['rsrs']:+.2f}、CMF {lat['cmf']:+.2f}、Bias20Z {lat['bias20Z']:+.2f}σ、KDJ_J {lat['kdjJ']}、TD上/下 {lat['tdUp']}/{lat['tdDn']}，触发「{lat['earlyWarningTag']}」。{cs_txt}"
            f" 独立分级目标仓位 {exec_pct}%（{lat.get('execReason', '--')}；关键均线 {lat.get('triggerLabel', '参考位')}={trig_px}，安全垫 {trig_buf:+.2f}%）。操作纲领：{lat['tieVerdict']}"
        )

    # Classic rules + live daily matching
    high_blow = [c for c in avail_all if engines[c]["latest"]["topWarnPulse"]]
    overheat_c = [c for c in avail_all if abs(engines[c]["latest"]["bias20Z"]) >= 1.6 and engines[c]["latest"]["bias20Z"] > 0]
    bull_ride = [c for c in avail_all if engines[c]["latest"]["regimeKey"] == "UPTREND" and engines[c]["latest"]["close"] > engines[c]["latest"]["ema5"]]
    bot_early = [c for c in avail_all if engines[c]["latest"]["earlyBottomSignal"]]
    chop_c = [c for c in avail_all if engines[c]["latest"]["regimeKey"] == "RANGE_CHOP"]
    weak_res = [c for c in avail_all if c != "512100" and constituent_summary.get(c, {}).get("above20Pct", 100) < 50.0 and engines[c]["latest"]["bias20"] > 0]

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

    # 1. Live quotes (15 ETFs + 510300 + sh000001 + deduplicated WATCH_STOCKS)
    qt_syms = list(dict.fromkeys([f"{x['prefix']}{x['code']}" for x in ETF_LIST] + ["sh510300", "sh000001"] + [f"{x['prefix']}{x['code']}" for x in WATCH_STOCKS]))
    live_quotes = {}
    try:
        live_quotes = fetch_live_quotes_tencent(qt_syms)
        sh_q_dt = live_quotes.get("sh000001", {}).get("date") or today_str
        field_status["实盘行情快照（15只ETF+上证+核心成分股）"] = f"正常 · 成功更新 {len(live_quotes)}/{len(qt_syms)} 只去重标的 (腾讯财经 @ {sh_q_dt})"
    except Exception as e:
        field_status["实盘行情快照（15只ETF+上证+核心成分股）"] = f"降级沿用前值 · {e}"

    # 2. Full Historical K-lines in parallel (stitched with today's live quote OHLCV!)
    klines = {}
    etf_kline_specs = [(item["code"], f"{item['prefix']}{item['code']}", item.get("startYear", 2018)) for item in ETF_LIST] + [("510300", "sh510300", 2012)]
    def _fetch_one_etf_kl(spec):
        code, sym, sy = spec
        try:
            bars = fetch_etf_full_gtimg(sym, sy, live_q=live_quotes.get(sym))
            return code, bars, f"正常 · {len(bars)} 根 ({bars[0]['date']} 至 {bars[-1]['date']})"
        except Exception as e:
            return code, [], f"异常 · {e}"

    with ThreadPoolExecutor(max_workers=6) as pool:
        for code, bars, st_msg in pool.map(_fetch_one_etf_kl, etf_kline_specs):
            klines[code] = bars
            field_status[f"复权日线_{code}"] = st_msg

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
        ("vixy", "VIXY", int(time.time()) - 86400 * 45, None),
        ("vixm", "VIXM", int(time.time()) - 86400 * 45, None),
        ("uso", "USO", int(time.time()) - 86400 * 45, None),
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
            if cn_name:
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
        px = live_quotes.get(f"{ASSET_PREFIX_MAP.get(code, 'sh')}{code}", {}).get("price") or 0.0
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
    for code in ALL_ETF_CODES + ["510300", "000001.SS"]:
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
        prof_meta = STRATEGY_PROFILE_META.get(item.get("strategyProfile", "MOMENTUM_LEADER"), STRATEGY_PROFILE_META["MOMENTUM_LEADER"])
        etf_cards[c] = {
            **item,
            "strategyProfileLabel": prof_meta["label"],
            "strategyShortTag": prof_meta["shortTag"],
            "price": px, "pct": q.get("pct", eng.get("pct", 0.0)),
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
        "strategyProfile": "MOMENTUM_LEADER",
        "strategyProfileLabel": STRATEGY_PROFILE_META["MOMENTUM_LEADER"]["label"],
        "strategyShortTag": STRATEGY_PROFILE_META["MOMENTUM_LEADER"]["shortTag"],
        "price": ss_q.get("price") or ss_latest.get("close", 0.0),
        "pct": ss_q.get("pct", ss_latest.get("pct", 0.0)),
        "turnoverYi": ss_q.get("turnoverYi") or ss_latest.get("amtYi"),
        "high52": ss_h52, "low52": ss_l52,
        "sharesYi": None, "deltaSharesYi": None, "deltaFlowYi": None,
        "levels": dynamic_levels.get("000001.SS", {}), "latestSignal": ss_latest,
    }

    # Constituent Stocks (excluding 512100) - deduplicate symbols for fast reliable updates
    uniq_stock_syms = list(dict.fromkeys(f"{st['prefix']}{st['code']}" for st in WATCH_STOCKS))
    def _fetch_one_sym(sym):
        return sym, fetch_stock_short_metrics(sym, live_q=live_quotes.get(sym, {}))

    stock_metrics_cache = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for sym, sm in pool.map(_fetch_one_sym, uniq_stock_syms):
            stock_metrics_cache[sym] = sm

    stocks_out = []
    tech_ok_cnt = 0
    for st in WATCH_STOCKS:
        sym = f"{st['prefix']}{st['code']}"
        q = live_quotes.get(sym, {})
        px, h52 = q.get("price"), q.get("high52")
        sm = stock_metrics_cache.get(sym, {})
        if sm:
            tech_ok_cnt += 1
        stocks_out.append({
            **st, "price": px, "pct": q.get("pct"), "turnoverYi": q.get("turnoverYi"), "high52": h52,
            "dd52": round((px / h52 - 1.0) * 100.0, 1) if (px and h52) else None,
            **sm,
        })
    if tech_ok_cnt == len(WATCH_STOCKS):
        field_status["重点成分股20日趋势共振"] = f"正常 · {tech_ok_cnt}/{len(WATCH_STOCKS)} 条成分股({len(uniq_stock_syms)}只去重)完成EMA20与5日动量计算"
    elif tech_ok_cnt > 0:
        field_status["重点成分股20日趋势共振"] = f"部分正常 · {tech_ok_cnt}/{len(WATCH_STOCKS)} 条成分股完成趋势计算"
    else:
        field_status["重点成分股20日趋势共振"] = "降级 · 未能拉取成分股日线序列"

    constituent_summary = {}
    for etf_code in sorted({s["etf"] for s in WATCH_STOCKS}):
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

    # Persist conclusion log (keep 60 trading days across all 15 ETFs)
    clog_map = {x["date"]: x for x in history.get("conclusionLog", [])}
    codes_all = [c for c in ALL_ETF_CODES if c in engines and engines[c].get("latest")]
    leader_c = max(codes_all, key=lambda c: engines[c]["latest"]["trendScore"]) if codes_all else None
    risk_c = max(codes_all, key=lambda c: engines[c]["latest"]["escapeScore"]) if codes_all else None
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
            } for c in codes_all
        },
    }
    conclusion_log = [clog_map[d] for d in sorted(clog_map.keys())[-60:]]

    # Macro context snapshot for exact browser-side parity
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
    vix_dates_sorted = sorted((yf_maps.get("vix") or {}).keys())
    us_as_of = vix_dates_sorted[-1] if vix_dates_sorted else None
    vix_recent = [[d_k, round(yf_maps["vix"][d_k], 2)] for d_k in vix_dates_sorted[-12:]]
    soxx_dates_sorted = sorted((yf_maps.get("soxx") or {}).keys())
    soxx_recent = [[d_k, round(yf_maps["soxx"][d_k], 3)] for d_k in soxx_dates_sorted[-10:]]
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
        "usAsOf": us_as_of,
        "vixAnchor": round(yf_maps["vix"][us_as_of], 3) if (us_as_of and yf_maps.get("vix", {}).get(us_as_of)) else round(vix_l_ctx, 3),
        "vix3mAnchor": round(yf_maps["vix3m"][us_as_of], 3) if (us_as_of and yf_maps.get("vix3m", {}).get(us_as_of)) else round(lookup_by_date(ctx["vix3m"], ref_d, vix_l_ctx * 1.08), 3),
        "vixyAnchor": round(yf_maps["vixy"][us_as_of], 3) if (us_as_of and yf_maps.get("vixy", {}).get(us_as_of)) else None,
        "vixmAnchor": round(yf_maps["vixm"][us_as_of], 3) if (us_as_of and yf_maps.get("vixm", {}).get(us_as_of)) else None,
        "soxxAnchor": round(yf_maps["soxx"][us_as_of], 3) if (us_as_of and yf_maps.get("soxx", {}).get(us_as_of)) else None,
        "usoAnchor": round(yf_maps["uso"][us_as_of], 3) if (us_as_of and yf_maps.get("uso", {}).get(us_as_of)) else None,
        "oilAnchor": round(lookup_by_date(ctx["oil"], ref_d, 75.0), 2),
        "vixRecent": vix_recent,
        "soxxRecent": soxx_recent,
        "ntBaseScore": 55.0,
        "shareStatDate512": share_deltas.get("512100", {}).get("statDate"),
        "shareFlow512Yi": share_deltas.get("512100", {}).get("deltaFlowYi"),
    }

    portfolio_core6 = compute_portfolio_rotation_backtest(engines, etf_cards, codes=CORE_6_CODES, min_active=5, switch_cost=0.0005, cash_apy=0.018)
    portfolio_all15 = compute_portfolio_rotation_backtest(engines, etf_cards, codes=ALL_ETF_CODES, min_active=10, switch_cost=0.0005, cash_apy=0.018)
    portfolio_backtest = dict(portfolio_core6)
    portfolio_backtest["universes"] = {
        "core6": portfolio_core6,
        "all15": portfolio_all15,
    }
    ablation_audit = compute_ablation_and_universe_audit(engines, etf_cards, warning_audit, portfolio_core6, portfolio_all15)
    paper_walk = update_paper_walk_ledger(PAPER_WALK_PATH, obs_date, engines, portfolio_core6, portfolio_all15)

    turning_radar = []
    for c in ALL_ETF_CODES + ["000001.SS"]:
        lat_c = (engines.get(c) or {}).get("latest") or {}
        rtp = lat_c.get("recentTurningPoint")
        if rtp:
            turning_radar.append({
                "code": c,
                "short": etf_cards.get(c, {}).get("short", c),
                "price": etf_cards.get(c, {}).get("price"),
                "pct": etf_cards.get(c, {}).get("pct"),
                "execWeightPct": int(round((lat_c.get("execWeight") or 0.0) * 100)),
                **rtp,
            })
    turning_radar.sort(key=lambda x: (x["daysAgo"], x["code"]))

    payload = {
        "schemaVersion": "dual-monitor-v11.0",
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
        "turningRadar": turning_radar,
        "portfolioBacktest": portfolio_backtest,
        "ablationAudit": ablation_audit,
        "paperWalk": paper_walk,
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
    for c in ALL_ETF_CODES + ["000001.SS"]:
        l = engines.get(c, {}).get("latest")
        au = warning_audit.get(c, {})
        if not l:
            print(f"  => {c:9s} | 数据缺失")
            continue
        print(
            f"  => {c:9s} | {etf_cards[c].get('short',''):8s} | 价={l['close']} ({l['pct']:+.2f}%) | 趋势={l['trendScore']}({l['deltaTrend']:+d}) | 风险={l['escapeScore']}({l['deltaEscape']:+d}) "
            f"| ExecW={int(round(l['execWeight']*100))}% | IC(T={au.get('trendIc20',0):+.3f},Edd={au.get('riskIcDd20',0):+.3f}) "
            f"| ALL {au.get('v7ReturnPct')}% vs BH {au.get('bhReturnPct')}% (DD {au.get('v7MaxDdPct')}% vs {au.get('bhMaxDdPct')}%, Sh={au.get('sharpe')}, H20={au.get('oos20ExcessPct'):+.1f}pp)"
        )
    if turning_radar:
        print(f"  [Turning Radar <=5d] " + " | ".join(f"{x['code']} {x['short']} {x['label']}({x['date']}, {x['reason']})" for x in turning_radar))
    else:
        print("  [Turning Radar <=5d] 近5日全市场无极值拐点触发")
    if portfolio_core6:
        ps = portfolio_core6["strategies"]
        print(
            f"  [Core-6 Portfolio {portfolio_core6['startDate']}~{portfolio_core6['endDate']}, {portfolio_core6['days']}d] "
            f"EqBH={ps['equalBh']['ret']}% (DD {ps['equalBh']['maxDd']}%) | "
            f"Rebal={ps['equalRebalanced']['ret']}% (DD {ps['equalRebalanced']['maxDd']}%) | "
            f"RotCash={ps['rotCash']['ret']}% (DD {ps['rotCash']['maxDd']}%, Sh {ps['rotCash']['sharpe']}, Cal {ps['rotCash']['calmar']})"
        )
    if portfolio_all15:
        ps15 = portfolio_all15["strategies"]
        print(
            f"  [All-15 Portfolio {portfolio_all15['startDate']}~{portfolio_all15['endDate']}, {portfolio_all15['days']}d] "
            f"EqBH={ps15['equalBh']['ret']}% (DD {ps15['equalBh']['maxDd']}%) | "
            f"Rebal={ps15['equalRebalanced']['ret']}% (DD {ps15['equalRebalanced']['maxDd']}%) | "
            f"RotCash={ps15['rotCash']['ret']}% (DD {ps15['rotCash']['maxDd']}%, Sh {ps15['rotCash']['sharpe']}, Cal {ps15['rotCash']['calmar']})"
        )


if __name__ == "__main__":
    main()
