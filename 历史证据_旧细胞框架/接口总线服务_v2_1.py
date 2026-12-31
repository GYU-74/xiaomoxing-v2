#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""接口总线服务 · 小模型·本地版 v2 —— 分子链检索内核
三标尺判决版：苹果流畅 / 微信便利 / 安卓开放
──────────────────────────────────────────────────────
路由表（RESTful）：

  读路由（GET / POST 均可，无锁，无鉴权）：
    /状态       → 当前模型摘要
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
    /存档           → 断点存档（锁内）
    /读档           → 读取断点（锁内）
    /落盘           → 落盘成档（锁内）
    /重载           → 重载榜样清单
    /对话           → 分子链检索（可 SSE 流式）
    /对话/流式      → SSE 逐句流出
    /投喂           → 加知识进库（敏感：需令牌）
    /工具/抓取      → 外部抓取（敏感：需令牌）
    /权限           → 写权限（敏感：需令牌）

  鉴权：敏感路由（投喂/抓取/权限/读档/配置）只认 Authorization: Bearer <令牌>
        body 或 URL 带令牌一律拒；无令牌的起机直接拒起
  CORS：白名单 * 本地回环 + 配置文件里的 允许跨域 列表
  并发：LOCK 是 threading.RLock，所有写路由必须包在 `with LOCK:` 里
  流式：/对话/流式 返回 text/event-stream，每句一条 event
