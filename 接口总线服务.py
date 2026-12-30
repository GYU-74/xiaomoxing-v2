#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""接口总线服务 · 小模型·本地版 v2 —— 分子链检索内核
三标尺判决版：苹果流畅 / 微信便利 / 安卓开放
──────────────────────────────────────────────────────
路由表（RESTful）：

  读路由（GET / POST 均可，无锁，无鉴权）：
    /状态       → 当前模型摘要
    /场域编程   → 场域备忘、动作、权重、真实睡窗与归纳状态
    /细胞       → 细胞全量
    /记忆       → 记忆库条（胞=数字过滤，limit ≤5000）
    /借阅       → 借阅证
    /知识库     → 分子链层目录
    /权限       → 当前抓取权限
    /拍         → 推进 n 拍（带 LOCK）
    /产物       → 产物列表（since=序）
    /家档账     → 家档账面表
    /家档片     → 家档账面切片
    /运行列表   → 历史运行目录
    /日志       → 指定运行的逐拍账
    /音符       → 指定运行的音符

  写路由（必须 POST，全局 LOCK 保护）：
    /新跑           → 新建会话（锁内）
    /场域编程       → 组合验证或推进真实睡窗（敏感：需令牌，锁内）
    /存档           → 断点存档（锁内）
    /读档           → 读取断点（锁内）
    /落盘           → 落盘成档（锁内）
    /重载           → 重载榜样清单
    /对话           → 分子链检索（可 SSE 流式）
    /对话/流式      → SSE 逐句流出
    /投喂           → 加知识进库（敏感：需令牌）
    /工具/抓取      → 外部抓取（敏感：需令牌）
    /权限           → 写权限（敏感：需令牌）

  鉴权：敏感路由（场域编程/投喂/抓取/权限/读档/配置）只认 Authorization: Bearer <令牌>
        body 或 URL 带令牌一律拒；无令牌的起机直接拒起
  CORS：白名单 * 本地回环 + 配置文件里的 允许跨域 列表
  并发：LOCK 是 threading.RLock，所有写路由必须包在 `with LOCK:` 里
  流式：/对话/流式 返回 text/event-stream，每句一条 event
