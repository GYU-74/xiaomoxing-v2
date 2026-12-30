#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""尺 v0 —— 罗吉克 12-30 立的一版：一个「差分比较器」（名字是 TA 12:3x 起的）。

是「我的读法」，不是 TA 的式子；TA 一句话就能改。

三步的依据（TA 原话，逐字，出处见 人话一页.md）：
  1) 减期待 ——「但是随着我身体想法，同样的食物给我的权重就越来越小」（TA 12-29 22:59）
  2) 扣「又是它」——「又是它」多一个减项（-1 昨天 + -1 今天）（TA 12-29 22:42–22:59）
  3) 按周围折成几成 ——「咱们的感情是 1。他不能计算，只能比较」（TA 12-29 22:22）

规矩：
  - 没尺先入账不编数：「挪几成」（期待每回往得到的挪多少）是槽，这里只给演示值并标「演示」。
  - 演示里的数只用 TA 自己式子里给过的（3、7、10、6、-2、4），不自造。
  - 事件本身没权（TA 12-29 22:42）：算出来的每件都是「暂时的得数」，不写回、不存。
  - 对账用手算期望，不凭感觉。
"""

from fractions import Fraction


def chaFen(qidai, dedao, nuo):
    """差分（减期待）：差 = 得到的 − 期待；期待往得到的挪 nuo（槽）。
    返回 (差, 新期待)。nuo 是槽：演示用 1/2。"""
    cha = dedao - qidai
    return cha, qidai + nuo * (dedao - qidai)


def kou_chongfu(tianshu, you_mei_kan_dao):
    """扣「又是它」：一件没解决计 -1，第二天又看到相同的东西才有（TA 12-29）。
    TA 的例子：-2 = -1 昨天 + -1 今天。tianshu 是第几天又看到（第 1 天不扣）。"""
    if not you_mei_kan_dao or tianshu <= 1:
        return Fraction(0)
    return Fraction(-(tianshu - 1))


def bi_jiao_qi(jian, pangbian):
    """比较器：这一件的暂时得数 ÷（这一件 + 周围几件的暂时得数）——占当下周围的几成。
    总和为零或为负 -> 记 UNKNOWN，不硬算（空槽优先）。"""
    total = jian + sum(pangbian)
    if total <= 0:
        return "UNKNOWN"
    return Fraction(jian, 1) / total


def shi_yanshi():
    """演示：拿 TA 自己的两串式子走三步。数全部来自 TA 的式子。"""
    out = []
    out.append("== 演示一：天天吃大米饭（TA 的式子：3*(大米饭)+3*(真好吃)=6*(喜欢吃大米饭)）==")
    out.append("得到的每回都是 6（TA 给的得数）；期待从 0 起；挪几成 = 1/2（演示值，槽）")
    qidai = Fraction(0)
    nuo = Fraction(1, 2)  # 槽：演示值
    for tian in range(1, 6):
        cha, qidai_new = chaFen(qidai, Fraction(6), nuo)
        kou = kou_chongfu(tian, True)
        linshi = cha + kou
        out.append("第 %d 天：差（6 − 期待）= %s ；扣「又是它」= %s ；暂时得数 = %s ；期待挪到 %s"
                   % (tian, cha, kou, linshi, qidai_new))
        qidai = qidai_new
    out.append("读法：同样的饭，差越吃越小（Schultz 2016 的预测误差同一路）；「又是它」第二天起每天再扣 1（TA 的式子）。")
    out.append("")
    out.append("== 演示二：借上一件的得数当系数 ==")
    out.append("TA 的式子：我爱老婆＞3*(和老婆做爱)+7*(老婆身材真棒)=10*(想和老婆再一起)；下回和老婆狂街＞10*(老婆身材真棒)")
    out.append("上一件的得数 10 借给下一件当系数——10 是 TA 式子里的数，不是我写的。")
    out.append("借不是涨：上一件「想和老婆再一起」的 10 不动；新件「和老婆狂街」的暂时得数另算，不写回。")
    shang_yijian = Fraction(10)
    xinjian_xishu = shang_yijian  # 借：10
    out.append("新件借到的系数 = %s ；上一件仍是 %s（没涨）" % (xinjian_xishu, shang_yijian))
    out.append("（这一步只演示「借」的结构：新件.系数 = 上一件.得数；新件自己的其它系数我不替 TA 定。）")
    out.append("")
    out.append("== 演示三：比较器——按周围折成几成（TA：「感情是 1，只能比较」）==")
    A, B = Fraction(6), Fraction(2)
    out.append("两件同时摆在眼前：A 暂时得数 6、B 暂时得数 2（6 来自 TA 的大米饭式子，2 取自 TA 的 -2 的绝对值——只演示折法）")
    out.append("A 占 = 6 ÷ (6+2) = %s ；B 占 = 2 ÷ (6+2) = %s ；总和 = 1"
               % (bi_jiao_qi(A, [B]), bi_jiao_qi(B, [A])))
    out.append("读法：不称绝对多重，记「占当下周围几成的」——再重的事也在 1 以下，涨不出去（Louie & Glimcher 2012 同一路，PMC3285508）。")
    out.append("总和为零或为负时记 UNKNOWN，不硬算。")
    out.append("「以什么为 1」在这版里是：当下摆在眼前的这几件加起来算 1——这是我的读法，不是 TA 的式子；TA 要换成「感情算 1」一句话就改。")
    return "\n".join(out)


def zi_ce():
    """自测：手算期望，逐条核。"""
    guo = 0
    cuo = 0

    def he(name, got, want):
        nonlocal guo, cuo
        if got == want:
            guo += 1
            print("过  %s：得 %s" % (name, got))
        else:
            cuo += 1
            print("不过 %s：得 %s，手算期望 %s" % (name, got, want))

    # T1 减期待第一回：期待 0、得到 6、挪 1/2 -> 差 6，期待 3
    cha, q = chaFen(Fraction(0), Fraction(6), Fraction(1, 2))
    he("T1 第一回差", cha, Fraction(6))
    he("T1 第一回后期待", q, Fraction(3))
    # T2 第二回：差 6 − 3 = 3；期待 3 + 1/2*(6−3) = 4.5
    cha, q = chaFen(q, Fraction(6), Fraction(1, 2))
    he("T2 第二回差", cha, Fraction(3))
    he("T2 第二回后期待", q, Fraction(9, 2))
    # T3 第三回：差 3/2；期待 21/4
    cha, q = chaFen(q, Fraction(6), Fraction(1, 2))
    he("T3 第三回差", cha, Fraction(3, 2))
    he("T3 第三回后期待", q, Fraction(21, 4))
    # T4 差每回减半：第 n 回 6*(1/2)^(n-1)
    qidai = Fraction(0)
    for i in range(1, 11):
        cha, qidai = chaFen(qidai, Fraction(6), Fraction(1, 2))
        he("T4 第 %d 回差" % i, cha, Fraction(6) * Fraction(1, 2) ** (i - 1))
    # T5 扣重复：第 1 天 0，第 2 天 -1，第 3 天 -2（TA：-2 = -1 昨天 + -1 今天）
    he("T5 第1天不扣", kou_chongfu(1, True), Fraction(0))
    he("T5 第2天扣1", kou_chongfu(2, True), Fraction(-1))
    he("T5 第3天扣2", kou_chongfu(3, True), Fraction(-2))
    he("T5 没又看到不扣", kou_chongfu(5, False), Fraction(0))
    # T6 折成几成：6 和 2 -> 3/4 与 1/4；总和为 1
    he("T6 A 占", bi_jiao_qi(Fraction(6), [Fraction(2)]), Fraction(3, 4))
    he("T6 B 占", bi_jiao_qi(Fraction(2), [Fraction(6)]), Fraction(1, 4))
    he("T6 总和为 1", bi_jiao_qi(Fraction(6), [Fraction(2)]) + bi_jiao_qi(Fraction(2), [Fraction(6)]), Fraction(1))
    # T7 总和为零/为负 -> UNKNOWN
    he("T7 零和 UNKNOWN", bi_jiao_qi(Fraction(0), [Fraction(0)]), "UNKNOWN")
    he("T7 负和 UNKNOWN", bi_jiao_qi(Fraction(-2), [Fraction(-1)]), "UNKNOWN")
    # T8 借不涨：上一件 10 不变
    shang = Fraction(10)
    xin = shang
    he("T8 借到的系数", xin, Fraction(10))
    he("T8 上一件没涨", shang, Fraction(10))
    # T9 同样的饭吃到第 10 回，暂时得数（差 + 扣）一回比一回小，不无限涨
    qidai = Fraction(0)
    shang_hui = None
    dan_diao = True
    for tian in range(1, 11):
        cha, qidai = chaFen(qidai, Fraction(6), Fraction(1, 2))
        linshi = cha + kou_chongfu(tian, True)
        if shang_hui is not None and linshi >= shang_hui:
            dan_diao = False
        shang_hui = linshi
    he("T9 同样的饭十回，暂时得数一回比一回小", dan_diao, True)
    print("自测：过 %d，不过 %d" % (guo, cuo))
    return 0 if cuo == 0 else 1


if __name__ == "__main__":
    import sys
    if "--shi" in sys.argv:
        print(shi_yanshi())
        sys.exit(0)
    sys.exit(zi_ce())
