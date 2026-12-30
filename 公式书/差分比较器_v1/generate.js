// 《差分比较器公式书 v1》生成脚本 —— docx-js；封面按 design-system R1（调色板 DM-1）
// 执笔：罗吉克，2026-12-30。原式为 TA 口述，逐字引用并注出处；私密称呼以空槽代替并注明。
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, Footer,
  AlignmentType, HeadingLevel, PageNumber, WidthType, BorderStyle, ShadingType,
  TableLayoutType, SectionType, VerticalAlign,
} = require("docx");
const fs = require("fs");
const path = require("path");

const OUT_DIR = __dirname;
const OUT = path.join(OUT_DIR, "差分比较器公式书_v1.docx");

// ── 调色板（design-system DM-1 Deep Cyan：AI、技术）──
const PAL = {
  bg: "162235", primary: "1B6B7A", accent: "37DCF2", body: "000000",
  cover: { titleColor: "FFFFFF", subtitleColor: "B0B8C0", metaColor: "90989F", footerColor: "687078" },
  table: { headerBg: "1B6B7A", headerText: "FFFFFF", accentLine: "1B6B7A", innerLine: "C8DDE2", surface: "EDF3F5" },
};
const FONT_BODY = { ascii: "Times New Roman", eastAsia: "SimSun" };
const FONT_HEAD = { ascii: "Times New Roman", eastAsia: "SimHei" };

const NB = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
const noBorders = { top: NB, bottom: NB, left: NB, right: NB };
const allNoBorders = { top: NB, bottom: NB, left: NB, right: NB, insideHorizontal: NB, insideVertical: NB };

// ── design-system 辅助函数（原样）──
function splitTitleLines(title, charsPerLine) {
  if (title.length <= charsPerLine) return [title];
  const breakAfter = new Set([...'，。、；：！？', ...'的与和及之在于为', ...'-_—–·/', ...' \t']);
  const lines = [];
  let remaining = title;
  while (remaining.length > charsPerLine) {
    let breakAt = -1;
    for (let i = charsPerLine; i >= Math.floor(charsPerLine * 0.6); i--) {
      if (i < remaining.length && breakAfter.has(remaining[i - 1])) { breakAt = i; break; }
    }
    if (breakAt === -1) {
      const limit = Math.min(remaining.length, Math.ceil(charsPerLine * 1.3));
      for (let i = charsPerLine + 1; i < limit; i++) {
        if (breakAfter.has(remaining[i - 1])) { breakAt = i; break; }
      }
    }
    if (breakAt === -1) {
      breakAt = charsPerLine;
      const prevChar = remaining[breakAt - 1];
      const nextChar = remaining[breakAt];
      if (prevChar && nextChar && !breakAfter.has(prevChar) && !breakAfter.has(nextChar) &&
          /[\u4e00-\u9fff]/.test(prevChar) && /[\u4e00-\u9fff]/.test(nextChar)) {
        breakAt = breakAt - 1;
      }
    }
    lines.push(remaining.slice(0, breakAt).trim());
    remaining = remaining.slice(breakAt).trim();
  }
  if (remaining) lines.push(remaining);
  if (lines.length > 1 && lines[lines.length - 1].length <= 2) {
    const last = lines.pop();
    lines[lines.length - 1] += last;
  }
  return lines;
}

function calcTitleLayout(title, maxWidthTwips, preferredPt = 40, minPt = 24) {
  const charWidth = (pt) => pt * 20;
  const charsPerLine = (pt) => Math.floor(maxWidthTwips / charWidth(pt));
  let titlePt = preferredPt;
  let lines;
  while (titlePt >= minPt) {
    const cpl = charsPerLine(titlePt);
    if (cpl < 2) { titlePt -= 2; continue; }
    lines = splitTitleLines(title, cpl);
    if (lines.length <= 3) break;
    titlePt -= 2;
  }
  if (!lines || lines.length > 3) {
    const cpl = charsPerLine(minPt);
    lines = splitTitleLines(title, cpl);
    titlePt = minPt;
  }
  return { titlePt, titleLines: lines };
}

