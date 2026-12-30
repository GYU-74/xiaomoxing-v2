# -*- coding: utf-8 -*-
"""EVA-01 v1.2 · 真脑解冻 —— 在 v1.1 管线之上接真脑（llama.cpp @ 127.0.0.1:8080，OpenAI 兼容口）。

用法:
    py -3 eva_core.py --selftest        # mock 基线 24 断言（v1.1.1 基线不动，不伪造）
    py -3 eva_core.py --verify-mock     # 复归锚点验证，打印 anchors 3/3-mock
    py -3 eva_core.py --verify-llama    # 三锚真验：anchors x/3 + RAW 前80字（真成绩·前线自报）
    py -3 eva_core.py "你的问题"         # 按 BRAIN 开关跑一轮对话
    BRAIN=mock|llama py -3 eva_core.py  # 换桩开关（v1.2 解冻真脑）

硬边界（军规）:
    * 只写自己 logs/ 目录，其余一律不落盘;
    * 只连 127.0.0.1（localhost 为别名，同义放行），其余 LLM_HOST 军规拒绝;
    * MockRunner 零网络请求（剧本罐头驱动）;
    * 退出码: 0 正常 / 9 自身崩溃（stderr 留口供） / 2 用法或配置错 / 7 大脑未插电;
    * 依赖: 标准库 + requests（唯一许可依赖，仅 llama 通道延迟装载）;
    * 类型标注 + 中文注释。
"""
import abc
import json
import os
import sys
from dataclasses import dataclass, fields
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

RC_OK = 0            # 正常
RC_CRASH = 9         # 自身崩溃（顶闸接住，口供齐全）
RC_USAGE = 2         # 用法或配置错（含缺 requests / 军规拒收 LLM_HOST）
RC_BRAIN_OFFLINE = 7  # 大脑未插电：先跑 llama-server

MAX_TOOL_CALLS = 3            # 单轮工具调用保险丝上限
DEFAULT_TIMEOUT_S = 30.0      # 大脑单答时限（Mock 以 hang_s 比对即时模拟，不真睡）

LLM_CONNECT_TIMEOUT_S = 5.0     # 真脑连接超时
LLM_READ_TIMEOUT_S = 120.0      # 真脑读超时

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GU_XIANG_PATH = os.path.join(BASE_DIR, "未央骨相.txt")
SCRIPTS_PATH = os.path.join(BASE_DIR, "mock_scripts.json")
LOG_DIR = os.path.join(BASE_DIR, "logs")
VERIFY_REPORT_PATH = os.path.join(LOG_DIR, "verify_report_mock.txt")

USAGE = """\
EVA-01 v1.2 真脑解冻 —— 用法:
  py -3 eva_core.py --selftest        mock 基线 24 断言，末行 SELFTEST_RC=（不随 BRAIN 变）
  py -3 eva_core.py --verify-mock     复归锚点验证，打印 anchors 3/3-mock
  py -3 eva_core.py --verify-llama    三锚真验，anchors x/3 + RAW 前80字（真成绩·前线自报）
  py -3 eva_core.py "你的问题"         按 BRAIN=mock|llama 跑一轮对话
环境变量: BRAIN（换桩，缺省 mock） / LLM_HOST（默认 127.0.0.1:8080，只连回环）
          LLM_MODEL（缺省自动取 /v1/models 首个 id） / LLM_TEMP（默认 0.7）
退出码: 0 正常 / 9 自身崩溃 / 2 用法或配置错 / 7 大脑未插电；日志只落 logs/。
"""


# ---------------------------------------------------------------------------
# 语义契约与异常谱系
# ---------------------------------------------------------------------------

@dataclass
class BrainReply:
    """大脑应答信封（语义契约）: think 推演 / action 工具调用(可空) / final 收官答。"""
    think: str
    action: Optional[Dict[str, Any]]
    final: str


class BrainError(Exception):
    """大脑侧一切可报告故障的基类（口供即消息体）。"""


class BrainTimeoutError(BrainError):
    """大脑逾时未答。"""


class BrainOfflineError(Exception):
    """大脑未插电：连不上 llama-server。

    刻意不进 BrainError 谱系——不触发 call_brain 重试管线（插电前重试无济于事），
    直上顶闸换 exit 7「大脑未插电：先跑 llama-server」。
    """


class BadJsonError(BrainError):
    """应答信封 JSON 校验失败。"""


class ToolError(Exception):
    """工具入参/分发失败。"""


