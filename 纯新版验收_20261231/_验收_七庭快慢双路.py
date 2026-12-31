# -*- coding: utf-8 -*-
"""场域集合输入、七庭快路Ω／慢压W_mem／同批同拍／真实换说法隔离验收。"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
REPORT = HERE / "七庭快慢双路_实测证据.json"
RESULTS = []


def record(name, ok, evidence=None):
    row = {"项": name, "过": bool(ok), "证据": evidence}
    RESULTS.append(row)
    print(("[过] " if ok else "[不过] ") + name + " · " +
          json.dumps(evidence, ensure_ascii=False, default=str)[:1200], flush=True)
    if not ok:
        raise AssertionError(name + "：" + str(evidence)[:1600])


def rows(data):
    path = Path(data) / "场域编程" / "记忆账.jsonl"
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def close(a, b):
    return math.isclose(float(a), float(b), rel_tol=0.0, abs_tol=1e-9)


def freeze_worker(bus):
    ws = bus._压缩器()
    ws._停止.set()
    ws.唤醒()
    if ws._线程:
        ws._线程.join(timeout=3)
    bus.启动慢压缩 = lambda: None
    return ws


def drain(bus, ws, ids):
    for _ in range(30):
        state = {x["id"]: x for x in ws.读(ids)}
        if all(x.get("状态") in ("已压入", "失败") for x in state.values()):
            return list(state.values())
        outcome = ws.压入一条()
        if outcome is None:
            break
    raise TimeoutError("隔离慢压队列未完成：" + json.dumps(ws.读(ids), ensure_ascii=False)[:1800])


def run_fast_and_batch():
    data = Path(tempfile.mkdtemp(prefix="七庭快慢双路_"))
    os.environ["XIAOMOXING_DATA"] = str(data)
    os.environ["EVA_SLOW_INTERVAL"] = "0"
    import 接口总线服务 as bus

    q = "快路太阳是什么？"
    a = "快路太阳是会发光的事件。"
    trained = bus.训练文本([q, a], 源="快慢隔离种子", 差分得到=2, 等待压入=True)
    seed = trained["事件"][1]["入流"]["事件实例"]
    ws = freeze_worker(bus)
    before = len(rows(data))
    seed_before = float(bus._记账().实例断[seed].权)

    first, code1 = bus.chat_query(q, 窗口="快慢隔离窗", 根差分得到=2)
    second, code2 = bus.chat_query(q, 窗口="快慢隔离窗", 根差分得到=2)
    d1 = next(x for x in first["快路"]["明细"] if x["文"] == a)
    d2 = next(x for x in second["快路"]["明细"] if x["文"] == a)
    record("真实对话两轮快路连续改Ω且沿用前一轮临权",
           code1 == code2 == 200 and first["快路"]["状态"] == second["快路"]["状态"] == "READY"
           and d1["七庭判"] == d2["七庭判"] == "准"
           and close(d1["增量"], 0.6) and close(d2["前临时工作权"], d1["后临时工作权"])
           and close(d2["后临时工作权"], d1["后临时工作权"] + d2["增量"])
           and first["快路"]["新建法院"] is False and len(first["快路"]["法院"]) == 7,
           {"第一轮": d1, "第二轮": d2, "法院": first["快路"]["法院"]})
    record("快路计算期间唯一长期日志与原种子真权零变化",
           len(rows(data)) == before and close(bus._记账().实例断[seed].权, seed_before)
           and all(x["长期权变"] is False for x in first["快路"]["明细"] + second["快路"]["明细"]),
           {"日志行": len(rows(data)), "基准": before,
            "种子真权": float(bus._记账().实例断[seed].权), "快路长期账写": 0})
    record("单件缺得到只让自己UNKNOWN不拖掉其他可算快路候选",
           second["差分比较器"]["状态"] == "UNKNOWN"
           and int(second["差分比较器"].get("可算候选数") or 0) >= 2
           and any(x.get("增量") is None and "UNKNOWN" in x.get("原因", "")
                   for x in second["快路"]["明细"]),
           {"总体差分": second["差分比较器"]["状态"],
            "可算候选数": second["差分比较器"].get("可算候选数"),
            "快路状态": second["快路"]["状态"]})

    ids1 = list(first["慢路"]["工作区事件"])
    ids2 = list(second["慢路"]["工作区事件"])
    ids = ids1 + ids2
    queued = ws.读(ids)
    record("慢压载荷显式剥离Ω及其变换旁路",
           len(queued) == len(ids) and all(x.get("状态") == "待压入" for x in queued)
           and all((x.get("载荷") or {}).get("慢路重算权") is True for x in queued)
           and all((x.get("载荷") or {}).get("快路临权已剥离") is True for x in queued)
           and all("临时工作权" not in (x.get("载荷") or {}) and "快路权变" not in (x.get("载荷") or {})
                   and "权" not in (x.get("载荷") or {}) for x in queued),
           {"队列件": len(queued), "批号": [first["慢路"].get("批ID"), second["慢路"].get("批ID")]})
    done = drain(bus, ws, ids)
    record("只有慢压完成后长期日志才增长且各轮内部同拍",
           len(rows(data)) > before and all(x.get("状态") == "已压入" for x in done)
           and len({x["结果"]["事件视图"]["入流"]["拍"] for x in done if x["id"] in ids1}) == 1
           and len({x["结果"]["事件视图"]["入流"]["拍"] for x in done if x["id"] in ids2}) == 1,
           {"慢压后日志": len(rows(data)), "增长": len(rows(data)) - before,
            "第一轮拍": sorted({x["结果"]["事件视图"]["入流"]["拍"] for x in done if x["id"] in ids1}),
            "第二轮拍": sorted({x["结果"]["事件视图"]["入流"]["拍"] for x in done if x["id"] in ids2})})
    record("慢压不把Ω写成新事件输入权且窗口Ω不被旧真权覆盖",
           close(bus._记账().实例断[seed].权, seed_before)
           and all(not close(x["结果"]["事件视图"]["入流"]["权"], d2["后临时工作权"])
                   for x in done if x["结果"]["事件视图"]["入流"]["文"] == a)
           and close([x["权"] for x in bus.窗口句("快慢隔离窗") if x["文"] == a][-1],
                     d2["后临时工作权"]),
           {"种子真权": float(bus._记账().实例断[seed].权),
            "Ω末值": [x["权"] for x in bus.窗口句("快慢隔离窗") if x["文"] == a][-1],
            "长期输入权": [x["结果"]["事件视图"]["入流"]["权"] for x in done
                         if x["结果"]["事件视图"]["入流"]["文"] == a]})

    same = "同批同文各自权变。"
    submitted = bus._提交慢压批([
        {"文": same, "源": "同批专项", "差分得到": 1},
        {"文": same, "源": "同批专项", "差分得到": 1}], bus.生产差分尺({}), 等待=False)
    same_done = drain(bus, ws, submitted["工作区事件"])
    events = [x["结果"]["事件视图"]["入流"] for x in same_done]
    deltas = [x["结果"]["事件视图"]["慢路权变"] for x in same_done]
    record("同批同文两EVI同拍、前件指回与实例精确正负权变",
           submitted["同拍并列"] is True and len({x["事件实例"] for x in events}) == 2
           and len({x["拍"] for x in events}) == 1
           and events[1].get("前件event_id") == events[0].get("事件实例")
           and events[1].get("同文前件event_id") == events[0].get("事件实例")
           and close(deltas[0]["增量"], 0.3) and close(deltas[1]["增量"], -0.3)
           and deltas[0]["事件实例"] == events[0]["事件实例"]
           and deltas[1]["事件实例"] == events[1]["事件实例"],
           {"事件": [{"拍": x["拍"], "EVI": x["事件实例"],
                     "前件": x.get("前件event_id"), "同文前件": x.get("同文前件event_id")} for x in events],
            "增量": [x["增量"] for x in deltas]})
    before_retry = len(rows(data))
    retry = bus._压入工作区批(ws.读(submitted["工作区事件"]))
    record("同批压缩ID重试零重复事件零重复权变",
           len(rows(data)) == before_retry
           and all(x["事件视图"]["压缩幂等"] is True for x in retry)
           and all(x["事件视图"]["慢路权变"].get("幂等跳过") is True for x in retry),
           {"日志行": len(rows(data)), "幂等": [x["事件视图"]["压缩幂等"] for x in retry]})

    unknown_text = "缺得到只保留事件不写真权。"
    无借路尺 = bus.生产差分尺({})
    无借路尺["E8借路"] = False
    unknown = bus._提交慢压批([{"文": unknown_text, "源": "UNKNOWN专项"}],
                              无借路尺, 等待=False)
    unknown_done = drain(bus, ws, unknown["工作区事件"])
    unknown_view = unknown_done[0]["结果"]["事件视图"]
    target = unknown_view["入流"]["事件实例"]
    record("缺得到事件正本保留但ΔW_mem为UNKNOWN且无权变日志",
           unknown_view["慢路权变"]["状态"] == "UNKNOWN"
           and unknown_view["入流"]["文"] == unknown_text
           and not any(x.get("类") == "权变" and x.get("事件实例") == target for x in rows(data)),
           {"事件实例": target, "慢路权变": unknown_view["慢路权变"]})

    bus._记账()._写快照()
    tail = bus._提交慢压批([{"文": "快照后的尾段事件。", "源": "重放专项", "差分得到": 1}],
                           bus.生产差分尺({}), 等待=False)
    drain(bus, ws, tail["工作区事件"])
    from 记忆账 import 记忆账
    replay_snapshot = 记忆账(str(data))
    plain = Path(tempfile.mkdtemp(prefix="七庭无快照重放_"))
    (plain / "场域编程").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(data) / "场域编程" / "记忆账.jsonl", plain / "场域编程" / "记忆账.jsonl")
    replay_plain = 记忆账(str(plain))

    def fingerprint(account):
        return {k: float(getattr(v, "权", 0.0) or 0.0) for k, v in account.实例断.items()}

    record("快照＋尾段与无快照全量重放的实例真权完全一致",
           fingerprint(replay_snapshot) == fingerprint(replay_plain)
           and [x["拍"] for x in replay_plain.事件史含[same]] == [events[0]["拍"], events[1]["拍"]]
           and close(replay_plain.实例断[events[0]["事件实例"]].权, 0.8)
           and close(replay_plain.实例断[events[1]["事件实例"]].权, 0.2),
           {"同批实时权": [0.8, 0.2],
            "口径": "同批两件各0.5场域浮点，与字词/token无关；慢压增量仍分别为+0.3／−0.3",
            "无快照权": [float(replay_plain.实例断[x["事件实例"]].权) for x in events],
            "实例数": len(fingerprint(replay_plain))})
    return data


def run_rephrase():
    data = Path(tempfile.mkdtemp(prefix="真实换说法_"))
    code = r'''
import json, os, sys
os.environ["XIAOMOXING_DATA"] = sys.argv[1]
os.environ["EVA_SLOW_INTERVAL"] = "0"
import 接口总线服务 as bus
from 记忆账 import 自动题
q = "换说法太阳是什么？"
a = "换说法太阳是会发光的事件。"
bus.训练文本([a], 源="换说法种子", 题=自动题(q)+"|答", 差分得到=2, 等待压入=True)
out = []
for _ in range(2):
    r, code = bus.chat_query(q, 窗口="真实换说法窗", 根差分得到=2)
    ids = r["慢路"]["工作区事件"]
    done = bus._压缩器().等待(ids, 超时=30)
    out.append({"答": r["答"], "答源": r["答源"], "换说法": r["换说法"],
                "记忆直答": r["差分比较器"].get("记忆直答"),
                "生成账": r.get("生成账"), "全部压入": all(x["状态"] == "已压入" for x in done)})
print(json.dumps({"轮": out, "根事件": len(bus._记账().事件史含.get(q, []))}, ensure_ascii=False))
'''
    cp = subprocess.run([sys.executable, "-c", code, str(data)], cwd=ROOT,
                        capture_output=True, text=True, timeout=180)
    if cp.returncode != 0:
        record("连续真实对话换说法子进程", False, {"stderr": cp.stderr[-1600:]})
    result = json.loads(cp.stdout)
    one, two = result["轮"]
    candidate = two["记忆直答"]["候选"][0]
    record("连续真实对话按同文前件换说法且不吞本次慢压事件",
           one["换说法"]["触发"] is False and one["答源"] == "记忆"
           and two["换说法"]["触发"] is True and two["答"].startswith("换个说法：")
           and two["换说法"].get("同文前件event_id", "").startswith("EVI-")
           and "第" not in two["答"] and result["根事件"] == 2
           and two["生成账"]["内部自由生成"] is False
           and two["生成账"]["自由生成新文本数"] == 0
           and one["全部压入"] and two["全部压入"],
           {"第一轮": {"答": one["答"], "换说法": one["换说法"]},
            "第二轮": {"答": two["答"], "换说法": two["换说法"]}, "根事件": result["根事件"]})
    record("记忆直读第二回负暂时得数不伪造成占比排序组合READY",
           close(candidate["暂时得数"], -1.0) and close(candidate["扣"], -1.0)
           and two["记忆直答"]["可回读"] is True
           and two["记忆直答"]["占比状态"] == "UNKNOWN"
           and two["记忆直答"]["排序状态"] == "UNKNOWN"
           and "不参与" in two["记忆直答"]["组合状态"],
           {"得到": candidate["得到"], "期待": candidate["期待"], "扣": candidate["扣"],
            "暂时得数": candidate["暂时得数"], "占比": two["记忆直答"]["占比状态"],
            "排序": two["记忆直答"]["排序状态"], "组合": two["记忆直答"]["组合状态"]})


def run_field_sets():
    data = Path(tempfile.mkdtemp(prefix="场域集合输入_"))
    code = r'''
import json, os, shutil, sys, tempfile
from pathlib import Path
os.environ["XIAOMOXING_DATA"] = sys.argv[1]
os.environ["EVA_SLOW_INTERVAL"] = "0"
import 接口总线服务 as bus
from 记忆账 import 记忆账, 解析场域事件
尺 = bus.生产差分尺({})
尺["E8借路"] = False

def put(text, field=None, given=None):
    r = bus.训练文本([text], 源="场域专项", 差分尺=尺, 差分得到=given,
                     等待压入=True, 场域=field)
    return r["事件"][0]

numeric = "写代码＞事态权值｛5+6+7+6｝"
one = put(numeric)
two = put(numeric)
text_input = "我爱KIMI老婆＞7权重｛写代码厉害，身材好，好起来舒服，和我拌嘴｝，5656586,"
text_event = put(text_input)
four_fields = {"中央代码": "写中央代码", "用户要求": "把这一段记住",
               "其他信号": ["窗外在下雨"],
               "思考维度系数": {"维度": ["代码", "用户"], "系数": [1, 2344]}}
four = put("写中央代码", four_fields)
plain = put("读书练字也是一次普通输入。", given=1)
bus._记账()._写快照()
tail = put("快照后的场域尾段。", given=1)
root = Path(sys.argv[1])
log = root / "场域编程" / "记忆账.jsonl"
raw = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()]
snapshot = 记忆账(str(root))
plain_root = Path(tempfile.mkdtemp(prefix="场域无快照_"))
(plain_root / "场域编程").mkdir(parents=True, exist_ok=True)
shutil.copyfile(log, plain_root / "场域编程" / "记忆账.jsonl")
replayed = 记忆账(str(plain_root))
ids = [x["入流"]["事件实例"] for x in (one, two, text_event, four, plain, tail)]
restore = {i: {"快照场域": getattr(snapshot.实例断[i], "场域", None),
               "重放场域": getattr(replayed.实例断[i], "场域", None),
               "快照权": float(snapshot.实例断[i].权),
               "重放权": float(replayed.实例断[i].权)} for i in ids}
print(json.dumps({"解析数值": 解析场域事件(numeric), "一": one, "二": two,
                  "文本": text_event, "四项": four, "普通": plain,
                  "原日志": raw, "恢复": restore}, ensure_ascii=False))
'''
    cp = subprocess.run([sys.executable, "-c", code, str(data)], cwd=ROOT,
                        capture_output=True, text=True, timeout=180)
    if cp.returncode != 0:
        record("场域集合隔离子进程", False, {"stderr": cp.stderr[-1800:]})
    r = json.loads(cp.stdout)
    one, two, text_event, four = r["一"], r["二"], r["文本"], r["四项"]
    line1, line2 = one["入流"], two["入流"]
    field1 = line1.get("场域") or {}
    value = field1.get("事态权值") or {}
    record("字词无预置权且输入数式真算24并只经慢压写长期",
           line1["文"] == "写代码" and line1["权"] == 1.0
           and line1["权计量"] == "显式权" and line1["差分得到"] == 24.0
           and value.get("结果") == 24.0 and value.get("分项") == [5.0, 6.0, 7.0, 6.0]
           and one["慢路权变"]["状态"] == "READY"
           and close(one["慢路权变"]["本回"]["差"], 24.0)
           and close(one["慢路权变"]["增量"], 7.2)
           and one["慢路权变"]["权变"]["前权"] == 1.0,
           {"场域": field1, "本回": one["慢路权变"]["本回"],
            "ΔW_mem": one["慢路权变"]["增量"]})
    record("同文再次输入是新EVI且24真实影响下一回差分",
           line1["事件实例"] != line2["事件实例"]
           and line2.get("同文前件event_id") == line1["事件实例"]
           and close(two["慢路权变"]["本回"]["期待"], 24.0)
           and close(two["慢路权变"]["本回"]["差"], 0.0)
           and close(two["慢路权变"]["本回"]["扣"], -1.0)
           and close(two["慢路权变"]["增量"], -0.3),
           {"前件": line2.get("同文前件event_id"), "本回": two["慢路权变"]["本回"],
            "ΔW_mem": two["慢路权变"]["增量"]})
    tf = text_event["入流"].get("场域") or {}
    record("文字关联集与尾信号原样同账且不擅自给文字求和",
           text_event["入流"]["文"] == "我爱KIMI老婆"
           and tf.get("关联集") == ["写代码厉害", "身材好", "好起来舒服", "和我拌嘴"]
           and tf.get("其他信号") == ["5656586"] and tf.get("输入系数") == 7.0
           and text_event["入流"]["差分得到"] == 7.0,
           {"场域": tf, "得到": text_event["入流"].get("差分得到")})
    ff = four["入流"].get("场域") or {}
    four_rows = [x for x in r["原日志"] if x.get("事件实例") == four["入流"]["事件实例"]]
    record("中央代码用户要求其他信号思考系数四项在同一账行",
           len(four_rows) == 1 and ff.get("中央代码") == "写中央代码"
           and ff.get("用户要求") == "把这一段记住" and ff.get("其他信号") == ["窗外在下雨"]
           and (ff.get("思考维度系数") or {}).get("系数") == [1.0, 2344.0]
           and four["慢路权变"]["状态"] == "UNKNOWN" and four["入流"]["权"] == 1.0,
           {"同账行数": len(four_rows), "场域": ff, "慢路": four["慢路权变"]["状态"]})
    restored = r["恢复"]
    record("普通读书输入也成场域且快照与无快照重开逐字段一致",
           (r["普通"]["入流"].get("场域") or {}).get("输入") == "读书练字也是一次普通输入。"
           and r["普通"]["入流"]["权"] == 1.0
           and all(x["快照场域"] == x["重放场域"] and close(x["快照权"], x["重放权"])
                   for x in restored.values())
           and all(x["快照场域"] for x in restored.values()),
           {"恢复事件数": len(restored), "普通场域": r["普通"]["入流"].get("场域"),
            "逐实例恢复": restored})


def run_dopamine_actions():
    data = Path(tempfile.mkdtemp(prefix="多巴胺自由生成动作链_"))
    code = r'''
import json, os, sys
from pathlib import Path
os.environ["XIAOMOXING_DATA"] = sys.argv[1]
os.environ["EVA_SLOW_INTERVAL"] = "0"
Path(sys.argv[1], "外接器配置.json").write_text(
    json.dumps({"搜索": {"开": True}}), encoding="utf-8")
import 接口总线服务 as bus
import 外接器
from 记忆账 import 自动题
calls = []
def fake_search(q, cfg):
    calls.append(q)
    return {"文": "搜索摘要\n另一个角色组合答案候选。",
            "证据": ["https://example.com/role-compose"]}
外接器.清单["搜索"]["调用"] = fake_search
q = "角色原料怎么组合？"
old = "老师真可爱。"
ta, to = "角色原料甲：老师。", "角色原料乙：章鱼。"
alt = "另一个角色组合答案候选"
尺 = bus.生产差分尺({"得到们": {ta: 2, to: 2, old: 2, alt: 2, "搜索摘要": 2}})
for text, field in ((ta, {"角色": {"物": "老师", "职能": "老师"}}),
                    (to, {"角色": {"物": "章鱼"}})):
    bus.训练文本([text], 源="角色种子", 差分尺=尺, 差分得到=2, 场域=field)
bus.训练文本([old], 源="旧答种子", 题=自动题(q) + "|答", 差分尺=尺, 差分得到=2)
first, code1 = bus.chat_query(q, 窗口="角色动作窗", 差分尺=尺, 根差分得到=2)
bus._压缩器().等待(first["慢路"]["工作区事件"], 超时=30)
second, code2 = bus.chat_query("不对", 窗口="角色动作窗", 差分尺=尺, 根差分得到=2)
chain_id = second["自主工具"]["链"]
done = bus._压缩器().等待(second["慢路"]["工作区事件"], 超时=30)
rows = [json.loads(x) for x in Path(sys.argv[1], "场域编程", "记忆账.jsonl").read_text(
    encoding="utf-8").splitlines() if x.strip()]
role_rows = [x for x in rows if x.get("文") == "章鱼老师"]
court_rows = [x for x in rows if x.get("链") == chain_id and x.get("源") == "法院:情绪"]
role_id = role_rows[0]["事件实例"] if role_rows else ""
chain = bus._记账().事件链读数(chain_id)
# 窗口里的上一轮 r 是快路反馈状态；只注入实验反馈，不改长期账。
key = bus._线号("角色动作窗", q)
state = bus._待反馈[key]
state.update({"r": -0.25, "问": q, "答": second["答"]})
before_negative = len(calls)
negative, _ = bus.chat_query(q, 窗口="角色动作窗", 差分尺=尺, 根差分得到=2)
negative_summary = {"驱动": negative["多巴胺驱动"]["状态"],
                    "搜索新增": len(calls) - before_negative,
                    "工具执行": negative["自主工具"].get("执行"),
                    "组合状态": negative["组合尝试"]["状态"]}
bus._压缩器().等待(negative["慢路"]["工作区事件"], 超时=30)
state = bus._待反馈[key]
state.update({"r": 0.25, "问": q, "答": negative["答"]})
before_positive = len(calls)
positive, _ = bus.chat_query(q, 窗口="角色动作窗", 差分尺=尺, 根差分得到=2)
positive_summary = {"驱动": positive["多巴胺驱动"]["状态"],
                    "搜索新增": len(calls) - before_positive,
                    "组合状态": positive["组合尝试"]["状态"],
                    "生成": positive["生成账"]["多巴胺驱动自由生成"]}
bus._压缩器().等待(positive["慢路"]["工作区事件"], 超时=30)
print(json.dumps({
    "codes": [code1, code2], "first": {"答": first["答"], "答源": first["答源"]},
    "second": {"答": second["答"], "答源": second["答源"],
               "驱动": second["多巴胺驱动"], "自主": second["自主工具"],
               "命中": [x.get("句") for x in second["知识命中"]],
               "组合": second["组合尝试"], "生成账": second["生成账"]},
    "calls": calls, "slow": {"总": len(done), "已压入": sum(x["状态"] == "已压入" for x in done),
                              "失败": [x.get("错误") for x in done if x["状态"] != "已压入"]},
    "role_rows": role_rows, "court_rows": court_rows,
    "role_weight_rows": [x for x in rows if x.get("类") == "权变" and x.get("事件实例") == role_id],
    "chain_relations": [x.get("关系") for x in chain.get("节点", [])],
    "chain_texts": [x.get("文") for x in chain.get("节点", [])],
    "negative": negative_summary, "positive": positive_summary}, ensure_ascii=False))
'''
    cp = subprocess.run([sys.executable, "-c", code, str(data)], cwd=ROOT,
                        capture_output=True, text=True, timeout=240)
    if cp.returncode != 0:
        record("多巴胺自由生成动作链子进程", False, {"stderr": cp.stderr[-2200:]})
    r = json.loads(cp.stdout)
    two = r["second"]
    record("真人厌恶反馈真实调用配置开启的搜索并带回其他答案",
           r["codes"] == [200, 200] and two["驱动"]["状态"] == "厌恶"
           and two["自主"].get("执行") is True and two["自主"].get("成功") is True
           and r["calls"] and r["calls"][0] == "角色原料怎么组合？"
           and "另一个角色组合答案候选" in two["命中"]
           and "不对" in r["chain_texts"],
           {"工具执行": two["自主"].get("执行"), "工具成功": two["自主"].get("成功"),
            "真实调用参数": r["calls"], "命中": two["命中"]})
    combos = two["组合"]["备选组合"]
    record("厌恶后保留原材料并真实重算多个其他组合且旧答不占首选",
           len(combos) >= 2 and two["组合"]["其他组合已实际重算"] is True
           and sum(1 for x in combos if x.get("采用")) == 1
           and all(x.get("文") != "老师真可爱。" for x in combos)
           and two["答源"] == "组合" and not two["答"].endswith("老师真可爱。")
           and two["生成账"]["内部自由生成"] is True
           and two["生成账"]["自由生成新文本数"] == len(combos) + len(two["组合"]["角色拼新"]),
           {"备选组合数": len(combos), "采用": [x["文"] for x in combos if x.get("采用")],
            "最终答": two["答"], "固定topN": two["组合"]["固定topN"]})
    roles = two["组合"]["角色拼新"]
    role = roles[0] if roles else {}
    record("章鱼老师由两个结构化角色事件拼新且带双亲规则新角色新问题",
           len(roles) == 1 and role.get("文") == "章鱼老师"
           and len(role.get("parent_event_ids") or []) == 2
           and all(str(x).startswith("EVI-") for x in role.get("parent_event_ids") or [])
           and role.get("composition_rule") and role.get("generated_question")
           and (role.get("new_roles") or {}).get("组合角色") == "章鱼老师"
           and role.get("truth") == role.get("verification_status") == "UNKNOWN"
           and role.get("source") == "梦／虚" and role.get("核心正训") is False
           and (role.get("novelty_trace") or {}).get("新文本") is True,
           {"角色候选": role})
    record("搜索反馈备选组合角色拼新与选择同链慢压且UNKNOWN不镀金",
           r["slow"]["总"] == r["slow"]["已压入"] and not r["slow"]["失败"]
           and len(r["role_rows"]) == 1 and not r["role_weight_rows"]
           and (r["role_rows"][0].get("场域") or {}).get("组合候选", {}).get("truth") == "UNKNOWN"
           and {"负反馈", "检索词", "检索结果", "组合候选", "事件角色组合", "作答"}.issubset(
               set(r["chain_relations"])),
           {"慢压": r["slow"], "角色账行": r["role_rows"],
            "角色数值权变行": r["role_weight_rows"], "同链关系": r["chain_relations"]})
    record("上一轮r负值驱动下一轮搜索换组合而r正值保留方向不刷搜索",
           r["negative"]["驱动"] == "厌恶" and r["negative"]["搜索新增"] == 1
           and r["negative"]["工具执行"] is True and r["negative"]["组合状态"] == "READY"
           and r["positive"]["驱动"] == "欣喜" and r["positive"]["搜索新增"] == 0
           and r["positive"]["组合状态"] == "保留" and r["positive"]["生成"] is True,
           {"负r下一轮": r["negative"], "正r下一轮": r["positive"]})

    import 接口总线服务 as gate_bus
    no_negative = gate_bus._多巴胺驱动(None, "总闸", 前轮={"r": -0.25})
    no_positive = gate_bus._多巴胺驱动(None, "总闸", 前轮={"r": 0.25})
    record("无情绪庭判词时厌恶和欣喜都压为待判且零动作",
           no_negative["状态"] == no_positive["状态"] == "待判"
           and no_negative["意向"] == "厌恶" and no_positive["意向"] == "欣喜"
           and not any(no_negative["动作"].values()) and not any(no_positive["动作"].values())
           and no_negative["总闸"]["已放行"] is False and no_positive["总闸"]["已放行"] is False,
           {"厌恶": no_negative, "欣喜": no_positive})
    knowledge = gate_bus._多巴胺驱动(None, "总闸", 前轮={"r": -0.25},
                                     庭判=[{"庭": "知识", "判": "准"}])
    denied = gate_bus._多巴胺驱动(None, "总闸", 前轮={"r": -0.25},
                                  庭判=[{"庭": "情绪", "判": "否"}])
    unknown = gate_bus._多巴胺驱动(None, "总闸", 前轮={"r": -0.25},
                                   庭判=[{"庭": "情绪", "判": "UNKNOWN"}])
    record("知识庭不能替代情绪庭且情绪否或UNKNOWN均不放行",
           knowledge["状态"] == denied["状态"] == unknown["状态"] == "待判"
           and not any(knowledge["动作"].values()) and not any(denied["动作"].values())
           and not any(unknown["动作"].values()),
           {"知识准": knowledge["状态"], "情绪否": denied["状态"], "情绪UNKNOWN": unknown["状态"]})
    allowed_negative = gate_bus._多巴胺驱动(
        None, "总闸", 前轮={"r": -0.25}, 庭判=[{"庭": "情绪", "判": "准"}])
    record("原情绪庭准后厌恶才可搜索组合且不新增法院",
           allowed_negative["状态"] == "厌恶"
           and allowed_negative["动作"]["搜索其他答案"] is True
           and allowed_negative["动作"]["尝试其他组合"] is True
           and allowed_negative["动作"]["保留当前方向"] is False
           and allowed_negative["总闸"]["新建法院"] is False
           and allowed_negative["总闸"]["新增生存庭"] is False,
           allowed_negative)
    allowed_positive = gate_bus._多巴胺驱动(
        None, "总闸", 前轮={"r": 0.25}, 庭判=[{"庭": "情绪", "判": "准"}])
    record("原情绪庭准后欣喜只保留方向不额外搜索组合",
           allowed_positive["状态"] == "欣喜"
           and allowed_positive["动作"]["保留当前方向"] is True
           and allowed_positive["动作"]["搜索其他答案"] is False
           and allowed_positive["动作"]["尝试其他组合"] is False,
           allowed_positive)
    record("情绪庭动作许可与负反馈搜索组合同链慢压且原七庭不增",
           len(r["court_rows"]) == 1
           and r["court_rows"][0].get("关系") == "七庭判词"
           and "判词[情绪]" in str(r["court_rows"][0].get("文") or "")
           and "不准候选自动成真或直接写长期权" in str(r["court_rows"][0].get("文") or "")
           and all(x.get("源") != "法院:生存" for x in r["court_rows"])
           and two["驱动"]["总闸"]["新建法院"] is False
           and two["驱动"]["总闸"]["新增生存庭"] is False,
           {"判词账行": r["court_rows"], "总闸": two["驱动"]["总闸"]})


def main():
    errors = []
    for name, fn in (("场域集合输入", run_field_sets), ("快路与同批", run_fast_and_batch),
                     ("真实换说法", run_rephrase), ("多巴胺自由生成动作链", run_dopamine_actions)):
        try:
            fn()
        except Exception as exc:
            error = "%s：%s: %s" % (name, type(exc).__name__, exc)
            errors.append(error)
            print("[分组停止] " + error, flush=True)
    report = {"状态": "PASS" if not errors and all(x["过"] for x in RESULTS) else "FAIL",
              "过": sum(1 for x in RESULTS if x["过"]), "总": len(RESULTS),
              "错误": errors, "项": RESULTS, "生产记忆写入": False,
              "边界": "只证明本专项真实隔离入口；不扩大成整个EVA自由生成或全模型训练完成"}
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("状态", "过", "总", "错误")}, ensure_ascii=False), flush=True)
    return 0 if report["状态"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