──────────────────────────────────────────────────────
"""
import sys, os, json, time, gzip, glob, re, threading, statistics, hashlib, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote
import importlib.util

# ======== 路径常量 ========
DATA = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(DATA, "04_榜样输入清单.json")
MOL_TXT = os.path.join(DATA, "01_细胞源式主件.txt")
ENV_TXT = os.path.join(DATA, "02_环境源式主件.txt")
PUMP_JSON = os.path.join(DATA, "03_事件泵源式.txt")
ZHOU = os.path.join(DATA, "05_宿主解释器.py")  # 周式宿主
WORKSPACE = os.path.abspath(os.path.join(DATA, "..", "..", "工作区.json"))
CONFIG_PATH = os.path.join(DATA, "总线配置.json")
DAY_LIMIT_PATH = os.path.join(DATA, "输出", "日限.json")  # 落盘！
AUDIT_PATH = os.path.join(DATA, "输出", "_审计.jsonl")   # 鉴权审计落盘

# ======== 配置 ========
# 口岸默认：默认拒入（一卡三态·口岸白名单合并制 V1.1）
# 放行 = localhost + 配置里显式列的；其余默认缺口
def load_config():
    cfg = {"允许跨域": ["http://127.0.0.1", "http://localhost"], "令牌": "", "日限默认": 5,
           "已签卡": [], "网络白名单": [],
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
ART_LOCK = threading.Lock()
SIM = None                          # 当前模型（细胞仿真）
RECS = []                           # 逐拍账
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

# ======== 分子链检索（条件加载） ========
_MR = None
def _load_mr():
    global _MR
    if _MR is None:
        spec = importlib.util.spec_from_file_location(
            "mr", os.path.join(DATA, "分子链检索.py"))
        _MR = importlib.util.module_from_spec(spec); spec.loader.exec_module(_MR)
    return _MR

# ======== 分子账（条件加载） ========
_分子账 = None
def _载分子账():
    global _分子账
    if _分子账 is None:
        spec = importlib.util.spec_from_file_location(
            "分子账", os.path.join(DATA, "分子账.py"))
        _分子账 = importlib.util.module_from_spec(spec); spec.loader.exec_module(_分子账)
    return _分子账

# ======== 接口生态 · 三件套（适配器登记/网络口子/开房互聊）========
# 件与总线同目录，importlib 动态载入（静态扫只认 import 语句，不误伤本地件）
_ECO = None
def _载生态():
    global _ECO
    if _ECO is None:
        spec = importlib.util.spec_from_file_location(
            "接口生态_三件套", os.path.join(DATA, "接口生态_三件套.py"))
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        _ECO = m.生态(DATA, load_config)
    return _ECO

# ======== 榜样清单 & 分子链库 ========
def reload_manifest():
    global MANIFEST
    try: MANIFEST = json.load(open(MANIFEST, encoding="utf-8"))
    except Exception: MANIFEST = []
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

# ======== 对话（分子链检索） ========
def chat_query(text):
    """整包返回：查分子链库 → 给前 3 句"""
    if not text or not text.strip():
        return {"答": "…", "命": [], "层": []}, 200
    try:
        mr = _load_mr()
        r = mr.天花板检索(text.strip(), os.path.join(DATA, "分子链库"), top=3)
        命中 = r.get("命中", [])
        if 命中:
            return {"答": "；".join(h["句"] for h in 命中),
                    "命": 命中,
                    "层": r.get("层", [])}, 200
        return {"答": "没学到相关的…", "命": [], "层": []}, 200
    except FileNotFoundError:
        return {"答": "分子链库还没建，先跑 知识库填充.py --build",
                "命": [], "层": []}, 400
    except Exception as e:
        return {"答": f"检索器出错：{e}", "命": [], "层": []}, 500

def chat_stream(text):
    """SSE 流式：逐句 yield，前端可以逐句渲染"""
    r, code = chat_query(text)
    for h in r.get("命", []) or []:
        yield h["句"]
    if not r.get("命"):
        yield r["答"]

# ======== 按需精确：二段式（候选 → 精确取）·走本地分子链库，不反代壳 ========
def chat_candidates(text, top=3):
    """第一段·模糊给候选：返回带编号候选（含层/出处）。态=命中/近似/空/无库。
    看不清不硬断：零分子命中也给近似，不画杠。"""
    if not text or not text.strip():
        return {"问": "", "候选": [], "态": "空"}, 200
    try:
        mr = _load_mr()
        r = mr.天花板检索(text.strip(), os.path.join(DATA, "分子链库"), top=top)
        命中 = r.get("命中", [])
        候选 = [{"号": i, "句": h["句"], "分": h.get("分", 0), "权": h.get("权"),
                 "层": h.get("层"), "近似": h.get("近似", False)}
                for i, h in enumerate(命中)]
        return {"问": text.strip(), "候选": 候选, "态": r.get("态", "命中")}, 200
    except FileNotFoundError:
        return {"问": text, "候选": [], "态": "无库",
                "错": "分子链库还没建，先跑 知识库填充.py --build"}, 400
    except Exception as e:
        return {"问": text, "候选": [], "态": "错", "错": f"检索器出错：{e}"}, 500

def chat_precise(text, 号):
    """第二段·按需精确：传问文＋候选编号 → 取该条完整内容与出处。"""
    try:
        号 = int(号)
    except (TypeError, ValueError):
        return {"问": text, "错": "号须是整数"}, 400
    try:
        mr = _load_mr()
        c = mr.精确取(text.strip() if text else "", os.path.join(DATA, "分子链库"), 号)
        code = 400 if c.get("错") else 200
        return c, code
    except FileNotFoundError:
        return {"问": text, "错": "分子链库还没建"}, 400
    except Exception as e:
        return {"问": text, "错": f"精确取出错：{e}"}, 500

# ======== 反代：总线 /对话 → 壳 8766 /chat ========
# 规范: 未央_脑接口统一规范 v1.0 §4；注记: 壳侧施工注记 v1
# 壳只绑 127.0.0.1，令牌/审计/限额仍在总线层把守，壳回环不设防
SHELL_CHAT_URL = "http://127.0.0.1:8766/chat"

def _proxy_chat(text, session="总线默认"):
    """整包反代：总线 /对话 → POST 壳 /chat。壳入 {"session","message"}；
    壳出 {"think","action","final","tool_calls","model","rc":0}（未插电 503 rc=7）。"""
    import urllib.request, urllib.error
    body = json.dumps({"session": session, "message": str(text or "").strip()},
                      ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(SHELL_CHAT_URL, data=body,
                                 headers={"Content-Type": "application/json; charset=utf-8"},
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            obj = json.loads(resp.read().decode("utf-8"))
            if resp.status == 200 and obj.get("rc", -1) != 0: return obj, 502
            return obj, resp.status
    except urllib.error.HTTPError as e:
        try: body_ = json.loads(e.read().decode("utf-8"))
        except Exception: body_ = {"错误": str(e)}
        return body_, e.code
    except Exception as e:
        return {"rc": 9, "error": f"壳连接失败: {type(e).__name__}: {e}"}, 502

def _proxy_chat_stream(text, session="总线默认"):
    """SSE 反代：壳侧暂未提供 SSE 出口（等总线 /对话 格式回传后对齐），
    拿壳 /chat 整包 final 按句切割逐句流出。event 沿用总线现有格式
    data: {"句": "..."} 末 data: [DONE]——壳侧补版 v1.1 定稿后同步壳。"""
    obj, code = _proxy_chat(text, session)
    if code != 200:
        yield json.dumps({"错": obj.get("error") or obj}, ensure_ascii=False)
        return
    final = str(obj.get("final") or "").strip()
    if final:
        import re as _re
        PATTERN = _re.compile(r"[。；\n]+")
        sentences = [s.strip() for s in PATTERN.split(final) if s.strip()]
        if not sentences: sentences = [final]
        for s in sentences: yield s
    else:
        yield json.dumps(obj, ensure_ascii=False)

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

def feed_files(files, forced=None):
    """投喂：把文件内容逐行加进榜样清单，然后重建分子链库。"""
    added = 0
    new_items = []
    for fp in files:
        if not os.path.isabs(fp):
            fp = os.path.join(DATA, fp)
        if not os.path.isfile(fp):
            continue
        mod = forced
        if mod is None:
            if fp.lower().endswith((".png", ".jpg", ".jpeg")): mod = "图"
            elif fp.lower().endswith((".wav", ".mp3")): mod = "声"
            else: mod = "文"
        try:
            for line in open(fp, encoding="utf-8", errors="ignore"):
                s = line.strip()
                if len(s) >= 4 and not s.startswith("#"):
                    new_items.append({"模态": mod, "句": s, "来源": os.path.basename(fp)})
                    added += 1
        except Exception: continue
    if new_items:
        MANIFEST.extend(new_items)
        json.dump(MANIFEST, open(MANIFEST, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        # 重建分子链库
        try:
            mr = _load_mr()
            mr.建库(os.path.join(DATA, "榜样原件"), os.path.join(DATA, "分子链库"))
        except Exception: pass
    return {"加了": added, "模态": forced or "自动", "总条数": len(MANIFEST)}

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

def brief(sim):
    aw = [c.w for c in sim.cells if c.alive]
    last = RECS[-1] if RECS else {}
    return {"ev": sim.ev, "末活": sum(1 for c in sim.cells if c.alive),
            "总胞": len(sim.cells),
            "库": len(sim.mem_react), "借阅证": len(sim.borrow),
            "权中位": round(statistics.median(aw), 4) if aw else None,
            "训练": {"拍": sim.ev,
                     "守恒_解幅峰": last.get("solve_absmax"),
                     "自检_未解数": last.get("unsolved_n"),
                     "触发_反应数": len(last.get("react") or [])}}

def keep(recs):
    global RECS
    with LOCK: RECS.extend(recs)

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

def write_run():
    """逐拍账落盘 + 摘要。"""
    ts = time.strftime("%Y%m%d_%H%M%S")
    run_dir = os.path.join(DATA, "输出", "运行_%s" % ts)
    os.makedirs(run_dir, exist_ok=True)
    # 摘要
    summary = {"ev": SIM.ev if SIM else 0,
               "末活": sum(1 for c in SIM.cells if c.alive) if SIM else 0,
               "总胞": len(SIM.cells) if SIM else 0,
               "库": len(SIM.mem_react) if SIM else 0}
    json.dump(summary, open(os.path.join(run_dir, "摘要.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    # 逐拍账（JSON 影子档 + 家档正本）
    家档正本 = os.path.join(run_dir, "逐拍账.md")
    with open(家档正本, "w", encoding="utf-8") as f:
        f.write("# 逐拍账正本（家档格式）\n\n")
        for x in RECS:
            # 简化转家档格式
            段 = x.get("段") or x.get("seg") or x.get("P", "")
            活 = x.get("活") if "活" in x else x.get("alive", x.get("A", ""))
            f.write("V=%s\t%s\t%s\n" % (x.get("ev") or x.get("拍", ""), 段, 活))
    # JSON 影子档（兼容旧读档）
    with gzip.open(os.path.join(run_dir, "逐拍账.jsonl.gz"), "wt", encoding="utf-8") as f:
        for x in RECS:
            f.write(json.dumps({"ev": x.get("ev") or x.get("拍", 0),
                                "段": x.get("段") or x.get("seg") or x.get("P", ""),
                                "活": x.get("活") if "活" in x else x.get("alive", x.get("A", "")),
                                "原始": x}, ensure_ascii=False) + "\n")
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

def _check_token(self, body, cfg):
    """口岸·敏感路由鉴权（投喂/抓取/权限/读档/配置）。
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

