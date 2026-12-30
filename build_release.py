# -*- coding: utf-8 -*-
"""白名单发布 Windows 覆盖补丁/完整包与源码包；不包含用户数据。

用法：python3 build_release.py
可选环境变量 XM_RELEASE_DATE、XM_WINDOWS_BASE。
"""
from pathlib import Path
import hashlib
import json
import os
import shutil
import zipfile

HERE = Path(__file__).resolve().parent
WS = HERE.parent.parent
DATE = os.environ.get("XM_RELEASE_DATE", "20261224")
VERSION = "复合工作台_IDE_Agent_V8_2"
WIN_BASE = Path(os.environ.get(
    "XM_WINDOWS_BASE",
    str(WS / "小模型Qt_Windows_x64_免Python_复合工作台_IDE_Agent_V8_2_20261223.zip")))
PIL_WHEEL = Path(os.environ.get(
    "XM_PILLOW_WHEEL",
    str(WS / "pillow-win" / "pillow-12.2.0-cp312-cp312-win_amd64.whl")))
ONNX_WHEEL_DIR = Path(os.environ.get("XM_ONNX_WHEEL_DIR", str(WS / "onnx-win")))
OUT_WIN = WS / f"小模型Qt_Windows_x64_免Python_{VERSION}_{DATE}.zip"
OUT_PATCH = WS / f"小模型Windows_{VERSION}_覆盖补丁_{DATE}.zip"
OUT_SRC = WS / f"小模型Qt前台_{VERSION}_源码_{DATE}.zip"
STAGE = Path("/tmp") / f"xm-release-{VERSION}-{DATE}"

APP_FILES = [
    "qt_app.py", "group_chat.py", "bus.py", "browser_panel.py", "runtime_paths.py",
    "web_tools.py", "chat_attachments.py", "connected_sources.py", "source_sync.py",
    "memory_archive.py", "eva_handbook.py", "local_training.py", "training_worker.py",
    "field_work.py", "field_runner.py", "field_worker.py", "work_assistant.py",
    "work_trace.py", "dev_code.py", "app_studio.py", "studio_web.py", "studio_static.py",
    "workbench_v8.py", "Windows实机验收.py", "验收侧栏与终端.bat",
    "接口总线服务.py", "场域编程.py", "expbook.py", "引擎门面.py",
    "记忆账.py", "点亮.py", "外部能力.py", "权重库.py", "权重库.json", "句向量.py", "膜.py",
    "外接器.py",
    "器官_触觉.py", "器官_视频.py", "器官/touch_ring_v12_销刺版.py", "命名.py", "命名_命令书_Windows.bat",
    "场域家档.py", "同义词表.txt", "从零配置自学习模型教科书.md",
    "frags.example.json", "frags.assoc.json",
    "01_细胞源式主件.txt", "02_环境源式主件.txt", "03_事件泵源式.txt",
    "04_榜样输入清单.json", "05_宿主解释器.py",
    "跑起来.py", "接着练.py", "转档双份.py", "yinfu.py", "分子账.py",
    "分子链检索.py", "点我_图形界面.py",
    "一式引擎/05_宿主解释器_v5.2.py", "一式引擎/01_一式源式主件_v5.txt",
    "小模型Qt前台.spec", "requirements-qt.txt", "使用说明.txt",
    "先看我_说明书.md", "怎么用_里面有什么.md",
    "接口总线_API文档.md", "接口总线_前端对接.md",
]
SOURCE_FILES = APP_FILES + [
    "一式引擎/判据_场域睡窗.md", "一式引擎/判据_场域_UI内存.md",
    "一式引擎/判据_场域编程.md", "一式引擎/判据_场域策略组.md",
    "一式引擎/判据_场域向量矩阵.md", "一式引擎/判据_场域可学习系数.md",
    "一式引擎/判据_场域排序一体.md", "一式引擎/判据_场域异步生效.md",
    "一式引擎/判据_场域轮次显示.md", "一式引擎/判据_场域受控登记.md",
    "一式引擎/判据_场域事件联想.md", "一式引擎/判据_场域记忆衰减.md",
    "一式引擎/判据_场域口径与学习.md", "一式引擎/判据_场域升维.md",
    "00_总司令读本.md", "01_细胞源式主件.txt", "02_环境源式主件.txt",
    "03_事件泵源式.txt", "04_榜样输入清单.json", "05_宿主解释器.py",
    "app.py", "yinfu.py", "分子账.py", "分子链检索.py", "教材提取.py", "投喂.py",
    "知识库填充.py", "权限.md", "先看我_说明书.md", "怎么用_里面有什么.md",
    "双击我_Mac_Linux.command", "双击我_Qt客户端_Mac_Linux.command",
    "双击我_Qt客户端_Windows.bat", "双击我_Windows.bat",
    "双击我_图形界面_Mac_Linux.command", "双击我_图形界面_Windows.bat",
    "双击我_客户端_Mac_Linux.command", "双击我_客户端_Windows.bat",
    "口岸白名单_主件_汉语_V1_1.txt", "口岸白名单_器_汉语_V1_1.py",
    "口岸白名单_外场_Cpp_V1_1.cpp", "构建免Python_exe_Windows.bat",
    "点我_图形界面.py", "跑起来.py", "接着练.py", "转档双份.py", "表情.py",
    "总线配置.json", "build_release.py",
]
for _p in sorted((HERE / "一式引擎").glob("判据_*.md")):
    _rel = _p.relative_to(HERE).as_posix()
    if _rel not in SOURCE_FILES:
        SOURCE_FILES.append(_rel)