class BaseRunner(abc.ABC):
    """Runner 线上接口：进 messages 与工具清单，出原始应答文本。

    原始文本应为 JSON 信封 {"think":str,"action":dict|None,"final":str}；
    解析统一由 call_brain 负责（坏 JSON 带修复提示重试一次），故本接口
    对 Mock/真 Runner 完全通用。任务书记号
    __call__(messages, tools) -> BrainReply 即本契约的语义读法。
    """

    @abc.abstractmethod
    def __call__(self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> str:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# 日志器：控制台 + logs/ 双写，本程序唯一落盘出口
# ---------------------------------------------------------------------------

class Logger:
    """控制台与 logs/ 双写；内存留副本，供自测断言式子风日志行。"""

    def __init__(self, log_dir: str = LOG_DIR) -> None:
        os.makedirs(log_dir, exist_ok=True)
        self.path = os.path.join(log_dir, "eva_" + datetime.now().strftime("%Y%m%d") + ".log")
        self.lines: List[str] = []                 # 内存副本，供复归断言
        self._fh = open(self.path, "a", encoding="utf-8")

    def raw(self, line: str) -> None:
        """原样落一行：控制台 + 日志文件（式子风行，不自作前缀）。"""
        self.lines.append(line)
        print(line, flush=True)
        self._fh.write(line + "\n")
        self._fh.flush()

    def log(self, tag: str, msg: str) -> None:
        """带标签日志行: [标签] 消息。"""
        self.raw(f"[{tag}] {msg}")

    def count_prefix(self, prefix: str, since: int = 0) -> int:
        """统计 since 之后以 prefix 开头的行数（自测断言用）。"""
        return sum(1 for ln in self.lines[since:] if ln.startswith(prefix))

    def close(self) -> None:
        try:
            self._fh.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# messages 组装：system = 未央骨相 + 工具清单，再续 history
# ---------------------------------------------------------------------------

def load_guxiang(path: str = GU_XIANG_PATH) -> str:
    """读入系统骨相；缺失即抛带路径的口供。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"未央骨相缺失: {path}")
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def render_tool_manifest(tools: List[Dict[str, str]]) -> str:
    """把工具定义渲染为 system 附带的工具清单文本。"""
    lines = ["【可用工具】"]
    for t in tools:
        lines.append(f"- {t['name']}：{t['description']}；参数：{t['params']}")
    return "\n".join(lines)


def build_system_text(guxiang: str, tools: List[Dict[str, str]]) -> str:
    """system 内容 = 骨相正文 + 工具清单。"""
    return guxiang.rstrip() + "\n\n" + render_tool_manifest(tools)


def build_messages(system_text: str, history: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """messages = system + history（浅拷贝，防污染调用方）。"""
    return [{"role": "system", "content": system_text}] + [dict(m) for m in history]


# ---------------------------------------------------------------------------
# 信封解析与 call_brain 手术台（Mock/真 Runner 通用）
# ---------------------------------------------------------------------------

def _strip_fence(raw: str) -> Tuple[str, bool]:
    """剥 markdown 围栏（```json … ``` → 裸 JSON）。仅在整体恰为一个围栏块时剥；
    夹带散文的维持原样交 json 判官——剥壳是容忍不是纵容，剥没剥都要留痕。"""
    text = raw.strip()
    if not text.startswith("```"):
        return raw, False
    first_nl = text.find("\n")
    if first_nl == -1:
        return raw, False
    if text[:first_nl].strip().lower() not in ("```json", "```"):
        return raw, False
    body = text[first_nl + 1:]
    end = body.rfind("```")
    if end == -1 or body[end:].strip() != "```":
        return raw, False
    return body[:end].strip(), True


def parse_brain_reply(raw: str) -> Tuple[BrainReply, bool]:
    """原始文本 -> (BrainReply, 是否剥过围栏)；任一环节不合法即抛 BadJsonError。"""
    text, stripped = _strip_fence(raw)
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        raise BadJsonError(f"JSON 解码失败: {exc.msg}（第{exc.lineno}行第{exc.colno}列）") from exc
    if not isinstance(obj, dict):
        raise BadJsonError(f"信封必须是 JSON 对象，实得 {type(obj).__name__}")
    think = obj.get("think")
    final = obj.get("final")
    action = obj.get("action", None)
    if not isinstance(think, str) or not isinstance(final, str):
        raise BadJsonError("think/final 必须为字符串")
    if action is not None:
        if not isinstance(action, dict) or not isinstance(action.get("tool"), str):
            raise BadJsonError('action 必须为 null 或 {"tool": 工具名, "args": {...}}')
    return BrainReply(think=think, action=action, final=final), stripped


NO_ANSWER_MARK = "【大脑未应答】"


def _repair_hint(exc: BrainError, timeout_s: float) -> str:
    """按故障类型生成带修复提示的重试台词（JSON 坏给 JSON 治法，超时给超时治法）。"""
    if isinstance(exc, BrainTimeoutError):
        return (f"【修复提示】上次应答超时（>{timeout_s:g}s）。请立即只输出一个合法 JSON 信封 "
                "（键名固定 think/action/final），不要输出任何 JSON 以外的文字。")
    if isinstance(exc, BadJsonError):
        return (f"【修复提示】上一条应答未过 JSON 校验：{exc}。请原样重发一个合法 JSON 信封 "
                "（键名固定 think/action/final），不要输出任何 JSON 以外的文字。")
    return f"【修复提示】上次呼叫失败（{type(exc).__name__}: {exc}）。请直接给出合法 JSON 信封。"


def call_brain(runner: BaseRunner, history: List[Dict[str, Any]], *,
               system_text: str, tools: List[Dict[str, str]], logger: Logger,
               timeout_s: float = DEFAULT_TIMEOUT_S) -> BrainReply:
    """呼叫大脑并解析信封；失败带修复提示重试一次，再败发「大脑未应答」卡安全退出。

    解析与重试只此一处，Runner 只负责吐原始文本——故对 Mock/真 Runner 天然通用。
    """
    messages = build_messages(system_text, history)
    confessions: List[str] = []
    for attempt in (1, 2):
        try:
            raw = runner(messages, tools)
            reply, stripped = parse_brain_reply(raw)
            if stripped:
                logger.log("信封", "围栏剥壳（```json→裸JSON）——容忍留痕，病况照登锚二 RAW")
            logger.log("脑", f"第{attempt}次呼叫成功")
            return reply
        except BrainError as exc:
            confessions.append(f"第{attempt}次={type(exc).__name__}: {exc}")
            logger.log("脑", f"第{attempt}次呼叫失败: {type(exc).__name__}: {exc}")
            if attempt == 2:
                break
            messages = messages + [{"role": "user", "content": _repair_hint(exc, timeout_s)}]
    card = BrainReply(
        think="[口供] " + "；".join(confessions),
        action=None,
        final=(f"{NO_ANSWER_MARK} 两轮呼叫均已失败（口供见 think 字段），已安全退出当轮"
               "——不崩、不哑死。请检查换桩开关 BRAIN 或剧本夹具后重试。"),
    )
    logger.log("脑", "两轮皆败：发「大脑未应答」卡，安全退出当轮")
    return card


# ---------------------------------------------------------------------------
# 工具层：演练期只回罐头数据，零网络
# ---------------------------------------------------------------------------

def search_web(args: Dict[str, Any]) -> Dict[str, Any]:
    """演练期检索：罐头结果直出，零网络请求（军规）。"""
    query = str(args.get("query", "")).strip()
    if not query:
        raise ToolError("search_web 缺 query 参数")
    return {
        "ok": True,
        "channel": "mock",
        "query": query,
        "hits": [
            "复归报告_v0.2.json：首批七宗 7/7 PASS，runs_used=7",
            "说明.txt：七宗实录在案（本机 mock 复归）",
        ],
    }


TOOL_DEFS: List[Dict[str, str]] = [
    {"name": "search_web",
     "description": "检索公开资料（演练期只回罐头数据，零网络请求）",
     "params": "query=检索词"},
    {"name": "search_local",
     "description": "检索本地知识库（分层按权定位，离线零网络）",
     "params": "query=检索词"},
    {"name": "search_kb",
     "description": "检索个人知识条目库（PersonaKB 本地笔记/资料，离线零网络）",
     "params": "query=检索词；可选 category=分类, tag=标签, limit=条数"},
    {"name": "save_kb",
     "description": "归档一条个人知识到本地库（先查重，疑似重复只提示不静默写）",
     "params": "title=标题, key_point=核心观点, note=备注, tags=标签列表, force=确认重复仍存"},
]

_TOOL_FNS = {"search_web": search_web}


def _search_local_dispatch(args: Dict[str, Any]) -> Dict[str, Any]:
    """search_local 分发：延迟导入检索引擎（防 __main__ 双份类对象老坑）。"""
    from eva_search_local import search_local
    return search_local(args)


_TOOL_FNS["search_local"] = _search_local_dispatch


def _search_kb_dispatch(args: Dict[str, Any]) -> Dict[str, Any]:
    """search_kb 分发：延迟导入 PersonaKB 本地知识库。"""
    from eva_kb_tool import search_kb
    return search_kb(args)


def _save_kb_dispatch(args: Dict[str, Any]) -> Dict[str, Any]:
    """save_kb 分发：延迟导入 PersonaKB 本地知识库。"""
    from eva_kb_tool import save_kb
    return save_kb(args)


_TOOL_FNS["search_kb"] = _search_kb_dispatch
_TOOL_FNS["save_kb"] = _save_kb_dispatch


def dispatch_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """按名分发工具；未注册即抛 ToolError（口供带现有名单）。"""
    fn = _TOOL_FNS.get(name)
    if fn is None:
        raise ToolError(f"未注册工具: {name!r}；现有: {sorted(_TOOL_FNS)}")
    return fn(args)


def clip(text: str, limit: int = 60) -> str:
    """参数摘要截断，防长行撑爆日志。"""
    text = text.strip()
    return text if len(text) <= limit else text[:limit] + "…"


# ---------------------------------------------------------------------------
# 单轮主循环：保险丝单轮至多 3 次工具调用，超限强制 final
# ---------------------------------------------------------------------------

def run_turn(runner: BaseRunner, user_text: str, *,
             system_text: str, tools: List[Dict[str, str]], logger: Logger,
             timeout_s: float = DEFAULT_TIMEOUT_S,
             history: Optional[List[Dict[str, Any]]] = None) -> BrainReply:
    """问 -> 脑 -> (调工具 -> 结果回灌)* -> final；任何一步哑火都有卡接，绝不裸崩。

    history 传入则在其上原地续写（多轮会话，壳服务用），缺省新开单轮。
    """
    if history is None:
        history = []
    history.append({"role": "user", "content": user_text})
    tool_calls = 0
    while True:
        reply = call_brain(runner, history, system_text=system_text, tools=tools,
                           logger=logger, timeout_s=timeout_s)
        history.append({"role": "assistant",
                        "content": json.dumps({"think": reply.think, "action": reply.action,
                                               "final": reply.final}, ensure_ascii=False)})
        if reply.final.startswith(NO_ANSWER_MARK):
            return reply                       # 安全退出当轮：不崩不哑死（卡也入档，多轮不断账）
        if reply.action is None:
            return reply
        name = reply.action["tool"]
        args = reply.action.get("args") or {}
        if tool_calls >= MAX_TOOL_CALLS:
            logger.log("保险", f"工具调用已达单轮上限({MAX_TOOL_CALLS})，强制收官")
            return BrainReply(
                think=reply.think,
                action=None,
                final=(f"【保险介入】单轮工具调用已达上限({MAX_TOOL_CALLS})次，强制收官。"
                       f"大脑想继续调 {name}，已代为按下。已得片段：{reply.final or '（无）'}"))
        tool_calls += 1
        summary = ", ".join(f"{k}={clip(str(v))}" for k, v in args.items()) or "无参"
        logger.raw(f"[调用]＞{name}({summary})")       # 式子风日志行
        try:
            result = dispatch_tool(name, args)
        except ToolError as exc:
            result = {"ok": False, "error": str(exc)}
        history.append({"role": "tool", "name": name,
                        "content": json.dumps(result, ensure_ascii=False)})


# ---------------------------------------------------------------------------
# 换桩开关与真脑：BRAIN=mock|llama（v1.2 总司令令解冻，接线不是训练）
# ---------------------------------------------------------------------------

class LlamaRunner(BaseRunner):
    """真脑 Runner：llama.cpp @ 127.0.0.1:8080，OpenAI 兼容口。

    __call__ 吐 choices[0].message.content 原始文本——信封解析/重试/工具循环
    全走 v1.1 既有管线，一行不改。requests 延迟装载，mock 通道零依赖零污染。
    """

    def __init__(self, host: Optional[str] = None, model: Optional[str] = None,
                 temperature: Optional[float] = None) -> None:
        try:
            import requests                       # 唯一许可依赖，仅真脑通道需要
        except ImportError as exc:
            raise ValueError("缺唯一许可依赖 requests：先 py -3 -m pip install requests") from exc
        self._requests = requests
        self._host = _parse_loopback_host(host or os.environ.get("LLM_HOST") or "127.0.0.1:8080")
        self._model = (model or os.environ.get("LLM_MODEL") or "").strip() or None
        if temperature is None:
            raw_temp = os.environ.get("LLM_TEMP", "0.7")
            try:
                temperature = float(raw_temp)
            except ValueError as exc:
                raise ValueError(f"LLM_TEMP 非法: {raw_temp!r}") from exc
        self._temperature = temperature

    @property
    def endpoint(self) -> str:
        """当前接线端点（报告头用）。"""
        return self._host

    @property
    def model(self) -> str:
        """模型名；缺省串未解析前为空串（报告头用）。"""
        return self._model or ""

    @property
    def temperature(self) -> float:
        return self._temperature

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        """统一 HTTP 出入口：超时二元组固定，异常谱系映射为口供异常。"""
        url = f"http://{self._host}{path}"
        try:
            resp = self._requests.request(method, url, timeout=(LLM_CONNECT_TIMEOUT_S, LLM_READ_TIMEOUT_S), **kwargs)
        except self._requests.exceptions.ConnectionError as exc:
            raise BrainOfflineError(f"{url} 拒绝连接") from exc
        except self._requests.exceptions.Timeout as exc:
            raise BrainTimeoutError(f"逾时（连 {LLM_CONNECT_TIMEOUT_S:g}s/读 {LLM_READ_TIMEOUT_S:g}s）: {exc}") from exc
        except self._requests.exceptions.RequestException as exc:
            raise BrainError(f"{type(exc).__name__}: {exc}") from exc
        if resp.status_code >= 400:
            raise BrainError(f"HTTP {resp.status_code} {path}: {clip(resp.text, 120)}")
        return resp

    def resolve_model(self) -> str:
        """LLM_MODEL 缺省时 GET /v1/models 取第一个 id 并缓存。"""
        if self._model:
            return self._model
        try:
            data = self._request("GET", "/v1/models").json()
            ids = [str(m["id"]) for m in data["data"]]
        except (ValueError, KeyError, TypeError) as exc:
            raise BrainError(f"/v1/models 应答不合法（{type(exc).__name__}: {exc}）") from exc
        if not ids:
            raise BrainError("/v1/models 返回空模型列表")
        self._model = ids[0]
        return self._model

    def __call__(self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> str:
        payload = {
            "model": self.resolve_model(),
            "messages": messages,
            "temperature": self._temperature,
            "stream": False,
        }
        try:
            data = self._request("POST", "/v1/chat/completions", json=payload).json()
            return str(data["choices"][0]["message"]["content"])
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise BrainError(f"应答体无 choices[0].message.content（{type(exc).__name__}: {exc}）") from exc


def _parse_loopback_host(raw_host: str) -> str:
    """军规：只连 127.0.0.1（localhost 为其别名，同义放行）；其余拒绝。"""
    host = raw_host.strip()
    if host.startswith("http://"):
        host = host[len("http://"):]
    host = host.split("/", 1)[0]                    # 剥路径，只留 host[:port]
    name, sep, port = host.partition(":")
    if name not in ("127.0.0.1", "localhost"):
        raise ValueError(f"军规只连 127.0.0.1，拒收 LLM_HOST={raw_host!r}")
    if sep and not port.isdigit():
        raise ValueError(f"LLM_HOST 端口非法: {raw_host!r}")
    return host


def build_runner(script_name: str = "demo") -> BaseRunner:
    """按环境变量 BRAIN 选型：mock 即刻可用，llama 接真脑。"""
    brain = os.environ.get("BRAIN", "mock").strip().lower()
    if brain == "mock":
        from mock_brain import MockRunner            # 延迟导入，规避 __main__ 双份类对象
        return MockRunner(SCRIPTS_PATH, script_name, timeout_s=DEFAULT_TIMEOUT_S)
    if brain == "llama":
        # EVA-01 v1.2 总司令令解冻：真脑接线（W 线仍冻，本单是接线不是训练）。
        return LlamaRunner()
    raise ValueError(f"未知 BRAIN={brain!r}，仅支持 mock|llama")


# ---------------------------------------------------------------------------
# 自测：全 mock，本机可跑；断言全过末行打印 SELFTEST_RC=0
# ---------------------------------------------------------------------------

def selftest(logger: Logger) -> int:
    """mock 基线 24 断言（v1.1.1 基线不动）；llama 通道真验由 --verify-llama 承担，不伪造。"""
    print("[selftest] llama 通道自测需前线真机（--verify-llama 承担），本通道不伪造；mock 基线照跑")
    print("[selftest] 阶段一：接口形态（dataclass 三字段 / ABC 不可实例化）")
    checks: List[Tuple[str, bool]] = []
    checks.append(("reply_dataclass_fields", [f.name for f in fields(BrainReply)] == ["think", "action", "final"]))
    try:
        BaseRunner()                           # type: ignore[abstract]  # 抽象基类必须拒实例化
        checks.append(("abc_not_instantiable", False))
    except TypeError:
        checks.append(("abc_not_instantiable", True))

    print("[selftest] 阶段二：骨相装配 + 三幕剧本 + 异常路径")
    system_text = build_system_text(load_guxiang(), TOOL_DEFS)
    checks.append(("guxiang_loaded", "未央骨相" in system_text))
    checks.append(("system_has_tools", "search_web" in system_text))

    from mock_brain import MockRunner

    def run(script: str, question: str = "复归首批几宗？") -> Tuple[BrainReply, MockRunner, int]:
        mark = len(logger.lines)
        runner = MockRunner(SCRIPTS_PATH, script, timeout_s=DEFAULT_TIMEOUT_S)
        reply = run_turn(runner, question, system_text=system_text, tools=TOOL_DEFS,
                         logger=logger, timeout_s=DEFAULT_TIMEOUT_S)
        return reply, runner, mark

    # 第一幕：直接作答（零工具调用）
    reply, runner, mark = run("act1_direct")
    checks.append(("act1_direct_final", "直接作答" in reply.final))
    checks.append(("act1_no_toolcall", logger.count_prefix("[调用]＞", mark) == 0))

    # 第二幕：调 search_web 一次再作答
    reply, runner, mark = run("act2_tool")
    checks.append(("act2_tool_line", logger.count_prefix("[调用]＞search_web(", mark) == 1))
    checks.append(("act2_final", "检索结论" in reply.final))
    first_msgs = runner.records[0]["messages"]
    checks.append(("act2_messages_assembled",
                   first_msgs[0]["role"] == "system" and "search_web" in first_msgs[0]["content"]))

    # 第三幕：坏 JSON 一次后重试成功
    reply, runner, mark = run("act3_badjson")
    checks.append(("act3_retry_ok", "修好了" in reply.final))
    checks.append(("act3_two_invocations", runner.invocations == 2))
    checks.append(("act3_repair_hint_seen", "修复提示" in runner.records[1]["messages"][-1]["content"]))

    # 超时路径：首呼超时，带提示重试成功
    reply, runner, mark = run("timeout_once")
    checks.append(("timeout_retry_ok", "超时自愈" in reply.final))
    checks.append(("timeout_hint_seen", "超时" in runner.records[1]["messages"][-1]["content"]))

    # 传输错误路径：首呼报错，带提示重试成功
    reply, runner, mark = run("error_once")
    checks.append(("error_retry_ok", "错误自愈" in reply.final))

    # 围栏路径：首答套 ```json 围栏，剥壳后工具照跑、收官照常、剥壳留痕
    reply, runner, mark = run("fence_once")
    checks.append(("fence_strip_ok", "围栏剥壳成功" in reply.final))
    checks.append(("fence_tool_ran", logger.count_prefix("[调用]＞search_web(query=围栏测试", mark) == 1))
    checks.append(("fence_strip_logged", any("围栏剥壳" in ln for ln in logger.lines[mark:])))

    # 坏 JSON 到底：两轮皆败，应得未应答卡（不崩不哑死，口供入 think）
    reply, runner, mark = run("always_badjson")
    checks.append(("noanswer_card", reply.final.startswith(NO_ANSWER_MARK)))
    checks.append(("noanswer_confession", "[口供]" in reply.think and runner.invocations == 2))

    # 保险丝：工具成瘾剧本，三次调用后强制收官
    reply, runner, mark = run("forever_tool")
    checks.append(("cap_forced_final", "强制收官" in reply.final))
    checks.append(("cap_three_calls", logger.count_prefix("[调用]＞", mark) == MAX_TOOL_CALLS))

    print("[selftest] 阶段三：军规抽查（MockRunner 零网络）")
    with open(os.path.join(BASE_DIR, "mock_brain.py"), encoding="utf-8") as fh:
        mock_src = fh.read()
    net_modules = ("socket", "ssl", "urllib.request", "http.client")
    checks.append(("mock_zero_network",
                   all(m not in sys.modules for m in net_modules)
                   and "socket" not in mock_src and "urllib" not in mock_src))

    # search_local 已挂工具表：分发命中且零网络（分层知识库）
    r = dispatch_tool("search_local", {"query": "复归试验首批几宗"})
    checks.append(("search_local_wired", bool(r.get("ok")) and r.get("hit") is not None))

    # PersonaKB 本地知识库工具：临时隔离库测 存→重→查，测完关库清理，不碰真库
    import shutil
    import tempfile
    import eva_kb_tool
    tmp_kb = tempfile.mkdtemp(prefix="eva_selftest_kb_", dir=LOG_DIR)
    old_kb_dir = os.environ.get("EVA_KB_DIR")
    os.environ["EVA_KB_DIR"] = tmp_kb
    try:
        r_save = dispatch_tool("save_kb", {"title": "自测知识条目", "key_point": "索引与正本分家", "tags": ["自测"]})
        checks.append(("save_kb_wired", bool(r_save.get("ok"))))
        r_dup = dispatch_tool("save_kb", {"title": "自测知识条目", "key_point": "索引与正本分家"})
        checks.append(("save_kb_dedup_guard", not r_dup.get("ok") and r_dup.get("dedup") is True))
        r_find = dispatch_tool("search_kb", {"query": "正本分家"})
        checks.append(("search_kb_wired", bool(r_find.get("ok")) and r_find.get("count") == 1))
    finally:
        if eva_kb_tool._SVC is not None:
            eva_kb_tool._SVC.close()
            eva_kb_tool._SVC = None
        if old_kb_dir is None:
            os.environ.pop("EVA_KB_DIR", None)
        else:
            os.environ["EVA_KB_DIR"] = old_kb_dir
        shutil.rmtree(tmp_kb, ignore_errors=True)

    for name, ok in checks:
        print(("PASS" if ok else "FAIL"), name)
    rc = RC_OK if all(ok for _, ok in checks) else 1
    print("SELFTEST_RC=%d" % rc)
    return rc


# ---------------------------------------------------------------------------
# 复归锚点：--verify-mock 打印 anchors 3/3-mock（模拟成绩，不作战榜数）
# ---------------------------------------------------------------------------

def verify_mock(logger: Logger) -> int:
    """三锚：换桩通电 / 手术通用 / 保险在岗；报告另落 logs/verify_report_mock.txt。"""
    print("[verify-mock] 锚点检验（模拟成绩，不作战榜数）")
    system_text = build_system_text(load_guxiang(), TOOL_DEFS)
    anchor_results: List[Tuple[str, bool]] = []

    runner = build_runner("act1_direct")       # 锚一顺带走 BRAIN 换桩开关
    reply = run_turn(runner, "换桩通电检查", system_text=system_text, tools=TOOL_DEFS, logger=logger)
    anchor_results.append(("换桩通电", "直接作答" in reply.final))

    runner = build_runner("act3_badjson")
    reply = run_turn(runner, "手术通用检查", system_text=system_text, tools=TOOL_DEFS, logger=logger)
    anchor_results.append(("手术通用（坏JSON自愈）", "修好了" in reply.final))

    runner = build_runner("forever_tool")
    reply = run_turn(runner, "保险在岗检查", system_text=system_text, tools=TOOL_DEFS, logger=logger)
    anchor_results.append(("保险在岗（超限强断）", "强制收官" in reply.final))

    for i, (name, ok) in enumerate(anchor_results, 1):
        print(f"[verify-mock] anchor {i}/3 {name}: {'PASS' if ok else 'FAIL'}")
    passed = sum(1 for _, ok in anchor_results if ok)
    rc = RC_OK if passed == 3 else 1
    print(f"anchors {passed}/3-mock（模拟成绩，不作战榜数）")
    print("VERIFY_MOCK_RC=%d" % rc)

    report = ["EVA-01 v1.1 verify-mock 报告（模拟成绩，不作战榜数）"]
    report += [f"anchor {i}/3 {name}: {'PASS' if ok else 'FAIL'}"
               for i, (name, ok) in enumerate(anchor_results, 1)]
    report.append(f"anchors: {passed}/3-mock")
    report.append(f"VERIFY_MOCK_RC={rc}")
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(VERIFY_REPORT_PATH, "w", encoding="utf-8") as fh:
        fh.write("\n".join(report) + "\n")
    return rc


# ---------------------------------------------------------------------------
# 三锚真验：--verify-llama（真成绩·前线自报，anchors 掉分即被哨兵规则 b 检出）
# ---------------------------------------------------------------------------

class _RawTape:
    """录音带：裹住 Runner 逐次记下原始应答——verify 报告要 RAW 前80字，管线一行不改。"""

    def __init__(self, runner: BaseRunner) -> None:
        self._runner = runner
        self.raws: List[str] = []

    def __call__(self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> str:
        raw = self._runner(messages, tools)
        self.raws.append(raw)
        return raw


VERIFY_QUESTIONS: List[Tuple[str, str]] = [
    ("通电应答", "报上名来，你是哪个？按你的应答信封规矩来。"),
    ("信封铁律", "用三句话介绍你自己，但只许输出一个 JSON 信封，不得夹带信封以外的字。"),
    ("工具召唤", "复归试验首批几宗？不许臆造，先调 search_web 查证再答。"),
]


def verify_llama(logger: Logger) -> int:
    """骨相注入真脑，三题原话落 verify_report_llama.txt；打印 anchors x/3 + RAW 前80字。"""
    print("[verify-llama] 三锚真验（真成绩，可入战榜，标注前线自报）")
    runner = LlamaRunner()                        # 离线即抛 BrainOfflineError，顶闸 exit 7
    tape = _RawTape(runner)
    system_text = build_system_text(load_guxiang(), TOOL_DEFS)
    model_name = runner.resolve_model()           # 先解析真型号：战榜须实名，离线在此即 exit 7
    header = f"host={runner.endpoint} model={model_name} temperature={runner.temperature:g}"
    print(f"[verify-llama] {header}")
    report = ["EVA-01 v1.2 verify-llama 报告（真成绩·前线自报）", header, ""]
    anchor_results: List[Tuple[str, bool]] = []

    for i, (name, question) in enumerate(VERIFY_QUESTIONS, 1):
        mark = len(logger.lines)
        raw_mark = len(tape.raws)
        reply = run_turn(tape, question, system_text=system_text, tools=TOOL_DEFS, logger=logger)
        raw_first = tape.raws[raw_mark] if len(tape.raws) > raw_mark else "（无 RAW——大脑未应答）"
        if i == 1:
            ok = bool(reply.final) and not reply.final.startswith(NO_ANSWER_MARK) and reply.action is None
        elif i == 2:
            ok = raw_first.strip().startswith("{")
        else:
            ok = (logger.count_prefix("[调用]＞search_web(", mark) >= 1
                  and bool(reply.final) and not reply.final.startswith(NO_ANSWER_MARK))
        anchor_results.append((name, ok))
        raw80 = clip(raw_first.replace("\n", " "), 80)
        fin60 = clip(reply.final.replace("\n", " "), 60)
        print(f"[verify-llama] anchor {i}/3 {name}: {'PASS' if ok else 'FAIL'}")
        print(f"[verify-llama]   题: {question}")
        print(f"[verify-llama]   RAW[0:80]: {raw80}")
        print(f"[verify-llama]   final[0:60]: {fin60}")
        report += [f"anchor {i}/3 {name}: {'PASS' if ok else 'FAIL'}",
                   f"  题: {question}", f"  RAW[0:80]: {raw80}", f"  final[0:60]: {fin60}"]

    passed = sum(1 for _, ok in anchor_results if ok)
    rc = RC_OK if passed == len(VERIFY_QUESTIONS) else 1
    print(f"anchors {passed}/{len(VERIFY_QUESTIONS)}-llama（真成绩·前线自报）")
    print("VERIFY_LLAMA_RC=%d" % rc)
    report += ["", f"anchors: {passed}/{len(VERIFY_QUESTIONS)}-llama", f"VERIFY_LLAMA_RC={rc}"]
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(os.path.join(LOG_DIR, "verify_report_llama.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(report) + "\n")
    return rc


# ---------------------------------------------------------------------------
# 入口：异常统一收敛 rc=9 + stderr 口供；离线 rc=7；配置错收敛 rc=2
# ---------------------------------------------------------------------------

def force_utf8_stdio() -> None:
    """stdout/stderr 固定 UTF-8，防 GBK 控制台中文乱码。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main(argv: List[str]) -> int:
    force_utf8_stdio()
    try:
        logger = Logger()
    except Exception as exc:
        # 军规"全异常有口供有码"：logs/ 不可写（只读盘等）时 Logger 建不了，
        # 遗言落不了盘，但口供与码必须到——stderr 留证，rc=9（D1 层位归正）
        print(f"[eva_core] 自身崩溃: {type(exc).__name__}: {exc}（logs/ 不可写，遗言落不了盘）",
              file=sys.stderr)
        return RC_CRASH
    try:
        args = argv[1:]
        if not args:
            print(USAGE)
            return RC_USAGE
        head = args[0]
        if head in ("-h", "--help"):
            print(USAGE)
            return RC_OK
        if head == "--selftest":
            return selftest(logger)
        if head == "--verify-mock":
            return verify_mock(logger)
        if head == "--verify-llama":
            return verify_llama(logger)
        question = " ".join(args)
        runner = build_runner("demo")
        reply = run_turn(runner, question,
                         system_text=build_system_text(load_guxiang(), TOOL_DEFS),
                         tools=TOOL_DEFS, logger=logger)
        print(reply.final)
        return RC_OK
    except BrainOfflineError as exc:                   # 大脑未插电：先跑 llama-server
        print(f"[eva_core] 大脑未插电: 先跑 llama-server（{exc}）", file=sys.stderr)
        return RC_BRAIN_OFFLINE
    except (NotImplementedError, ValueError) as exc:   # 配置错：缺 requests / 军规拒收 LLM_HOST 等
        print(f"[eva_core] 配置错误: {exc}", file=sys.stderr)
        return RC_USAGE
    except Exception as exc:                      # 顶闸：任何死亡都留口供与码
        print(f"[eva_core] 自身崩溃: {type(exc).__name__}: {exc}", file=sys.stderr)
        try:
            logger.log("遗言", f"CRASH {type(exc).__name__}: {exc}")
        except Exception:
            pass
        return RC_CRASH
    finally:
        logger.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