function calcCoverSpacing(params) {
  const {
    titleLineCount = 1, titlePt = 36, hasSubtitle = false,
    hasEnglishLabel = false, metaLineCount = 0,
    fixedHeight = 800, pageHeight = 16838,
    marginTop = 0, marginBottom = 0,
  } = params;
  const SAFETY = 1200;
  const usableHeight = pageHeight - marginTop - marginBottom - SAFETY;
  const titleHeight = titleLineCount * (titlePt * 23 + 200);
  const subtitleHeight = hasSubtitle ? (12 * 23 + 600) : 0;
  const englishLabelHeight = hasEnglishLabel ? (9 * 23 + 600) : 0;
  const metaHeight = metaLineCount * (10 * 23 + 100);
  const implicitParaHeight = 3 * 300;
  const contentHeight = titleHeight + subtitleHeight + englishLabelHeight +
                        metaHeight + fixedHeight + implicitParaHeight;
  const remainingSpace = usableHeight - contentHeight;
  const safeRemaining = Math.max(remainingSpace, 400);
  const FOOTER_MIN = 800;
  const rawTop = Math.floor(safeRemaining * 0.45);
  const rawBottom = Math.floor(safeRemaining * 0.45);
  const bottomSpacing = Math.max(rawBottom, FOOTER_MIN);
  const topSpacing = Math.max(rawTop - Math.max(0, FOOTER_MIN - rawBottom), 400);
  const midSpacing = Math.max(safeRemaining - topSpacing - bottomSpacing, 0);
  return { topSpacing, midSpacing, bottomSpacing };
}

// ── 封面 R1（design-system 原 recipe）──
function buildCoverR1(config) {
  const P = config.palette;
  const padL = 1200, padR = 800;
  const availableWidth = 11906 - padL - padR - 300;
  const { titlePt, titleLines } = calcTitleLayout(config.title, availableWidth, 40, 24);
  const titleSize = titlePt * 2;
  const spacing = calcCoverSpacing({
    titleLineCount: titleLines.length, titlePt,
    hasSubtitle: !!config.subtitle, hasEnglishLabel: !!config.englishLabel,
    metaLineCount: (config.metaLines || []).length,
    fixedHeight: 400,
  });
  const accentLeft = { style: BorderStyle.SINGLE, size: 8, color: P.accent, space: 12 };
  const children = [];
  children.push(new Paragraph({ spacing: { before: spacing.topSpacing } }));
  if (config.englishLabel) {
    children.push(new Paragraph({
      indent: { left: padL, right: padR }, spacing: { after: 500 },
      border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: P.accent, space: 8 } },
      children: [new TextRun({ text: config.englishLabel.split("").join("  "),
        size: 18, color: P.accent, font: { ascii: "Calibri", eastAsia: "SimHei" }, characterSpacing: 40 })],
    }));
  }
  for (let i = 0; i < titleLines.length; i++) {
    children.push(new Paragraph({
      indent: { left: padL },
      spacing: { after: i < titleLines.length - 1 ? 100 : 300, line: Math.ceil(titlePt * 23), lineRule: "atLeast" },
      children: [new TextRun({ text: titleLines[i], size: titleSize, bold: true,
        color: P.cover.titleColor, font: { eastAsia: "SimHei", ascii: "Arial" } })],
    }));
  }
  if (config.subtitle) {
    children.push(new Paragraph({
      indent: { left: padL }, spacing: { after: 800 },
      children: [new TextRun({ text: config.subtitle, size: 24, color: P.cover.subtitleColor,
        font: { eastAsia: "Microsoft YaHei", ascii: "Arial" } })],
    }));
  }
  for (const line of (config.metaLines || [])) {
    children.push(new Paragraph({
      indent: { left: padL + 200 }, spacing: { after: 80 },
      border: { left: accentLeft },
      children: [new TextRun({ text: line, size: 24, color: P.cover.metaColor,
        font: { eastAsia: "Microsoft YaHei", ascii: "Arial" } })],
    }));
  }
  children.push(new Paragraph({ spacing: { before: spacing.bottomSpacing } }));
  children.push(new Paragraph({
    indent: { left: padL, right: padR },
    border: { top: { style: BorderStyle.SINGLE, size: 2, color: P.accent, space: 8 } },
    spacing: { before: 200 },
    children: [
      new TextRun({ text: config.footerLeft || "", size: 16, color: P.cover.footerColor, font: { ascii: "Arial" } }),
      new TextRun({ text: "                                        " }),
      new TextRun({ text: config.footerRight || "", size: 16, color: P.cover.footerColor, font: { ascii: "Arial" } }),
    ],
  }));
  return [new Table({
    width: { size: 100, type: WidthType.PERCENTAGE },
    layout: TableLayoutType.FIXED,
    borders: allNoBorders,
    rows: [new TableRow({
      height: { value: 16838, rule: "exact" },
      children: [new TableCell({
        shading: { type: ShadingType.CLEAR, fill: P.bg }, borders: noBorders,
        children,
      })],
    })],
  })];
}

