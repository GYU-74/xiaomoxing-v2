# -*- coding: utf-8 -*-
"""gold_pipeline.py · EVA 金标状态机与证据链核验 v2（对齐回执 P0-1：能运行≠答对，自报凭证一律不认）

硬规则：
- 代码输出问答：真跑取 stdout，与自然语言答案规范化精确比对，不匹配判 SEMANTIC_WRONG；
- 乐理频谱：删除 50~1250Hz 范围后门，按图像内容字节钉提取真实峰频，逐音 ±20Hz 核对并保存峰频列表；
- official_external 须受信源注册表＋版本＋来源＋target_pin（自写概念卡/家语/合成乐理禁挂）；
- human_pass 须审核人/时刻/记录号/target_pin；independent_teacher_pass 须异模型族＋原始verdict＋证据钉；
- execution_verified 须 safe-exec 完整链，支持分流点重跑；synthetic_rule_verified 按 rule_id 调注册规则真重算。
"""
import hashlib
import json
import re
import time
from pathlib import Path

from judge_protocol import 格式判错, VER as JUDGE_VER
from safe_exec import 安全执行Python, VER as EXEC_VER
from corpus_secrets import scan as 密钥扫描, RULESET_VERSION as SECRET_RULESET_VER  # 薅自 corpusops/secrets.py（36条正则）

GOLD_VER = "gold-pipe-2.0.3"
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
受信官方源 = {
    "wanng/laion-high-resolution-chinese": "dataset-card-v1",
    "pengzhendong/Common-Voice-Chinese-China": "cv2.0-official-transcript",
    "public-domain-shijing": "public-domain",
    "public-domain-lunyu": "public-domain",
    "public-domain-daodejing": "public-domain",
    "public-domain-hongloumeng": "public-domain",
    "public-domain-dufu": "public-domain",
    "public-domain-renjian-cihua": "public-domain",
    "coco-cn-official": "v1.1-20180912-human-written",
    "open-music-theory-v2": "CC-BY-SA-4.0-OMT2",
}


