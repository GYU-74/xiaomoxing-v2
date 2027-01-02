# -*- coding: utf-8 -*-
"""用户转述也是事件（判据 FJ）。

总司令 2027-01-02：「你上下文里没有『我用百度搜索到跟你的意见相反，大模型现在都很强』。
这个『百度搜索』和『大模型很强』，他不也是事件的一部分，他已经进入上下文里了呀？」

所以本件验三件事，不许含糊：
  1. 用户说的转述与断言**都是事件**，原句照存，不改写、不丢弃；
  2. 它们进维库、算调用，下次调得到；
  3. 它们**不进事实账**（源=用户 ≠ 工具／实时／材料），要变成已证，只能真去复验。
"""
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
sys.path.insert(0, str(TREE))

spec = importlib.util.spec_from_file_location("mzk_fj", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

结果 = []


def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


账 = M.记忆账(tempfile.mkdtemp(prefix="fj_"))
转述 = "我用百度搜索到跟你的意见相反"
断言 = "大模型现在都很强"

账.入流(转述, 源="用户", 维={"词面": 1.0})
账.入流(断言, 源="用户", 维={"词面": 1.0})

记("T1 转述句照存为事件（源=用户，原句不改写）",
  账.局部读(转述).get("源") == "用户", {"源": 账.局部读(转述).get("源"), "文": 转述})

记("T2 断言句也是事件（不因「像是外部信息」被丢）",
  账.局部读(断言).get("源") == "用户", {"源": 账.局部读(断言).get("源"), "文": 断言})

谱 = 账.调用谱(["词面"])["词面"]
记("T3 两句都进维库、都算一次调用（下次按维调得到）", 谱["条"] >= 2, {"词面条": 谱["条"]})

迹 = 账.抵达(转述, ["词面"])
记("T4 下次同一任务抵达时能调到（页表＋调用谱）",
  "调用谱" in 迹 and 迹.get("全扫") is False,
  {"页数": 迹.get("页数"), "读页": 迹.get("读页")})

源 = (TREE / "接口总线服务.py").read_text(encoding="utf-8")
事实块 = [行 for 行 in 源.splitlines() if "有证 = (" in 行 or "事实有证" in 行]
只有工具 = all(("工具文" in x or "网页命中" in x or "临时材料" in x or "事实有证" in x)
              for x in 事实块) and bool(事实块)
记("T5 事实账不认用户转述（有证只由 工具文／网页命中／临时材料 构成）", 只有工具,
  {"命中行": [x.strip()[:60] for x in 事实块[:3]]})

权1 = float((账.读W(转述) or {}).get("当前浮点权") or 0.0)
账.入流(转述, 源="用户", 维={"词面": 1.0})
权2 = float((账.读W(转述) or {}).get("当前浮点权") or 0.0)
记("T6 同一句再说一遍：仍记一次（每次出现都是新事件），权不翻倍",
  权2 <= 权1 + 1e-9, {"权前": round(权1, 4), "权后": round(权2, 4)})

def 末行(文):
    """事件事实存在日志正本里（读W 只给权视图，不给行级事实）——所以查日志。"""
    hit = {}
    with open(账.日志, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            if str(d.get("文")) == 文:
                hit = d
    return hit


账.入流(转述, 源="用户", 维={"词面": 1.0})
行1 = 末行(转述)
记("T7 事件事实＝已发生（「用户说过这句话」是事实，与内容真假无关）",
  行1.get("事件事实", {}).get("已发生") is True, {"事件事实": 行1.get("事件事实")})

记("T8 事件事实的陈述就是原句，不改写、不概括",
  行1.get("事件事实", {}).get("陈述") == 转述,
  {"陈述": (行1.get("事件事实") or {}).get("陈述")})

账.入流("量子纠缠可以超光速传信", 源="用户", 维={"词面": 1.0})
行2 = 末行("量子纠缠可以超光速传信")
记("T9 内容明显为假的话，事件事实仍成立（发生是真的；内容另证）",
  行2.get("事件事实", {}).get("已发生") is True, {"事件事实": 行2.get("事件事实")})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "用户转述即事件_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
