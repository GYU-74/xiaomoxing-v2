#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""接口生态 · 三件套 —— 适配器登记制 / 网络口子三色制 / 开房互聊路由
档 YF1:TASK:O:0000018 · 总线统一接口生态（拆步第三棒）
──────────────────────────────────────────────────────
三件套：
  一、适配器登记制：一AI一行入登记簿，沿用口岸七步
      登记→领证→安检→过境→回执→记账→除名
      统一信封 {think, action, final, tool_calls, model, rc}
  二、网络口子三色制：绿=白名单直连 / 黄=下载走三关 / 红=上传需亲令＋脱敏
      net_token 文件＝总司令开关（有文件才谈白名单，无文件一律拒）
  三、开房互聊路由：房≥2成员，群内一句总线转发全员并记审计账

纪律：只用标准库；状态落盘到 DATA/输出/生态/；总线只读调用本模块。
"""
import json
import os
import socket
import time
import hashlib
import urllib.request
import urllib.error
from urllib.parse import urlparse, quote

信封键 = ("think", "action", "final", "tool_calls", "model", "rc")
三色 = {
    "绿": "白名单域名/API 直连（搜巡、问话）",
    "黄": "下载走三关：沙盒隔离→对拍→钉账登簿",
    "红": "上传：总司令亲令＋脱敏，缺一不可",
}


def _钉16(b):
    return hashlib.sha256(b).hexdigest()[:16]


class 生态:
    """总线生态三件套的状态机与落盘。所有方法返回 (对象, HTTP码)。"""

    def __init__(self, data_dir, load_config):
        self.DATA = os.path.abspath(data_dir)
        self._load_config = load_config
        self.ECO = os.path.join(self.DATA, "输出", "生态")
        self.REG = os.path.join(self.ECO, "适配器登记簿.json")
        self.NET_LOG = os.path.join(self.ECO, "网络口子日志.jsonl")
        self.ROOM_AUDIT = os.path.join(self.ECO, "房间审计账.jsonl")
        self.ROOMS = os.path.join(self.ECO, "房间.json")
        self.NET_TOKEN = os.path.join(self.DATA, "net_token")

    # ────────── 落盘小工具 ──────────
    def _mkdir(self):
        os.makedirs(self.ECO, exist_ok=True)

    def _读json(self, 路径, 默认):
        try:
            if os.path.isfile(路径):
                return json.load(open(路径, encoding="utf-8"))
        except Exception:
            pass
        return 默认

    def _写json(self, 路径, 对象):
        self._mkdir()
        tmp = 路径 + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(对象, f, ensure_ascii=False, indent=2)
        os.replace(tmp, 路径)

    def _记行(self, 路径, 行):
        self._mkdir()
        with open(路径, "a", encoding="utf-8") as f:
            f.write(json.dumps(行, ensure_ascii=False) + "\n")

    def _读账(self, 路径, limit=500):
        rows = []
        try:
            if os.path.isfile(路径):
                for line in open(路径, encoding="utf-8"):
                    line = line.strip()
                    if line:
                        try:
                            rows.append(json.loads(line))
                        except Exception:
                            pass
        except Exception:
            pass
        return rows[-limit:]

    def _簿钉(self):
        try:
            return _钉16(open(self.REG, "rb").read())
        except Exception:
            return ""

    def _账钉(self, 路径):
        try:
            return _钉16(open(路径, "rb").read())
        except Exception:
            return ""

    # ────────── 适配器登记簿 ──────────
    def _载簿(self):
        d = self._读json(self.REG, {})
        if not isinstance(d, dict) or not isinstance(d.get("适配器"), dict):
            d = {"适配器": {}}
        return d

    def _存簿(self, d):
        self._写json(self.REG, d)

    @staticmethod
    def _校信封(obj, 来源="外部"):
        """对拍统一信封；缺字段补齐并标记 _补齐。返回 (信封, 是否原样合信封)。"""
        if isinstance(obj, dict) and all(k in obj for k in 信封键):
            return obj, True
        文 = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
        return {"think": "", "action": "", "final": 文, "tool_calls": [],
                "model": 来源, "rc": 0, "_补齐": True}, False

    def _外网闸(self, url):
        """外网适配器过境＝网络出口，先过 net_token＋白名单闸；本机回环不拦。"""
        h = (urlparse(url).hostname or "").lower()
        if not h or h in ("127.0.0.1", "localhost", "::1"):
            return True, ""
        开关 = os.path.isfile(self.NET_TOKEN)
        名单 = self._白名单()
        在内 = self._在白名单(url, 名单)
        if 开关 and 在内:
            return True, ""
        由 = "无 net_token 文件（总司令开关未开）" if not 开关 else "目标不在白名单"
        self._记行(self.NET_LOG, {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "色": "绿",
                                "网址": url, "开关": 开关, "白名单内": 在内,
                                "结果": "拒", "由": "外网适配器过境：" + 由})
        return False, 由

    def _过境调用(self, item, text, session="总线"):
        """按适配器协议发一趟：HTTP(信封) / HTTP-GET(真网API) / SSE(逐句收)。"""
        协议 = (item.get("协议") or "HTTP").strip().upper()
        地址 = (item.get("接口地址") or "").strip()
        鉴权 = (item.get("鉴权") or "").strip()
        if not 地址:
            return {"rc": 9, "错误": "接口地址为空"}, 400
        放, 由 = self._外网闸(地址)
        if not 放:
            return {"rc": 9, "错误": "网络口子拒：" + 由}, 403
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if 鉴权:
            headers["Authorization"] = 鉴权
        t0 = time.time()
        try:
            if 协议 in ("HTTP", "POST"):
                body = json.dumps({"session": session, "message": str(text)},
                                  ensure_ascii=False).encode("utf-8")
                req = urllib.request.Request(地址, data=body, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=60) as r:
                    raw = r.read().decode("utf-8", "replace")
                    code = r.status
            elif 协议 in ("HTTP-GET", "GET", "绿灯"):
                sep = "&" if "?" in 地址 else "?"
                req = urllib.request.Request(地址 + sep + "w=" + quote(str(text)),
                                             headers=headers, method="GET")
                with urllib.request.urlopen(req, timeout=30) as r:
                    raw = r.read().decode("utf-8", "replace")
                    code = r.status
            elif 协议 == "SSE":
                req = urllib.request.Request(地址, headers=headers)
                lines = []
                with urllib.request.urlopen(req, timeout=60) as r:
                    code = r.status
                    for ln in r:
                        s = ln.decode("utf-8", "replace").strip()
                        if s.startswith("data:"):
                            s = s[5:].strip()
                            if s and s != "[DONE]":
                                lines.append(s)
                raw = "\n".join(lines)
            else:
                return {"rc": 9, "错误": "未知协议：%s" % 协议}, 400
        except urllib.error.HTTPError as e:
            try:
                raw = e.read().decode("utf-8", "replace")
            except Exception:
                raw = str(e)
            code = e.code
        except Exception as e:
            return {"rc": 9, "错误": "过境失败：%s: %s" % (type(e).__name__, e)}, 502
        try:
            obj = json.loads(raw)
        except Exception:
            obj = raw
        信封, 合 = self._校信封(obj, item.get("名") or "外部")
        return {"信封": 信封, "合信封": 合, "状态码": code,
                "耗时ms": int((time.time() - t0) * 1000)}, 200

    # ── 七步之一：登记 ──
    def 适配器登记(self, body):
        名 = str(body.get("名") or "").strip()
        if not 名:
            return {"错误": "名必填"}, 400
        簿 = self._载簿()
        旧 = 簿["适配器"].get(名)
        if 旧 and 旧.get("状态") != "已除名":
            return {"错误": "已登记未除名：%s" % 名, "证号": 旧.get("证号")}, 409
        证号 = "AD-" + _钉16(("%s|%s|%f" % (名, body.get("接口地址", ""), time.time())).encode())
        簿["适配器"][名] = {
            "名": 名,
            "接口地址": str(body.get("接口地址") or "").strip(),
            "协议": str(body.get("协议") or "HTTP").strip().upper(),
            "鉴权": str(body.get("鉴权") or "").strip(),
            "件钉": str(body.get("件钉") or "").strip(),
            "证号": 证号,
            "状态": "已登记",
            "登记时刻": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "过境次数": 0,
            "回执": [],
        }
        self._存簿(簿)
        return {"名": 名, "证号": 证号, "状态": "已登记", "步骤": "1/7 登记",
                "簿钉": self._簿钉()}, 200

    # ── 七步之二：领证 ──
    def 适配器领证(self, body):
        名 = str(body.get("名") or "").strip()
        簿 = self._载簿()
        item = 簿["适配器"].get(名)
        if not item:
            return {"错误": "未登记：%s" % 名}, 404
        if item.get("状态") != "已登记":
            return {"错误": "状态不对：%s（需 已登记）" % item.get("状态")}, 409
        item["状态"] = "已领证"
        item["领证时刻"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        self._存簿(簿)
        return {"名": 名, "证号": item["证号"], "状态": "已领证", "步骤": "2/7 领证"}, 200

    # ── 七步之三：安检 ──
    def 适配器安检(self, body):
        名 = str(body.get("名") or "").strip()
        簿 = self._载簿()
        item = 簿["适配器"].get(名)
        if not item:
            return {"错误": "未登记：%s" % 名}, 404
        if item.get("状态") != "已领证":
            return {"错误": "状态不对：%s（需 已领证）" % item.get("状态")}, 409
        协议 = (item.get("协议") or "HTTP").upper()
        地址 = item.get("接口地址") or ""
        探 = {}
        try:
            if 协议 in ("HTTP", "POST", "SSE"):
                u = urlparse(地址)
                host = u.hostname or ""
                port = u.port or (443 if u.scheme == "https" else 80)
                with socket.create_connection((host, port), timeout=3) as s:
                    s.settimeout(3)
                    探 = {"方式": "TCP 连接", "主机": "%s:%d" % (host, port), "在线": True}
            else:
                req = urllib.request.Request(地址, method="GET")
                try:
                    with urllib.request.urlopen(req, timeout=10) as r:
                        探 = {"方式": "HTTP 探针", "状态码": r.status, "在线": True}
                except urllib.error.HTTPError as e:
                    探 = {"方式": "HTTP 探针", "状态码": e.code, "在线": True}
        except Exception as e:
            item["安检失败"] = "%s: %s" % (type(e).__name__, e)
            self._存簿(簿)
            return {"名": 名, "在线": False, "探针": 探, "错误": item["安检失败"]}, 502
        if not 探.get("在线"):
            return {"名": 名, "在线": False, "探针": 探}, 502
        item["状态"] = "已安检"
        item["安检时刻"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        item["探针"] = 探
        item.pop("安检失败", None)
        self._存簿(簿)
        return {"名": 名, "在线": True, "探针": 探, "状态": "已安检", "步骤": "3/7 安检"}, 200

    # ── 七步之四：过境（含回执落账）──
    def 适配器过境(self, body):
        名 = str(body.get("名") or "").strip()
        文本 = body.get("文本") or body.get("text") or body.get("message") or ""
        session = str(body.get("session") or "总线").strip() or "总线"
        簿 = self._载簿()
        item = 簿["适配器"].get(名)
        if not item:
            return {"错误": "未登记：%s" % 名}, 404
        if item.get("状态") not in ("已安检", "已过境", "已回执"):
            return {"错误": "状态不对：%s（需 已安检）" % item.get("状态")}, 409
        res, code = self._过境调用(item, 文本, session)
        if code != 200:
            return {"名": 名, "错误": res.get("错误", "过境失败")}, code
        回执号 = "R-" + _钉16(("%s|%s|%f" % (名, 文本, time.time())).encode())
        item["状态"] = "已过境"
        item["过境次数"] = int(item.get("过境次数") or 0) + 1
        item["最近过境"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        item.setdefault("回执", []).append({
            "回执号": 回执号,
            "t": item["最近过境"],
            "请求": str(文本)[:120],
            "状态码": res.get("状态码"),
            "合信封": res.get("合信封"),
            "rc": res["信封"].get("rc"),
            "final": str(res["信封"].get("final", ""))[:200],
        })
        self._存簿(簿)
        return {"名": 名, "证号": item["证号"], "状态": "已过境", "步骤": "4/7 过境",
                "回执号": 回执号, "信封": res["信封"], "合信封": res["合信封"],
                "状态码": res.get("状态码"), "耗时ms": res.get("耗时ms")}, 200

    # ── 七步之五：回执确认 ──
    def 适配器回执(self, body):
        名 = str(body.get("名") or "").strip()
        簿 = self._载簿()
        item = 簿["适配器"].get(名)
        if not item:
            return {"错误": "未登记：%s" % 名}, 404
        if item.get("状态") != "已过境":
            return {"错误": "状态不对：%s（需 已过境）" % item.get("状态")}, 409
        回 = (item.get("回执") or [{}])[-1]
        item["状态"] = "已回执"
        item["回执确认时刻"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        self._存簿(簿)
        return {"名": 名, "状态": "已回执", "步骤": "5/7 回执",
                "回执号": 回.get("回执号"), "回执条数": len(item.get("回执") or [])}, 200

    # ── 七步之六：记账（只读）──
    def 适配器记账(self, 名=None):
        簿 = self._载簿()
        rows = []
        for n, it in 簿["适配器"].items():
            if 名 and n != 名:
                continue
            for r in it.get("回执") or []:
                rows.append(dict(r, 名=n, 证号=it.get("证号"), 状态=it.get("状态")))
        return {"记账条数": len(rows), "条": rows[-200:], "簿钉": self._簿钉()}, 200

    # ── 七步之七：除名 ──
    def 适配器除名(self, body):
        名 = str(body.get("名") or "").strip()
        簿 = self._载簿()
        item = 簿["适配器"].get(名)
        if not item:
            return {"错误": "未登记：%s" % 名}, 404
        if item.get("状态") == "已除名":
            return {"名": 名, "状态": "已除名"}, 200
        item["状态"] = "已除名"
        item["除名时刻"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        self._存簿(簿)
        return {"名": 名, "状态": "已除名", "步骤": "7/7 除名",
                "备注": "登记与回执留档不删"}, 200

    def 适配器列表(self, 名=None):
        簿 = self._载簿()
        if 名:
            it = 簿["适配器"].get(名)
            return ({"名": 名, "条目": it, "簿钉": self._簿钉()}, 200) if it \
                else ({"错误": "未登记：%s" % 名}, 404)
        out = [{k: v for k, v in it.items() if k != "回执"} for it in 簿["适配器"].values()]
        return {"适配器数": len(out), "适配器": out, "簿钉": self._簿钉()}, 200

    # ────────── 网络口子三色制 ──────────
    def _白名单(self):
        cfg = self._load_config() or {}
        return [str(x).strip().lower() for x in (cfg.get("网络白名单") or []) if str(x).strip()]

    @staticmethod
    def _主机(url):
        try:
            u = urlparse(url)
            h = (u.hostname or "").lower()
            return h, (("%s:%d" % (h, u.port)) if u.port else h)
        except Exception:
            return "", ""

    def _在白名单(self, url, 名单):
        h, hp = self._主机(url)
        if not h:
            return False
        for d in 名单:
            if d in (h, hp):
                return True
            if d.startswith("*.") and (h == d[2:] or h.endswith(d[1:])):
                return True
        return False

    def 网络状态(self):
        开关 = os.path.isfile(self.NET_TOKEN)
        return {"net_token": os.path.basename(self.NET_TOKEN), "开关": 开关,
                "开关说明": "有文件=总司令开；无文件=全拒（总线不越权）",
                "白名单": self._白名单(), "三色": 三色,
                "日志钉": self._账钉(self.NET_LOG)}, 200

    def 网络日志(self, limit=200):
        return {"条数": len(self._读账(self.NET_LOG, 5000)),
                "条": self._读账(self.NET_LOG, int(limit)),
                "日志钉": self._账钉(self.NET_LOG)}, 200

    def 网络请求(self, body):
        色 = str(body.get("色") or "").strip()
        网址 = str(body.get("网址") or body.get("url") or "").strip()
        if 色 not in ("绿", "黄", "红"):
            return {"错误": "色只能 绿/黄/红"}, 400
        if not 网址:
            return {"错误": "网址必填"}, 400
        亲令 = bool(body.get("亲令"))
        脱敏 = bool(body.get("脱敏"))
        开关 = os.path.isfile(self.NET_TOKEN)
        名单 = self._白名单()
        在内 = self._在白名单(网址, 名单)
        基 = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "色": 色, "网址": 网址,
              "开关": 开关, "白名单内": 在内}
        if not 开关:
            由 = "无 net_token 文件（总司令开关未开），网络口子全拒"
            self._记行(self.NET_LOG, dict(基, 结果="拒", 由=由))
            return {"放行": False, "色": 色, "由": 由}, 403
        if not 在内:
            由 = "目标不在白名单：%s" % (self._主机(网址)[0] or "?")
            self._记行(self.NET_LOG, dict(基, 结果="拒", 由=由, 白名单=名单))
            return {"放行": False, "色": 色, "由": 由, "白名单": 名单}, 403
        if 色 == "红" and not (亲令 and 脱敏):
            由 = "红灯上传需总司令亲令＋脱敏，缺一不可"
            self._记行(self.NET_LOG, dict(基, 结果="拒", 由=由))
            return {"放行": False, "色": 色, "由": 由}, 403
        try:
            if 色 == "红":
                req = urllib.request.Request(网址, data=b"desensitized-upload",
                                             headers={"Content-Type": "text/plain"},
                                             method="POST")
            else:
                req = urllib.request.Request(网址, headers={"User-Agent": "wei-yang-bus/eco"},
                                             method="GET")
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = r.read()
                code = r.status
        except urllib.error.HTTPError as e:
            由 = "目标返回 %s" % e.code
            self._记行(self.NET_LOG, dict(基, 结果="拒", 由=由, 状态码=e.code))
            return {"放行": False, "色": 色, "由": 由, "状态码": e.code}, 502
        except Exception as e:
            由 = "网络失败：%s: %s" % (type(e).__name__, e)
            self._记行(self.NET_LOG, dict(基, 结果="拒", 由=由))
            return {"放行": False, "色": 色, "由": 由}, 502
        钉 = _钉16(raw)
        行 = dict(基, 结果="放", 状态码=code, 钉=钉, 字节=len(raw))
        out = {"放行": True, "色": 色, "状态码": code, "钉": 钉, "字节": len(raw),
               "摘": raw.decode("utf-8", "replace")[:300]}
        if 色 == "黄":
            沙 = os.path.join(self.ECO, "黄灯下载")
            os.makedirs(沙, exist_ok=True)
            fn = os.path.join(沙, "下载_%s_%s.bin" % (time.strftime("%Y%m%d_%H%M%S"), 钉))
            with open(fn, "wb") as f:
                f.write(raw)
            三关 = {"沙盒隔离": True, "对拍钉": 钉, "钉账登簿": True, "落盘": os.path.basename(fn)}
            行["三关"] = 三关
            out["三关"] = 三关
        self._记行(self.NET_LOG, 行)
        return out, 200

    # ────────── 开房互聊路由 ──────────
    def _载房(self):
        d = self._读json(self.ROOMS, {})
        if not isinstance(d, dict) or not isinstance(d.get("房"), dict):
            d = {"房": {}}
        return d

    def _存房(self, d):
        self._写json(self.ROOMS, d)

    def _房应答(self, 簿, 成员, text, session):
        if 成员 == "总线替身":
            return {"成员": 成员, "final": "总线替身收到：%s" % str(text)[:60],
                    "rc": 0, "合信封": True}
        item = 簿["适配器"].get(成员)
        if not item or item.get("状态") == "已除名":
            return {"成员": 成员, "final": "", "rc": 9, "错误": "成员未登记或已除名"}
        res, code = self._过境调用(item, text, session)
        if code != 200:
            return {"成员": 成员, "final": "", "rc": 9,
                    "错误": res.get("错误", "过境失败")}
        env = res["信封"]
        return {"成员": 成员, "final": env.get("final", ""),
                "rc": env.get("rc", 0), "合信封": res.get("合信封")}

    def 房开(self, body):
        房名 = str(body.get("房名") or body.get("room") or "").strip()
        成员 = body.get("成员") or []
        if isinstance(成员, str):
            成员 = [成员]
        成员 = list(dict.fromkeys(str(m).strip() for m in 成员 if str(m).strip()))
        if not 房名:
            return {"错误": "房名必填"}, 400
        if len(成员) < 2:
            return {"错误": "房内成员须≥2（现 %d）" % len(成员)}, 400
        簿 = self._载簿()
        坏 = []
        for m in 成员:
            if m == "总线替身":
                continue
            it = 簿["适配器"].get(m)
            if not it or it.get("状态") == "已除名":
                坏.append(m)
        if 坏:
            return {"错误": "成员未登记或已除名：%s" % ",".join(坏)}, 400
        房 = self._载房()
        if 房名 in 房["房"]:
            return {"错误": "房已存在：%s" % 房名}, 409
        房["房"][房名] = {"房名": 房名, "成员": 成员, "轮数": 0,
                          "开房时刻": time.strftime("%Y-%m-%dT%H:%M:%S"),
                          "皮": "TABBIT 式自助对答"}
        self._存房(房)
        return {"房名": 房名, "成员": 成员, "轮数": 0, "状态": "已开房"}, 200

    def 房说(self, body):
        房名 = str(body.get("房名") or body.get("room") or "").strip()
        发言者 = str(body.get("发言者") or body.get("from") or "").strip()
        文本 = str(body.get("文本") or body.get("text") or "").strip()
        if not 文本:
            return {"错误": "文本必填"}, 400
        房 = self._载房()
        if 房名 not in 房["房"]:
            return {"错误": "无此房：%s" % 房名}, 404
        r = 房["房"][房名]
        if 发言者 not in r["成员"]:
            return {"错误": "发言者不在房内：%s" % 发言者}, 400
        簿 = self._载簿()
        应答 = [self._房应答(簿, m, 文本, 房名) for m in r["成员"] if m != 发言者]
        r["轮数"] = int(r.get("轮数") or 0) + 1
        r["最近发言"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        行 = {"t": r["最近发言"], "房名": 房名, "轮": r["轮数"], "发言者": 发言者,
              "文本": 文本[:200], "应答": 应答}
        self._记行(self.ROOM_AUDIT, 行)
        self._存房(房)
        return {"房名": 房名, "轮": r["轮数"], "发言者": 发言者, "应答": 应答,
                "审计钉": self._账钉(self.ROOM_AUDIT)}, 200

    def 房列表(self):
        房 = self._载房()
        out = [{k: v for k, v in r.items()} for r in 房["房"].values()]
        return {"房间数": len(out), "房": out,
                "审计钉": self._账钉(self.ROOM_AUDIT)}, 200

    def 房审计(self, 房名=None, limit=200):
        rows = self._读账(self.ROOM_AUDIT, 5000)
        if 房名:
            rows = [x for x in rows if x.get("房名") == 房名]
        return {"条数": len(rows), "条": rows[-int(limit):],
                "审计钉": self._账钉(self.ROOM_AUDIT)}, 200

    # ────────── 三簿钉齐 ──────────
    def 三簿钉(self):
        return {"适配器登记簿": {"径": "输出/生态/适配器登记簿.json", "钉": self._簿钉(),
                             "条": len(self._载簿()["适配器"])},
                "网络口子日志": {"径": "输出/生态/网络口子日志.jsonl",
                             "钉": self._账钉(self.NET_LOG),
                             "条": len(self._读账(self.NET_LOG, 100000))},
                "房间审计账": {"径": "输出/生态/房间审计账.jsonl",
                            "钉": self._账钉(self.ROOM_AUDIT),
                            "条": len(self._读账(self.ROOM_AUDIT, 100000))}}, 200
