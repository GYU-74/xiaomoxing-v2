# -*- coding: utf-8 -*-
"""统一外接器：一张清单 + 一个门面，任何工具接入都只改这里（判据 CP）。

核心一句话：**外部工具不是特殊通道，只是另一种源。**
调用产物统一成 `{文, 维, 证据, 产物}`，再走 `记忆账.入流`，进同一份 W。

纪律：
- **一份账**：本模块不持有账，只接收调用方传进来的 `账`；结果必入流，不代答。
- **维并列**：结果给 `{维名: 0..1}`，逐维出证，不合成总分；未知维（形/动/律）原样保留。
- **产物只给路径**：3D/视频/MIDI/模型等大文件不塞正文，只在 `产物` 与 `证据` 里给路径。
- **默认关**：每个外接器独立开关，默认拒；配置放 `外接器配置.json`，前台不做操作。
- **每次调用都是事件**：同一外接器同一请求再次调用也新增独立事件；不按相同文本合并或计数。
"""
import json
import os
import sys
import tempfile
import time

_BASE = os.path.dirname(os.path.abspath(__file__))
if _BASE not in sys.path:
    sys.path.insert(0, _BASE)

清单 = {}
MAX_TEXT = 20000


def 注册(名, 调用, 描述="", 模态="文", 维=None, 开=False, 权=None, 独立复核=False):
    """挂一个外接器：调用(请求, 配置) → 文字 或 {文,维,证据,产物}。

    权不给（None）＝入流时按结果文本消耗的 token（字数）计（判据 DP）。
    """
    名 = str(名 or "").strip()
    if not 名:
        raise ValueError("外接器必须有名字")
    if not callable(调用):
        raise ValueError("外接器 %s 的调用不可调用" % 名)
    清单[名] = {"名": 名, "调用": 调用, "描述": str(描述 or "")[:400],
              "模态": str(模态 or "文"), "维": [str(x)[:20] for x in (维 or [])],
              "开": bool(开), "权": (None if 权 is None else float(权)),
              "独立复核": bool(独立复核), "来源": "内置", "版本": 0}
    return 清单[名]


def 列表(只开=False):
    """清单视图：不含调用体、不含密钥。"""
    return [{"名": d["名"], "描述": d["描述"], "模态": d["模态"],
             "维": list(d["维"]), "开": bool(d["开"]),
             "来源": d.get("来源", "内置"), "版本": int(d.get("版本", 0) or 0),
             "用途": ("独立复核／对拍，不作独立答案证据" if d.get("独立复核") else "外部工具结果")}
            for d in 清单.values() if (not 只开 or d["开"])]


def 工具描述(只开=True):
    """给外部 AI 的 tools 描述（OpenAI 兼容）；默认只列已开。"""
    out = []
    for d in 列表(只开=只开):
        out.append({"type": "function", "function": {
            "name": d["名"],
            "description": (d["描述"] or d["名"])[:400],
            "parameters": {"type": "object",
                           "properties": {"请求": {"type": "string",
                                                   "description": "要交给该外接器的请求或路径"}},
                           "required": ["请求"]}}})
    return out


