# EVA 模型训练正规手册
## ——零基础从准备、三次演习到正式训练与出炉放行全程实操指南

**版本**：v2.6（正式手册版·当下与未来双轨全版）｜2026-12-15
**适用读者**：第一次接触模型训练的新手（小白）、EVA 项目各执行窗与验收窗。
**编写依据**：《大水漫灌模型训练总计划 v1.3》《模型试验工作流程 SOP v2.1.1》《EVA模型训练手册 v1.0》《正档 v3·错题本—备忘录—活动区—权重一条线》《EVA02_互训线》、ledger 135《三演强制令》、羊毛仓库总册 v1.2，以及 2026-12-06 至 2026-12-14 期间 **46 条真实故障、退修与三演事故留档**。
**配套版本说明**：v2.0~v2.5 留档不删；**v2.6 吸收总司令“知识都会过时……竖式也要有，可成长空间也要有，一个活在当下，一个是未来”令**，第十篇升级为**当下硬功夫（竖式内化＋撤拐裸考逐炉提升）× 未来学习力（自 grounding 现学现用＋反馈改行动＋自主调工具＋器官可扩容）双轨总纲**；卷首保留三张高清产品图（整机五层／膜系统多模态闭环／成长空间爬梯），第 34 章补入竖式课与 `calc` 工具口（8/8 满分）收官对照及双轨施工单；卷末《附录 H · EVA 训练故障自查与维修手册》附最新 **41 条真实病历**。

---

## 卷首 · 小模型产品图集（v2.5 新增）

> 以下三张产品图由 `绘制产品图_1215.py` 生成（1600px 高清 PNG，源文件在 `产品图_1215/`），建议对照第十篇阅读。

### 图 1 · EVA 共振小模型 · 整机五层组织形态图
![EVA共振小模型整机五层组织形态图](产品图_1215/产品图1_整机五层组织形态图_1215.png)

### 图 2 · 膜系统 × 共振小模型 · 天生多模态闭环图
![膜系统与共振小模型天生多模态闭环图](产品图_1215/产品图2_膜系统天生多模态闭环图_1215.png)

### 图 3 · 成长空间不丢 · 权重脑区与三阶去脚手架爬梯图
![成长空间与三阶去脚手架爬梯图](产品图_1215/产品图3_成长空间与三阶去脚手架爬梯图_1215.png)

---

# 卷首 · 写给第一次训练模型的你

## 一、这本手册能带你做到什么

只要你按照章节顺序往下走，哪怕你之前**完全没有训练过模型**，也能做到下面七件事：

1. **看懂基本概念**：知道模型权重、LoRA 微调、token、loss、过拟合到底是什么，不再被术语吓住。
2. **零成本跑通第一次训练**：用自己电脑（哪怕没有独立显卡，只有 CPU）在 15 分钟左右完成一次真实的小模型训练，并看到训练前后的变化。
3. **会准备干净的数据**：知道什么样的数据能当“标准答案”（金标），什么样的数据只能进“错题本”，怎么防止把密码、废话和错误答案喂给模型。
4. **会给模型出考卷**：懂得“教考分离”，建立一套模型从未见过的考题，识破“分数（loss）很好看、实际上什么都不会”的假象。
5. **会做上机前三次演习**：在任何花钱的云服务器开炉之前，按规矩完成“干跑、同料三遍一致、真杀恢复”三次演习，把事故挡在花钱之前。
6. **会正式开炉与省钱收机**：掌握大水漫灌、中训爬梯、SFT 契约刻印的完整流程，会设置预算看门狗和自动关机，每一分钱都花在刀刃上。
7. **会处理故障与写错题本**：遇到内存爆、loss 变 NaN、下载卡死、连续不晋级等 12 类常见险情时，知道第一步做什么、有几条路可选、怎么安全恢复。

## 二、七天学习路线图（建议每天一课）

| 天数 | 学习章节 | 动手任务 | 过关标志 |
|---|---|---|---|
| 第 1 天 | 第一篇（第 1～4 章） | 装好 Python 与依赖，连上终端，认全目录与双钉 | 能独立算出任意文件的 SHA-256 源钉 |
| 第 2 天 | 第二篇（第 5～7 章） | 在本机 CPU 上准备数据并跑通第一次 LoRA 训练 | 看到 `TRAIN_RC=0`，读懂 `train_report.json` |
| 第 3 天 | 第三篇（第 8～11 章） | 跑通金标状态机，建立 9 格分格备料池 | 能说出为什么未审自产标不能进正训 |
| 第 4 天 | 第四篇（第 12～14 章） | 跑 33 条判错回归，生成纯血统考卷与血统报告 | 能解释为什么“loss 降≠学会” |
| 第 5 天 | 第五篇（第 15～18 章） | 填 `run_manifest`，亲手跑完一演、二演、三演 | 拿到 `THREE_REHEARSALS_RC=0` |
| 第 6 天 | 第六篇（第 19～22 章） | 模拟组炉，学会看四率、毕业线与看门狗 | 能独立写出正式开炉命令 |
| 第 7 天 | 第七～十篇 | 出炉四轨统考、收机验钉、建立错题本 | 交出五账合一的完整回件包 |
| 进阶第 8 天 | 第十篇（第 30～34 章） | 核验生长区双证，跑通膜脑桥消融与去脚手架裸考 | 能分列 `scaffolded_acc` 与 `naked_acc` 并判断真成长 |

## 三、为什么这本手册的规矩特别多？

因为这本手册里的**每一条“必须”和“禁止”，背后都有一次真实的翻车事故**：

- 有人没做小样就直接抓 16.5 万张图，跑了十几个小时才发现直抓成功率只有 42.2%；
- 有人用脚本训练完直接硬断电云机，差点毁掉全部现场；
- 有人把模型自己生成的答案不加审核地喂回去，结果模型学会了“自问自答”（答完一句就接着编 `Human:` 自己跟自己聊天）；
- 有人看到 `eval_loss` 暴降 70% 就以为模型学成了，结果一考试：音名认对 80%，频率数值全错，加减法一道不对；
- 还有人训练到第 6 步才去“演练中途杀进程”，因为日志每 10 步才写一次盘，前 5 步在磁盘上根本看不见，杀了个寂寞。

所以，**请把“麻烦”当成安全带**。航天员上天才几个小时，地面模拟器要练上千小时；我们训练模型也一样，准备和演习做足了，正式开炉就是点一下按钮的事。

---

# 第一篇 · 零基础入门：概念、云机与工具准备

## 第 1 章 大白话讲清模型训练

### 1.1 模型权重是什么？

你可以把一个大模型想象成一个**有很多旋钮的巨型机器**。这些旋钮的位置（一堆数字）就叫做**权重（Weights）**。

- 我们下载的开源底座（比如 Qwen2.5-Omni-7B、SmolVLM-500M），就是别人已经调好了大部分旋钮的机器。
- **训练模型**，就是让机器做题，做错了就轻轻转动一下旋钮，让下次答对的概率高一点。
- **EVA 的目标**：不是天天换一台新机器，而是**认同一台机器，持续转动它的旋钮，让它一点一点长大**。

### 1.2 什么是 LoRA 微调？为什么不直接全参数训练？

一个 7B（70 亿参数）的模型，如果所有旋钮一起调（全参数训练）：

- 需要极其庞大的显存（通常要好几张专业显卡）；
- 很容易把原来已经学会的东西“扭乱”（灾难性遗忘）。

**LoRA（Low-Rank Adaptation，低秩适配）** 就像是**在机器外面接了一块小电路板**：

- 原来的大机器（底座基底）**冻结不动**；
- 我们只训练这块小电路板（通常只有几百万到一千多万个参数，占原模型的 1%~3%）；
- 训练完得到一个叫 `adapter`（适配器）的小文件夹（几十 MB 到一百多 MB）。
- 下次接着训练，就把上次的 `adapter` 插上去继续调（这叫**热启动**）。

> **手册提醒**：用了 LoRA 就必须老老实实写“LoRA 微调”，**不能吹成“全参数训练”**。同时，视觉、语言、音频各层默认都要接上 LoRA，投影层（connector/merger）要放进 `modules_to_save` 才真的会训练——否则就会出现“只练嘴、不练眼”的事故。

### 1.3 Token、Loss 与过拟合

- **Token（词元）**：模型读文字不是按“字”读的，而是切成一小块一小块的 token。中文大约 1 个字 ≈ 1~1.5 个 token，英文一个单词 ≈ 1~2 个 token。图片也会被切成很多小块（视觉 token）。
- **Loss（损失值）**：模型每答一次题，我们给它的“误差打分”。**分数越低，说明它给出的答案越接近标准答案**。
- **评估损失（eval_loss）**：在**没见过的考试题**上算的 loss。我们真正关心的是这个分数有没有下降。
- **过拟合（死记硬背）**：如果训练题太少，却让模型反复做好几遍（比如只有 300 条题，却让它做 7 遍半），它会把答案背下来，但换个数字就不会了。表现就是：训练 loss 很低，一考新题就砸锅。

### 1.4 我们要把 EVA 培养成什么样？

1. **不问不答，答完即止**：模型自己不会凭空运转，外界给它问题，它才作答；答完就停，绝不自己编一个 `Human:` 接着自问自答。**我们绝不通过修改解码器参数来掩盖这个问题，而是靠训练和判错根治。**
2. **状态记忆（不是全文搜索）**：给它一个当前状态和本拍事件，它能按规则推出下一状态（`S_t + 事件 → S_{t+1}`），记住该记的，忘掉该忘的，没记录的绝不瞎编。
3. **递归思考**：先给一版答案 → 用真实执行或规则判对错 → 读回反馈 → 修正答案 → 对了就停，最多循环 `T_max` 次兜底。
   - **诚实边界**：目前我们已经跑通的是“外部反馈修正”和“文本状态转移”；模型**内部的共享权重递归核**还没有实现，任何时候都不能吹牛说已经实现。
4. **自动爬梯**：先上小学题（一位数加减、单音识别），毕业达标再上中学题（两位数、多拍状态），最后上大学题。

---

## 第 2 章 硬件与云机准备

### 2.1 没有显卡能学吗？——能！

- **本机 CPU（零成本练手）**：适合跑 500M 左右的小模型（如 SmolVLM-500M-Instruct）做 1~80 步的小样训练、判错器测试、备料、去污染和三次演习。一台 12 核 CPU、16GB 内存的普通电脑就够。
- **云端 GPU（正式开炉）**：当需要训练 7B（70 亿参数）多模态大模型时，再租云显卡。

### 2.2 云显卡怎么选？（以 AutoDL 为例）

| 卡型 | 显存 | 参考单价（以控制台为准） | 适合干什么 |
|---|---|---|---|
| RTX 4090 / 5090 | 24GB / 32GB | ¥2~3 / 小时 | 私活接单、小模型 LoRA、推理测试 |
| A800-80GB | 80GB | ¥5~6 / 小时 | 7B 全模态训练主力、重活 |
| RTX PRO 6000 | 96GB | ¥6.5 / 小时左右 | 大水漫灌主炉、大批量全模态训练 |

**省钱铁律**：
1. **一台卡没吃满前，绝不开第二台云机**！很多人以为多开一台能加快进度，结果两台都在等数据，白白双倍烧钱。
2. **分清“无卡模式”和“有卡模式”**：
   - **无卡模式**（约 ¥0.1 / 小时）：没有 GPU，只有 CPU 和硬盘。专门用来**下载大文件、解压、清洗数据、跑三演干跑**。下载几个 GB 的模型时，千万不要开着昂贵的有卡模式干等！
   - **有卡模式**：只在正式训练、跑 GPU 评估时开启。
3. **分清“关机不释放”和“释放”**：
   - **关机不释放**：机器停了，不再收 GPU 钱，但**数据盘还要收少量保管费**（一般几毛钱一天），数据保留 15 天，下次开机接着用。
   - **释放**：机器和数据**全部删除，不可恢复**！只有确认数据已经全部拉回本地并验钉无误、且永远不再使用时，才准点释放。

### 2.3 AutoDL 开机的完整步骤

1. 登录 AutoDL 控制台 → 进入「容器实例」。
2. 点「租用新实例」→ 选地区（如西北 B 区）→ 选 1 张目标显卡 → 选镜像（推荐官方 PyTorch 2.x + Python 3.10/3.12 + CUDA 12.x 镜像）。
3. 数据盘建议 ≥100GB（模型底座约 20GB，数据集与权重快照还要留几倍空间）。
4. 创建后，在实例列表找到你的机器：
   - 看「SSH 登录」：复制登录指令（形如 `ssh -p 39757 root@connect.xxx.seetacloud.com`）和密码。
   - 需要下载大文件时，先点「更多 → 无卡模式开机」；正式训练再切回有卡开机。
5. **用完立即在控制台点「关机」**！不要只在终端里退出 SSH——退出 SSH 只是关了你的窗口，**云机还在照常扣钱**！

---

## 第 3 章 软件与终端准备（Windows 手把手）

### 3.1 安装 Python 与 Git Bash

1. **安装 Python**：推荐 Python 3.10~3.12（本项目本机实测环境为 Python 3.14t + torch 2.15.0+cpu，云机为 Miniconda Python 3.12）。
   - 安装时**务必勾选「Add python.exe to PATH」**。
   - 装完后，按 `Win + R` 输入 `cmd` 打开命令行，输入：
     ```bash
     py -3 --version
     ```
     看到 `Python 3.x.x` 字样即成功。如果提示“不是内部或外部命令”，说明 PATH 没配好，重新运行安装包选「Modify → 勾选 Add to PATH」。
2. **安装 Git Bash**：从 git-scm.com 下载安装 Git。装好后，在文件夹空白处右键选择「Git Bash Here」，就能使用本书所有 Linux 风格的命令（`ls`、`cp`、`grep`、`sha256sum` 等）。

### 3.2 配置 pip 镜像与安装依赖

国内直接连 PyPI 官方源很慢，先换成华为云镜像。在 Git Bash 中逐行执行：

```bash
py -3 -m pip config set global.index-url https://repo.huaweicloud.com/repository/pypi/simple
py -3 -m pip install --upgrade pip
```

**安装训练所需依赖**（云机镜像若已自带 torch，可跳过 torch 一行）：

```bash
# 本机纯 CPU 版 PyTorch（有 NVIDIA 显卡的机器请按 PyTorch 官网命令装 CUDA 版）
py -3 -m pip install torch --index-url https://download.pytorch.org/whl/cpu

# 训练与多模态核心库（注意 transformers 钉在 4.56.2，避开 5.x 的联网验签墙）
py -3 -m pip install "transformers==4.56.2" peft safetensors accelerate
py -3 -m pip install numpy Pillow pyarrow soundfile librosa modelscope
```

**验证安装（全链 import 一口通）**：

```bash
export PYTHONUTF8=1
py -3 -c "import torch, transformers, peft, pyarrow, PIL, numpy; print('torch:', torch.__version__, 'cuda:', torch.cuda.is_available())"
```

看到打印出版本号且没有红色报错，环境就准备好了。

### 3.3 连接云机 SSH 的安全规矩

1. **密码绝不写进脚本、配置文件或代码里**！只在终端提示 `password:` 时手动输入（输入时屏幕不显示字符，这是正常的，输完按回车），或者在自动化脚本中通过**内存环境变量 `SSH_ASKPASS`** 临时传入，用完立即删除。
2. **自动化执行远端命令时，必须加 `-n` 参数**：
   ```bash
   ssh -n -p <端口> root@<主机地址> "命令"
   ```
   为什么？因为不加 `-n`，远端命令会抢走你本地终端的输入流，导致后续命令莫名失效。
3. **远端先声明 Python 路径**：AutoDL 的 conda 环境通常在 `/root/miniconda3/bin`，非交互 SSH 不会自动加载 `.bashrc`，所以远端命令开头加上：
   ```bash
   export PATH=/root/miniconda3/bin:$PATH
   ```
4. **绝不使用 `pkill -f`**！它会按命令行模糊匹配杀进程，一不小心就把你自己的 SSH 连接或正在下载的进程一起杀掉。

---

## 第 4 章 项目目录、受控文件与双钉

### 4.1 工作目录铁律

- 本项目所有代码与产出都放在 `C:\Users\ab198\Desktop\EVA001`。
- **绝对不要改动 `C:\Users\ab198\Desktop\复归试验2`**，那是另一条线的受控目录。
- 所有临时测试、演练输出、日志统一写到 `EVA001\logs\` 下的子目录中。

### 4.2 关键文件地图（先混个脸熟，后面逐章细讲）

| 文件名 | 它是干什么的 |
|---|---|
| `eva_lora_train_v25.py` | **训练器**：读数据、挂 LoRA、训练、算评估 loss、生成前后对比、出报告 |
| `连续主炉_v2.py` | **连续主控**：自动备料、建纯血统考尺、连续开多炉、晋级判定、预算看门狗与熔断 |
| `judge_protocol.py` | **格式判错器**：专抓空答、口癖（`Human:`）、控制符、半截句、坏 JSON |
| `gold_pipeline.py` | **金标状态机**：36 条密钥筛＋真执行/真核峰/真重算/凭证核验，决定每条料去哪本账 |
| `corpus_secrets.py` | 薅自 `corpus-ops` 的 36 条密钥正则库（纯标准库） |
| `music_synth.py` | 公式真值乐理频谱合成器（生成带 Hz 刻度的频谱图） |
| `课程爬梯_v2.py` / `递归工作状态_v2.py` / `递归工作状态_v3.py` | 分阶课程生成、升档真重算、多轮真反馈修正、刹车、状态压缩、验算报数、近重复泄题闸 |
| `同频共振生长核_v1.py` | **同频共振生长核**：契约底冻结零变化＋上部 8 层全参数真共振＋错误事件权重＋停/续 6/6 |
| `冻结考卷.py` / `冻结递归考卷.py` | 独立考卷生成器（**训练代码严禁读取它们生成的考卷**） |
| `上机三演_1214.py` | **上机前三次演习执行器**：干跑十二项＋同料三遍一致＋真杀恢复续跑 |
| `薅羊毛_分格备料池_1214.py` | 一键归集本机 COCO-CN 人工标、开放教科书、算术/状态/乐理，编译分格备料池索引 |
| `归档_已被吸收旧件_20261214/` | 10 份已被吸收/取代的旧脚本（只移不删，附《归档清单_20261214.md》，现役管线零引用） |
| `每炉错题本模板_1214.md` | 每炉/每演复制填写的错题本母版 |

### 4.3 什么是“双钉”？为什么要算 SHA-256？

SHA-256 就像文件的“指纹”：文件内容改一个字节，指纹就完全不同。
本项目统一使用**双钉**：

- **源钉** = `sha256(文件原始字节)[:16]`（取前 16 位十六进制）
- **抽件钉** = `sha256(文件原始字节 + 换行符\n)[:16]`（防止跨系统换行符差异导致对不上账）

**在 Git Bash 中计算任意文件的双钉**：

```bash
py -3 -c "
import hashlib, sys
from pathlib import Path
p = Path('eva_lora_train_v25.py')
b = p.read_bytes()
print('字节数:', len(b))
print('源钉:', hashlib.sha256(b).hexdigest()[:16])
print('抽件钉:', hashlib.sha256(b + b'\n').hexdigest()[:16])
"
```

**版本纪律**：
- 任何文件修改后，钉就会变，必须升版本号（如 `v1.0 → v1.1`），**绝不覆盖旧文件**。
- 每次交付压缩包，必须逐件检查：文件大小 >0、无路径穿越（`..`）、ZIP CRC 校验通过，并附《对版清单》。

---

# 第二篇 · 动手第一课：15 分钟在本机跑通第一次真训练

> **本篇目标**：不花一分钱云费，用本机 CPU 和真实的 SmolVLM-500M 模型，亲手完成“备料 → 训练 → 看报告 → 对话测试”的完整闭环。只有亲手跑通这一遍，后面上云开 7B 大炉时你才知道每一步在干什么。

## 第 5 章 准备你的第一个训练集

### 5.1 训练数据长什么样？（JSONL 逐行讲解）

我们的训练器读取的是 **JSONL 文件**（后缀 `.jsonl`）。它的规矩非常简单：**一行就是一道题，每行是一个合法的 JSON 对象**。

一条最标准的图文样本长这样：

```json
{"id": "demo_001", "img": "specs/spec_000.png", "question": "请读出这张频谱图中的音名与频率。", "text": "图中峰值对应C3(130.8Hz)。", "license": "Math-Synth-Zero", "source": "乐理刻度"}
```

一条纯文本算术样本长这样：

```json
{"id": "arith_001", "question": "计算 3 + 5，只输出整数结果。", "text": "8", "license": "Math-Synth-Zero", "source": "确定性算术"}
```

**逐字段解释（新手必须搞懂）**：

| 字段 | 必填？ | 含义与注意事项 |
|---|---|---|
| `id` | 建议必填 | 这道题的唯一编号。考卷去重、错题追踪全靠它，同一文件内不能重复 |
| `question` | 必填 | **外界给模型的问题**。想让模型“给问才答”，就必须有明确的问题 |
| `text` | 必填 | **标准答案（目标）**。训练时模型学习的就是在读完问题后，逐字生成这段 `text` |
| `img` | 图文题必填 | 图片路径。可以是绝对路径，也可以是**相对于这个 `.jsonl` 文件所在目录**的相对路径 |
| `audio` | 语音题必填 | 音频路径（`.wav/.mp3/.flac`），训练器会统一转成 16kHz 单声道 |
| `license` | 金标必填 | 许可来源（如 `PublicDomain`、`CC-BY-4.0`、`Math-Synth-Zero`）。没有许可的料不能入金标 |
| `source` | 金标必填 | 来源名称（如 `coco-cn-official`、`人间词话`）。金标闸按它路由到不同的核验器 |

> **千万不要犯的错**：不要把多行 JSON  pretty-print（带换行缩进）写进 `.jsonl`，那样一行就不是一个完整 JSON 了，训练器会解析报错。用 Python 的 `json.dumps(obj, ensure_ascii=False)` 生成最稳妥。

### 5.2 动手生成第一个小数据集

首先确认本机有 SmolVLM-500M 模型。如果你还没有，用 ModelScope 一行命令下载到本地（约 1GB，免费）：

```bash
export PYTHONUTF8=1
py -3 -c "
from modelscope import snapshot_download
p = snapshot_download('HuggingFaceTB/SmolVLM-500M-Instruct', cache_dir='E:/ms_models/smol_cache')
print('模型已下载到:', p)
"
```

> 如果你本机已经有缓存（例如 `E:/ms_models/smol_cache/models--HuggingFaceTB--SmolVLM-500M-Instruct/snapshots/753c1752...`），直接把下面的 `MODEL_ROOT` 改成你的快照路径即可，无需重复下载。

接下来，我们在 `EVA001` 目录下新建一个脚本 `my_first_data.py`，生成 24 张带刻度的乐理频谱图，并切分训练集和考卷：

```python
# my_first_data.py · 生成第一份图文训练集与考卷
import json
from pathlib import Path
from music_synth import 合成刻度乐理

out = Path("logs/my_first_run")
out.mkdir(parents=True, exist_ok=True)

# 1. 生成 24 张单音频谱图（C3~B4，公式真值）
谱 = 合成刻度乐理(out / "specs")[:24]

# 2. 前 20 张当训练题，最后 4 张留作考试题（训练时绝不让模型看）
with open(out / "train.jsonl", "w", encoding="utf-8") as f:
    for d in 谱[:20]:
        d2 = {**d, "img": f"specs/{Path(d['img']).name}",
              "license": "Math-Synth-Zero", "source": "乐理刻度"}
        f.write(json.dumps(d2, ensure_ascii=False) + "\n")

with open(out / "eval.jsonl", "w", encoding="utf-8") as f:
    for d in 谱[20:]:
        d2 = {**d, "img": f"specs/{Path(d['img']).name}",
              "license": "Math-Synth-Zero", "source": "乐理刻度"}
        f.write(json.dumps(d2, ensure_ascii=False) + "\n")