# 别名归化表 V1.2：照登《别名归化表_V1_2_独立件》四条，一字不改；
# 钉用总司令词表原钉（段自标钉 5161e23aae03cb2c／独立件钉 fbfe1180eafeff7c），
# 不再自算「表钉」冒充——起机报的是正源钉。
_归化表_V12 = {
    "python3": "PY器", "python": "PY器", "py": "PY器",
    "pip3": "pip起子", "pip": "pip起子",
    "g++": "C++场", "gcc": "C++场", "cc": "C++场", "clang++": "C++场", "clang": "C++场",
    "node": "JS场", "nodejs": "JS场", "deno": "JS场", "bun": "JS场",
}
_归化表_段钉 = "5161e23aae03cb2c"
_归化表_件钉 = "fbfe1180eafeff7c"
_器探名 = [
    ("PY器", ["python3", "python", "py"]),
    ("pip起子", ["pip3", "pip"]),
    ("C++场", ["g++", "gcc", "clang++", "clang", "cc"]),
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
        return {
            "台": platform.platform(),
            "py": platform.python_version(),
            "器": "PY器",
            "放行": 放, "考察": 考, "缺口": 缺,
            "原生名": 原生,
            "已签卡": sorted(已签卡),
            "归化表": _归化表_V12,
            "归化表钉": _归化表_段钉,
            "归化表独立件钉": _归化表_件钉,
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
        u = urlparse(self.path); q = parse_qs(u.query); p = self._ALI.get(unquote(u.path), unquote(u.path))
        global SIM
        try:
            # 读路由（无锁）
            if p == "/状态":
                if SIM is None: return self._send({"错误": "尚未新建模型，先 POST /新跑"}, 400)
                return self._send(brief(SIM))
            if p == "/细胞":
                if SIM is None: return self._send({"错误": "尚未新建模型"}, 400)
                return self._send([{"i":c.i,"alive":c.alive,"w":round(c.w,4),"wb":round(c.wb,4),"储":round(c.reserve,3),"代":c.gen} for c in SIM.cells])
            if p == "/记忆":
                if SIM is None: return self._send({"错误": "尚未新建模型"}, 400)
                ci = int(q.get("胞", ["-1"])[0]); lim = min(int(q.get("limit", ["200"])[0]), 5000)
                rows = [x for x in SIM.mem_react if ci < 0 or x.get("胞") == ci]
                return self._send({"总条": len(rows), "条": rows[-lim:]})
            if p == "/借阅":
                if SIM is None: return self._send({"错误": "尚未新建模型"}, 400)
                return self._send(list(SIM.borrow))
            if p == "/知识库":
                return self._send(knowledge_index())
            if p == "/候选":
                # 按需精确·第一段：模糊给候选（本地分子链库，不反代壳）
                text = (q.get("文本", [""])[0] or q.get("text", [""])[0] or
                        q.get("问", [""])[0] or q.get("query", [""])[0] or "")
                top = min(int(q.get("top", ["3"])[0] or 3), 100)
                r, code = chat_candidates(text, top)
                return self._send(r, code)
            if p == "/精确":
                # 按需精确·第二段：传候选编号取完整内容+出处
                text = (q.get("文本", [""])[0] or q.get("text", [""])[0] or
                        q.get("问", [""])[0] or q.get("query", [""])[0] or "")
                号 = q.get("号", ["0"])[0]
                r, code = chat_precise(text, 号)
                return self._send(r, code)
            if p == "/对话/流式":
                # GET 版本：EventSource 兼容（?text=... 或 ?文本=...）
                text = (q.get("text", [""])[0] or q.get("文本", [""])[0] or
                        q.get("query", [""])[0] or q.get("问", [""])[0] or "")
                session = q.get("session", ["总线默认"])[0] or "总线默认"
                if not text:
                    return self._send({"错误": "没有给 text/文本 参数"}, 400)
                self._send_sse(_proxy_chat_stream(text, session))
                return
            if p == "/权限":
                return self._send(load_auth())
            if p == "/拍":
                if SIM is None: return self._send({"错误": "尚未新建模型"}, 400)
                n = min(int(q.get("n", ["1"])[0]), 2000)
                with LOCK:
                    total = SIM.pump["段"][0]["事件"]
                    if SIM.ev + n > total: SIM.pump["段"][0]["事件"] = SIM.ev + n
                    recs = []
                    for _ in range(n):
                        recs.append(SIM.step(host.seg_at(SIM.pump, SIM.ev + 1)))
                keep(recs)
                return self._send({"走了": n, "ev": SIM.ev, "摘要": brief(SIM)})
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
                    if os.path.isfile(s):
                        out.append({"目录": os.path.basename(d),
                                    "摘要": json.load(open(s, encoding="utf-8"))})
                return self._send(out)
            if p == "/日志":
                run = q.get("运行", [""])[0]
                # 路径穿越防线：运行名只许字母数字汉字下划线点横线，禁 .. 与分隔符
                if not re.fullmatch(r"[0-9A-Za-z_\u4e00-\u9fff.-]{1,128}", run or "") or ".." in run:
                    return self._send({"错误": "运行名非法"}, 400)
                md = os.path.join(DATA, "输出", run, "逐拍账.md")
                gz = os.path.join(DATA, "输出", run, "逐拍账.jsonl.gz")
                a = int(q.get("起", ["0"])[0]); b = min(int(q.get("止", ["200"])[0]), a + 2000)
                rows = []
                if os.path.isfile(md):
                    k = -1
                    for line in open(md, encoding="utf-8"):
                        if not line.strip() or line.startswith("#"): continue
                        k += 1
                        if k >= b: break
                        if k >= a: rows.append(_parse_tick(line.rstrip("\n")))
                    return self._send(rows)
                if os.path.isfile(gz):
                    k = -1
                    with gzip.open(gz, "rt", encoding="utf-8") as f:
                        for line in f:
                            k += 1
                            if k >= b: break
                            if k >= a: rows.append(json.loads(line))
                    return self._send(rows)
                return self._send({"错误": "无此运行日志"}, 404)
            if p == "/音符":
                run = q.get("运行", [""])[0]
                if not re.fullmatch(r"[0-9A-Za-z_\u4e00-\u9fff.-]{1,128}", run or "") or ".." in run:
                    return self._send({"错误": "运行名非法"}, 400)
                run_dir = os.path.join(DATA, "输出", run)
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
                    spec = importlib.util.spec_from_file_location("yinfu", os.path.join(DATA, "yinfu.py"))
                    yf = importlib.util.module_from_spec(spec); spec.loader.exec_module(yf)
                    rows = [json.loads(line) for line in gzip.open(log_path, "rt", encoding="utf-8") if line.strip()]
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
            # -------- 生态三件套·读路由 --------
            if p == "/适配器/列表":
                return self._send(*_载生态().适配器列表(q.get("名", [None])[0]))
            if p == "/适配器/记账":
                return self._send(*_载生态().适配器记账(q.get("名", [None])[0]))
            if p == "/网络/状态":
                return self._send(*_载生态().网络状态())
            if p == "/网络/日志":
                return self._send(*_载生态().网络日志(int(q.get("limit", ["200"])[0] or 200)))
            if p == "/房/列表":
                return self._send(*_载生态().房列表())
            if p == "/房/审计":
                return self._send(*_载生态().房审计(q.get("房名", [None])[0],
                                                int(q.get("limit", ["200"])[0] or 200)))
            if p == "/生态/三簿":
                return self._send(*_载生态().三簿钉())
            if p == "/路由表":
                return self._send({
                    "读路由": [
                        "/状态 当前模型摘要",
                        "/细胞 细胞列表",
                        "/记忆?胞=-1&limit=200 记忆库",
                        "/借阅 借阅证",
                        "/知识库 分子链层目录",
                        "/候选?文本=…&top=3 模糊给候选（按需精确·第一段，态=命中/近似）",
                        "/精确?文本=…&号=0 取候选完整内容+出处（按需精确·第二段）",
                        "/权限 抓取权限",
                        "/拍?n=1 推进拍数（带锁）",
                        "/产物?since=0 产物队列",
                        "/家档账 /家档片 分子账面表和切片",
                        "/运行列表 历史运行目录",
                        "/日志?运行=X&起=0&止=200 指定运行逐拍账",
                        "/音符?运行=X 指定运行音符（无档则从真日志生成）",
                        "/路由表 本路由表（你正在读的）",
                    ],
                    "写路由": [
                        "POST /新跑 → 新建会话",
                        "POST /存档 → 断点存档",
                        "POST /读档 → 读取断点",
                        "POST /落盘 → 落盘成档",
                        "POST /重载 → 重载榜样清单",
                        "POST /对话 {文本} → 分子链检索（整包）",
                        "GET  /对话/流式?文本=… → SSE 流式逐句",
                        "POST /投喂 {文件:路径|路径[], 模态?} → 加知识（敏感·令牌）",
                        "POST /工具/抓取 {网址} → 外部抓取（敏感·令牌）",
                        "POST /权限 {域,日限,可调,写} → 写权限（敏感·令牌）",
                        "POST /适配器/登记|领证|安检|过境|回执|除名 → 外围AI口岸七步（敏感·令牌）",
                        "GET  /适配器/列表|记账 → 登记簿与回执账",
                        "POST /网络/请求 {色,网址,亲令?,脱敏?} → 三色网络口子（敏感·令牌）",
                        "GET  /网络/状态|日志 → net_token 开关与白名单、口子日志",
                        "POST /房/开 {房名,成员[]} / POST /房/说 {房名,发言者,文本} → 开房互聊（敏感·令牌）",
                        "GET  /房/列表|审计 / GET /生态/三簿 → 房间与三簿钉账",
                    ],
                    "鉴权": "敏感路由（投喂/抓取/权限/读档/配置）只认 Authorization: Bearer <令牌>；body 或 URL 带 token 一律拒",
                    "CORS": "白名单在 总线配置.json 的 允许跨域，* = 全放行",
                    "并发": "写路由包在 threading.RLock 内",
                })
            return self._send({"错误": "未知路由，请读 /路由表"}, 404)
        except Exception as e:
            return self._send({"错误": str(e)}, 500)

    # ASCII 别名 → 中文路由映射（urllib.request 需全 ASCII URL）
    _ALI = {
        "/route-table": "/路由表", "/api": "/路由表",
        "/new-run": "/新跑",
        "/chat": "/对话", "/chat/stream": "/对话/流式",
        "/candidates": "/候选", "/precise": "/精确",
        "/knowledge": "/知识库", "/status": "/状态",
        "/cell": "/细胞", "/memory": "/记忆", "/loan": "/借阅",
        "/snapshot": "/拍", "/archive": "/存档", "/load": "/读档",
        "/persist": "/落盘", "/reload": "/重载",
        "/feed": "/投喂", "/fetch": "/工具/抓取",
        "/permission": "/权限", "/config": "/配置",
        "/manifest": "/家档片", "/log": "/日志", "/runs": "/运行列表", "/notes": "/音符",
        "/port": "/口岸", "/audit": "/审计",
        "/overview": "/总览", "/quota": "/限额",
        "/adapter/list": "/适配器/列表", "/adapter/ledger": "/适配器/记账",
        "/adapter/register": "/适配器/登记", "/adapter/card": "/适配器/领证",
        "/adapter/check": "/适配器/安检", "/adapter/transit": "/适配器/过境",
        "/adapter/receipt": "/适配器/回执", "/adapter/remove": "/适配器/除名",
        "/net/status": "/网络/状态", "/net/log": "/网络/日志", "/net/request": "/网络/请求",
        "/room/list": "/房/列表", "/room/audit": "/房/审计",
        "/room/open": "/房/开", "/room/say": "/房/说", "/eco/books": "/生态/三簿",
    }

    def do_POST(self):
        u = urlparse(self.path); p = self._ALI.get(unquote(u.path), unquote(u.path)); body = self._body()
        global SIM
        if body is None:
            return self._send({"错误": "请求体超 1MB 上限"}, 413)
        try:
            # -------- 敏感路由鉴权（口岸·一卡三态·默认拒入）--------
            if p in ("/投喂", "/工具/抓取", "/权限", "/读档", "/配置",
                     "/适配器/登记", "/适配器/领证", "/适配器/安检", "/适配器/过境",
                     "/适配器/回执", "/适配器/除名",
                     "/网络/请求", "/房/开", "/房/说"):
                ok, err = _check_token(self, body, type(self).cfg)
                if not ok:
                    return self._send({"错误": err}, 401)

            if p == "/新跑":
                nev = min(int(body.get("拍数", 300)), 100000)
                with LOCK:
                    SIM, pump = new_sim(nev)
                    RECS.clear()
                    recs = []
                    for _ in range(nev):
                        recs.append(SIM.step(host.seg_at(pump, SIM.ev + 1)))
                keep(recs)
                return self._send({"走了": nev, "ev": SIM.ev, "摘要": brief(SIM)})

            if p == "/存档":
                if SIM is None: return self._send({"错误": "尚未新建模型"}, 400)
                with LOCK:
                    fn = os.path.join(DATA, "存档", "存档_%s_%d拍.json" % (time.strftime("%Y%m%d_%H%M%S"), SIM.ev))
                    os.makedirs(os.path.dirname(fn), exist_ok=True)
                    json.dump(host.snapshot(SIM), open(fn, "w", encoding="utf-8"), ensure_ascii=False)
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
                with LOCK:
                    SIM, pump = new_sim(st["ev"] + 1)
                    host.restore(SIM, st)
                    RECS.clear()
                return self._send(brief(SIM))

            if p == "/落盘":
                if SIM is None: return self._send({"错误": "尚未新建模型"}, 400)
                if not RECS: return self._send({"错误": "本次会话还没有拍数"}, 400)
                with LOCK:
                    n = len(RECS)
                    run_dir, summary = write_run()
                    RECS.clear()
                记产物(run_dir)
                return self._send({"目录": os.path.basename(run_dir), "拍": n, "摘要": summary})

            if p == "/重载":
                return self._send(reload_manifest())

            if p == "/对话":
                _txt = body.get("文本") or body.get("问") or body.get("text") or body.get("query") or ""
                _sess = str(body.get("session") or "总线默认").strip() or "总线默认"
                if not str(_txt).strip():
                    return self._send({"错误": "文本必填"}, 400)
                _res, _code = _proxy_chat(_txt, _sess)
                return self._send(_res, _code)

            if p == "/对话/流式":
                _txt = body.get("文本") or body.get("问") or body.get("text") or body.get("query") or ""
                _sess = str(body.get("session") or "总线默认").strip() or "总线默认"
                if not str(_txt).strip():
                    return self._send({"错误": "没有给文本"}, 400)
                self._send_sse(_proxy_chat_stream(_txt, _sess))
                return  # _send_sse 自己写响应

            if p == "/候选":
                # 按需精确·第一段：模糊给候选（本地分子链库，不反代壳）
                _txt = body.get("文本") or body.get("text") or body.get("问") or body.get("query") or ""
                _top = min(int(body.get("top", 3) or 3), 100)
                r, code = chat_candidates(_txt, _top)
                return self._send(r, code)
            if p == "/精确":
                # 按需精确·第二段：传候选编号取完整内容+出处
                _txt = body.get("文本") or body.get("text") or body.get("问") or body.get("query") or ""
                _号 = body.get("号", 0)
                r, code = chat_precise(_txt, _号)
                return self._send(r, code)

            # -------- 生态三件套·写路由（敏感·令牌）--------
            if p == "/适配器/登记":
                return self._send(*_载生态().适配器登记(body))
            if p == "/适配器/领证":
                return self._send(*_载生态().适配器领证(body))
            if p == "/适配器/安检":
                return self._send(*_载生态().适配器安检(body))
            if p == "/适配器/过境":
                return self._send(*_载生态().适配器过境(body))
            if p == "/适配器/回执":
                return self._send(*_载生态().适配器回执(body))
            if p == "/适配器/除名":
                return self._send(*_载生态().适配器除名(body))
            if p == "/网络/请求":
                return self._send(*_载生态().网络请求(body))
            if p == "/房/开":
                return self._send(*_载生态().房开(body))
            if p == "/房/说":
                return self._send(*_载生态().房说(body))

            if p == "/投喂":
                files = body.get("文件") or []
                if isinstance(files, str): files = [files]
                forced = body.get("模态")
                if forced not in (None, "图", "声", "文"):
                    return self._send({"错误": "模态只能是 图/声/文"}, 400)
                if not files: return self._send({"错误": "没有给文件"}, 400)
                with LOCK:  # 投喂改清单+重建库，必须包锁
                    return self._send(feed_files(files, forced))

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
                for k in ("允许跨域", "令牌", "日限默认", "已签卡", "限额", "网络白名单"):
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
        print("  归化表钉: %s（段钉）/ %s（独立件钉·1,741B 尾有）" % (
            _归化表_段钉, _归化表_件钉), flush=True)
    # 罪三·起机无令牌 = 拒绝起机（纪律闸·默认拒入）
    if not cfg.get("令牌"):
        print("  令牌: ❌ 未设 — 口岸拒入！去总线配置.json 设 令牌=… 再起", flush=True)
        print("==========================", flush=True)
        print("口岸拒入：令牌未设，服务不起。", flush=True)
        return
    print("  令牌: ✅ 已设（敏感路由需令牌）", flush=True)
    cors = cfg.get("允许跨域", [])
    print("  CORS白名单: %s" % cors, flush=True)
    print("==========================", flush=True)
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    try: print("接口总线已开：http://127.0.0.1:%d  （Ctrl+C 停）" % port, flush=True)
    except Exception: pass
    srv.serve_forever()

if __name__ == "__main__":
    serve(int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 8765)