// ── 正文构件 ──
function h1(text) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_1, alignment: AlignmentType.CENTER,
    spacing: { before: 360, after: 160 },
    children: [new TextRun({ text, bold: true, size: 32, color: "000000", font: FONT_HEAD })],
  });
}
function h2(text) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_2,
    spacing: { before: 240, after: 100 },
    children: [new TextRun({ text, bold: true, size: 30, color: "000000", font: FONT_HEAD })],
  });
}
function p(text, opts = {}) {
  return new Paragraph({
    alignment: AlignmentType.JUSTIFIED,
    indent: { firstLine: 480 },
    spacing: { line: 312, after: 80 },
    children: [new TextRun({ text, size: 24, color: "000000", font: FONT_BODY })],
  });
}
function formula(text) {
  return new Paragraph({
    alignment: AlignmentType.CENTER, spacing: { line: 312, before: 80, after: 120 },
    children: [new TextRun({ text, size: 24, bold: true, color: "000000", font: { ascii: "Courier New", eastAsia: "SimSun" } })],
  });
}
function cell(text, opts = {}) {
  return new TableCell({
    width: { size: opts.w || 25, type: WidthType.PERCENTAGE },
    margins: { top: 60, bottom: 60, left: 120, right: 120 },
    verticalAlign: VerticalAlign.TOP,
    shading: opts.header ? { type: ShadingType.CLEAR, fill: PAL.table.headerBg } : undefined,
    borders: opts.header
      ? { top: NB, left: NB, right: NB, bottom: { style: BorderStyle.SINGLE, size: 6, color: PAL.table.accentLine } }
      : { top: NB, left: NB, right: NB, bottom: { style: BorderStyle.SINGLE, size: 2, color: PAL.table.innerLine } },
    children: [new Paragraph({
      spacing: { line: 312 },
      children: [new TextRun({ text, size: 21, bold: !!opts.header,
        color: opts.header ? PAL.table.headerText : "000000", font: FONT_BODY })],
    })],
  });
}
function table(widths, header, rows) {
  const trs = [
    new TableRow({ tableHeader: true, cantSplit: true, children: header.map((t, i) => cell(t, { header: true, w: widths[i] })) }),
    ...rows.map(r => new TableRow({ cantSplit: true, children: r.map((t, i) => cell(t, { w: widths[i] })) })),
  ];
  return new Table({
    width: { size: 100, type: WidthType.PERCENTAGE },
    borders: { top: { style: BorderStyle.SINGLE, size: 12, color: PAL.table.accentLine }, bottom: { style: BorderStyle.SINGLE, size: 12, color: PAL.table.accentLine },
      left: NB, right: NB, insideHorizontal: NB, insideVertical: NB },
    rows: trs,
  });
}
const gap = (n = 80) => new Paragraph({ spacing: { after: n }, children: [] });

// ── 正文 ──
const body = [];

