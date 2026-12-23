# -*- coding: utf-8 -*-
"""CG3 代际复制：裂殖逻辑全量继承 + 代际指纹。
不跑整拍（整拍依赖完整榜样清单/事件泵），直接验两件事：
源式里裂殖律不再截断身体；宿主 spawn 全量继承并落代际指纹。"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import runtime_paths, importlib.util
DATA = runtime_paths.ensure_data_files()
spec = importlib.util.spec_from_file_location("host", os.path.join(runtime_paths.resource_dir(), "05_宿主解释器.py"))
host = importlib.util.module_from_spec(spec); spec.loader.exec_module(host)
host.DATA_BASE = DATA

通过, 明细 = 0, []
def 判(条, 名, 数=None):
    global 通过
    if 条: 通过 += 1
    else: 明细.append({"断言": 名, "数": 数})
    print(("✓ " if 条 else "✗ ") + 名, 数 if 数 is not None else "")

src = open(os.path.join(runtime_paths.resource_dir(), "02_环境源式主件.txt"), encoding="utf-8").read()
裂殖行 = next(l for l in src.splitlines() if l.startswith("律 裂殖"))
判("身[半:]" not in 裂殖行 and "身[:半]" not in 裂殖行, "CG3-A 裂殖律不再截断身体（无 身[半:] / 身[:半]）")
判("身=身," in 裂殖行 or "身=身)" in 裂殖行, "CG3-B 裂殖律 生=胞(身=身) 逻辑全量继承")

cells0 = host.load_cell_source(); env = host.load_env_source()
pump = host.load_pump_source(os.path.join(runtime_paths.resource_dir(), "03_事件泵源式.txt"))
MANIFEST = json.load(open(os.path.join(DATA, "04_榜样输入清单.json"), encoding="utf-8"))
sim = host.Sim(cells0, env, pump, MANIFEST)
母 = sim.cells[0]; 原身 = 母.body; n0 = len(sim.cells)
kv = [("身", 原身), ("储", 10.0), ("x", 0.0), ("y", 0.0),
      ("代", 母.gen + 1), ("母", 母.i), ("权", float(母.w)), ("老本", 1.0)]
sim.spawn("胞", kv, {})
判(len(sim.cells) == n0 + 1, "CG3-1 生一女", {"胞数": len(sim.cells)})
女 = sim.cells[-1]
判(女.body == 原身, "CG3-2 女儿身=母完整身（全量，不截断）", {"身长": len(女.body)})
判(母.body == 原身, "CG3-3 母身保持完整", {"母身长": len(母.body)})
判(女.gen == 母.gen + 1 and 女.parent == 母.i, "CG3-4 代+1 谱系正确", {"代": 女.gen, "母": 女.parent})
判(getattr(女, "fingerprint", None) == host.sha16(原身), "CG3-5 代际指纹=sha16(身)", getattr(女, "fingerprint", None))
判(女.fingerprint == host.sha16(母.body), "CG3-6 母女指纹一致（尺子随代际复制）")
# 指纹可区分子代变异：改一个字，指纹就变
异身 = 原身 + "X"
判(host.sha16(异身) != 女.fingerprint, "CG3-7 指纹可区分变异（身变纹就变）")
print("\n合计 通过 %d / 未过 %d" % (通过, len(明细)))
if 明细: print(json.dumps(明细, ensure_ascii=False, indent=2))
sys.exit(0 if not 明细 else 1)