for _p in sorted(HERE.glob("_验收_场域*.py")):
    if _p.name not in SOURCE_FILES:
        SOURCE_FILES.append(_p.name)
if "_验收_一键训练接口.py" not in SOURCE_FILES:
    SOURCE_FILES.append("_验收_一键训练接口.py")
# 总线级实测（真起服务：默认关全扫／g 显式／投喂入账／许可正例）——不匹配 _验收_场域*.py，显式列入
if "_验收_总线_全扫与分案.py" not in SOURCE_FILES:
    SOURCE_FILES.append("_验收_总线_全扫与分案.py")
TOP_README = f"""小模型 · 复合应用工作台 IDE + 独立 Agent + 后台中心 V8.2（{DATE}）
====================================================================

启动：Windows 完整包完整解压后运行“启动小模型Qt.bat”；旧目录版可用覆盖补丁。
覆盖补丁：完全退出程序和总线，把补丁内 小模型_本地版_v2 的文件复制到旧版同名
目录并覆盖；不要删除 python 文件夹和 XiaoMoXingData。

V8.2 整体框架（默认启动入口）：
- 默认打开简洁的“对话”工作记忆窗口：左侧一级只留 对话 / 群聊 / 训练·细胞 /
  记忆归档 / 模型训练，其余收进“更多工具”折叠；场域组合验证从对话工具栏进入。
  需要完整 IDE+Agent 复合工作台时，用启动参数 --v8 或环境变量 XIAOMOXING_V8=1。
- 完整 IDE 主窗口（--v8）：左侧活动栏、项目与生成物资源管理器、多标签源码编辑/保存（Ctrl+S）、
  运行/停止（F5 / Shift+F5）、底部终端与标准输入、Web 预览（WebEngine 可用时内嵌，
  否则系统浏览器降级）、布局记忆（Ctrl+B 侧栏、Ctrl+J 终端、Ctrl+Alt+A Agent）。
  支持导入本地文件夹为受控项目副本（不修改原目录）、最近项目、项目内文本搜索并跳转
  到源码行（Ctrl+Shift+F）、命令面板执行真实动作（Ctrl+Shift+P），以及 Python Web/
  桌面项目新建。导入会跳过依赖目录、符号链接、疑似凭据、二进制和超限文件。
- 独立 Agent 窗口：选择外部 OpenAI 兼容成员，输入需求后“构建并运行”。它与 IDE
  共用同一项目、同一构建任务和同一份源码；关闭 Agent 只隐藏，不中断任务；关闭 IDE
  会请求停止 AI、回收应用进程并等待构建线程。无外部成员时会明确提示先配置。
  Agent 按项目保存最近 20 个历史任务，可回看指令、最终回复、状态、耗时、模型轮次、
  工具摘要和最多 100 条事件时间线。明确区分等待模型、工具执行、运行检查、正在停止、
  已完成、失败、已停止和已中断；状态来自真实模型/API/工具回调，不用定时器猜测完成。
  上次退出时仍未确认完成的任务会在关闭或重开时标记“已中断”，不会伪装成完成或运行中。
  任务记录存于项目 agent_tasks.json，不进入文件树、AI 项目上下文或 AI 可读写源码范围；
  不保存 API Key、完整工具参数或整份源码。新建任务不会删除历史；关闭 Agent 仍只隐藏。
- 后台进程中心：列出应用工坊项目进程的 PID、类型、运行状态、地址/端口与运行秒数，
  可停止选中应用、打开当前项目日志；只读快照，不消费终端日志。可启动/连接本机
  总线并打开总线日志；空数据目录尚未新建模型时，/状态 的既有提示不代表总线未启动。
- 已真实接入：项目树、编辑保存、Python/HTML/Python Web/桌面模板运行、input() 输入、
  受控 AI 构建（同 V7.2 工具与安全边界）、生成物预览、进程状态、布局记忆、导入副本、
  最近项目、项目内搜索、命令面板、Agent 历史任务/真实状态时间线和总线启动/日志入口。
- 尚未接入（界面中明确标注“待接入”，不是可用功能）：完整调试器、Git 仓库/提交图/
  worktree/并行代理、插件市场/扩展宿主、远程 SSH。
- 安全：项目代码拥有当前用户权限，不是沙箱；AI 写入仅限当前项目且拒绝密钥/敏感路径；
  服务只监听 127.0.0.1；普通对话/群聊/实战仍无写项目或运行权限。
- Windows 实机验收：完整包根目录提供“验收侧栏与终端.bat”（使用隔离数据目录，
  自动检查侧栏、底部产出、终端输入、生成物与布局并保存报告/截图）；V8 双窗口的
  Windows 实机表现尚未由构建机验证，请以实机验收结果为准。

场域编程第三版：POST /场域编程（Bearer 鉴权）真实组合验证，只组合已登记片段，
库外需求拒绝。外部检索与内部记忆合成策略组（外部资料只作证据不进代码），检索用 256 维
特征哈希向量矩阵乘求余弦，融合系数 α 按真实结果可学习（0.30 起，0.05–1.0 限幅）；
记忆权（长期慢权）五维并列出证（证据/情境/经验/工作/锚，支持/冲突/沉默，不合成总分、不写结果），
工作权（当前快权）是词面/外部/激发+被激发的五记忆维，按不等式占优并列层排序，
状态只保留求值过程（证据边/题和/经验/工作事件），每次需要时现展开。
执行先动起来：动作轮用当时过程现展的工作权，动作后写回过程，下一轮现算即生效。
验证结果回馈记忆权过程、经验计数与外部记忆过程。实际成功/失败进入
一式工作事件，S 破阈后睡中拒工；以 动作=推进睡窗 送空拍，复位自动按片段归纳成功、失败
与当前记忆权证词。事件批跨重启重放。GET /场域编程 回查策略组、外部记忆、学习、睡窗、工作事件与
归纳账。Qt 第 15 页按需显示/推进，单飞且有界渲染；运行时影子日志封顶 256，持久化事件批不删。
Linux 回环 P1–P9、S1–S9、T1–T10、V1–V8、L1–L9、R1–R8、D1–D8、J1–J10 与 Qt offscreen U1–U6 已验收；
600 工作事件 RSS 24232→21684 KiB。Windows 实机和冻结包仍须另验。

本轮自学习模型同步（2026-12-24）：
- 同步一份记忆账 W、带源事件签名、对话结果并列式入流、CH2b 欠债睡、CH6 常开激应、
  CG3 代际指纹等当前模型代码；前台仍只展示，不在这里另建账或排序。
- 可选权重库默认关闭，支持白名单/非零阈/数量上限过滤、库径更换与格式探测，不在 Qt 前台操作；
  safetensors/gguf 的句向量读取仍是已标明边界，不能声称已取真实外部权重。
- 外部能力按 SKILL 注册，结果入流参与事件；附 deepseek 接口，真实第三方 API 未在本轮实测。
- 方案 A（2026-12-24）：权重库开箱可用——内置 bge-small-zh（文本，512 维→文.*）与
  CLIP ViT-B/32（图片，512 维→图.*）ONNX 小库（模型库/）及 Windows onnxruntime+numpy；
  换库按内容指纹自动隔离前缀（权重库_前缀表.json）；句向量层（句向量.py）只出证不进排名。
- 命名命令书支持手填、模板、导入、查看与换壳；完整包可在 小模型_本地版_v2 目录运行
  “命名_命令书_Windows.bat”，核写入便携版 XiaoMoXingData，不在 Qt 前台新增权重操作。
- 附《从零配置自学习模型教科书》；Windows 完整包复用旧包 Python 3.12/PySide6 6.9.3 运行时，
  只更新应用源码、教材、清单和索引。Windows exe 与实机界面仍须 Windows 首验。
- 实测：Python 3.12 编译通过；Python 3.14 + Pillow 12.2.0 在隔离数据目录完成 52/52 套全量验收。
  首次 Python 3.12 全跑为 50/52，两套家档仅因该环境缺 Pillow 失败，随后由上述完整复跑覆盖通过。

本轮模型与客户端更新（2026-12-23，历史留档）：
- 判据 BX：记忆权五维并列（证据/情境/经验/工作/锚，只出支持/冲突/沉默，不合成总分、不写结果），
  工作权为当前事件词面/外部/激发+被激发的五记忆维，按不等式占优并列层排序；去掉标量聚合权、
  调制、参与度与 state["权"] 结果缓存。
- 判据 BY：新增 POST /一键训练（别名 /one-click-train、/train-once），一次请求完成新建/续训到目标拍数
  并自动落盘；Qt 细胞生态页加“一键训练”按钮，训练中 500ms 轮询实时态。
- 判据 BZ/CA：场外读重构为多维并列分解 {{字,码,色,声,构}}，不合成总分；图走 PIL 真像素瓦片 + 可选 OCR，
  声走标准库 wave 真 PCM RMS/过零，文走真实字面/代码/结构；无依赖自动回落字节场代理。
  Qt 记忆表/逐拍日志显示五维，/状态 增加最近刺激维；stim/react/记忆库均带 维。
- 全量回归 41/41 套通过（其中 BX 16/16、BY 16/16、BZ 10/10、CA 10/10）。

V7.2 继续完善：
- 同一项目后续修改会携带最近构建对话和当前 Python/HTML/CSS/JS 源码，无需重复粘贴整份代码；
  历史仅存本次进程内存，JSON 数据、产物和 console.log 不自动附加。源码与最近对话会发给
  所选外部模型，请勿在源码中放密钥或隐私。
- 终端旁“发送输入”可向等待 input() 的控制台 Python 发送一行；Web/桌面程序不适用。
  超时仍在运行会标为可能等待输入/长任务，缺 Flask/pandas 等模块会把明确原因回传 AI。

V7.1 核心：
- 入口：Ctrl+Shift+D → 开发者工作台 → “应用工坊”。选择外部 OpenAI 兼容成员并输入需求，
  点“AI 构建并运行”；没有项目会自动新建。支持 tools 时多轮写文件/运行/按报错修复；
  tools 返回 400 或模型只回代码块时，自动保存带文件名的 ```python app.py / ```html
  index.html 代码块并运行，再把真实结果回传模型。普通对话/群聊/实战无此权限。
- 普通 Python 等待结束并返回退出码、print、traceback；单文件入口自动识别，多 Python
  文件需指定 entry。HTML/JS 启动本地页面，Python Web 等待端口，桌面程序独立窗口。
  最近运行入口会记住。运行后终端和底部“执行产出”自动展开，可拖高、扩张/复原。
- Web 应用在 Qt WebEngine 可用时显示在中央窗口，不可用时提示并改用系统浏览器；
  桌面程序打开独立原生窗口，工坊显示 PID/运行状态和终端输出。生成物可在中央区域
  直接预览图片、表格、Markdown、文本和去脚本 HTML，并返回正在运行的应用。
- AI 构建需选择外部 OpenAI 兼容 API 成员并点击“AI 构建并运行”。支持 tools 时最多
  14 轮读/写/运行/停止；不支持 tools 时走代码块降级。普通对话、群聊、右侧 AI 和实战
  不能写项目或执行代码。AI 再次运行会重启 Web/服务，让修改后的代码生效。
- Windows 完整包自带 Python 3.12 与 PySide6，可直接运行 HTML/JS、标准库 Python
  Web 和 PySide6 桌面模板，不要求另装 Node/Flask/PySide6。未内置 Node/npm、React/
  Vue 构建链、Flask、Django、Streamlit 或数据库服务，任意第三方项目不保证零安装。
- 项目位于 XiaoMoXingData/应用工坊/<应用ID>/，默认不参与同步/Git/资料读取，发布包
  不含项目、console.log、生成物或运行记录。
- 安全：不是沙箱，运行代码拥有当前用户权限。服务只监听 127.0.0.1；AI 写入限制在
  当前项目并拒绝密钥/敏感路径，发往模型的工具结果脱敏本机目录，但仍可能生成有害
  代码，运行前请检查。不要暴露端口或运行不可信源码。子进程不主动继承名称含密钥的环境变量。

V6.2 手动代码运行与产物保留：
- “代码 / 产物”页签仍可输入 Python、选择解释器、运行/停止并查看 stdout/stderr。
- 每次运行保存到 XiaoMoXingData/开发者代码/<时间>/，支持历史运行和图片、表格、
  Markdown、JSON/文本、静态 HTML 预览；该页不会让普通对话自动执行代码。

V6.1 优先交互修正保留：
- 侧栏点标题栏 « 或按 Ctrl+B 收起为 48px 图标活动栏，仍可切页；
  点活动栏底部 » 或再按 Ctrl+B 展开，并恢复收起前的拖动宽度。
  “视图 → 显示左侧栏”可完全隐藏整个侧栏；完全隐藏后 Ctrl+B 直接恢复完整导航。
- 底部“执行产出”可用分隔条自由拖高，不再受 430px 上限和页面最小高度锁死；
  “扩张”暂时收起上方工作区，让产出占满主区域，“复原”回到原高度。
  切换页面或隐藏产出会自动复原工作区；Ctrl+J 显示/隐藏。
- 侧栏收起状态/宽度、产出可见性/高度在重开后恢复；“重置面板布局”恢复默认。

V6 保留：
- 右侧 AI 工作栏可隐藏/拖动；开发者工作台 Ctrl+Shift+D。
- 新增第 15 页“开发者工作台”：输入短语，选择本机或 API 成员，观察每次模型
  请求/响应、工具参数/结果、耗时、异常、实战结果和最终可见正文。支持事件过滤、
  跟随最新、JSON 详情、实际产出、暂停记录、清空和脱敏导出。
- 细胞生态页新增“一键训练”：一次请求新建/续训仿真到目标拍数并自动落盘，
  训练期间轮询 /状态 显示实时细胞态；底部“执行产出”持续显示运行事件和回答正文；训练启动/退出、本机总线关键
  请求、实战结果也进入时间线。观测只保存在当前进程内存，不默认写盘。
- “API 推理（若返回）”只显示服务商明确返回的 reasoning_content / reasoning；
  未返回即明确标注未提供。程序不伪造隐藏思维，也不把状态日志称为思考过程。
- 普通群聊请求默认只记录 URL/模型/消息数等元数据；开发者、右侧 AI 和主动
  实战执行才记录完整提示词/可见回答。导出递归脱敏 Token、密码、Authorization。

V5 保留：
- 深色 VS Code 式外壳：活动栏、导航、页签、中间工作区、右侧可隐藏 AI 工作栏。
- 右侧 AI 可通过真实 OpenAI 兼容 tools 循环调用 7 个工具：EVA 手册、长期归档、
  知识库、只读运行状态、连接盘点、训练运行、限定目录新建交付。没有 shell、
  任意 URL、任意文件读取、启动/停止训练或删除归档工具。
- 新增“实战工作台”：本机分子链、API 成员和已完成 LoRA adapter 做同一批任务；
  保存回答、异常、工具轨迹、自动规则检查、人工评审和 Markdown/JSON 报告。
  评分 expected 不进入发给被测模型的题目；规则分不等于工作胜任或 EVA 毕业。
- LoRA 训练仍由独立 Python 进程执行，训练期间可进入实战台、群聊和右侧 AI 工作栏。
  当前一次只启动一个训练/加载进程，不会在结束后自动排队下一组实验；未实现的
  “自动续训队列”没有被说成已有功能。
- adapter 实战只接受 safetensors，支持 run_dir/adapter 或选择 run_dir；
  未实测真实底座/adapter 推理，需要用户自己的 Hugging Face 模型与训练环境。

保留 V4：EVA v2.6 手册/病历/炉前人工检查、长期记忆归档、WebDAV/本机目录/Git
双向同步、群聊与回执复核、知识库共享和网页工具。实战记录与训练目录默认不参与
同步/Git，避免聊天、评审、交付物和权重被上传。

V8.2 Agent 任务状态实测：Python 3.12 + PySide6 6.9.3 离屏环境完成 35 项隔离回归，
覆盖真实 tools 写入/运行、代码块降级、模型等待、工具耗时、运行检查、完成、API 失败、
用户停止、关闭中断、重开恢复、按项目隔离和历史选中联动；任务记录不会进入文件树，
且 AI 不能读写。Qt 测试禁用 WebEngine，不能据此声称内嵌网页交互或 Windows 实机通过。
V7.2 新增实测：input() 程序等待后经 app_studio.send_input/Qt“发送输入”收到中文内容并以 0
退出；缺 flask 时返回 missing_dependency 和标准库改写提示；第二次外部模型请求包含最近
构建对话与当前 Python 源码，且不包含产物 JSON 数据。Qt 连续两次构建的历史按项目保留。
V7.1 回归：本地隔离数据目录中，Python 单文件入口、成功退出码、异常 traceback 连续
8 次完整捕获、失败后修复重跑、多入口歧义、HTML/旧 Python 混合项目入口、Python Web
GET/POST、桌面子进程停止均通过。模拟 API 验证 tools 的“写→运行失败→修复→重跑成功”
闭环，以及 tools 400 后纯代码块分别生成/运行 Python 与 HTML；模型收到脱敏路径。
Qt/PySide6 6.9.3 离屏验证空白项目自动创建、AI 写 Python 并运行、print 显示、成功状态、
生成物预览、手动重跑；HTML 代码块降级启动与 HTTP 访问、Python traceback 在终端完整
显示也通过。Qt 测试禁用 WebEngine，不等于内嵌网页交互通过；无显卡 Chromium 此前在
加载前发生原生崩溃，本次未声称 WebEngine 点击/JS/截图通过，可用本机 URL 系统浏览器。
普通模式工具拒绝、路径/元数据边界、ZIP 隐私扫描沿用 V7 验收。
旧版回归范围：面板、开发者观测、JSON/SSE、后台实战、结果落盘、评审、模拟训练 worker、
归档/同步/Git/EVA，以及隔离数据目录的真实总线知识检索、对话、新跑、1 拍和落盘。
Windows 新版尚未实机首验；真实第三方模型/账号、V7 真实 API 构建、真实桌面窗口显示、
真实模型 adapter 推理、Gitee、WebDAV、网盘客户端和 Windows Git 未实测。
详见 小模型_本地版_v2/使用说明.txt。
"""
PATCH_README = """Windows 覆盖补丁 · 复合应用工作台 V8.2
====================================

2026-12-24：同步当前一份记忆账、并列式对话入流、可选权重库、外部能力 SKILL、命名命令书
与《从零配置自学习模型教科书》。新增 命名_命令书_Windows.bat；权重库默认关闭，不在前台操作。
本版聊天附件支持图片（拖入或 Ctrl+V 粘贴）：本地场外分解出五维摘要，同一份账入流，不外发原图。
补丁内已带 Pillow（python/Lib/site-packages/PIL），旧版没有 PIL 的也能开真像素。
真实 deepseek API、真实外部权重读取和 Windows 实机界面未在本轮验证。

1. 完全退出 Qt、训练加载测试进程和正在运行的总线。
2. 将本补丁内 小模型_本地版_v2 中的全部文件复制到旧版同名目录并覆盖（含 python/Lib/site-packages/PIL）。
3. 保留旧的 python 其余内容、XiaoMoXingData 和现有群聊配置，不要删旧 python 目录。
4. 重新启动“启动小模型Qt.bat”。默认进入 V8.2 复合工作台：IDE 主窗口 + 独立 Agent
   + 后台中心。Agent 中选择外部 AI 成员并输入需求，点“构建并运行”可自动建项目、
   写 Python/HTML 并运行；IDE 中可编辑保存源码、运行/停止、查看终端和生成物。
   新增导入本地文件夹副本、最近项目、项目搜索（Ctrl+Shift+F）、命令面板
   （Ctrl+Shift+P），以及后台中心总线启动/日志入口。V8.2 Agent 可按项目回看最近
   20 个任务及状态/耗时/轮次/工具时间线，区分完成、失败、停止和中断；退出时未确认
   完成的任务会标为已中断。agent_tasks.json 仅供任务面板使用，不向 AI 开放源码读写。
   旧页面走 工具 → 经典知识 / 群聊工作台，或加启动参数 --classic。
   V8.2 尚未接入：完整调试器、Git 提交图/worktree、插件市场、扩展宿主、远程 SSH。
5. 经典入口 Ctrl+Shift+D → 应用工坊：选择外部 AI 成员并输入需求，
   点“AI 构建并运行”即可自动建项目、写 Python/HTML、运行并按真实报错修复。
   后续可直接说“把按钮改成红色”，同项目会带最近对话和当前源码；这些内容会发给所选模型。
   input() 程序可在终端右侧“发送输入”；也可手动新建/选择项目后点“运行”。
   普通对话/群聊/实战没有项目写文件或运行权限。
6. 侧栏 « / » 或 Ctrl+B 收起为图标栏/展开；底部产出 Ctrl+J 隐藏/显示，
   拖动上边缘调高，“扩张/复原”切换大窗口。实战台、EVA 手册和训练入口均保留。
7. 如失败，保留旧目录和 XiaoMoXingData，反馈 总线运行日志.txt 与应用 console.log。

V7.2 只承诺普通 Python、HTML/JS、标准库 Python Web 和随包 PySide6 桌面模板免另装运行时；
不包含 Node、Flask、Streamlit 等第三方平台。运行的项目不是沙箱，请勿运行不可信源码。
Windows 新版尚未实机首验；内嵌 WebEngine 完整交互未在本次无显卡 Linux 环境验收。

连接配置位于 XiaoMoXingData/连接来源.json，群聊配置可能含 API Key，
实战验收可能含聊天/评审/交付内容，应用 console.log/产物可能含提示词、真实数据或路径，
均勿外传。
"""


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def clean_stage():
    if STAGE.exists():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True)