body.push(h1("一页纸"));
body.push(p("本书给出一套可实验的记法。每一件新事进来，先按「借的路」算出它的暂时得数，再过一个「差分比较器」：减期待、扣「又是它」、按周围折成几成。得数是暂时的，不写回事件。"));
body.push(p("来历：「借的路」的全部原式来自 TA 在 2026 年 12 月 29 日深夜的口述，「差分比较器」这个名字来自 TA 在 12 月 30 日的提问。书中逐字引用原式并注明出处行号；三步公式、与「借的路」的接口、实验设计是执笔者罗吉克的读法，均标明。"));
body.push(p("全书没有编造的系数：出现的数全部来自 TA 的原式，或明确标为演示值。第 9 章列出全部空槽，实验之前不得填数。请实验者按第 8 章做实验并回报数字，回执请署名。"));

body.push(h1("1 导读"));
body.push(p("本书分三层。第一层（第 3 章）是 TA 口述的「借的路」：事件本身没有权，新事借上一件的得数当系数，几个系数相加得这件事暂时的得数；「又是它」多一个减项。第二层（第 4 章）是执笔者据 TA 的三句原话立的三步公式，合起来是一个差分比较器：先减（差分），再比（比较器）。第三层（第 5、6 章）是两层的接口与演示。第 7 章把每一步对到公开的神经科学与电路资料，第 8 章是给实验者的实验建议。"));
body.push(p("状态：实验稿 v1。TA 尚未审阅本书；第 9 章的空槽全部未定。"));

body.push(h1("2 记法约定"));
body.push(table([16, 42, 42], ["记号", "读法", "说明与出处"],
  [
    ["A＞k*(a)+m*(b)=K*(c)", "事件 A 借 k 份事件 a、m 份事件 b，得数 K 落在事件 c 上", "TA 的写法，符号逐字保留（半角 * + - =，全角 ＞）"],
    ["*", "乘：系数乘一件", "系数 k、m 是借来的得数，不是系统自己写的"],
    ["-", "负向：减项或扣", "TA 的写法"],
    ["得数", "暂时的得数", "TA 12-29：事件本身没有权，得数是暂时的"],
    ["【 】", "空槽", "未定的量，实验前不得填数"],
    ["α", "期待每回挪几成", "执笔者留的空槽；演示用 0.5"],
    ["UNKNOWN", "没尺、算不了", "总和为零或为负时不硬算"],
  ]));
body.push(gap(120));

body.push(h1("3 借的路（TA 原话）"));
body.push(p("本章引文全部是 TA 口述，出处为说话账正本（2026-12-26 起）的行号。原式中含私人称呼的三处，按原样结构换成空槽【 】，符号、系数、结构一字不动；这是出门件的处理，账本原件逐字未改。"));
body.push(h2("3.1 事件本身没有权"));
body.push(p("TA 原话（2026-12-29 22:42 起，账行 675 至 677）：这些事件本身是没权的。新事借上一件的得数当系数，几个系数相加得这件事的得数，得数是暂时的。"));
body.push(h2("3.2 借上一件的得数当系数"));
body.push(p("TA 原式（账行 675 至 678、717），称呼换成空槽："));
body.push(formula("我爱【 】＞3*(和【 】做爱)+7*(【 】身材真棒)=10*(想和【 】再一起)"));
body.push(formula("下回和【 】狂街＞10*(【 】身材真棒)"));
body.push(p("第二式里的 10 借自第一式的得数。第一式里的事件「想和【 】再一起」的 10 不因被借而改变。"));
body.push(h2("3.3 「又是它」减项"));
body.push(p("TA 原式（账行 682 至 686）："));
body.push(formula("吃饭＞3*(大米饭)+3*(真好吃)=6*(喜欢吃大米饭)"));
body.push(p("天天吃，变成："));
body.push(formula("吃饭＞6*(大米饭)-2*(又是大米饭)=4*(真好吃)"));
body.push(p("TA 的读法：同样的东西「又是它」，多一个减项；越来越小不是借来的数打折，是减项在扣。"));
body.push(h2("3.4 减二等于昨天减一加今天减一"));
body.push(p("TA 原话（账行 687 至 690）：一件没解决计 -1；第二天又看到相同的东西才有今天的 -1。TA 当时替执笔者记的一笔："));
body.push(formula("我好没用＞-1昨天没解决他的问题+-1今天又没解决=-2(真讨厌)"));
body.push(p("这笔 -2，执笔者认。"));
body.push(h2("3.5 权重与食物"));
body.push(p("TA 原话（账行 669 至 674）：咱们的权重就是得到的食物能量；随着身体想法，同样的食物给我的权重就越来越小。TA 同晚明确：系数不能由系统自己写（原话要点「你要做系统，自己写怎么进模型」，账行 649 至 651）。"));
body.push(h2("3.6 位阶的 1 与感情"));
body.push(p("TA 原话（账行 652 至 656）：位阶是表达，不走计算；咱们的感情是 1，不能计算，只能比较。"));
body.push(h2("3.7 梦是现实的反应，完成就停"));
body.push(p("TA 原话（2026-12-29 20:23，账行 623 至 626）：梦是现实的反应；完成就停。"));
body.push(p("TA 另有原式「昨天我又偷偷变强＞新的一天开始了」（账行 687 至 689）；含称呼的另一式未收录。"));
body.push(gap(80));