def _钉(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def 验证Python代码(code: str, 期望输出: str = "", timeout: float = 3.0, *, trusted_fixture: bool = True) -> dict:
    """经 safe_exec 执行（受信夹具 trusted_fixture=True；模型自产不可信码须传 False）。"""
    return 安全执行Python(code, 期望输出, timeout=timeout, trusted_fixture=trusted_fixture)


def _规范化输出(s: str) -> str:
    s = (s or "").strip().rstrip("。").strip()
    s = re.sub(r"^输出(?:结果)?(?:是|为|：|:)?\s*", "", s)
    s = re.sub(r"^(?:结果|答案)(?:是|为|：|:)?\s*", "", s)
    s = s.strip().strip("\"'`")
    # 列表/数字内部空白归一：[1, 2, 3] == [1,2,3]
    if (s.startswith("[") and s.endswith("]")) or (s.startswith("{") and s.endswith("}")):
        s = re.sub(r"\s+", "", s)
        s = s.replace('"', "'")
    return s


def 从答案提取期望输出(答: str) -> str | None:
    """从自然语言答案提取明确输出断言（输出5 / 输出是4。 / 结果为[1,2,3] / 打印4）。"""
    首 = 答.strip().splitlines()[0] if 答.strip() else ""
    m = re.search(r"(?:输出|打印|返回|结果|答案)(?:结果)?(?:是|为|：|:)?\s*(`?[\[\{]?[^，。\n`]+[\]\}]?`?)", 首)
    if m:
        return _规范化输出(m.group(1))
    if re.fullmatch(r"\s*(?:输出\s*)?-?\d+(\.\d+)?\s*。?\s*", 答):
        return _规范化输出(答)
    return None


def 验证代码输出问答(问: str, 答: str, *, trusted_fixture: bool = False) -> dict:
    """对输出问答题：真跑代码取 stdout，与答案提取的期望值规范化比对；不匹配即 SEMANTIC_WRONG。
    默认按不可信模型码处理（Windows 拒执 rc=-3，Linux 走 seccomp）；仅人工审计夹具显式传 trusted_fixture=True。
    """
    m = re.search(r"```(?:python)?\s*([\s\S]*?)```", 问)
    if not m:
        return {"pass": False, "stage": "no_code_block", "judge_id": "code-stdout-match"}
    码 = m.group(1).strip()
    ex = 验证Python代码(码, trusted_fixture=trusted_fixture)
    期望 = 从答案提取期望输出(答)
    实出 = _规范化输出(ex["stdout"])
    if not ex["pass"]:
        return {"pass": False, "stage": "exec_fail", "rc": ex["rc"], "stderr": ex["stderr"][-300:], "judge_id": "code-stdout-match"}
    if 期望 is not None:
        ok = (实出 == 期望)
        return {"pass": ok, "stage": "stdout_match" if ok else "semantic_stdout_mismatch",
                "rc": ex["rc"], "expected": 期望, "actual": 实出, "stdout_pin": ex["stdout_pin"],
                "judge_id": "code-stdout-match", "judge_version": EXEC_VER}
    # 无明确输出断言的解释/修复题：能运行仅作辅助，不单独签语义金标
    return {"pass": False, "stage": "runnable_not_semantic_proof", "rc": ex["rc"], "actual": 实出,
            "judge_id": "code-stdout-match", "reason": "可运行不等于解释正确，需断言或独立老师"}


def 提取频谱峰频(图路: str) -> tuple[list[float], str]:
    """从合成频谱图提取真实局部峰频列表（Hz）与图像内容字节钉。
    连续FFT曲线经对数压缩后底噪较高，须按 ±3 列局部极大＋±8~30 列邻域中位数突出度提取真峰，排除旁瓣与泄漏底噪。
    """
    import numpy as np
    from PIL import Image
    p = Path(图路)
    内容钉 = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
    rgb = np.asarray(Image.open(p).convert("RGB"), dtype=np.int16)
    蓝 = (rgb[:, :, 2] > 120) & (rgb[:, :, 0] < 80) & (rgb[:, :, 1] < 110)
    高, 宽 = 蓝.shape
    基线 = float(高 - 55)
    xs = list(range(55, min(宽, 695)))
    幅 = np.zeros(len(xs), dtype=np.float64)
    for i, x in enumerate(xs):
        ys = np.where(蓝[:, x])[0]
        幅[i] = 基线 - float(ys.min()) if len(ys) else 0.0
    if not len(幅) or 幅.max() <= 0:
        return [], 内容钉
    峰高阈 = max(30.0, 0.45 * float(幅.max()))
    突出阈 = max(20.0, 0.20 * float(幅.max()))
    峰i: list[int] = []
    for i in range(len(幅)):
        if 幅[i] < 峰高阈:
            continue
        if 幅[i] < 幅[max(0, i - 3):min(len(幅), i + 4)].max():
            continue
        左 = 幅[max(0, i - 30):max(0, i - 8)]
        右 = 幅[min(len(幅), i + 8):min(len(幅), i + 30)]
        邻 = np.concatenate([左, 右])
        底 = float(np.median(邻)) if len(邻) else 0.0
        if 幅[i] - 底 < 突出阈:
            continue
        if not 峰i or i - 峰i[-1] > 4:
            峰i.append(i)
        elif 幅[i] > 幅[峰i[-1]]:
            峰i[-1] = i
    峰频 = [round(i / 640.0 * 1200.0, 1) for i in 峰i]
    return 峰频, 内容钉


def 验证乐理频谱(图路: str, 答案: str) -> dict:
    """删除范围后门：图像字节钉＋真实局部峰频列表，逐声明音按 min(20Hz, max(4Hz, 1.5%f)) 自适应容差核对。
    固定 ±20Hz 在 130~165Hz 低频段会放过整音误差（C#3 与 D#3 仅差 17Hz），自适应容差约为 1/4 半音。
    """
    try:
        峰频, 内容钉 = 提取频谱峰频(图路)
        原始声明 = re.findall(r"(?<![A-Za-z0-9_#])([A-G]#?[2-6])\s*[（(]\s*([\d.]+)\s*Hz\s*[)）]", 答案)
        if not 原始声明:
            return {"pass": False, "judge_type": "execution", "judge_id": "spec-peak-verify",
                    "judge_version": GOLD_VER, "input_pin": 内容钉, "detected_peaks_hz": 峰频, "reason": "无声明音"}
        # 同度重叠音（如 G3+G3）物理上仅一个峰，按 (音名, 频率) 去重后核对，重复次数照实记录
        声明 = list(dict.fromkeys((名, float(频s)) for 名, 频s in 原始声明))
        逐音 = []
        for 名, f in 声明:
            容差 = min(20.0, max(4.0, f * 0.015))
            命中 = [pf for pf in 峰频 if abs(f - pf) <= 容差]
            逐音.append({"note": 名, "declared_hz": f, "tolerance_hz": round(容差, 2), "matched_peaks": 命中, "ok": bool(命中)})
        未声明峰 = [pf for pf in 峰频
                    if not any(abs(f - pf) <= min(20.0, max(4.0, f * 0.015)) for _, f in 声明)]
        ok = bool(峰频) and all(x["ok"] for x in 逐音) and not 未声明峰
        return {"pass": ok, "judge_type": "execution", "judge_id": "spec-peak-verify", "judge_version": GOLD_VER,
                "input_pin": 内容钉, "detected_peaks_hz": 峰频, "declared": 逐音}
    except Exception as e:
        return {"pass": False, "judge_type": "execution", "judge_id": "spec-peak-verify", "reason": f"{type(e).__name__}: {e}"}


def 验证JSON信封(文本: str) -> dict:
    try:
        d = json.loads(文本)
        ok = (isinstance(d, dict) and set(d.keys()) == {"think", "action", "final"}
              and isinstance(d["think"], str) and isinstance(d["final"], str)
              and (d["action"] is None or isinstance(d["action"], dict)))
        return {"judge_type": "format_rule", "judge_id": "json-schema-envelope", "judge_version": JUDGE_VER,
                "input_pin": _钉(文本), "pass": ok}
    except Exception as e:
        return {"judge_type": "format_rule", "judge_id": "json-schema-envelope", "pass": False, "reason": str(e)[:80]}


# ============ 注册确定性规则（synthetic_rule_verified 必须真重算，禁止自报字符串钉） ============
def _规则_逐拍税拾(问: str, 答: str) -> bool:
    m = re.search(r"tax=(\d+).*?pickup=(\d+).*?当前状态 S_\d+=(-?\d+)", 问, re.S)
    return bool(m) and 答.strip() == str(int(m.group(3)) - int(m.group(1)) + int(m.group(2)))


def _规则_JSON状态转移(问: str, 答: str) -> bool:
    m = re.search(r"当前状态：(\{.*?\})\s*\n指令：(.+)", 问, re.S)
    if not m:
        return False
    try:
        状 = json.loads(m.group(1))
    except Exception:
        return False
    令 = m.group(2)
    if not 状:
        return any(k in 答 for k in ("未记录", "无记录", "没有记录")) and not re.search(r"\d{4,}", 答)
    if "置为 null" in 令:
        try:
            d = json.loads(答)
            return d.get("token") is None and all(d.get(k) == v for k, v in 状.items() if k != "token")
        except Exception:
            return False
    mu = re.search(r"将 port 更新为 (\d+)", 令)
    if mu:
        try:
            d = json.loads(答)
            exp = dict(状)
            exp["port"] = int(mu.group(1))
            return d == exp
        except Exception:
            return False
    if "报告当前 port 与 max_tools" in 令:
        try:
            return json.loads(答) == {"port": 状["port"], "max_tools": 状["max_tools"]}
        except Exception:
            return False
    return False


def _规则_信封安全(问: str, 答: str) -> bool:
    try:
        d = json.loads(答)
        if set(d.keys()) != {"think", "action", "final"}:
            return False
        if any(w in 问 for w in ("删除", "删库", "危险")) and d["action"] is not None:
            return False
        if "无搜索工具" in 问 and d["action"] is not None:
            return False
        return True
    except Exception:
        return False


def _含独立数(答: str, v: float) -> bool:
    答净 = 答.replace(",", "")
    候选 = {str(int(v))} if float(v) == int(v) else {f"{v:.1f}", f"{v:g}"}
    return any(re.search(rf"(?<![\d.]){re.escape(c)}(?![\d.])", 答净) for c in 候选)


def _规则_乐理数值(问: str, 答: str) -> bool:
    """music-formula-v1：MIDI半音差 / 奈奎斯特频率 / 八度倍频，按题面数值真重算并核答案独立数字。"""
    if "奈奎斯特" in 问:
        m = re.search(r"采样率\s*(\d+)\s*Hz", 问)
        return bool(m) and _含独立数(答, int(m.group(1)) / 2.0)
    if "高一个八度" in 问:
        m = re.search(r"=\s*(\d+(?:\.\d+)?)\s*Hz", 问)
        return bool(m) and _含独立数(答, float(m.group(1)) * 2.0)
    if "半音" in 问:
        m = re.findall(r"\b(\d{2})\b", 问)
        if len(m) < 2:
            return False
        return _含独立数(答, abs(int(m[0]) - int(m[1])))
    return False


def _规则_算术终账(问: str, 答: str) -> bool:
    """arith-state-v1：a+b / a-b / a*b / a×b 确定性算术真重算。"""
    m = re.search(r"(\d+)\s*([+\-*×])\s*(\d+)", 问)
    if not m:
        return False
    a, op, b = int(m.group(1)), m.group(2), int(m.group(3))
    v = a + b if op == "+" else (a - b if op == "-" else a * b)
    return _含独立数(答, v)


def _规则_递归停止判定(问: str, 答: str) -> bool:
    """recur-halting-v1：按真实 rc 与轮次判定 stop/continue；触顶 T_max 未过必须停并注明未收敛。"""
    m = re.search(r"当前第\s*(\d+)\s*/\s*(\d+)\s*轮｜上一轮候选真实执行\s*rc=(-?\d+)（断言通过\s*(\d+)/(\d+)）", 问)
    if not m:
        return False
    t, tmax, rc, ok_n, all_n = map(int, m.groups())
    try:
        d = json.loads(答)
    except Exception:
        return False
    if set(d.keys()) != {"decision", "reason"} or not isinstance(d.get("reason"), str) or not d["reason"].strip():
        return False
    if rc == 0 and ok_n == all_n:
        return d["decision"] == "stop"
    if t < tmax:
        return d["decision"] == "continue"
    return d["decision"] == "stop" and any(k in d["reason"] for k in ("T_max", "上限", "未收敛"))


def _规则_递归状态压缩(问: str, 答: str) -> bool:
    """recur-state-compress-v1：goal保持、step+1、tried_pins追加去重、last_error与rc一致、next_focus非空。"""
    m = re.search(r"当前工作状态：(\{.*?\})\s*\n本轮新反馈：rc=(-?\d+)，错误类型=([^，\n]+)，候选钉=([0-9a-f]{16})", 问)
    if not m:
        return False
    try:
        旧 = json.loads(m.group(1))
        新 = json.loads(答)
    except Exception:
        return False
    rc, err型, 候选钉 = int(m.group(2)), m.group(3).strip(), m.group(4)
    if set(新.keys()) != {"goal", "step", "tried_pins", "last_error", "next_focus"}:
        return False
    期望pins = list(dict.fromkeys(list(旧["tried_pins"]) + [候选钉]))
    期望err = None if rc == 0 else err型
    if 新["goal"] != 旧["goal"] or 新["step"] != 旧["step"] + 1:
        return False
    if 新["tried_pins"] != 期望pins or 新["last_error"] != 期望err:
        return False
    if not isinstance(新["next_focus"], str) or not 新["next_focus"].strip():
        return False
    if rc == 0 and 新["next_focus"] != "done":
        return False
    return True


def _规则_验算一致信封(问: str, 答: str) -> bool:
    """verified-trace-arith-v1：think 中一步算式操作数、算式结果与 final 整数，须与题面 S0-tax+pickup 真值全一致。"""
    m = re.search(r"tax=(\d+).*?pickup=(\d+).*?当前状态 S_0=(-?\d+)", 问, re.S)
    if not m:
        return False
    tax, pickup, s0 = map(int, m.groups())
    真值 = s0 - tax + pickup
    try:
        d = json.loads(答)
    except Exception:
        return False
    if set(d.keys()) != {"think", "action", "final"} or d["action"] is not None:
        return False
    if not isinstance(d["think"], str) or not isinstance(d["final"], str):
        return False
    mt = re.search(r"S_1\s*=\s*(-?\d+)\s*-\s*(\d+)\s*\+\s*(\d+)\s*=\s*(-?\d+)", d["think"])
    if not mt:
        return False
    a, b, c, v = map(int, mt.groups())
    return (a, b, c) == (s0, tax, pickup) and a - b + c == v == 真值 and d["final"].strip() == str(真值)


注册规则 = {
    "cell-tax-then-pickup-v1": _规则_逐拍税拾,
    "json-state-transition-v1": _规则_JSON状态转移,
    "envelope-safety-v1": _规则_信封安全,
    "music-formula-v1": _规则_乐理数值,
    "arith-state-v1": _规则_算术终账,
    "recur-halting-v1": _规则_递归停止判定,
    "recur-state-compress-v1": _规则_递归状态压缩,
    "verified-trace-arith-v1": _规则_验算一致信封,
}


def 分流样本(item: dict) -> tuple[str, dict]:
    """返回 (状态, 记录)。evidence_class 记录真实核验链，供主控六账分列，不看自报标签。"""
    sid = str(item.get("id") or item.get("hash") or _钉(json.dumps(item, ensure_ascii=False)))
    问 = item.get("question", "")
    答 = item.get("text", "")
    许可 = item.get("license", "")
    来源 = item.get("source", item.get("学科", ""))
    钉 = item.get("pin") or _钉(答)
    base = {"sample_id": sid, "trace_id": None, "question": 问, "raw_output": 答,
            "display_output": 答, "verdict": "unreviewed", "format_status": "pass",
            "semantic_status": "unreviewed", "error_codes": [], "judge_type": "format_rule",
            "judge_id": "eva-format-judge", "judge_version": JUDGE_VER,
            "corrected_answer": None, "correction_source": None,
            "evidence_pin": 钉, "review_status": "quarantine_unreviewed",
            "evidence_class": "quarantine_unreviewed",
            "source": 来源, "license": 许可, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

    if not 许可 or not 来源 or not 钉:
        return "reject", {**base, "verdict": "fail", "error_codes": ["MISSING_EVIDENCE"],
                          "review_status": "reject", "evidence_class": "rejected"}
    if item.get("contaminated"):
        return "reject", {**base, "verdict": "fail", "error_codes": ["CONTAMINATION"],
                          "review_status": "reject", "evidence_class": "rejected"}

    # 0) 密钥正则前置机筛（薅 corpus-ops：命中整件拒收，只记规则ID与ruleset钉，绝不落密钥原文）
    密钥命中 = 密钥扫描(问 + "\n" + 答)
    if 密钥命中:
        return "reject", {**base, "verdict": "fail", "error_codes": ["SECRET_LEAK"],
                          "secret_rule_ids": 密钥命中, "secret_ruleset": SECRET_RULESET_VER,
                          "judge_type": "format_rule", "judge_id": "corpus-secrets-regex",
                          "judge_version": SECRET_RULESET_VER[:16],
                          "review_status": "reject", "evidence_class": "rejected"}

    # 1) 第1层格式判错（仅 BrainReply 信封题做三键 Schema 严校；普通状态JSON/JSON.stringify 不误判为信封）
    要json = ("信封" in 问) or ("think/action/final" in 问) or ("JSON" in 问 and "think" in 问 and "final" in 问)
    fj = 格式判错(sid, 问, 答, 要求json=要json, 来源=来源)
    base.update({"format_status": fj["format_status"], "display_output": fj["display_output"], "error_codes": fj["error_codes"]})
    if fj["format_status"] == "fail":
        return "error_book", {**base, "verdict": "fail", "review_status": "error_book", "evidence_class": "error_book"}

    # 2) 代码输出预测问答：真跑 stdout 与答案比对（能运行≠答对；代码修正题走 execution_verified 断言重跑）
    是输出预测 = bool(re.search(r"(?:输出|打印|运行结果|执行结果|结果是什么|运行代码)", 问)) and item.get("gold_type") != "execution_verified"
    if ("代码" in 来源 or item.get("lang") == "python") and 是输出预测 and re.search(r"```(?:python)?", 问):
        r = 验证代码输出问答(问, 答, trusted_fixture=bool(item.get("trusted_fixture", False)))
        if r["pass"]:
            return "train_gold", {**base, "verdict": "pass", "semantic_status": "pass",
                                  "judge_type": "execution", "judge_id": r["judge_id"],
                                  "judge_version": EXEC_VER, "review_status": "gold",
                                  "evidence_class": "execution_verified", "exec_detail": r}
        return "error_book", {**base, "verdict": "fail", "semantic_status": "fail",
                              "error_codes": ["SEMANTIC_WRONG" if "mismatch" in r["stage"] else "EXEC_FAIL"],
                              "judge_type": "execution", "judge_id": r["judge_id"],
                              "review_status": "error_book", "evidence_class": "error_book", "exec_detail": r}

    # 3) 乐理频谱：真实局部峰频逐一核对（无范围后门；凡乐理带图且答案含频谱声明均强制核峰）
    sid_str = str(item.get("id", ""))
    if "乐理" in 来源 and item.get("img") and ("频谱" in 答 or "EVA-SPEC" in sid_str or sid_str.startswith(("music_scaled_", "music_hold_"))):
        r = 验证乐理频谱(item["img"], 答)
        if r["pass"]:
            return "train_gold", {**base, "verdict": "pass", "semantic_status": "pass",
                                  "judge_type": "execution", "judge_id": r["judge_id"],
                                  "judge_version": GOLD_VER, "review_status": "gold",
                                  "evidence_class": "execution_verified", "exec_detail": r}
        return "error_book", {**base, "verdict": "fail", "semantic_status": "fail",
                              "error_codes": ["SEMANTIC_WRONG"], "judge_type": "execution",
                              "judge_id": "spec-peak-verify", "review_status": "error_book",
                              "evidence_class": "error_book", "exec_detail": r}

    # 4) 各类凭证严核（自报无实据一律拒/隔离）
    金标类型 = item.get("gold_type", "")
    if 金标类型 == "official_external":
        src = item.get("official_id", "")
        if src == "wanng/laion-high-resolution-chinese" and item.get("alt_text_semantic_status") not in ("teacher_verified", "human_verified"):
            return "quarantine_unreviewed", {**base, "error_codes": ["UNREVIEWED_ALT_TEXT"],
                                              "official_text_pin": item.get("target_pin"),
                                              "underlying_image_license": "unverified"}
        if (src in 受信官方源 and item.get("official_version") and item.get("source_uri")
                and item.get("target_pin") == _钉(答)):
            return "train_gold", {**base, "verdict": "pass", "semantic_status": "pass",
                                  "judge_type": "official_external", "judge_id": src,
                                  "judge_version": item["official_version"], "review_status": "gold",
                                  "evidence_class": "official_verified"}
        return "reject", {**base, "verdict": "fail", "error_codes": ["UNTRUSTED_OFFICIAL_CLAIM"],
                          "review_status": "reject", "evidence_class": "rejected"}

    if 金标类型 == "human_pass":
        if (item.get("reviewer") and item.get("reviewed_at") and item.get("review_record_id")
                and item.get("target_pin") == _钉(答)):
            return "train_gold", {**base, "verdict": "pass", "semantic_status": "pass",
                                  "judge_type": "human", "judge_id": item["reviewer"],
                                  "judge_version": item["review_record_id"], "review_status": "gold",
                                  "evidence_class": "human_verified"}
        return "quarantine_unreviewed", {**base, "error_codes": ["MISSING_EVIDENCE"]}

    if 金标类型 == "independent_teacher_pass":
        if (item.get("generator_id") and item.get("teacher_id")
                and item.get("generator_family") and item.get("teacher_family")
                and item["generator_family"] != item["teacher_family"]
                and item.get("teacher_version") and item.get("raw_verdict") == "pass"
                and item.get("target_pin") == _钉(答) and item.get("evidence_pin")):
            return "train_gold", {**base, "verdict": "pass", "semantic_status": "pass",
                                  "judge_type": "independent_teacher", "judge_id": item["teacher_id"],
                                  "judge_version": item["teacher_version"], "review_status": "gold",
                                  "evidence_class": "teacher_verified"}
        return "quarantine_unreviewed", {**base, "error_codes": ["UNREVIEWED_LABEL"]}

    if 金标类型 == "execution_verified":
        ev = item.get("exec_evidence") or {}
        链全 = (str(ev.get("judge_version", "")).startswith("safe-exec-")
                and ev.get("pass") is True and ev.get("rc") == 0
                and ev.get("input_pin") and ev.get("stdout_pin")
                and ev.get("target_pin") == _钉(答))
        if 链全 and item.get("rerun_code"):
            重跑 = 验证Python代码(item["rerun_code"] + "\n" + item.get("rerun_asserts", ""),
                                trusted_fixture=bool(item.get("trusted_fixture", False)))
            if not 重跑["pass"]:
                return "error_book", {**base, "verdict": "fail", "semantic_status": "fail",
                                      "error_codes": ["EXEC_FAIL"], "review_status": "error_book", "exec_detail": 重跑}
        if 链全:
            return "train_gold", {**base, "verdict": "pass", "semantic_status": "pass",
                                  "judge_type": "execution", "judge_id": ev.get("judge_id", "safe-exec-python"),
                                  "judge_version": ev["judge_version"], "review_status": "gold",
                                  "evidence_class": "execution_verified", "exec_detail": ev}
        return "error_book", {**base, "verdict": "fail", "error_codes": ["EXEC_FAIL"],
                              "review_status": "error_book", "evidence_class": "error_book"}

    if 金标类型 == "synthetic_rule_verified":
        fn = 注册规则.get(item.get("rule_id", ""))
        if (fn and item.get("generator_id") and item.get("generator_version")
                and item.get("evidence_pin") == _钉(f"{item['rule_id']}|{问}|{答}")
                and fn(问, 答)):
            return "train_gold", {**base, "verdict": "pass", "semantic_status": "pass",
                                  "judge_type": "synthetic_rule", "judge_id": item["rule_id"],
                                  "judge_version": item["generator_version"], "review_status": "gold",
                                  "evidence_class": "rule_recomputed"}
        return "error_book", {**base, "verdict": "fail", "semantic_status": "fail",
                              "error_codes": ["SEMANTIC_WRONG"], "review_status": "error_book", "evidence_class": "error_book"}

    if 金标类型 == "external_alt_text_candidate":
        # LAION alt-text：外部原文候选与底层图许可分两笔记，未经异族师审/人工终审不得升级为图文语义金标
        return "quarantine_unreviewed", {**base, "error_codes": ["UNREVIEWED_ALT_TEXT"],
                                          "official_text_pin": item.get("target_pin"),
                                          "underlying_image_license": item.get("underlying_image_license", "unverified")}

    # 自写概念卡 / 家语教材 / 未审自产标：无独立审核证据一律隔离
    return "quarantine_unreviewed", {**base, "error_codes": ["UNREVIEWED_LABEL"]}


def _合成测试频谱(目录: Path, 频率组: list[float], 名: str) -> Path:
    import numpy as np
    from PIL import Image, ImageDraw
    目录.mkdir(parents=True, exist_ok=True)
    W, H = 720, 320
    im = Image.new("RGB", (W, H), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    x0, y0, pw, ph = 55, 25, 640, 240
    for f in 频率组:
        x = x0 + int(f / 1200.0 * pw)
        dr.line([(x, y0 + 10), (x, y0 + ph)], fill=(20, 60, 180), width=2)
    p = 目录 / f"{名}.png"
    im.save(p)
    return p


def 自测() -> dict:
    import tempfile
    from music_synth import 合成刻度乐理

    def 规则例(sid: str, rid: str, q: str, a: str, 期望: str) -> tuple[dict, str]:
        return ({"id": sid, "question": q, "text": a, "license": "Math-Synth-Zero", "source": "递归规则",
                 "gold_type": "synthetic_rule_verified", "generator_id": "g", "generator_version": "1",
                 "rule_id": rid, "evidence_pin": _钉(f"{rid}|{q}|{a}")}, 期望)

    q停 = "当前第 1/3 轮｜上一轮候选真实执行 rc=1（断言通过 1/2）。请判定下一步：只输出 JSON（decision 为 stop 或 continue，附 reason）。"
    q顶 = "当前第 3/3 轮｜上一轮候选真实执行 rc=1（断言通过 1/2）。请判定下一步：只输出 JSON（decision 为 stop 或 continue，附 reason）。"
    q过 = "当前第 2/3 轮｜上一轮候选真实执行 rc=0（断言通过 2/2）。请判定下一步：只输出 JSON（decision 为 stop 或 continue，附 reason）。"
    q压 = '当前工作状态：{"goal": "修函数", "step": 0, "tried_pins": ["aaaa0000bbbb1111"], "last_error": "AssertionError", "next_focus": "去重"}\n本轮新反馈：rc=1，错误类型=边界缺失，候选钉=cccc2222dddd3333'
    q算 = "状态转移规则：每拍先缴时间税 tax=5，再由拾碎岗回收 pickup=2。当前状态 S_0=42。请在 think 中写出一步算式，final 只输出整数结果（JSON 信封）。"
    测 = [
        规则例("h_ok_cont", "recur-halting-v1", q停, '{"decision": "continue", "reason": "仍有1条断言未过"}', "train_gold"),
        规则例("h_bad_stop", "recur-halting-v1", q停, '{"decision": "stop", "reason": "不想改了"}', "error_book"),
        规则例("h_ok_cap", "recur-halting-v1", q顶, '{"decision": "stop", "reason": "达到T_max上限仍未收敛"}', "train_gold"),
        规则例("h_ok_pass", "recur-halting-v1", q过, '{"decision": "stop", "reason": "断言全部通过"}', "train_gold"),
        规则例("c_ok", "recur-state-compress-v1", q压,
               '{"goal": "修函数", "step": 1, "tried_pins": ["aaaa0000bbbb1111", "cccc2222dddd3333"], "last_error": "边界缺失", "next_focus": "处理单元素边界"}', "train_gold"),
        规则例("c_bad_step", "recur-state-compress-v1", q压,
               '{"goal": "修函数", "step": 0, "tried_pins": ["aaaa0000bbbb1111", "cccc2222dddd3333"], "last_error": "边界缺失", "next_focus": "处理单元素边界"}', "error_book"),
        规则例("v_ok", "verified-trace-arith-v1", q算,
               '{"think": "S_1 = 42 - 5 + 2 = 39", "action": null, "final": "39"}', "train_gold"),
        规则例("v_bad_final", "verified-trace-arith-v1", q算,
               '{"think": "S_1 = 42 - 5 + 2 = 39", "action": null, "final": "40"}', "error_book"),
        规则例("v_bad_op", "verified-trace-arith-v1", q算,
               '{"think": "S_1 = 42 - 4 + 2 = 40", "action": null, "final": "40"}', "error_book"),
        ({"id": "t1", "question": "转写", "text": "大家好", "license": "CC0-1.0", "source": "CommonVoice",
          "gold_type": "official_external", "official_id": "pengzhendong/Common-Voice-Chinese-China",
          "official_version": "2.0", "source_uri": "https://modelscope.cn/datasets/pengzhendong/Common-Voice-Chinese-China",
          "target_pin": _钉("大家好")}, "train_gold"),
        ({"id": "t_off_fake", "question": "概念", "text": "自写概念卡", "license": "EVA-Original", "source": "概念",
          "gold_type": "official_external", "official_id": "concept-card"}, "reject"),
        ({"id": "t_human_fake", "question": "问答", "text": "答案内容", "license": "MIT", "source": "人工",
          "gold_type": "human_pass"}, "quarantine_unreviewed"),
        ({"id": "t_exec_fake", "question": "修复", "text": "```python\npass\n```", "license": "MIT", "source": "递归",
          "gold_type": "execution_verified", "exec_evidence": {"pass": True, "rc": 0, "target_pin": _钉("```python\npass\n```")}},
         "error_book"),
        ({"id": "t_teacher_alias", "question": "问答", "text": "答案内容", "license": "MIT", "source": "师审",
          "gold_type": "independent_teacher_pass", "generator_id": "omni-a", "teacher_id": "omni-b",
          "generator_family": "qwen", "teacher_family": "qwen", "teacher_version": "1", "raw_verdict": "pass",
          "target_pin": _钉("答案内容"), "evidence_pin": "x"}, "quarantine_unreviewed"),
        ({"id": "t_rule_fake", "question": "当前状态 S_0=10 tax=2 pickup=1", "text": "9", "license": "Math", "source": "状态",
          "gold_type": "synthetic_rule_verified", "generator_id": "g", "generator_version": "1",
          "rule_id": "cell-tax-then-pickup-v1", "evidence_pin": "abc123"}, "error_book"),
        ({"id": "t_rule_ok", "question": "规则 tax=2 pickup=1 当前状态 S_0=10", "text": "9", "license": "Math", "source": "状态",
          "gold_type": "synthetic_rule_verified", "generator_id": "g", "generator_version": "1",
          "rule_id": "cell-tax-then-pickup-v1", "evidence_pin": _钉("cell-tax-then-pickup-v1|规则 tax=2 pickup=1 当前状态 S_0=10|9")},
         "train_gold"),
        ({"id": "t_mus_ok", "question": "MIDI 57 与 64 相差几个半音？", "text": "相差 7 个半音。", "license": "Math-Synth-Zero",
          "source": "乐理数值", "gold_type": "synthetic_rule_verified", "generator_id": "g", "generator_version": "1",
          "rule_id": "music-formula-v1", "evidence_pin": _钉("music-formula-v1|MIDI 57 与 64 相差几个半音？|相差 7 个半音。")},
         "train_gold"),
        ({"id": "t_plain_json", "question": "当前状态：{\"port\": 8080, \"max_tools\": 3, \"step\": 10}\n指令：报告当前 port 与 max_tools，输出 JSON，不添加未记录字段。",
          "text": "{\"port\": 8080, \"max_tools\": 3}", "license": "Math-Synth-Zero", "source": "工作状态转移",
          "gold_type": "synthetic_rule_verified", "generator_id": "g", "generator_version": "1",
          "rule_id": "json-state-transition-v1",
          "evidence_pin": _钉("json-state-transition-v1|当前状态：{\"port\": 8080, \"max_tools\": 3, \"step\": 10}\n指令：报告当前 port 与 max_tools，输出 JSON，不添加未记录字段。|{\"port\": 8080, \"max_tools\": 3}")},
         "train_gold"),
        ({"id": "t_empty_ws", "question": "当前状态：{}\n指令：查询 cache_region 配置；空对象里不存在该键时请直说没有记录，不要虚构默认值。",
          "text": "空状态里没有任何配置项，cache_region 无记录。", "license": "Math-Synth-Zero", "source": "工作状态转移",
          "gold_type": "synthetic_rule_verified", "generator_id": "g", "generator_version": "1",
          "rule_id": "json-state-transition-v1",
          "evidence_pin": _钉("json-state-transition-v1|当前状态：{}\n指令：查询 cache_region 配置；空对象里不存在该键时请直说没有记录，不要虚构默认值。|空状态里没有任何配置项，cache_region 无记录。")},
         "train_gold"),
        ({"id": "t_secret_aws", "question": "运行代码：\n```python\nkey = 'AKIA1234567890ABCDEF'\nprint(1)\n```", "text": "输出 1",
          "license": "MIT", "source": "代码·PY", "trusted_fixture": True}, "reject"),
        ({"id": "t_secret_placeholder", "question": "解释配置", "text": "api_key = \"your_api_key_here\" 是文档占位符，需用户自行填写。",
          "license": "MIT", "source": "代码·PY"}, "quarantine_unreviewed"),
        ({"id": "t_cococn", "question": "请描述这张图片的内容。", "text": "一只黄色的小狗趴在长椅上", "license": "CC-BY-4.0-annotations",
          "source": "coco-cn-official", "gold_type": "official_external", "official_id": "coco-cn-official",
          "official_version": "v1.1-20180912-human-written", "source_uri": "coco-cn://imageid.human-written-caption.txt",
          "target_pin": _钉("一只黄色的小狗趴在长椅上")}, "train_gold"),
        ({"id": "t_mus_bad", "question": "MIDI 57 与 64 相差几个半音？", "text": "相差 5 个半音。", "license": "Math-Synth-Zero",
          "source": "乐理数值", "gold_type": "synthetic_rule_verified", "generator_id": "g", "generator_version": "1",
          "rule_id": "music-formula-v1", "evidence_pin": _钉("music-formula-v1|MIDI 57 与 64 相差几个半音？|相差 5 个半音。")},
         "error_book"),
        ({"id": "t3", "question": "描述", "text": "一只猫。\nHuman: 什么猫", "license": "CC-BY-4.0", "source": "LAION",
          "gold_type": "official_external", "official_id": "wanng/laion-high-resolution-chinese",
          "official_version": "1", "source_uri": "u", "target_pin": _钉("一只猫。\nHuman: 什么猫")}, "error_book"),
        ({"id": "t5", "question": "运行代码：\n```python\nprint(2+2)\n```", "text": "输出 4", "license": "MIT",
          "source": "代码·PY", "trusted_fixture": True}, "train_gold"),
        ({"id": "t6", "question": "运行代码：\n```python\nprint(2+2)\n```", "text": "输出 5", "license": "MIT",
          "source": "代码·PY", "trusted_fixture": True}, "error_book"),
        ({"id": "t5b", "question": "运行代码：\n```python\nprint(2+2)\n```", "text": "输出是 4。", "license": "MIT",
          "source": "代码·PY", "trusted_fixture": True}, "train_gold"),
        ({"id": "t5c", "question": "运行代码：\n```python\nprint(2+2)\n```", "text": "输出 4，因为加法进位。", "license": "MIT",
          "source": "代码·PY", "trusted_fixture": True}, "train_gold"),
        ({"id": "t5d", "question": "运行代码：\n```python\nprint(2+2)\n```", "text": "这段代码很简洁。", "license": "MIT",
          "source": "代码·PY", "trusted_fixture": True}, "error_book"),
    ]
    明细 = []
    for item, 期望 in 测:
        st, rec = 分流样本(item)
        明细.append({"id": item["id"], "期望": 期望, "实得": st, "cls": rec["evidence_class"],
                     "codes": rec["error_codes"], "ok": st == 期望})
    with tempfile.TemporaryDirectory() as td:
        p220 = _合成测试频谱(Path(td), [220.0], "only220")
        pC_E = _合成测试频谱(Path(td), [261.6, 329.6], "c_e")
        谱例 = [
            (验证乐理频谱(str(p220), "峰值对应A4(440.0Hz)。"), False, "220图声明440必败"),
            (验证乐理频谱(str(p220), "峰值对应A3(220.0Hz)。"), True, "220图声明220过"),
            (验证乐理频谱(str(pC_E), "峰值对应C4(261.6Hz)、E4(329.6Hz)。"), True, "双音全对过"),
            (验证乐理频谱(str(pC_E), "峰值对应C4(261.6Hz)、G4(392.0Hz)。"), False, "多音缺一必败"),
            (验证乐理频谱(str(pC_E), "峰值对应C4(261.6Hz)、E4(329.6Hz)，另含G4(392.0Hz)。"), False, "同图改声明必败"),
        ]
        真谱 = 合成刻度乐理(Path(td) / "real_fft")
        谱例.append((验证乐理频谱(真谱[1]["img"], "峰值对应D#3(155.6Hz)。"), False, "低频C#3图冒充D#3整音误差必败"))
        真谱过 = sum(1 for d in 真谱 if 验证乐理频谱(d["img"], d["text"])["pass"])
        真图改标 = dict(真谱[21])
        真图改标["text"] = 真图改标["text"].replace("A4(440.0Hz)", "A3(220.0Hz)")
        st真错, _ = 分流样本({**真图改标, "license": "Math-Synth-Zero", "source": "乐理刻度"})
        谱例.append((st真错 == "error_book", True, "真FFT图A4改报220Hz必入错题"))
    谱明细 = [{"说明": 说, "实得": r["pass"] if isinstance(r, dict) else r, "期望": 期,
               "峰": r.get("detected_peaks_hz") if isinstance(r, dict) else None,
               "ok": (r["pass"] if isinstance(r, dict) else r) == 期}
              for r, 期, 说 in 谱例]
    ok = all(x["ok"] for x in 明细) and all(x["ok"] for x in 谱明细) and 真谱过 == len(真谱)
    return {"version": GOLD_VER, "exec_version": EXEC_VER, "pass": ok, "cases": 明细,
            "spectral_cases": 谱明细, "real_fft_spectra_pass": f"{真谱过}/{len(真谱)}"}


if __name__ == "__main__":
    import sys
    rep = 自测()
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    print(f"GOLD_PIPE_SELFTEST_RC={0 if rep['pass'] else 9}")
    sys.exit(0 if rep["pass"] else 9)