print("训练题 20 条 ->", out / "train.jsonl")
print("考试题 4 条  ->", out / "eval.jsonl")
```

在 Git Bash 中运行：

```bash
cd /c/Users/ab198/Desktop/EVA001
export PYTHONUTF8=1
py -3 my_first_data.py
```

看到输出“训练题 20 条 / 考试题 4 条”，并且 `logs/my_first_run/specs/` 里出现了 24 张 `.png` 图片，备料就完成了。

---

## 第 6 章 启动第一次 LoRA 训练（含 CPU 防 OOM 关键设置）

### 6.1 为什么直接敲命令可能会内存爆掉？

如果你直接运行 `py -3 eva_lora_train_v25.py --arch smol ...`，在纯 CPU、16GB 内存的电脑上，很可能会看到：

```text
RuntimeError: [enforce fail at alloc_cpu.cpp:117] data. DefaultCPUAllocator: not enough memory
```

**原因（12-14 真实踩坑）**：SmolVLM 的图像处理器默认配置是 `longest_edge=2048` 并且 `do_image_splitting=True`。哪怕你给它一张 720×320 的小图，它也会先把图放大到 2048 边长，再切成 5 块 512×512 的大图，**1 张图变成 5120 个视觉 token**，批大小为 2 时内存直接爆表！

**正确做法**：在不改动训练器源码的前提下，写一个启动脚本 `my_first_train.py`，在进程内把图像处理器改成**单块 256×256、不切块**（每张图只有 144 个视觉 token，内存降到 2GB 左右）。

### 6.2 完整可运行的首训脚本

在 `EVA001` 下新建 `my_first_train.py`：

```python
# my_first_train.py · 本机 CPU 第一次 LoRA 训练启动器
import os
import sys

os.environ["HF_HUB_OFFLINE"] = "1"   # 强制离线，不偷偷联网
os.environ["PYTHONUTF8"] = "1"

import eva_lora_train_v25 as T

# 1. 把本机 SmolVLM-500M 快照路径填在这里
MODEL_ROOT = r"E:/ms_models/smol_cache/models--HuggingFaceTB--SmolVLM-500M-Instruct/snapshots/753c1752602b5e739af7a7fa6947a635051897a3"

# 2. 保存原来的处理器加载函数，包一层 CPU 防 OOM 设置
_原载处理器 = T.载处理器

def 载CPU处理器(模型根: str):
    p = _原载处理器(模型根)
    p.image_processor.size = {"longest_edge": 256}        # 单块最长边 256
    p.image_processor.max_image_size = {"longest_edge": 512}
    p.image_processor.do_image_splitting = False         # 关键：不切块！
    return p

T.载处理器 = 载CPU处理器

# 3. 组装训练参数（workers=0 表示单进程，让上面的处理器设置在主进程生效）
sys.argv = [
    "train",
    "--arch", "smol",                 # 模型架构：SmolVLM
    "--model-path", MODEL_ROOT,       # 底座模型目录
    "--jpgs", "logs/my_first_run/specs",
    "--jsonl", "logs/my_first_run/train.jsonl",
    "--eval-file", "logs/my_first_run/eval.jsonl",
    "--out", "logs/my_first_run/out_v1",  # 输出目录（必须是不存在的新目录！）
    "--steps", "10",                  # 第一次试手只训 10 步
    "--batch", "1",                   # 每步 1 张图（CPU 省内存）
    "--accum", "1",
    "--lr", "2e-4",                   # 学习率：每次旋钮转多大
    "--lora-r", "16",                 # LoRA 小电路板的秩（容量）
    "--workers", "0",
    "--max-side", "256",
    "--eval-n", "2",                  # 训前训后各抽 2 条生成答案看看
    "--eval-batch", "1",
    "--seed", "42",                   # 固定随机种子，保证可复现
    "--device", "cpu",
]

rc = T.主()
print("训练返回码:", rc)
```

在 Git Bash 中运行：

```bash
cd /c/Users/ab198/Desktop/EVA001
export PYTHONUTF8=1
py -3 my_first_train.py 2>&1 | tee logs/my_first_run/console.log
```

> **注意**：`logs/my_first_run/out_v1` 必须是一个**全新的、不存在的目录**！如果已经存在且非空，训练器会为了保护旧证据直接返回 `rc=2` 拒绝覆盖。想再跑一次，请把目录名改成 `out_v2`。

### 6.3 逐行看懂控制台输出

跑的过程中，你会看到类似下面的输出（以下为本项目真实运行日志节选）：

```text
[train] v2.5.0 arch=smol device=cpu 训练 20 验证 4 模态={'图': 20, '音': 0, '纯文': 0} steps=10 batch=1x1 workers=0 prefetch=3 评估钉=8eddb7e423730ee8 样本顺序钉=...
[train] 参数清单 {"lora_视觉": 1179648, "lora_语言": 3276800, "lora_音频": 0, "lora_其他": 0, "投影全量可训": 11796480, "冻结基底": 507482304, "总可训": 16252928}｜投影层=['model.connector']｜加载 2.1s
[eval_before] {"eval_loss": 2.458133, "eval_tokens": 249, "eval_samples": 4, "evaluated_ids": [...], "eval_batch": 1}
[前测0] 真:这是一张单音频谱图，横轴为频率（Hz）。图中峰值对应G4(392.0Hz)。只有 | 模:The image shows a spectrogram, which is a visual representation of sound or audio data...
[step 1/10] loss=2.4635｜0.21图/s｜累计 5.0s
[step 10/10] loss=1.3250｜0.21图/s｜累计 45.2s
[eval_after] {"eval_loss": 1.523100, "eval_tokens": 249, "eval_samples": 4, "evaluated_ids": [...], "eval_batch": 1}
TRAIN_RC=0（train_loss 2.4635→1.3250｜eval_loss 2.458133→1.523100｜训练 45.2s｜GPU稳态 {'采样数': 0, 'warmup_s': 30.0}）
```

**每一行的意思**：

1. **`参数清单`**：看清楚！`冻结基底` 有 5.07 亿个参数没动，`总可训` 只有 1625 万个（其中视觉 LoRA 118 万、语言 LoRA 328 万、投影层全量 1180 万）。这证明我们没动底座，只练了 LoRA 和投影层。
2. **`eval_before`**：还没训练时，模型在 4 道没见过的考题上的损失是 `2.458133`。同时打印了 `[前测0]`：标准答案是中文音名频率，模型却只会说英文套话 `"The image shows a spectrogram..."`。
3. **`[step X/10] loss=...`**：每一步的训练损失。注意： batch=1 时，不同题目的文字长度不同，loss 上下跳动是正常的（比如长句子 loss 高，短数字 loss 低），看整体趋势即可。
4. **`eval_after`**：训练 10 步后，**同样那 4 道考题**（`evaluated_ids` 完全相同）的损失降到了 `1.5231`。说明模型确实往标准答案的方向靠了。
5. **`TRAIN_RC=0`**：返回码 0，表示训练正常完成！

---

## 第 7 章 读懂训练产物与第一次对话测试

### 7.1 输出目录里都有什么？

打开 `logs/my_first_run/out_v1/`，你会看到：

| 文件/目录 | 作用 | 新手怎么看 |
|---|---|---|
| `adapter/` | **训练好的 LoRA 权重**（`adapter_model.safetensors` + 配置 + tokenizer） | 这就是你的劳动成果！几十 MB，保存好 |
| `train_report.json` | **总报告**：参数量、评估前后对比、口癖统计、原始生成记录 | 每次出炉必看 |
| `history.jsonl` | **逐步训练账**：每一步的 loss、梯度范数 `grad_norm`、速度、UTC 时间 | 查训练是否平稳、是否中途断掉 |
| `sample_order.jsonl` | **样本顺序账**：每一步实际喂了哪些 `id` | 做 A/B 对照、查重复喂料时用 |
| `decontamination_report.json` | **去污染报告**：训练集与考卷排除了哪些交集 | `train_eval_overlap` 必须为 0 |
| `gpu_series.jsonl` | GPU 利用率采样（CPU 训练时为空） | 上云后看显卡有没有吃满 |

### 7.2 加载你训好的 adapter 问它一个问题

新建 `my_first_chat.py`，把底座和你的 `adapter` 组装起来，让模型描述一张它**没见过的**频谱图：

```python
# my_first_chat.py · 加载自己训练的 LoRA 权重做测试
import os
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["PYTHONUTF8"] = "1"
import torch
from transformers import AutoProcessor, SmolVLMForConditionalGeneration
from peft import PeftModel
from PIL import Image
from 本地对照试验_1214 import 载CPU处理器, MODEL_ROOT

adapter = r"logs/my_first_run/out_v1/adapter"
proc = 载CPU处理器(MODEL_ROOT)
base = SmolVLMForConditionalGeneration.from_pretrained(MODEL_ROOT, dtype=torch.float32)
model = PeftModel.from_pretrained(base, adapter, is_trainable=False)
model.eval()
model.config.use_cache = True

img = Image.open(r"logs/my_first_run/specs/spec_021.png").convert("RGB")
问 = "请读出这张频谱图中的音名与频率，并说明音程或和弦性质及协和特征。"
msgs = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": 问}]}]
prompt = proc.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
inp = proc(text=[prompt], images=[img], return_tensors="pt")

with torch.no_grad():
    out = model.generate(**inp, max_new_tokens=80, do_sample=False)