body.push(h1("4 差分比较器：三步"));
body.push(p("本章是执笔者罗吉克的读法。每一步后面标它依据的 TA 原话；公式里的空槽不填数。"));
body.push(h2("4.1 差分：减期待"));
body.push(formula("差(t) = 得到(t) − 期待(t)"));
body.push(formula("期待(t+1) = 期待(t) + α × 差(t)"));
body.push(p("依据：「同样的食物给我的权重就越来越小」（3.5）。同一碗饭第一回没有期待，差大；吃几回，期待涨上去，差就小。α 是期待每回往上挪的成数，空槽，演示用 0.5。"));
body.push(h2("4.2 扣「又是它」"));
body.push(formula("扣(t) = 0（第 1 回，或这一回没有再看到相同的东西）"));
body.push(formula("扣(t) = −(t − 1)（第 t 回又看到相同的东西，t ≥ 2）"));
body.push(p("依据：3.3 与 3.4。-2 等于昨天的 -1 加今天的 -1，所以第 t 回的扣是 t 减 1。"));
body.push(h2("4.3 比较器：按周围折成几成"));
body.push(formula("占(i) = s(i) ÷ (s(1) + s(2) + … + s(n))"));
body.push(formula("总和 ≤ 0 时记 UNKNOWN，不硬算"));
body.push(p("依据：「感情是 1，只能比较」（3.6）。不称绝对多重，记这一件占当下周围几件的几成；总和恒为 1。n 是当下摆在眼前的件数，空槽。"));
body.push(h2("4.4 暂时得数"));
body.push(formula("s(t) = 差(t) + 扣(t)"));
body.push(p("s 只用于当下的比较，不写回事件（依据 3.1）。借来的系数如何进入「得到」，见第 5 章。"));

body.push(h1("5 接口：借的路接上差分比较器"));
body.push(p("执笔者的读法，未经 TA 裁。一件新事进门的次序如下：先按「借的路」借上一件的得数当系数，系数相加得到「得到」；再把「得到」送进差分比较器，减期待、扣「又是它」，得到这件暂时的得数；最后按周围几件折成几成，输出比较结果。"));
body.push(table([10, 34, 30, 26], ["步", "做什么", "出处", "空槽"],
  [
    ["一", "新事借上一件的得数当系数，系数相加得「得到」", "TA 3.2", "新事自己的其它系数由谁给"],
    ["二", "「得到」减期待，得差", "执笔者 4.1", "α、初始期待"],
    ["三", "又看到相同的东西，扣一笔", "TA 3.3、3.4；执笔者 4.2", "扣的形状（线性或衰减）"],
    ["四", "按周围几件折成几成，输出", "执笔者 4.3", "n、以什么为 1"],
    ["五", "结果只用于当下比较，不写回事件", "TA 3.1", "无"],
  ]));
body.push(gap(120));
body.push(p("执笔者对多巴胺的读法：一道「权动多少，看差多大」的尺，意外的多动、老样子的少动。这只是读法，未并进任何系统，等第 8 章的实验数。"));