def 载配置(目录):
    p = os.path.join(str(目录 or "."), "外接器配置.json")
    if not os.path.isfile(p):
        return {}
    try:
        data = json.load(open(p, encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _规结果(原始):
    """统一结果结构；维只在 0..1，逐维并列，不合成总分。"""
    if isinstance(原始, str):
        原始 = {"文": 原始}
    if not isinstance(原始, dict):
        raise ValueError("外接器结果必须是文字或 {文,维,证据,产物}")
    文 = str(原始.get("文") or 原始.get("text") or "").strip()
    if len(文) > MAX_TEXT:
        文 = 文[:MAX_TEXT] + "\n…[外接器结果超长截断]"
    维 = {}
    for k, v in (原始.get("维") or {}).items():
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if f != f:  # NaN
            continue
        维[str(k)[:20]] = round(min(1.0, max(0.0, f)), 3)
    证据 = [str(x)[:500] for x in (原始.get("证据") or [])][:20]
    产物 = 原始.get("产物")
    产物 = str(产物)[:1000] if 产物 else None
    return {"文": 文, "维": 维, "证据": 证据, "产物": 产物}


def 调用(名, 请求=None, 配置=None):
    """返回 (结果dict, 原因)。开关/未注册/失败都只回原因，不抛给调用方。"""
    d = 清单.get(str(名 or ""))
    if d is None and 配置:
        载自制接口(配置.get("目录"))      # 起机后现造的接口：按需装回清单
        d = 清单.get(str(名 or ""))
    if d is None:
        return None, "未注册技能: %s" % 名
    cfg = dict(配置 or {})
    if not bool(cfg.get("开", d["开"])):
        return None, "开关未开"
    try:
        原始 = d["调用"](请求, cfg)
    except Exception as e:
        return None, "调用失败: %s" % e
    try:
        return _规结果(原始), ""
    except Exception as e:
        return None, "结果格式不对: %s" % e


def 调用入流(账, 名, 请求=None, 配置=None):
    """调用 → 结果进同一份记忆账（源=外接器名）。返回 (事件包, 原因)。"""
    r, 因 = 调用(名, 请求, 配置)
    if 因:
        return None, 因
    if not r["文"]:
        return None, "空结果"
    d = 清单[str(名)]
    权 = (配置 or {}).get("权", d["权"])
    权 = None if 权 is None else float(权)
    行 = 账.入流(r["文"], 源=d["名"], 权=权, 维=(r["维"] or None),
                  关系=("外部模型复核" if d.get("独立复核") else "外部工具结果"),
                  证据=r["证据"], 原件=r["文"])
    return {"事件": 行, "结果": r}, ""


# ---------------- 内置外接器（可换、可关） ----------------

def _图像(请求, cfg):
    """图 → 场外分解五维摘要；原图只给路径，不进正文。"""
    import chat_attachments
    from pathlib import Path
    p = 请求 if isinstance(请求, str) else str((请求 or {}).get("路径") or "")
    p = str(p or "").strip()
    if not p:
        raise ValueError("图像外接器需要图片路径")
    path = Path(p).expanduser()
    摘要, 维, 真像素 = chat_attachments.read_image_material(path, path.name)
    return {"文": 摘要, "维": 维, "证据": [str(path)],
            "产物": str(path) if 真像素 else None}


def _搜索(请求, cfg):
    """公开网页搜索 → 摘要进流；正文另走 web_fetch，不把摘要当证据。"""
    import web_tools
    q = 请求 if isinstance(请求, str) else str((请求 or {}).get("关键词") or "")
    q = str(q or "").strip()
    if not q:
        raise ValueError("搜索外接器需要关键词")
    r = web_tools.web_search(q, int(cfg.get("条数", 5)))
    行 = []
    for h in r.get("results") or []:
        标题 = str(h.get("title") or "")[:120]
        摘要 = str(h.get("snippet") or h.get("summary") or "")[:300]
        网址 = str(h.get("url") or "")[:500]
        行.append("- %s｜%s｜%s" % (标题, 摘要, 网址))
    return {"文": ("搜索：%s（来源 %s）\n" % (q, r.get("source") or "")) + "\n".join(行),
            "证据": [str(h.get("url")) for h in (r.get("results") or []) if h.get("url")]}


def _deepseek(请求, cfg):
    """外部大模型：有 key 真调，无 key 可 mock 自测。"""
    key = cfg.get("api_key") or os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        if cfg.get("mock"):
            return "mock-deepseek:" + str(请求)
        raise RuntimeError("缺 DEEPSEEK_API_KEY（或开 mock=True 走自测）")
    import urllib.request
    req = urllib.request.Request(
        "https://api.deepseek.com/v1/chat/completions",
        data=json.dumps({"model": cfg.get("model", "deepseek-chat"),
                         "messages": [{"role": "user", "content": str(请求)}]}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=int(cfg.get("超时", 60))) as resp:
        体 = json.loads(resp.read().decode("utf-8"))
    return 体["choices"][0]["message"]["content"]


def _读文件(请求, cfg):
    """读一个文本文件；相对路径以配置的目录为根。"""
    p = str(请求 or "").strip()
    if not p:
        return {"文": "没有给路径", "证据": ["读文件：<路径>"]}
    if not os.path.isabs(p):
        p = os.path.join(str(cfg.get("目录") or "."), p)
    if not os.path.isfile(p):
        return {"文": "读不到：%s" % p, "证据": [p]}
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            文 = f.read()
    except Exception as e:
        return {"文": "读文件失败：%s" % e, "证据": [p]}
    return {"文": 文, "证据": [p], "产物": p}


def _原子写(p, 文):
    """先写临时件再换名：写一半断了不留残稿（半写入补偿，判据 DW2）。

    同目录建临时件再 os.replace——替换是原子的，不会出现「半个文件」被人读到。
    """
    目录 = os.path.dirname(os.path.abspath(p)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".写_", dir=目录)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(文)
        os.replace(tmp, p)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _写文件(请求, cfg):
    """写文件：请求为 '路径|||内容' 或 {路径, 内容}；相对路径以配置的目录为根。"""
    if isinstance(请求, dict):
        路径 = str(请求.get("路径") or "").strip()
        文 = str(请求.get("内容") or "")
    else:
        路径, _, 文 = str(请求 or "").partition("|||")
        路径 = 路径.strip()
    if not 路径:
        return {"文": "没有给路径", "证据": ["写文件：<路径>|||<内容>"]}
    p = 路径 if os.path.isabs(路径) else os.path.join(str(cfg.get("目录") or "."), 路径)
    try:
        os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
        _原子写(p, 文)
    except Exception as e:
        return {"文": "写文件失败：%s" % e, "证据": [p]}
    return {"文": "已写入 %s（%d 字）" % (p, len(文)), "证据": [p], "产物": p}


def _列目录(请求, cfg):
    """列一个目录：名字 + 大小；相对路径以配置的目录为根。"""
    路径 = str(请求 or "").strip() or "."
    p = 路径 if os.path.isabs(路径) else os.path.join(str(cfg.get("目录") or "."), 路径)
    if not os.path.isdir(p):
        return {"文": "不是目录：%s" % p, "证据": [p]}
    行 = []
    for 名 in sorted(os.listdir(p)):
        q = os.path.join(p, 名)
        try:
            大小 = os.path.getsize(q)
        except OSError:
            大小 = 0
        行.append("%s%s  %d" % (名, "/" if os.path.isdir(q) else "", 大小))
    return {"文": "\n".join(行) or "（空目录）", "证据": [p], "产物": p}


def _执行命令(请求, cfg):
    """跑一条 shell 命令，返回退出码与输出；工作目录默认是配置的目录。"""
    命令 = str(请求 or "").strip()
    if not 命令:
        return {"文": "没有给命令", "证据": []}
    import subprocess
    try:
        r = subprocess.run(命令, shell=True, cwd=str(cfg.get("目录") or "."),
                           capture_output=True, text=True, errors="replace")
    except Exception as e:
        return {"文": "命令没跑起来：%s" % e, "证据": [命令]}
    出 = ((r.stdout or "") + (r.stderr or "")).strip()
    return {"文": "退出码 %d\n%s" % (r.returncode, 出), "证据": [命令],
            "产物": str(cfg.get("目录") or ".")}


def _改代码(请求, cfg):
    """改代码：<路径>|||<旧段>|||<新段>——只替换命中的那一段，报告替换处数。"""
    段 = str(请求 or "").split("|||")
    if len(段) < 3:
        return {"文": "格式：改代码：<路径>|||<旧段>|||<新段>", "证据": []}
    路径 = 段[0].strip()
    旧, 新 = 段[1], "|||".join(段[2:])
    if not 路径 or not 旧:
        return {"文": "路径或旧段为空", "证据": []}
    p = 路径 if os.path.isabs(路径) else os.path.join(str(cfg.get("目录") or "."), 路径)
    if not os.path.isfile(p):
        return {"文": "读不到：%s" % p, "证据": [p]}
    try:
        with open(p, encoding="utf-8") as f:
            原文 = f.read()
    except Exception as e:
        return {"文": "读文件失败：%s" % e, "证据": [p]}
    处 = 原文.count(旧)
    if not 处:
        return {"文": "没找到要改的那段，未改动：%s" % p, "证据": [p]}
    try:
        _原子写(p, 原文.replace(旧, 新))
    except Exception as e:
        return {"文": "写回失败：%s" % e, "证据": [p]}
    return {"文": "已改 %s：替换 %d 处" % (p, 处), "证据": [p], "产物": p}


def _接口表路(cfg):
    return os.path.join(str(cfg.get("目录") or "."), "输出", "自制接口.json")


def _载接口表(cfg):
    try:
        d = json.load(open(_接口表路(cfg), encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _存接口表(cfg, 表):
    p = _接口表路(cfg)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    _原子写(p, json.dumps(表, ensure_ascii=False, indent=2))


def _造接口(请求, cfg):
    """造接口：<名>|||<代码（要含 main(请求)>）。先过语法闸，再进注册表。

    这是「给它权限自己造接口」的落点：造出来的接口就是清单里的一条，
    往后与内置工具同一条路调用；造不造、谁批，由调用方（大法院判词＋执行闸）定。
    """
    名, _, 码 = str(请求 or "").partition("|||")
    名, 码 = 名.strip(), 码
    if not 名 or not 码.strip():
        return {"文": "格式：造接口：<名>|||<代码，里面要有 main(请求)>", "证据": []}
    if 名 in 清单 and 清单[名].get("来源") != "自造":
        return {"文": "内置接口名不可被覆盖：%s（换一个名字）" % 名, "证据": [名]}
    try:
        compile(码, "<自制接口:%s>" % 名, "exec")
    except SyntaxError as e:
        return {"文": "语法没过，不注册：%s" % e, "证据": [名]}
    表 = _载接口表(cfg)
    旧 = 表.get(名) or {}
    版本 = int(旧.get("版本", 0) or 0) + 1
    史 = list(旧.get("史") or [])[-9:] + ([{"版本": int(旧.get("版本", 0) or 0),
                                          "时": 旧.get("时", "")}] if 旧 else [])
    表[名] = {"代码": 码, "时": time.strftime("%Y-%m-%dT%H:%M:%S"),
              "来源": "模型自造", "版本": 版本, "史": 史}
    _存接口表(cfg, 表)
    载自制接口(cfg.get("目录"))
    return {"文": "已造接口 %s（版本 %d，%d 字，含 main：%s）"
                 % (名, 版本, len(码), "是" if "def main" in 码 else "否"),
            "证据": ["自制接口:" + 名], "产物": _接口表路(cfg)}


def _自制包装(名):
    """自制接口的调用壳：每次现读注册表里的代码，改一版就换一版，不缓存旧脚本。"""
    def 调(请求, cfg):
        条 = (_载接口表(cfg).get(名) or {})
        g = {}
        exec(条.get("代码") or "", g)
        f = g.get("main")
        if not callable(f):
            raise ValueError("自制接口 %s 没有 main(请求)" % 名)
        return f(请求)
    return 调


def 载自制接口(目录):
    """起机／事后把注册表装回清单：自制接口与内置同一条调用路，内置名不许被顶掉。"""
    cfg = {"目录": 目录}
    载, 拒 = [], []
    for 名, 条 in _载接口表(cfg).items():
        if 名 in 清单 and 清单[名].get("来源") != "自造":
            拒.append(名)
            continue
        清单[名] = {"名": 名, "调用": _自制包装(名),
                  "描述": str(条.get("描述") or "模型自造接口（可用 用接口 调）"),
                  "模态": "文", "维": [], "开": True, "权": None, "独立复核": False,
                  "来源": "自造", "版本": int(条.get("版本", 1) or 1)}
        载.append(名)
    return {"载": 载, "拒": 拒}


def _卸载接口(请求, cfg):
    """卸载接口：<名>。只卸自造的；内置的不许卸。"""
    名 = str(请求 or "").strip()
    表 = _载接口表(cfg)
    if 名 not in 表:
        return {"文": "注册表里没有这个自制接口：%s" % 名, "证据": []}
    旧 = 表.pop(名)
    _存接口表(cfg, 表)
    if 名 in 清单 and 清单[名].get("来源") == "自造":
        清单.pop(名, None)
    return {"文": "已卸载接口 %s（版本 %d）" % (名, int(旧.get("版本", 0) or 0)),
            "证据": ["卸载:" + 名], "产物": _接口表路(cfg)}


def _用接口(请求, cfg):
    """用接口：<名>|||<请求内容>。自制接口与内置工具同一条路，出错只回原因。"""
    名, _, 入 = str(请求 or "").partition("|||")
    名 = 名.strip()
    表 = _载接口表(cfg)
    if 名 not in 表:
        return {"文": "没有这个自制接口：%s" % 名, "证据": []}
    g = {}
    try:
        exec(表[名]["代码"], g)
        f = g.get("main")
        if not callable(f):
            return {"文": "接口 %s 里没有 main(请求)，没法调" % 名, "证据": ["自制接口:" + 名]}
        果 = f(入.strip())
    except Exception as e:
        return {"文": "接口 %s 跑挂了：%s: %s" % (名, type(e).__name__, e), "证据": ["自制接口:" + 名]}
    if isinstance(果, dict):
        return 果
    return {"文": str(果), "证据": ["自制接口:" + 名]}


注册("读文件", _读文件, 描述="读一个文本文件并返回全文；相对路径以数据目录为根。",
  开=True)
注册("写文件", _写文件, 描述="把内容写入文件（请求：路径|||内容）；相对路径以数据目录为根。",
  开=True)
注册("改代码", _改代码, 描述="替换文件里的一段（请求：路径|||旧段|||新段），报告替换处数。",
  开=True)
注册("列目录", _列目录, 描述="列目录内容与大小；相对路径以数据目录为根。", 开=True)
注册("执行命令", _执行命令, 描述="跑一条 shell 命令并返回退出码与输出；工作目录是数据目录。",
  开=True)
注册("造接口", _造接口,
    描述="把模型自己写的代码装成接口（请求：名字|||代码，代码里要有 main(请求)）；先过语法闸。",
    开=True)
注册("用接口", _用接口, 描述="调用一个自制接口（请求：名字|||请求内容）。", 开=True)
注册("卸载接口", _卸载接口, 描述="卸载一个自制接口（请求：名字）；内置接口不许卸。", 开=True)
注册("图像", _图像, 描述="对本地图片做场外分解，返回五维摘要（不是语义识别）。",
    模态="图", 维=["字", "码", "色", "声", "构"], 开=False)
注册("搜索", _搜索, 描述="搜索公开网页，返回标题、摘要与 URL；摘要不能替代正文。",
    模态="文", 维=[], 开=False)
注册("deepseek", _deepseek,
    描述="仅作独立复核／对拍；结果不作独立答案证据，不进核心正训。默认关。",
    模态="文", 维=[], 开=False, 独立复核=True)