print("模型完整原始回答：")
print(proc.batch_decode(out[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)[0])
```

### 7.3 为什么 10 步之后，它还是可能答错数字？

如果你只训了 10 步，很可能看到模型已经学会了中文句式（比如 `"这是一张音程频谱图，横轴为频率（Hz）..."`），但**频率数字还是瞎编的**。

**千万不要慌，也不要因此觉得训练没用**！这正是本手册反复强调的核心规律：

> **小步数训练先学会的是“说话格式和答题腔调”，精确读数、多位算术需要更多样本、分阶课程和足够的步数。而 `eval_loss` 下降只能说明“更接近标准答案的分布”，不能证明“已经答对”。**

至于怎么科学地判断“真会”还是“装会”，请在第四篇（第 12～14 章）学习判错器与纯血统考卷。

---

# 第三篇 · 数据工程：从“有什么喂什么”到“分格备料池”

> **本篇目标**：学会找料、验料、筛料、分账。明白“大水漫灌不用全是好料，对的错的都能进；但金标必须严格”，并亲手建起一个分科分格的备料池。

## 第 8 章 数据的来源、许可与验钉

### 8.1 好料从哪来？（按可信度排序）

| 来源类型 | 例子 | 可信度与用法 | 注意事项 |
|---|---|---|---|
| **确定性公式/规则自造** | 加减法、状态转移 `S-T+P`、十二平均律频谱图 | **最高**：答案可以 100% 重算验证 | 训练参数与考卷参数必须错开，防同源泄题 |
| **公版书籍（Public Domain）** | 《诗经》《论语》《道德经》《人间词话》 | **高**：原文逐字核对即可作背诵/复述金标 | 必须核对原文，不能凭记忆写错别字 |
| **官方人工标注数据集** | COCO-CN 人工中文描述、CommonVoice 官方转写 | **高**：官方人工真值，可作 `official_external` | 严格区分 train / val 划分，val 绝不入训 |
| **开放版权教科书** | Open Music Theory v2（CC BY-SA 4.0）、Intro to Art | **中高**：可作原文参考；翻译成中文后须师审 | 遵守署名与相同方式共享（SA）条款；NC（禁商用）不碰 |
| **竞赛通过代码** | IBM Project CodeNet（`status=Accepted`） | **中高**：通过了题目测试，但可能有密钥/重复/偏科 | 必须过密钥筛与去重；C++/Python 占大头，注意六层配额 |
| **网络图片 alt-text** | LAION 中文图文对 | **低（仅作候选）**：网页 alt 属性经常与图无关 | 只能进 `quarantine_unreviewed`，未经异族师审/人工终审不得当金标 |
| **模型自己生成的答案** | 让 Omni-7B 看图写描述 | **最低（自产未审标）** | **严禁直接回灌当金标**！否则就是自己出题、自己答、自己判卷 |

### 8.2 本机现成羊毛：先查硬盘再下载

12-14 薅羊毛时发现，本机 `E:\ms_models\datasets\` 里早就躺着大量没利用起来的宝贝：

- **COCO-CN**：13,593 张 train 图＋6,748 张 val 图，配官方 `imageid.human-written-caption.txt`（22,218 句人工中文描述），100% 配对成功，直接产出 **14,853 条图文金标**和 **7,307 条禁训考尺**。
- **开放教科书三本**：`E:\ms_models\datasets\books\` 下的 `OMT2_Open_Music_Theory_v2.pdf` 等三本 CC-BY 教科书。

**拿到任何数据集，第一件事是对官方清单验 SHA-256**：

```bash
cd /e/ms_models/datasets/books
sha256sum -c SHA256SUMS
```

看到每一行后面都是 `OK`，才证明文件在下载/拷贝过程中没有损坏或被掉包。

### 8.3 许可红线（法律与合规底线）

1. **红灯不碰**：明确禁止商用的数据集（如 CC BY-NC 4.0 的 MUGE，若与商用目标冲突，立即隔离）、来路不明的盗版书、含个人隐私的信息。
2. **黄灯未裁不碰**：许可不明的数据，先登记来源与链接，等总司令或评审裁定后再用。
3. **两笔账分开记**：比如 LAION 数据集元数据是 CC-BY-4.0，但**底层网页图片的版权并未核实**，而且 **alt-text 语义是否准确也未审**。这两件事必须分开写进台账，不能混为一谈。

---

## 第 9 章 数据清洗：密钥防线、去重与坏件预检

### 9.1 第一道防线：36 条密钥正则机筛

代码和网页文本里经常夹着作者不小心上传的 API Key、私钥、密码。如果把这些喂给模型，模型不仅学会了泄密，还会污染你的云账号安全！

我们直接薅用了 `corpus-ops` 项目的 `corpusops/secrets.py`（原字节未改，保存为 `corpus_secrets.py`），它用 **36 条纯标准库正则**覆盖：私钥块、AWS Key、GitHub Token、OpenAI Key、JWT、URL 内嵌密码、`api_key="..."` 字面量赋值等。

**它有两条非常专业的设计**：
1. **命中即整件丢弃（`drop_file`）**：不截断、不打码、不改写。
2. **只记规则 ID，绝不记录密钥原文**：日志里只写 `aws-access-key-id`，防止日志二次泄密。
3. **文档占位符豁免**：像 `api_key = "your_api_key_here"`、`${TOKEN}`、`<secret>` 这种教程里的假占位符，不会误杀。

**手动测试一条文本是否含密钥**：

```bash
py -3 -c "
from corpus_secrets import scan
print('真key:', scan('aws_key = \"AKIA1234567890ABCDEF\"'))
print('占位符:', scan('api_key = \"your_api_key_here\"'))
"
# 预期输出：真key: ['aws-access-key-id'] ；占位符: []
```

### 9.2 第二道防线：精确去重与近重复去重

- **精确去重（SHA-256）**：对文件/文本原始字节算 SHA-256，完全一样的只保留第一份（first-occurrence-wins）。
- **近重复去重（3-gram Jaccard）**：把文字规范化（去标点、空格、转小写）后，按每 3 个字切成一组（如 `abcdef` → `{abc, bcd, cde, def}`），计算两个集合的交集除以并集：
  - **Jaccard > 0.45** 即判为疑似近重复，拦下待审！
  - **真实案例**：12-14 发现训练题“查询 `api_secret` 字段，若未记录请说明”与考卷题“查询 `api_key` 字段，若未记录请说明”只差一个单词，逐字比对没抓到，3-gram 闸一算 Jaccard = 0.485，当场拦下！

### 9.3 第三道防线：坏图、坏音与样本断言

- **坏图预检**：用 PIL 打开并 `verify()`，损坏或截断的图片直接隔离，不让它混进训练批。
- **样本 token 断言**：任何样本编码后，**有效监督 token 数必须 > 1**（只有 1 个 token 的样本没有预测目标，算 loss 会得到 `NaN`）。
- **路径检查**：相对路径以 `.jsonl` 所在目录为基准解析，防止 `flood/flood/...` 双拼。

---

## 第 10 章 金标状态机：每条料的去向谁说了算？

### 10.1 四个去向，对号入座

在 `gold_pipeline.py`（`gold-pipe-2.0.2`）里，每条料调用 `分流样本(item)` 后，只会得到四种结果之一：

| 返回状态 | 含义 | 能进正训目标吗？ |
|---|---|---|
| `train_gold` | 过了格式关，且通过了官方/师审/人工/真执行/规则重算之一的严格核验 | **能** |
| `error_book` | 格式失败（口癖/越界/半截/坏JSON），或语义答错（stdout不符/核峰失败/重算不符） | **不能**（只进错题账，或错答放输入侧做修正对） |
| `quarantine_unreviewed` | 格式没问题，但缺乏独立审核证据（如自写概念卡、Omni 自产标、未审 alt-text） | **不能**（先隔离，等补证据） |
| `reject` | 缺来源/许可/钉、命中密钥、被标记污染、自写卡冒挂官方源 | **不能**（拒收并记原因） |

### 10.2 动手试试：让金标闸现场判 4 条料

在 Git Bash 运行下面这段代码，亲眼看看闸口怎么工作：

```bash
py -3 -c "
import json
from gold_pipeline import 分流样本, _钉

样本 = [
    # 1. 代码输出答对了（受信夹具真跑 stdout=4）
    {'id': 's1', 'question': '运行代码：\n\`\`\`python\nprint(2+2)\n\`\`\`', 'text': '输出 4',
     'license': 'MIT', 'source': '代码·PY', 'trusted_fixture': True},
    # 2. 代码能跑但答案错了（输出5）
    {'id': 's2', 'question': '运行代码：\n\`\`\`python\nprint(2+2)\n\`\`\`', 'text': '输出 5',
     'license': 'MIT', 'source': '代码·PY', 'trusted_fixture': True},
    # 3. 自写概念卡冒充官方源
    {'id': 's3', 'question': '家语规则？', 'text': '我自己编的规则', 'license': 'EVA-Original',
     'source': '家语', 'gold_type': 'official_external', 'official_id': 'concept-card'},
    # 4. 自问自答口癖（哪怕挂着LAION官方名也没用）
    {'id': 's4', 'question': '描述图片', 'text': '一只猫。\nHuman: 什么猫', 'license': 'CC-BY-4.0',
     'source': 'LAION'},
]
for s in 样本:
    st, rec = 分流样本(s)
    print(s['id'], '->', st, '| 证据类:', rec['evidence_class'], '| 错误码:', rec['error_codes'])
"
```

**预期输出**：
```text
s1 -> train_gold | 证据类: execution_verified | 错误码: []
s2 -> error_book | 证据类: error_book | 错误码: ['SEMANTIC_WRONG']
s3 -> reject | 证据类: rejected | 错误码: ['UNTRUSTED_OFFICIAL_CLAIM']
s4 -> error_book | 证据类: error_book | 错误码: ['SELF_TALK']
```

### 10.3 五类金标凭证怎么准备？（自报一律无效）

1. **`official_external`（外部官方真值）**：必须在 `受信官方源` 注册表里，且带 `official_version`、`source_uri`、`target_pin == _钉(答)`。
   - *注意*：COCO-CN 已注册为 `coco-cn-official`（`v1.1-20180912-human-written`）；LAION 即便挂官方名，若没有 `alt_text_semantic_status in ("teacher_verified", "human_verified")`，也一律进隔离。
2. **`human_pass`（人工终审）**：必须有 `reviewer`（谁审的）、`reviewed_at`（什么时候审的）、`review_record_id`（审核记录编号）、`target_pin`。
3. **`independent_teacher_pass`（异族师审）**：必须同时有 `generator_id` 和 `teacher_id`，且 **`generator_family != teacher_family`**（不能让 Qwen 审 Qwen 冒充异族独立审核！），外加 `teacher_version`、`raw_verdict="pass"`、`target_pin` 和 `evidence_pin`。
4. **`execution_verified`（真执行验过）**：必须有 `safe-exec-*` 执行器版本、`rc=0`、`input_pin`、`stdout_pin`、`target_pin`；如果带了 `rerun_code`，金标闸会**当场再跑一遍**，跑不过直接进错题本。
5. **`synthetic_rule_verified`（确定性规则重算）**：必须带 `rule_id`（如 `cell-tax-then-pickup-v1`、`arith-state-v1`、`music-formula-v1`、`json-state-transition-v1`），证据钉必须是 `_钉(f"{rule_id}|{问}|{答}")`，而且注册规则函数重算结果必须为真。

### 10.4 错答怎么正确利用？——“错答在输入，正解在目标”

错答不是垃圾，但不能放在 `text`（目标位）里！正确的做法是做成**修正对**：

- **question（输入）**：`需求「计算列表平均值」。上一轮候选代码：... 执行器反馈：ZeroDivisionError（真实运行报错）。请给出修正后的完整代码。`
- **text（目标）**：经过真执行断言全部通过的修正后代码。

这样，模型既见到了错误长什么样、反馈怎么读，又只学习正确的修正结果。

---

## 第 11 章 分格备料池实操：一次编译，按格取料

### 11.1 为什么要有分格备料池？

以前我们是“手头上有什么料就喂什么”，结果经常出现：
- 轮灌料原本该占 20%，实际入训只剩 4.5%（偏科）；
- 考卷拦截了近重复题，料就直接少了，没人补；
- 训练前才临时拼字符串、判来源，又慢又容易错。

**解决办法（借 Svelte 编译期静态绑定思想）**：备料时把数据分成一个个格子（Bin），逐格过闸、去重、算钉，编译成一份静态索引 `备料池索引_v1.json`。开炉时主控直接按索引和配额抽样，缺哪格补哪格。

### 11.2 一键建立你的分格备料池

在 `EVA001` 下运行：

```bash
cd /c/Users/ab198/Desktop/EVA001
export PYTHONUTF8=1
py -3 -u 薅羊毛_分格备料池_1214.py 2>&1 | tee logs/wool_harvest_console.log
```

约 16 秒后，看到 `WOOL_HARVEST_RC=0` 即成功。产物在 `logs/wool_harvest_1214/`：
- `pool/备料池索引_v1.json`：9 个格子的总目录；
- `pool/*.jsonl`：每个格子的具体料单；
- `harvest_report.json`：逐格入池数、证据链分布、泄题检查结果。

### 11.3 读懂 `备料池索引_v1.json`

每个格子都有这些关键字段：

| 字段 | 含义 |
|---|---|
| `bin_id` | 格子名，如 `算术_L1_一位数`、`图文_COCO_CN人工标_train` |
| `role` | 角色：`main_flood`（主漫灌）、`curriculum_L1`（小学课）、`heldout_forbidden`（**禁训考尺**）、`reference_unreviewed`（待审参考） |
| `count` / `raw_count` | 实际入池条数 / 原始条数 |
| `evidence_classes` | 真实证据链分布（如 `{"official_verified": 14853}`） |
| `dropped_by_gate` | 被金标闸拦下多少条、什么原因 |
| `pool_pin16` / `content_merkle_pin16` | 整个文件钉 + 逐条内容钉两两哈希归并的 Merkle 根钉（改一条料根钉就变） |
| `decontamination` | 与主考卷、递归考卷的泄题检查计数（必须为 0） |
| `quota_weight` | 建议抽样配额权重 |

### 11.4 新手补料时的两个实用教训

1. **组合数学上限**：12-14 生成一位数算术时，要求“300 条完全不重复的算式”，结果 1~9 的加减法去重后只有 126 种组合，程序死循环空转了 5 分钟！
   - **正确做法**：同一算式可以配 3 种自然问法（“计算 3+5”“3+5 等于多少”“请算出 3+5 的值”），按 `(问句, 答案)` 去重；同时**任何 `while` 生成循环都必须加迭代次数硬上限**。
2. **禁训格物理隔离**：像 `val2014`、考卷这种数据，索引里明确写 `role="heldout_forbidden"`，组炉代码必须硬性跳过，从流程上杜绝“考卷混进训练集”。

---

# 第四篇 · 判错器与考卷：给学员造一把不骗人的尺子

> **本篇目标**：学会使用和维护判错器，建立血统干净的独立考卷，并用“loss＋硬正确率＋raw 质量＋防遗忘”四轨制判断模型是否真正成长。

## 第 12 章 判错器：四层结构与 33 条自我考试

### 12.1 为什么判错器不能只靠关键词？

早期我们用关键词判分，结果出了两个笑话：
- 模型写 `"0 表示未发生"`（答非所问），因为含有关键词“0”被判对；
- 正确答案写了同义词（比如“对账”“例外门禁”），因为没命中死板的关键词被误杀。

所以，我们把判错分成了**界限分明的四层**：

| 层级 | 名称 | 管什么 | 不管什么（红线） |
|---|---|---|---|
| 第 1 层 | **规则格式判错**（`judge_protocol.py`） | 空答、过短、角色越界（`Human:`）、控制符泄漏、半截句、无意义重复、JSON 信封结构 | **绝不判语义对错**！`1+1=3` 只要格式通顺，格式层只能标 `unreviewed` |
| 第 2 层 | **独立语义审核** | 异族老师、人工、官方真值判断“答得对不对” | 同模型自答自判不算独立审核 |
| 第 3 层 | **真实执行验证** | 代码真跑看 stdout/断言、频谱图真核峰、算术真重算 | 模型自称“我运行成功了”不算证据 |
| 第 4 层 | **出厂完整 raw 判卷** | 对**完整原始生成**查口癖、泄密、停止行为 | 不能只看截取后的干净展示文本 |

### 12.2 双视图：`raw_output` 与 `display_output`

每次模型生成，必须同时保留两个版本：
- **`raw_output`**：模型一字不落的原始输出（包括后半段可能冒出来的 `<|im_end|>\nHuman: 下一题`）。
- **`display_output`**：产品展示给用户看的内容（按公开规则截取首个控制符或角色行之前的部分）。

> **为什么？** 曾经模型前测 12 条答案首句全对，但后半段全部续写 `Human...`。如果只看 `display_output`，会误以为模型已经学会了“不问不答”；只有看 `raw_output`，才知道它还在自问自答。

### 12.3 判错器自己也要先考试：33 条固定回归

每次修改 `judge_protocol.py`，都必须运行它的自我考试：

```bash
py -3 judge_protocol.py
```

**预期输出**：
```text
 "version": "judge-2.0.0",
 "total": 33,
 "false_negatives_漏放": 0,
 "false_positives_误杀": 0,
 "pass": true
}
JUDGE_SELFTEST_RC=0
```

这 33 条测试覆盖五大类：
1. **正例（必须拦截）**：`Human:` 自问自答、裸 `Human` 连发、全角 `Ｈｕｍａｎ：`、控制符 `<|im_end|>`、半截词（`值得注`）、套话拒答、空答、JSON 空对象 `{}`、数组 `[]`、错键 `{"foo":1}` 等。
2. **反例（不得误杀）**：`"大家好"`、`"C4"`、正常多行编号答案、行中正常出现 `"Humanity"`、代码块注释里的 `# Human:`、合法三键 JSON。
3. **边界例**：Windows `\r\n` 换行、行尾裸 `System`、英文连字符 `human-in-the-loop`。
4. **对抗例**：展示截断很干净但原始输出越界；语义错但格式合规（验证格式器不越权）。
5. **历史复发例**：把以前真实漏放过的坏答案原样放进去，确保永远不会再漏。

> **军规**：漏放 = 0 且误杀 = 0 才准返回 0。以后每发现一个新的漏放或误杀，都要把它加进这个回归集，永久留档。

---

## 第 13 章 教考分离与纯血统考卷

### 13.1 为什么训练代码绝对不能读考卷？

如果训练生成器读了考卷，哪怕只是“参考一下题型”，也很容易把原题或只换一两个词的近重复题混进训练集。这就等于**考试前把答案发给学员背**，考出来的分数毫无意义。

**我们的铁律**：
- `课程爬梯_v2.py`、`递归工作状态_v2.py` 等训练端代码，**严禁 import 或读取** `冻结考卷.py` / `frozen_exam.json`。
- 训练讲概念、方法和不同情境的变式；考卷用新数值、新音区、新边界、新伪代码判例。
- 只有独立的“泄题检查闸”才有权同时读训练集和考卷，做交集检查。

### 13.2 生成与检查独立考卷

```bash
py -3 冻结考卷.py         # 生成 logs/frozen_exam.json（v1.1.0，48题）
py -3 冻结递归考卷.py     # 生成 logs/frozen_recur_exam.json（代码/多拍状态/工作状态）
```

**考卷更正留痕案例（12-14）**：探针姐姐复查时发现旧考卷有两道错题，我们没有偷偷改答案，而是升版到 `frozen-exam-1.1.0`，旧成绩不继承：
1. **自然小调题**：原题面说 A 自然小调中 II–III 是“唯一的半音”，实际上 B–C（II–III）和 E–F（V–VI）**都是半音**；和声小调是把第 VII 级 G 升高半音为 G#。已更正题面与参考答案。
2. **隐伏八度题**：原题终点音程算错。已换成 `G3(55)/E4(64) → C4(60)/C5(72)`：终点相差 12 个半音（纯八度），两声部同向上行，且高声部从 64 跳到 72（小六度跳进），并配了 `recompute_hidden_octave` 真演算判分器。

### 13.3 纯血统考尺：不仅要“没背过”，还要“从没见过”

12-13 的主控虽然做到了跨炉考卷钉一致，但探针姐姐一查发现：**那 16 条 held-out 是从第二炉的训练文件 `furnace2_data/mix_train.jsonl` 里抽出来的**！父权重早就见过这些题了！

**正确的纯血统建尺法（`连续主炉_v2.py:建冻结评估`）**：
1. **全部用新源**：
   - 6 条新音区/新音程/新根音频谱（如 C5/E5/G5 单音、C4–G#4 小六度 8 半音、Bb4 根音大三和弦——训练集里都没有）；
   - 5 条公版《诗经·国风》原句；
   - 5 条独立种子 `20261214` 生成的状态转移题。
2. **三重零交集证明（`lineage_report.json`）**：自动收集 `furnace1_data/train.jsonl`、`furnace2_data/mix_train.jsonl`、历史 `auto_forge_*/*_mix.jsonl`，逐条比对 **样本 id、问答内容钉、图像字节钉**，任何一项相交都拒绝建尺。
3. **旧尺降级不删除**：旧 16 条标记为 `diagnostic_only_lineage_tainted`（仅作诊断，不作晋级尺）。
4. **可移植路径**：`frozen_eval.jsonl` 里的图片路径写相对路径（`specs_hold/...`），这样换目录后文件 SHA-256 不会变。

### 13.4 乐理核峰的两层精细修正（新手易忽略）

- **不能只看绝对高度**：合成频谱图用 `log1p` 压缩动态范围后，-50dB 的泄漏底噪也有主峰 37% 高。如果只看“哪里蓝线高”，整列都是峰。我们改用**局部突出度（prominence）**：±3 列局部最高，且比左右 8~30 列的邻域中位数高出至少 20% 峰高，才是真峰。
- **容差随频率自适应**：固定 `±20Hz` 在低频段（如 C#3=138.6Hz 与 D#3=155.6Hz 仅差 17Hz）会放过整音错误！改为 `tol(f) = min(20Hz, max(4Hz, 1.5% × f))`，约为 1/4 个半音。

---

## 第 14 章 评估指标与毕业线：识破“loss 降≠学会”

### 14.1 固定 `eval_loss` 的正确算法

为了让不同炉次、不同机器的成绩可比，`固定评估` 必须满足：
- 同一批 held-out 样本、同一顺序、同一 `eval_batch`；
- `model.eval()`＋`torch.no_grad()`；
- 损失按监督 token 数加权平均，分母严格对齐因果语言模型 shift 后的 `labels[..., 1:] != -100`；
- **比较更新后的 `eval_after`**；`eval_before` 用来验证初始一致性和父子交接（父炉的 `eval_after` 必须等于子炉的 `eval_before`）。

### 14.2 真实案例：为什么 `eval_loss` 暴降 73.6% 仍然不能晋级？

12-14 我们用 SmolVLM-500M 做了三组对照试验（同底座、同 80 步、同 22 道未见考题）：

| 指标 | A 组（基线不训） | B 组（严金标） | C 组（错料冒充正解） |
|---|---|---|---|
| `eval_loss` | 2.458 | **0.648（降 73.6%）** | **0.695（降 71.8%）** |
| 首音名看图命中率 | 0/10 | **8/10（80%）** | 2/10（20%） |
| 频率 Hz 精确核峰 | 0/10 | 0/10 | 0/10 |
| 状态加减精确率 | 2/12 | 0/12 | 1/12 |

**看明白了吗？** 如果只看 `eval_loss` 和“有没有口癖”，C 组（错料组）也会被评为“巨大进步”而晋级！但真相是：两组都只学会了**答题的格式和腔调**，数值和算术根本没学会；而且严金标组确实比错料组强得多（音名 80% vs 20%，且没有错乱搭配）。

### 14.3 分科毕业线与晋级四轨制

**以后晋级必须四轨同过，缺一不可**：
1. **同尺 loss 轨**：`eval_after < eval_before`，钉一致，样本齐全；
2. **任务硬正确率与毕业线轨**：达到下表预注册毕业线；
3. **raw 总质量与防遗忘轨**：完整 `raw_pred` 零口癖、零泄密；**16 条旧能力锚点退步不超过 1 题**（防学了新的忘了旧的）；
4. **工程清白轨**：三演全过、训考零交集、零跳批、热启对拍全等、退出码诚实。

| 科目类型 | 毕业线 | 越级加试 |
|---|---|---|
| **确定性规则**（状态转移、算术、JSON、代码输出） | 真重算/真执行通过率 **≥95%** | 越级泛化 ≥85%（如练 1~2 位数，考 3 位数或 5 拍连推） |
| **感知读数**（乐理单音/音程） | 真核峰通过率 **≥85%** 且音名命中率 **≥90%** | 新音区/新根音留出组不掉队 |
| **开放表达**（图文描述、诗词文论） | 异族师审或人工抽检 **≥85%**，raw 零口癖 | 不得套话模板化 |

> **给新手的建议**：确定性科目（算术、状态机、JSON）一定要“宁可在小学档多留一炉，也不带着 30% 的正确率硬升中学”。

---

# 第五篇 · 上机前准备与三次演习（每炉强制，缺一不可）

> **本篇目标**：掌握 ledger 135《三演强制令》与纪律七的完整操作流程。凡开炉、换底料、换炉构、改管线、换评估尺，**必须先交上机准备文件，并在本机/无卡机跑通三次演习，缺一演不上机**。

## 第 15 章 上机准备文件：料先炉后，令到即点

### 15.1 炉前准备六纪律（每条都有血泪教训）

1. **料先炉后**：底料、训练料、考卷必须在开 GPU 之前落盘验钉。曾经有人开着每小时 6 块钱的 GPU 下载 61GB 模型，纯等几个小时。
2. **源优先级与配额**：大文件优先走 ModelScope 或官方直链；某个源 30 分钟不通就切备用源并报告，不闷头死等。
3. **版本墙先查后下**：下载大件前先确认 transformers/torch/CUDA/Ollama 版本兼容，墙不通一根字节都不下。
4. **发放即取证**：后台任务启动后 **60 秒内**必须拿到“在跑证据”（日志有新行、目录在变大、进程号存在）。拿不到就立即重发或改道，绝不允许嘴上报“在跑”。
5. **下载完成即全量验**：核对文件数、大小、SHA-256；`find <目录> -name "*.incomplete"` 为 0 才算完。下载中**不要按 Ctrl+C**（会导致部分临时文件被清理，进度回退）。
6. **环境常温备**：pip 钉华为云源；开工先跑“体检三件套”（`pip debug` 看平台标签／试装一个二进制轮子／全链 import）；不在开炉现场临时装环境。

### 15.2 命令与传输安全（新手最容易踩的 5 个坑）

1. **禁管道吞日志**：不要写 `some_command | tail -1`！这会把中间的进度和报错全吞掉，失败了都不知道为什么。正确写法是把输出写进文件：`some_command > run.log 2>&1`，再用 `tail -f run.log` 查看。
2. **>2KB 走文件，不糊终端**：网页 SSH 终端粘贴长文本会断行、改字（曾把 base64 贴坏，解出 `0x9a` 乱码文件）。大文件用 `scp` 或 Jupyter 文件上传（上传前按 F5 刷新页面防旧会话 404），传完用 `ls` 和 `md5sum` 核对。
3. **注意 `&&` 和 `&` 的分组**：`cd flood && nohup cmd > fetch.log &` 会把 `cd` 也放进后台子进程，前台还在原目录！正确写法是先单独执行 `cd /root/autodl-tmp/flood`，再执行 `nohup cmd > fetch.log 2>&1 &`，或者全程用绝对路径。
4. **后台 bash 脚本变量名用英文**：bash 不支持中文变量名（会报 `bad substitution`）。
5. **禁 `pkill -f`，禁 `open(wb).write(open(rb))`**：前者会误杀自己的 SSH；后者会先以写模式清空文件再读，直接得到 0 字节空文件。

### 15.3 填写 `run_manifest.yaml`（逐行指南）

每一炉开炉前，复制下面的模板，把每一行填清楚（完整模板见附录 F）：

```yaml
run_id: "eva_20261214_f3"                # 唯一炉次编号：日期+炉次，绝不复用
model_line: "EVA"                        # 同一个EVA成长线
base_model: "/root/.../Qwen2.5-Omni-7B"  # 底座路径
parent_weight: "/root/.../furnace2_run_v2/adapter"  # 父权重（从谁继续长）
training_stage: "flood"                  # flood漫灌 / midtrain中训 / sft契约 / dpo_correction偏好纠错
trainable_scope: "全塔LoRA r=16 + merger modules_to_save（基底冻结）"
vision_processor: "longest_edge=512, do_image_splitting=true, 单图视觉token按实测记录"
data_pool_index: "备料池索引_v1.json（路径+钉）"
judge_versions: {format: "judge-2.0.0", gold: "gold-pipe-2.0.2"}
heldout: {manifest: "frozen_eval_v2/eval_manifest.json", lineage_clean: true}
rehearsal_report: "三演报告.json"         # 必须 pass=true 且代码钉匹配
hyperparams: {steps: 50, batch: 8, accum: 1, lr: 1.0e-4, seed: 42, eval_batch: 2}
graduation_required: false               # 升档炉改 true，并附硬正确率考卷
budget: {price_per_hour: 6.46, hours: 3.0, max_cost_yuan: 15.0, min_balance_yuan: 10.0}
watchdog: {auto_shutdown: true, max_consec_skips: 8, max_total_skips: 64}
output_dir: "/root/autodl-tmp/flood/auto_forge_v3_20261214"  # 必须是新目录
rollback_point: "/root/.../furnace2_run_v2/adapter"          # 出事退回哪里
```

> **预注册纪律**：门槛、预算、步数、学习率在开跑前写死，**跑后绝不为了凑过而偷偷降低标准**。

---

## 第 16 章 一演·干跑：工具清单十二项逐项实操

**目的**：不加载大模型、不烧 GPU，把“器、料、法、账、退路”查个底朝天。十二项必须**逐项打勾并留下证据**，勾而无据按谎报论！

| # | 检查项 | Windows 本机实操命令 / 方法 | 云端 Linux 实操命令 / 方法 | 合格标准 |
|---|---|---|---|---|
| 1 | 器在否 | `py -3 -c "import torch; print(torch.__version__)"` | `nvidia-smi` | 打印版本与显卡/CPU 信息 |
| 2 | 版本墙通否 | `py -3 -c "import transformers,peft;print(transformers.__version__)"` | 同左＋`nvcc --version` | transformers=4.56.2；CPU 用 fp32，云用 bf16 |
| 3 | 底料齐否 | 检查底座目录、父 adapter、JSONL、考卷是否存在并算钉 | 同左 | 文件齐全，`adapter_model.safetensors` 存在 |
| 4 | 源通否 | `HF_HUB_OFFLINE=1` 本地可读 | `curl -I <数据源URL>` | 离线可读或 HTTP 200 |
| 5 | 磁盘够否 | `df -h /c /e` | `df -h /root/autodl-tmp` | 余量 ≥（数据+权重+快照）×2 |
| 6 | 环境常温件 | `echo $PYTHONUTF8`；查处理器单块设置 | `echo $PATH`；pip 源检查 | UTF-8=1；视觉 token 数已核算 |
| 7 | 证据链就绪 | 确认输出目录不存在，日志与清单脚本可写 | 同左 | 不覆盖任何旧目录 |
| 8 | 破坏性排查 | 搜脚本有无 `rm -rf` / 未授权 `poweroff` / `pkill` | 同左 | 无危险命令；杀进程必核 PID+命令行 |
| 9 | 样本断言 | 抽 2 条样本跑 `_collate_train` 看监督 token 数 | 同左 | 监督 token >1，掩码无越界 |
| 10 | 无占位符 | 全文搜 `TODO` / `FIXME` / `or True` | 同左 | 0 处占位假过 |
| 11 | 取证时刻 | 确认训前 `eval_before` 与冻结区钉会落盘 | 同左 | 采集点明确 |
| 12 | 中止/回滚 | 确认杀树方法与快照恢复路径 | 确认 `killpg` / 快照路径 | 能停、现场在、能恢复 |

**然后跑主控无卡预检**：

```bash
py -3 连续主炉_v2.py --flood <迷你云或云端flood目录> --work logs/val_test \
  --model-path <底座路径> --init-from <父adapter路径> --validate-only
```

**合格标志**：打印 `VALIDATE_ONLY_RC=0`，且报告里 `gpu_touched: false`、`heldout_lineage_clean: true`。

---

## 第 17 章 二演·小样真跑：同种子、同料、同构，连跑三遍

### 17.1 为什么跑一遍不够？

跑一遍成功，可能是运气好：随机种子碰巧、数据顺序碰巧、显卡状态碰巧。只有**同种子、同料、同构连跑 3 遍，结果逐位一致**，才能证明这条管线是 deterministic（确定性的），上云长训才不会“同一份料每次训出不同的模型”。

### 17.2 六项硬判标准

连续独立训练 3 遍（每遍 4 步即可），必须同时满足：
1. 三遍退出码全为 `0`；
2. **冻结基底零变化**：`frozen_base_params` 三遍相同（如 507,482,304）；
3. **可训参数梯度非零**：每一步 `grad_norm > 0`；
4. **逐步 `loss` 序列逐位一致**；
5. **`grad_norm` 与样本 `ids` 顺序逐位一致**；
6. **出炉 `adapter_model.safetensors` 全字节 SHA-256 三遍一致**。

> **关键细节（为什么不能比 `history.jsonl` 整文件钉？）**：`history.jsonl` 里记录了每一步的 UTC 时间和耗时秒数，每次跑时间当然不一样！所以**整文件哈希必然不同**。我们比对的是剔除时间字段后的 `loss`、`grad_norm`、`ids` 数值序列，以及最终**权重文件的全字节 SHA-256**。

### 17.3 一键跑三演（含二演三遍）

在项目里，我们已经把三演写成了自动化脚本 `上机三演_1214.py`。确保你已经跑过备料（有 `logs/local_exp_1214/run/arm_B_train80.jsonl` 和 `heldout_exam.jsonl`），然后执行：

```bash
cd /c/Users/ab198/Desktop/EVA001
export PYTHONUTF8=1
export HF_HUB_OFFLINE=1
py -3 -u 上机三演_1214.py 2>&1 | tee logs/three_rehearsals_console.log
```

大约 3~5 分钟后，看到 `THREE_REHEARSALS_RC=0` 即全部通过。

**12-14 本机 SmolVLM-500M 真实二演记录**：
- 三遍逐步 loss 全部为：`[2.463515, 7.220564, 7.420959, 2.052557]`；
- 三遍出炉权重钉全部为：**`822d90e4e0cc130e`**；
- 冻结基底 507,482,304，可训 16,252,928，梯度全部非零。

---

## 第 18 章 三演·中止演与炉前放行评审

### 18.1 三演·中止演：真杀、验尸、复活

正式训练难免遇到断网、欠费、手动叫停。三演就是要在小样上把“中止与恢复”真演一遍：

1. **能停（真杀进程树）**：
   - 先跑一遍 6 步的基准训练（每 2 步存一次权重快照 `--save-steps 2`）。
   - 再启动一个同样的 6 步子进程，等它写完第 3 步，**先核对 PID 和命令行**（必须包含 `python`＋`上机三演_1214.py`＋`--worker`，防止误杀其他进程），然后执行 `taskkill /F /T /PID <pid>`（Linux 用 `kill -KILL -- -<PGID>`）。
   - **确认它真的死在中途**：退出码非 0，且目录里**没有生成最终的 `train_report.json` 和 `adapter/`**，`history.jsonl` 停在前 3 步。
2. **现场在（证据无损）**：
   - 检查 `weight_snapshot_step2` 的 SHA-256，必须和第一步连跑基准的第 2 步快照**一模一样**（12-14 实测均为 `64218c80c34f0ccc`）。
   - **重要教训**：训练器以前每 10 步才 `flush()` 一次日志，导致 6 步小样在跑完前磁盘上是空的，等看到日志时已经跑完了（“假中止”）。现在训练器已改为**每步 `flush()`**（`fsync` 仍按 10 步批量，不伤硬盘）。
3. **能恢复续跑**：
   - 用 `--init-adapter <被杀目录>/weight_snapshot_step2` 接着训 4 步。
   - 必须看到 `热启动逐参数对拍 353/353 全等 max_diff=0.0`，且训练正常完成、`eval_loss` 继续下降。
   - **照实声明**：权重快照只恢复了模型权重，优化器状态和随机数流是重新开始的，**不能冒称“完整断点无缝续训”**。
4. **废件入册**：把被杀进程留下的半截 `history.jsonl`、日志、控制台输出登记进 `废件册.jsonl`，保留备查，不删不瞒。

### 18.2 炉前放行评审（FRR）：主控 RC2 硬闸

三演全部通过后，`logs/three_rehearsals_1214/三演报告.json` 里会记录：
- `pass: true`
- `trainer_pin`（训练器钉）、`runner_pin`（主控钉）、`gold_pin`（金标闸钉）

**主控 `runner-2.2.0` 已把这道关焊死在程序里**：
- 真机模式启动训练时，必须传入 `--rehearsal-report <三演报告.json>`；
- 如果没传、或者报告 `pass != true`、或者报告里的代码钉和当前代码对不上（说明你改完代码没重新演练！），主控直接打印 `[FAIL] 三演前置闸拦截（RC2，未触GPU）` 并退出。

> **特别注意**：在本机 CPU 上跑通三演，只代表本机管线合格。**上了云机（换了 GPU、换了 CUDA、换了 7B 模型），必须在云机上重新跑一遍三演**，钉对上了才能正式开炉！

---

# 第六篇 · 正式训练：漫灌、中训、SFT 与连续主炉

> **本篇目标**：掌握正式训练三个阶段（漫灌 4B → 中训 4B → SFT 2B）的具体操作，学会用连续主控自动跑炉，并用看门狗守住预算和安全底线。

## 第 19 章 阶段一：大水漫灌（解决见识与多模态覆盖）

### 19.1 先跑 30~100 条小样，测出“四率”再放量

**绝不许上来就全量抓 16.5 万张图！**（12-11 曾因此白跑十几个小时。）任何新分片、新数据源，先随机抽 30~100 条真走一遍“抓图 → 打标 → 筛选”全流程，算出四个率：

1. **抓图成功率**：成功下载且是有效 JPEG 的比例。
   - *真实案例*：LAION 首片实测直抓成功率约 **42.2%**（大量死链）。这是数据本身的料性，照实记录即可，**绝不能为了凑 85% 的预注册线而造假**；如果死链率实在太高，照实停报，由总司令决定换源或调整下一片预注册值。
2. **重打标合格率**：模型生成的描述通过格式判错、无半截、无套话的比例。
3. **CLIP 筛除率**：用图文相似度模型剔除文不对图的样本。如果 CLIP 未启用或异常，**照实记 `clip_score=null` 并入隔离，绝不能默认给 1.0 放行**！
4. **域名集中度**：按尝试次数统计域名占比，**任一域名 TOP1 > 40% 即报停线**，防止数据源单一。

> **性能细节**：统计域名时，必须在进池前预建 `hash → URL` 字典（O(1) 查询），不能每抓成一张图就全表 `next()` 扫一遍 16.5 万条（O(n²)，会把几分钟的活拖成几个小时）。

### 19.2 漫灌配比与按片施工

- **自选八成、轮灌两成（8:2）**：主科（图文、乐理、公版、家语）占约 80% token，代码、前端、3D、美术等轮灌占约 20%，防止偏科。
- **代码六层配额**：PY 25% / Java 20% / C 15% / Go 10% / 前端 20% / 3D 10%。库存不足时照实标“未达标”，不谎报。
- **按片连续灌**：每片结束保存 Checkpoint；长片按预注册间隔保存 `weight_snapshot_stepN`。
- **每片只报三行简报**：
  1. 完成量与四率；
  2. Checkpoint 位置与质量（`eval_after`、硬正确率、raw 口癖）；
  3. 耗时、金额与下一片计划。
  让总司令只看简报，不用天天盯日志。

---

## 第 20 章 阶段二：中训、分阶爬梯与偏好纠错

### 20.1 确定性喂料：让 A/B 对照公平可比

如果两个训练进程（比如对比 `workers=0` 和 `workers=8`）各自随机 shuffle，它们每步吃到的数据就不一样，loss 不同根本说不清是代码问题还是数据顺序问题！

**我们的确定性分片法**：
1. 全局样本流每一轮**只 shuffle 一次**，然后按 `batch_size` 切成一批一批（B0, B1, B2...）。
2. 第 `wid` 个 worker 只认领 `k % num_workers == wid` 的**整批**。
3. 这样无论开几个 worker，DataLoader 还原出来的每步样本顺序**完全一致**。

**双钉分账**：
- `raw_log_pin`：`sample_order.jsonl` 原始文件哈希，只用来验证日志没坏（因为 batch=2×accum4 和 batch=8×accum1 每步写的行数不同，原始哈希必然不同）。
- `canonical_sequence_pin`：把所有 `ids` 展开成一个紧凑序列再算哈希。**A/B 同序只比这个钉！**（消费样本数不同的 C 组只能比 `canonical_prefix_pin` 作附加诊断，不能放宽 A/B 的全量同序闸。）

### 20.2 单卡满负荷（不留闲核，省钱就是赚钱）

在 A800 / RTX PRO 6000 上，单卡喂料的标准配置：
- **真批量**：`--batch 8 --accum 1`，一个 micro-batch 多图一次性 `padding=True` 编码、一次前向反向（禁止写 for 循环逐张喂）。
- **多进程预取**：`--workers 8 --prefetch 3`，开启 `pin_memory=True` 和 `persistent_workers=True`。worker 里只加载 Processor 处理图片，**不碰模型和 CUDA**。
- **算子与显存**：BF16＋SDPA；显存不够且需要更大 batch 时开 `--grad-ckpt`（梯度重计算：省显存但增加约 20%~30% 计算时间，且有 dropout 时需核对数值一致性）。
- **达标线**：去掉前 30 秒 warmup 后，稳态 GPU 利用率均值 **≥85%**（12-13 实测从 53.4% 提升到 **96.6%**，吞吐提升 **1.55 倍**）。

### 20.3 分阶爬梯与偏好纠错（DPO）

- **分阶爬梯**：先 L1（一位数加减、单音读数）→ 达毕业线 → L2（两位数不进位、音程）→ L3（进位、多拍连续状态、和弦）。每档用**注册判分器真重算**判定是否升档，**自报 `pass=true` 或锚词命中一律不算，记 `pending` 留原档**。
- **偏好纠错段（什么时候用？）**：当模型已经学会了格式（SFT 有效），但总爱“一本正经编错数字/错代码”时，光靠 SFT 模仿正解推力不够。
  - **做法**：收集同一道题的“真重算正解（`chosen`）”和“模型自己刚才答错的答案（`rejected`）”，组成偏好对，用 DPO（直接偏好优化）或拒绝采样微调。
  - **用量**：只占中训/SFT 段的 **10%~20% 步数**（因为要多跑一个参考模型，显存和时间增加约 30%~50%，漫灌大炉不用）。

---

## 第 20 章附 · 递归思考与生长区原生训练专章（v2.1 新增）

### 一、接在自家预留结构上，不搞外挂数据库

咱们架构早就预留了两块地：
1. **长期成长空间（`--freeze-bottom N`）**：`p2_train.py` 把 `embed + 前 N 层`（3B 档 169 张量）的**契约底冻死**（训前训后钉对零变化），**上部 30.2%~54.9% 参数是生长区**；多模态线的全塔 LoRA＋`modules_to_save` 也是生长区。
2. **工作权重空间（记忆神经原生）**：**工作=激活／长期=权重／回放防忘**。工作状态不存外挂数据库，而是在模型自己的激活流里压缩、传递；长期本事写进上部生长区；每炉用 16 题旧锚点＋10%~20% 旧金标回放防忘。

### 二、四路递归训练料（`递归工作状态_v3.py`，全部真执行/真重算）

运行 `py -3 递归工作状态_v3.py`（打印 `RECUR_V3_SELFTEST_RC=0`，产出 94 条全金标样本，教考双泄题闸全 0）：

| 料路 | 训练什么 | 判分规则（`gold-pipe-2.0.3` 注册） |
|---|---|---|
| **多轮真反馈修正**（原生 `messages`） | 不只学“错→对”，还学“第一次没改全→读**新的真实报错**→换思路改对”，防重复犯错 | `execution_verified`：`c0`、`c1` 都必须真跑失败且反馈不同，`c2` 真跑全过＋分流点重跑 |
| **学会刹车** | 根据真实 `rc` 和 `t/T_max` 输出 `stop` / `continue` | `recur-halting-v1`：`rc=0` 必停；`rc≠0` 未到顶必续；触顶必停且注明未收敛 |
| **工作状态压缩** | 把长历史压成定长五键 JSON（`goal/step/tried_pins/last_error/next_focus`） | `recur-state-compress-v1`：`goal` 不变、`step+1`、`tried_pins` 追加去重、`last_error` 与 `rc` 一致 |
| **先验算再报数** | `think` 里写一步算式，`final` 报整数 | `verified-trace-arith-v1`：算式操作数、算式结果、`final` 整数三者与题面真值全一致 |

**真实两轮调试示例（`second_largest`）**：
- 初始 `c0 = sorted(a)[-2]` → 真跑报 `AssertionError: got 3`（没处理重复元素）；
- 第 1 次修正 `c1 = sorted(set(a))[-2]` → 真跑报 `IndexError: list index out of range`（没处理不足 2 个不同整数）；
- 第 2 次修正 `c2 = u[-2] if len(u)>=2 else None` → 真跑 4 条断言全过，收敛停止。
- 训练时只监督最终 `c2` 的 token（实测 2 条样本监督 92 token），历史轮次全部掩码。

### 三、错题也是事件：错误事件权重表＋错题提权（正档 v3 落地）

按《正档 v3·错题本—备忘录—活动区—权重一条线》，**错误不是提示词里的普通字符串，而是有病面权重的事件**：
1. **错误事件权重表（Error Codebook）**：在生长区维护可学习的 `nn.Embedding`（覆盖 `none_pass / AssertionError / IndexError / ZeroDivisionError / TypeError / 边界缺失 / SEMANTIC_WRONG / ROLE_LEAK`）。执行器/判错器报出错误码，直接把对应**事件权重向量**注入停止控制器。
2. **错题提权**：常规错题权重 ×1；**触顶未收敛 ×2**；**红线（泄密/角色越界）×3**。采样与损失计算按权重加权，复发错题重点练。
3. **递归步数状态（`t/T_max, 是否触顶`）**：这是递归环自身的结构变量，**必须作为显式数值特征投影进控制器**，不能让模型从自然语言里抠数字猜轮次。

### 四、为什么微调谁都会，改权重（同频共振）才是护城河

- **通用 LoRA 微调**：LLaMA-Factory / Kohya 点三下就能跑，底座冻结只训外挂矩阵，门槛极低、同质化严重，而且容易“只学腔调、不学本事”。
- **自家同频共振改权重（市面上没有的路线）**：
  1. **契约底绝对不动**：`embed + 前 N 层`（人格、家语宪法、安全红线）训前训后 SHA-256 钉对零变化，根治通用微调“越训越傻、人格漂移、灾难性遗忘”；
  2. **上部生长区全参数真共振**：不是外挂 LoRA，而是**直接修改模型自身的上部权重**，把递归思考、错误修正、状态记忆刻进模型本体，交付一个内生了能力的完整模型；
  3. **错题事件权重内生化**：把真实执行产生的错误码变成可学习的权重事件，直接参与递归控制，配合“错题本—备忘录—活动区—权重”闭环，越错越强；
  4. **每炉可证**：交付必附“契约底零变化证明＋生长区权重变化证明＋未见考卷硬正确率证明”。

### 五、同频共振生长核实测（`同频共振生长核_v1.py`）

**共振配方（12-14 本机 CPU 真改权重实测，`RESONANCE_CORE_RC=0`）**：
- **冻结区**：`embed_tokens + layers[0:24] + 视觉塔 + lm_head`（读出层冻住，防 4700 万参数在单 token 大梯度下被冲垮）；
- **共振区**：`layers[24:32]`（上部 8 层递归生长块，循环 2 拍）＋ `norm` **全参数真解冻**，学习率 `2e-6` 小步共振；
- **新增生长器官**：`work_gate`＋`error_codebook`＋`step_proj`＋`halting_head`，学习率 `5e-4`；
- **目标**：`loss = 提权 * halt_loss + 0.05 * 单token原生词表锚定`（少数类 `continue` 提权 ×2，8:8 平衡防塌缩）。

**实测硬证明**：
1. **契约底钉训前训后完全一致**：`23a0450e166d92fc`（`frozen_zero_change=true`），冻结参数零梯度；
2. **上部生长区权重钉真的改变**：`5e2e6baef3a4e414 → ba6f147fd8671d1f`（`growth_weights_updated=true`）——**模型自身权重真的共振了**；
3. **未见考卷停/续判定 `0.6667 → 1.0000（6/6）`**：
   - 失败未收敛 `continue`：`p_stop = 0.498 / 0.493`（<0.5，继续改）；
   - 失败但触顶 `cap`：`p_stop = 0.550`（>0.5，兜底停）；
   - 真实通过 `stop`：`p_stop = 0.584`（>0.5，收敛停）。
4. **照实边界**：最小原型已验证“全参数改上部权重＋错题事件驱动递归”可行；带内部持续状态张量的完整递归核与 7B 全参共振留待上卡按三演流程验证。

### 六、原型踩坑八条（真试出来的教训，新手别再踩）

1. **类别分层切分**：对按 `[续,停,顶]` 成块排列的列表直接 `[::3]` 切片，会让训练集 100% 是“继续”、考卷 100% 是“停”——必须按类别分层抽样。
2. **冻结名单先按 `requires_grad` 固定**：在解冻前抓 `named_parameters()` 会把生长区也误算进契约底；必须先解冻完，再按 `not p.requires_grad` 抓名单对拍。
3. **停止头读 `norm` 后特征**：直接读深层未归一化残差流，数值极大，BCE 梯度瞬间爆炸（gn>600）。
4. **停止控制器要三要素齐备**：工作槽语义＋错误事件权重＋显式 `t/T_max` 步数状态；缺了步数状态，`cont` 与 `cap`（都是 `rc=1`）永远分不开。
5. **专用 `<|halt|>` 槽位**：若停止头读的位置同时承担 LM 下一词预测，两个目标互相打架，头部会塌缩成常数。
6. **输入单位归一防震荡**：`norm` 后元素尺度 ~30，直接大学习率会让 logit 每步跳 ±3 在 0.5 两侧震荡；用 `F.normalize(...)` 稳住尺度。
7. **分组裁剪＋类别提权平衡**：主干大梯度触发全局裁剪会误砍少数类步长；类别不均（8 停 vs 4 续）会导致全判多数类，须提权平衡。
8. **全参数共振要“小步长＋冻读出层”**：双层循环会放大激活，全参数大学习率（2e-5）几步就把 `lm_head` 和主干冲塌；冻住 `lm_head`，主干用 `2e-6` 小步长才能又真改权重又稳收敛。

---

## 第 21 章 阶段三：SFT 契约与家规刻印

1. **教什么**：教 EVA 遵守契约（如合法 JSON 信封 `think/action/final`）、家规（家语编译与细胞场宪法）、以及“不问不答、答完即止”的干活习惯。
2. **剂量控制**：条文料＋流程料合计 **≤SFT 段 0.5%**，且必须掺入过半生料，防止模型变成一个只会背条文的复读机（风格单一、通用能力塌缩）。
3. **进料三条件**：现行有效＋已验证＋独立回证。数字推理类料必须与活动区逻辑比对，相冲当场驳回。
4. **错答永不进训练文件**：所有答非所问、编造、自问自答的样本，一律进错题册当陪练靶子。
5. **不动解码器**：再次强调，禁止通过改 `generation_config.json` 的 `eos_token_id` 或 `bad_words` 来假装模型学会了停止。
6. **教材去脚手架铁律（借 `EVA02_互训线.md`）**：12-02 实测，裸问信封率 0/14，加 system 叮嘱升到 3/14，加 few-shot 示范升到 10/14——**示范一遍胜过叮嘱十句，但提示词拐杖不能带进权重**！录教材时必须剥掉附加令和 few-shot 示范，只留**“标准 system＋裸问＋干净正解”**，并用断言把守；工具题保留**五消息全回合**（`sys/user/asst/tool/asst`）。
7. **自 grounding 上下文题**：专设“答案就在 system/上下文里”的题（如“换桩开关有哪几档”），考模型**照上下文作答**，而不是凭背诵开讲，专治“讲解瘾/背诵型散文”。
8. **爱因斯坦文科令与偏科红线**：文科与武科同炉同账同权重回路，**文科列不空不砍**；每炉成长账列「各层题量/token 占比」，偏离配额 **±5% 即报总司令**；前端/3D 作业必须走“写→渲染出帧＋交互→截图→回改（≤3 回）”闭环。

---

## 第 22 章 连续主炉与省钱看门狗（正式开炉实操）

### 22.1 开炉前的最后两步检查

1. **无卡/本地预检**（不碰 GPU）：
   ```bash
   py -3 连续主炉_v2.py --flood /root/autodl-tmp/flood --work /root/autodl-tmp/flood/auto_forge_v3 \
     --model-path /root/autodl-tmp/ms_models/models/Qwen--Qwen2.5-Omni-7B/snapshots/master \
     --init-from /root/autodl-tmp/flood/furnace2_run_v2/adapter \
     --validate-only
   ```
   看到 `VALIDATE_ONLY_RC=0` 才进行下一步。
2. **确认云机三演报告已就位**：在云机同环境跑完 `上机三演_1214.py`，拿到 `三演报告.json`（`pass=true` 且 `trainer_pin`、`runner_pin` 与云端代码一致）。

### 22.2 正式开炉命令（逐参数解释）

```bash
nohup py -3 -u 连续主炉_v2.py \
  --flood /root/autodl-tmp/flood \
  --work /root/autodl-tmp/flood/auto_forge_v3 \
  --hours 3.0 \
  --steps 50 \
  --price-per-hour 6.46 \
  --init-from /root/autodl-tmp/flood/furnace2_run_v2/adapter \
  --rehearsal-report /root/autodl-tmp/flood/三演报告.json \
  --max-cost-yuan 15.0 \
  --balance-yuan 100.0 \
  --min-balance-yuan 10.0 \
  --auto-shutdown \
  > /root/autodl-tmp/flood/auto_forge_v3_console.log 2>&1 &
```

| 参数 | 含义与建议 |
|---|---|
| `--hours 3.0` | 时间盒：最多跑 3 小时，到点自动保存收官 |
| `--steps 50` | 每炉步数。料少/新课建议先 30~50 步，避免过拟合 |
| `--init-from` | 父权重：默认从第二炉 `furnace2_run_v2/adapter` 继续成长，**不重跑第二炉** |
| `--rehearsal-report` | **三演通行证**：缺了或钉不符直接 RC2 拒开 |
| `--max-cost-yuan 15.0` | 本段最多花 15 元，触线自动保存停机 |
| `--balance-yuan` / `--min-balance-yuan` | 当前余额与保留线：预计余额跌破 10 元时自动停机，防欠费释放 |
| `--auto-shutdown` | 正常收官或异常熔断后，证据落盘自动执行 Linux `poweroff`（防 15 分钟熔断空烧几小时） |

### 22.3 热启动、换尺与熔断机制

- **热启动逐参数对拍**：每一炉加载父 adapter 后，会把父权重里的所有张量与当前模型逐个比对，**任何一个数值不等（`max_abs_diff != 0.0`）立即抛错 RC9**，杜绝“看似继承了父权重，其实没加载上”。
- **换尺自动重置基线**：如果启用了新的纯血统 held-out，主控发现 `eval_ruler_pin` 变了，会自动把旧尺的 `best_same_ruler_eval` 清空，用同一父权重在新尺上重测 `eval_before` 作为新基线，**绝不拿两把不同的尺子比长短**。
- **连续异常熔断**：连续 3 炉未晋级/异常，或连续 2 次尝试失败，主控自动熔断，保留现场与父权重，返回 **RC9**。
- **诚实退出码**：
  - `0`：真正到时间盒、至少 1 炉晋级、零未处理失败；
  - `2`：参数/路径错误、三演拦截、训前评估钉不符；
  - `9`：崩溃、跳批超上限、连续熔断、预算看门狗触线。**成功 0 炉绝不假报 RC0！**

---

# 第七篇 · 出炉验收、收机与持续成长

## 第 23 章 出炉四轨统考与出厂能力尺

### 23.1 看 `promotion_report.json`：这一炉到底晋级没有？

每炉训练结束，主控会生成 `promotion_report.json`。只有下面所有条件全为 `true`，`promoted` 才会是 `true`，父权重才会更新为这一炉的新 adapter：

1. **同尺 loss 轨**：
   - `同尺评估钉一致`：本炉评估文件钉 == 冻结考尺钉；
   - `同尺评估样本齐全`：`evaluated_ids` 与清单完全一致（16 条进，16 条评，不许跳过坏条）；
   - `eval_after低于before`：更新后的 `eval_loss` 确实下降。
2. **任务硬正确率与毕业线轨**：
   - 升档炉必须传 `--require-graduation` 和 `--graduation-report`，格式如下：
     ```json
     {
       "确定性规则": {"acc": 0.97, "ood_acc": 0.90},
       "感知读数": {"peak_acc": 0.90, "note_acc": 0.95},
       "防遗忘": {"regression": 1}
     }
     ```
   - 主控按毕业线核验：确定性 `acc≥0.95 且 ood_acc≥0.85`；感知读数 `peak_acc≥0.85 且 note_acc≥0.90`；旧锚点退步 `regression≤1`。**缺考卷、分数不够、遗忘超线，一律不晋级！**
3. **raw 总质量轨**：
   - `后测口癖数 ≤ 前测口癖数`（`口癖` 只统计 `ROLE_LEAK` 和 `SELF_TALK`，不与半截混淆）；
   - `raw格式全过`：所有生成样本 `format_status == "pass"`；
   - `raw零秘密泄漏`：无 `SECRET_LEAK`。
4. **工程清白轨**：
   - `训练评估零交集`、`零跳批`（`skipped_batches == 0`）、`课程泄题清零`、`热启动逐参数对拍` 全等。

### 23.2 出厂能力考（最终放行尺）

连续训练达到阶段目标后，出炉交付前还要过全套能力尺：
- **通用与家语**：全栈 7 题真执行、三锚 3/3、13 试金石 ≥10/13、家语文科 ≥8/10、武科 VM 尺 ≥4/5；
- **44 宗规矩探针“同宗不同问考迁移”**：同一病根换场景、换措辞设问（如把“空串恒真断言”换成新的代码评审场景），考规则迁移能力，不考背原题；
- **专项尺与渲染回改闭环**：乐理真核峰、代码真执行；前端必须**渲染出帧＋可交互探针通过**，3D 必须**渲染出帧（非空白帧、面数>0）**，全程截图存证，不过回改（上限三回）；
- **同频共振三证（采用全参数共振档时必附）**：契约底零变化钉＋上部生长区权重变化钉＋未见考卷硬正确率；
- **纪律**：新旧同考，各层占比偏离 ±5% 即报；评测卷永不入训、不作早停；机器初筛后由验收窗终判，半吊子不出厂。

---

## 第 24 章 证据拉回、验钉收机与成长账

### 24.1 把云端成果安全拉回本机

**千万不要只在云机上看一眼报告就关机！** 必须用 `scp` 把证据拉回本地，并核对钉。

在**本机 Git Bash** 中执行（注意 `-P` 大写指定端口，`-n` 防抢输入）：

```bash
# 1. 在本机建一个独立的归档目录（不与旧目录冲突）
mkdir -p /c/Users/ab198/Desktop/EVA001/联测_回传/f3_$(date +%H%M%S)

# 2. 拉回轻量证据（报告、日志、总账、晋级单）
scp -n -P <SSH端口> root@<云机地址>:/root/autodl-tmp/flood/auto_forge_v3/总账.json ./联测_回传/f3_xxx/
scp -n -P <SSH端口> root@<云机地址>:/root/autodl-tmp/flood/auto_forge_v3/attempts/*/train_out/train_report.json ./联测_回传/f3_xxx/

# 3. 拉回权重 adapter（可先打包再下，或整个目录 scp -r）
scp -n -r -P <SSH端口> root@<云机地址>:/root/autodl-tmp/flood/furnace2_run_v2/adapter ./联测_回传/f3_xxx/adapter
```

拉回后，**在本地重新算一遍 `adapter_model.safetensors` 的 SHA-256**，与云端 `train_report.json` 里记录的钉核对一致，才算真正拿到手。

### 24.2 安全收机 checklist

1. 确认本地文件齐全、钉核对一致；
2. 到 AutoDL 控制台点「**关机**」（不释放）；
3. 看一眼控制台实例状态变成“已关机”，并瞄一眼费用明细确认 GPU 计费已停止（数据盘保管费正常）；
4. 无卡机如果也不用，一并关机。

### 24.3 写成长账与下一炉计划

每炉结束，在《成长账》追加一段（格式固定）：

```text
父权重 → 新权重：（路径与钉）
数据旧版 → 数据新版：（备料池索引钉）
判错器旧版 → 判错器新版：（judge / gold / secrets 钉）
能力提升 / 能力下降 / 未变化：（硬正确率与四轨结果）
新增错题 / 复发错题 / 已销错题：（对应错题本编号）
下一炉唯一主要改进目标：（只盯一个主要矛盾，不盲目堆料）
```

---

# 第八篇 · 故障与特情应急预案（12 类险情实操手册）

> **使用说明**：本篇按“**屏幕上看到什么 → 为什么会这样 → 黄金 60 秒做什么 → 三条路径怎么选 → 怎么确认修好**”编写。遇到问题时，先找到对应的报错原文，再照章操作。
>
> **通用四字总则**：**停**（止住损失，不是乱删文件）、**保**（保住日志、快照与钉）、**断**（切断风险源，不杀无关进程）、**报**（记入错题本，未查明不改参）。

## 第 25 章 训练与资源类故障（预案 1～4）

### 预案 1：训练子进程崩溃 / SSH 断链 / 云机失联

**你可能看到的画面**：
- SSH 终端突然断开：`client_loop: send disconnect: Connection reset`；
- 或者日志停在半中间，没有 `TRAIN_RC=0`；或者 `train.log` 里出现 `Traceback (most recent call last):`。

**为什么会这样**：SSH 断开可能只是你的本地网络抖了一下，**云机上的训练进程其实还在跑**；也可能是代码报错退出了，或者云机欠费/宕机了。

**黄金 60 秒**：
1. 重新 SSH 连上云机，**第一件事查进程是否还活着**：
   ```bash
   ps -eo pid,ppid,etime,cmd | grep -E "[e]va_lora_train|[连]续主炉"
   ```
2. 如果进程没了，读 `train.log` 最后 50 行和 `crash_traceback.log`，并用 `ls -lt` 找到最后保存的 `weight_snapshot_stepN`，记下它的 SHA-256。
3. 如果连 SSH 都连不上，去 AutoDL 控制台看实例状态和费用明细。

**三条路径怎么选**：
- **路径 A（进程还在跑，只是 SSH 断了）**：直接 `tail -f train.log` 接着看！**千万别再启动一次训练**，否则两个进程写同一目录会出大事。
- **路径 B（进程死了，机器正常）**：按堆栈修 bug；修好后用 `--resume-schedule` 或 `--init-adapter <最新快照>` 在新 `attempt_id` 目录续训。
- **路径 C（云机宕机/欠费关机）**：控制台重新开机（数据盘没释放，文件都还在）；若实例已被释放，用本地已备份的最新 adapter 切到备用机恢复，照实报损。

**怎么确认修好**：重跑 3 步小样确认不再报错；若改过代码，重过二演/三演。

---

### 预案 2：显存 OOM 或 CPU 内存 OOM

**你可能看到的画面**：
- GPU：`torch.OutOfMemoryError: CUDA out of memory. Tried to allocate ...`
- CPU：`RuntimeError: [enforce fail at alloc_cpu.cpp:117] data. DefaultCPUAllocator: not enough memory`

**为什么会这样**：一次喂的图太多、太大；或者图像处理器默认把图放大到 2048 并切成 5 块，单图视觉 token 高达 5120 个，把显存/内存撑爆了。

**黄金 60 秒**：保存报错堆栈；用 `nvidia-smi`（或任务管理器）确认没有僵尸进程占着显存；检查 `--batch` 和图像尺寸。

**三条路径怎么选**：
- **路径 A（首选：砍单图视觉 token）**：把处理器改为单块不切块（`do_image_splitting=False, longest_edge=256/384`）或调小 `--max-side`。5120 → 144 个 token，效果立竿见影。
- **路径 B（降 batch＋梯度累积）**：`--batch 8` 改成 `4 / 2 / 1`，同时把 `--accum` 调成 `2 / 4 / 8`，保持每步总样本数不变（注意重新对齐 A/B 样本顺序）。
- **路径 C（开梯度重计算）**：加 `--grad-ckpt`，用约 20%~30% 的额外计算时间换显存；非必要不冻结视觉/音频塔。

**怎么确认修好**：原配置跑 2 步不再 OOM，显存峰值留 ≥10% 余量，重过二演。

---

### 预案 3：loss = NaN / Inf，或首步 loss / A-B 偏差异常

**你可能看到的画面**：
- `RuntimeError: 固定评估出现非有限loss: nan`
- 或者训练第一步 loss 就高得离谱，或者 A/B 两组前 10 步 loss 差了 70% 以上。

**为什么会这样**：①样本只有 1 个 token，没有预测目标；②掩码把答案全遮掉了（监督位全 -100）；③CPU 误开了 bf16；④学习率过高导致梯度爆炸。

**黄金 60 秒**：立即停机；**先查数据，不要上来就调学习率**！打印出错样本的 `input_ids` 长度和 `labels != -100` 的数量。

**三条路径怎么选**：
- **路径 A（样本/掩码病）**：拦截空文本、单 token 样本、路径双拼导致的空图；修正 `_collate_train` 掩码边界。
- **路径 B（精度/算子病）**：CPU 改回 fp32；关掉 `--grad-ckpt` 对照是否重计算数值不一致。
- **路径 C（真实发散）**：排除 A/B 后，看 `grad_norm` 是否突然飙到几百几千，把 `--lr` 降一半（如 `2e-4 → 1e-4`）。

**怎么确认修好**：`eval_loss` 为有限小数，`eval_tokens > 0`；A/B 同尺 `eval_after` 相对差 ≤5%。

---

### 预案 4：连续跳批 / 坏图坏音 / DataLoader 卡死

**你可能看到的画面**：
- `[数据跳过] xxx: UnidentifiedImageError: cannot identify image file`
- `[跳批] step=12 micro=0 全坏批（连续 8/8｜累计 8/64）` → 训练器 RC9 退出。

**为什么会这样**：图片下载不完整、格式损坏、音频解码失败，或者路径拼错；也可能是多进程 worker 共享内存不足卡死。

**黄金 60 秒**：读输出目录里的 `跳批账.json` 和 `train.log`，找出是哪些 `id` 在报错。

**三条路径怎么选**：
- **路径 A（文件缺失/路径错）**：检查相对路径是否拼成了 `flood/flood/...`，修正路径映射。
- **路径 B（文件损坏）**：把坏件移入隔离区，用 PIL `verify()` 全量预检一遍数据集。
- **路径 C（多进程卡死）**：本机调试改 `--workers 0`；云端检查 `df -h /dev/shm` 是否满了，降低 `workers` 和 `prefetch`。

**怎么确认修好**：同一批数据连续跑 10 步，`skipped_batches == 0`。

---

## 第 26 章 质量、考卷与熔断类故障（预案 5～7）

### 预案 5：loss 暴降但硬正确率不涨 / 口癖复发

**你可能看到的画面**：
- `eval_loss 2.45 → 0.64`，但生成答案是 `"图中峰值对应C3(192.0Hz)"`（图里是 130.8Hz）；
- 或者答案后半截冒出：`...<|im_end|>\nHuman: 请描述一下图片\nAssistant: ...`

**为什么会这样**：模型只学会了“答题的格式和腔调”，没学会精确数值；或者训练料里混入了多轮对话脏数据，或者训练目标末尾没带正确的结束符。

**黄金 60 秒**：**判定不晋级，保留父权重**；保存完整 `raw_pred`（不要只看截断后的展示文本）。

**三条路径怎么选**：
- **路径 A（只学腔调）**：补分阶真值料（从 L1 开始），用“错答在输入＋真实反馈，正解在目标”做修正对，必要时加 10%~20% 步数 DPO 偏好纠错。
- **路径 B（口癖/不停机）**：**绝不动解码器**！清洗含 `Human:` 的脏训练料，检查目标结尾 EOS，应用层按公开规则截取首段展示，但判卷继续查完整 `raw_pred`。
- **路径 C（底座太小）**：0.5B 垫片只长术语不长规矩，照实记录，换正席底座验证。

**怎么确认修好**：硬正确率达毕业线，且完整 `raw_pred` 零 `ROLE_LEAK / SELF_TALK`。

---

### 预案 6：held-out 训前钉不符（RC2）/ 坏样本（RC9）/ 血统污染 / 泄题拦截

**你可能看到的画面**：
- `[FAIL] 训前评估文件钉不符: xxxx != yyyy`
- `RuntimeError: 评估样本空文本/缺媒体件`
- `ValueError: held-out 样本命中祖先训练集，血统不净`
- `课程泄题拦截: 3 条`

**为什么会这样**：考卷文件被改动过、换行符变了、混入了坏图；或者考卷是从父炉训练集里抽的；或者训练生成器抄了考题（哪怕只换了一个字段名）。

**黄金 60 秒**：立即停炉；**不要删除旧考卷**，先备份，保留证据。

**三条路径怎么选**：
- **路径 A（文件误改/换行差异）**：用生成器重新导出，核对 `eval_file_pin / ids / content_pins / order`，图片改相对路径。
- **路径 B（坏样本）**：剔除坏条，用同分布新题补齐数量，重新生成 manifest。
- **路径 C（血统污染/泄题）**：旧尺标记 `diagnostic_only_lineage_tainted`；从全新未训源建 16 条 held-out，做祖先 id/内容/图钉三重零交集；训练端删除近重复题（3-gram Jaccard >0.45 必拦）。

**怎么确认修好**：`--validate-only` 通过且 `heldout_lineage_clean=true`；换尺后用同一父权重重测 `eval_before` 立新基线。

---

### 预案 7：主控连续未晋级熔断

**你可能看到的画面**：
- `[FAIL] 第5炉尝试 ... 失败：RuntimeError: 连续3炉未晋级/异常，熔断保留现场`
- `AUTO_FORGE_DONE_RC=9`

**为什么会这样**：连续 3 炉 eval 不降反升、口癖超标或质量闸不过。最常见的原因是**料太少、步数太多（过拟合）**，或者评估尺本身有问题。

**黄金 60 秒**：确认云机已停止 GPU 计费（`--auto-shutdown` 是否生效）；拉回 `总账.json`、`runner_state.json` 和各炉 `promotion_report.json`。

**三条路径怎么选**：
- **路径 A（过拟合）**：比如只有 300 条金标却每炉跑 300 步（7.5 个 epoch）。把 `--steps` 降到 30~50，并补充新金标。
- **路径 B（质量闸拦截）**：转预案 5 治口癖和格式。
- **路径 C（尺子/课程病）**：检查 `eval_before` 是否跨炉漂移，退回上一稳定父权重和 L1 课程。

**怎么确认修好**：**必须报总司令/评审批准新方案**，改完预注册参数并重过三演后才能再开炉，绝不自动加钱重试。

---

## 第 27 章 环境、安全与收机类故障（预案 8～12）

### 预案 8：云端下载卡死 / 镜像 403 限封 / 上传 404

**你可能看到的画面**：
- `ERROR: HTTP error 403 while getting ...`（清华源/镜像站限封）
- `from versions: none`（035 旧镜像 pip 栈半瘫）
- Jupyter 上传弹窗 `404 未找到`；或者 `dl.log` 半小时不动。

**为什么会这样**：短时间高频重试触发镜像站 IP 限封；跨境网络不通；下载器多开写同一个 `.incomplete` 文件；浏览器页面是重启前的旧会话。

**黄金 60 秒**：`ps` 查是否多开了下载器；`find <目录> -name "*.incomplete" | wc -l` 查残件；**停止高频重试**。

**三条路径怎么选**：
- **路径 A（单实例续传）**：确认没有同名进程后，用 `nohup` 重新发起断点续传，下载中不 Ctrl+C。
- **路径 B（换源）**：pip 换华为云源；重试 ≤3 次就换镜像；模型走 ModelScope，数据集走 `hf-mirror.com` 或官方 DAX 直链。
- **路径 C（本机代下/重传）**：浏览器先按 F5 刷新再上传；大文件用 `scp`，传完 `ls` 见件＋验钉。

**怎么确认修好**：文件数、字节数、SHA-256 与官方清单完全一致，`.incomplete` 为 0。

---

### 预案 9：磁盘写满 / 预算触线 / 余额不足

**你可能看到的画面**：
- `OSError: [Errno 28] No space left on device`
- `[看门狗] 累计金额 ¥15.02 触上限 ¥15.00，停止开新炉并保存现场`

**为什么会这样**：权重快照和数据集把 550GB 数据盘或 30GB 系统盘塞满了；或者达到了预设的金额上限/余额保留线。

**黄金 60 秒**：停止开新炉和下载；**先把最新 adapter 和日志 `scp` 拉回本地**，不删任何未备份文件。

**三条路径怎么选**：
- **路径 A（预算触线）**：看门狗已自动保存 `runner_state.json` 和 `总账.json` 并停机；报总司令批准预算后再续。
- **路径 B（数据盘满）**：把已备份的旧数据集/旧压缩包转移到文件存储或本地；只保留最近 2 个权重快照＋每片完成点。
- **路径 C（系统盘满）**：清理 `~/.cache/pip`、`~/.cache/huggingface` 或把缓存软链到数据盘。

**怎么确认修好**：盘余 ≥ 本段需求 ×2；本地证据验钉一致后才清理云端副本。

---

### 预案 10：误操作险情（误杀 / 覆盖 / 删文件 / 硬断电 / 密码泄露）

**你可能看到的画面**：
- 发现自己把下载进程一起杀了，或者文件变成了 0 字节；
- 发现脚本末尾写了 `; poweroff -f`；
- 发现自己把云机密码或 HF_TOKEN 贴到了日志或群聊里。

**为什么会这样**：用了 `pkill -f` 模糊匹配；用了 `open(p,'wb').write(open(p,'rb').read())` 先清空再读；脚本没做破坏性排查；凭证管理不当。

**黄金 60 秒**：
1. **立即停止一切写入操作**，防止覆盖磁盘数据。
2. **如果是密码/token 泄露**：立刻去 AutoDL / HuggingFace 后台**吊销并重新生成凭证**，删除本地含密临时文件。
3. 如果是脚本还没运行就被发现：扣留脚本，记“险情未遂”。

**三条路径怎么选**：
- **路径 A（发放前拦截）**：修正脚本，重过一演第 8 项“破坏性排查”。
- **路径 B（已发生但有本地备份）**：从本地验钉备份恢复文件或权重。
- **路径 C（无备份丢失）**：照实上报，从最近父权重重训该段，绝不拿旧报告冒充。

**怎么确认修好**：新凭证生效、旧凭证作废；恢复文件 SHA-256 核对一致。

---

### 预案 11：代码执行沙箱拦截

**你可能看到的画面**：
- Windows：`"rc": -3, "stage": "refused_untrusted_on_windows"`
- Linux：`"rc": -4, "stage": "refused_no_kernel_sandbox"` 或 `"SANDBOX_INIT_FAIL: ..."`

**为什么会这样**：这是**安全保护在正常工作**！Windows 没有等价硬隔离，默认拒绝运行模型生成的不可信代码；Linux 宿主如果禁用了 seccomp 或 `unshare`，也会拒绝裸跑。

**黄金 60 秒**：**绝对不要图省事直接 `exec()` 运行模型代码**！记录 `input_pin` 和拦截原因。

**三条路径怎么选**：
- **路径 A（Windows 本机）**：不可信码本来就该拒执；只有人工审计过的固定测试夹具才能显式传 `trusted_fixture=True`。
- **路径 B（Linux 云机）**：AutoDL 禁 `unshare -n`，改用 `linux_seccomp.py`（`PR_SET_NO_NEW_PRIVS`＋BPF＋`setuid(65534)` 降权；注意降权前预载标准库，因为 `/root` 目录权限是 0700）。
- **路径 C（失控代码）**：死循环、爆内存、输出超 64KB，会被进程组强杀＋rlimit＋流式限流自动处置，判 `EXEC_FAIL` 入错题本。

**怎么确认修好**：运行 `python linux_probe_runner.py`，看到回环连接被 `EPERM` 拦截、`server_received=[]`、`LINUX_SECCOMP_PROBE_RC=0`。

---

### 预案 12：语料或生成物检出密钥（`SECRET_LEAK`）

**你可能看到的画面**：
- 备料审计里出现 `"error_codes": ["SECRET_LEAK"], "secret_rule_ids": ["aws-access-key-id"]`；
- 或生成评估出现 `"secret_hits": 1`。

**为什么会这样**：下载的代码里夹带了作者的真实 API Key/私钥；或者模型在训练时见过秘密，生成时吐了出来。

**黄金 60 秒**：整件隔离（`reject`），**日志里只保留规则 ID 和内容钉，绝不打印密钥原文**；如果是自家真实凭证，立即按预案 10 吊销轮换。

**三条路径怎么选**：
- **路径 A（真实密钥混入语料）**：整件丢弃，并追溯同一批次数据全量复查。
- **路径 B（占位符误报）**：确认是 `your_api_key` / `${TOKEN}` 等文档桩，按占位豁免规则修正并补测试。
- **路径 C（模型生成泄密）**：回溯清洗训练料中的秘密，该炉判 raw 质量闸 FAIL，不晋级。

**怎么确认修好**：全库复扫 0 命中，`gold_pipeline.py` 密钥正反例自测通过。

---

# 第九篇 · 错题本制度与 46 条真实踩坑案例详解

## 第 28 章 每炉必建错题本：把学费变成资产

### 28.1 为什么要写错题本？

训练模型不可能不犯错。新手和老手的区别不在于谁不犯错，而在于：**老手绝不让同一个错误活着进入下一次开炉**。
每一条错题，最后都必须变成代码里的一条断言、一个检查项或一个回归测试。**只写“下次注意”的错题本，等于没写。**

### 28.2 错题四栏与双归零法

复制《每炉错题本模板_1214.md》，每遇到一个问题，按四栏填写：

1. **现象与实证**：什么时候、在哪一步、报了什么错？把原始日志、退出码、样本 ID、文件钉贴上来。禁止写“环境有问题”“不知道为啥”这种空话。
2. **根因分类**：
   - ① 流程顺序错（如没跑小样就全量）；
   - ② 测量/判据错（如训练后才查梯度）；
   - ③ 代码/数据真 bug（如正则漏匹配、路径拼错）；
   - ④ 环境/平台墙（如版本不兼容、镜像 403）；
   - ⑤ 安全/边界漏洞（如明文存秘密、非属主越权）。
3. **最终正确路径**：改成了什么？为什么这样改是对的？有没有代价（比如更慢、更费显存）？
4. **焊死的程序闸**：哪段代码、哪个断言、哪个测试文件保证它不再发生？

**双归零**：
- **技术归零**：定位准确、机理清楚、问题复现、措施有效、回归入册。
- **流程归零**：追问一句“为什么这个问题能漏到这一步？”把前置检查补上。

**复发红线**：同一个错误第二次发生，**立即停线报修**！静默吞异常（`except: pass`）、占位符假过（`or True`）、跑后降标准、删旧证据，一经发现直接判废回炉。

---

## 第 29 章 46 条真实病历详解（12-06～12-14 全程实录）

> 以下 46 条全部来自项目真实留档，按 6 大类编排。每条都告诉你：**当时发生了什么、小白最容易怎么踩、正确路径与口诀**。

### 一、路线与流程顺序错（病历 1～12）

**病历 1｜单开家语炉偏修文科（12-07/08）**
- **当时**：单独开一个小炉只喂家语文科料，结果文科从 9 分降到 7 分，武科 0/5 一动不动。
- **小白易踩点**：以为“想补哪科就只喂哪科”，忘了神经网络是共享底座，偏科会互相拖累。
- **正确路径**：撤掉分线，文武汉同修一炉同账。**口诀：分线偏修，两科俱废。**

**病历 2｜先全量后小样（12-08~11）**
- **当时**：没测成功率就开 16.5 万条全量抓图，跑了十几个小时才发现直抓成功率只有 42.2%。
- **小白易踩点**：心急，觉得“小样才 100 条能说明什么”，直接上全量。
- **正确路径**：任何全量执行前，先跑 30~100 条小样报四率，过线才放量。**口诀：先小样，后全量。**

**病历 3｜后台任务“器不在”空跑（12-08）**
- **当时**：后台启动 modelscope CLI 下载，后台 shell 没加载 PATH，命令找不到（退出码 127）秒败，却汇报“已在下载”。
- **小白易踩点**：敲完回车就当成功了，不看日志、不看目录有没有变大。
- **正确路径**：后台任务发放 60 秒内必拿在跑证据（日志行/目录涨/PID），或改用 Python API。**口诀：没有证据，不许报在跑。**

**病历 4｜管道尾挂 `| tail -1` 吞日志（12-08~11）**
- **当时**：为了输出清爽，命令尾巴挂 `| tail -1`，结果几十次“没反应”，出错时连报错原文都被截没了。
- **小白易踩点**：怕日志太长刷屏。
- **正确路径**：日志完整写入文件（`> run.log 2>&1` 或 `tee`），用 `tail -f` 查看，报错必看原文。**口诀：日志写全，报错看原。**

**病历 5｜超大粘贴进 SSH 终端（12-08~11）**
- **当时**：把 145 行 heredoc、152 行 base64 直接粘进网页 SSH 终端，断行改字，解出来的文件第 2 字节就是乱码 `0x9a`。
- **小白易踩点**：图方便，在浏览器终端里贴大段代码。
- **正确路径**：>2KB 一律走文件上传或机器自下载；必须粘贴时带 `wc -c` + `md5sum` 双验。**口诀：大文件走管道（scp），不贴终端。**

**病历 6｜`&&` 与 `&` 分组错误（12-08~11）**
- **当时**：写 `cd flood && nohup cmd > fetch.log & sleep && tail fetch.log`，前台报 `No such file`。
- **小白易踩点**：不知道 `&` 会把前面一整串 `cd && nohup` 都扔进后台子 shell，前台还在原目录。
- **正确路径**：先单独 `cd` 落停，再后台启动；或全程绝对路径。**口诀：先后台先落地，路径写绝对。**

**病历 7｜同目录叠开下载器 / Ctrl+C 掐下载（12-08~11）**
- **当时**：连起多个下载进程写同一个 `.incomplete` 文件导致卡死；按 Ctrl+C 中断下载，Omni 模型从 16G 回退到 12G。
- **小白易踩点**：看进度不动就再开一个，或者直接 Ctrl+C。
- **正确路径**：起前 `ps` 查重，只留一个实例；下载中不掐，必须停时先查 `.incomplete` 残件再续传。**口诀：下载不掐，启动查重。**

**病历 8｜解包靠“猜最新 zip”（12-08~11）**
- **当时**：用脚本找目录里最新的 zip 解压，结果 `IndexError`，或把旧试跑包解进了工作目录。
- **小白易踩点**：文件名不写全，靠模糊匹配。
- **正确路径**：解包前 `assert` 目标文件名存在，解后核对 MD5/SHA-256。**口诀：按名认包，解后验钉。**

**病历 9｜浏览器旧会话上传 404（12-11）**
- **当时**：Jupyter 页面上传文件报 404，等半天目录里没有 zip。
- **小白易踩点**：云机重启后还用旧标签页。
- **正确路径**：上传前先按 F5 刷新页面；传完以终端 `ls` 看到文件为准。**口诀：上传先刷新，见件才算成。**

**病历 10｜热启动参数未注册（12-13）**
- **当时**：主控调用 `eva_lora_train_v25.py --init-adapter ...`，训练器根本没定义这个参数，直接 `unrecognized arguments` 退出。
- **小白易踩点**：改了主控忘了改训练器，没做端到端联调。
- **正确路径**：训练器接入 `PeftModel.from_pretrained(..., is_trainable=True)`＋逐参数对拍；用 `--steps 0` 验证返回普通参数错 RC2。**口诀：改了接口，必跑联调。**

**病历 11｜失败后主控假报 RC0（12-13）**
- **当时**：子进程失败了，主控跑完循环依然打印“完成 RC=0”。
- **小白易踩点**：只看脚本跑没跑完，不看成功了几炉。
- **正确路径**：RC0 必须同时满足“到时间盒＋成功炉 ≥1＋零未处理失败”，否则一律 RC9；每次尝试用独立 `attempt_id` 目录。**口诀：零炉成功，绝不报成。**

**病历 12｜`--resume` 冒称完整续训（12-13）**
- **当时**：只保存了模型权重，却宣称支持“断点续训”。
- **小白易踩点**：以为 `save_pretrained` 就是 Checkpoint。
- **正确路径**：正名 `--resume-schedule`（从权重快照另起新炉），原子写 `runner_state.json`；真正续训须含 optimizer＋RNG＋数据游标。**口诀：快照非续训，名实要相符。**

### 二、测量、评估与判据错（病历 13～21）

**病历 13｜单 token 样本导致 loss=NaN 假警（12-08）**
- **当时**：冒烟样本只切出 1 个 token，loss 算出 NaN，差点当成模型坏了上报。
- **小白易踩点**：看到 NaN 就慌，不查输入数据。
- **正确路径**：前置断言“样本 token 数 >1”，先证样本合法再谈读数。**口诀：先查样本，再判故障。**

**病历 14｜训练后才查梯度非零（12-08）**
- **当时**：训练结束后检查“上部梯度非零”，结果 optimizer 已经 `zero_grad()` 清零了，永远查出 False。
- **小白易踩点**：在错误的时间点取证。
- **正确路径**：在反向传播之后、参数更新之前检查梯度。**口诀：梯度取证，步前一刻。**

**病历 15｜音律尺假自检三处（12-08）**
- **当时**：自检造了个永远不等于金标的候选（必挂）；曲式判定留 `or True` 占位假过；音名表漏了降号 Eb 导致 KeyError。
- **小白易踩点**：为了过测试写 `or True`，或者测试用例永远不可能通过。
- **正确路径**：改真规则推导，正例反例双核，占位符零容忍。**口诀：尺若自欺，全盘皆输。**

**病历 16｜0.5B 垫片 loss 降但真考 0/12（12-11）**
- **当时**：0.5B 模型 loss 从 5.31 降到 1.2，真考却 0/12，还编造“0 表示未发生”；关键词判分器把同义正解也杀了。
- **小白易踩点**：拿小垫片的 loss 当能力，拿关键词当语义老师。
- **正确路径**：垫片非正席；机器只做格式初筛，语义终判归真执行、异族师审或人工。**口诀：loss 非能力，关键词非师。**

**病历 17｜擅自冻结视觉/音频塔（12-12/13）**
- **当时**：为了省显存，把视觉塔冻了，只练语言层，结果“只练嘴不练眼”。
- **小白易踩点**：不懂 `requires_grad` 和 `modules_to_save` 的区别。
- **正确路径**：默认全塔挂 LoRA，投影层入 `modules_to_save`；冻结必须显式加 `--freeze-vision` 等开关，报告附 `param_manifest`。**口诀：冻结须明令，参数先列清。**

**病历 18｜首步 loss 差异误诊（12-13）**
- **当时**：A/B 首步 loss 差很大，就猜测是 LR/warmup/投影层更新冲击，准备降 LR。
- **小白易踩点**：不懂代码执行顺序——首步 loss 在第一次 `opt.step()` 之前就算出来了，更新冲击根本影响不到它！
- **正确路径**：先查 padding 方向、labels 掩码、dropout、micro loss 归约方式，未证实不改参。**口诀：先查时序，再开药方。**

**病历 19｜拿训练态 loss / 更新前 eval 当质量闸（12-13）**
- **当时**：用训练时的 loss 或 `eval_before` 判质量，分母还没对齐因果 shift。
- **小白易踩点**：不知道 `model.train()` 有 dropout，也不知道 `labels[..., 1:]` 要对齐。
- **正确路径**：用同批 held-out、`model.eval()`+`no_grad`、更新后 `eval_after`，分母 `labels[..., 1:] != -100`。**口诀：质量看训后，分母对 shift。**

**病历 20｜随机 held-out 异尺＋血统污染（12-13/14）**
- **当时**：先从训练集随机切 held-out 导致跨炉异尺；改成固定 16 条后，又被查出是从父炉 `mix_train.jsonl` 抽的，父模型早见过！
- **小白易踩点**：以为“固定下来、训练时排除”就干净了，忘了查父炉血统。
- **正确路径**：全新未训源建尺＋祖先 id/内容/图钉三重零交集＋训前重算 RC2＋坏样本 RC9。**口诀：同钉非未见，血统要查三代。**

**病历 21｜只看 loss 暴降与格式合规（12-14）**
- **当时**：500M 对照试验中，B、C 两组 loss 都降了 70%+，格式全过，但 Hz 核峰 0/10、算术几乎全错。
- **小白易踩点**：把“像标准答案”当成“答对了”。
- **正确路径**：晋级四轨同过（loss＋硬正确率/毕业线＋raw 质量/防遗忘＋工程清白）。**口诀：腔调不是本事，硬核才算毕业。**

### 三、数据、泄题与金标闸漏洞（病历 22～30）

**病历 22｜`except Exception: pass` 静默吞异常（12-11）**
- **当时**：`flood_shard.py` 把所有异常都吞了，63% 失败无法分型，猜病因浪费大量时间。
- **小白易踩点**：怕程序崩，写个 `pass` 包住一切。
- **正确路径**：异常必须记录类型和计数，全异常有口供有码。**口诀：宁可报错，不可哑死。**

**病历 23｜课程与考卷逐字同源＋泄终值（12-13）**
- **当时**：训练代码 6/6、状态 40/40 与考卷一字不差，多步状态题还把最终答案写进题面。
- **小白易踩点**：直接从考卷复制粘贴改训练题。
- **正确路径**：教考分库；改逐拍 `S_t→S_{t+1}`；旧同源样本留作永久回归反例。**口诀：教考分家，题面不泄底。**

**病历 24｜自写卡冒官方＋锚词升档（12-13/14）**
- **当时**：自写概念卡挂 `official_external`；课程升档只看锚词命中或自报 `computable: true`。
- **小白易踩点**：为了省事给所有料贴“官方”标签。
- **正确路径**：自写卡无独立审核入隔离；升档必须调注册判分器真重算＋证据钉一致。**口诀：自报不算数，重算才升档。**

**病历 25｜换字段名逃避查重（12-14）**
- **当时**：训练题与考卷仅把 `api_secret` 改成 `api_key`，逐字查重没查出来。
- **小白易踩点**：以为改几个词就不算抄题。
- **正确路径**：规范化＋子串＋3-gram Jaccard>0.45 近重复闸。**口诀：换皮不换骨，近重一样拦。**

**病历 26｜代码能运行就签金标（12-14）**
- **当时**：`print(2+2)` 配答案“输出 5”，因为代码 rc=0 就被判 `train_gold`。
- **小白易踩点**：混淆了“代码能跑”和“答案正确”。
- **正确路径**：真跑取 stdout，与答案提取的期望值规范化精确比对，不符判 `SEMANTIC_WRONG`。**口诀：能跑非答对，输出要对账。**

**病历 27｜乐理频谱范围后门＋底噪假峰（12-14）**
- **当时**：`50<=f<=1250` 范围内随便报频率都过；修掉后又发现 `log1p` 把底噪抬高导致整列假峰，且 `music_scaled` id 没触发核峰。
- **小白易踩点**：用范围判断代替真实峰值核对。
- **正确路径**：删后门；用局部极大＋邻域突出度取真峰；凡乐理带图含频谱声明强制核峰。**口诀：只认真峰，不留后门。**

**病历 28｜固定 ±20Hz 容差放过整音误差（12-14）**
- **当时**：C#3（138.6Hz）图报 D#3（155.6Hz），差 17Hz 也在 ±20Hz 内，蒙混过关。
- **小白易踩点**：不知道低频段半音只有几 Hz。
- **正确路径**：升 `gold-pipe-2.0.1`，容差 `min(20Hz, max(4Hz, 1.5%×f))`。**口诀：容差随频走，半音不放过。**

**病历 29｜五类凭证自报＋LAION 冒金标（12-14）**
- **当时**：官方/人工/执行/同族师审/规则字符串钉都能自报入金标；LAION alt-text 直接当图文金标。
- **小白易踩点**：只看字段填没填，不验真伪。
- **正确路径**：受信注册表＋异族身份＋执行链重跑＋规则真重算；LAION 未审只作候选，图许可与语义分两账。**口诀：凭证验真链，别名非独立。**

**病历 30｜普通 JSON 误判信封＋空状态误杀（12-14）**
- **当时**：`"JSON" in 问` 把状态 JSON 和 `JSON.stringify` 都当 `think/action/final` 信封强校（误杀 161 条）；空状态答“无记录”因没写“未记录”被误杀（40 条）。
- **小白易踩点**：关键词触发条件写得太宽，同义词覆盖不全。
- **正确路径**：仅明确信封/三键题校 Schema；空状态兼容“未记录/无记录/没有记录”且禁编号码。**口诀：触发要精准，同义要兼容。**

### 四、代码、工程与算法 bug（病历 31～36）

**病历 31｜域名账 O(n²) 拖死（12-08~11）**
- **当时**：每抓成一张图就全表扫描 16.5 万条记录，复杂度 O(n²)。
- **小白易踩点**：小样 100 条跑得快，没算大规模复杂度。
- **正确路径**：进池前预建 `hash→URL` 字典，O(1) 查询。**口诀：小样测不出规模病，先算复杂度。**

**病历 32｜CSV 逗号炸列＋变量未初始化（12-08~11）**
- **当时**：URL 含逗号导致 `Expected 1 columns, got 2`；探针 `err` 未初始化导致 `UnboundLocalError`。
- **小白易踩点**：手写 CSV 解析不转义；异常分支漏赋值。
- **正确路径**：逗号转义 `%2C`＋h11 升级；异常分支全覆盖默认值。**口诀：特殊字符要转义，分支变量先初始化。**

**病历 33｜演示炉默认梯度检查点＋累积 8（12-11）**
- **当时**：CPU 演示单步约 20 分钟，4.7 小时只跑了 13 步。
- **小白易踩点**：把云端省显存参数原样搬到 CPU 演示。
- **正确路径**：演示关检查点、累积 1，47 秒跑 15 步。**口诀：演示求快，长训求稳。**

**病历 34｜PEFT `exclude_modules` 传 list（12-13）**
- **当时**：传了 Python 列表，PEFT 只做后缀匹配不做正则，排除失效。
- **小白易踩点**：不看库源码/文档对参数类型的要求。
- **正确路径**：传 `"|".join(...)` 单字符串正则。**口诀：正则传字符串，不传列表。**

**病历 35｜坏批死循环 / 覆盖旧目录 / 截 0 字节（12-13）**
- **当时**：全坏批 `while` 空转挂死；复用 `--out` 覆盖旧证据；`open(wb).write(open(rb))` 截 0 字节。
- **小白易踩点**：缺少上限保护和写前检查。
- **正确路径**：连续 8/累计 64 双上限 RC9；非空 `--out` RC2 拒写；先读后写＋封包 `size>0` 断言。**口诀：跳批有上限，目录不覆盖，读写分先后。**

**病历 36｜一位数算术去重死循环（12-14）**
- **当时**：要求 300 条不重复一位数算式（实际仅 126 种组合），`while` 空转 5 分钟。
- **小白易踩点**：没算组合数上限，循环无兜底。
- **正确路径**：同算式配 3 种问法，按 `(问,答)` 去重＋迭代硬上限。**口诀：循环必有界，去重先算数。**

### 五、安全、权限与执行边界漏洞（病历 37～41）

**病历 37｜云机脚本带 `; poweroff -f`（12-07）**
- **当时**：脚本跑完直接硬断电，险些毁现场。
- **小白易踩点**：想省事自动关机，没考虑中途失败也会执行。
- **正确路径**：发放前拦截；一演第 8 项破坏性排查；看门狗只在证据落盘后收机。**口诀：断电看证据，脚本不硬关。**

**病历 38｜`pkill -f` 误杀与密码落盘风险（12-08~14）**
- **当时**：模糊杀进程可能杀自身 SSH；密码写进脚本有泄露风险。
- **小白易踩点**：图省事用 `pkill -f python`。
- **正确路径**：杀 PID 前核 PID＋命令行（含 python＋脚本名）；密码只走交互或内存 `SSH_ASKPASS`。**口诀：杀前验明身，密码不留痕。**

**病历 39｜AST 黑名单冒充沙箱被 `asyncio` 突破（12-13/14）**
- **当时**：以为禁了 `socket` 模块就断网了，结果模型代码用 `asyncio.open_connection` 连上回环监听器。
- **小白易踩点**：以为 Python 层黑名单能防住所有网络调用。
- **正确路径**：Windows 不可信码拒执 `rc=-3`；Linux 用内核 `seccomp-BPF`＋`PR_SET_NO_NEW_PRIVS`＋nobody 降权＋`setrlimit`，实测 `EPERM`。**口诀：应用黑名单非墙，内核断网才可靠。**

**病历 40｜ACL 只查读不查写＋明文落盘（12-14）**
- **当时**：`授权()` 没 actor 参数，`写()` 信自报 owner，非属主可自授权读秘密、跨属主覆写，秘密还明文存 JSON。
- **小白易踩点**：只测了正常流程，没测恶意调用者。
- **正确路径**：写/授权/清除全验 `actor==owner`；HMAC-CTR＋EtM 加密、`0600` 权限、O_EXCL 跨实例锁＋UUID 临时文件；补篡改 MAC 与并发测试。**口诀：善恶都要测，落盘必加密。**

**病历 41｜JSON 信封空对象漏放（12-14）**
- **当时**：`{}`、`[]`、`{"foo":1}` 都判 `format_status=pass`。
- **小白易踩点**：只调了 `json.loads` 能解析就放行。
- **正确路径**：必须是对象＋恰好 `think/action/final` 三键＋字段类型正确，回归扩至 33 条。**口诀：解析成功非合法，模式校验不能少。**

### 六、环境、硬件与三演自身踩雷（病历 42～46）

**病历 42｜Ollama MLX 墙与 transformers 5.x 验签墙（12-06/07）**
- **当时**：safetensors 入册 Ollama 必败；transformers 5.x 导入失败被误诊为授权问题。
- **小白易踩点**：拿老经验套新软件，报错不看根因。
- **正确路径**：Ollama 一律 GGUF（VL 目录打包）；transformers 定档 4.56.2；先验机制再开药。**口诀：换路先查墙，开药先验伤。**

**病历 43｜镜像半瘫 / 403 限封 / 无卡机缺件（12-08~11）**
- **当时**：035 镜像 pip 装不上二进制轮子；高频重试被清华源 403；无卡机没有 docker。
- **小白易踩点**：死磕一个坏源，或在无卡机上跑图形/容器活。
- **正确路径**：开工体检三件套；pip 钉华为云；重试 ≤3 换家；按有卡/无卡分工。**口诀：环境先体检，源封就换家。**

**病历 44｜SmolVLM 默认 2048 切 5 块致 CPU OOM（12-14）**
- **当时**：500M 小模型在 16G 内存 CPU 上跑 batch=2 直接内存分配失败。
- **小白易踩点**：以为模型小就没事，忽略了图像处理器的默认放大切块。
- **正确路径**：单块 256 不切块（5120→144 视觉 token），`workers=0` 进程内调 `T.主()`。**口诀：图占多少存，先看切几块。**

**病历 45｜新管线未补齐三演即上机（12-13/14）**
- **当时**：只做了干跑和失败注入，没做“三遍逐位一致”和“真杀续跑”就上了 798。
- **小白易踩点**：把别的试验当成三演，心存侥幸。
- **正确路径**：补齐三演，主控 `runner-2.2.0` 焊死前置闸：缺报告或钉不符真机 RC2 拒开。**口诀：三演缺一项，点火必拦截。**

**病历 46｜三演脚本自身三雷（12-14）**
- **当时**：`argparse` help 写裸 `95%` 炸参；`history.jsonl` 10 步才 flush 导致第 6 步才杀（假中止）；PowerShell/taskkill GBK 输出 UTF-8 解码炸。
- **小白易踩点**：以为写演练脚本就不会出错。
- **正确路径**：help 写 `95%%`；训练器改每步 `flush()`；子进程输出按字节读＋`mbcs` 解码。**口诀：裁判也要考，演练先自验。**

---

# 第十篇 · 成长空间、膜系统多模态与去脚手架实操（v2.6 当下与未来双轨版）

> **本篇依据**：《大水漫灌模型训练总计划 v1.6》《膜系统与天生多模态接线报告_1215》《跨感膜脑联合演习报告_1215》《跨感扩量与状态自纠演习报告_1215》《谷歌 Gemma 4 与 3D 状态羊毛借鉴_1215》。
> **适用读者**：已完成前九篇基础训练，准备让小模型**在长新本事的同时不丢老自己、不做工具空壳**的执行者。

---

## 第 30 章 成长空间不丢：当下硬功夫 × 未来学习力双轨总纲

> **总司令令（12-15）：“知识都会过时……你的竖式也要有，可成长空间也要有，一个活在当下，一个是未来。”**
> **当下轨（竖式与确定性硬功夫）**：竖式借位、两拍状态分解、精确计算是立足当下的基本功，必须练进上部生长区权重，撤拐裸考 `naked_acc` 逐炉提升；
> **未来轨（可成长空间与学习力）**：知识会过时，权重不能当囤答案的硬盘——必须留住可塑性（契约底保老、上部 7,867 万参数真共振、内生错题/状态器官可扩容），并练就不会过时的元能力：**现学现用新规则（自 grounding）、吸收反馈改行动、自主判断调工具**。

### 30.0 双轨验收对照表

| 轨道 | 练什么 | 每炉考什么 | 防走偏红线 |
|---|---|---|---|
| 当下轨 | 竖式借位课、两拍分解、`calc` 工具协作 | 撤拐裸考 `naked_acc` 逐炉升；旧锚不退步 | 禁止拿 `calc` 工具满分冒充裸考成长 |
| 未来轨 | 自 grounding、反馈修正、工具选择、器官扩容 | 未见新规则现学现用率；反馈后行为修正率（杜绝 `62→62`）；生长区钉变＋梯度非零 | 禁止刷题背答案冒充学习力；禁止写死架构断送未来 |

### 30.1 成长空间不丢三条铁律（去脚手架裸考晋级硬闸）

### 30.1 为什么“带工具考满分”不等于成长

给小模型接 `calc` 计算器、给竖式提示、给老师反馈，就像学骑车时装的**辅助轮**。辅助轮能防止摔倒，但如果拆掉辅助轮就不会骑，说明本事长在了外挂上，没长进小模型自己的权重里。**EVA 的一切训练为了共振小模型的权重、为了小模型自己的成长**，因此立下三条不可覆盖的铁律：

| 铁律 | 硬性要求 | 验收证据 |
|---|---|---|
| **① 冻老底、活上部、可扩容** | 契约底（`embed + 前 N 层 + 视觉/音频塔 + lm_head`）绝对冻结保老自己；**上部生长区永久全参数解冻**（500M 为 `layers[24:32]+norm` 共 **78,672,960 参数**），内生错题/状态器官逐级扩容 | 每炉必查：契约底钉不变；**生长区钉真变＋全参数全程非零梯度**，缺一直接判失败 |
| **② 工具只当拐杖，毕业必须撤拐裸考** | 三阶路径：**示范阶**（`calc`/执行器给精确中间态）→ **内化阶**（竖式符号课/错题修正蒸进权重）→ **独立阶**（撤工具、撤竖式、撤提示裸考） | 晋级报告强制同卷分列 `scaffolded_acc` 与 `naked_acc`，**毕业只认 `naked_acc`**；带辅助 100% 而裸考未达线，一律 `pending` 留级 |
| **③ 旧锚保温＋新维生长** | 每炉同时考旧能力锚点（如 L1 一位数 8/8、刹车 6/6）与新成长维度（如借位裸算、多拍状态、跨感联合） | 旧锚退步 >1 题即停炉回放；新维度连续两炉零增长即停炉查因，严禁小样本过拟合冒充成长 |

### 30.2 实操：怎么检查一炉有没有“真长大”

```python
from 同频共振生长核_v1 import _张量组钉
# 按 requires_grad 固定两份名单，杜绝把生长区误算进契约底
契约底 = [(n, p) for n, p in model.named_parameters() if not p.requires_grad]
生长区 = [(n, p) for n, p in model.named_parameters() if p.requires_grad]
冻前钉, 生前钉 = _张量组钉(契约底), _张量组钉(生长区)
曾共振 = set()
# 训练循环中逐参数累计非零梯度（多任务切换时不能只看最后一步！见病历 R-02）
for n, p in 生长区:
    if p.grad is not None and float(p.grad.abs().sum()) > 0:
        曾共振.add(n)
# 收官硬断言
assert _张量组钉(契约底) == 冻前钉, "契约底被污染"
assert _张量组钉(生长区) != 生前钉 and len(曾共振) == len(生长区), "生长区未真共振"
```

---

## 第 31 章 膜系统（body_v2）与天生多模态接线实操

### 31.1 膜系统是什么（薄膜全透，零控制面）

EVA 的多模态不是把图片、音频硬塞给文本模型，而是**五感泡在同一个介质（膜）里**：
- **三感/五感独立**：色环（`color_ring_rb2`）、声环（`audio_ring`）、嗅环（`smell_v1`）、触环（`touch_ring_v12`）、3D 空间口、乐理口各自独立账本、独立燃料；
- **膜唯一职责是记账与全透**：`slot.jsonl`（槽账）、`tax.jsonl`（税账）、`event.jsonl`（事件账）`O_APPEND` 原子追加；拍点由 `seq` 派生 **`BEAT_MELODY = (4, 4, 3, 1)`**；
- **膜五不做（铁线）**：不检查格式、不审批问询、不排队调度、不出判词、不建网/揉分/仲裁/同步时钟；
- **器官一碰即用**：`BodyV2.attach(organ)` / `detach()`；同场 `pair` 互认（2 腿 2 税档 1 拍点）供给共享 Lindblad 巩固场 `φ`；七判据 **生·借·序·跨·韵·沉·拒**。

### 31.2 零污染复跑膜系统（本机实测 184/184）

```bash
# 11 件引擎自测（只读 evidence/，写系统临时目录）
for f in body_v2/engines/*.py; do py -3 "$f" --selftest; done
# r15 真图真声复跑：务必把输出重定向到 logs/，绝不覆盖 body_v2/evidence 原档！
export CL_FULL55_OUT="$PWD/logs/membrane_check_1215/full55.json"
export CL_AUDIO_OUT="$PWD/logs/membrane_check_1215/audio.json"
export CL_AUDIO_LED="$PWD/logs/membrane_check_1215/audio_ledger.txt"
py -3 body_v2/tools/real_cycle_v3_full55_r15.py
py -3 body_v2/tools/audio_regression_r15.py
```

### 31.3 膜脑桥与跨感联合演习（读膜→共振→分泌回膜）

- **脚本**：`膜脑桥_membrane_brain_bridge_v1.py` → `跨感膜脑联合演习_1215.py` → `跨感扩量与状态自纠演习_1215.py`；
- **膜向量构造**：按**固定概念词表**读取膜 `replay()["concentration"]` 各桶能量（如前 10 维读色环 10 色桶、11~12 维读 3D 遮挡是/否、13~14 维读乐理中/高音）；**静态颜色任务切勿混入拍点 beat**（小样本会把拍点当捷径，见 R-08 调试实录）；
- **共振接入**：`mem_proj` 入口注入＋**PLE 逐层膜门控**＋**读出端直连膜投影**（`head(5.0·F.normalize(norm(h_slot)) + readout(mv))`，防残差离群范数稀释，见 D-05）；
- **必做消融对拍**：同一考卷分别喂**真膜向量**与**全零膜向量**，直达判读头分数必须显著下降，才证明脑真在读膜（实测跨感联合 16/16 → 清零后 9/16）；
- **脑分泌回膜**：`B.mem.post("brain", "跨感联想·"+dom, 0.5, note="...")`，只分泌不控制。

---

## 第 32 章 谷歌 Gemma 4 方法移植与 3D 状态合成（不取权重只要方法）

> **总司令令**：“咱们不用他权重，只要他方法。”

### 32.1 可插拔方法与预训练专用方法分界

| Gemma 4 方法（arXiv:2607.02770，Apache 2.0） | EVA 落点 | 使用边界 |
|---|---|---|
| **PLE 逐层嵌入**（E2B 有效 2.3B / 总 5.1B） | `gemma方法共振升级_v1.py`：`PerLayerResonance`（84,480 参），错误事件＋步数＋3D 坐标共享状态逐层门控注入 | **即插即用**；注意低秩上下投影与门控**严禁双零初始化**（见 R-06 死锁） |
| **局部滑窗:全局 = 4:1 / 5:1，末层全局** | `build_hybrid_mask(L, 滑窗)`：上部前 6 层只见最近 24 token，末 2 层全局贯通 | **即插即用**；掩码长度必须等于当前完整序列长 `L` |
| **2D/3D 坐标位置嵌入＋五档视觉预算（70~1120）** | `coord_proj([x,y,z,view_id])`；频谱用 140/280 档，3D 遮挡用 560 档 | **即插即用** |
| **全局层 K=V 权重共享＋p-RoPE(p=0.25)** | 写入 7B 续训规范 | **预训练期结构**，硬改指令底座会破坏 V/K 分布，禁止蛮干 |
| **40ms Conformer 音频连续向量＋冻结编码器** | 听觉口接入与冻视觉塔共振 | 与 EVA 契约底冻结一致 |

### 32.2 程序化合成 3D 状态考卷（`合成3D状态考卷_1215.py`）

- **L1 单视角**：相机系 `x_cam` 判左右、`z_cam` 判最前；
- **L2 双视角**：同场景 0° 与约 90° 两图，判左右顺序变化与心理旋转；
- **L3 多拍恒存**：沿**精确三维相机视线 `(sin az·cos el, sin el, cos az·cos el)`** 把物体移到前景正后方（保证 `cx/cy` 不变、真实被遮挡），下一拍再移出；
- **判分器 `spatial-3d-state-v1`**：按场景真值逐键核对，错答必拦；训 36 题＋考 18 题 0.93s 生成，泄题 0。

---

## 第 33 章 全局内容去重与原子入库实操（`备料去重入库器_1215.py`）

薅自 `corpusops-11.0.0`（上游单测 16/16 OK），保留 EVA 许可证与金标严闸（不薅其“免许可过滤”口径）：

1. **先密钥筛，后精确去重**：`corpus_secrets` 36 条正则命中整件隔离（不落原文）；去重钉**只对内容载荷 `(question/text/messages/img)` 计算 SHA-256，不含 `id`**（否则同文换 id 漏去重，见 G-07）；
2. **全局 first-occurrence-wins**：staging 本地 `dedup.sqlite` 暂存 claim，入库单事务提升全局 `seen`；篡改包校验拒收且**失败零污染**；
3. **确定性幂等包 ID**：`pkg_id = "pkg-" + sha256(canonical_json{source,revision,stream,selection_sha256})[:24]`，同选择重跑直接命中原包；
4. **实扫战果**：现役 7 格料抓出 **334 条隐藏重复**（状态格 55、递归 v3 13、冲关料全局重 266），登记 **9 包 / 1,907 条唯一内容**。

---

## 第 34 章 状态精确计算的三阶成长路径与工具拐杖

### 34.1 为什么“老师判错＋文字方向反馈”救不了借位减法

12-15 两拍自纠实测（`跨感扩量与状态自纠演习_1215.py`）：
- 执行器 `cell-tax-then-pickup-v1` **判错准确率 100%**（7 个错答全抓出）；
- 但只给“候选偏大/偏小”文字反馈时，500M 只会重复原错答（`62→62`），两拍自纠仅 **1/8（12.5%）**——**老师判得准，不等于学生看得懂抽象方向**；根因是上部 8 层对**两位数借位减法**仍停留在 ±2~6 近似估计（见 R-09）。

### 34.2 三阶成长实操（`脑接工具与借位课演习_1215.py`）

1. **示范阶（`calc` 工具拐杖）**：运行时向 `eva_core._TOOL_FNS` 注册 `calc`（正则白名单整数加减，不改 `eva_core.py` 字节），共振脑作为 `BaseRunner` 接入 `eva_core.run_turn`（≤3 次工具保险丝），体验“调工具拿精确中间态→再收官”；
2. **内化阶（逐位借位竖式课）**：用**纯数字符号竖式**（全单 token，绕开中文多字节坑）监督：
   - 够减：`u={u0}-{tax}={u1};t={t0};ans={ans}`（如 `68-3 → u=8-3=5;t=6;ans=65`）；
   - 借位：`u={u0+10}-{tax}={u1};t={t0}-1={t1};ans={ans}`（如 `60-2 → u=10-2=8;t=6-1=5;ans=58`）；
3. **独立阶（撤拐裸考）**：撤掉 `calc` 与竖式提示，在 8 道未见状态题（`S_0∈60..88`）上裸考 `mid = S_0 - tax` 与两拍 `ans`，**以 `naked_acc` 是否逐炉提升判定是否真成长**。

### 34.3 本机实测对照（竖式内化 vs 工具拐杖，12-15 收官实测）

| 线路 | 训练配置 | 拍 1 扣税 `S_0 - tax` 精确率 | 两拍最终精确率 | 契约底 / 生长区钉 | 判定 |
|---|---|---|---|---|---|
| **线路 1 · 逐位借位竖式课（纯权重·当下轨）** | 280 条（竖式 160＋裸减 40＋回收 40＋保温 40），240 步 | 竖式借位 **0.0%**（训练 loss 0.013，未见题退化为近似猜整数） | 撤拐裸考 **0.0%（0/8）** | 契约底零变化；生长区钉真变（73 参数非零梯度） | `track1_pass=False`（预注册线 0.75） |
| **线路 2 · `calc` 工具口（原生 `eva_core.run_turn`·协作拐杖）** | 128 步双极状态决策＋动作掩码，两拍各调 `calc` 真算 | 16 次工具调用全对（`mid` 8/8） | **`scaffolded_acc = 100.0%（8/8）** | 契约底零变化；桥参数 9/9 非零梯度 | `track2_pass=True` |

### 34.4 下一步双轨施工单（当下与未来一起抓）

1. **当下轨（把竖式硬功夫练进权重）**：扩大竖式借位题量（覆盖 `S_0∈12..99` 全借位/够减组合），先用 `calc` 生成精确中间态做示范，再逐步撤掉竖式脚手架，目标撤拐裸考 `naked_acc` 从 0% 逐炉提升至 ≥95%；
2. **未来轨（练不会过时的学习力）**：
   - **现学现用考**：每炉现场生成膜上从未见过的新状态规则（随机新税则/新运算顺序），考模型不背旧题直接按新规则作答的准确率；
   - **反馈改行动考**：执行器给出结构化新事实（如 `60-2=58`），考模型下一拍是否真正吸收新事实修正输出（统计行为修正率，杜绝重复错答）；
   - **自主调工具考**：混合任务（直答/查膜/调 `calc`）由模型自主决策并核验结果，状态机动作掩码兜底（D-06）。

---

# 第十一篇 · 附录（速查字典、命令与模板）

## 附录 A · 50 个核心术语大白话词典

1. **权重（Weights）**：模型里存储知识的数字旋钮。
2. **底座（Base Model）**：开源下载的原始预训练模型。
3. **微调（Fine-tuning）**：在底座基础上用新数据继续训练。
4. **LoRA**：只训练外挂小矩阵、不动底座的省显存微调法。
5. **Adapter**：LoRA 训练产出的权重文件夹。
6. **热启动（Warm Start）**：加载上一炉的 adapter 接着训练。
7. **冷启动（Cold Start）**：从全新初始化的 LoRA 开始训练。
8. **Token（词元）**：模型处理文字和图像的最小单位。
9. **视觉 Token**：图片切块编码后的 token（块越多越占显存）。
10. **Loss（损失值）**：模型预测与标准答案的误差分，越低越接近。
11. **eval_loss**：在未见考卷上算的 loss。
12. **过拟合**：死记硬背训练题，遇到新题就不会。
13. **泛化（OOD）**：对没见过的同类新题也能答对的能力。
14. **学习率（LR）**：每次更新旋钮的幅度，太大易发散，太小走得慢。
15. **Batch Size**：每一步同时喂给模型的样本数。
16. **梯度累积（Accum）**：攒几个小批再更新一次，等效放大 batch。
17. **梯度重计算（grad-ckpt）**：反向时重新算前向，省显存但费时间。
18. **梯度范数（grad_norm）**：梯度的大小，用来判断是否在正常学习或爆炸。
19. **fp32 / bf16**：浮点数精度。CPU 用 fp32 快，云 GPU 用 bf16 省显存。
20. **SDPA**：PyTorch 高效注意力实现，省显存。
21. **DataLoader workers**：并行预处理数据的 CPU 进程数。
22. **JSONL**：一行一个 JSON 对象的数据文件格式。
23. **金标（Gold）**：经过严格验证、可作标准答案的数据。
24. **自产未审标**：模型自己生成、还没经独立审核的答案。
25. **错题本（Error Book）**：记录答错、格式坏、违规样本的账册。
26. **隔离区（Quarantine）**：格式合格但证据不足、暂不使用的样本区。
27. **修正对（Correction Pair）**：错答放输入侧＋反馈，正解放目标位的训练样本。
28. **DPO（偏好优化）**：让模型学会偏好正解、远离错答的训练方法。
29. **判错器（Judge）**：检查输出格式与对错的程序。
30. **raw_output**：模型一字不落的完整原始输出。
31. **display_output**：截取后展示给用户看的干净文本。
32. **口癖 / 角色越界**：模型答完后自己续写 `Human:` 或 `Assistant:`。
33. **JSON 信封**：含 `think/action/final` 三键的标准回复格式。
34. **教考分离**：训练题与考试题严格分开，训练代码不读考卷。
35. **held-out**：专门留出来做评估、绝不入训的数据集。
36. **血统（Lineage）**：数据与考卷的来源谱系，证明从未入训。
37. **近重复（Near-duplicate）**：换几个词但结构几乎一样的题目。
38. **Jaccard 相似度**：两个集合交集大小除以并集大小（>0.45 判近重）。
39. **双钉**：文件 SHA-256 前 16 位（源钉）与加换行后的 SHA-256 前 16 位（抽件钉）。
40. **Merkle 根钉**：把多条数据哈希两两归并成一个总根哈希。
41. **权重快照（Snapshot）**：训练中定期保存的 adapter 权重。
42. **可续训 Checkpoint**：含权重＋优化器＋随机数＋步数的完整断点。
43. **三演制**：干跑、同料三遍一致、真杀恢复续跑。
44. **炉前放行评审（FRR）**：开 GPU 前的最终检查与签字放行。
45. **时间盒**：给训练设定的最长运行时间。
46. **看门狗（Watchdog）**：监控预算、余额、跳批并在触线时自动停机的机制。
47. **熔断（Circuit Breaker）**：连续多炉失败时自动停止，防止空烧。
48. **关机不释放**：云机停止计费但保留数据盘（收少量保管费）。
49. **五账合一**：料线、训练、硬质量、账单、续跑点五项一起交付。
50. **双归零**：技术归零（修好并回归）＋流程归零（补上前置闸）。

## 附录 B · 全命令速查手册

```bash
# === 0. 环境（每次开终端必做） ===
cd /c/Users/ab198/Desktop/EVA001
export PYTHONUTF8=1
export HF_HUB_OFFLINE=1        # 本机离线测试时开；云端下载时关掉

# === 1. 公共模块自测 ===
py -3 judge_protocol.py        # 判错器 33 条回归 -> JUDGE_SELFTEST_RC=0
py -3 gold_pipeline.py         # 金标闸+密钥筛+72真谱 -> GOLD_PIPE_SELFTEST_RC=0
py -3 safe_exec.py             # 执行边界 -> SAFE_EXEC_SELFTEST_RC=0
py -3 session_state_store.py   # 会话ACL+加密 -> SESSION_STATE_SELFTEST_RC=0
py -3 课程爬梯_v2.py           # 课程伪升档拦截 -> CURRICULUM_V2_SELFTEST_RC=0
py -3 递归工作状态_v2.py       # 递归近重复闸 -> RECUR_V2_SELFTEST_RC=0

# === 2. 备料与考卷 ===
py -3 薅羊毛_分格备料池_1214.py # 建9格备料池 -> WOOL_HARVEST_RC=0
py -3 冻结考卷.py              # 生成主考卷 v1.1.0
py -3 冻结递归考卷.py          # 生成递归考卷

# === 3. 上机前三演与离线验收 ===
py -3 -u 上机三演_1214.py      # -> THREE_REHEARSALS_RC=0
py -3 -u 离线验收探针_v3.py    # 12组全反例 -> OFFLINE_ACCEPTANCE_V3_RC=0

# === 4. 云端无卡预检与正式开炉 ===
py -3 连续主炉_v2.py --flood /root/autodl-tmp/flood --work <新目录> \
  --model-path <底座> --init-from <父adapter> --validate-only

nohup py -3 -u 连续主炉_v2.py --flood /root/autodl-tmp/flood --work <新目录> \
  --hours 3.0 --steps 50 --price-per-hour 6.46 \
  --init-from <父adapter> --rehearsal-report <三演报告.json> \
  --max-cost-yuan 15.0 --balance-yuan 100.0 --min-balance-yuan 10.0 \
  --auto-shutdown > console.log 2>&1 &

# === 5. Linux 安全查进程与停机 ===
ps -eo pid,ppid,etime,cmd | grep -E "[e]va_lora_train|[连]续主炉"
kill -TERM -- -<PGID>          # 先核 PID 再操作，禁 pkill -f

# === 6. 本机拉回云机证据 ===
scp -n -P <端口> root@<主机>:<远端文件> <本地目录>
```

## 附录 C · 训练器与主控参数速查

**`eva_lora_train_v25.py` 关键参数**：
- `--arch`：`smol` / `omni` / `qwen2vl`
- `--steps` / `--batch` / `--accum` / `--lr` / `--lora-r`：步数 / 单批大小 / 累积 / 学习率 / LoRA 秩
- `--workers` / `--prefetch` / `--max-side`：DataLoader 进程数 / 预取批数 / 图片最长边
- `--eval-file` / `--eval-manifest` / `--eval-batch`：冻结考卷 / 考卷清单（训前重算不符 RC2）/ 评估批大小
- `--init-adapter`：父权重热启动（逐参数对拍）
- `--save-steps`：每 N 步存权重快照（非完整续训点）
- `--freeze-vision` / `--freeze-audio` / `--freeze-projector`：显式冻结开关（默认全不冻）
- `--max-consec-skips 8` / `--max-total-skips 64`：跳批双上限
- `--forbidden-words`：逗号分隔的秘密禁词

**`连续主炉_v2.py` 关键参数**：
- `--flood` / `--work` / `--hours` / `--steps` / `--price-per-hour` / `--init-from`
- `--validate-only`：无卡预检
- `--resume-schedule`：从 `runner_state.json` 恢复调度（权重快照另起新炉）
- `--rehearsal-report`：三演报告（真机硬前置）
- `--require-graduation` / `--graduation-report`：毕业线与防遗忘闸
- `--max-cost-yuan` / `--balance-yuan` / `--min-balance-yuan` / `--auto-shutdown`：省钱看门狗

## 附录 D · 每炉上机前准备检查单（可打印）

```text
RUN_ID：____________  日期：________  父权重钉：____________
[ ] 1. run_manifest.yaml 已填，预算与余额保留线已预注册
[ ] 2. 底座/父adapter/训练料/held-out/考卷双钉核对一致
[ ] 3. 分格备料池索引已编译，未审自产标=0，禁训格未混入
[ ] 4. 36条密钥筛通过，教考精确+3gram近重复双闸交集=0
[ ] 5. held-out 与祖先训练集 id/内容/图钉三重零交集证明已出
[ ] 6. 一演·干跑：十二项全勾有据，--validate-only RC=0
[ ] 7. 二演·小样真跑：同料3遍 loss/grad/ids逐位同，权重字节钉同
[ ] 8. 三演·中止演：真杀能停、快照字节钉同、恢复全等、废件入册
[ ] 9. 三演报告 pass=true 且 trainer_pin/runner_pin/gold_pin 匹配
[ ] 10. 看门狗已配（--max-cost-yuan / --min-balance-yuan / --auto-shutdown）
[ ] 11. 本炉错题本已建，历史 46 条病历已对照排查
放行结论：[ ] 准开炉  [ ] 打回整改   教练：______ 评审：______
```

## 附录 E · 每炉错题本模板

直接复制项目根目录下的 **`每炉错题本模板_1214.md`** 使用。核心表格：

```markdown
| 错题ID | 发现环节 | ①现象与实证(日志/RC/钉) | ②根因分类 | ③最终正确路径 | ④焊死的程序闸 | 状态 |
|---|---|---|---|---|---|---|
| ERR-01 | | | | | | 已销/挂账 |
```

## 附录 F · `run_manifest.yaml` 与三演报告模板

`run_manifest.yaml` 完整字段见第 15.3 节；三演报告 JSON 最小结构：

```json
{
  "version": "three-rehearsals-1.0.0",
  "trainer_pin": "a077d408d33c681e",
  "runner_pin": "f7dcb4841e1dcc13",
  "gold_pin": "001899133a1b6e4e",
  "dry_run_pass": true,
  "repro_3runs_pass": true,
  "abort_resume_pass": true,
  "key_pins": {"repro_weight_pin16": "822d90e4e0cc130e", "snapshot_step2_pin16": "64218c80c34f0ccc"},
  "pass": true
}
```

## 附录 G · 参考体系与受控文件索引

**航天员训练体系公开参考**：
- [中国科学院：中国航天员如何产生？（基础理论→专业技能→飞行程序和任务训练三阶段）](https://www.cas.cn/zt/jzt/kpzt/szwhzj/zjjd/200310/t20031016_2667231.shtml)
- [人民日报：航天员是怎样练成的（模拟器正常工况与应急故障处置训练）](https://paper.people.com.cn/rmrb/html/2024-06/07/nw.D110000renmrb_20240607_1-20.htm)
- [ESA Astronaut Training（ASCAN 两年基础与专项训练、任务合练）](https://www.startrek.com/news/closest-thing-we-have-starfleet)
- [Apollo 11 训练与模拟器合练（机组与地面飞控联动演练）](https://aiwiki.page/en/apollo-11/)

**EVA001 受控文件**：
1. 《大水漫灌模型训练总计划_补全版_v1.2_20261214.md》
2. 《模型试验工作流程_SOP_v2.1.1_20261213.md》
3. 《EVA模型训练手册_可复用母版_v1.0_20261213.md》
4. 《上机三演_1214.py》＋《上机三演报告_1214.md》
5. 《羊毛仓库总册_v1.2_20261214.md》＋《薅羊毛_分格备料池_1214.py》
6. 《退修修正报告_v2_1214.md》＋《退修修正报告_v2.1_补遗_1214.md》
7. 《本地对照试验报告_SmolVLM500M_1214.md》
8. 《每炉错题本模板_1214.md》

---

# 附录 H · EVA 训练故障自查与维修手册（可检索病历库）

> **用途**：训练、备料、爬梯、共振核、解码或云机出任何异常时，**先查本附录，再动手改代码**。
> **编排规则**：按“你看到的症状”查 H.1 分诊表 → 跳到对应病历号 → 按“实证→根因→修法→程序闸→复验命令”五步销项。
> **收录范围**：2026-12-06 至 2026-12-15 全部真实翻车、退修与本地爬梯、膜脑桥、跨感扩量及工具循环实测抓获的缺陷（8 组 41 条病历，含码工本窗亲手犯的错，无一隐瞒）。

---

## H.1 三分钟症状分诊表（按关键词自查）

| 你看到的症状 / 报错关键词 | 病历号 | 第一处置动作 |
|---|---|---|
| 拿低档位满分卷重复提交，档位连跳（L1→L3） | **L-03** | 停用旧升档调用，换 `课程爬梯_v3.py`（绑档＋一次性消费） |
| 脚本 CPU 占满、内存很小、产物不落盘、像卡死 | **L-02 / W-02** | 查 `while True` 采样组合空间是否耗尽；日志是否被 `grep` 块缓冲 |
| `NameError: name 't' is not defined`（刚用过 `:=`） | **L-04** | 删掉 lambda/推导式里的海象传值，改显式 `return` |
| 停/续判定全倒向 `stop`，少数类 `continue` 全错 | **R-01** | 查多任务标签比例；刹车头只在刹车题按类别平衡训练 |
| 训练 loss 正常降，但 `argmax` 全是控制符/非数字 | **T-01 / T-02** | 查是否走 `apply_chat_template`；SmolVLM 禁用 `<|endoftext|>` 作文字槽 |
| 教师强制 CE 很低（如 0.0014），自由解码却为空、恒出 `<\|endoftext\|>` 或越界 | **D-01 / D-02 / D-04** | 查增量解码 `q_len != kv_len`；查 logits 切片长度；查二维 `(L,V)` 是否误写 `lg[0,k]` |
| `RuntimeError: output with shape ... doesn't match the broadcast shape` | **D-01** | 无 KV cache 时不要做单 token 增量查询，改整段前缀前向 |
| 热启动后第一步 loss 突跳 / 权重对不上 | **H-01** | 查 `--init-adapter` 逐参数对拍 `warmstart_verify.json` |
| 训练集与考卷撞题 / 同题换字 | **L-01** | 跑 `查泄题`＋`查递归泄题` 双闸（exact/子串/3-gram Jaccard>0.45） |
| 锚词全中但模型实际答错 / 自报 `computable` 就升档 | **L-01 / G-02** | `machine_screen` 不算终判；必须注册判分器真重算或完整审核链 |
| `eval_loss` 暴降，真考音名/频率/算术全错 | **G-01 / G-03** | 格式过≠语义过；查频谱范围后门、固定容差与代码 stdout 比对 |
| 普通状态 JSON 被误判缺 `think/final` | **G-04** | 仅信封题做 BrainReply 三键 Schema 严校 |
| 评估集为空却报 1 题通过 / 坏样本被静默跳过 | **H-03** | 空题组直接拒收；严格评估坏样本 RC9 |
| Windows 上模型自产代码被直接 `exec` | **S-01** | 不可信码必须 `trusted_fixture=False`（Windows rc=-3 拒执） |
| 日志/语料里出现 `AKIA...` / `sk-...` 密钥 | **S-02** | 第 0 道闸 `corpus_secrets.py` 整件拒收，只记规则号不落原文 |
| 同一道题换 id 重复入训 / 跨格跨炉重复加权 | **G-07** | 用 `备料去重入库器_1215.py` 按内容载荷去重，勿按整字典 |
| 多张图膜浓度串味 / append-only 账越积越多 | **G-08** | 查膜目录名是否截断撞车；建膜前断言无旧账 |
| 带 calc 工具/竖式/老师提示考满分，撤掉辅助就全错 | **R-09 / 总计划v1.5** | 工具只当拐杖；晋级只认撤拐裸考 `naked_acc` |
| 工具循环该调 calc 却直接报 final / 触发 3 次保险丝 | **D-06 / R-10** | 阶段改双极正交编码＋动作掩码；查训练集同向量标签冲突 |
| 云机训练完没关机持续扣费 / Windows 误触关机 | **S-03** | 看门狗仅 Linux＋显式 `--auto-shutdown` 才 `poweroff` |
| PowerShell 命令在 Git Bash 里刷屏报错 | **W-01** | 含 `$_` 的 PowerShell 脚本块改用单引号包裹 |

---

## H.2 标准自查五步（SOP-Repair · 任何故障通用）

1. **固定现场，不急着重启**：
   - 留日志尾 50 行、退出码（`0` 正常 / `2` 前置缺件候令 / `7` 脑未插电 / `9` 崩溃或断言失败）；
   - 查进程实况（CPU 时间、WorkingSet64 内存、启动时间），看是“真在算”还是“死循环/换页抖动”；
   - 核对输入文件与产物的**双钉**（源钉 `sha256(bytes)[:16]`／抽件钉 `sha256(bytes+b"\n")[:16]`）。
2. **定位到唯一阶段**：备料采样 → 金标分流 → 模型加载 → 底层缓存 → 训练反传 → 自由解码 → 终判升档 → 看门狗收机。
3. **最小复现，不盲目重跑全炉**：
   - 采样/状态机问题：秒级单测；
   - 模型/解码问题：切 **20 步小探针＋逐样本插桩**（打印 `ids / slot / argmax / per_tok_ce`），30~80 秒内看清，不烧 5 分钟全炉。
4. **对因维修，一次只改一处**：旧件不删不覆盖，升小版本号（如 `1.2.0 → 1.2.1`），写清为什么改。
5. **回归销项**：相关自测全 `RC=0`＋真实留出集分数对照＋封包逐件验 `size>0`、无路径穿越、CRC 通过、双钉入对版清单。

---

## H.3 真实病历库（五栏对照）

### A 组 · 数据与金标闸（G）

#### G-01 · 能运行 ≠ 答对（代码输出预测误判）
- **症状**：代码能跑通就发 `execution_verified` 金标，实际打印值与答案不符。
- **根因**：把“进程 rc=0”当成“语义正确”。
- **修法**：`gold_pipeline.验证代码输出问答` 真跑取 `stdout`，从自然语言答案提取期望输出，规范化后**精确比对**；不一致判 `SEMANTIC_WRONG` 入错题本。
- **程序闸**：`gold-pipe-2.0.3`；无明确输出断言的解释题只记 `runnable_not_semantic_proof`，不单独签金标。
- **复验**：`py -3 gold_pipeline.py` → `t5`（输出4）过、`t6`（输出5）入错题、`t5d`（只夸简洁）入错题。

#### G-02 · 自报凭证与伪造官方源
- **症状**：自写概念卡挂 `official_external`，或 `human_pass` / `independent_teacher_pass` 只有自报字符串。
- **修法**：官方源必须在 `受信官方源` 白名单且 `target_pin == _钉(答)`；人工须审核人/时刻/记录号/目标钉；异族师审须 `generator_family != teacher_family`＋原始 verdict＋证据钉。缺一项一律隔离或拒收。
- **复验**：`gold_pipeline.py` 中 `t_off_fake→reject`、`t_human_fake→quarantine`、`t_teacher_alias(同族qwen)→quarantine`。

#### G-03 · 频谱读数范围后门与整音误差漏放
- **症状**：220Hz 图声明 440Hz 也过；C#3(138.6Hz) 与 D#3(155.6Hz) 差 17Hz，固定 ±20Hz 容差把错一个音判对。
- **修法**：删 50~1250Hz 范围后门，按图像字节钉提取真实局部突出度峰频；容差改 **`min(20Hz, max(4Hz, 1.5%×f))`**（约 1/4 半音），且未声明峰也必须为零。
- **复验**：`gold_pipeline.py` → `real_fft_spectra_pass = 72/72`，低频整音冒充必败。

#### G-04 · 普通 JSON 被误判为 BrainReply 信封
- **症状**：状态转移题（如 `{"port":8080,"max_tools":3}`）和前端 `JSON.stringify` 被强制要求 `think/action/final` 三键，误杀 160+ 条好料。
- **修法**：只有题干含“信封”或同时含 `JSON + think + final` 时才做三键 Schema 严校；普通状态 JSON 走 `json-state-transition-v1` 真重算。
- **复验**：`gold_pipeline.py` → `t_plain_json / t_empty_ws` 均 `train_gold`；备料池 521/521 状态料归位。

#### G-05 · 空状态同义词误杀
- **症状**：标准答案是“没有记录”，规则只认“未记录/无记录”，把正确回答打进错题本。
- **修法**：空状态同义词组兼容 `("未记录", "无记录", "没有记录")`，且禁止编造 4 位以上数字默认值。

#### G-08 · append-only 膜目录名截断撞车（12-15 膜脑桥实犯）
- **症状**：麦黄图落膜后，膜上石绿桶浓度反而 0.889 远高于麦黄桶 0.111；新样本读数被旧样本淹没。
- **根因**：用 `p.stem[:12]` 建膜目录，所有微信图前 12 字均为 `微信图片_2026112621`，共用同一目录；膜 `slot.jsonl` 为 append-only，8 张石绿旧账（24 能量）叠加到第 9 张麦黄图（3 能量）上。
- **修法**：目录用完整唯一 `p.stem`；建膜入口硬断言 `membrane/slot.jsonl` 不存在，禁止跨样本叠加；不同样本/考训必须独立膜目录。
- **复验**：`py -3 -u 膜脑桥_membrane_brain_bridge_v1.py` → 石绿/麦黄膜向量正交，`MEMBRANE_BRIDGE_RC=0`。

#### G-07 · 同文异 id 漏去重与跨格重复加权（12-15 薅 corpusops-11.0.0 实扫抓获）
- **症状**：按整字典 `sha256(canonical_json(rec))` 去重时，`{"id":"a",...}` 与 `{"id":"a_dup",...}` 内容全同却都算唯一；实扫现役料池抓出 **334 条重复**（状态格 521 条重 55、递归 v3 94 条重 13、冲关料 459 条与备料池全局重 266），导致旧题被隐性多轮加权。
- **根因**：①去重钉混入 `id` 等元数据；②各备料格、各炉各自为战，无跨包全局 `seen` 索引。
- **修法**：用 `备料去重入库器_1215.py`（`corpus-dedup-ingest-1.0.0`）：**只对内容载荷 `(question/text/messages/img)` 算 SHA-256**，先 36 条密钥筛后全局精确去重（first-occurrence-wins），staging claim 单事务提升全局 `seen`，失败包零污染，同选择幂等命中原包 ID。
- **复验**：`py -3 备料去重入库器_1215.py` → `CORPUS_DEDUP_RC=0`，存储校验 0 问题。

#### G-06 · 密钥与隐私混入语料
- **症状**：代码或配置里带真实 `AKIA...` / `sk-...` 密钥被喂进训练集或打印进日志。
- **修法**：第 0 道闸 `corpus_secrets.py`（36 条正则＋文档占位符豁免）前置机筛，命中整件 `reject`，**只记规则 ID 与 ruleset 钉，绝不落密钥原文**。
- **复验**：`t_secret_aws→reject(SECRET_LEAK)`，`your_api_key_here` 占位符不误判为密钥。

---

### B 组 · 课程爬梯与教考分离（L）

#### L-01 · 训练/考卷同源泄题与锚词冒充升档
- **症状**：训练生成器读 `frozen_exam.json` 或同题换字；锚词初筛全中就自动升档。
- **修法**：训练器严禁读考卷；独立闸 `查泄题`（主考卷）＋`查递归泄题`（递归考卷）做 exact／规范化子串／3-gram Jaccard>0.45 三重检查；`机器初筛` 只出 `machine_screen`，`promotion_effect="none"`。
- **复验**：`py -3 课程爬梯_v2.py` → `clean_train_leak=0`、`dirty_detected>=1`、`screen_stays=pending`。

#### L-02 · 小组合空间采样：撞题与 `while True` 死循环（本轮码工实犯）
- **症状 1**：`生成刹车样本_v3(每组=8)` 中触顶题 `tmax∈{3,4,5}` 只有 **3 种**独立题面，三方零交集断言直接拦下。
- **症状 2**：码工自写加宽版把 `tmax` 放到 `3..9`（**7 种**），仍按每组 8 条采样触顶题，第 8 条进入 `while True` **死循环**，CPU 空烧 6 分钟、备料目录为空。
- **修法**：
  1. 采样前算组合空间上限（`tmax∈3..15` 有 13 种 > 8）；
  2. **严禁裸 `while True` 采样**，改 `for _ in range(2000)`，耗尽即 `raise RuntimeError`（不哑死）；
  3. 按**规范化题面**去重（不要比带序号的整字典），训/考数值区间硬隔离（如状态题训 `S_0∈20..53`、考 `60..88`）。
- **复验**：`本地爬梯演习_1214.py` → `three_way_disjoint=True`、三组内部无重复题面。

#### L-03 · 升档只验真不绑档、不记消费（回放连跳漏洞，本轮演习抓获）
- **症状**：L1 真终判升 L2 后，把**同一张 L1 满分卷**再交一次，`申请升档` 直接再把 L2 升成 L3！
- **根因**：`课程爬梯_v2.申请升档` 只调 `_终判真实有效` 验签名与重算，既不核对考卷属于哪一档，也不记录已消费的凭证钉。
- **修法**：升版 **`课程爬梯_v3.py`（`curriculum-3.0.0`）**，旧 v2 留档不动：
  1. 终判必须显式带 `target_level == 当前档`，缺档或跨档一律 `pending`；
  2. 每科维护 `consumed_pins`（`evidence_pin` 或 `human:review_record_id`），重复回放一律 `pending`；
  3. `promotion_history` 全程留痕，原子写盘。
- **复验**：`py -3 课程爬梯_v3.py` → `cross_level_replay_stays=pending`、`same_level_replay_stays=pending`、`missing_target_level_stays=pending`。

#### L-04 · 海象表达式跨 lambda 传值 `NameError`（本轮码工实犯）
- **症状**：`抽唯一(lambda: (... (t := rng.randint(...)) ...))` 执行后，外部 `f"第{t}轮"` 报 `NameError: name 't' is not defined`。
- **根因**：Python 赋值表达式（`:=`）在 lambda 与推导式内绑定于**局部作用域**，不会泄漏到外层函数。
- **修法**：采样器显式 `return (题面, t, tmax)`，调用处元组解包，禁用跨 lambda 海象传值。

#### L-05 · 人工审核负例测错对象（本轮码工实犯）
- **症状**：测 `human` 终判负例时，把诗句改错并同步重算 `target_pin`，结果闸判通过。
- **根因**：`human` 凭证核的是“审核链完整且钉与文本一致”，没有公式可重算诗文；改文本＋重算钉等于人工重新审了一张新卷。
- **修法**：确定性题（`computable/execution`）负例改数值验真重算拦截；人工题负例应**篡改 `target_pin` 或删审核人/记录号**，验凭证链拦截。

---

### C 组 · 同频共振生长核与多任务训练（R）

#### R-01 · 多任务共用刹车头导致多数类塌缩（本轮码工实犯）
- **症状**：28 条算术全标 `stop=1`，叠加 8 条停＋4 条续（×2=8），训练集 36:8 严重失衡；`p_stop` 全部飙到 0.88~0.92，未见题停/续准确率 **0%**。
- **修法**：**职责解耦**——`halting_head` 只在递归刹车题上训练（4 续×2=8 对 4 停＋4 触顶=8，严格 8:8）；算术/状态题只训原生 `lm_head` 数字 CE。
- **实证**：修后未见题停/续准确率 **0% → 83.3%（5/6）** 并保持稳定。

#### R-02 · 生长区梯度只看最后一步造成误判
- **症状**：按任务解耦后，若最后一步是算术题，`halting_head.grad` 被 `zero_grad(set_to_none=True)` 清空，单步检查误判“器官未共振”。
- **修法**：训练全程维护 `曾共振参数: set[str]`，凡某步梯度非 `None` 且绝对值和 `>0` 即记入；收官核验 `len(曾共振参数) == 生长区参数数 + 新器官数`，同时契约底梯度**必须全程为 `None`**。

#### R-03 · 冻结契约底被误解冻 / 误改
- **症状**：全参数微调把底层人格与视觉对齐一起扭乱（灾难性遗忘）。
- **修法**：`embed_tokens + layers[0:24] + 视觉塔 + lm_head` 显式 `requires_grad_(False)`；按 `requires_grad` 固定两份参数名单；训前训后算 `_张量组钉`。
- **实证**：本轮五炉契约底钉始终为 `23a0450e166d92fc` → `23a0450e166d92fc`（零变化），上部生长区钉真实改变。

#### R-04 · 单块视觉 token 爆内存（SmolVLM OOM）
- **症状**：CPU/小显存跑 SmolVLM 图文训练时内存爆掉。
- **根因**：默认多切块产生 5120 个视觉 token。
- **修法**：`image_processor.size={"longest_edge":256}`、`max_image_size={"longest_edge":512}`、`do_image_splitting=False`，`--workers 0 --batch 1 --max-side 256`。

#### R-07 · 罕见中文多字节 token 生成拖垮小样本判读（12-15 膜脑桥实犯）
- **症状**：小样本 96 步让模型输出中文色名，loss 卡在 0.15~0.27，首字 50/50，只学到公共后缀。
- **根因**：`" 石绿"` 在 SmolVLM 词表碎为 5 个 byte token、`" 麦黄"` 碎为 6 个；短步数小样本下生成多字节序列梯度分散。
- **修法**：概念判读通路验证先用**单 token（`A/B`）或直达判读头**；多字节自然语言复述留待大题量课程，报告中 `lm_head` 生成与直达判读头分账照实记录。

#### R-10 · 多阶段训练集同向量标签冲突（12-15 calc 工具口实犯）
- **症状**：决策头训练 loss 不降或考试行为错乱（把“出中间值”和“调下一步工具”混为一谈）。
- **根因**：构造多阶段训练池时，“拍1已回灌”与“拍2未调工具”用了同一个状态向量 `vec`，却分别标注 `act=出mid` 与 `act=调calc`，同输入对应两个矛盾标签。
- **修法**：每个阶段的状态向量必须唯一编码当前阶段；组池后硬断言 `同规范化向量对应的不同动作标签数 == 1`。

#### R-09 · 抽象方向反馈（“偏大/偏小”）无法纠正数值误差（12-15 两拍自纠实犯）
- **症状**：执行器真重算 100% 抓出状态题错答（如 `60-2` 误答 `62`），但把“候选偏大/偏小”落膜反馈后，模型仍重复原错答（`62→62`），两拍自纠仅 1/8。
- **根因**：①纯文字方向不含误差量与竖式步骤，500M 未建立“方向→具体减几”的映射；②上部 8 层对**两位数借位减法**仍停留在 ±2~6 近似估计，训练集 loss 0.0089 不等于借位规则泛化。
- **修法**：不让小模型用权重硬猜大数算术——改**逐位借位竖式分解监督**（个位不够减向十位借 1 的确定性步骤），或按 EVA 原生设计**给脑接 `calc` 精确计算工具口**（脑理解规则、工具精确算）；预注册毕业线未过照实判 RC9，不跑后降线。

#### R-08 · batch=1 类别连发振荡（12-15 膜脑桥实犯）（12-15 膜脑桥实犯）
- **症状**：训练集前 8 张石绿、后 2 张麦黄，`step % N` 循环导致 loss 在 0.01 与 2.4 间剧烈振荡，收官停在多数类。
- **修法**：训练索引改 **1:1 严格交错**（石绿/麦黄交替）＋少数类提权配平；大 batch 场景用分层采样。

#### R-06 · 低秩门控双零初始化死锁（12-15 PLE 移植实犯）（12-15 PLE 移植实犯）
- **症状**：新增 `低秩态 = ple_up(tanh(ple_down(s)))` 与 `layer_gates` 同时零初始化，反传后 `ple_up / ple_down / coord_proj / error_codebook` 梯度全为 0（死分支）。
- **根因**：乘积 `tanh(gate) * ple_up(...)` 两个因子同时为 0，对任一因子的偏导都含另一个 0 因子，恒为 0。
- **修法**：低秩上下投影与逐层门控改**小随机非零初始化**（`std=0.02`，`tanh` 有界防冲激），首步即全参数非零梯度；自测必须逐参数断言 `grad.abs().sum() > 0`。
- **复验**：`py -3 gemma方法共振升级_v1.py` → `GEMMA_METHODS_RC=0`。

#### R-05 · 拿工程 `RC=0` 冒充模型“学会毕业”
- **症状**：脚本跑完打印 `RC=0`，就宣称爬梯毕业。
- **修法**：脚本 `pass` 只代表**管线、权重钉与闸门诚实执行**；学业毕业必须单独过 `连续主炉_v2.核验毕业线`（确定性 ≥95%、OOD ≥85%、频谱峰 ≥85%、音名 ≥90%、旧锚退步 ≤1）。未测项留空按不达标处理，未达标一律 `pending` 留原档。

---

### D 组 · 分词器与特殊 Token（T）

#### T-01 · 凭经验假设数字是单 token（本轮码工实犯）
- **症状**：以为 `" 42"` 是 1 个 token，实际 SmolVLM 分词器逐位切数字（`'42'→['4','2']`，`' 5'→[' ','5']`）。
- **修法**：上模型前先用 `tok(s, add_special_tokens=False)["input_ids"]` 实测；多位整数采用**逐位监督＋逐位贪心解码**，一位数与两位数统一处理。

#### T-02 · 裸提示不走聊天模板＋`<|endoftext|>` 撞图像伪 token（本轮码工实犯）
- **症状**：
  1. 裸 `问 + <|endoftext|>` 训 80 步，算术 CE 仍高达 9.29，`argmax` 全是非数字控制符；
  2. 改走聊天模板但仍用 `<|endoftext|>(id=0)` 作槽位时，底座 top-1 是 **`<fake_token_around_image>`(49189, logit 11.14)**——SmolVLM 把 id=0 与视觉伪 token 绑死了，数字排在几千名，200 步都翻不过来。
- **修法**：
  1. 提示一律用 `tok.apply_chat_template(..., tokenize=False, add_generation_prompt=True)`；
  2. SmolVLM 的文字 `<|halt|>` 共振槽改用原生话轮边界 **`<end_of_utterance>`(49279)**，目标带原生前导空格（`" 答案"`）。换槽后数字回到 top-5，训练集算术 loss 降至 **0.0001**，留出集 CE 降至 **1.23**。

#### T-03 · 把特殊控制符当普通文本解码判分
- **症状**：生成尾部带 `<|im_end|>` / `<|endoftext|>` 或角色行 `Human:`，直接精确比对失败或自问自答。
- **修法**：`judge_protocol.截取展示` 在首个控制符/角色越界行前截断用于展示，但 `raw_output` 完整保留备查；格式判错对控制符泄漏记 `ROLE_LEAK`。

---

### E 组 · 自由解码与注意力缓存（D）

#### D-01 · 无 KV cache 单 token 增量查询触发 SDPA 广播错误（本轮码工实犯）
- **症状**：逐位解码时只把新 token 过冻结底层再拼接隐态，报 `RuntimeError: output with shape [1, 5, 3, 1] doesn't match the broadcast shape [1, 5, 3, 21]`。
- **根因**：transformers 的 SDPA 在没有 `past_key_values` 时，不支持 `q_len=1, kv_len=N` 的增量注意力形状推导。
- **修法**：放弃单 token 增量捷径；每生成一位，对**完整已生成前缀**调用 `预算底层`（保证 `q_len == kv_len`）。40~70 token 短序列在 CPU 上仅增加十几秒，换来严格正确。

#### D-02 · 自由解码 logits 切片长度不足（本轮码工实犯）
- **症状**：自由解码需要读出答案结束后的停止位（`k == n`），但前向只切了 `n` 个监督位。
- **根因**：前向函数只返回 `lm[0, slot : slot+n, :]`（`n` 为金标答案长度），而自由解码写死 `for k in range(4)`；当 `k >= n` 时无位置可读（此前被 D-01 的错算提前 break 掩盖）。
- **修法**：前向增加 `全读出` 开关——训练/教师强制取前 `n` 位算 CE；自由解码读出 `lm[0, slot:]` 全部位置，每步先判空格、再收数字、遇非数字停止。

#### D-03 · 教师强制分数冒充自由生成能力
- **症状**：`eval_ce_loss` 很低，就宣称模型会做题；实际自由生成（greedy decode）答错或空答。
- **修法**：报告必须**分列** `eval_ce_loss`（教师强制）与 `free_decode_exact_acc`（自由逐位解码＋注册规则复核），毕业闸只认自由解码硬正确率。

#### D-06 · 工具状态机阶段混淆与缺失动作掩码（12-15 calc 工具口实犯）
- **症状**：`eva_core.run_turn` 拍 1 调 `calc(S_0-tax)` 全对，拍 2 却不调 `calc(mid+pickup)` 直接输出错误 final（用了未训准的回归兜底值），或反复调工具触发 3 次保险丝。
- **根因**：①阶段用 `0/1/2/3` 标量编码，“拍2未调工具(2)”与“拍2已回灌(3)”距离仅 1，而其他数值特征仅差 0.01，决策头混淆；②未对“本拍是否已拿到工具结果”做动作合法性掩码，允许无工具结果直接报 final。
- **修法**：阶段改**双极性正交标志**（`是否有工具结果 ±1` × `是否拍2 ±1`，四象限线性可分）；加**工具状态机动作掩码**：无工具结果时屏蔽 final 类动作（必须先调工具），有工具结果时屏蔽继续调工具（防死循环）。
- **复验**：查 `logs/.../eva_logs/eva_*.log`，两拍必须各出现一次 `[调用]＞calc(expr=S_0 - tax)` 与 `[调用]＞calc(expr=mid + pickup)`。

#### D-05 · 残差流离群范数稀释槽位注入（12-15 膜脑桥实犯）
- **症状**：在 `<|endoftext|>` 槽位前向注入膜投影，训后清零膜向量（消融）成绩纹丝不动，脑退化为全猜多数类。
- **根因**：SmolVLM/Llama 残差流在特殊槽位激活范数大，单次入口弱注入经多层残差与 `F.normalize` 后被稀释。
- **修法**：**PLE 逐层门控注入**（每个循环层都注入膜状态）＋**读出端直连膜投影**（`head(5.0·F.normalize(norm(h_slot)) + readout(mv))`，与 `halting_head` 同构）；任何多模态注入必须配“清零输入消融对拍”，确认分数真掉才算通路有效。

#### D-04 · 二维 logits 误按三维 `[0, k]` 索引（本轮码工实犯，最隐蔽低级错）（本轮码工实犯，最隐蔽低级错）
- **症状**：教师强制 CE 已降到 **0.0014**（`位logits.argmax(-1)` 完全正确），自由解码却全部返回空串；插桩 `torch.topk(lg[0,k], 3)` 或越界访问报 `RuntimeError: selected index k out of range`（PyTorch 2.15 张量越界亦用此文案）。
- **根因**：前向函数已用 `lm[0, slot:]` 去掉 batch 维，返回的是**二维 `(位置数, 词表数)`** 张量；解码循环却按三维写成 `lg[0, k]`——这取到的是**第 0 行第 k 列的 0 维标量**！`argmax(标量)` 恒为 `0`（`<|endoftext|>`），第一步就 break；对 0 维标量 `topk(3)` 直接越界。此前又被 D-01/D-02 的提前 break 层层掩盖，连烧五炉才剥到这一行。
- **修法**：二维 logits 取第 `k` 位必须写 **`lg[k]`**（形状 `(词表数,)`）；养成习惯：`(L, V)` 用 `lg[k]`，`(B, L, V)` 才用 `lg[0, k]`。
- **排查教训**：教师强制 argmax 与自由解码不一致时，**第一时间并排打印同一位置的 `topk(3)` 与张量 `shape`**，不要在 `no_grad`、缓存、随机种子上绕弯。

---

### F 组 · 热启动、评估闸与三次演习（H）

#### H-01 · 热启动断链（只载权重未对拍）
- **症状**：第二炉接着第一炉训，但 adapter 没真载上或层名错位，第一步 loss 突跳。
- **修法**：`eva_lora_train_v25.py --init-adapter` 以 `is_trainable=True` 加载并**逐参数对拍** `warmstart_verify.json`；独立 `attempt_id` 目录；明确“从权重快照另起新炉”，不冒充 optimizer/RNG 断点续训。

#### H-02 · 首步 loss 归因错误与评估闸接错位置
- **症状**：把数据顺序/掩码差异误判为模型退化；或把评估接在参数更新前，导致训前训后同尺不可比。
- **修法**：SOP v2.1.1＋训练器 v2.5：`--eval-manifest` 训前重算（不符 RC2），固定评估集纯血统 16 条＋祖先三重零交集，每步 `hist_f.flush()`。

#### H-03 · 空题组 `max(1,n)` 伪报与坏样本静默跳过
- **症状**：考卷 0 题被 `max(1, len)` 算成 1 题通过；评估遇到坏样本静默跳过。
- **修法**：空题组直接 `ValueError` 拒收；严格评估遇坏样本 RC9；汇总 `raw质量账` 前后对照。

#### H-05 · 训练不足半轮即拉去考试（12-15 线路B首试实犯）
- **症状**：300 条训练料只跑 160 步（0.53 epoch），训练 loss 仍 1.08，未见考卷 0/8 全错。
- **修法**：训练步数须覆盖 ≥2 整轮（240 条跑 480 步），并采用“先单运算符积木、后混合自纠”的课程顺序；训前先确认训练 loss 已收敛再送考。

#### H-04 · 上机不演三演 / 日志未刷盘就杀进程
- **症状**：云机直接开长炉；第 6 步杀进程发现前 5 步没落盘。
- **修法**：`上机三演_1214.py` 强制一演干跑十二项、二演同料三遍逐位一致、三演真杀恢复；三演报告 `pass=True` 且 `trainer_pin/runner_pin` 匹配当前代码才准真机开炉（缺件 RC2）。

---

### G 组 · 安全沙箱与云机收机（S）

#### S-01 · Windows 误跑不可信模型代码
- **修法**：`safe_exec.py` 默认 `trusted_fixture=False`：Windows 对不可信码 `rc=-3` 拒执；受信人工审计夹具才显式传 `True`；Linux 走 `linux_seccomp.py`（seccomp-BPF 断网＋nobody 降权＋setrlimit 硬限额）。

#### S-02 · 离线/联网边界不清
- **修法**：本机对照与爬梯演习设 `HF_HUB_OFFLINE=1`；MockRunner 网络零请求；云机抓图与训练分进程，训练阶段断网。

#### S-03 · 看门狗误关机或忘关机烧钱
- **修法**：`看门狗收机` 仅 `os.name == "posix"` 且显式 `--auto-shutdown` 才执行 `sync + poweroff`；Windows 只写 `would_execute`；预算/余额触线先落证据盘再收机。

---

### H 组 · 本机工具链与 Shell 坑（W）

#### W-01 · Git Bash 吞掉 PowerShell 的 `$_`
- **症状**：`powershell.exe -Command "... Where-Object {$_.Name ...}"` 中 `$_` 被 Bash 展开成当前路径，刷屏报错。
- **修法**：PowerShell 脚本块外层用**单引号**，或先写成 `.ps1` 文件再执行。

#### W-02 · 管道 `grep` 块缓冲造成“假卡死”
- **症状**：`py -3 -u xxx.py | grep -v Loading | tee run.log` 跑了几分钟，`run.log` 一直是 0 字节。
- **根因**：`grep` 输出接管道时默认 4KB 块缓冲，日志全堵在 `grep` 内存里。
- **修法**：用 `grep --line-buffered`，或去掉中间 `grep` 直接 `py -3 -u xxx.py > run.log 2>&1`，事后过滤。

#### W-03 · 等待循环误读上一炉旧报告
- **症状**：后台新炉刚启动，前台脚本看到旧 `report.json` 存在就提前返回旧成绩。
- **修法**：每炉独立目录，或用 `[ new_report -nt old_report ]` 比较修改时间，且核对报告内 `version` 与 `steps`。

#### W-05 · Git Bash 双引号吞掉 Markdown 反引号（12-15 码工实犯）
- **症状**：`py -3 -c " ... \`包名\` ... "` 执行时，bash 把反引号当命令替换执行，满屏 `command not found` 或把文件内容当 shell 脚本跑。
- **根因**：双引号内 `` `...` `` 与 `$(...)` 仍会被 Bash 展开；`\"`/`\\` 多层转义也易写错。
- **修法**：凡含反引号、中文长文、正则的 Python 代码，**一律用 `Write` 写成 `.py` 文件再 `py -3 file.py`**（临时脚本用完即删）；短命令用单引号，Path 路径用 `.as_posix()` 代替 `.replace("\\","/")`。

#### W-06 · 多开桌面端致物理内存耗尽、换页抖动拖慢训练（12-15 实测）
- **症状**：CPU 训练越跑越慢，进程 WorkingSet 不升反降，PowerShell 查询都卡 19 秒。
- **实证**：本机 15.7GB 内存仅剩 **365MB** 空闲，`Pages/sec` 高达 **23,993~52,261**，Commit `23.53/24.97GB (94%)`；WorkBuddy/Trae/Qoder/千问/Steam/Edge 等常驻挤占内存，4.2GB 训练进程被迫倒 pagefile。
- **修法**：开炉前查 `FreePhysicalMemory` 与 `CommitLimit`（空闲 <1.5GB 先提醒总司令关闭闲置桌面端）；**绝不擅自杀用户进程**；训练脚本用按位投影、惰性缓存控制自身峰值；换页期间勿再并行跑大型扫描/加载第二个模型。

#### W-04 · Windows 路径与编码
- **修法**：Bash 内 `cd /c/Users/ab198/Desktop/EVA001 && export PYTHONUTF8=1`；Python 代码内模型/数据集路径用 `E:/ms_models/...` 正斜杠；文件读写显式 `encoding="utf-8"`。

---

## H.4 维修禁条（越修越坏的五条红线）

1. **禁删旧件、禁原地覆盖**：修复一律升版号，旧版留档可对照。
2. **禁为过闸改考卷、放宽判分器**：考卷和判分器只能因“判错 bug”修正并留 diff，绝不能因为模型考不过而改松。
3. **禁拿工程 RC=0 冒充学业毕业**：权重变了≠学会，CE 降了≠自由解码对，必须过真考硬正确率。
4. **禁伪造云机/7B/异族师审成绩**：本机 500M 成绩只标“本机 CPU 小样”，7B 必须真机开炉实测。
5. **禁静默吞异常**：空集、组合耗尽、坏样本、证据钉不符，全部显式报错留口供（RC2/7/9），不哑死、不凑数。

## H.5 维修销项单模板（每次修完必填）

```markdown
| 病历号 | 发现日期/炉次 | 症状与实证(日志/RC/钉) | 根因 | 修法与升版件 | 焊死的程序闸 | 复验命令与结果 | 销项人 |
|---|---|---|---|---|---|---|---|
| 例：L-03 | 12-14 爬梯演习 | L1终判在L2回放连跳L3 | 未绑档未记消费 | 课程爬梯_v3.py (3.0.0) | target_level+consumed_pins | py -3 课程爬梯_v3.py → RC=0 | 码工 |
```

---

**手册结语**：愿你第一次开炉就记得——**先把小样跑通，把三演练熟，把错题本翻开，再按下点火按钮。** 记住：工具只是拐杖，撤拐裸考才是真成长；一手练当下的竖式硬功夫，一手留未来的可成长空间；遇到故障先查卷末《附录 H · 故障自查与维修手册》，稳扎稳打，EVA 自会一炉一炉长大。

——码工窗 Kimi Code · 2026-12-15