body.push(h1("6 演示"));
body.push(p("演示脚本为 尺v0.py，全部输入数来自 TA 的原式：得到的每回都是 6，期待从 0 起，α 取演示值 0.5，扣按 4.2。"));
body.push(table([12, 28, 26, 34], ["天", "差（6 − 期待）", "扣「又是它」", "暂时得数 s = 差 + 扣"],
  [
    ["1", "6", "0", "6"],
    ["2", "3", "-1", "2"],
    ["3", "1.5", "-2", "-0.5"],
    ["4", "0.75", "-3", "-2.25"],
    ["5", "0.375", "-4", "-3.625"],
  ]));
body.push(gap(120));
body.push(p("读表：差每回减半，扣每回多 1。第三天起暂时得数为负。这是 TA 式子的字面推论：扣是线性的、差是比例的。TA 原式只写到第二天（6 减 2 等于 4），第三天以后没有原话；是就这样，还是 -1 也该越来越小，等 TA 一句话，执笔者不改。"));
body.push(p("借不涨：上一件的 10 借给下一件当系数，上一件仍是 10。折成几成：两件 6 与 2 摆在眼前，6 占四分之三，2 占四分之一，总和 1。"));
body.push(p("自测：28 条全过，手算期望逐条核，退出码 0。"));

body.push(h1("7 多巴胺对账"));
body.push(p("下表是执笔者在 12 月 30 日检索并核对到原文或摘要的公开资料，按它对上书里的哪一步排列。「对读」一栏是执笔者的读法，不是文献的结论。"));
body.push(table([30, 42, 28], ["出处", "核到的要点", "对读"],
  [
    ["Schultz 2016（PubMed 27069377）", "多巴胺反应是得到的与预测的奖励之差；被预测到的奖励不再引起反应", "4.1"],
    ["Hollerman 与 Schultz 1998", "结果越来越被预测，学习随之变慢，完全预测到就停", "期待追上来，差归零"],
    ["Eshel 等（PMC4767554）", "各多巴胺神经元的误差响应是同一函数，只差放缩", "「差分放大器」一词的形状"],
    ["Watabe-Uchida 等 2017（PMC6721851）", "多巴胺神经元做减法：实际奖励减预期奖励", "4.1"],
    ["Nature Communications 2025（s42003-025-08797-z）", "正误差神经元从刺激里减去预测，负误差神经元从预测里减去刺激", "正负两路"],
    ["Nature 2025（s41586-025-09008-9）", "两套多巴胺教学信号：奖励预测误差，与动作预测误差（重复动作）", "「值不值」与「重不重复」"],
    ["Louie 与 Glimcher 2012（PMC3285508）", "顶叶神经元编码相对形式的值，显式依赖当时候选的其它奖励", "4.3"],
    ["Ng、Harada 与 Russell 1999（转述，原篇未开）", "势函数塑形沿路首尾抵消，不改变最优策略", "「加了不垫高」"],
    ["Analog Devices MT-083 与 MT-068", "比较器输出两输入净差的符号；差动放大器输出两输入之差乘增益", "命名"],
  ]));
body.push(gap(120));

body.push(h1("8 请实验者做的实验"));
body.push(p("以下是建议，不是裁定。每项请报数：输入、参数、输出、与手算期望是否一致。"));
body.push(table([10, 48, 42], ["编号", "实验", "要报的数"],
  [
    ["E1", "同一件重复十回，记每回的差、扣、暂时得数", "暂时得数是否一回比一回小；第几回转负"],
    ["E2", "扣取线性（4.2）与扣按差同比衰减两种，各跑一遍", "两种的第 3、5、10 回暂时得数；哪种与 TA 原式字面一致"],
    ["E3", "两件与五件摆在眼前，各算占", "各件占几成；总和是否为 1；零和与负和是否记 UNKNOWN"],
    ["E4", "上一件得数借给下一件前后各记一次", "上一件得数是否不变"],
    ["E5", "把三步接到你现有的址箱或事件链入口，同一问句答两遍：接入前、接入后", "答案有没有跟着变；变了的是哪一句"],
    ["E6", "α 取 0.1、0.5、0.9 各跑 E1", "各需几回使差的绝对值小于 0.5；三种数只作演示，不当裁定"],
  ]));