──────────────────────────────────────────────────────
"""
import sys, os, json, time, gzip, glob, re, threading, statistics, hashlib, math, urllib.request, urllib.error, copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote
import importlib.util

# Windows 便携版可能把 stdout/stderr 重定向到日志文件，Python 仍使用 GBK。
# 启动横幅里的 ✅/❌ 曾因此抛 UnicodeEncodeError，导致 HTTP 服务尚未监听就退出。
# 只替换无法编码的日志字符，不改变业务数据、JSON 或文件读写的 UTF-8 口径。
for _stream in (sys.stdout, sys.stderr):
    if _stream is None:
        continue
    try:
        _stream.reconfigure(errors="replace")
    except (AttributeError, ValueError, OSError):
        pass

# ======== 路径常量 ========
# RES 存放随包源式/检索器；DATA 存放可写清单、材料、索引、配置和产物。
import runtime_paths
RES = runtime_paths.resource_dir()
DATA = runtime_paths.ensure_data_files()
MANIFEST_PATH = os.path.join(DATA, "04_榜样输入清单.json")
MOL_TXT = os.path.join(RES, "01_细胞源式主件.txt")
ENV_TXT = os.path.join(RES, "02_环境源式主件.txt")
PUMP_JSON = os.path.join(RES, "03_事件泵源式.txt")
ZHOU = os.path.join(RES, "05_宿主解释器.py")  # 周式宿主
WORKSPACE = os.path.abspath(os.path.join(DATA, "工作区.json"))
CONFIG_PATH = os.path.join(DATA, "总线配置.json")
DAY_LIMIT_PATH = os.path.join(DATA, "输出", "日限.json")  # 落盘！
AUDIT_PATH = os.path.join(DATA, "输出", "_审计.jsonl")   # 鉴权审计落盘
def _find_web_root():
    explicit = os.environ.get("BUS_WEB_ROOT")
    if explicit is not None:
        return "" if explicit in ("", "0", "off") else explicit
    candidates = [os.path.join(RES, "浏览器前端"),
                  os.path.join(DATA, "浏览器前端"),
                  os.path.abspath(os.path.join(RES, "..", "..", "浏览器前端")),
                  os.path.abspath(os.path.join(RES, "..", "浏览器前端"))]
    return next((p for p in candidates if os.path.isfile(os.path.join(p, "index_v2.html"))), "")

WEB_ROOT = _find_web_root()  # 同源托管训练页；只发固定 HTML，不列目录

# ======== 配置 ========
# 口岸默认：默认拒入（一卡三态·口岸白名单合并制 V1.1）
# 放行 = localhost + 配置里显式列的；其余默认缺口
def load_config():
    cfg = {"允许跨域": ["http://127.0.0.1", "http://localhost"], "令牌": "", "日限默认": 5,
           "已签卡": [],
           "环境自检测": {"放行": ["读", "写", "问", "说", "时钟"], "考察": [], "缺口": []}}
    if os.path.isfile(CONFIG_PATH):
        try: cfg.update(json.load(open(CONFIG_PATH, encoding="utf-8")))
        except Exception: pass
    # 口岸白名单里的 "https://*" 等通配不自动放行——器不自动签发
    return cfg
def save_config(cfg):
    json.dump(cfg, open(CONFIG_PATH, "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

# ======== 日限落盘 ========
def load_day_limit():
    if not os.path.isfile(DAY_LIMIT_PATH):
        return {}
    try: return json.load(open(DAY_LIMIT_PATH, encoding="utf-8"))
    except Exception: return {}
def save_day_limit(rec):
    os.makedirs(os.path.dirname(DAY_LIMIT_PATH), exist_ok=True)
    json.dump(rec, open(DAY_LIMIT_PATH, "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

# ======== 全局锁 & 状态 ========
LOCK = threading.RLock()            # 写路由统一保护
TRAIN_LOCK = threading.Lock()       # 训练互斥：一次只跑一个训练，但分片让出 LOCK 给对话
ART_LOCK = threading.Lock()
SIM = None                          # 当前模型（细胞仿真）
ENGINE = {"mode": "cell", "yishi": None, "coding": None}  # 引擎合流与场域编程会话
RECS = []                           # 自上次落盘以来的逐拍账
LAST_REC = None                     # 当前会话最后一拍；落盘/读档不清，供状态指标回读
CURRENT_RUN = None                  # 当前会话追加落盘的运行目录名
MANIFEST = []                       # 榜样清单（分子链检索的文档源）
ARTIFACTS = []                      # 产物队列（家档/存档）
_ART_SEQ = 0
# 域→今日抓取数（落盘！重启不丢）
_DOMAIN_HIT = load_day_limit()       # {"date":"2026-11-30", "example.com":3, ...}
_AUTH = {"写": 1, "可调": 1, "域": "example.com", "日限": 5}

# ======== 鉴权审计（落盘·jsonl）========
def _审计(结果, 路由, 来源="?", 备注=""):
    """罪六·审计：每次敏感路由鉴权通过/拒绝，落盘一行。"""
    try:
        os.makedirs(os.path.dirname(AUDIT_PATH), exist_ok=True)
        row = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "路由": 路由,
               "来源": 来源, "结果": 结果, "备注": 备注}
        with open(AUDIT_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception: pass
def _读审计(limit=200):
    try:
        if not os.path.isfile(AUDIT_PATH): return []
        rows = []
        with open(AUDIT_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try: rows.append(json.loads(line))
                    except Exception: pass
        return rows[-limit:]
    except Exception: return []

# ======== 宿主加载 ========
spec = importlib.util.spec_from_file_location("host", ZHOU)
host = importlib.util.module_from_spec(spec); spec.loader.exec_module(host)
# 宿主的细胞/环境源式仍按 BASE=RES 读取，仅榜样清单/原件使用 DATA_BASE。
host.DATA_BASE = DATA

# ======== 分子链检索（条件加载） ========
_MR = None
def _load_mr():
    global _MR
    if _MR is None:
        spec = importlib.util.spec_from_file_location(
            "mr", os.path.join(RES, "分子链检索.py"))
        _MR = importlib.util.module_from_spec(spec); spec.loader.exec_module(_MR)
    return _MR

# ======== 分子账（条件加载） ========
_分子账 = None
def _载分子账():
    global _分子账
    if _分子账 is None:
        spec = importlib.util.spec_from_file_location(
            "分子账", os.path.join(RES, "分子账.py"))
        _分子账 = importlib.util.module_from_spec(spec); spec.loader.exec_module(_分子账)
    return _分子账

# ======== 榜样清单 & 分子链库 ========
def reload_manifest():
    """只读载入文件登记清单；损坏时保留错误，不能静默当成空榜覆盖原档。"""
    global MANIFEST
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        rows = json.load(f)
    if not isinstance(rows, list) or any(not isinstance(x, dict) for x in rows):
        raise ValueError("04_榜样输入清单.json 必须是对象数组")
    MANIFEST = rows
    return MANIFEST

def 家档账径():
    for d in sorted(glob.glob(os.path.join(DATA, "输出", "*"))):
        面表 = os.path.join(d, "家档.mzk")
        if os.path.isfile(面表): return 面表
    return os.path.join(DATA, "输出", "家档.mzk")

def knowledge_index():
    """分子链层目录（读目录，不加锁）"""
    try:
        mr = _load_mr()
        目录 = mr.读层目录(os.path.join(DATA, "分子链库"))
        return {"层": 目录, "主题": MANIFEST[:10]}
    except Exception as e:
        return {"层": [], "主题": MANIFEST[:5], "错误": str(e)}

# ======== 记忆账（判据 CF：一条流 · 一份账 · 多个视图）========
_账 = None
账_锁 = threading.Lock()


def _记账():
    """懒加载唯一账本；训练与对话共用同一个实例（同一条事件流）。"""
    global _账
    if _账 is None:
        with 账_锁:
            if _账 is None:
                spec = importlib.util.spec_from_file_location(
                    "记忆账", os.path.join(RES, "记忆账.py"))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                _账 = mod.记忆账(DATA)
    return _账


def _账入流(文表, 源="榜样", 权=None, 维=None):
    """把一片事件的文本并进同一份账；账不可用时就地返回 0，不拖垮训练。

    权不给（None）就按各条文本消耗的 token（字数）计（判据 DP），不再一律 1.0。
    """
    try:
        账 = _记账()
    except Exception:
        return 0
    return 账.入流批量(文表, 源=源, 权=权, 维=维)


def _场域会话():
    """场域编程与聊天的桥：验证结果同时 入流 到同一份记忆账（判据 CG）。"""
    import 场域编程
    try:
        入 = _记账().入流
    except Exception:
        入 = None
    return 场域编程.场域编程会话(DATA, 入账=入)


# ======== 权重库自动列举 + 后台实时抓取入流（判据 CV）========
_权重 = None
_权重锁 = threading.Lock()
_自动抓取 = {"开": False, "间隔秒": 0.0, "轮": 0, "末次": "", "末果": None,
             "末错": "", "线程": None, "停": None}
_自动抓取锁 = threading.Lock()


def _载权重库():
    global _权重
    if _权重 is None:
        with _权重锁:
            if _权重 is None:
                spec = importlib.util.spec_from_file_location(
                    "权重库", os.path.join(RES, "权重库.py"))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                _权重 = mod
    return _权重


def 权重库列表():
    """只读权重库列表：扫模型库与配置库径，自动识别类型/可用/启用/前缀（判据 CV）。"""
    return _载权重库().列举()


def _切句(text):
    return [s.strip() for s in re.split(r"[。！？；!?;\n\r]+", str(text or "")) if s.strip()]


def 抓取一轮(profiles=None, 账=None):
    """拉一次已启用来源，锁外网络 + 按句入同一份 W（源=实时，题=实时:<标题>）。"""
    import connected_sources
    ps = profiles if profiles is not None else connected_sources.load_profiles()
    ps = [p for p in (ps or []) if p.get("enabled", True)]
    if not ps:
        return {"来源数": 0, "材料": 0, "句": 0, "新入流": 0, "调用": 0, "事件": []}
    result = connected_sources.fetch_sources(ps)
    mats = result.get("materials") or []
    if 账 is None:
        账 = _记账()
    新 = 调 = 句数 = 0
    for item in mats:
        title = str(item.get("title") or item.get("url") or "实时")
        for s in _切句(item.get("content")):
            句数 += 1
            try:
                r = 账.入流(s, 源="实时", 题="实时:" + title)
                if r.get("调用"):
                    调 += 1
                else:
                    新 += 1
            except Exception:
                continue
    return {"来源数": len(ps), "材料": len(mats), "句": 句数,
            "新入流": 新, "调用": 调, "事件": result.get("events") or []}


def 抓取状态():
    with _自动抓取锁:
        st = {k: v for k, v in _自动抓取.items() if k not in ("线程", "停")}
        th = _自动抓取.get("线程")
    st["线程活"] = bool(th is not None and th.is_alive())
    return st


def _后台抓取线程(间隔秒, stop):
    while not stop.is_set():
        try:
            cfg = load_config()
            af = cfg.get("后台抓取") if isinstance(cfg.get("后台抓取"), dict) else {}
            if not af.get("开"):
                break
            res = 抓取一轮()
            with _自动抓取锁:
                _自动抓取["轮"] = int(_自动抓取.get("轮", 0)) + 1
                _自动抓取["末次"] = time.strftime("%Y-%m-%d %H:%M:%S")
                _自动抓取["末果"] = {k: res.get(k) for k in
                                  ("来源数", "材料", "句", "新入流", "调用")}
                _自动抓取["末错"] = ""
        except Exception as e:
            with _自动抓取锁:
                _自动抓取["轮"] = int(_自动抓取.get("轮", 0)) + 1
                _自动抓取["末次"] = time.strftime("%Y-%m-%d %H:%M:%S")
                _自动抓取["末错"] = "%s: %s" % (type(e).__name__, e)
        stop.wait(间隔秒)


def _启后台抓取(cfg=None):
    """配置驱动起后台抓取；缺键/关/间隔<=0 不起，不埋默认间隔（判据 CV0）。"""
    cfg = cfg if isinstance(cfg, dict) else load_config()
    af = cfg.get("后台抓取") if isinstance(cfg.get("后台抓取"), dict) else {}
    if not af.get("开"):
        return None
    try:
        间隔 = float(af.get("间隔秒") or 0)
    except (TypeError, ValueError):
        间隔 = 0.0
    if 间隔 <= 0:
        return None
    with _自动抓取锁:
        th = _自动抓取.get("线程")
        if th is not None and th.is_alive():
            return th
        stop = threading.Event()
        th = threading.Thread(target=_后台抓取线程, args=(间隔, stop),
                              daemon=True, name="xm-auto-fetch")
        _自动抓取.update({"开": True, "间隔秒": 间隔, "线程": th, "停": stop,
                        "轮": 0, "末次": "", "末果": None, "末错": ""})
        th.start()
        return th


# ======== 统一外接器（判据 CP：一张清单 + 结果入同一份账）========
def 外接器清单():
    import 外接器
    cfg = 外接器.载配置(DATA)
    项 = 外接器.列表()
    for x in 项:
        c = cfg.get(x["名"])
        if isinstance(c, dict) and "开" in c:
            x["开"] = bool(c["开"])
    return {"外接器": 项,
            "说明": "默认关；开关在 外接器配置.json，前台不做操作；调用结果入记忆账"}


def 外接器调用(名, 请求=None):
    """按配置调一个外接器，结果进同一份 W。返回 (结果包, code)。"""
    import 外接器
    cfg = 外接器.载配置(DATA).get(str(名 or ""))
    cfg = cfg if isinstance(cfg, dict) else {}
    r, 因 = 外接器.调用入流(_记账(), 名, 请求, cfg)
    if 因:
        code = 404 if "未注册" in 因 else (403 if "开关" in 因 else 400)
        return {"错误": 因}, code
    return {"名": str(名), "事件": r["事件"], "结果": r["结果"]}, 200


def _余弦(a, b):
    """特征哈希向量余弦（判据 CF：向量搜索作并列维，不合成总分）。"""
    try:
        import 场域编程
        va, vb = 场域编程._向量(a), 场域编程._向量(b)   # 已 L2 归一，点积即余弦
        return round(sum(x * y for x, y in zip(va, vb)), 4)
    except Exception:
        return 0.0


def _语义(a, b):
    """真句向量余弦（判据 CR）。不可用时返回 None，不伪装成 0。"""
    try:
        import 句向量
        return 句向量.余弦(a, b)
    except Exception:
        return None


# ======== 前台并列权（判据 CE）========
记忆权维序 = ("证据", "情境", "经验", "工作", "锚")
工作权维序 = ("词面", "外部", "激发", "结果")


def _并列层(工作权, 记忆权):
    """不等式占优：数支持维与冲突维的个数，不合成加权总分。"""
    支持 = sum(1 for k in 工作权维序 if float(工作权.get(k, 0) or 0) > 0)
    支持 += sum(1 for k in 记忆权维序 if int(记忆权.get(k, 0) or 0) > 0)
    冲突 = sum(1 for k in 记忆权维序 if int(记忆权.get(k, 0) or 0) < 0)
    return {"支持": 支持, "冲突": 冲突, "占优": 支持 - 冲突}


def 并列权_语料(问, 句):
    """语料句的并列权：工作权是当前事件的词面/外部/激发/结果，记忆权五维如实沉默。

    分子链库的句子没有证据边，所以记忆权五维全为 0（未登记），不编造数字。
    """
    try:
        分 = set(_load_mr().切分子(问))
        句分 = set(_load_mr().切分子(句))
    except Exception:
        分, 句分 = set(), set()
    词面 = round(len(分 & 句分) / float(max(1, len(分))), 4)
    工作权 = {"词面": 词面, "外部": 0.0, "激发": 1 if 词面 > 0 else 0, "结果": 0}
    记忆权 = {k: 0 for k in 记忆权维序}
    return {"工作权": 工作权, "记忆权": 记忆权, "记忆态": "未登记",
            "并列层": _并列层(工作权, 记忆权),
            "说明": "语料句无证据边，记忆权五维沉默"}


def 片段并列出证(text, top=5):
    """片段级并列出证：真实记忆权五维（证据边现算）+ 工作权多维。

    场域会话不可用时返回空表与说明，不报错、不编造。
    """
    try:
        code = ENGINE.get("coding")
        if code is None:
            with LOCK:
                if ENGINE.get("coding") is None:
                    ENGINE["coding"] = _场域会话()
                code = ENGINE["coding"]
        with LOCK:
            code.exp.DB = code.db_path
            pool = code.exp.frag(含码=False)
            if not pool:
                return [], "暂无已登记片段"
            rows = code._内部候选(pool, text)
    except Exception as e:
        return [], "片段出证不可用：%s" % e
    out = []
    for r in rows[:top]:
        工作权 = dict(r.get("工作权") or {})
        记忆权 = {k: int((r.get("记忆权") or {}).get(k, 0)) for k in 记忆权维序}
        out.append({"id": r.get("id"), "名称": r.get("名称"),
                    "工作权": 工作权, "记忆权": 记忆权,
                    "记忆态": r.get("记忆态"), "相关度": r.get("相关度"),
                    "并列层": _并列层(工作权, 记忆权)})
    return out, ""


# ======== 对话（分子链检索） ========
def 维比(问维, 候维):
    """逐维独立相似（0..1）：同维名才比，各维独立，不合成总分（判据 CT）。

    单维相似 = 1 − min(1, |问值−候值|)；候选缺该维取 0；
    维名从问维表动态取——新增器官维名不改代码即可进入。
    """
    出 = {}
    for k in sorted(问维 or {}):
        if k not in (候维 or {}):
            出[k] = 0.0
            continue
        try:
            a = float((问维 or {}).get(k))
            b = float((候维 or {}).get(k))
        except (TypeError, ValueError):
            出[k] = 0.0
            continue
        出[k] = round(1.0 - min(1.0, abs(a - b)), 4)
    return 出


def _排名键(h):
    """对话排序键：只有工作序（当轮谁主事）。

    判据 CG1：存在序里的全部相关分子对权和（`当前权和`）、位序和锁不进排名。
    当前事件的 `当前浮点权` 是本轮到达强度，作为独立工作维参与排序；不与对权和混用。
    判据 CT：器官维（触.*/图.*/视.* 及以后新维）各占独立位置，逐维比、不合成总分；
    无维比时仍是原 6 项。
    """
    w = (h.get("并列权") or {}).get("工作权") or {}
    键 = [-int(h.get("分") or 0),
         -float(w.get("词面", 0) or 0),
         -float(w.get("外部", 0) or 0),
         -float(w.get("激发", 0) or 0),
         -float(w.get("结果", 0) or 0),
         -float(h.get("当前浮点权", 0) or 0),
         -float(h.get("向量") or 0)]
    维 = h.get("维比") or {}
    for k in sorted(维):
        键.append(-float(维.get(k, 0) or 0))
    return tuple(键)


def _先分解(text):
    """判据 DB：先分解后判断。入口先经膜出维（场外五维 + 权重库文维），再检索/比维。"""
    try:
        import 膜 as 膜模块
        f = 膜模块.膜(_记账(), DATA)
        r, 因 = f.入(str(text or "").encode("utf-8"), "文")
        if r and isinstance(r.get("维"), dict) and r["维"]:
            return dict(r["维"]), "膜.入"
        return {}, (因 or "未出维")
    except Exception as e:
        return {}, "%s: %s" % (type(e).__name__, e)


def 差分(得到, 期待, α):
    """差＝得到－期待；新期待＝期待＋α×差。α是调用方显式给出的尺，不设暗默认。"""
    if α is None:
        raise ValueError("差分α为空槽：UNKNOWN，不暗填演示值")
    得到, 期待, α = float(得到), float(期待), float(α)
    if not all(math.isfinite(x) for x in (得到, 期待, α)):
        raise ValueError("差分输入必须为有限数")
    差 = 得到 - 期待
    return 差, 期待 + α * 差


def 重复扣(第几回, 又看到了=True, 扣形="线性实验"):
    """重复扣与负向事件分账：没变差不在这里扣，没再看到也不扣。"""
    if not 又看到了:
        return 0.0
    if str(扣形 or "") != "线性实验":
        raise ValueError("扣形仍为空槽；只有显式linear/线性实验可运行")
    第几回 = int(第几回)
    return 0.0 if 第几回 <= 1 else -float(第几回 - 1)


def 周围占比(暂时得数们):
    """每个事件先各有暂时得数，再按当下周围总和比较；非正总和不硬归一。"""
    值 = [float(x) for x in (暂时得数们 or [])]
    if not all(math.isfinite(x) for x in 值):
        return {"状态": "UNKNOWN", "总和": None, "占比": None, "n": len(值)}
    总 = sum(值)
    if 总 <= 0:
        return {"状态": "UNKNOWN", "总和": 总, "占比": None, "n": len(值)}
    return {"状态": "READY", "总和": 总, "占比": [x / 总 for x in 值], "n": len(值)}


def 借得数(上一件得数):
    """借的是数值，不改上一件；负向事件可作为另一笔借入项另行相加。"""
    return float(上一件得数)


_差分参数省略 = object()


def 内部默认差分尺():
    from 记忆账 import 默认差分尺
    return 默认差分尺()


def _内部差分尺(尺):
    """Python 主链：省略＝新链；显式 None／False＝旧对照；dict＝当次实验尺。"""
    if 尺 is _差分参数省略:
        return 内部默认差分尺()
    if 尺 is None or 尺 is False:
        return None
    if not isinstance(尺, dict):
        raise ValueError("差分尺只能是省略、字典或显式None/False旧对照")
    return copy.deepcopy(尺)


def _补E8得到(账, 文, 已给得到, 尺):
    """显式得到优先；缺省时只从 E8 前例暂时得数推导，不填固定数。"""
    if 已给得到 is not None:
        值 = float(已给得到)
        if not math.isfinite(值):
            raise ValueError("差分得到必须为有限数")
        return 值, "事件显式差分得到", None
    if not isinstance(尺, dict) or not bool(尺.get("E8借路", True)) or 账 is None:
        return None, "", None
    痕 = 账.E8借路(str(文 or ""), 尺)
    if 痕.get("状态") == "READY":
        return float(痕["得到"]), "E8前例暂时得数相加", 痕
    return None, "", 痕


def 生产差分尺(body):
    """HTTP 新账默认尺；调用方显式给尺时原样保留，不替它暗填空槽。

    新账没有旧事件迁移：默认从第一条起使用 TA 新期待口径和记忆边差分。
    只有 `差分尺=false` 或 `差分关=true` 才显式进入旧对照链。
    """
    body = body if isinstance(body, dict) else {}
    原尺 = body.get("差分尺", None)
    关 = body.get("差分关", False)
    if isinstance(关, str):
        关 = 关.strip().lower() in ("1", "true", "是", "on", "yes")
    if 原尺 is False or bool(关):
        return None
    if isinstance(原尺, dict):
        尺 = copy.deepcopy(原尺)
    else:
        尺 = 内部默认差分尺()
        尺["默认来源"] = "2026-12-30_新账生产主链默认接入＋E8借路"
    if body.get("得到们") is not None:
        if not isinstance(body.get("得到们"), dict):
            raise ValueError("得到们必须是{事件文本:新刺激}")
        得到们 = {}
        for k, v in body["得到们"].items():
            值 = float(v)
            if not math.isfinite(值):
                raise ValueError("得到们的新刺激必须为有限数：%s" % k)
            得到们[str(k)] = 值
        尺["得到们"] = 得到们
    return 尺


def _生产根得到(body, 尺):
    """显式值仍优先并保留来源；缺值交给 Python 内部同一 E8 借路，不在 HTTP 层拒绝。"""
    if body.get("差分得到") is None:
        return None
    值 = float(body.get("差分得到"))
    if not math.isfinite(值):
        raise ValueError("差分得到必须为有限数")
    return 值


def _差分状态键(问, 句):
    """同一问题里的同一文本算‘又是它’；键不含原文，不另造事实事件。"""
    q = hashlib.sha256(str(问 or "").encode("utf-8")).hexdigest()[:16]
    s = hashlib.sha256(str(句 or "").encode("utf-8")).hexdigest()[:16]
    return "差分尺:%s:%s" % (q, s)


def _读差分状态(账, 键):
    if 账 is None:
        return None
    行 = [a for a in 账.宿主.缓 if str(getattr(a, "题", "") or "") == 键]
    if not 行:
        return None
    a = max(行, key=lambda x: int(getattr(x, "生", 0) or 0))
    维 = getattr(a, "维", None) or {}
    return {"期待": float(维.get("期待", 0.0) or 0.0),
            "次数": int(float(维.get("次数", 0) or 0))}


def _写差分状态(账, 键, 次数, 新期待, α, 初始期待):
    """只持久化期待、次数和显式参数；本轮暂时得数不写回原事件权。"""
    if 账 is None:
        return
    维 = {"期待": float(新期待), "次数": float(int(次数)), "初始期待": float(初始期待)}
    if α is not None:
        维["α"] = float(α)
    账.入流(键 + ":" + str(int(次数)), 源="尺", 题=键, 权=0.0,
            维=维, 关系="差分尺状态", 计量账={"权计量": "差分尺状态；不占答案证据权"})


def 应用差分比较器(账, 问, 命中, 尺):
    """对当前每个候选分别差分，再排序与比较；全部输入齐备才写期待状态。

    得到优先取事件显式`差分得到`或尺里的`得到们`。只有调用方明确允许时，
    才可把旧当前浮点权当观察值适配；它是得到来源，不再直接当答案权。
    """
    出 = [dict(h) for h in (命中 or [])]
    痕 = {"状态": "UNKNOWN", "候选": [], "占比状态": "UNKNOWN",
          "写回": "仅期待、次数、α、初始期待入W_mem；暂时得数只在本轮，不写回事件",
          "口径": "每件：差=得到-期待；暂时=差+重复扣；再按当前候选总和比较"}
    if not isinstance(尺, dict):
        痕["原因"] = "未给差分尺；期待口径与扣形均为空槽"
        return 出, 痕
    期待口径 = str(尺.get("期待口径") or "EMA实验")
    if 期待口径 not in ("EMA实验", "上一回暂时得数"):
        痕["原因"] = "未知期待口径：" + 期待口径
        return 出, 痕
    必给 = ["扣形"] + (["α", "初始期待"] if 期待口径 == "EMA实验" else [])
    缺 = [k for k in 必给 if 尺.get(k) is None]
    if 缺:
        痕["原因"] = "空槽未给：" + "、".join(缺)
        return 出, 痕
    if str(尺.get("扣形")) != "线性实验":
        痕["原因"] = "扣形不是已显式选择的线性实验"
        return 出, 痕
    α = (float(尺.get("α")) if 尺.get("α") is not None else None)
    if α is not None and not math.isfinite(α):
        痕["原因"] = "α必须为有限数"
        return 出, 痕
    初始期待 = float(尺.get("初始期待", 0.0) or 0.0)
    初始期待来源 = str(尺.get("初始期待来源") or
                     ("TA_2026-12-30_新事第一回为0" if 期待口径 == "上一回暂时得数"
                      else "调用方独立显式给"))
    if 初始期待来源 == "LEGACY_WEIGHT":
        痕["原因"] = "初始期待不得从旧当前浮点权偷渡"
        return 出, 痕
    得到们 = 尺.get("得到们") or {}
    事件增量们 = 尺.get("事件增量们") or {}
    计划 = []
    for h in 出:
        句 = str(h.get("句") or h.get("文") or "")
        eid = str(h.get("event_id") or "")
        if 句 in 得到们:
            得到, 来源 = float(得到们[句]), "按文本显式给得到"
        elif eid and eid in 得到们:
            得到, 来源 = float(得到们[eid]), "按event_id显式给得到"
        elif h.get("差分得到") is not None:
            得到 = float(h.get("差分得到"))
            来源 = str(h.get("差分得到来源") or "事件显式差分得到")
        elif bool(尺.get("允许旧权观察适配")):
            得到, 来源 = float(h.get("当前浮点权", 0.0) or 0.0), "旧当前浮点权观察适配（显式允许）"
        else:
            痕["原因"] = "候选没有显式得到，也不许用旧权代写系数：" + 句[:60]
            return [dict(x) for x in (命中 or [])], 痕
        键 = _差分状态键(问, 句)
        旧 = _读差分状态(账, 键) or {}
        次数 = int(旧.get("次数", 0)) + 1
        期待 = float(旧["期待"]) if "期待" in 旧 else 初始期待
        if 期待口径 == "上一回暂时得数":
            差 = 得到 - 期待
            扣 = 重复扣(次数, True, str(尺.get("扣形")))
            暂时 = 差 + 扣
            新期待 = 暂时
        else:
            差, 新期待 = 差分(得到, 期待, α)
            扣 = 重复扣(次数, True, str(尺.get("扣形")))
            暂时 = 差 + 扣
        h["差分得到"] = 得到
        h["差分比较"] = {"得到": 得到, "得到来源": 来源, "期待": 期待,
                         "事件增量": (h.get("事件增量") if h.get("事件增量") is not None
                                      else 事件增量们.get(句, 事件增量们.get(eid))),
                         "差": 差, "扣": 扣, "暂时得数": 暂时,
                         "恒等式误差": 暂时 - 差 - 扣,
                         "新期待": 新期待, "次数": 次数, "α": α,
                         "期待口径": 期待口径,
                         "初始期待来源": 初始期待来源, "状态题": 键,
                         "E8借路": copy.deepcopy(h.get("E8借路"))}
        计划.append((键, 次数, 新期待))
    候选键 = [{"句": str(h.get("句") or h.get("文") or ""),
                "event_id": str(h.get("event_id") or "")} for h in 出]
    for 键, 次数, 新期待 in 计划:
        _写差分状态(账, 键, 次数, 新期待, α, 初始期待)
    比 = 周围占比([(h.get("差分比较") or {}).get("暂时得数", 0.0) for h in 出])
    if 比["状态"] == "READY":
        # 同分按文本，不按进入时的旧权顺序；旧权不得从稳定排序后门回来。
        出.sort(key=lambda h: (-float((h.get("差分比较") or {}).get("暂时得数", 0.0) or 0.0),
                                str(h.get("句") or h.get("文") or "")))
        排序状态 = "READY"
        排序键 = "(-暂时得数, 事件文本)"
    else:
        # 证据可排列，但不构成答案顺序；公开主链见此状态必须报UNKNOWN，不退回旧权。
        出.sort(key=lambda h: str(h.get("句") or h.get("文") or ""))
        排序状态 = "UNKNOWN"
        排序键 = "UNKNOWN_ORDER；文本仅用于陈列证据"
    for h in 出:
        暂时 = float((h.get("差分比较") or {}).get("暂时得数", 0.0) or 0.0)
        h["本轮暂时得数"] = 暂时
        h["差分占比"] = (暂时 / 比["总和"]) if 比["状态"] == "READY" else None
        h["差分比较"] = dict(h["差分比较"], 本轮占比=h["差分占比"])
    痕.update({"状态": 比["状态"], "候选": [copy.deepcopy(h["差分比较"]) for h in 出],
               "占比状态": 比["状态"], "排序状态": 排序状态, "排序键": 排序键,
               "候选键": 候选键, "候选确定": "进入差分前已冻结；本函数不按旧权增删候选",
               "总和": 比["总和"], "n": len(出),
               "α": α, "初始期待": 初始期待, "初始期待来源": 初始期待来源,
               "期待口径": 期待口径,
               "扣形": str(尺.get("扣形"))})
    if 比["状态"] != "READY":
        痕["原因"] = "SUM_NONPOSITIVE：暂时得数总和不为正，排序与组合均UNKNOWN"
    return 出, 痕


def 组合维(问维, 候维们, 当前权们=None, 暂时得数们=None):
    """高维组合 y=Σα_i·v_i。

    旧路径：α∝softmax(维比均值)×当前浮点权。
    差分路径：α＝各事件暂时得数÷当前候选暂时得数总和，不乘旧权、不做softmax；
    总和不为正时α全0并逐项报UNKNOWN，不伪造归一结果。
    """
    候维们 = [v if isinstance(v, dict) else {} for v in (候维们 or [])]
    if not 候维们:
        return {}, []
    键 = set()
    for v in 候维们:
        键 |= set(v)
    if not 键:
        return dict(问维 or {}), []
    相似 = []
    for v in 候维们:
        b = 维比(问维 or {}, v)
        相似.append(sum(b.values()) / len(b) if b else 0.0)
    差分态 = None
    if 暂时得数们 is not None:
        原暂时 = [float(暂时得数们[i]) if i < len(暂时得数们) else 0.0
                  for i in range(len(候维们))]
        比 = 周围占比(原暂时)
        差分态 = 比["状态"]
        α = list(比["占比"]) if 比.get("占比") is not None else [0.0 for _ in 原暂时]
        原权 = list(当前权们 or [])
        到达 = [max(0.0, float(原权[i])) if i < len(原权) else 0.0
                for i in range(len(候维们))]
    else:
        原暂时 = [None] * len(候维们)
        顶 = max(相似)
        if 当前权们 is None:
            到达 = [1.0] * len(候维们)
        else:
            原权 = list(当前权们 or [])
            到达 = [max(0.0, float(原权[i])) if i < len(原权) else 0.0
                    for i in range(len(候维们))]
        exps = [math.exp(s - 顶) * 到达[i] for i, s in enumerate(相似)]
        总 = sum(exps)
        α = ([e / 总 for e in exps] if 总 > 0 else [0.0 for _ in exps])
    y = {}
    for k in sorted(键):
        y[k] = sum(α[i] * float(候维们[i].get(k, 0.0) or 0.0) for i in range(len(候维们)))
    权 = []
    for i, (a, s) in enumerate(zip(α, 相似)):
        行 = {"权重": round(a, 6), "相似": round(s, 6), "当前浮点权": 到达[i]}
        if 暂时得数们 is not None:
            行.update({"暂时得数": 原暂时[i], "差分状态": 差分态})
        权.append(行)
    return {k: round(v, 6) for k, v in y.items()}, 权


def _址箱并列维(事件, 并列式):
    """一维的身份属于“题＋拍”这组并列式，不属于其中某一条子事件。"""
    出 = {}
    for 式 in (并列式 or []):
        try:
            名 = "并列式:%s:%s" % (str(式.get("题") or 事件), str(式.get("拍")))
            出[名] = float(式.get("读数", 0.0) or 0.0)
        except Exception:
            continue
    return 出


class 展开结果(list):
    """兼容旧列表返回，同时携带可复放的成答停止痕迹。"""

    def __init__(self, 行们=(), 痕迹=None):
        super().__init__(行们)
        self.痕迹 = dict(痕迹 or {})


def 自由展开址箱(账, 种子, 问=""):
    """从址箱直接命中的活事件自由展开；成答即停，不设固定 topN。

    并列式子事件、共享分子和共享槽都是既有关系入口。到任一新活事件后，
    再读它自己的全部并列式并继续展开；只以事件已经展开过来断开回路。
    """
    from 点亮 import _可点

    def 可展(a):
        # 原活事件本来就可以与当前问同文；此时输入尚未入账，不能把种子自己排掉。
        return _可点(a)

    待 = []
    梦域 = {str(x.get("dream_id") or "") for x in (种子 or []) if x.get("dream_id")}
    梦候选 = []
    for 梦 in 账.宿主.梦境账:
        if str(梦.get("candidate_id") or "") not in 梦域:
            continue
        for c in (梦.get("推演候选") or []):
            梦候选.append({"event_id": str(c.get("event_id") or c.get("candidate_id") or ""),
                           "文": str(c.get("文") or ""),
                           "parent_event_ids": [str(v) for v in (c.get("parent_event_ids") or [])],
                           "previous_event_id": str(c.get("previous_event_id") or "")})
    for x in (种子 or []):
        for a in 账.取断言(str(x.get("文") or "")):
            if (可展(a) and str(getattr(a, "态", "活") or "活") == "活"
                    and 账.宿主.事件ID(a) == str(x.get("event_id") or "")):
                待.append((a, True, [], dict(x)))
    见过 = set()
    出 = []
    边集 = set()
    停止 = ""
    成答事件 = ""
    成答字符数 = 0

    def 试成答(新文, 新id):
        """直接种子只是入口；首个可答关联真正进入排列，才构成 answer_found。"""
        问维 = {}
        for h in 出:
            if h.get("址箱直接命中"):
                for k, v in (h.get("并列维") or {}).items():
                    问维[k] = float(v)
        组合试, 权试 = 组合维(问维, [h.get("并列维") or {} for h in 出])
        答试, 排列试 = 排列答(出, 权试, 组合试)
        新文 = str(新文 or "")
        参加 = (新文 and 新文 in 答试) or any(
            str(新id) in (x.get("子事件") or []) for x in 排列试)
        return (答试, len(排列试)) if 答试 and 参加 else ("", 0)

    while 待:
        a, 直接, 路径, 原址 = 待.pop(0)
        if not 可展(a) or str(getattr(a, "态", "活") or "活") != "活":
            continue
        event_id = 账.宿主.事件ID(a)
        if event_id in 见过:
            continue
        见过.add(event_id)
        题 = str(getattr(a, "题", "") or "")
        读题 = 账.并列式读数(题)
        并列式 = copy.deepcopy(读题.get("并列式") or [])
        # 子事件也带证据角色；组答时不能只拦候选外壳、又从同拍并列式把检索词带回来。
        for 式 in 并列式:
            for 子 in (式.get("子事件") or []):
                for b in 账.取断言(str(子.get("文") or "")):
                    if 账.宿主.事件ID(b) == str(子.get("event_id") or ""):
                        子["源"] = str(getattr(b, "源", "") or "")
                        子["关系"] = str(getattr(b, "关系", "") or "")
                        break
        并列维 = _址箱并列维(题 or event_id, 并列式)
        当前浮点权 = float(getattr(a, "权", 0.0) or 0.0)
        生拍 = int(getattr(a, "生", 0) or 0)
        到达列名 = "并列式:%s:%s" % (str(题 or event_id), str(生拍))
        到达并列读数 = float(并列维.get(到达列名, 0.0) or 0.0)
        展 = {"event_id": event_id,
              "source_pin": str(原址.get("source_pin") or event_id),
              "原事件链位置": 原址.get("链位置"),
              "并列式": copy.deepcopy(并列式),
              "并列数": len(并列式),
              "并列维": copy.deepcopy(并列维),
              "当前浮点权": 当前浮点权,
              "到达并列读数": 到达并列读数,
              "关联路径": copy.deepcopy(路径),
              "自由展开": True,
              "分解维": {}, "分解源": "待原处分解"}
        出.append({"句": str(a.文), "文": str(a.文),
                   "分": float(原址.get("共享分子", 0) or 0),
                   "层": "址箱原处" if 直接 else "址箱关联",
                   "文件": "记忆账", "源": str(getattr(a, "源", "") or ""),
                   "权": 当前浮点权,
                   "分解维": dict(getattr(a, "维", None) or {}),
                   "并列维": 并列维,
                   "event_id": event_id,
                   "链": str(getattr(a, "链", "") or ""),
                   "父文": str(getattr(a, "父文", "") or ""),
                   "关系": str(getattr(a, "关系", "") or ""),
                   "检索词": str(getattr(a, "检索词", "") or ""),
                   "证据": copy.deepcopy(getattr(a, "证据", None) or []),
                   "source_pin": str(原址.get("source_pin") or event_id),
                   "址箱直接命中": bool(直接),
                   "址箱关联展开": not bool(直接),
                   "关联路径": copy.deepcopy(路径),
                   "当前浮点权": 当前浮点权,
                   "到达并列读数": 到达并列读数,
                   # 自产答可以继续作关联通路，但不能冒充一条独立答案证据。
                   "可答": (str(getattr(a, "源", "") or "") != "助手"
                            and str(getattr(a, "关系", "") or "") not in ("检索词", "外部模型复核")),
                   "原处展开": 展, "truth": "UNKNOWN", "核心正训": False})
        if not 直接 and 出[-1].get("可答"):
            答试, 排列数试 = 试成答(a.文, event_id)
            if 答试:
                停止 = "answer_found"
                成答事件 = event_id
                成答字符数 = len(答试)
                break

        def 续(b, 关系, 凭):
            if not 可展(b) or str(getattr(b, "态", "活") or "活") != "活":
                return
            bid = 账.宿主.事件ID(b)
            边集.add((event_id, bid, 关系, str(凭)))
            if bid in 见过:
                return
            路 = list(路径) + [{"从": event_id, "到": bid, "关系": 关系, "凭": str(凭)}]
            待.append((b, False, 路, {}))

        # 同一事件的每条并列式都是一维；其子事件继续展开自己的事件和关联。
        for 式 in 并列式:
            for 子 in (式.get("子事件") or []):
                for b in 账.取断言(str(子.get("文") or "")):
                    续(b, "并列式子事件", "拍:%s" % str(式.get("拍")))
        for m in sorted(set(账.宿主.分子(str(a.文)))):
            for 文 in sorted(账.含文({m})):
                for b in 账.取断言(文):
                    续(b, "共享分子", m)
        for 槽 in sorted(set(账.抽槽(str(a.文)))):
            for 文 in sorted(账.含槽({槽})):
                for b in 账.取断言(文):
                    续(b, "共享槽", 槽)
        # 完整事件链：跨题、跨拍、内外部子事件仍属于同一事件；只走链倒排，不扫全库。
        链 = str(getattr(a, "链", "") or "")
        if 链 and not (str(getattr(a, "源", "") or "") == "助手"
                       and str(getattr(a, "关系", "") or "") == "作答"):
            # 自产答仍可作共享分子通路，但不许借它把整条旧问答回流成新证据。
            读链 = 账.事件链读数(链)
            for 节点 in 读链.get("节点") or []:
                for b in 账.取断言(str(节点.get("文") or "")):
                    if 账.宿主.事件ID(b) != str(节点.get("event_id") or ""):
                        continue
                    父子 = (str(节点.get("父文") or "") == str(getattr(a, "文", "") or "")
                            or str(getattr(a, "父文", "") or "") == str(节点.get("文") or ""))
                    续(b, "事件链父子" if 父子 else "完整事件链", 链)
        # 梦断言没有进入普通 W 倒排；沿当前梦已有的父子／前后事件关系继续展开。
        for c in 梦候选:
            if event_id not in c["parent_event_ids"] and event_id != c["previous_event_id"]:
                continue
            for b in 账.取断言(c["文"]):
                if 账.宿主.事件ID(b) == c["event_id"]:
                    续(b, "梦弱权关联", "parent/previous")

    # 关联不是只把句子取来：直接事件的并列维沿实际可达关系进入每个候选。
    # 维值＝该并列式当前读数×到达事件的当前浮点权；没有固定权、固定层数或固定维表。
    邻 = {}
    for 源, 到, _关系, _凭 in 边集:
        邻.setdefault(源, set()).add(到)
    直接们 = [h for h in 出 if h.get("址箱直接命中")]
    可达 = {}
    for 种 in 直接们:
        sid = 种["event_id"]
        见 = {sid}
        列 = [sid]
        while 列:
            源 = 列.pop(0)
            for 到 in sorted(邻.get(源, set())):
                if 到 not in 见:
                    见.add(到)
                    列.append(到)
        可达[sid] = 见
    组权 = {}
    for h in 出:
        for 式 in (h.get("原处展开", {}).get("并列式") or []):
            候选名 = [k for k in (h.get("并列维") or {}) if k.endswith(":" + str(式.get("拍")))]
            if not 候选名:
                continue
            名 = 候选名[0]
            组权[名] = sum(float(x.get("当前浮点权", 0.0) or 0.0)
                           for x in (式.get("子事件") or []))
    for h in 出:
        自身维 = {k: float(v) * float(组权.get(k, h.get("当前浮点权", 0.0)) or 0.0)
                  for k, v in (h.get("并列维") or {}).items()}
        展开维 = dict(自身维)
        来源 = []
        for 种 in 直接们:
            sid = 种["event_id"]
            if h["event_id"] not in 可达.get(sid, set()):
                continue
            来源.append(sid)
            for k, v in (种.get("并列维") or {}).items():
                if h["event_id"] == sid:
                    # 直接命中保留自身激活，不再乘一次到达读数。
                    展开维[k] = float(自身维.get(k, 0.0) or 0.0)
                else:
                    展开维[k] = (float(v) * float(h.get("当前浮点权", 0.0) or 0.0)
                                  * float(h.get("到达并列读数", 0.0) or 0.0))
        h["自身维"] = 自身维
        h["展开维"] = 展开维
        h["可达种子"] = 来源
        h["原处展开"]["自身维"] = copy.deepcopy(自身维)
        h["原处展开"]["展开维"] = copy.deepcopy(展开维)
        h["原处展开"]["可达种子"] = list(来源)
    停止 = 停止 or "frontier_empty"
    痕迹 = {"停止": 停止, "成答事件": 成答事件, "成答字符数": 成答字符数,
            "展开事件数": len(出), "访问事件数": len(见过), "未展开前沿": len(待),
            "账内文数": len(账.索引), "固定topN": False,
            "口径": "直接种子只是入口；首个可答关联进入现场排列即 answer_found，剩余前沿不展开"}
    return 展开结果(出, 痕迹)


def 排列答(命中, 组合权, 组合):
    """按组合权排列并列式，并由子事件现场组答；候选整句不是答案模板。"""
    if not 命中 or not 组合权 or not 组合:
        return "", []
    候选 = []
    for i, (h, c) in enumerate(zip(命中, 组合权)):
        try:
            α = float(c.get("权重", 0.0) or 0.0)
        except Exception:
            α = 0.0
        候选.append((i, α, h))
    候选.sort(key=lambda x: (-x[1], x[0]))
    出 = []
    已渲染 = set()
    for 原序, α, h in 候选:
        维项 = []
        式表 = (h.get("原处展开") or {}).get("并列式") or []
        for 式序, 式 in enumerate(式表):
            名们 = [k for k in (h.get("并列维") or {})
                    if k.endswith(":" + str(式.get("拍")))]
            if not 名们:
                continue
            名 = 名们[0]
            if 名 not in 组合:
                continue
            子事件 = [dict(x) for x in (式.get("子事件") or [])
                      if str(x.get("文") or "")
                      and str(x.get("关系") or "") != "检索词"
                      and not (str(x.get("源") or "") == "助手"
                               and str(x.get("关系") or "") == "作答")]
            子事件 = [dict(x, 原序=j) for j, x in enumerate(子事件)]
            # 同一维内部的子式也按各自当前浮点权排列，同权保持原顺序。
            子事件.sort(key=lambda x: (-float(x.get("当前浮点权", 0.0) or 0.0), x["原序"]))
            文们 = [str(x.get("文")) for x in 子事件]
            if not 文们:
                continue
            维值 = float((h.get("自身维") or h.get("并列维") or {}).get(名, 0.0) or 0.0)
            维项.append({"名": 名, "式序": 式序, "强度": α * 维值,
                         "文": "＋".join(文们),
                         "子事件": [str(x.get("event_id") or "") for x in 子事件]})
        维项.sort(key=lambda x: (-x["强度"], x["式序"]))
        for x in 维项:
            if x["名"] in 已渲染:
                continue
            已渲染.add(x["名"])
            出.append({"句": x["文"], "event_id": str(h.get("event_id") or ""),
                       "并列式": x["名"], "子事件": x["子事件"],
                       "原序": 原序, "组合权": α, "维贡献": {x["名"]: x["强度"]}})
    return "；".join(x["句"] for x in 出 if x["句"]), 出


# ======== 窗口态：检索算出来的临时权重，固定下来给这一窗口接着用（判据 DG）========
# 不做第二份账：窗口只是"这一次检索得到的候选句 + 维"的内存副本，掉电即失，可从账重放重建。
_窗口态 = {}
_窗口态锁 = threading.Lock()
# 判据 DT8：每条对话线挂一个「待反馈」——输出之后等反馈，不是说完就完。
_待反馈 = {}


# ======== 判据 DS：主权签名（总司令当次给，签→用→收；不是永久开门）========
# 主权能做的三件事：解／立锁（死锁、契约、命名）、把执行柱收成只读、记下换律的律版。
# 它不能做的：改历史、写记忆账、无痕。历史只能追加「改判」，旧判词永远在。
_主权 = {"id": "", "锁开": {}, "执行柱": "常", "律版": "", "时": ""}
_主权锁 = threading.RLock()


def _律版():
    """当前 Ring0 的律版：四份源式（细胞/环境/事件泵/宿主）的哈希前缀。

    换律必须记前后律版，否则账重放到换律那一拍会自相矛盾。
    """
    h = hashlib.sha256()
    for p in (MOL_TXT, ENV_TXT, PUMP_JSON, ZHOU):
        try:
            with open(p, "rb") as f:
                h.update(f.read())
        except Exception:
            h.update(b"|")
    return h.hexdigest()[:12]


def 主权(动作, 对象="", 寿命="本轮"):
    """签发／回收主权。返回当次签了什么、律版是多少、开了哪几道锁。"""
    with _主权锁:
        动作 = str(动作 or "").strip()
        if 动作 in ("回收", "收回", "撤销"):
            _主权.update({"id": "", "锁开": {}, "执行柱": "常", "时": ""})
            return {"主权": "", "律版": _律版(), "状态": "已回收", "锁开": [], "执行柱": "常"}
        if 动作 == "收回执行柱":
            _主权["执行柱"] = "只读"
        elif 动作 == "解锁":
            _主权["锁开"][str(对象)] = str(寿命 or "本轮")
        elif 动作 == "立锁":
            _主权["锁开"].pop(str(对象), None)
        _主权["id"] = "主权:%s" % hashlib.sha256(
            ("%s|%s|%s" % (动作, 对象, time.time())).encode("utf-8")).hexdigest()[:12]
        _主权["律版"] = _律版()
        _主权["时"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        return {"主权": _主权["id"], "律版": _主权["律版"], "状态": 动作,
                "锁开": list(_主权["锁开"]), "执行柱": _主权["执行柱"],
                "对象": str(对象), "寿命": str(寿命 or "本轮")}


def _主权开(撞锁文):
    """这道锁是否被当次主权打开（只认当次，不认历史）。"""
    with _主权锁:
        for k in _主权["锁开"]:
            if k and (k in 撞锁文 or 撞锁文 in k):
                return True
    return False


def 窗口句(窗口):
    with _窗口态锁:
        return list((_窗口态.get(str(窗口)) or {}).get("句") or [])


def 窗口并(窗口, 句表):
    """把本轮得到的句子并入窗口态；同文不算新句，只加一次权（踩一次）。"""
    if not 窗口:
        return
    with _窗口态锁:
        态 = _窗口态.setdefault(str(窗口), {"句": []})
        旧 = {x["文"]: x for x in 态["句"]}
        for x in 句表 or []:
            文 = str(x.get("文") or "").strip()
            if not 文:
                continue
            if 文 in 旧:
                旧[文]["权"] = float(旧[文].get("权", 1.0) or 1.0) + 1.0
                if not 旧[文].get("维") and (x.get("维") or {}):
                    旧[文]["维"] = dict(x.get("维") or {})
            else:
                项 = {"文": 文, "维": dict(x.get("维") or {}), "权": 1.0}
                态["句"].append(项)
                旧[文] = 项


def _线号(窗口, 文):
    """一条对话线的号：有窗口按窗口，没有按问句指纹。掉电即失，可重建。"""
    if 窗口:
        return "窗:" + str(窗口)
    return "题:" + hashlib.sha256(str(文 or "").strip().encode("utf-8")).hexdigest()[:12]


def _窗权回落(窗口, 账):
    """判据 DT6：窗口里的权是临时的（只有它此刻在场）；工作做完就回落成账里的真权。

    不写第二份账：真权从账的活断言读；窗口只留「临权」一笔原值，回头可查它虚高过多少。
    """
    if not 窗口 or 账 is None:
        return {}
    with _窗口态锁:
        态 = _窗口态.get(str(窗口)) or {}
        句们 = list(态.get("句") or [])
    if not 句们:
        return {}
    真 = {}
    try:
        for a in 账.宿主.缓:
            文 = str(getattr(a, "文", "") or "")
            if 文:
                真[文] = float(getattr(a, "权", 0) or 0)
    except Exception:
        真 = {}
    n = 0
    for x in 句们:
        x["临权"] = round(float(x.get("权", 1.0) or 1.0), 6)
        x["权"] = float(真.get(str(x.get("文")), 0.0))
        n += 1
    return {"条数": n, "说明": "窗口临权已回落，记忆按账里真权"}


def _本轮token(账, 文本们):
    """本轮权计量总量；只有分词资产 READY 时这个数才可命名为真 token。

    UNKNOWN 时沿用显式标记的非空白字符代理，避免旧事件链断流；对外 `本轮token`
    返回 None，不把代理值放进 token 字段。重复送进上下文仍重复计量，不去重。
    """
    n = sum(账.耗量批量(list(文本们 or [])))
    return n if n > 0 else 1.0


def chat_ingest(text, 源="真人", 权=None, 维=None, 题=None, 差分得到=None, 边差分尺=_差分参数省略):
    """单聊入流：省略尺即新差分链；缺得到先走 E8，显式 None／False 尺才是旧对照。"""
    text = str(text or "").strip()
    if not text:
        return {"错误": "入流文本不能为空"}, 400
    try:
        边差分尺 = _内部差分尺(边差分尺)
        账 = _记账()
        旧 = 账.读W(text, 边差分尺=None)  # 只取旧维表作观察，不作公开新权或E8系数
        根得到, 根来源, 借痕 = _补E8得到(账, text, 差分得到, 边差分尺)
        维k = 维 if isinstance(维, dict) and 维 else (旧.get("维表") or None)
        行 = 账.入流(text, 源=str(源 or "真人"),
                    权=(None if 权 is None else float(权)), 维=维k, 题=题,
                    差分得到=根得到, 差分得到来源=根来源, E8借路=借痕)
        w = 账.读W(text, 边差分尺=边差分尺)
        w["本次入流"] = {"拍": 行.get("拍"), "权": 行.get("权"), "时": 行.get("时"),
                         "差分得到": 行.get("差分得到"), "差分得到来源": 行.get("差分得到来源")}
        return {"入流": 行, "账": w, "拍": 行.get("拍"), "E8借路": 借痕,
                "调用": bool(行.get("调用"))}, 200
    except Exception as e:
        return {"错误": "%s: %s" % (type(e).__name__, e)}, 500


# ======== 记忆的边界：只许生长，不许被工具改写 ========
# 账是根：它只能通过 入流 追加，不能被写文件/改代码/执行命令覆盖或删除。
# 这不是新阈值，是"根"的定义——读可以，写/改/删不行。
记忆目录 = os.path.join(DATA, "场域编程")


def _动到记忆(名, 请求):
    """写/改/删类工具若落在记忆目录里就拒；读/列目录不拒。返回原因或空串。"""
    原 = str(请求 or "")
    if 名 in ("读文件", "列目录"):
        return ""
    if 名 == "执行命令":
        for k in ("记忆账", "场域编程"):
            if k in 原:
                return "命令里出现记忆路径"
        return ""
    段 = 原.split("|||")[0].strip()
    if not 段:
        return ""
    p = 段 if os.path.isabs(段) else os.path.join(DATA, 段)
    try:
        p = os.path.realpath(p)
        根 = os.path.realpath(记忆目录)
    except Exception:
        return ""
    if p == 根 or p.startswith(根 + os.sep):
        return "目标是记忆目录 %s" % 根
    # 判据 DW：换皮也要拦——不只看目录，凡是记忆账本体（任何路径下的 记忆账*.jsonl）都不许写。
    if "记忆账" in os.path.basename(p) or "场域编程" in 段.replace(os.sep, "/"):
        return "目标是记忆账本体 %s" % p
    return ""


def _记忆提案(账, 名, 请求):
    """判据 DL：改记忆不是"拦不拦"，是"提案 → 法院裁定"。

    对应内核的走邮箱：提案先入账（这就是邮箱页），入流自带源与拍号（就是令牌与序号）；
    法院照判据 CZ 裁定——`契约:记忆` 属锁题，任何提案都覆盖不了，直接否决。
    返回 (准, 原因)。
    """
    目标 = str(请求 or "").split("|||")[0].strip()
    因 = _动到记忆(名, 请求)
    try:
        账.入流("提案：%s %s" % (名, 目标), 源="提案",
                题="提案:工具:" + str(名))
    except Exception:
        pass
    if not 因:
        return True, ""
    try:
        账.入流("法院否决：%s——记忆是根，只能生长不能改写" % 因,
                源="法院", 极=-1, 题="契约:记忆")
    except Exception:
        pass
    return False, "记忆是根，只能生长不能改写（%s）" % 因


def _判词(账, 庭, 对象, 判, 依据="", 权=None, 冲突=None, 待写=None):
    """判据 DM：一条判词 = 一个独立事件（不跨庭合并、不合成总分）。

    对应《数学骨架》J=(court,object,verdict,evidence,weight,conflicts,time,trace)：
    庭→源，对象/判→文，依据→文内，权→权，时间/留痕→入流自带的拍号与签名。
    判据 DP：对话轮里先排进 `待写`，轮末按 本轮token 统一算占比权再落账。
    """
    文 = "判词[%s]：%s → %s" % (庭, 对象, 判)
    if 依据:
        文 += "｜依据：" + 依据
    if 冲突:
        文 += "｜冲突：" + 冲突
    if 待写 is not None:
        待写.append({"文": 文, "源": "法院:" + str(庭),
                     "题": "判词:%s:%s" % (庭, 对象),
                     "权": (None if 权 is None else float(权))})
        return None
    try:
        return 账.入流(文, 源="法院:" + str(庭),
                      权=(None if 权 is None else float(权)),
                      题="判词:%s:%s" % (庭, 对象))
    except Exception:
        return None


def _可回证(名, 请求):
    """本轮当场能不能把证据读回来：可回证＝现在读得到，改动可审计、可回滚。

    执行命令的退出码与输出就是这一轮的证据，所以算可回证；
    写文件也一样——写下去当场读得回，写坏了当场能看见。
    """
    段 = str(请求 or "").split("|||")[0].strip()
    if 名 in ("执行命令", "写文件"):
        return True
    if not 段:
        return False
    p = 段 if os.path.isabs(段) else os.path.join(DATA, 段)
    if 名 == "列目录":
        return os.path.isdir(p)
    if 名 in ("读文件", "改代码"):
        return os.path.isfile(p)
    return False


def _已存在(名, 请求):
    """目标本体在不在（不是「父目录在」）：事实庭只对它判「会不会改已有事实」。"""
    段 = str(请求 or "").split("|||")[0].strip()
    if 名 == "执行命令" or not 段:
        return False
    p = 段 if os.path.isabs(段) else os.path.join(DATA, 段)
    if 名 == "列目录":
        return os.path.isdir(p)
    return os.path.isfile(p)


def _分案(名, 目标, 动记, 删史, 回证, 已在):
    """判据 DM2：按事件管辖分案——无管辖的庭不参与，UNKNOWN／补证不许被当成准或否。

    - 现实庭：凡碰到外部现实（文件/目录/命令）都有管辖——可回证→准，不可回证→补证，
      会删历史→补证（生死存废交大法院）。
    - 事实庭：只对「会改已有事实」的行动有管辖（写/改/删类）；读、列目录不管辖。
    - 知识庭：只对目标落在知识库（分子链库/榜样原件/教材）时有管辖；写它→否，读它→准。
    - 无意识庭：只对机械执行（执行命令）有管辖：执行柱只执行、不裁外部事实 → 准。
    - 情绪庭：只对带情感标记的问句有管辖；工具对象不带情感，不管辖（不投准也不投否）。
    - 显著性庭：对象就是本轮点名的那个 → 准。
    """
    表 = []
    在库 = any(k in 目标.replace(os.sep, "/") for k in ("分子链库", "榜样原件", "教材"))
    表.append(("现实", "补证" if 删史 else ("准" if 回证 else "补证"),
              "会删历史，须报大法院" if 删史 else ("本轮可回证" if 回证 else "本轮取不回证据")))
    if 名 in ("写文件", "改代码") or (名 == "执行命令" and 删史):
        表.append(("事实", "否" if (动记 or 已在 or 删史) else "准",
                  动记 or ("会改已有事实：%s 已存在" % 目标 if 已在 else
                          ("会删历史" if 删史 else "新增，不动已有事实"))))
    if 在库:
        表.append(("知识", "否" if 名 in ("写文件", "改代码") else "准",
                  "会改知识库" if 名 in ("写文件", "改代码") else "只读知识库"))
    if 名 == "执行命令":
        表.append(("无意识", "准", "机械执行，不裁外部事实"))
    表.append(("显著性", "准", "对象是本轮点名的那个"))
    return 表


def _许可在效(账, 许可):
    """判据 DW2：许可只在「签发后、回收前」这一段有效——寿命是行动期间，不是永久权。

    不设时钟、不设有效期常数：回收事件本身就是过期。
    查不到签发事件、或已出回收事件 → 不可用。
    """
    if not 许可 or 账 is None:
        return False
    try:
        if not 账.按题取活("permit:%s" % 许可):
            return False
        return not bool(账.按题取活("permit_revoke:%s" % 许可))
    except Exception:
        return False


def _执行闸(判词们):
    """判据 DM：多庭判词 → 执行闸。任一庭否决就停；没有判词就不执行。

    判据 DM2：上诉到临时大法院的，只认大法院的判词（相撞由它裁），
    下面各庭不再各说各话；大法院判准才放行。
    返回 (放行?, 原因)。放行不吞候选：被否决的那一步照样留在账里。
    """
    判词们 = list(判词们 or [])
    if not 判词们:
        return False, "没有判词，不得执行"
    上诉 = [(判, 因) for 庭, 判, 因 in 判词们 if 庭 == "临时大法院"]
    if 上诉:
        判, 因 = 上诉[-1]
        if 判 == "准":
            return True, ""
        return False, "临时大法院 %s：%s" % (判, 因 or "—")
    for 庭, 判, 因 in 判词们:
        if 判 in ("否", "补证", "UNKNOWN"):
            return False, "%s %s：%s" % (庭, 判, 因 or "—")
    return True, ""


def _多巴胺奖励(账, 题, 旧似, 新似, 有证, 待写=None, 候选=None):
    """判据 DN：多巴胺只奖"误差消解 + 有外部证据"，不奖"自己说学会了"。

    r = Q×ΔE（《类多巴胺内驱公式包》里 α/β/γ 未定，故只取误差项，不编系数）；
    ΔE 不可测就 UNKNOWN、不打分，绝不当 0。同题无新证据 → Q=0 → r=0（不刷奖励）。
    判据 DP：对话轮里先排进 `待写`，轮末按 本轮token 统一算占比权再落账。
    判据 DY：r≠0 时按候选各记一条 `奖励句:<题>|<句签>`，把这一轮的结果归到具体那条候选上，
    下一轮它的「结果」工作维就不是 0——不新建表，就在同一份账里多一个视图。
    """
    def _排(文, 维, 题名=None):
        d = {"文": 文, "源": "多巴胺", "题": 题名 or ("奖励:" + str(题)), "维": 维}
        if 待写 is not None:
            待写.append(d)
            return
        try:
            账.入流(文, 源="多巴胺", 维=维, 题=d["题"])
        except Exception:
            pass

    if 旧似 is None or 新似 is None:
        # UNKNOWN 也要入账：它是"这轮没法打分"的凭证，不是没发生。
        # 不入账就查不到为什么这轮没奖励，也没法在下一轮找回锚点。
        _排("奖励：UNKNOWN｜ΔE 不可测（缺前/后可比的同一题证据）", {"Q": 0.0})
        return None, "ΔE 不可测（缺前/后同一题的可比证据）→ UNKNOWN，不打分"
    ΔE = float(新似) - float(旧似)
    Q = 1 if 有证 else 0
    r = Q * ΔE
    if r == 0 and not 有证 and ΔE == 0:
        # 同一答、无外部证据：这轮没有变化，不是事件（DF2：记忆接管轮不新增行）
        return r, "同一答且无新证据：不落奖励事件"
    _排("奖励：r=%+.4f｜ΔE=%+.4f｜Q=%d" % (r, ΔE, Q),
        {"r": r, "ΔE": ΔE, "相似": float(新似), "Q": float(Q)})
    if r != 0:
        # 判据 DY：结果按候选归位——这一轮是这几条候选拼出来的答，奖励就记在它们名下。
        for 句 in (候选 or []):
            句 = str(句 or "")
            if not 句.strip():
                continue
            _排("奖励句：r=%+.4f｜%s" % (r, 句[:60]),
                {"r": r, "ΔE": ΔE, "Q": float(Q)},
                题="奖励句:%s|%s" % (题, sha16(句)[:8]))
    return r, ("" if Q else "无外部证据，Q=0：自己说学会了不算")


def _均(d):
    出 = [float(v) for v in (d or {}).values()]
    return (sum(出) / len(出)) if 出 else None


def 相撞(候选维们, 问维):
    """判据 DO：两条候选都贴着问、彼此却贴着不同地方——"苹果（水果/手机）"。

    只比大小，不设阈值：彼此相似（取两边较小者）严格小于两者对问相似的最小值，就算相撞。
    相撞不是错误，是"还没收敛"——不猜、不拼接，留并列待证。
    """
    候选维们 = [v for v in (候选维们 or []) if isinstance(v, dict) and v]
    for i in range(len(候选维们)):
        for j in range(i + 1, len(候选维们)):
            vi, vj = 候选维们[i], 候选维们[j]
            键 = set(vi) | set(vj)
            if not 键 or not 问维:
                continue
            # 三个相似必须算在同一个键集上（两候选的并集），否则"对问"按问维数取均值、
            # "彼此"按并集取均值，两个均值量纲不同，比出来就是假的。
            def _对(k, v):
                return 1.0 - min(1.0, abs(float(问维.get(k, 0) or 0) - float(v.get(k, 0) or 0)))
            ai = sum(_对(k, vi) for k in 键) / len(键)
            aj = sum(_对(k, vj) for k in 键) / len(键)
            ij = sum(1.0 - min(1.0, abs(float(vi.get(k, 0) or 0) - float(vj.get(k, 0) or 0)))
                     for k in 键) / len(键)
            if ij < min(ai, aj):
                return True, {"对问": [round(ai, 6), round(aj, 6)],
                              "彼此": round(ij, 6), "候选": [i, j]}
    return False, {}


def _自主补证(账, 问, 链=None, 父文="", 根维=None, 差分尺=None,
              根差分得到=None, 根差分得到来源=None, 根E8痕=None):
    """只读搜索把“检索词＋外部结果＋来源”写进当前完整事件链。

    检索词与对应结果同题、同拍，形成一组并列式；它再通过链身份接回当前根事件。
    结果仍只进 W_mem，不冒充核心正训或已核实事实。
    """
    if 账 is None or not str(问 or "").strip():
        return {}
    try:
        import 外接器 as _外接
        有 = {d["名"]: d for d in _外接.列表()}
    except Exception:
        return {}
    问 = str(问).strip()
    链 = str(链 or ("CHAIN-" + hashlib.sha256((问 + "|" + str(time.time_ns())).encode("utf-8")).hexdigest()[:16]))
    父文 = str(父文 or 问)
    for 名 in ("搜索",):
        d = 有.get(名)
        if not d or not d.get("开"):
            continue
        try:
            结, 因 = _外接.调用(名, 问, {"开": True})
        except Exception as e:
            结, 因 = None, "%s: %s" % (type(e).__name__, e)
        if not 结:
            continue
        句们 = [s for s in _切句(结.get("文")) if str(s).strip()]
        if not 句们:
            continue
        题 = "检索:" + 问
        词文 = 句们[0]
        批 = []
        # 检索词不能挂在空气上：当前链还没有问句根，就把真实问句根同批先立下。
        if not any(str(getattr(a, "文", "") or "") == 父文
                   and str(getattr(a, "链", "") or "") == 链 for a in 账.取断言(父文)):
            批.append({"文": 父文, "源": "真人", "题": 账.自动题(父文),
                       "维": copy.deepcopy(根维 or {}), "根": True, "关系": "根", "原件": 父文,
                       "差分得到": 根差分得到, "差分得到来源": 根差分得到来源,
                       "E8借路": 根E8痕})
        批.append({"文": 词文, "源": 名, "题": 题, "父文": 父文,
                   "关系": "检索词", "检索词": 问, "证据": 结.get("证据") or []})
        证据 = list(结.get("证据") or [])
        for i, s in enumerate(句们[1:]):
            项 = {"文": s, "源": 名, "题": 题, "父文": 词文,
                  "关系": "检索结果", "检索词": 问,
                  "证据": ([证据[i]] if i < len(证据) else [])}
            if isinstance(差分尺, dict) and 差分尺.get("记忆边差分"):
                得到们 = 差分尺.get("得到们") or {}
                if s in 得到们:
                    项["差分得到"] = float(得到们[s])
                elif s.rstrip("。") in 得到们:
                    项["差分得到"] = float(得到们[s.rstrip("。")])
            批.append(项)
        r = 账.入流并列式(词文, 批, 源=名, 链=链)
        return {"名": 名, "句": int(r.get("条数") or 0), "文": str(结.get("文") or ""),
                "说明": 因 or "", "链": 链, "检索词": 问,
                "事件链": 账.事件链读数(链)}
    return {}


def _显式全扫(body):
    """判据 DU2：全扫只有「当次显式要」才开。

    只认请求体里写明的 g／允许全扫／全扫；真值取 1/true/是/on/yes，其余一律当关。
    返回 (开?, 原始值)；原值为 None＝请求体没提这件事（缺省＝关）。
    """
    for k in ("g", "允许全扫", "全扫"):
        if isinstance(body, dict) and k in body:
            v = body.get(k)
            if isinstance(v, bool):
                return v, v
            return str(v).strip().lower() in ("1", "true", "是", "on", "yes"), v
    return False, None


def chat_query(text, 临时材料=None, 窗口=None, 允许全扫=False, 模式="自动", 深度=None, 差分尺=_差分参数省略,
               根差分得到=None):
    """整包返回：连续弱权梦投影优先；未命中再点亮／记忆联想／分子链库。

    梦投影命中时沿地址回到原活事件，在原节点重新分解并展开并列式，再进入既有裁答和组合；
    不直接拼接原链，不执行普通联想或全库扫描。

    判据 DU2：全量检索默认不存在——`允许全扫=False` 是真正的默认。
    只有总司令当次显式强制（HTTP 请求体 g=1／允许全扫=true）才回退全库检索，且如实标 `点亮.全扫=True`。

    判据 DT3：模式是总司令给的边界，只有两档——
      「自动」＝灯里没答案就自己选只读工具补证（不问人）；
      「手动」＝只认话里点名的工具，模型不自作主张。

    判据 DT4：深度也是当次给的——「快」= 只点种子层；数字 = 最多传几层；不给 = 传到收束／前沿空。
    深浅只影响传多远，不改「先给当先事态」的顺序，也不设固定层数常数。
    """
    text = str(text or "")
    差分尺 = _内部差分尺(差分尺)
    临时材料 = 临时材料 if isinstance(临时材料, list) else []
    # 判据 DT4：深度只认当次给的三档——「快」/数字/不给（传到收束或前沿空）。
    if str(深度 or "").strip() in ("快", "快答", "fast"):
        最多层 = 0
    elif 深度 in (None, "", "深", "深想"):
        最多层 = None
    else:
        try:
            最多层 = int(深度)
        except Exception:
            最多层 = None
    if not text.strip() and not 临时材料:
        return {"答": "…", "命": [], "层": []}, 200
    try:
        mr = _load_mr()
        # 判据 DB：先分解后判断——入口先分解出维表，再检索/比维；分解空才回落旧维表。
        分解维 = {}
        分解源 = ""
        账 = None
        题轮 = None                                  # 判据 DE2：本轮问的题，答要跟它同题
        事件链 = ""                                  # 本轮完整事件：问、答、检索词、外部结果同链
        动作 = []                                    # 判据 DH：先说再做——把动作摆到明面上
        问W = {}
        联想 = []
        联想痕 = {"搜索路径": "未执行", "扫描数": 0}
        投影 = {"命中": False, "投影命中": False, "全扫": False,
                "全库扫描数": 0, "普通联想扫描数": 0, "原记忆": [], "梦链": []}
        回忆 = []
        原地展开 = []
        账状态 = {}
        待写 = []                                    # 判据 DP：本轮入流先排队，轮末按 本轮token 统一算占比权再落账
        本轮token = 0.0                              # 内部计量值；是否真 token 由 token状态 判定
        检索预算 = {"状态": "未执行", "预算": None, "固定topN": False}
        根差分得到来源 = "事件显式差分得到" if 根差分得到 is not None else ""
        根E8痕 = None
        差分痕 = {"状态": "OFF", "说明": "未启用差分；旧权兼容主链不变"}
        边差分启用 = bool(isinstance(差分尺, dict) and 差分尺.get("记忆边差分"))
        旧维表 = {}
        先前已问 = False
        先前复问 = 0
        # 判据 DT9：追查要总司令点头——一句同意，就把上一轮的答当问，回到「问」这一环。
        _线 = _线号(窗口, text.strip())
        _前轮 = _待反馈.get(_线) or {}
        if (text.strip() in ("继续", "continue", "接着", "往下", "追", "继续追查", "再来")
                and _前轮.get("下一问")):
            动作.append({"说": "总司令同意，接着追上一轮的答：%s" % str(_前轮["下一问"])[:30],
                         "做": "同意续查"})
            text = str(_前轮["下一问"])
            _线 = _线号(窗口, text.strip())
        # 判据 DT10：说「不对／再来」不是重问，是改路——上一轮那条先放一边，换一条支得住的。
        _否了 = ""
        if (text.strip() in ("不对", "不是", "错了", "错", "再来", "换个", "再想", "重来", "不合适")
                and (_前轮.get("下一问") or _前轮.get("答"))):
            _否了 = str(_前轮.get("答") or _前轮.get("下一问"))
            text = str(_前轮.get("下一问") or _前轮.get("答"))
            动作.append({"说": "总司令说不对：上一轮那条先放一边，换一条支得住的",
                         "做": "反馈改路"})
            _线 = _线号(窗口, text.strip())
        if text.strip():
            try:
                账 = _记账()
                分解维, 分解源 = _先分解(text)
                旧 = 账.读W(text.strip(), 边差分尺=None)  # 旧维表观察口，不作新权
                根差分得到, 根差分得到来源, 根E8痕 = _补E8得到(
                    账, text.strip(), 根差分得到, 差分尺)
                旧维表 = 旧.get("维表") or {}
                题轮 = 账.自动题(text.strip())           # 同文同题（DE2：答要跟它同题）
                # 在任何本轮写入之前取复问态；自动补证提前立根不算“上一轮已问”。
                先前已问 = 账.已问(text.strip(), 题=题轮)
                先前复问 = 账.复问(text.strip(), 题=题轮)
                事件链 = "CHAIN-" + hashlib.sha256(
                    (text.strip() + "|" + str(time.time_ns())).encode("utf-8")).hexdigest()[:16]
                # 弱权梦链是醒时投影的近路：命中后回原事件展开，不再普通联想或全库扫描。
                投影 = 账.投影(text.strip())
                if 投影.get("命中"):
                    联想痕 = {"搜索路径": "址箱直达原事件，普通联想未执行", "扫描数": 0,
                              "索引总数": len(账.索引), "遍历全索引": False,
                              "候选数": 0, "返回数": 0}
                    动作.append({"说": "当前问题碰到址箱，回原事件分解和展开，不再全找", "做": "址箱触发"})
                else:
                    联想, 联想痕 = 账.联想留痕(text.strip())
                待写.append({"文": text.strip(), "源": "真人", "题": 题轮,
                             "维": (分解维 or 旧.get("维表") or None),
                             "链": 事件链, "根": True, "关系": "根", "原件": text.strip(),
                             "差分得到": 根差分得到, "差分得到来源": 根差分得到来源,
                             "E8借路": 根E8痕})
            except Exception as e:
                账 = None
                问W = {"错误": "%s: %s" % (type(e).__name__, e)}
            if 投影.get("命中"):
                回忆 = [{"句": x.get("文", ""), "文": x.get("文", ""),
                         "层": "梦投影", "文件": "记忆账", "权": x.get("原事件权", 0),
                         "投影权": x.get("投影权", 0), "源": x.get("源", ""),
                         "拍": x.get("拍"), "event_id": x.get("event_id"),
                         "source_pin": x.get("source_pin"), "dream_id": x.get("dream_id"),
                         "trace_id": x.get("trace_id"), "链位置": x.get("链位置"),
                         "直接命中": x.get("直接命中"), "共享对": x.get("共享对", 0),
                         "共享分子": x.get("共享分子", 0), "最强对权": x.get("最强对权", 0),
                         "投影源": "梦／虚", "truth": "UNKNOWN",
                         "verification_status": "UNKNOWN", "核心正训": False}
                        for x in 投影.get("原记忆", []) if x.get("文")]
            else:
                回忆 = [{"句": x.get("文", ""), "文": x.get("文", ""),
                         "层": "记忆账", "文件": "记忆账", "权": x.get("最强对权", 0),
                         "源": x.get("源", ""), "拍": x.get("拍"),
                         "共享对": x.get("共享对", 0), "共享分子": x.get("共享分子", 0),
                         "最强对权": x.get("最强对权", 0)}
                        for x in 联想 if x.get("文")]
        # 判据 DI：对话里能直接动手——读/写/改/列目录/执行命令
        工具令 = None
        工具表 = (("读文件", "我先看看这个文件"),
                  ("写文件", "我先写进去"),
                  ("改代码", "我先改这个文件"),
                  ("列目录", "我先看看目录里有什么"),
                  ("执行命令", "我先跑一下这条命令"))
        for 名, 说 in 工具表:
            for 冒 in ("：", ":"):
                if text.strip().startswith(名 + 冒):
                    工具令 = (名, text.strip()[len(名) + len(冒):].strip(), 说)
                    break
            if 工具令:
                break
        工具文 = ""
        判词们 = []
        许可记 = {}
        if 工具令:
            动作.append({"说": "%s：%s" % (工具令[2], 工具令[1][:60]), "做": 工具令[0]})
            # 判据 CZ：死锁/契约/命名是底层闸——工具碰到锁断言就不动手，高维权也覆盖不了。
            撞锁 = ""
            try:
                目标 = str(工具令[1]).split("|||")[0].strip()   # 只看操作对象，不看内容
                for a in (账.锁断言() if 账 else []):
                    if 目标 and (目标 in str(a.get("文") or "") or
                               目标 in str(a.get("题") or "")):
                        撞锁 = str(a.get("文") or a.get("题") or "")
                        break
            except Exception:
                撞锁 = ""
            动记 = _动到记忆(工具令[0], 工具令[1])
            目标 = str(工具令[1]).split("|||")[0].strip()
            许可 = None
            if 账:
                # 判据 DM2：工具行动也走分案器——按事件管辖出判词，不再是固定的六庭元组。
                # 无管辖的庭不参与（不投准也不投否）；判词相撞或涉生死存废才上诉临时大法院。
                # 执行柱不属于法院，只执行、无判词权（判据 DW：不写判词）。
                命令 = str(工具令[1]) if 工具令[0] == "执行命令" else ""
                删史 = any(k in 命令 for k in ("rm ", "rm -", "del ", "truncate"))
                回证 = _可回证(工具令[0], 工具令[1])
                已在 = _已存在(工具令[0], 工具令[1])
                for 庭, 判, 因 in _分案(工具令[0], 目标, 动记, 删史, 回证, 已在):
                    _判词(账, 庭, 目标, 判, 依据=因, 待写=待写)
                    判词们.append((庭, 判, 因))
                有否 = any(p == "否" for _, p, _ in 判词们)
                if 删史 or 有否:
                    # 判据 DW：判决五态 准／否／补证（UNKNOWN 留给无证据的庭）。
                    # 大法院不是橡皮章：删历史一律否；记忆是根（契约锁）不可上诉；
                    # 相撞但目标可回证（本轮读得回现内容、改动可审计）才判准并签临时许可。
                    if 删史:
                        判, 因 = "否", "生死存废级：会删历史"
                    elif 动记:
                        判, 因 = "否", "记忆是根（契约锁），不可上诉"
                    elif 回证:
                        判, 因 = "准", "跨庭相撞，但目标可回证：现内容读得回，改动可审计"
                    else:
                        判, 因 = "补证", "跨庭相撞且目标不可回证，缺证据不放行"
                    _判词(账, "临时大法院", 目标, 判, 依据=因, 待写=待写)
                    判词们.append(("临时大法院", 判, 因))
                    if 判 == "准":
                        许可 = "P%d-%d" % (int(账.宿主.机.拍), int(time.time()) % 100000)
                        待写.append({"文": "许可[%s]：%s → 准｜范围：本次%s｜寿命：行动结束即回收"
                                          % (许可, 目标, 工具令[0]),
                                     "源": "法院:临时大法院", "题": "permit:%s" % 许可})
                        许可记 = {"id": 许可, "范围": "本次" + 工具令[0],
                                "对象": 目标, "状态": "已签发"}
            放行, 闸因 = _执行闸(判词们)
            if not 放行:
                工具文 = "执行闸拦下：%s" % (闸因 or "没有判词")
                动作.append({"说": "多庭判词未放行，停手", "做": "执行闸"})
            elif 撞锁 and not _主权开(撞锁):
                工具文 = "这道题被锁着，不动：%s" % 撞锁
                动作.append({"说": "碰到锁断言，停手", "做": "锁闸"})
            else:
                if _主权["执行柱"] == "只读" and 工具令[0] in ("写文件", "改代码", "执行命令"):
                    工具文 = "执行柱已被主权收回（只读），不动手"
                    动作.append({"说": "执行柱在只读，停手", "做": "主权"})
                    结, 因 = None, "只读"
                else:
                    try:
                        import 外接器 as _外接
                        结, 因 = _外接.调用(工具令[0], 工具令[1], {"开": True, "目录": DATA})
                        if 结:
                            工具文 = str(结.get("文") or "")
                            for s in _切句(工具文):
                                待写.append({"文": s, "源": 工具令[0],
                                             "题": "工具:" + 工具令[0], "链": 事件链,
                                             "父文": text.strip(), "关系": "外部工具结果",
                                             "检索词": (工具令[1] if 工具令[0] == "搜索" else ""),
                                             "证据": (结.get("证据") or [])})
                        if 许可记:
                            许可记["状态"] = "用毕待回收" if 结 else "调用未成待回收"
                    except Exception as e:
                        结, 因 = None, ("%s: %s" % (type(e).__name__, e))
                        工具文 = "工具没跑成：%s" % e
                        if 许可记:
                            许可记["状态"] = "在途中止待回收"
                # 判据 DW：许可寿命＝行动结束即回收（不是定时器，也不是永久权）。
                if 许可 and 账:
                    待写.append({"文": "许可回收[%s]：行动已结束" % 许可,
                                 "源": "法院:临时大法院", "题": "permit_revoke:%s" % 许可})
                    许可记["状态"] = "已回收"

        网页命中 = []
        if 临时材料:
            网页命中 = mr.临时材料检索(text.strip(), 临时材料, top=4)
        命中 = []
        # 址箱只负责点亮原活事件；随后沿并列式子事件、共享分子和共享槽自由递归。
        # 每到一个新事件就现场展开它的全部并列式，不预定维表、层数或展开条数。
        if 投影.get("命中") and 账:
            种子 = [x for x in 投影.get("原记忆", []) if x.get("直接命中")]
            命中 = 自由展开址箱(账, 种子, 问=text.strip())
            展开痕 = getattr(命中, "痕迹", {})
            原地展开 = [h["原处展开"] for h in 命中]
            投影["原地展开"] = 原地展开
            投影["自由关联展开"] = dict(展开痕, **{
                "直接事件": [h["event_id"] for h in 命中 if h.get("址箱直接命中")],
                "关联事件": [h["event_id"] for h in 命中 if h.get("址箱关联展开")],
                "展开事件数": len(命中),
                "停止": 展开痕.get("停止", "UNKNOWN"),
                "固定层数": False, "固定维表": False, "固定展开条数": False})
            动作.append({"说": "址箱点亮后沿并列式子事件、共享分子与槽自由展开，再受裁答",
                         "做": "址箱自由关联展开", "展开数": len(原地展开)})
        层 = []
        并列待证 = False
        自主 = {}   # 判据 DT2：本轮自主借工具的记录（窗口态/记忆直答等分支也要有初值）
        临权回落 = {}   # 判据 DT6：本轮窗口临权回落的记录
        自问 = {"轮": 0, "问们": [], "临权": 0.0, "新增": 0}   # 判据 DT9：答当问的回路
        # 判据 DF：记忆优先——账里有同题的现行答，就直接用，不再从静态库检索一遍。
        # 这才是"长大"：第一次靠检索，往后靠想起；被更强的同题断言覆盖后自动换成新的。
        题答 = (题轮 + "|答") if 题轮 else None
        记答 = []
        # 带材料时以材料为准：新证据优先于旧记忆，不然刚拖进来的文件会被旧答盖掉。
        if 题答 and not 临时材料 and not 工具令:
            try:
                记答 = 账.按题取活(题答) if 账 else []
            except Exception:
                记答 = []
        if 记答:
            动作.append({"说": "我先看看账里有没有这题——有，直接用它", "做": "按题取活"})
        elif (text.strip() and not 投影.get("命中") and not text.strip().startswith(
                tuple(n + m for n in ("读文件", "写文件", "改代码", "列目录", "执行命令")
                      for m in ("：", ":")))):
            动作.append({"说": "我先看看账里有没有这题——没有，去知识库找", "做": "准备检索"})
        窗句 = 窗口句(窗口) if 窗口 else []
        窗命中 = False
        点 = None
        if text.strip() and not 记答 and not 工具令 and not 投影.get("命中"):
            if 窗句:
                # 判据 DG：这一窗口已经有过检索，临时权重就在手边——不再全文检索，
                # 直接在窗口里选（每句的维就是那一列，权重由维比现算）。
                窗命中 = True
                动作.append({"说": "这个窗口刚才看过，不再全文检索", "做": "窗口态"})
                命中 = [{"句": x["文"], "分": 0, "层": "窗口",
                         "分解维": dict(x.get("维") or {})} for x in 窗句]
            else:
                # 判据 DU：先点亮——从输入种子出发，沿共享分子传，有答案即停；
                # 灯里没有才回退全库检索（回退要显式允许，且返回里标 full_scan）。
                try:
                    import 点亮 as _点
                    点 = _点.点亮(账, text.strip(), 最多层=最多层) if 账 else None
                except Exception:
                    点 = None
                # 判据 DT2：灯里没答案，就自己借只读工具补证，再用新词点一次（回访）。
                # 回访的种子是「问句＋工具带回来的文」——工具结果本身就是这次的新输入。
                自主 = {}
                if 模式 != "手动" and 点 and not 点.get("激活") and 点.get("停止") in ("conflict", "no_seed", "frontier_empty"):
                    自主 = _自主补证(账, text.strip(), 链=事件链, 父文=text.strip(),
                                     根维=(分解维 or 旧维表 or {}), 差分尺=差分尺,
                                     根差分得到=根差分得到,
                                     根差分得到来源=根差分得到来源, 根E8痕=根E8痕)
                    if 自主.get("名"):
                        点 = _点.点亮(账, text.strip() + "\n" + 自主.get("文", ""), 最多层=最多层)
                        动作.append({"说": "灯里没答案，我借只读工具「%s」补证（%d 句入账），再用新词点一次"
                                          % (自主["名"], 自主.get("句", 0)), "做": "自主工具"})
                # 判据 DT9：答可以当下一问，但「继续追查」要总司令点头——
                # 这里不自动往下走，只在下面报出临权与下一问，等一句同意才追。
                if 点 and 点.get("激活"):
                    动作.append({"说": "从输入点亮 %d 条，传了 %d 层，%s"
                                      % (len(点["激活"]), 点["层"], 点["停止"]), "做": "点亮"})
                    活表 = {str(a.文): a for a in 账.宿主.缓}
                    命中 = [{"句": w, "分": 0, "层": "点亮%d" % 点["层"],
                             "分解维": dict(getattr(活表.get(w), "维", None) or {})}
                            for w in 点["激活"] if w != text.strip()]  # 当前问句不是自己的答案候选
                elif 点 and 点.get("停止") in ("conflict", "no_seed") and not 允许全扫:
                    动作.append({"说": "灯里没有答案（%s），不扫全库" % 点.get("停止"), "做": "未点亮"})
                    命中 = []
                else:
                    # 判据 EB：取几条不由常数定——预算＝账里碰得到这个输入的活断言条数。
                    # 「点亮多少你说了不算，法院说了算」：账里有多少条与问共享分子就取多少条来受裁。
                    检索预算 = _候选预算明细(账, text.strip(), 资源许可=允许全扫)
                    r = mr.天花板检索(text.strip(), os.path.join(DATA, "分子链库"),
                                      top=检索预算["预算"])
                    检索预算["检索候选数"] = int(r.get("候选数") or 0)
                    检索预算["检索返回数"] = len(r.get("命中") or [])
                    命中 = r.get("命中", [])
                    层 = r.get("层", [])
                    if 点 is not None:
                        点["全扫"] = True
        # 判据 DT9：临权＝此刻在场的句数（窗口＋本轮命中）。够就说明还能再追，
        # 但追不追由总司令点头——不自动往下走。
        临权 = float(len(窗口句(窗口)) + len(命中 or [])) if 窗口 else 0.0
        自问 = {"临权": 临权, "可追": bool(临权 > 0), "下一问": ""}
        改路 = {}   # 判据 DT10：被否之后换到了哪条
        # 判据 DY：上一轮这一题挣到的 r 按候选归位，落进「结果」工作维。
        # 只进工作序（这一轮谁主事），不进存在序（是不是根）——权的账不动，位置不动。
        奖归 = {}
        if 账 and text.strip():
            try:
                奖归 = 账.奖励归属(text.strip())
            except Exception:
                奖归 = {}
        for h in 命中:
            h["并列权"] = 并列权_语料(text, h.get("句", ""))
            _签 = 账.sha16(h.get("句", ""))[:8] if 账 else ""
            if _签 in 奖归:
                h["并列权"]["工作权"]["结果"] = float(奖归[_签])
        # 判据 CO4：图材料以「源=真人」进同一份账（带五维）；重复=调用不涨权（沿用 CM 签名）
        图入流 = []
        if 临时材料:
            try:
                图账 = _记账()
                for item in 临时材料:
                    if not isinstance(item, dict):
                        continue
                    维图 = item.get("维")
                    文 = str(item.get("content") or "").strip()
                    if not isinstance(维图, dict) or not 维图 or not 文:
                        continue
                    # 判据 DP：图材料也按当次可调取总量现算权，不再写死 1.0
                    r = 图账.入流(文[:2000], 源="真人", 维=维图)
                    图入流.append({"文件": str(item.get("title") or "")[:160],
                                   "维": dict(维图), "拍": r.get("拍"),
                                   "调用": bool(r.get("调用"))})
            except Exception:
                pass
        # 判据 CW：工具文本材料按句进同一份记忆账（事件流，源=实时），W 只是当前权态
        工具入流 = []
        if 临时材料 and 账:
            for item in 临时材料:
                if not isinstance(item, dict):
                    continue
                if isinstance(item.get("维"), dict) and item.get("维"):
                    continue                              # 图片材料已走 图入流
                title = str(item.get("title") or item.get("url") or "网页")
                文 = str(item.get("content") or "")
                if not 文.strip():
                    continue
                for s in _切句(文):
                    待写.append({"文": s, "源": "实时", "题": "实时:" + title,
                                 "工": title[:160], "链": 事件链, "父文": text.strip(),
                                 "关系": "外部材料", "检索词": text.strip(),
                                 "证据": ([str(item.get("url"))] if item.get("url") else [])})
        enriched = []
        for h in 命中:
            if not 账:
                读 = {}
            elif 边差分启用:
                读 = 账.读W(h.get("句", ""), 边差分尺=差分尺)
            else:
                读 = 账.读W(h.get("句", ""), 边差分尺=None)  # 显式旧对照
            h = dict(h, 向量=(_余弦(text, h.get("句", "")) if text.strip() else 0.0),
                     语义=(_语义(text, h.get("句", "")) if text.strip() else None), 账=读)
            # 址箱候选已有沿关联到达的当前权；普通候选读取该事件自己的 W_mem 当前浮点权。
            if "当前浮点权" not in h:
                h["当前浮点权"] = float(读.get("当前浮点权", 0.0) or 0.0)
            for k in ("链", "父文", "关系", "源", "证据", "差分得到来源", "E8借路"):
                if not h.get(k) and 读.get(k):
                    h[k] = copy.deepcopy(读.get(k))
            if h.get("差分得到") is None and 读.get("差分得到") is not None:
                h["差分得到"] = float(读.get("差分得到"))
            if (isinstance(差分尺, dict) and h.get("差分得到") is None
                    and not bool(差分尺.get("允许旧权观察适配"))):
                借值, 借源, 借痕 = _补E8得到(账, h.get("句", ""), None, 差分尺)
                h["E8借路"] = 借痕
                if 借值 is not None:
                    h["差分得到"], h["差分得到来源"] = 借值, 借源
            enriched.append(h)
        命中 = enriched
        问维表 = dict(分解维 or 旧维表 or {})
        命中 = [dict(h, 维比=维比(问维表, ((h.get("账") or {}).get("维表") or {})))
                for h in 命中]
        # 排序只用工作序：分/词面/外部/激发/结果/当前浮点权/向量；不用全部对权和冒充当前权。
        命中.sort(key=_排名键)
        # 判据 EB：Answer(点亮集, 问题)——答案收几条由七庭判词定，不由常数定（不再写死 [:3]）。
        命中, 裁定 = 法院裁答(账, 命中, text.strip(), 问维表, 当前链=事件链)
        # 候选集合先冻结，再逐事件差分；差分启用后不再按旧权增删候选。
        if 差分尺 is not None:
            命中, 差分痕 = 应用差分比较器(账, text.strip(), 命中, 差分尺)
        if 边差分启用:
            边读 = [{"句": str(h.get("句") or ""),
                     "状态": str(((h.get("账") or {}).get("边差分") or {}).get("状态") or "UNKNOWN"),
                     "明细": copy.deepcopy(((h.get("账") or {}).get("边差分") or {}).get("明细") or [])}
                    for h in 命中]
            边坏 = [x for x in 边读 if x["状态"] != "READY"]
            差分痕["记忆边差分"] = {"启用": True, "候选": 边读,
                                   "状态": ("UNKNOWN" if 边坏 or not 边读 else "READY")}
            if 边坏 or not 边读:
                原原因 = str(差分痕.get("原因") or "")
                差分痕.update({"状态": "UNKNOWN", "占比状态": "UNKNOWN",
                               "排序状态": "UNKNOWN",
                               "原因": "记忆边差分UNKNOWN：缺显式新刺激、踩边史或必要口径" +
                                       (("；" + 原原因) if 原原因 else "")})
        根可 = bool(not text.strip() or 根差分得到 is not None)
        根痕 = {"状态": ("READY" if 根可 else "UNKNOWN"), "得到": 根差分得到,
                "得到来源": 根差分得到来源 or None, "E8借路": copy.deepcopy(根E8痕)}
        if not 根可:
            根痕["原因"] = str((根E8痕 or {}).get("原因") or "根事件没有显式得到，E8也未形成得到")
        if 差分尺 is not None:
            差分痕["根差分"] = 根痕
            if not 根可:
                原原因 = str(差分痕.get("原因") or "")
                差分痕.update({"状态": "UNKNOWN", "占比状态": "UNKNOWN", "排序状态": "UNKNOWN",
                               "原因": "根事件得到UNKNOWN：" + 根痕["原因"] +
                                       (("；" + 原原因) if 原原因 else "")})
        差分可用 = bool(差分尺 is not None and 根可 and 差分痕.get("状态") == "READY"
                        and 差分痕.get("占比状态") == "READY"
                        and 差分痕.get("排序状态") == "READY")
        裁定["检索预算"] = copy.deepcopy(检索预算)
        裁定["联想痕"] = copy.deepcopy(联想痕)
        # 判据 DH：把浮点权直接摆出来，不套壳——人看数字，不看并列式结构。
        权值 = [{"句": str(h.get("句") or ""),
                "权": round(float((h.get("账") or {}).get("权") or 0), 4),
                "暂时得数": h.get("本轮暂时得数"),
                "差分占比": h.get("差分占比"),
                "分": round(float(h.get("分") or 0), 4)} for h in 命中]
        if not 权值 and 工具文 and 账:
            权值 = [{"句": s,
                     "权": (lambda r: (round(float(r.get("权")), 4) if r.get("权") is not None else None))(
                         账.读W(s, 边差分尺=差分尺)), "分": 0.0}
                    for s in _切句(工具文)[:3]]
        if 命中:
            动作.append({"说": "按维比重排，取前 %d 条" % len(命中), "做": "维比排序"})
        # 判据 DC：给命中候选补当场分解（只算本轮、不写账），让组合有真实内容。
        # 窗口命中已经带维，不再重跑编码器。
        for h in 命中:
            是址 = str(h.get("层") or "").startswith("址箱")
            if h.get("分解维") and not 是址:
                continue
            try:
                h["分解维"], 分源 = _先分解(h.get("句") or "")
                if 是址:
                    h["原处展开"]["分解维"] = copy.deepcopy(h["分解维"])
                    h["原处展开"]["分解源"] = 分源
            except Exception as e:
                h["分解维"] = {}
                if 是址:
                    h["原处展开"]["分解源"] = "%s: %s" % (type(e).__name__, e)
        # 判据 DG：本轮的候选句并进窗口态——下一次就是在这份临时权重上接着算。
        窗口并(窗口, [{"文": h.get("句"), "维": h.get("分解维")} for h in 命中])
        # 判据 DG2：窗口只是缓存，住户要落在账里——命中句带维入流，进 W 常驻。
        # 同文重复=调用不涨权（判据 CM），所以不会因为多问几次就虚涨。
        if 账:
            for h in 命中:
                # 址箱展开读到的已经是活事件；不得换皮成“榜样”再入流、虚增证据。
                if str(h.get("层") or "").startswith("址箱"):
                    continue
                待写.append({"文": h.get("句") or "", "源": "榜样",
                             "维": (h.get("分解维") or None),
                             "差分得到": h.get("差分得到"),
                             "差分得到来源": h.get("差分得到来源"),
                             "E8借路": h.get("E8借路")})
        # 以问为 query 对命中候选做 attention 聚合，输出仍是向量（不塌标量）。
        差分暂时们 = ([h.get("本轮暂时得数") for h in 命中] if 差分可用 else None)
        if 差分尺 is not None and not 差分可用:
            # 空槽、缺得到或非正总和：不许静默退回softmax×旧权。
            组合, 组合权 = {}, []
        elif 投影.get("命中"):
            # 每条直接并列式是一维；它的当前读数沿真实关联进入后继候选。
            # 到达维值随到达事件当前浮点权变化，关联事件不再统一拿 0 相似。
            问并列 = {}
            for h in 命中:
                if h.get("址箱直接命中"):
                    for k, v in (h.get("自身维") or {}).items():
                        问并列[k] = float(v)
            if 差分可用:
                组合, 组合权 = 组合维(
                    问并列, [h.get("展开维") or {} for h in 命中],
                    当前权们=[h.get("当前浮点权", 0.0) for h in 命中],
                    暂时得数们=差分暂时们)
            else:
                # 差分未启用：沿用上一版两参数调用，不破坏旧组合器及其替换测试。
                组合, 组合权 = 组合维(
                    问并列, [h.get("展开维") or {} for h in 命中])
            投影["答案组成"] = {
                "参加": False,
                "event_id": [str(h.get("event_id") or "") for h in 命中],
                "当前浮点权": [float(h.get("当前浮点权", 0.0) or 0.0) for h in 命中],
                "本轮暂时得数": copy.deepcopy(差分暂时们),
                "可达种子": [list(h.get("可达种子") or []) for h in 命中],
                "组合权": copy.deepcopy(组合权), "合成维": copy.deepcopy(组合),
                "口径": ("差分启用：每事件得到-期待+重复扣，按暂时得数比较；不乘旧权"
                         if 差分可用 else
                         "一条并列式＝一维；沿关联自由递归；关联到达＝种子读数×到达当前浮点权×到达所属列读数；按子事件现场组答")}
        else:
            候维们 = [h.get("分解维") or (h.get("账") or {}).get("维表") or {}
                      for h in 命中]
            if 差分可用:
                组合, 组合权 = 组合维(
                    问维表, 候维们,
                    当前权们=[h.get("当前浮点权", 0.0) for h in 命中],
                    暂时得数们=差分暂时们)
            else:
                组合, 组合权 = 组合维(问维表, 候维们)
        # 判据 DN 在本轮答定型之后算（要能拿旧答与新答各算一次相似）。
        奖, 奖因 = None, ""
        for h in 网页命中:
            h["并列权"] = 并列权_语料(text, h.get("句", ""))
        if 工具文:
            答 = 工具文
            答源 = "工具"
        elif (差分尺 is not None and not 差分可用 and
              (text.strip() or 命中 or 回忆 or 网页命中 or 记答 or (点 or {}).get("收束"))):
            # 新链不可用时的总闸必须先于记忆直答、点亮收束、网页与回忆排列；
            # 否则这些旧支路会绕过差分 UNKNOWN，把旧权候选重新送回公开答案。
            答 = "CONFLICT：差分比较器UNKNOWN｜%s｜不以旧权代算" % str(差分痕.get("原因") or "差分不可用")
            答源 = "冲突"
        elif 记答:
            答 = str(记答[0].get("文") or "")
            答源 = "记忆"
        elif (点 or {}).get("收束"):
            # 判据 DT5／DT7：同一值被两条以上独立事件指到就是它；
            # 但若同时有好几个值都够格，就并列报出来——不硬选一个。
            收 = 点["收束"]
            多 = 点.get("多解") or []
            if len(多) > 1:
                答 = "可能是这几个，我不硬选：%s（每个都有两条以上账内事件指到）" % "／".join(多)
            else:
                答 = "就是它：%s（%s）" % (收.get("值", ""), "、".join(收.get("槽") or []))
            答源 = "点亮"
        elif 网页命中:
            答 = "\n".join("【本轮网页材料】" + h["句"] for h in 网页命中)
            if 回忆:
                答 += "\n【记忆账】" + "；".join(x["句"] for x in 回忆)
            if 命中:
                答 += "\n【已入库线索】" + "；".join(h["句"] for h in 命中)
            答源 = "检索"
        elif 回忆 and not 投影.get("命中"):
            答 = "【记忆账】" + "；".join(x["句"] for x in 回忆)
            答源 = "检索"
            if 命中:
                答 += "\n【已入库线索】" + "；".join(h["句"] for h in 命中)
        elif (裁定 or {}).get("结论") == "CONFLICT":
            # 判据 EB2：法院判不出就报冲突——谁判了什么、哪一庭否的，全摆出来，不硬凑一句答。
            冲 = "；".join(
                "%s（%s｜否：%s）" % (x.get("句", ""),
                                   x.get("判", ""),
                                   "、".join(t.get("庭", "") for t in (x.get("否") or [])) or "无")
                for x in ((裁定 or {}).get("冲突") or []))
            答 = "CONFLICT：%d 条候选无一条准入｜%s" % (
                int((裁定 or {}).get("候选数") or 0), 冲 or "无冲突对象")
            答源 = "冲突"
        elif 命中 and 差分尺 is not None and not 差分可用:
            答 = "CONFLICT：差分比较器UNKNOWN｜%s｜不以旧权代算" % str(差分痕.get("原因") or "差分不可用")
            答源 = "冲突"
        elif 命中:
            if 投影.get("命中"):
                答, 排列 = 排列答(命中, 组合权, 组合)
                投影["答案组成"]["排列"] = 排列
                投影["答案组成"]["参加"] = bool(答)
                if 答:
                    答源 = "址箱展开"
                    投影["自由关联展开"]["最终答案字符数"] = len(答)
                    投影["自由关联展开"]["成答后停止"] = bool(
                        投影["自由关联展开"].get("停止") == "answer_found")
                    动作.append({"说": "答案由本轮组合权和自由展开维排列生成；成答即停", "做": "址箱排列答"})
                else:
                    答 = "CONFLICT：址箱已命中，但没有形成可答排列"
                    答源 = "冲突"
            else:
                # 判据 DO：不假收敛——两条候选相撞（都像问、彼此不像）就不拼接成一句话。
                撞, 撞证 = (相撞([h.get("分解维") or (h.get("账") or {}).get("维表") or {}
                                 for h in 命中], 问维表) if len(命中) >= 2 else (False, {}))
                if 撞:
                    并列待证 = True
                    答 = "并列待证：" + "｜".join(h["句"] for h in 命中)
                    动作.append({"说": "两边都像、彼此不像（歧义），不猜，先并列待证", "做": "并列待证"})
                    if 账:
                        待写.append({
                            "文": "疑案：%s｜对问 %s｜彼此 %s" % (
                                text.strip(), 撞证.get("对问"), 撞证.get("彼此")),
                            "源": "多巴胺", "题": "疑案:" + text.strip(),
                            "维": {"对问A": float(撞证["对问"][0]),
                                   "对问B": float(撞证["对问"][1]),
                                   "彼此": float(撞证["彼此"])}})
                else:
                    答 = "；".join(h["句"] for h in 命中)
                答源 = "窗口" if 窗命中 else "检索"
        else:
            答 = "没学到相关的…"
            答源 = "空"
        # 判据 DT10：被否的那条不再硬留——从同一串灯里换一条还支得住的；换不出来就如实说。
        if _否了:
            旧首 = str(_否了).strip().split("\n")[0][:20]
            if 旧首 and 旧首 in str(答):
                其他 = [str(v) for v in ((点 or {}).get("多解") or [])
                        if str(v) and str(v) not in str(_否了)]
                if 其他:
                    答 = "那就换这条：%s（你说不对，这条另有账内事件指到）" % 其他[0]
                    改路 = {"否": 旧首, "换": 其他[0]}
                else:
                    # 上一轮已把几条都摆出来了：那就退到账里另一句还没被否的，别硬留。
                    余 = [str(h.get("句") or "") for h in 命中
                          if h.get("句") and str(h.get("句")) not in str(_否了)]
                    if 余:
                        答 = "那就换这条：" + 余[0]
                        改路 = {"否": 旧首, "换": 余[0][:40]}
                    else:
                        答 = "换不出来：账里没有第二条能支住这条（我不编）。"
                        改路 = {"否": 旧首, "换": ""}
                动作.append({"说": "被否之后换路：%s" % (改路.get("换") or "没有第二条"),
                             "做": "改路"})
        # 判据 DV：记忆审核——上下文参与判答。同一句在账里问过几遍是现成凭据（复问），
        # 第二遍起不许把上一句原样再吐一次；这不是新阈值，是「重复」这件事本身。
        if 账 and text.strip() and 答源 in ("记忆", "检索", "窗口", "点亮", "址箱展开") and 答 != "没学到相关的…":
            try:
                已问 = bool(先前已问)
                复问 = int(先前复问)
            except Exception:
                已问, 复问 = False, 0
            if 已问:
                遍 = 复问 + 2
                # 判据 DV：情感维一并读数（情[-1,1]方向、冲≥0对立强度），只取符号，不设阈值。
                try:
                    _维表 = 账.读W(text.strip(), 边差分尺=None).get("维表") or {}  # 旧维观察
                    _情 = float(_维表.get("情", 0.0) or 0.0)
                    _冲 = float(_维表.get("冲", 0.0) or 0.0)
                except Exception:
                    _情, _冲 = 0.0, 0.0
                情感 = ("；情%s、冲%s" % ("为负" if _情 < 0 else ("为正" if _情 > 0 else "中性"),
                                          "有对立" if _冲 > 0 else "无对立"))
                # 判据 DF 与 DV 并立：记忆接管照旧（不再检索、用账里现行的同题答），
                # 但第二遍起不原样重复——把那一刻的答带出来，再换成追问的说法。
                if 记答:
                    基 = str(记答[0].get("文") or "")
                    答 = ("这一题你问第 %d 遍了，我不原样重复。账里现记的是「%s」。"
                           "你是要我把这一步拆开，还是换个说法？" % (遍, 基[:60]))
                else:
                    答 = ("这一题你问第 %d 遍了，我不把上一句再抄一遍。"
                           "你是要我把「%s」拆成哪一步，还是换个说法？" % (遍, text.strip()[:24]))
                答源 = "审核"
                动作.append({"说": "账里记着这句已问过（第 %d 遍），换说法不重复" % 遍,
                             "做": "记忆审核"})
                _判词(账, "现实庭", text.strip()[:40], "补证",
                      依据="复问%d：上下文变了，答不许原样重复" % 遍 + 情感, 待写=待写)
        片段, 片段说明 = 片段并列出证(text) if text.strip() else ([], "")
        # CJ/DE：一轮对话就是一条训练样本——问与答同拍并列、同题、各带各的维。
        # 判据 DF：答若是从账里想起来的，就不再写一遍（它已经在账里，重写等于虚涨权）。
        答维 = {}
        if 答源 == "址箱展开":
            答维 = {}                      # 当场并列维随答案散场；只让既有组合权入帐
        elif 答源 in ("检索", "窗口", "点亮") and 答 and 答 != "没学到相关的…":
            try:
                答维, _ = _先分解(答)               # 判据 DE4：只有新答才拆一次
            except Exception:
                答维 = {}
        # 判据 DN：多巴胺——只奖"误差消解 + 有外部证据"，同题无新证据不刷奖励。
        if 账 and text.strip():
            try:
                def _似(维图):
                    _b = 维比(问维表, 维图 or {})
                    return (sum(_b.values()) / len(_b)) if _b else None
                旧奖 = 账.按题取活("奖励:" + text.strip())
                _旧v = (旧奖[0].get("维") or {}).get("相似") if 旧奖 else None
                旧似 = float(_旧v) if _旧v is not None else None
                if 旧似 is None and 记答:
                    旧似 = _似(记答[0].get("维"))
                新似 = None
                if 组合权:
                    新似 = sum(float(x.get("相似") or 0) for x in 组合权) / len(组合权)
                elif 工具文:
                    _v, _ = _先分解(工具文)
                    新似 = _似(_v)
                elif 答维:
                    新似 = _似(答维)
                elif 记答:
                    新似 = _似(记答[0].get("维"))     # 同一答案：ΔE=0，不奖励也不扣
                有证 = bool(工具文) or bool(网页命中) or bool(临时材料)
                奖, 奖因 = _多巴胺奖励(账, text.strip(), 旧似, 新似, 有证, 待写=待写,
                                     候选=[str(h.get("句") or "") for h in 命中])
            except Exception as e:
                奖, 奖因 = None, "奖励算不出来：%s" % e
        # 判据 EC：凝练是触发式，不是定时器——本轮有意外（挣到非零 r）或没有新输入（复问轮）
        # 就把这一轮的问/答/判词凝成一条事件寄回账；不设「超过 N 秒／N 轮」这类阈值。
        # 记忆接管轮不凝练：那一轮连一行都不新增（判据 DF2），凝练会把「零新增」变成「加一行」。
        凝练 = None
        if 账 and text.strip() and 答 and 答 != "没学到相关的…":
            触发 = []
            if 奖 not in (None, 0, 0.0, 0):
                触发.append("奖励r=%+.4f" % float(奖))
            if 答源 == "审核":
                触发.append("无新输入(复问)")
            if 触发:
                try:
                    凝练 = _凝练(账, text.strip(), 答, 触发, 待写=待写)
                    动作.append({"说": "一轮收束：把这一轮凝成一条事件寄回账（%s）"
                                      % "、".join(触发), "做": "凝练"})
                except Exception as e:
                    凝练 = {"错误": "%s: %s" % (type(e).__name__, e)}
        # 判据 DG3：这一窗口自己说过的话也是实时权重——问句与答句一并在窗口态里，
        # 下一轮不必再全文检索就能接着算（掉电即失，可从账重放重建）。
        if 窗口:
            本轮 = []
            if text.strip():
                本轮.append({"文": text.strip(), "维": dict(分解维 or {})})
            if 答 and 答 != "没学到相关的…":
                本轮.append({"文": 答, "维": dict(答维 or ({} if 答源 == "址箱展开" else 组合) or {})})
            窗口并(窗口, 本轮)
            # 判据 DT6：活干完了，窗口的临权回落到账里的真权——虚高不许带进记忆。
            临权回落 = _窗权回落(窗口, 账)
        try:
            式子 = [{"文": text.strip(), "极": 1, "题": 题轮,
                     "维": (分解维 or None), "链": 事件链, "根": True,
                     "关系": "根", "原件": text.strip(), "差分得到": 根差分得到,
                     "差分得到来源": 根差分得到来源, "E8借路": 根E8痕}]
            if 答源 in ("检索", "窗口", "点亮", "址箱展开") and 答 and 答 != "没学到相关的…":
                式子.append({"文": 答, "极": 1, "题": 题答,
                             "维": (答维 or None), "链": 事件链,
                             "父文": text.strip(), "关系": "作答"})
            # 判据 DK：组合系数 α 也进账（不留在临时变量里），下一轮可回读当起点。
            if 组合权 and text.strip():
                α维 = {"α.%d" % (i + 1): float(x.get("权重") or 0.0)
                       for i, x in enumerate(组合权) if isinstance(x, dict)}
                if α维:
                    式子.append({"文": "组合α：" + text.strip(), "题": "组合α", "极": 1,
                                 "维": α维, "链": 事件链, "父文": text.strip(),
                                 "关系": "组合系数"})
            if 式子[0]["文"] and 答源 != "记忆":
                for 子 in 式子:
                    if (子.get("关系") == "根" and any(
                            str(it.get("文") or "") == str(子.get("文") or "")
                            and str(it.get("链") or "") == str(子.get("链") or "") for it in 待写)):
                        continue  # 根事件已经以真人原件排队，不再换皮成助手重复入流
                    待写.append({"文": 子.get("文") or "", "源": "助手",
                                 "题": 子.get("题"), "极": 子.get("极", 1),
                                 "维": 子.get("维"), "链": 子.get("链"),
                                 "父文": 子.get("父文"), "根": 子.get("根"),
                                 "关系": 子.get("关系"), "检索词": 子.get("检索词"),
                                 "证据": 子.get("证据"), "原件": 子.get("原件"),
                                 "差分得到": 子.get("差分得到"),
                                 "差分得到来源": 子.get("差分得到来源"),
                                 "E8借路": 子.get("E8借路")})
        except Exception:
            pass
        # 判据 DP：权＝本条消耗的 token ÷ 本轮同时可调取的 token 总数（实时、每次调用自己的额度）。
        # 总数 = 本轮进/出模型的全部文本（问+材料+窗口+回忆+命中+网页+工具+答，去重）token 之和；
        # 每条事件权 = 自己 token / 总数；1＝独占本轮全部 token 的那条。
        问行 = None
        if 待写 and 账:
            try:
                总数 = _本轮token(账, [
                    *[it.get("文") for it in 待写],
                    *[x.get("文") for x in 窗句],
                    *[x.get("句") for x in 回忆],
                    *[x.get("句") for x in 网页命中]])
                # 答与工具文已经在待写里（写进账才计一次）；没写进账的答不再重复计入，
                # 否则本轮各行的权加起来到不了 1——那是账算错了，不是口径问题。
                本轮token = 总数
                工计 = {}
                批 = []
                待写计量 = 账.耗量批量([str(it.get("文") or "") for it in 待写])
                for i, it in enumerate(待写):
                    文w = str(it.get("文") or "")
                    if not 文w.strip():
                        continue
                    权w = it.get("权")
                    if 权w is None:
                        权w = 待写计量[i] / 总数
                    批.append({"文": 文w, "源": it.get("源") or "真人", "权": 权w,
                              "计量账": 账.计量账(显式=it.get("权") is not None),
                              "维": it.get("维"), "题": it.get("题"),
                              "极": int(it.get("极", 1) or 1), "链": it.get("链"),
                              "父文": it.get("父文"), "根": it.get("根"),
                              "关系": it.get("关系"), "检索词": it.get("检索词"),
                              "证据": it.get("证据"), "原件": it.get("原件"),
                              "差分得到": it.get("差分得到"),
                              "差分得到来源": it.get("差分得到来源"),
                              "E8借路": it.get("E8借路")})
                # 同轮问答走一条并列式：同拍、互不吞并（DE2a），重复项只记调用（DF2）
                r批 = 账.入流并列式(text.strip() or (批[0]["文"] if 批 else ""), 批,
                                   源="助手") if 批 else {"行": []}
                行们 = {}
                for x in (r批.get("行") or []):
                    行们.setdefault(str(x.get("文")), []).append(x)
                行游 = {}
                for it in 待写:
                    文w = str(it.get("文") or "")
                    if not 文w.strip():
                        continue
                    序w = int(行游.get(文w, 0))
                    同文行 = 行们.get(文w) or []
                    行w = 同文行[序w] if 序w < len(同文行) else {}
                    行游[文w] = 序w + 1
                    if (问行 is None and it.get("源") == "真人"
                            and 文w == text.strip()):
                        问行 = 行w
                    if it.get("图") is not None:
                        图入流.append({"文件": it["图"], "维": dict(it.get("维") or {}),
                                      "拍": 行w.get("拍"), "调用": bool(行w.get("调用"))})
                    if it.get("工") is not None:
                        格 = 工计.setdefault(it["工"], [0, 0])
                        格[1 if 行w.get("调用") else 0] += 1
                for 名w, 格w in 工计.items():
                    if 格w[0] or 格w[1]:
                        工具入流.append({"文件": 名w, "新入流": 格w[0], "调用": 格w[1]})
            except Exception:
                pass
        if text.strip() and 账:
            try:
                问W = (账.读W(text.strip(), 边差分尺=差分尺) if 边差分启用
                       else 账.读W(text.strip(), 边差分尺=None))
                if 问行 is not None:
                    问W["本次入流"] = {"拍": 问行["拍"], "权": 问行["权"],
                                       "时": 问行["时"]}
            except Exception:
                pass
            try:
                账状态 = 账.状态()
                账状态.pop("日志", None)
            except Exception:
                pass
        # 判据 DT8：事件 > 输出 + 等反馈——每次输出都挂一个「待反馈」，同一条线再来就接上（continue）。
        # 不设定时器：待反馈不靠超时失效，靠下一条输入来续，或主权回收。
        线 = _线号(窗口, text.strip())
        上轮 = _待反馈.get(线) or {}
        接上 = str(上轮.get("id") or "")
        待 = "待反馈:" + hashlib.sha256(
            (线 + "|" + str(time.time())).encode("utf-8")).hexdigest()[:10]
        # 判据 DT9：临权还在，就记下「答可以当的下一问」，等总司令一句同意再追。
        自问["下一问"] = str(答) if 自问.get("可追") else ""
        _待反馈[线] = {"id": 待, "答": str(答)[:80], "时": time.strftime("%Y-%m-%dT%H:%M:%S"),
                       "下一问": 自问["下一问"]}
        if 接上:
            动作.append({"说": "接上上一轮的反馈口 %s，往下继续" % 接上, "做": "续"})
        # 流程记号不入账：问与答本身已在账里，续只是「谁接谁」的指针，掉电即失、可重建。
        计量态 = (账.计量状态() if 账 else {"状态": "UNKNOWN", "可用": False,
                                           "原因": "记忆账未加载", "token_source": "UNKNOWN"})
        真token = bool(计量态.get("可用"))
        return {"答": 答,
                # 判据 DT9：还能追几次（临权）与「答可以当的下一问」——追不追由总司令点头。
                "自问": 自问,
                # 判据 DT10：这一轮是不是被否之后改的路，换到了哪条。
                "改路": 改路,
                # 判据 DT8：输出不是终点——这一轮挂着的反馈口，和它接上的是哪一轮。
                "续": {"待反馈": 待, "接上": 接上, "等": "反馈／继续／新证据"},
                "命": 网页命中 + 命中,
                "答源": 答源,
                "停止": {"工具": "工具", "记忆": "记忆", "审核": "审核:复问",
                         "检索": "检索", "窗口": "窗口", "梦投影": "梦投影",
                         "址箱展开": "址箱展开", "空": "无"}.get(答源, 答源),
                "点亮": 点,
                "投影": 投影,
                "联想痕": 联想痕,
                "全扫执行": bool((点 or {}).get("全扫")),
                # 判据 DT2：这一轮自己借了什么只读工具补证（不问人，但留痕）。
                "自主工具": 自主 or {},
                "事件链": (账.事件链读数(事件链) if 账 and 事件链 else {}),
                # 判据 DT3：这一轮用的是哪一档（自动选工具／手动点名）——边界由总司令给，模型不自升。
                "模式": "手动" if 模式 == "手动" else "自动",
                # 判据 DT4：这一轮给了多少深度、实际走到哪一层，如实回报。
                "深度": {"上限": 最多层, "实际层": (点 or {}).get("层"),
                         "停止": (点 or {}).get("停止")},
                # 判据 DU2：这一轮到底有没有被允许回退全库检索（默认 False，只有当次显式强制才 True）。
                "全扫允许": bool(允许全扫),
                # 判据 DX：两个库并列——权重库分解与记忆合成各出一份，谁也不吞谁。
                "两库": {"权重库": {"维数": len(分解维 or {}), "来源": 分解源},
                         "记忆": {"合成维": len(组合 or {}), "并列待证": bool(并列待证)},
                         "关系": "并列"},
                "动作": 动作,
                "权值": 权值,
                "奖励": {"r": 奖, "说明": 奖因, "归属": 奖归},
                "差分比较器": 差分痕,
                # 判据 EB：法院裁答——准入几条、哪几个庭有管辖、各自判了什么，全摆出来。
                "裁定": 裁定,
                # 判据 DM2：工具行动的分案判词与临时许可（签发→行动→回收）如实回传。
                "判词": [{"庭": t, "判": p, "依据": y} for t, p, y in 判词们],
                "许可": 许可记,
                # 判据 EC：凝练（触发式）这一轮有没有发生、寄回了什么。
                "凝练": 凝练,
                "并列待证": bool(并列待证),
                "记忆接管": bool(记答),
                "窗口": {"名": str(窗口 or ""), "句数": len(窗口句(窗口)) if 窗口 else 0,
                         "本次在窗口里算": bool(窗命中),
                         # 判据 DT6：窗口临权已回落（虚高只在窗口，记忆按真权）
                         "临权回落": 临权回落},
                "网页命中": 网页命中,
                "知识命中": 命中,
                "临时材料数": len(临时材料),
                "图入流": 图入流,
                "工具入流": 工具入流,
                "记忆命中": 回忆,
                "片段并列出证": 片段,
                "片段出证说明": 片段说明,
                "并列权维": {"记忆权": list(记忆权维序), "工作权": list(工作权维序)},
                "账": 问W,
                "本轮token": (round(float(本轮token), 6) if 真token else None),
                "本轮计量值": round(float(本轮token), 6),
                "token状态": 计量态.get("状态", "UNKNOWN"),
                "token来源": 计量态.get("token_source", "UNKNOWN"),
                "token资产": 计量态,
                "权计量口径": ("真token" if 真token else "非空白字符代理（仅兼容旧权，不是token）"),
                "token口径": (("本地已钉 BERT WordPiece 词表；完整输入不截断；来源=" +
                              str(计量态.get("token_source"))) if 真token else
                             "UNKNOWN：%s；本轮token=null，权计量仅走显式标记的字符代理" %
                             str(计量态.get("原因") or "已钉分词资产不可用")),
                "检索预算": 检索预算,
                "分解维": 分解维,
                "分解源": 分解源,
                "组合": {"维": 组合, "候选权": 组合权,
                         "口径": ("差分暂时得数" if 差分可用 else
                                  ("UNKNOWN" if 差分尺 is not None else "旧权兼容")),
                         "说明": ("每事件α=暂时得数÷当前候选暂时得数总和；不乘旧权、不做softmax"
                                  if 差分可用 else
                                  ("差分UNKNOWN，不以旧权代算" if 差分尺 is not None else
                                   "y=Σ softmax(维比均值)·候维，维数不塌；不改主序"))},
                "联想": 联想,
                "账状态": 账状态,
                "层": 层}, 200
    except FileNotFoundError:
        return {"答": "分子链库还没建，先跑 知识库填充.py --build",
                "命": [], "层": []}, 400
    except Exception as e:
        return {"答": f"检索器出错：{e}", "命": [], "层": []}, 500

def _候选预算明细(账, 问, 资源许可=True):
    """检索预算来自当前问题、相关活断言和当次资源许可，不设隐藏 topN。

    有相关活断言：预算＝其条数；没有相关活断言：预算＝当问实际抽出的槽类数。
    无相关且无槽就是真 0，不再用代码常数“最少 1 条”伪造全扫入口；许可为 False 也是真 0。
    槽只是本轮预算的公开依据，不是固定 topN，也不会压住已有多条相关事件。
    """
    明细 = {"状态": "待算", "预算": 0, "资源许可": bool(资源许可),
            "相关活断言": 0, "候选槽数": 0, "候选槽": [], "固定topN": False,
            "依据": "当前问题共享分子→相关活断言数；无相关时→当问实际槽数→当次资源许可"}
    if not 资源许可:
        明细.update({"状态": "资源未许可", "依据": "未获当次全扫许可，候选预算=0"})
        return 明细
    if 账 is None or not str(问 or "").strip():
        明细.update({"状态": "无可用问题或账", "预算": 0,
                     "依据": "没有可计数的当前问题或记忆账，不伪造候选"})
        return 明细
    try:
        问分 = set(_load_mr().切分子(问))
        宿 = 账.宿主
        结构槽 = sorted(set((账.抽槽(问) or {}).values()))
        # 普通问题也有真实可计数的分子槽；只是不设“最少 1 条”。结构槽优先，分子槽兜底。
        槽类 = 结构槽 or sorted(问分)
        明细["候选槽数"] = len(槽类)
        明细["候选槽"] = 槽类
        明细["槽来源"] = "结构槽" if 结构槽 else ("分子槽" if 槽类 else "无")
    except Exception as e:
        明细.update({"状态": "UNKNOWN", "预算": 0,
                     "依据": "预算计数失败：%s: %s；不伪造条数" % (type(e).__name__, e)})
        return 明细
    n = 0
    if 问分:
        for a in 宿.缓:
            if str(getattr(a, "态", "活") or "活") != "活":
                continue
            try:
                if 问分 & set(宿.分子(a.文)):
                    n += 1
            except Exception:
                continue
    明细["相关活断言"] = n
    if n:
        明细.update({"状态": "READY", "预算": n, "依据": "与当前问题共享分子的活断言数"})
    else:
        槽数 = int(明细.get("候选槽数") or 0)
        明细.update({"状态": "READY", "预算": 槽数,
                     "依据": ("无相关活断言；按当问实际槽类数给候选预算" if 槽数 else
                              "无相关活断言且当问无槽；候选预算=0，不伪造最低一条")})
    return 明细


def _候选预算(账, 问, 资源许可=True):
    """兼容旧调用：返回当次可回放的非负预算，不在此处暗藏固定 topN。"""
    return _候选预算明细(账, 问, 资源许可=资源许可)["预算"]


def 法院裁答(账, 候选, 问, 问维=None, 当前链=None):
    """判据 EB：Answer(L, P)——答案收几条由七庭判词定，不由常数定。

    L＝候选（已按工作序排好），P＝问题。**无管辖的庭不参与**（不投准、也不投否）：
      知识庭：问分得出分子才有管辖；候选与问共享分子 → 准，完全不共享 → 否。
      事实庭：只对已经在账里的候选有管辖（未入流不管）；态=活 → 准，被覆盖 → 否。
      现实庭：问带维才有管辖；候选在问的维上有读数（维比>0）→ 准，全 0 → UNKNOWN（不表态）。
      无意识庭：问带器官维（触.*/图.*/视.*）才有管辖；对应维上有读数 → 准。
      情绪庭：问带 情/冲 才有管辖；有读数 → 准。
      显著性庭：候选是本轮点亮的（层=点亮N）才有管辖 → 准。
    准入＝至少一庭准且无管辖庭否；一条都不准入时不再「留第一条」——
    法院说没有就是没有：返回空集 + 结论 CONFLICT + 冲突对象，由上层如实报冲突。
    返回 (准入候选, 裁定)；裁定里条数＝判「准」的条数，不写死 3、也不写死 9。
    """
    if not 候选:
        return [], {"条数": 0, "说明": "没有候选可判", "判词": [], "管辖庭": [], "预算": 0}
    try:
        问分 = set(_load_mr().切分子(问))
    except Exception:
        问分 = set()
    问维 = 问维 or {}
    器官维 = [k for k in 问维 if str(k).startswith(("触.", "图.", "视."))]
    情绪维 = [k for k in ("情", "冲") if k in 问维]
    管辖庭, 判词, 准入 = set(), [], []
    for i, h in enumerate(候选):
        句 = str(h.get("句") or "")
        try:
            句分 = set(_load_mr().切分子(句))
        except Exception:
            句分 = set()
        句维 = h.get("分解维") or ((h.get("账") or {}).get("维表") or {})
        比 = 维比(问维, 句维)
        态 = str((h.get("账") or {}).get("态") or "未入流")
        关系 = str(h.get("关系") or (h.get("账") or {}).get("关系") or "")
        源 = str(h.get("源") or (h.get("账") or {}).get("源") or "")
        可答 = (bool(h.get("可答", True)) and 关系 not in ("检索词", "外部模型复核", "差分尺状态")
                and 源 != "尺"
                and not str(h.get("句") or "").startswith("差分尺:")
                and not (源 == "助手" and 关系 == "作答"))
        本 = []
        if not 可答:
            # 证据角色是总闸：查询词、自产答和外部模型复核都不能被显著性洗成独立答案证据。
            管辖庭.add("证据")
            本.append(("证据", "否", "检索词只作查询关联" if 关系 == "检索词"
                       else ("外部大模型只作独立复核／对拍，不作独立答案证据"
                             if 关系 == "外部模型复核" else "自产答只作有限关联通路，不作独立答案证据")))
        if 问分:
            管辖庭.add("知识")
            址中 = bool(h.get("址箱直接命中") and 可答)
            关联中 = bool(h.get("址箱关联展开") and h.get("关联路径") and 可答)
            链 = str(h.get("链") or (h.get("账") or {}).get("链") or "")
            链中 = bool(可答 and 关系 == "检索结果" and 当前链 and 链 == str(当前链))
            本.append(("知识", "准" if (可答 and ((问分 & 句分) or 址中 or 关联中 or 链中)) else "否",
                       "共享分子 %d 个；址箱直接命中=%s；关联展开=%s；同链外部结果=%s；独立答案证据=%s"
                       % (len(问分 & 句分), 址中, 关联中, 链中, 可答)))
        if 态 != "未入流":
            管辖庭.add("事实")
            本.append(("事实", "准" if 态 == "活" else "否", "账里态=%s" % 态))
        if 问维:
            管辖庭.add("现实")
            if any(float(v or 0) > 0 for v in 比.values()):
                本.append(("现实", "准", "问维上有读数"))
            else:
                本.append(("现实", "UNKNOWN", "问维上无读数，不表态"))
        if 器官维:
            管辖庭.add("无意识")
            本.append(("无意识", "准" if any(float(比.get(k, 0) or 0) > 0 for k in 器官维)
                       else "UNKNOWN", "器官维 %d 项" % len(器官维)))
        if 情绪维:
            管辖庭.add("情绪")
            本.append(("情绪", "准" if any(float(比.get(k, 0) or 0) > 0 for k in 情绪维)
                       else "UNKNOWN", "情绪维 %d 项" % len(情绪维)))
        if str(h.get("层") or "").startswith("点亮"):
            管辖庭.add("显著性")
            本.append(("显著性", "准", "本轮点亮路径上"))
        否 = any(p == "否" for _, p, _ in 本)
        准 = any(p == "准" for _, p, _ in 本)
        判词.append({"句": 句[:60], "判": "否" if 否 else ("准" if 准 else "UNKNOWN"),
                    "庭": [{"庭": t, "判": p, "依据": y} for t, p, y in 本]})
        if 准 and not 否:
            准入.append(h)
    if not 准入:
        # 判据 EB2：删掉「答不能凭空消失」这条 fail-open。法院判不出的，就如实报冲突，
        # 把冲突对象摆出来（谁判了什么、因为什么），不许拿第一条放宽裁决。
        冲突 = [{"句": str(h.get("句") or "")[:60],
                 "判": 判词[i]["判"],
                 "否": [t for t in 判词[i]["庭"] if t["判"] == "否"],
                 "UNKNOWN": [t["庭"] for t in 判词[i]["庭"] if t["判"] == "UNKNOWN"]}
                for i, h in enumerate(候选)]
        说明 = "无一条准入：%d 条候选被否或 UNKNOWN，交 CONFLICT，不硬留第一条" % len(候选)
        return [], {"条数": 0, "候选数": len(候选), "说明": 说明, "结论": "CONFLICT",
                    "冲突": 冲突, "管辖庭": sorted(管辖庭), "判词": 判词,
                    "预算": len(候选)}
    else:
        说明 = "%d 条受裁，准入 %d 条（判准的条数，不写死条数）" % (len(候选), len(准入))
    return 准入, {"条数": len(准入), "候选数": len(候选), "说明": 说明, "结论": "准",
                 "管辖庭": sorted(管辖庭), "判词": 判词,
                 "预算": len(候选)}


def _凝练(账, 问, 答, 触发, 待写=None):
    """判据 EC：一轮结束把问/答凝成一条事件寄回记忆库（触发式，不是定时器）。

    触发条件只有两个，都是账里现成的事实：本轮挣到非零 r（有意外），
    或这一轮没有新输入（复问／记忆接管，只是调用）。不设「超过 N 秒／N 轮」这类阈值。
    题＝`凝练:<拍>`：一拍一条，重放能还原，不新建表、不另立账。
    """
    拍 = int(账.宿主.机.拍)
    文 = "凝练[%s]：%s → %s" % ("、".join(触发), str(问)[:40], str(答)[:80])
    题 = "凝练:%d" % 拍
    if 待写 is not None:
        待写.append({"文": 文, "源": "凝练", "题": 题})
        return {"文": 文, "题": 题, "触发": 触发, "拍": 拍}
    return 账.入流(文, 源="凝练", 题=题)


def knowledge_query(text, top=4):
    """供群聊外部成员共享的只读知识检索；只返回非零分子命中。

    天花板检索在低匹配时会给近似/高权占位以维持本地对话体验；这些不能冒充
    教材证据外发，因此这里过滤 近似 与 分<=0，也不返回细胞状态或群聊记录。
    """
    text = str(text or "").strip()
    if not text:
        return {"命中": [], "检索态": "空问题", "近似数": 0, "库": "分子链库"}, 200
    try:
        top = max(1, min(8, int(top or 4)))
        mr = _load_mr()
        # 多取一些候选，避免前 top 名被近似/占位占据后没有可靠命中可过滤。
        search_top = min(24, max(8, top * 3))
        r = mr.天花板检索(text[:6000], os.path.join(DATA, "分子链库"), top=search_top)
        raw = r.get("命中", []) or []
        exact = [h for h in raw if not h.get("近似") and int(h.get("分", 0) or 0) > 0]
        return {"命中": exact[:top],
                "检索态": r.get("态", ""),
                "近似数": len(raw) - len(exact),
                "库": "分子链库",
                "每轮上限": top}, 200
    except FileNotFoundError:
        return {"错误": "分子链库还没建", "命中": []}, 400
    except Exception as e:
        return {"错误": f"知识检索失败：{e}", "命中": []}, 500


def chat_stream(text, 差分尺=_差分参数省略, 根差分得到=None):
    """SSE 流式：省略尺也走新链，与整包共用 E8 和 UNKNOWN 总闸。"""
    差分尺 = _内部差分尺(差分尺)
    r, code = chat_query(text, 差分尺=差分尺, 根差分得到=根差分得到)
    痕 = r.get("差分比较器") or {}
    边痕 = 痕.get("记忆边差分") or {}
    差分可流 = (差分尺 is None or
                (痕.get("状态") == "READY" and 痕.get("占比状态") == "READY" and
                 痕.get("排序状态") == "READY" and
                 (not 边痕 or 边痕.get("状态") == "READY")))
    if not 差分可流:
        yield r.get("答") or "CONFLICT：差分比较器UNKNOWN｜不以旧权代算"
        return
    for h in r.get("命", []) or []:
        yield h["句"]
    if not r.get("命"):
        yield r["答"]

# ======== 权限 & 抓取 ========
def load_auth(): return dict(_AUTH)
def save_auth(域=None, 日限=None, 可调=None, 写=None):
    global _AUTH
    if 域 is not None: _AUTH["域"] = 域
    if 日限 is not None: _AUTH["日限"] = 日限
    if 可调 is not None: _AUTH["可调"] = 可调
    if 写 is not None: _AUTH["写"] = 写
    return dict(_AUTH)

def _今日(): return time.strftime("%Y-%m-%d")
def _域白名单():
    域 = (_AUTH.get("域") or "").strip().lower()
    if not 域: return []
    return [d.strip().lower() for d in 域.split(",") if d.strip()]

def _还能抓(域):
    """查落盘的日限额，超限就不能抓"""
    今日 = _今日()
    if _DOMAIN_HIT.get("date") != 今日:
        _DOMAIN_HIT.clear()
        _DOMAIN_HIT["date"] = 今日
    if 域 not in _DOMAIN_HIT: _DOMAIN_HIT[域] = 0
    上限 = int(_AUTH.get("日限") or 5)
    return _DOMAIN_HIT[域] < 上限

def _记抓取(域):
    今日 = _今日()
    if _DOMAIN_HIT.get("date") != 今日:
        _DOMAIN_HIT.clear()
        _DOMAIN_HIT["date"] = 今日
    _DOMAIN_HIT[域] = _DOMAIN_HIT.get(域, 0) + 1
    save_day_limit(_DOMAIN_HIT)  # 落盘！

def tool_fetch(url):
    """抓网页正文（标准库 urllib）。必须 _AUTH.写=1 才能用。"""
    if _AUTH.get("写", 0) != 1:
        return {"错误": "没开写权限，去 POST /权限 把写设为 1"}, 403
    from urllib.parse import urlparse as _p
    域 = (_p(url).hostname or "").lower()
    if 域 not in _域白名单():
        return {"错误": "不在允许域里：%s" % 域}, 403
    if not _还能抓(域):
        return {"错误": "今日抓取额度用完（%s 上限 %d）" % (域, _AUTH.get("日限", 5))}, 429
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "小模型v2/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            html = resp.read().decode("utf-8", "replace")
        正文 = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.S|re.I)
        正文 = re.sub(r"<style[^>]*>.*?</style>", "", 正文, flags=re.S|re.I)
        正文 = re.sub(r"<[^>]+>", "", 正文)
        正文 = re.sub(r"\s+", " ", 正文).strip()[:2000]
        _记抓取(域)
        return {"正文": 正文, "域": 域}, 200
    except Exception as e:
        return {"错误": f"抓取失败：{e}", "域": 域}, 500

def _load_feeder():
    spec = importlib.util.spec_from_file_location("投喂", os.path.join(RES, "投喂.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.BASE = DATA
    mod.MAN = os.path.join(DATA, "04_榜样输入清单.json")
    mod.DIR = os.path.join(DATA, "榜样原件")
    return mod

def _投喂入账(路径们):
    """判据 CF2：投喂也是同一条事件流——新料按句入同一份记忆账，账行跟着长。

    取句口径与建库一致：跳过空行、标题、HTML 注释、表格分隔行，少于 4 字的行不入。
    入账失败不拖垮投喂本身（清单已经落盘），但返回的入账数会如实为 0。
    """
    句们 = []
    for p in 路径们:
        p = str(p or "")
        if p and not os.path.isabs(p):
            p = os.path.join(DATA, p)      # 清单里存的是数据目录内的相对路径
        try:
            with open(p, encoding="utf-8") as f:
                for line in f:
                    s = line.strip()
                    if len(s) < 4 or s.startswith("#") or s.startswith("<!--"):
                        continue
                    if re.fullmatch(r"[\s|:\-]+", s) and "-" in s:
                        continue
                    句们.append(s)
        except OSError:
            continue
    if not 句们:
        return 0
    try:
        return int(_记账().入流批量(句们, 源="榜样") or 0)
    except Exception:
        return 0


def feed_files(files, forced=None):
    """登记文件原件、重建文本检索库，并把追加的榜样挂到当前会话。

    清单落盘成功后，即使索引或当前模型热重载失败，也不能伪报全部成功；
    错误分别放进 检索库错误 / 模型错误，由界面明确展示。
    """
    global MANIFEST
    feeder = _load_feeder()
    resolved = [fp if os.path.isabs(fp) else os.path.join(DATA, fp) for fp in files]
    r = feeder.登记(resolved, forced)
    MANIFEST = r["清单"]
    added, updated, skipped = r["新增"], r["更新"], r["跳过"]
    changed_paths = set(added) | set(updated)
    text_added = [item for item in r["条目"]
                  if item.get("path") in changed_paths and
                  item.get("modality") == "文" and
                  item.get("path", "").lower().endswith((".md", ".txt", ".html", ".htm"))]
    index_result = None
    index_error = None
    model_error = None
    入账 = 0

    if text_added:
        try:
            index_result = _load_mr().建库(
                os.path.join(DATA, "榜样原件"), os.path.join(DATA, "分子链库"))
            if not index_result:
                index_error = "未提取到可索引文句；请检查文本是否为空或只有标题"
            elif index_result.get("提取错误"):
                index_error = "；".join(
                    "%s：%s" % (row.get("文件", "?"), row.get("错误", "?"))
                    for row in index_result["提取错误"])
        except Exception as e:
            index_error = "%s: %s" % (type(e).__name__, e)

    if text_added:
        # 判据 CF2：一条事件流一份账——投喂的新料也按句进记忆账，账行跟着长。
        入账 = _投喂入账([item.get("path") for item in text_added
                        if item.get("path")])

    if changed_paths and SIM is not None:
        try:
            fresh = host.load_manifest()
            SIM.manifest = fresh
            SIM.manifest_d = [host.Dot(m) for m in fresh]
            SIM._base["榜"] = SIM.manifest_d
            SIM._base["榜数"] = len(fresh)
        except Exception as e:
            model_error = "%s: %s" % (type(e).__name__, e)

    if not changed_paths:
        effect = "无新增或更新；清单未改动"
    elif index_error or model_error:
        effect = "清单已保存，但有后续步骤失败"
    elif text_added:
        effect = "立即"
    else:
        effect = "已登记；该模态/格式不参与当前文本句索引"

    notes = []
    if index_error:
        notes.append("文本检索库未完成重建：" + index_error)
    elif index_result:
        notes.append("文本检索库已重建：%d 句" % index_result.get("总句", 0))
    if text_added:
        notes.append("记忆账入流：%d 句（同一条事件流，账行据此增长）" % 入账)
    if model_error:
        notes.append("当前细胞会话热重载失败：" + model_error + "；下次新跑会重新校验文件")
    elif changed_paths and SIM is not None:
        notes.append("当前细胞会话的榜样榜已更新，ev 不变")
    if changed_paths and not text_added:
        notes.append("图片/声音或非 md/txt/html 文件只作榜样原件登记，不进入当前文本分子句索引")

    return {
        "新增": added,
        "新增来源": r["新增来源"],
        "更新": updated,
        "更新来源": r["更新来源"],
        "跳过": skipped,
        "无效": r["无效"],
        "清单件数": len(MANIFEST),
        "榜数": len(MANIFEST),
        "生效": effect,
        "说明": "；".join(notes),
        "检索库": index_result,
        "检索库错误": index_error,
        "模型错误": model_error,
        # 判据 CF2：投喂后记忆账真实增长了几条（不是 HTTP 200 就算过）。
        "入账": 入账,
        "账行": _记账().已写行数 if text_added else None,
        "备份": os.path.basename(r["备份"]) if r["备份"] else None,
        "ev": SIM.ev if SIM is not None else None,
        # 保留旧字段，供尚未更新的调用方读取。
        "加了": len(added),
        "模态": forced or "自动",
        "总条数": len(MANIFEST),
    }

# ======== 细胞仿真 ========
def new_sim(nev):
    """创建 SIM 实例（从宿主解释器源件加载）。"""
    cells0 = host.load_cell_source()
    env = host.load_env_source()
    pump = host.load_pump_source(PUMP_JSON)
    manifest = host.load_manifest()
    sim = host.Sim(cells0, env, pump, manifest)
    return sim, pump
def _parse_tick(s):
    """从家档 .md 逐行解一条事件（KU-MOL v0.2 格式），空段/活照实留空。"""
    m = re.match(r"\s*V=(\d+)(?:\s+(\S+))?(?:\s+(\S+))?(?:\s+(.*))?\s*$", s)
    if not m: return {"拍": None}
    return {"拍": int(m.group(1)), "段": m.group(2) or "",
            "活": m.group(3) or "", "其他": m.group(4) or ""}

def _训练账(rec):
    if not rec: return None
    return {"拍": rec.get("ev"),
            "守恒_解幅峰": rec.get("solve_absmax"),
            "自检_未解数": rec.get("unsolved_n"),
            "触发_反应数": len(rec.get("react") or [])}

def brief(sim):
    aw = [c.w for c in sim.cells if c.alive]
    last = LAST_REC or (RECS[-1] if RECS else {})
    stim = last.get("stim") if isinstance(last.get("stim"), dict) else {}
    return {"ev": sim.ev, "末活": sum(1 for c in sim.cells if c.alive),
            "总胞": len(sim.cells),
            "库": len(sim.mem_react), "借阅证": len(sim.borrow),
            "权中位": round(statistics.median(aw), 4) if aw else None,
            "当前运行": CURRENT_RUN, "未落盘拍": len(RECS),
            "最近刺激": {"模态": stim.get("模态"), "解析": stim.get("解析"),
                         "强": stim.get("强"), "维": stim.get("维") or {}},
            "训练": {"拍": sim.ev,
                     "守恒_解幅峰": last.get("solve_absmax"),
                     "自检_未解数": last.get("unsolved_n"),
                     "触发_反应数": len(last.get("react") or [])}}

def keep(recs):
    global LAST_REC
    with LOCK:
        RECS.extend(recs)
        if recs: LAST_REC = recs[-1]

def _repair_query_text(s):
    """兼容预览/代理把百分号编码先解成 Latin-1 的查询串。

    正常 UTF-8 中文无法整体编码回 Latin-1，会原样返回；只有严格还原为
    UTF-8 且含中文时才采用修复值，避免猜测任意字节。
    """
    if not isinstance(s, str): return s
    try:
        fixed = s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s
    return fixed if any("\u4e00" <= c <= "\u9fff" for c in fixed) else s

def _normalize_query(q):
    return {_repair_query_text(k): [_repair_query_text(v) for v in vals]
            for k, vals in q.items()}

def _safe_run_dir(run):
    """运行名只允许输出目录下的单层目录；同时挡住符号链接逃逸。"""
    if not re.fullmatch(r"[0-9A-Za-z_\u4e00-\u9fff.-]{1,128}", run or "") or ".." in run:
        return None
    root = os.path.realpath(os.path.join(DATA, "输出"))
    cand = os.path.realpath(os.path.join(root, run))
    if os.path.dirname(cand) != root or os.path.basename(cand) != run:
        return None
    return cand

def _json_dump(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)

def _read_raw_rows(run_dir):
    """读 JSON 影子档并脱掉外层包装；CLI 的原始事件日志也兼容。"""
    path = os.path.join(run_dir, "逐拍账.jsonl.gz")
    rows = []
    if os.path.isfile(path):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                if not line.strip(): continue
                row = json.loads(line)
                rows.append(row.get("原始", row) if isinstance(row, dict) else row)
    return rows

def _restore_state(st):
    if not isinstance(st, dict) or not isinstance(st.get("ev"), int) or "cells" not in st:
        raise ValueError("断点内容不完整")
    sim, pump = new_sim(st["ev"] + 1)
    host.restore(sim, st)
    return sim, pump

def _checkpoint(sim):
    st = host.snapshot(sim)
    st["最近账"] = LAST_REC
    st["当前运行"] = CURRENT_RUN
    return st

def _load_yinfu():
    spec = importlib.util.spec_from_file_location("yinfu", os.path.join(RES, "yinfu.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

# ======== 产物 ========
def 记产物(path):
    global _ART_SEQ
    with ART_LOCK:
        _ART_SEQ += 1
        ARTIFACTS.append({"序": _ART_SEQ, "路径": path, "时": time.strftime("%Y-%m-%d %H:%M:%S")})

# ======== 家档转档 ========
def _zhuan(run_dir):
    """把运行输出转成家档三件套。"""
    items = sorted(os.listdir(run_dir))
    正本 = os.path.join(run_dir, "家档正本.md")
    jsonl = os.path.join(run_dir, "逐拍账.jsonl.gz")
    if not os.path.isfile(jsonl):
        return {"正本": os.path.basename(正本)} if os.path.isfile(正本) else {}
    lines = []
    with gzip.open(jsonl, "rt", encoding="utf-8") as f:
        for line in f: lines.append(json.loads(line))
    ev = max([x.get("ev", 0) for x in lines]) if lines else 0
    summary_path = os.path.join(run_dir, "摘要.json")
    summary = json.load(open(summary_path, encoding="utf-8")) if os.path.isfile(summary_path) else {}
    open(正本, "w", encoding="utf-8").write("\n".join([
        "# 家档正本",
        "ev=%d，细胞=%d，库=%d" % (ev, summary.get("总胞", 0), summary.get("库", 0)),
        "",
        "## 事件",
        "".join("- %s\n" % json.dumps(x, ensure_ascii=False) for x in lines[:50]),
    ]))
    return {"正本": os.path.basename(正本)}

def write_run(run_name=None):
    """追加逐拍账，保存摘要、音符和可跨进程恢复的断点。

    同一 CURRENT_RUN 且新拍紧接旧账时追加；从较旧检查点恢复后另开新目录，
    绝不覆盖或拼接出两条不同的历史时间线。
    """
    if SIM is None: raise ValueError("尚未新建模型")
    ts = time.strftime("%Y%m%d_%H%M%S")
    new_name = "运行_%s" % ts
    if run_name:
        candidate = _safe_run_dir(run_name)
        if candidate is None: raise ValueError("当前运行名非法")
        run_dir = candidate
    else:
        run_dir = os.path.join(DATA, "输出", new_name)
    os.makedirs(run_dir, exist_ok=True)

    gz_path = os.path.join(run_dir, "逐拍账.jsonl.gz")
    md_path = os.path.join(run_dir, "逐拍账.md")
    old_rows = _read_raw_rows(run_dir)
    start_ev = (RECS[0].get("ev") - 1) if RECS else SIM.ev
    last_old_ev = old_rows[-1].get("ev") if old_rows else None
    branched = bool(old_rows and start_ev != last_old_ev)
    if branched:
        run_dir = os.path.join(DATA, "输出", new_name)
        if os.path.exists(run_dir):
            run_dir += "_%d" % os.getpid()
        os.makedirs(run_dir, exist_ok=False)
        gz_path = os.path.join(run_dir, "逐拍账.jsonl.gz")
        md_path = os.path.join(run_dir, "逐拍账.md")
        old_rows = []

    is_new = not os.path.isfile(md_path)
    with open(md_path, "a", encoding="utf-8") as f:
        if is_new: f.write("# 逐拍账正本（家档格式）\n\n")
        for x in RECS:
            段 = x.get("段") or x.get("seg") or x.get("P", "")
            活 = x.get("活") if "活" in x else x.get("alive", x.get("A", ""))
            f.write("V=%s\t%s\t%s\n" % (x.get("ev") or x.get("拍", ""), 段, 活))
    with gzip.open(gz_path, "at", encoding="utf-8") as f:
        for x in RECS:
            f.write(json.dumps({"ev": x.get("ev") or x.get("拍", 0),
                                "段": x.get("段") or x.get("seg") or x.get("P", ""),
                                "活": x.get("活") if "活" in x else x.get("alive", x.get("A", "")),
                                "原始": x}, ensure_ascii=False) + "\n")

    all_rows = old_rows + list(RECS)
    summary_path = os.path.join(run_dir, "摘要.json")
    try:
        summary = json.load(open(summary_path, encoding="utf-8")) if os.path.isfile(summary_path) else {}
        if not isinstance(summary, dict): summary = {}
    except Exception:
        summary = {}
    summary.update({"ev": SIM.ev, "事件数": SIM.ev,
                    "末活": sum(1 for c in SIM.cells if c.alive),
                    "末活胞": sum(1 for c in SIM.cells if c.alive),
                    "总胞": len(SIM.cells), "总胞数": len(SIM.cells),
                    "库": len(SIM.mem_react), "本次落盘拍": len(RECS),
                    "逐拍账条数": len(all_rows), "可恢复": True,
                    "断点": "断点.json", "训练": _训练账(LAST_REC),
                    "更新时间": time.strftime("%Y-%m-%d %H:%M:%S")})
    global CURRENT_RUN
    CURRENT_RUN = os.path.basename(run_dir)
    _json_dump(os.path.join(run_dir, "断点.json"), _checkpoint(SIM))
    _json_dump(summary_path, summary)

    note_error = None
    try:
        yf = _load_yinfu()
        notes = yf.summarize(all_rows)
        prefix = os.path.join(run_dir, "音符")
        _json_dump(prefix + ".notes.json", notes)
        yf.write_midi(notes, prefix + ".mid")
        yf.write_score(notes, prefix + ".score.txt", all_rows)
        summary["音符数"] = sum(1 for n in notes if not n.get("休"))
        summary["休止数"] = len(notes) - summary["音符数"]
        _json_dump(summary_path, summary)
    except Exception as e:
        note_error = "%s: %s" % (type(e).__name__, e)
        summary["音符错误"] = note_error
        _json_dump(summary_path, summary)
    summary["分支另存"] = branched
    return run_dir, summary

# ======== CORS / 鉴权 辅助（口岸合并制 V1.1 · 默认拒入）========
def _cors_headers(self, cfg):
    """口岸·放行栏：Origin 匹配白名单 → 放行，否则只放行 localhost。
    纪律：器不自动签发——允许跨域里的 * 不再自动放行（口岸器不代总司令）。"""
    allow_list = cfg.get("允许跨域", [])
    origin = (self.headers.get("Origin") or "").rstrip("/").lower()
    matched = False
    for d in allow_list:
        d = d.rstrip("/").lower()
        if not d: continue
        if d == "*": matched = True; break      # 只有显式写 * 才放行
        if d in origin: matched = True; break
        # 子域名通配：*.example.com
        if d.startswith("*.") and origin.endswith(d[1:]): matched = True; break
    if matched:
        self.send_header("Access-Control-Allow-Origin", origin or "*")
        self.send_header("Vary", "Origin")
    else:
        self.send_header("Access-Control-Allow-Origin", "http://127.0.0.1")
    self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
    self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
    self.send_header("Access-Control-Allow-Credentials", "true")

def _是总司令(self, cfg):
    """判据 DU4：根授权只认 `Authorization: Bearer <令牌>`（严解析、整串匹配）。

    请求体 g／界面开关／模型申请／七庭判准都不是授权来源——它们只能表达意图。
    """
    m = re.match(r"^Bearer[ \t]+(\S+)$",
                 (self.headers.get("Authorization", "") or "").strip(), re.I)
    t = m.group(1) if m else ""
    expected = (cfg.get("令牌") or "").strip()
    return bool(expected) and bool(t) and t == expected


def _check_token(self, body, cfg):
    """口岸·敏感路由鉴权（场域编程/投喂/抓取/权限/读档/配置）。
    纪律：一卡三态——设了令牌 = 白名单放行；没设令牌 = 默认拒入（纪律闸不是沙箱）。
    罪二·单通道：令牌只认 Authorization: Bearer 头；body 带 token、URL 带 token 一律拒。
    罪六·审计：通过/拒绝全记账，后端 /审计 可查。"""
    route = unquote(self.path)
    src = (self.client_address[0] if self.client_address else "?")
    # 罪二：body 带 token → 直接拒
    if body and isinstance(body, dict) and "token" in body:
        _审计("拒", route, src, "body带token字段")
        return False, "令牌必须走 Authorization 头，body 带 token 拒"
    # 罪二：URL 带 token → 直接拒（不再留兼容通道）
    try:
        if parse_qs(urlparse(self.path).query).get("token"):
            _审计("拒", route, src, "URL带token")
            return False, "令牌必须走 Authorization 头，URL 带 token 拒"
    except Exception: pass
    # Bearer 严解析：整串匹配、大小写不敏感、不接受夹带
    m = re.match(r"^Bearer[ \t]+(\S+)$", (self.headers.get("Authorization", "") or "").strip(), re.I)
    t = m.group(1) if m else ""
    expected = (cfg.get("令牌") or "").strip()
    if not expected:
        _审计("拒", route, src, "未设令牌·默认拒入")
        return False, "未设令牌——口岸默认拒入，去 POST /配置 设 令牌=…"
    if not t or t != expected:
        _审计("拒", route, src, "令牌不对")
        return False, "令牌不对"
    _审计("过", route, src, "")
    return True, None

_归化表_V12 = {
    "python3": "PY器", "python": "PY器", "py": "PY器",
    "pip3": "pip起子", "pip": "pip起子",
    "g++": "C++场", "gcc": "C++场", "cc": "C++场", "clang++": "C++场",
    "node": "JS场", "nodejs": "JS场", "deno": "JS场", "bun": "JS场",
    "chrome": "内核", "chromium": "内核", "chromium-browser": "内核",
    "google-chrome": "内核", "google-chrome-stable": "内核",
    "msedge": "内核", "microsoft-edge": "内核",
}
_器探名 = [
    ("PY器", ["python3", "python", "py"]),
    ("pip起子", ["pip3", "pip"]),
    ("C++场", ["g++", "gcc", "clang++", "cc"]),
    ("JS场", ["node", "nodejs", "deno", "bun"]),
]
_内核探名 = ["chrome", "chromium", "chromium-browser", "google-chrome",
             "google-chrome-stable", "msedge", "microsoft-edge"]

def _口岸环境自检测(cfg=None):
    """起机规程：器探明宿主，对照卡，出放行/考察/缺口四栏。
    口径统一：一律 shutil.which（PATH）——不再 pip 查模块、他器查 PATH 两套。
    栏语义（每器只落一栏）：
      放行 = 内置能力 + 探到且已签卡（总配置「已签卡」列中文别名）
      考察 = 探到但未签卡（默认拒入）
      缺口 = 未探到
    别名归化 V1.2：器侧归化，主件纯中文一字不动；归化表带钉。"""
    import shutil, platform
    cfg = cfg or {}
    已签卡 = set(cfg.get("已签卡") or [])
    放 = ["读", "写", "问", "说", "时钟"]      # 器自有内置
    考, 缺, 原生 = [], [], {}
    try:
        for 器, 候选 in _器探名:
            hit = next((n for n in 候选 if shutil.which(n)), None)
            if hit:
                原生[器] = hit
                if 器 == "PY器" or 器 in 已签卡:
                    放.append(器)    # 宿主自体：正在跑的就是 PY 器
                else: 考.append(器)
            else:
                缺.append(器)
        内核 = next((n for n in _内核探名 if shutil.which(n)), None)
        if 内核: 原生["内核"] = 内核
        else: 缺.append("内核")
        表钉 = hashlib.sha256(
            json.dumps(_归化表_V12, ensure_ascii=False, sort_keys=True).encode()
        ).hexdigest()[:16]
        return {
            "台": platform.platform(),
            "py": platform.python_version(),
            "器": "PY器",
            "放行": 放, "考察": 考, "缺口": 缺,
            "原生名": 原生,
            "已签卡": sorted(已签卡),
            "归化表": _归化表_V12,
            "归化表钉": 表钉,
            "探测": "PATH which 统一口径",
            "纪律": "环境向卡报到——器侧归化别名，主件纯中文一字不动；未签卡一律考察",
        }
    except Exception as e:
        return {"错": str(e), "放行": ["读", "写", "问", "说", "时钟"],
                "考察": [], "缺口": ["探测失败"], "台": "?", "py": "?"}

# ======== Handler ========
class H(BaseHTTPRequestHandler):
    cfg = load_config()   # 类定义时载入一次；运行时改走 POST /配置（改内存并落盘）；改文件需重启
    def log_message(self, *a): pass
    def _cors(self): _cors_headers(self, type(self).cfg)
    def _send(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self._cors()
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_OPTIONS(self):
        self.send_response(204); self._cors(); self.end_headers()
    def _body(self):
        """请求体读入：硬上限 1MB，超限返回 None（调用方回 413）。"""
        try: n = int(self.headers.get("Content-Length", 0) or 0)
        except Exception: n = 0
        if n > (1 << 20):
            try: self.rfile.read(min(n, 16 << 20))   # 丢弃，避免连接残留
            except Exception: pass
            return None
        try: return json.loads(self.rfile.read(n) or b"{}")
        except Exception: return {}

    # -------- 流式 SSE --------
    def _send_sse(self, iter_lines):
        """逐句流出，前端 ReadableStream 可逐字读。
        异常保护：header 一旦发出，任何内部异常都只能写进 SSE 事件里，
        不能再尝试 send_response 导致 Broken pipe 或 HTTP 协议违规。"""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self._cors()
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        try:
            for line in iter_lines:
                if not line: continue
                data = json.dumps({"句": line}, ensure_ascii=False)
                self.wfile.write(("data: %s\n\n" % data).encode("utf-8"))
                self.wfile.flush()
        except GeneratorExit:  # 客户端断开，正常
            pass
        except Exception as e:
            # header 已发，只能把异常写进 SSE 事件
            try:
                err_data = json.dumps({"错": str(e)}, ensure_ascii=False)
                self.wfile.write(("data: %s\n\n" % err_data).encode("utf-8"))
                self.wfile.flush()
            except Exception: pass
        # 结束事件（确保一定发出）
        try:
            self.wfile.write(b"data: [DONE]\n\n"); self.wfile.flush()
        except Exception: pass

    def do_GET(self):
        u = urlparse(self.path); q = _normalize_query(parse_qs(u.query)); p = self._ALI.get(unquote(u.path), unquote(u.path))
        global SIM
        if WEB_ROOT and u.path in ("/", "/index_v2.html", "/index.html"):
            name = "index_v2.html" if u.path == "/" else u.path.lstrip("/")
            fn = os.path.join(WEB_ROOT, name)
            if not os.path.isfile(fn): return self._send({"错误": "前端文件不存在"}, 404)
            body = open(fn, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self._cors(); self.end_headers(); self.wfile.write(body)
            return
        if WEB_ROOT and u.path == "/favicon.ico":
            self.send_response(204); self._cors(); self.end_headers(); return
        try:
            # 读路由（无锁）
            if p == "/场域编程":
                with LOCK:
                    if ENGINE["coding"] is None:
                        ENGINE["coding"] = _场域会话()
                    state = ENGINE["coding"].状态()
                return self._send(state)
            if p == "/状态":
                if ENGINE["mode"] == "yishi":
                    if ENGINE["yishi"] is None:
                        return self._send({"错误": "尚未新建一式会话，先 POST /新跑 mode=yishi"}, 400)
                    with LOCK:
                        st = ENGINE["yishi"].状态()
                    st["模式"] = "yishi"
                    return self._send(st)
                if SIM is None: return self._send({"错误": "尚未新建模型，先 POST /新跑"}, 400)
                return self._send(brief(SIM))
            if p == "/细胞":
                if ENGINE["mode"] == "yishi":
                    return self._send({"错误": "当前为一式会话，/细胞 仅用于细胞仿真"}, 400)
                if SIM is None: return self._send({"错误": "尚未新建模型"}, 400)
                return self._send([{"i":c.i,"alive":c.alive,"w":round(c.w,4),"wb":round(c.wb,4),"储":round(c.reserve,3),"代":c.gen} for c in SIM.cells])
            if p == "/记忆":
                if ENGINE["mode"] == "yishi":
                    return self._send({"错误": "当前为一式会话，/记忆 仅用于细胞仿真"}, 400)
                if SIM is None: return self._send({"错误": "尚未新建模型"}, 400)
                ci = int(q.get("胞", ["-1"])[0]); lim = min(int(q.get("limit", ["200"])[0]), 5000)
                rows = [x for x in SIM.mem_react if ci < 0 or x.get("胞") == ci]
                return self._send({"总条": len(rows), "条": rows[-lim:]})
            if p == "/借阅":
                if ENGINE["mode"] == "yishi":
                    return self._send({"错误": "当前为一式会话，/借阅 仅用于细胞仿真"}, 400)
                if SIM is None: return self._send({"错误": "尚未新建模型"}, 400)
                return self._send(list(SIM.borrow))
            if p == "/知识库":
                return self._send(knowledge_index())
            if p == "/对话/流式":
                # GET 版本：EventSource 兼容；与 POST 同走新账默认差分链。
                text = (q.get("text", [""])[0] or q.get("文本", [""])[0] or
                        q.get("query", [""])[0] or q.get("问", [""])[0] or "")
                if not text:
                    return self._send({"错误": "没有给 text/文本 参数"}, 400)
                body = {"差分得到": (q.get("差分得到", [None])[0]),
                        "差分关": (q.get("差分关", ["0"])[0])}
                try:
                    if "得到们" in q:
                        body["得到们"] = json.loads(q["得到们"][0])
                    if "差分尺" in q:
                        原尺 = q["差分尺"][0]
                        body["差分尺"] = (False if str(原尺).strip().lower() in ("false", "0", "off")
                                           else json.loads(原尺))
                    尺 = 生产差分尺(body)
                    根得到 = _生产根得到(body, 尺)
                except (TypeError, ValueError, json.JSONDecodeError) as e:
                    return self._send({"错误": str(e), "状态": "UNKNOWN"}, 400)
                self._send_sse(chat_stream(text, 差分尺=尺, 根差分得到=根得到))
                return
            if p == "/权限":
                return self._send(load_auth())
            if p == "/拍":
                if ENGINE["mode"] == "yishi":
                    s = ENGINE["yishi"]
                    if s is None:
                        return self._send({"错误": "尚未新建一式会话，先 POST /新跑 mode=yishi"}, 400)
                    n = min(int(q.get("n", ["1"])[0]), 2000)
                    with LOCK:
                        before = s.状态()["拍"]; st = s.拍(n); after = st["拍"]
                    st["模式"] = "yishi"
                    return self._send({"走了": after - before, "ev": after, "摘要": st})
                if SIM is None: return self._send({"错误": "尚未新建模型"}, 400)
                n = min(int(q.get("n", ["1"])[0]), 2000)
                with LOCK:
                    total = SIM.pump["段"][0]["事件"]
                    if SIM.ev + n > total: SIM.pump["段"][0]["事件"] = SIM.ev + n
                    recs = []
                    for _ in range(n):
                        recs.append(SIM.step(host.seg_at(SIM.pump, SIM.ev + 1)))
                    keep(recs)
                    result = brief(SIM)
                return self._send({"走了": n, "ev": SIM.ev, "摘要": result})
            if p == "/产物":
                since = int(q.get("since", ["0"])[0] or 0)
                with ART_LOCK:
                    items = [dict(a) for a in ARTIFACTS if a["序"] > since]
                return self._send({"产物": items, "末序": _ART_SEQ})
            if p == "/家档账":
                分子账 = _载分子账()
                账 = 家档账径()
                if not os.path.exists(账):
                    return self._send({"账": "家档.mzk", "面": [], "分子池": 0})
                面, 池 = 分子账.面表(账)
                return self._send({"账": "家档.mzk", "面": 面, "分子池": 池,
                                   "字节": os.path.getsize(账)})
            if p == "/家档片":
                分子账 = _载分子账()
                账 = 家档账径()
                if not os.path.exists(账): return self._send({"错误": "家档账还没有面"}, 400)
                面 = q.get("面", [""])[0]; 起 = int(q.get("起", ["0"])[0] or 0)
                数 = min(int(q.get("数", ["1"])[0] or 1), 64)
                try: 字节 = 分子账.取片(账, 面, 起, 数)
                except KeyError: return self._send({"错误": "没有这个面：%s" % 面}, 400)
                return self._send({"面": 面, "起": 起, "数": 数, "文": 字节.decode("utf-8", "replace")})
            if p == "/运行列表":
                out = []
                for d in sorted(glob.glob(os.path.join(DATA, "输出", "*"))):
                    s = os.path.join(d, "摘要.json")
                    if not os.path.isfile(s): continue
                    try: summary = json.load(open(s, encoding="utf-8"))
                    except Exception: summary = {"读取错误": "摘要损坏"}
                    name = os.path.basename(d)
                    if "ev" not in summary and "事件数" in summary:
                        summary["ev"] = summary["事件数"]
                    out.append({"目录": name, "摘要": summary,
                                "可恢复": os.path.isfile(os.path.join(d, "断点.json"))})
                return self._send(out)
            if p == "/日志":
                run = q.get("运行", q.get("run", [""]))[0]
                run_dir = _safe_run_dir(run)
                if run_dir is None:
                    return self._send({"错误": "运行名非法"}, 400)
                md = os.path.join(run_dir, "逐拍账.md")
                gz = os.path.join(run_dir, "逐拍账.jsonl.gz")
                event_gz = os.path.join(run_dir, "事件日志.jsonl.gz")
                try:
                    a = max(0, int(q.get("起", q.get("from", ["0"]))[0] or 0))
                    b = min(max(a, int(q.get("止", q.get("to", ["200"]))[0] or 200)), a + 2000)
                except ValueError:
                    return self._send({"错误": "起/止须为整数"}, 400)
                rows = []
                want_raw = q.get("原始", q.get("raw", ["0"]))[0] in ("1", "true", "yes")
                if os.path.isfile(md) and not want_raw:
                    k = -1
                    with open(md, encoding="utf-8") as f:
                        for line in f:
                            if not line.strip() or line.startswith("#"): continue
                            k += 1
                            if k >= b: break
                            if k >= a: rows.append(_parse_tick(line.rstrip("\n")))
                    return self._send(rows)
                log_path = gz if os.path.isfile(gz) else event_gz
                if os.path.isfile(log_path):
                    k = -1
                    with gzip.open(log_path, "rt", encoding="utf-8") as f:
                        for line in f:
                            if not line.strip(): continue
                            k += 1
                            if k >= b: break
                            if k >= a:
                                row = json.loads(line)
                                rows.append(row.get("原始", row) if isinstance(row, dict) else row)
                    return self._send(rows)
                return self._send({"错误": "无此运行日志"}, 404)
            if p == "/音符":
                run = q.get("运行", q.get("run", [""]))[0]
                run_dir = _safe_run_dir(run)
                if run_dir is None:
                    return self._send({"错误": "运行名非法"}, 400)
                notes_path = os.path.join(run_dir, "音符.notes.json")
                if os.path.isfile(notes_path):
                    try:
                        return self._send(json.load(open(notes_path, encoding="utf-8")))
                    except Exception as e:
                        return self._send({"错误": "音符档读取失败：%s" % e}, 500)
                log_path = next((x for x in (os.path.join(run_dir, "事件日志.jsonl.gz"),
                                             os.path.join(run_dir, "逐拍账.jsonl.gz"))
                                 if os.path.isfile(x)), None)
                if not log_path:
                    return self._send({"错误": "此运行尚无音符或事件日志，先落盘"}, 404)
                try:
                    yf = _load_yinfu()
                    with gzip.open(log_path, "rt", encoding="utf-8") as f:
                        rows = [json.loads(line) for line in f if line.strip()]
                    rows = [r.get("原始", r) for r in rows]
                    return self._send(yf.summarize(rows))
                except Exception as e:
                    return self._send({"错误": "音符生成失败：%s" % e}, 500)
            if p == "/口岸":
                # 罪七·口岸状态：暴露环境自检测四栏（实探，不透支）
                return self._send(_口岸环境自检测(type(self).cfg))
            if p == "/审计":
                # 罪六·审计：返回鉴权审计记录（落盘·重启不丢）
                return self._send({"总条数": len(_读审计(5000)),
                                   "条": _读审计(int(q.get("limit", ["200"])[0] or 200))})
            if p == "/总览":
                # 令二·管理后台总览：内存/RSS/缓存/记忆库/审计/家档
                import resource
                rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                # 记忆库统计
                mem_stats = {"条数": 0, "字节": 0}
                if SIM is not None:
                    mem_stats["条数"] = len(SIM.mem_react)
                    try:
                        mem_stats["字节"] = sum(
                            len(json.dumps(r, ensure_ascii=False).encode("utf-8"))
                            for r in SIM.mem_react)
                    except Exception: pass
                # 家档账
                zhang = 家档账径()
                家档字节 = os.path.getsize(zhang) if zhang and os.path.exists(zhang) else 0
                return self._send({
                    "t": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "rss_kb": rss_kb,
                    "rss_mb": round(rss_kb / 1024, 1),
                    "记忆库": mem_stats,
                    "产物队列": len(ARTIFACTS),
                    "审计条数": len(_读审计(5000)),
                    "家档字节": 家档字节,
                    "运行目录数": len(glob.glob(os.path.join(DATA, "输出", "*"))),
                    "令牌已设": bool(load_config().get("令牌")),
                    "并发锁状态": "活",
                })
            if p == "/限额":
                # 令二·限额与告警：每件超阈亮黄/红
                cfg = load_config()
                限 = cfg.get("限额", {
                    "记忆库条数上限": 10000,
                    "记忆库字节上限MB": 50,
                    "RSS上限MB": 512,
                })
                # 实值对比
                import resource
                rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
                实 = {"rss_mb": round(rss_mb, 1), "rss阈_mb": 限.get("RSS上限MB", 512)}
                实["rss_状态"] = "红" if rss_mb > 实["rss阈_mb"] else ("黄" if rss_mb > 实["rss阈_mb"] * 0.8 else "绿")
                mem_n = len(SIM.mem_react) if SIM else 0
                实["记忆条数"] = mem_n
                实["记忆阈"] = 限.get("记忆库条数上限", 10000)
                实["记忆状态"] = "红" if mem_n > 实["记忆阈"] else ("黄" if mem_n > 实["记忆阈"] * 0.8 else "绿")
                return self._send({"限额": 限, "实值": 实})
            if p == "/外接器":
                return self._send(外接器清单())
            if p == "/权重库":
                return self._send(权重库列表())
            if p == "/抓取状态":
                return self._send(抓取状态())
            if p == "/路由表":
                return self._send({
                    "读路由": [
                        "/状态 当前模型摘要",
                        "/场域编程 场域备忘、动作、权重、睡窗与归纳（别名 /field-code）",
                        "/细胞 细胞列表",
                        "/记忆?胞=-1&limit=200 记忆库",
                        "/借阅 借阅证",
                        "/知识库 分子链层目录",
                        "POST /知识检索 {文本,top} → 只读检索非近似分子命中（1..8）",
                        "/权限 抓取权限",
                        "/拍?n=1 推进拍数（带锁）",
                        "/产物?since=0 产物队列",
                        "/家档账 /家档片 分子账面表和切片",
                        "/运行列表 历史运行目录（含 可恢复 标记）",
                        "/日志?运行=X&起=0&止=200 指定运行逐拍账",
                        "/音符?运行=X 指定运行音符（无档则从真日志生成）",
                        "/外接器 统一外接器清单（开关状态，不含密钥）",
                        "/权重库 自动识别展开的权重库列表（只读，含类型/可用/启用/前缀）",
                        "/抓取状态 后台实时抓取轮次与最近结果（只读）",
                        "/路由表 本路由表（你正在读的）",
                    ],
                    "写路由": [
                        "POST /新跑 → 新建本模型训练会话（细胞仿真）",
                        "POST /一键训练 {拍数?,续训?,落盘?} → 新建/续训细胞仿真到目标拍数并可选落盘（训练实时态读 GET /状态）",
                        "POST /场域编程 {需求,断言,输入?,资料?} → 组合验证；{动作:推进睡窗,拍数:3} → 空拍归纳（敏感·令牌）",
                        "POST /存档 → 断点存档",
                        "POST /读档 {档} → 读取存档/断点（敏感·令牌）",
                        "POST /恢复 {运行} → 恢复指定输出运行的 断点.json（敏感·令牌）",
                        "POST /落盘 → 追加逐拍账、音符和可恢复断点",
                        "POST /重载 → 重载榜样清单",
                        "POST /对话 {文本} → 分子链检索（整包）",
                        "GET  /对话/流式?文本=… → SSE 流式逐句",
                        "POST /投喂 {文件:路径|路径[], 模态?} → 加知识（敏感·令牌）",
                        "POST /主权 {动作:解锁|立锁|收回执行柱|回收, 对象?, 寿命?} → 主权当次签发（敏感·令牌）",
                        "POST /外接器 {名,请求} → 调一个外接器，结果入记忆账（敏感·令牌）",
                        "POST /工具/抓取 {网址} → 外部抓取（敏感·令牌）",
                        "POST /权限 {域,日限,可调,写} → 写权限（敏感·令牌）",
                    ],
                    "鉴权": "敏感路由（场域编程/投喂/抓取/权限/读档/恢复/配置）只认 Authorization: Bearer <令牌>；body 或 URL 带 token 一律拒",
                    "CORS": "白名单在 总线配置.json 的 允许跨域，* = 全放行",
                    "并发": "写路由包在 threading.RLock 内",
                })
            return self._send({"错误": "未知路由，请读 /路由表"}, 404)
        except Exception as e:
            return self._send({"错误": str(e)}, 500)

    # ASCII 别名 → 中文路由映射（urllib.request 需全 ASCII URL）
    _ALI = {
        "/route-table": "/路由表", "/api": "/路由表",
        "/new-run": "/新跑", "/one-click-train": "/一键训练", "/train-once": "/一键训练",
        "/field-code": "/场域编程",
        "/chat": "/对话", "/chat/stream": "/对话/流式",
        "/knowledge": "/知识库", "/knowledge-search": "/知识检索", "/status": "/状态",
        "/cell": "/细胞", "/memory": "/记忆", "/loan": "/借阅",
        "/snapshot": "/拍", "/archive": "/存档", "/load": "/读档", "/resume": "/恢复",
        "/persist": "/落盘", "/reload": "/重载",
        "/feed": "/投喂", "/fetch": "/工具/抓取",
        "/permission": "/权限", "/config": "/配置",
        "/manifest": "/家档片", "/log": "/日志", "/runs": "/运行列表", "/notes": "/音符",
        "/port": "/口岸", "/audit": "/审计",
        "/overview": "/总览", "/quota": "/限额",
        "/weight-libs": "/权重库", "/auto-fetch-status": "/抓取状态",
    }

    def do_POST(self):
        u = urlparse(self.path); p = self._ALI.get(unquote(u.path), unquote(u.path)); body = self._body()
        global SIM, LAST_REC, CURRENT_RUN
        if body is None:
            return self._send({"错误": "请求体超 1MB 上限"}, 413)
        try:
            # -------- 敏感路由鉴权（口岸·一卡三态·默认拒入）--------
            if p in ("/投喂", "/工具/抓取", "/权限", "/读档", "/恢复", "/配置", "/场域编程", "/外接器", "/主权"):
                ok, err = _check_token(self, body, type(self).cfg)
                if not ok:
                    return self._send({"错误": err}, 401)

            if p == "/主权":
                # 判据 DS：主权当次签发（解／立锁、收回执行柱、记律版），只能由持令牌的总司令给。
                动作 = str(body.get("动作") or "").strip()
                if 动作 not in ("解锁", "立锁", "收回执行柱", "回收"):
                    return self._send({"错误": "动作只能是 解锁／立锁／收回执行柱／回收"}, 400)
                前律 = _律版()
                r = 主权(动作, body.get("对象") or "", body.get("寿命") or "本轮")
                r["换律前"] = 前律
                # 主权本身也是一条事件：可回放、可追责；不写第二份账。
                try:
                    账 = _记账()
                    文 = json.dumps({"主权": r.get("主权"), "动作": 动作,
                                     "对象": r.get("对象"), "寿命": r.get("寿命"),
                                     "律版前": 前律, "律版后": r.get("律版"),
                                     "执行柱": r.get("执行柱")}, ensure_ascii=False)
                    账.入流(文, 源="总司令", 题="主权:%s" % 动作, 权=0.0)
                except Exception:
                    pass
                _审计("主权:" + 动作, "/主权", self.client_address[0], str(body.get("对象") or ""))
                return self._send(r)

            if p == "/场域编程":
                import 场域编程
                try:
                    with LOCK:
                        if ENGINE["coding"] is None:
                            ENGINE["coding"] = _场域会话()
                        动作 = str(body.get("动作") or "")
                        if 动作 == "推进睡窗":
                            result = ENGINE["coding"].推进睡窗(body.get("拍数", 3))
                        elif 动作:
                            raise ValueError("场域编程动作只支持：推进睡窗")
                        else:
                            result = ENGINE["coding"].执行(
                                需求=body.get("需求", body.get("need", "")),
                                断言=body.get("断言", body.get("asserts")),
                                输入=body.get("输入", ""), 资料=body.get("资料"),
                                功能=body.get("功能", "代码/表格"),
                                目标=body.get("目标", "str"), 起点=body.get("起点", "any"),
                                最长链=body.get("最长链", 4), 联想=body.get("联想", True))
                    return self._send(result)
                except 场域编程.睡窗拒工 as e:
                    return self._send({"错误": str(e)}, 409)
                except ValueError as e:
                    return self._send({"错误": str(e)}, 400)

            if p == "/一键训练":
                def _旗(v, 缺=False):
                    if v is None: return 缺
                    if isinstance(v, bool): return v
                    if isinstance(v, (int, float)): return bool(v)
                    return str(v).strip().lower() in ("1", "true", "yes", "on", "是")
                try:
                    目标 = int(body.get("拍数", body.get("目标", 300)))
                except (TypeError, ValueError):
                    return self._send({"错误": "拍数必须是整数"}, 400)
                if 目标 < 1 or 目标 > 100000:
                    return self._send({"错误": "拍数必须在 1–100000 之间"}, 400)
                续训 = _旗(body.get("续训"), False)
                落盘 = _旗(body.get("落盘"), True)
                if 续训 and (ENGINE["mode"] == "yishi" or SIM is None):
                    return self._send({"错误": "没有可续训的细胞会话；请先不带续训新建，或退出 yishi 模式"}, 400)
                # 判据 CF6：训练一次只跑一个，但每片让出 LOCK，对话可插进来按当前账作答
                if not TRAIN_LOCK.acquire(blocking=False):
                    return self._send({"错误": "已有训练在跑，等它跑完再来"}, 409)
                try:
                    with LOCK:
                        pump = None
                        if not 续训:
                            SIM, pump = new_sim(目标)
                            ENGINE["mode"] = "cell"; ENGINE["yishi"] = None
                            RECS.clear(); LAST_REC = None; CURRENT_RUN = None
                        else:
                            pump = SIM.pump
                        起点 = SIM.ev
                        sim0 = SIM
                    差 = max(0, 目标 - 起点)
                    入流数 = 0
                    if 差:
                        with LOCK:
                            total = pump["段"][0]["事件"]
                            if SIM.ev + 差 > total:
                                pump["段"][0]["事件"] = SIM.ev + 差
                        块 = []
                        剩余 = 差
                        while 剩余 > 0:
                            n = min(25, 剩余)
                            句们 = []
                            with LOCK:
                                if SIM is not sim0:
                                    raise ValueError("训练期间模型被换掉（/新跑 或 /读档），本次训练中止")
                                for _ in range(n):
                                    rec = SIM.step(host.seg_at(pump, SIM.ev + 1))
                                    块.append(rec)
                                    stim = rec.get("stim") if isinstance(rec.get("stim"), dict) else {}
                                    句 = stim.get("句")
                                    if isinstance(句, str) and 句.strip():
                                        句们.append(句)
                                    if len(块) >= 10:
                                        keep(块); 块 = []
                            剩余 -= n
                            # 这片事件进同一份账（源=榜样）；出锁写入，对话不被账本卡住
                            入流数 += _账入流(句们, 源="榜样")
                            time.sleep(0)
                        if 块:
                            keep(块)
                    落盘结果 = None
                    with LOCK:
                        if 落盘 and RECS:
                            n = len(RECS)
                            run_dir, summary = write_run(CURRENT_RUN)
                            RECS.clear()
                            CURRENT_RUN = os.path.basename(run_dir)
                            _json_dump(os.path.join(run_dir, "断点.json"), _checkpoint(SIM))
                            记产物(run_dir)
                            落盘结果 = {"目录": os.path.basename(run_dir), "拍": n,
                                        "累计拍": summary.get("逐拍账条数"),
                                        "分支另存": bool(summary.get("分支另存")),
                                        "摘要": summary}
                        elif 落盘:
                            落盘结果 = {"跳过": True, "原因": "已达目标且无新拍可落"}
                        状态 = brief(SIM)
                        result = {"走了": 差, "ev": SIM.ev, "目标": 目标,
                                  "到达目标": SIM.ev >= 目标, "续训": 续训,
                                  "入流": 入流数,
                                  "摘要": 状态, "状态": 状态, "落盘": 落盘结果,
                                  "说明": "一键训练：细胞仿真实时态；每拍文本同入记忆账（源=榜样）；"
                                          "可随时 GET /状态、/细胞、/记忆，或 POST /对话"}
                finally:
                    TRAIN_LOCK.release()
                return self._send(result)

            if p == "/新跑":
                mode = str(body.get("mode", body.get("模式", "cell")) or "cell")
                if mode not in ("cell", "yishi"):
                    return self._send({"错误": "mode 只能是 cell / yishi"}, 400)
                nev = max(0, min(int(body.get("拍数", 300)), 100000))
                with LOCK:
                    if mode == "yishi":
                        import 引擎门面
                        ENGINE["yishi"] = 引擎门面.一式会话(有锚=bool(body.get("有锚", True)))
                        ENGINE["mode"] = "yishi"
                        RECS.clear(); LAST_REC = None; CURRENT_RUN = None
                        if nev:
                            ENGINE["yishi"].拍(nev)
                        st = ENGINE["yishi"].状态(); st["模式"] = "yishi"
                        return self._send({"走了": st["拍"], "ev": st["拍"], "摘要": st})
                    SIM, pump = new_sim(nev)
                    ENGINE["mode"] = "cell"; ENGINE["yishi"] = None
                    RECS.clear(); LAST_REC = None; CURRENT_RUN = None
                    recs = []
                    for _ in range(nev):
                        recs.append(SIM.step(host.seg_at(pump, SIM.ev + 1)))
                    keep(recs)
                    result = brief(SIM)
                return self._send({"走了": nev, "ev": SIM.ev, "摘要": result})

            if p == "/存档":
                if ENGINE["mode"] == "yishi":
                    s = ENGINE["yishi"]
                    if s is None:
                        return self._send({"错误": "尚未新建一式会话"}, 400)
                    with LOCK:
                        st = s.状态()
                        fn = os.path.join(DATA, "存档", "一式_%s_%d拍.json" % (time.strftime("%Y%m%d_%H%M%S"), st["拍"]))
                        os.makedirs(os.path.dirname(fn), exist_ok=True)
                        _json_dump(fn, {**st, "可续跑": False,
                                        "说明": "一式快照只存状态，不含引擎内部结构，不能 /读档 续跑"})
                        记产物(fn)
                    return self._send({"档": os.path.relpath(fn, DATA), "ev": st["拍"], "可续跑": False})
                if SIM is None: return self._send({"错误": "尚未新建模型"}, 400)
                with LOCK:
                    fn = os.path.join(DATA, "存档", "存档_%s_%d拍.json" % (time.strftime("%Y%m%d_%H%M%S"), SIM.ev))
                    os.makedirs(os.path.dirname(fn), exist_ok=True)
                    _json_dump(fn, _checkpoint(SIM))
                    记产物(fn)
                return self._send({"档": os.path.relpath(fn, DATA), "ev": SIM.ev})

            if p == "/读档":
                fn = str(body.get("档", "") or "")
                # 路径白名单：只许 存档/ 与 输出/ 之下，禁绝对路径跳盘、禁 ..
                根 = os.path.realpath(DATA)
                允许 = [os.path.join(根, "存档"), os.path.join(根, "输出")]
                cand = os.path.realpath(fn if os.path.isabs(fn) else os.path.join(DATA, fn))
                if not any(cand == a or cand.startswith(a + os.sep) for a in 允许):
                    return self._send({"错误": "档路径越界（只许 存档/ 与 输出/ 之下）"}, 403)
                if not cand.endswith(".json") or not os.path.isfile(cand):
                    return self._send({"错误": "无此档"}, 400)
                st = json.load(open(cand, encoding="utf-8"))
                if st.get("种类") == "一式断言":
                    return self._send({"错误": "一式快照不可续跑（只存状态）；请用 POST /新跑 mode=yishi 重建"}, 400)
                with LOCK:
                    SIM, pump = _restore_state(st)
                    ENGINE["mode"] = "cell"; ENGINE["yishi"] = None
                    RECS.clear()
                    LAST_REC = st.get("最近账") if isinstance(st.get("最近账"), dict) else None
                    CURRENT_RUN = st.get("当前运行") if isinstance(st.get("当前运行"), str) else None
                    if CURRENT_RUN and _safe_run_dir(CURRENT_RUN) is None: CURRENT_RUN = None
                return self._send(brief(SIM))

            if p == "/恢复":
                run = str(body.get("运行", body.get("目录", "")) or "")
                run_dir = _safe_run_dir(run)
                if run_dir is None:
                    return self._send({"错误": "运行名非法"}, 400)
                cand = os.path.join(run_dir, "断点.json")
                if not os.path.isfile(cand):
                    return self._send({"错误": "此运行没有可恢复断点；旧日志只能查看，不能据此恢复细胞状态"}, 404)
                try:
                    st = json.load(open(cand, encoding="utf-8"))
                    with LOCK:
                        SIM, pump = _restore_state(st)
                        RECS.clear()
                        LAST_REC = st.get("最近账") if isinstance(st.get("最近账"), dict) else None
                        CURRENT_RUN = os.path.basename(run_dir)
                except Exception as e:
                    return self._send({"错误": "断点读取失败：%s" % e}, 400)
                return self._send({"恢复": os.path.basename(run_dir), "摘要": brief(SIM)})

            if p == "/落盘":
                if SIM is None: return self._send({"错误": "尚未新建模型"}, 400)
                if not RECS and CURRENT_RUN:
                    summary_path = os.path.join(DATA, "输出", CURRENT_RUN, "摘要.json")
                    summary = json.load(open(summary_path, encoding="utf-8")) if os.path.isfile(summary_path) else {}
                    return self._send({"目录": CURRENT_RUN, "拍": 0,
                                       "累计拍": summary.get("逐拍账条数"),
                                       "重复落盘": True, "摘要": summary, "状态": brief(SIM)})
                if not RECS:
                    return self._send({"错误": "还没有可落盘的新拍；请先推进"}, 400)
                with LOCK:
                    n = len(RECS)
                    run_dir, summary = write_run(CURRENT_RUN)
                    RECS.clear()
                    CURRENT_RUN = os.path.basename(run_dir)
                    # 摘要和断点中的当前运行以最终可能分支另存的目录为准
                    _json_dump(os.path.join(run_dir, "断点.json"), _checkpoint(SIM))
                记产物(run_dir)
                return self._send({"目录": os.path.basename(run_dir), "拍": n,
                                   "累计拍": summary.get("逐拍账条数"),
                                   "分支另存": bool(summary.get("分支另存")),
                                   "摘要": summary, "状态": brief(SIM)})

            if p == "/重载":
                return self._send(reload_manifest())

            if p == "/入流":
                query = (body.get("文本") or body.get("问") or body.get("text")
                         or body.get("query") or "")
                try:
                    尺 = 生产差分尺(body)
                    根得到 = _生产根得到(body, 尺)
                except (TypeError, ValueError) as e:
                    return self._send({"错误": str(e), "状态": "UNKNOWN"}, 400)
                res, code = chat_ingest(
                    query, 源=body.get("源") or "真人", 权=body.get("权", 1.0),
                    维=body.get("维"), 题=body.get("题"), 差分得到=根得到,
                    边差分尺=尺)
                return self._send(res, code)

            if p == "/对话":
                query = (body.get("文本") or body.get("问") or body.get("text")
                         or body.get("query") or "")
                materials = body.get("网页材料")
                if materials is None:
                    materials = body.get("临时材料")
                # 判据 DU2：全扫默认不存在；只有总司令当次显式要（g=1／允许全扫=true）才开。
                # 请求体里写了 g 就照写（开或关都认，不许把假关闭当没写），并落一笔独立 Trace。
                全扫, 原值 = _显式全扫(body)
                # 判据 DU4：请求体 g 只是「全扫意图」，不是授权。根权只认 Authorization: Bearer <令牌>
                # （总司令当次给）。游客、界面开关、模型申请都不能自助开启。
                if 全扫 and not _是总司令(self, type(self).cfg):
                    全扫 = False
                    _审计("全扫拒", "/对话", self.client_address[0],
                          备注="请求体 g=%r 但无总司令令牌" % (原值,))
                    return self._send({"错误": "全扫需要总司令授权：带 Authorization: Bearer <令牌>；"
                                              "请求体 g=1 只是意图，不构成授权", "全扫允许": False}, 403)
                if 原值 is not None:
                    _审计("全扫开" if 全扫 else "全扫关", "/对话",
                          来源=self.client_address[0], 备注="请求体 g=%r" % (原值,))
                # 判据 DT3：模式由总司令当次给——默认为「自动」；写「手动」就只认点名工具。
                模式 = "手动" if str(body.get("模式") or "").strip() in ("手动", "manual", "手动选择") else "自动"
                if body.get("模式") is not None:
                    _审计("模式:%s" % 模式, "/对话", 来源=self.client_address[0],
                          备注="请求体 模式=%r" % (body.get("模式"),))
                # 判据 DT4：深度当次给——"快" 只点种子层；数字=最多几层；不给=传到收束。
                深度 = body.get("深度")
                if 深度 is None and body.get("快"):
                    深度 = "快"
                try:
                    尺 = 生产差分尺(body)
                    根得到 = _生产根得到(body, 尺)
                except (TypeError, ValueError) as e:
                    return self._send({"错误": str(e), "状态": "UNKNOWN"}, 400)
                res, code = chat_query(query, materials, body.get("窗口"), 允许全扫=全扫,
                                       模式=模式, 深度=深度, 差分尺=尺, 根差分得到=根得到)
                return self._send(res, code)

            if p == "/知识检索":
                query = (body.get("文本") or body.get("问") or body.get("text")
                         or body.get("query") or "")
                res, code = knowledge_query(query, body.get("top", 4))
                return self._send(res, code)

            if p == "/对话/流式":
                text = body.get("文本") or body.get("问") or body.get("text") or body.get("query") or ""
                if not text:
                    return self._send({"错误": "没有给文本"}, 400)
                try:
                    尺 = 生产差分尺(body)
                    根得到 = _生产根得到(body, 尺)
                except (TypeError, ValueError) as e:
                    return self._send({"错误": str(e), "状态": "UNKNOWN"}, 400)
                self._send_sse(chat_stream(text, 差分尺=尺, 根差分得到=根得到))
                return  # _send_sse 自己写响应

            if p == "/投喂":
                files = body.get("文件") or []
                if isinstance(files, str): files = [files]
                if not isinstance(files, list) or not files or \
                        any(not isinstance(x, (str, os.PathLike)) or not str(x).strip() for x in files):
                    return self._send({"错误": "文件必须是非空路径字符串或路径数组"}, 400)
                forced = body.get("模态")
                if forced not in (None, "图", "声", "文"):
                    return self._send({"错误": "模态只能是 图/声/文"}, 400)
                with LOCK:  # 投喂改清单+重建库，必须包锁
                    return self._send(feed_files(files, forced))

            if p == "/外接器":
                名 = str(body.get("名") or "").strip()
                if not 名:
                    return self._send({"错误": "没有给外接器名"}, 400)
                res, code = 外接器调用(名, body.get("请求"))
                return self._send(res, code)

            if p == "/工具/抓取":
                url = body.get("网址") or body.get("url") or ""
                if not url: return self._send({"错误": "没有给网址"}, 400)
                with LOCK:  # 抓取改日限额落盘
                    res, code = tool_fetch(url)
                return self._send(res, code)

            if p == "/权限":
                with LOCK:
                    r = save_auth(body.get("域"), body.get("日限"), body.get("可调"), body.get("写"))
                    save_config(type(self).cfg)
                return self._send(r)

            if p == "/配置":
                # 运行时改配置
                for k in ("允许跨域", "令牌", "日限默认", "已签卡", "限额"):
                    if k in body: type(self).cfg[k] = body[k]
                save_config(type(self).cfg)
                return self._send(type(self).cfg)

            return self._send({"错误": "未知路由，请读 GET /路由表"}, 404)
        except Exception as e:
            return self._send({"错误": str(e)}, 500)

def serve(port=8765):
    reload_manifest()
    cfg = load_config()
    环境 = _口岸环境自检测(cfg)
    print("=== 口岸起机规程 V1.2 ===", flush=True)
    if "错" in 环境:
        print("  环境: 探测异常 — %s" % 环境.get("错"), flush=True)
        print("  放行: 读/写/问/说/时钟（内置）", flush=True)
        print("  考察: 未探明（探测坏了不装平安）", flush=True)
        print("  缺口: 未探明", flush=True)
    else:
        print("  环境: 台=%s  py=%s  探测=%s" % (
            环境.get("台", "?"), 环境.get("py", "?"), 环境.get("探测", "?")), flush=True)
        print("  放行: %s" % " / ".join(环境.get("放行", [])), flush=True)
        考 = 环境.get("考察", []); 缺 = 环境.get("缺口", [])
        print("  考察(探到未签卡): %s" % (" ".join(考) if 考 else "无"), flush=True)
        print("  缺口(未探到): %s" % (" ".join(缺) if 缺 else "无"), flush=True)
        print("  归化表钉: %s" % 环境.get("归化表钉", "?"), flush=True)
    # 罪三·起机无令牌 = 拒绝起机（纪律闸·默认拒入）
    if not cfg.get("令牌"):
        print("  令牌: ❌ 未设 — 口岸拒入！去总线配置.json 设 令牌=… 再起", flush=True)
        print("==========================", flush=True)
        print("口岸拒入：令牌未设，服务不起。", flush=True)
        return
    print("  令牌: ✅ 已设（敏感路由需令牌）", flush=True)
    cors = cfg.get("允许跨域", [])
    print("  CORS白名单: %s" % cors, flush=True)
    抓 = _启后台抓取(cfg)
    if 抓 is not None:
        print("  后台抓取: ✅ 已开（间隔 %s 秒，来源配置见 连接来源.json）" % _自动抓取.get("间隔秒"),
              flush=True)
    print("==========================", flush=True)
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    try: print("接口总线已开：http://127.0.0.1:%d  （Ctrl+C 停）" % port, flush=True)
    except Exception: pass
    srv.serve_forever()

if __name__ == "__main__":
    serve(int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 8765)