def config_bytes(raw):
    cfg = json.loads(raw.decode("utf-8-sig"))
    cfg["令牌"] = ""
    cfg["已签卡"] = []
    cfg.setdefault("后台抓取", {"开": True, "间隔秒": 60})
    return (json.dumps(cfg, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def write_app(root, files=APP_FILES, assets=False):
    app = root / "小模型_本地版_v2"
    app.mkdir(parents=True, exist_ok=True)
    for name in files:
        src = HERE / name
        if not src.is_file():
            raise FileNotFoundError(src)
        data = src.read_bytes()
        if name == "总线配置.json":
            data = config_bytes(data)
        (app / name).parent.mkdir(parents=True, exist_ok=True)
        (app / name).write_bytes(data)
    for dirname in ("EVA训练手册", "模型库", "样例_锚"):
        shutil.copytree(HERE / dirname, app / dirname, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    if assets:
        for dirname in ("榜样原件", "分子链库"):
            shutil.copytree(HERE / dirname, app / dirname, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return app


def checksums(root):
    rows = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.name != "SHA256SUMS.txt":
            rows.append(f"{sha256_file(path)}  {path.relative_to(root).as_posix()}")
    (root / "SHA256SUMS.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")


def make_zip(root, output, executable=False):
    if output.exists():
        output.unlink()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=6,
                         allowZip64=True) as z:
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            arc = (Path(root.name) / path.relative_to(root)).as_posix()
            info = zipfile.ZipInfo(arc, date_time=(2026, 12, 15, 17, 15, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            mode = 0o644
            if executable and (path.name == "小模型Qt前台" or "/bin/" in path.as_posix()
                               or path.name.startswith("QtWebEngineProcess")):
                mode = 0o755
            info.external_attr = (0o100000 | mode) << 16
            z.writestr(info, path.read_bytes())
    digest = sha256_file(output)
    Path(str(output) + ".sha256").write_text(
        f"{digest}  {output.name}\n", encoding="utf-8")
    print(output.name, output.stat().st_size, digest, flush=True)


def build_source():
    root = STAGE / OUT_SRC.stem
    root.mkdir(parents=True)
    write_app(root, SOURCE_FILES, assets=True)
    (root / "使用说明_先读.txt").write_text(TOP_README, encoding="utf-8")
    checksums(root)
    make_zip(root, OUT_SRC)


def build_patch():
    root = STAGE / OUT_PATCH.stem
    root.mkdir(parents=True)
    write_app(root)
    install_pillow(root)   # 覆盖补丁也要能开真像素（判据 CO9）
    install_onnx(root)     # 覆盖补丁也带 onnxruntime（方案 A）
    (root / "覆盖说明.txt").write_text(PATCH_README, encoding="utf-8")
    checksums(root)
    make_zip(root, OUT_PATCH)


def install_pillow(root):
    """把 Windows 版 Pillow 装进便携运行时（判据 CO9：图附件走真像素）。"""
    if not PIL_WHEEL.is_file():
        print("WARN 未找到 Pillow 轮子，Windows 包将只有字节代理：", PIL_WHEEL, flush=True)
        return False
    dest = root / "小模型_本地版_v2" / "python" / "Lib" / "site-packages"
    dest.mkdir(parents=True, exist_ok=True)
    n = 0
    with zipfile.ZipFile(PIL_WHEEL) as z:
        for info in z.infolist():
            if info.is_dir() or not info.filename.startswith(("PIL/", "pillow-")):
                continue
            z.extract(info, dest)
            n += 1
    print("PILLOW", n, "files ->", dest, flush=True)
    return True


def install_onnx(root):
    """把 Windows 版 onnxruntime+numpy 装进便携运行时（方案 A：权重库开箱可用）。"""
    轮子 = ("protobuf", "flatbuffers", "packaging", "numpy", "onnxruntime")
    dest = root / "小模型_本地版_v2" / "python" / "Lib" / "site-packages"
    dest.mkdir(parents=True, exist_ok=True)
    if not ONNX_WHEEL_DIR.is_dir():
        print("WARN 未找到 onnxruntime 轮子目录：", ONNX_WHEEL_DIR, flush=True)
        return False
    for 名 in 轮子:
        hits = sorted(ONNX_WHEEL_DIR.glob(名 + "-*.whl"))
        if not hits:
            print("WARN 缺轮子", 名, flush=True)
            return False
        with zipfile.ZipFile(hits[-1]) as z:
            for info in z.infolist():
                top = info.filename.split("/")[0]
                if info.is_dir() or top.endswith(".dist-info") or top.endswith(".data"):
                    continue
                z.extract(info, dest)
        print("WHEEL", 名, hits[-1].name, flush=True)
    return True


def build_windows():
    if not WIN_BASE.is_file():
        raise FileNotFoundError(f"Windows 基础运行时不存在：{WIN_BASE}")
    root = STAGE / OUT_WIN.stem
    root.mkdir(parents=True)
    with zipfile.ZipFile(WIN_BASE) as z:
        prefix = z.namelist()[0].split("/")[0]
        for info in z.infolist():
            if info.is_dir():
                continue
            rel = Path(info.filename).relative_to(prefix)
            if not rel.parts:
                continue
            if rel.parts[0] in ("XiaoMoXingData", "输出", "存档", "记忆归档",
                                "训练手册工作台", "实战验收", "模型训练", "开发者代码",
                                "应用工坊", "__pycache__"):
                continue
            if "__pycache__" in rel.parts or rel.suffix in (".pyc", ".pyo"):
                continue
            if rel.name == "SHA256SUMS.txt":
                continue
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if rel.as_posix() == "小模型_本地版_v2/总线配置.json":
                target.write_bytes(config_bytes(z.read(info)))
            else:
                target.write_bytes(z.read(info))
    app = root / "小模型_本地版_v2"
    for dirname in ("榜样原件", "分子链库"):
        shutil.rmtree(app / dirname, ignore_errors=True)
    write_app(root, assets=True)
    install_pillow(root)
    install_onnx(root)
    assert (root / "启动小模型Qt.bat").is_file()
    assert (root / "小模型_本地版_v2/python/python.exe").is_file()
    assert (root / "小模型_本地版_v2/python/pythonw.exe").is_file()
    (root / "使用说明_小模型工作区.txt").write_text(TOP_README, encoding="utf-8")
    (root / "先看我_免Python说明.txt").write_text(TOP_README, encoding="utf-8")
    (root / "验收侧栏与终端.bat").write_bytes((HERE / "验收侧栏与终端.bat").read_bytes())
    checksums(root)
    make_zip(root, OUT_WIN)


def verify():
    for package in (OUT_WIN, OUT_PATCH, OUT_SRC):
        digest = sha256_file(package)
        assert Path(str(package) + ".sha256").read_text(encoding="utf-8").split()[0] == digest
        with zipfile.ZipFile(package) as z:
            assert z.testzip() is None
            root = z.namelist()[0].split("/")[0]
            rows = {}
            for line in z.read(root + "/SHA256SUMS.txt").decode().splitlines():
                expected, rel = line.split("  ", 1)
                rows[rel] = expected
            for rel, expected in rows.items():
                assert sha256_bytes(z.read(root + "/" + rel)) == expected, rel
            app = root + "/小模型_本地版_v2/"
            for name in APP_FILES:
                assert z.read(app + name) == (HERE / name).read_bytes(), name
            assert any(x in z.namelist() for x in (app + "模型库/text_zh/model.onnx",))
            assert app + "模型库/img_clip/vision.onnx" in z.namelist()
            assert app + "模型库/text_zh/vocab.txt" in z.namelist()
            forbidden = [n for n in z.namelist() if any(x in n for x in (
                "XiaoMoXingData/", "browser_profile", "__pycache__/", "训练运行/",
                "adapter_model", "群聊配置.json", "连接来源.json", "同步状态.json",
                "记忆归档/", "训练手册工作台/", "开发者代码/", "应用工坊/"))]
            assert not forbidden, forbidden[:3]
            if package == OUT_WIN:
                assert any(n.endswith("/python.exe") for n in z.namelist())
                assert any(n.endswith("/QtWebEngineProcess.exe") for n in z.namelist())
                if PIL_WHEEL.is_file():
                    assert app + "python/Lib/site-packages/PIL/Image.py" in z.namelist()
                    assert any(n.endswith("PIL/_imaging.cp312-win_amd64.pyd")
                               for n in z.namelist())
                assert app + "python/Lib/site-packages/onnxruntime/__init__.py" in z.namelist()
                assert any(n.endswith("capi/onnxruntime_pybind11_state.pyd")
                           for n in z.namelist())
                assert any("/numpy/__init__.py" in n for n in z.namelist())
                pth_name = app + "python/python312._pth"
                assert ".." in z.read(pth_name).decode("utf-8-sig").splitlines()
                cfg = json.loads(z.read(app + "总线配置.json").decode("utf-8-sig"))
                assert cfg.get("令牌") == "" and cfg.get("已签卡") == []
                for name in ("分子链库/层目录.txt", "分子链库/层0.txt",
                             "分子链库/层1.txt", "分子链库/层2.txt"):
                    assert z.read(app + name) == (HERE / name).read_bytes(), name
        print("VERIFIED", package.name, len(rows), "hashes", flush=True)


if __name__ == "__main__":
    import py_compile
    for name in ("qt_app.py", "connected_sources.py", "source_sync.py", "memory_archive.py",
                 "eva_handbook.py", "group_chat.py", "chat_attachments.py",
                 "local_training.py", "training_worker.py", "field_work.py",
                 "field_runner.py", "field_worker.py", "work_assistant.py",
                 "work_trace.py", "dev_code.py", "app_studio.py",
                 "studio_web.py", "studio_static.py", "workbench_v8.py",
                 "接口总线服务.py", "场域编程.py", "expbook.py", "引擎门面.py",
                 "记忆账.py", "外部能力.py", "权重库.py", "句向量.py", "膜.py", "外接器.py",
                 "器官_触觉.py", "器官_视频.py", "命名.py",
                 "场域家档.py", "05_宿主解释器.py", "跑起来.py",
                 "一式引擎/05_宿主解释器_v5.2.py", "Windows实机验收.py"):
        py_compile.compile(str(HERE / name), doraise=True)
    clean_stage()
    build_source()
    build_patch()
    build_windows()
    verify()