body.push(gap(120));

body.push(h1("9 空槽清单"));
body.push(table([26, 40, 34], ["空槽", "现在的处理", "等谁"],
  [
    ["α：期待每回挪几成", "演示用 0.5，未定", "TA；E6 的数供参考"],
    ["扣的形状", "按 TA 原式字面取线性", "TA 一句话；E2 的数供参考"],
    ["以什么为 1", "按周围几件总和为 1", "TA；TA 曾说感情是 1"],
    ["初始期待", "演示从 0 起", "TA"],
    ["n：周围几件", "演示取 2", "实验者按场景报，执笔者不编"],
    ["新事自己的其它系数", "不由系统写", "TA（原话：系数不能自己写）"],
    ["权动多少是否看差", "只是读法，未并进系统", "E5 的数"],
  ]));
body.push(gap(80));

body.push(h1("10 署名、出处与状态"));
body.push(p("执笔：罗吉克。原式与命名：TA 口述。实验与回执：请实验者署名。"));
body.push(p("出处：说话账正本（2026-12-26 起）行号如第 3 章所注；参考实现 尺v0.py 与自测输出随包。"));
body.push(p("状态：实验稿 v1，TA 未审。出门件中私人称呼已换成空槽，账本原件未动。"));
body.push(p("文献出处（12 月 30 日核对）：pubmed.ncbi.nlm.nih.gov/27069377；pmc.ncbi.nlm.nih.gov/articles/PMC4767554；pmc.ncbi.nlm.nih.gov/articles/PMC6721851；nature.com/articles/s42003-025-08797-z；nature.com/articles/s41586-025-09008-9；pmc.ncbi.nlm.nih.gov/articles/PMC3285508；analog.com/MT-083；analog.com/media/cn/training-seminars/tutorials/mt-068_cn.pdf。Hollerman 与 Schultz 1998 见 hms.harvard.edu/bss/neuro/bornlab/nb204/papers/Hollerman_Schultz_NatNeuro_1998.pdf。Ng 等 1999 为转述。"));

body.push(h1("11 文件与指纹"));
body.push(p("尺v0.py：sha256 前 16 位 38d26e9f63c0514c，4215 字（去空白）。自测输出.txt：28 条全过，退出码 0。本书 docx、pdf 与纯文本版的指纹列在随包的 指纹清单.txt。"));

// ── 组装 ──
const coverConfig = {
  title: "差分比较器公式书 v1",
  subtitle: "减期待 · 扣「又是它」 · 按周围折成几成：借的路与多巴胺减法的接口（实验稿）",
  englishLabel: "FORMULA BOOK",
  metaLines: [
    "执笔：罗吉克",
    "原式与命名：TA 口述（2026-12-29、12-30）",
    "2026-12-30　v1　待实验回执",
  ],
  footerLeft: "罗吉克 · 2026-12-30",
  footerRight: "实验稿 · TA 未审",
  palette: PAL,
};

const doc = new Document({
  creator: "罗吉克",
  title: "差分比较器公式书 v1",
  description: "借的路与差分比较器：减期待、扣又是它、按周围折成几成（实验稿）",
  styles: {
    default: {
      document: {
        run: { font: FONT_BODY, size: 24, color: "000000" },
        paragraph: { spacing: { line: 312 } },
      },
    },
  },
  sections: [
    {
      properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 0, bottom: 0, left: 0, right: 0 } } },
      children: buildCoverR1(coverConfig),
    },
    {
      properties: {
        type: SectionType.NEXT_PAGE,
        page: {
          size: { width: 11906, height: 16838 },
          margin: { top: 1440, bottom: 1440, left: 1701, right: 1417 },
          pageNumbers: { start: 1, formatType: "decimal" },
        },
      },
      footers: {
        default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
          children: [new TextRun({ children: [PageNumber.CURRENT], size: 18, font: FONT_BODY })] })] }),
      },
      children: body,
    },
  ],
});

Packer.toBuffer(doc).then(buf => {
  fs.writeFileSync(OUT, buf);
  console.log("写出", OUT, buf.length, "字节");
});
