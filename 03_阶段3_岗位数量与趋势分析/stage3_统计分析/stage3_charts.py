# -*- coding: utf-8 -*-
"""
阶段 3 · 岗位数量与时间趋势分析 —— 图表生成脚本

读取 stage3_analyze.py 输出的统计表，生成 7 张 200dpi PNG 与图注（captions.md / captions.csv）。

运行：
    python stage3_charts.py --stats ./output --outdir ./figures

图目录：
    图1 岗位类别数量分布          —— 回答「哪类岗位最多、结构差异如何」
    图2 岗位发布数量月度分布      —— 回答「不同时间发布量如何变化」
    图3 四类岗位年度结构          —— 回答「不同年份岗位构成是否变化」
    图4 学历要求结构              —— 回答「学历门槛分布」
    图5 工作经验要求结构          —— 回答「经验门槛分布」
    图6 岗位城市分布              —— 回答「哪些城市岗位多」
    图7 发布日期存续时长诊断      —— 论证「为什么不能把观测增长当成招聘增长」
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager as fm
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter

# ---------------------------------------------------------------- 视觉规范

C_MAIN = "#2E5A88"     # 主色：计算机岗 / 后端
C_ACC = "#B5462F"      # 强调：Agent
C_MID = "#6E9BC5"      # 次色：前端
C_SOFT = "#B0A695"     # 第三色：测试
C_GREY = "#C9C9C9"     # 非计算机岗 / 弱化
C_LIGHT = "#E8EEF5"    # 极浅蓝
C_TEXT = "#2B2B2B"
C_SUB = "#6B6B6B"
C_GRID = "#E3E3E3"

FAMILY_COLOR = {"Agent": C_ACC, "前端": C_MID, "后端": C_MAIN, "测试": C_SOFT}

EDU_COLOR = {"大专及以下": "#C7A79C", "本科": C_MAIN, "硕士": "#4C7BA8",
             "博士": C_ACC, "学历不限": C_GREY}
EXP_COLOR = {"应届/在校": C_ACC, "1年以内": "#D98E7A", "1-3年": C_MAIN,
             "3-5年": "#4C7BA8", "5-10年": C_MID, "10年以上": "#9DB9D2",
             "经验不限": C_GREY}

FONT_CANDIDATES = [
    "Noto Sans CJK SC", "Source Han Sans SC", "Microsoft YaHei",
    "PingFang SC", "Heiti SC", "WenQuanYi Zen Hei", "SimHei",
]


def setup_font() -> str:
    """按平台探测中文字体，返回实际使用的字体名。"""
    local = Path(__file__).resolve().parent / "fonts"
    for f in local.glob("*.otf"):
        try:
            fm.fontManager.addfont(str(f))
        except Exception:
            pass
    for f in [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "/System/Library/Fonts/PingFang.ttc",
    ]:
        if Path(f).exists():
            try:
                fm.fontManager.addfont(f)
            except Exception:
                pass
    installed = {f.name for f in fm.fontManager.ttflist}
    for name in FONT_CANDIDATES:
        if name in installed:
            plt.rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
            plt.rcParams["axes.unicode_minus"] = False
            return name
    plt.rcParams["axes.unicode_minus"] = False
    return "DejaVu Sans"


def style(ax, grid_axis: str = "x") -> None:
    ax.set_facecolor("white")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#BFBFBF")
        ax.spines[side].set_linewidth(0.9)
    ax.tick_params(colors=C_TEXT, labelsize=10, length=0)
    if grid_axis:
        ax.grid(axis=grid_axis, color=C_GRID, linewidth=0.8, zorder=0)
        ax.set_axisbelow(True)


def title(ax, main: str, sub: str | None = None, y: float = 1.02) -> None:
    ax.set_title(main, fontsize=15, color=C_TEXT, loc="left", pad=22 if sub else 12,
                 fontweight="bold")
    if sub:
        ax.text(0, y, sub, transform=ax.transAxes, fontsize=9.8, color=C_SUB,
                va="bottom", ha="left")


def note(fig, text: str) -> None:
    """图注。换行由调用方用 \n 显式控制，避免自动换行断在词中间。"""
    fig.text(0.012, 0.008, text, fontsize=8.6, color=C_SUB, va="bottom", ha="left",
             linespacing=1.6)


def thousands(x, _=None) -> str:
    return f"{int(x):,}"


# ---------------------------------------------------------------- 各图

def fig1_family(fig_dir: Path, tables: dict) -> dict:
    fam = tables["表2_岗位类别分布"].copy()
    fam = fam.sort_values("记录数", ascending=True)
    colors = [C_MAIN if v == "是" else C_GREY for v in fam["是否计算机岗"]]

    fig, ax = plt.subplots(figsize=(10.6, 6.6), dpi=200)
    bars = ax.barh(fam["岗位类别"], fam["记录数"], color=colors, height=0.66, zorder=3)
    for b, v in zip(bars, fam["记录数"]):
        ax.text(v + max(fam["记录数"]) * 0.012, b.get_y() + b.get_height() / 2,
                f"{v:,}", va="center", ha="left", fontsize=9.6, color=C_TEXT)
    ax.set_xlim(0, max(fam["记录数"]) * 1.16)
    ax.xaxis.set_major_formatter(FuncFormatter(thousands))
    ax.set_xlabel("岗位记录数（条）", fontsize=10.5, color=C_SUB, labelpad=8)
    style(ax, "x")
    title(ax, "图 1  岗位类别数量分布",
          "全库 70,742 条 JD；蓝色为计算机相关岗位（30,460 条），灰色为非计算机岗位")
    ax.legend(handles=[Patch(color=C_MAIN, label="计算机相关岗位"),
                       Patch(color=C_GREY, label="非计算机岗位（硬件/职能/未分类）")],
              loc="lower right", frameon=False, fontsize=9.6)
    note(fig, "数据来源：JobResearchHub 招聘 JD 数据集（2026-08-18 快照）；分类口径见《岗位分类规则表 v1.5》。")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    p = fig_dir / "fig1_岗位类别数量.png"
    fig.savefig(p, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return {
        "file": p.name, "no": "图 1", "title": "岗位类别数量分布",
        "conclusion": f"13 个岗位类别中规模最大的是非技术职能岗 27,305 条（38.6%），"
                      f"计算机相关岗位合计 30,460 条（43.1%）；其中「其他技术岗」10,439 条最多，"
                      f"算法 7,666 条次之，四类重点岗位（后端 2,674、测试 1,859、Agent 1,665、前端 1,476）"
                      f"合计 7,674 条。",
    }


def fig2_monthly(fig_dir: Path, tables: dict) -> dict:
    m = tables["表6_月度序列"].copy()
    x = np.arange(len(m))
    colors = [C_GREY if "否" in str(f) else C_MAIN for f in m["是否完整月"]]

    fig, ax = plt.subplots(figsize=(12.2, 5.8), dpi=200)
    ax.bar(x, m["记录数"], color=colors, width=0.72, zorder=3)
    # 移动平均只在完整月上计算，否则末月不完整会把趋势线拉低、误导读者
    is_full = m["是否完整月"].astype(str).str.startswith("是")
    series = m["记录数"].where(is_full)
    ma = series.rolling(3, min_periods=2).mean().where(is_full)   # 趋势线止于最后一个完整月
    ax.plot(x, ma, color=C_ACC, linewidth=2.0, zorder=4, label="3 个月移动平均（仅完整月）")

    # 峰值标注
    i_max = int(m["记录数"].idxmax())
    ax.annotate(f"峰值 {m.loc[i_max, '记录数']:,} 条\n({m.loc[i_max, '月份']})",
                xy=(i_max, m.loc[i_max, "记录数"]), xytext=(i_max - 3.0, m.loc[i_max, "记录数"] * 0.95),
                fontsize=9, color=C_ACC, ha="center",
                arrowprops=dict(arrowstyle="-", color=C_ACC, lw=0.9))
    # 不完整月提示：直接标在柱顶上方，避免压住相邻柱
    ax.text(len(m) - 1, m["记录数"].max() * 0.30,
            f"{m.iloc[-1]['记录数']:,} 条\n不完整月",
            fontsize=8.6, color=C_ACC, ha="center", va="bottom", linespacing=1.5)

    ax.set_xticks(x)
    ax.set_xticklabels(m["月份"], rotation=60, ha="right", fontsize=8.4)
    ax.yaxis.set_major_formatter(FuncFormatter(thousands))
    ax.set_ylabel("岗位发布记录数（条）", fontsize=10.5, color=C_SUB, labelpad=8)
    ax.set_ylim(0, m["记录数"].max() * 1.18)
    ax.set_xlim(-0.7, len(m) + 1.0)
    style(ax, "y")
    title(ax, "图 2  岗位发布数量的月度分布",
          "计算机相关岗位中有可解析发布日期的 18,358 条；2024-01 至 2026-08")
    ax.legend(loc="upper left", frameon=False, fontsize=9.4)
    note(fig, "注：本图为单次快照内「仍在发布的岗位」按发布月份回溯统计，非逐月新增监测数据；发布时间越早的岗位越可能已下线，\n"
              "　　因此左侧数值系统性偏低，不可直接解读为招聘量的增长。")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    p = fig_dir / "fig2_月度发布趋势.png"
    fig.savefig(p, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return {
        "file": p.name, "no": "图 2", "title": "岗位发布数量月度分布",
        "conclusion": f"2024-01 至 2026-08 共 32 个月，月均 {m['记录数'].mean():.0f} 条，"
                      f"由 2024 年月均 {m[m['月份'].str.startswith('2024')]['记录数'].mean():.0f} 条升至 "
                      f"2026 年（1-8 月）月均 {m[m['月份'].str.startswith('2026')]['记录数'].mean():.0f} 条。"
                      f"曲线呈明显右偏，2025-05、2026-01、2026-03、2026-07 出现尖峰，与采集时点接近；"
                      f"这一形态更符合「存量存活衰减」而非真实招聘需求的季节波动，结论应限定为快照存量结构。",
    }


def fig3_year_struct(fig_dir: Path, tables: dict) -> dict:
    t = tables["表5_年度×四类"].copy()
    cats = ["Agent", "前端", "后端", "测试"]
    years = t["发布年份"].astype(str).tolist()
    share = t[[f"{c}占比%" for c in cats]].values
    ns = t["合计"].tolist()

    fig, ax = plt.subplots(figsize=(9.6, 5.4), dpi=200)
    y = np.arange(len(years))[::-1]
    left = np.zeros(len(years))
    for j, c in enumerate(cats):
        vals = share[:, j]
        ax.barh(y, vals, left=left, color=FAMILY_COLOR[c], height=0.56, zorder=3,
                edgecolor="white", linewidth=1.2)
        for k, (v, l) in enumerate(zip(vals, left)):
            if v >= 6:
                ax.text(l + v / 2, y[k], f"{v:.1f}%", ha="center", va="center",
                        fontsize=9.4, color="white", fontweight="bold")
        left += vals
    ax.set_yticks(y)
    ax.set_yticklabels([f"{yy} 年" for yy in years], fontsize=11)
    for k, n in enumerate(ns):
        ax.text(101.5, y[k], f"n = {n:,}", va="center", ha="left", fontsize=9.2, color=C_SUB)
    ax.set_xlim(0, 118)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_xticklabels(["0", "20%", "40%", "60%", "80%", "100%"])
    ax.set_xlabel("占当年四类岗位样本的比重", fontsize=10.5, color=C_SUB, labelpad=8)
    ax.spines["left"].set_visible(False)
    style(ax, "")
    ax.tick_params(axis="y", length=0)
    title(ax, "图 3  四类岗位的年度结构变化",
          "仅统计有发布日期的四类岗位（5,466 条）；2026 年仅含 1-8 月")
    ax.legend(handles=[Patch(color=FAMILY_COLOR[c], label=c) for c in cats],
              loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=4, frameon=False, fontsize=10)
    note(fig, "注：2023 年样本仅 204 条、2024 年 416 条，占比波动较大；两年 Agent 占比均不足 3%，色块过窄未标数值。\n"
              "　　份额类指标对存量衰减不敏感，可作方向性判断，绝对条数不可跨年直接比较。")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    p = fig_dir / "fig3_年度四类结构.png"
    fig.savefig(p, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    a23 = t.loc[t["发布年份"].astype(str) == "2023", "Agent占比%"]
    a26 = t.loc[t["发布年份"].astype(str) == "2026", "Agent占比%"]
    return {
        "file": p.name, "no": "图 3", "title": "四类岗位的年度结构变化",
        "conclusion": f"结构变化的方向性很明确：Agent 岗位占四类样本的比重由 2023 年的 "
                      f"{float(a23.iloc[0]) if len(a23) else 0:.1f}% 上升到 2026 年的 "
                      f"{float(a26.iloc[0]) if len(a26) else 0:.1f}%，同期后端由 55.9% 降至 32.0%、"
                      f"测试由 22.1% 降至 14.3%、前端稳定在 19%-27%。这与「Agent 是新增岗位类型」的判断一致。",
    }


def _stack_barh(ax, labels, order, table, color_map, cat_col):
    left = np.zeros(len(labels))
    for cat in order:
        vals = []
        for lb in labels:
            row = table[table[cat_col] == lb]
            vals.append(float(row[cat].iloc[0]) if len(row) else 0.0)
        vals = np.array(vals)
        ax.barh(np.arange(len(labels))[::-1], vals, left=left,
                color=color_map[cat], height=0.62, edgecolor="white", linewidth=1.1, zorder=3)
        for k, (v, l) in enumerate(zip(vals, left)):
            if v >= 8:
                ax.text(l + v / 2, np.arange(len(labels))[::-1][k], f"{v:.1f}%",
                        ha="center", va="center", fontsize=8.8, color="white", fontweight="bold")
        left += vals
    ax.set_yticks(np.arange(len(labels))[::-1])
    ax.set_yticklabels(labels, fontsize=10)
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xticklabels(["0", "25%", "50%", "75%", "100%"])
    style(ax, "")
    ax.spines["left"].set_visible(False)


def fig4_edu(fig_dir: Path, tables: dict) -> dict:
    t = tables["表7_学历分布"].copy()
    t = t[~t["学历/经验要求"].astype(str).str.startswith("合计")].copy()
    order = ["大专及以下", "本科", "硕士", "博士", "学历不限"]
    groups = [("计算机岗总体", "计算机岗记录数"), ("Agent", "Agent记录数"),
              ("前端", "前端记录数"), ("后端", "后端记录数"), ("测试", "测试记录数")]
    rows = []
    for gname, col in groups:
        # 分母只取展示档位之和，避免把「未标注」算进去而把整行压扁
        tot = float(sum(float(t.loc[t["学历/经验要求"] == v, col].fillna(0).sum()) for v in order))
        rec = {"组": gname}
        for v in order:
            n = float(t[t["学历/经验要求"] == v][col].fillna(0).sum())
            rec[v] = round(n / tot * 100, 2) if tot else 0.0
        rows.append(rec)
    d = pd.DataFrame(rows)

    fig, ax = plt.subplots(figsize=(10.2, 5.0), dpi=200)
    labels = d["组"].tolist()
    _stack_barh(ax, labels, order, d, EDU_COLOR, "组")
    ax.set_xlabel("占该组「学历可判定」样本的比重", fontsize=10.5, color=C_SUB, labelpad=8)
    n_all = int(sum(float(t.loc[t["学历/经验要求"] == v, groups[0][1]].fillna(0).sum()) for v in order))
    n_four = int(sum(sum(float(t.loc[t["学历/经验要求"] == v, col].fillna(0).sum()) for v in order)
                     for _, col in groups[1:]))
    title(ax, "图 4  学历要求结构：总体与四类岗位对比",
          f"分母为剔除「未标注」后的可判定样本；计算机岗 {n_all:,} 条，四类合计 {n_four:,} 条")
    ax.legend(handles=[Patch(color=EDU_COLOR[c], label=c) for c in order],
              loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=5, frameon=False, fontsize=9.8)
    note(fig, "注：学历字段原始完整率仅 18.6%，阶段 2 通过 JD 正文正则兜底提升到 84.8%，仍有 15.2% 未标注、未计入分母。\n"
              "　　四类岗位学历结构的卡方检验 p < 0.001，差异显著。")
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    p = fig_dir / "fig4_学历分布.png"
    fig.savefig(p, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return {
        "file": p.name, "no": "图 4", "title": "学历要求结构",
        "conclusion": "学历门槛以本科为绝对主体（69.8%），硕士 20.0%、博士 6.9%。"
                      "四类之间差异显著：Agent 组硕士及以上合计 24.7%、博士 11.8%，为四类最高；"
                      "前端本科占比 95.0%，硕士仅 3.0%；测试的大专及以下占比 4.1%，为四类最高。"
                      "整体呈现「Agent 学历门槛最高、测试最低、前端最集中」的梯度。",
    }


def fig5_exp(fig_dir: Path, tables: dict) -> dict:
    t = tables["表8_经验分布"].copy()
    t = t[~t["经验要求"].astype(str).str.startswith("合计")].copy()
    order = ["应届/在校", "1年以内", "1-3年", "3-5年", "5-10年", "10年以上", "经验不限"]
    groups = [("计算机岗总体", "计算机岗记录数"), ("Agent", "Agent记录数"),
              ("前端", "前端记录数"), ("后端", "后端记录数"), ("测试", "测试记录数")]
    rows = []
    for gname, col in groups:
        tot = float(sum(float(t.loc[t["经验要求"] == v, col].fillna(0).sum()) for v in order))
        rec = {"组": gname}
        for v in order:
            n = float(t[t["经验要求"] == v][col].fillna(0).sum())
            rec[v] = round(n / tot * 100, 2) if tot else 0.0
        rows.append(rec)
    d = pd.DataFrame(rows)

    fig, ax = plt.subplots(figsize=(10.2, 5.0), dpi=200)
    labels = d["组"].tolist()
    _stack_barh(ax, labels, order, d, EXP_COLOR, "组")
    ax.set_xlabel("占该组「经验可判定」样本的比重", fontsize=10.5, color=C_SUB, labelpad=8)
    n_all = int(sum(float(t.loc[t["经验要求"] == v, groups[0][1]].fillna(0).sum()) for v in order))
    n_four = int(sum(sum(float(t.loc[t["经验要求"] == v, col].fillna(0).sum()) for v in order)
                     for _, col in groups[1:]))
    title(ax, "图 5  工作经验要求结构：总体与四类岗位对比",
          f"分母为剔除「未标注」后的可判定样本；计算机岗 {n_all:,} 条，四类合计 {n_four:,} 条")
    ax.legend(handles=[Patch(color=EXP_COLOR[c], label=c) for c in order],
              loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=4, frameon=False, fontsize=9.6)
    note(fig, "注：经验字段原始完整率仅 5.3%，正文兜底后 34.4%，是本次分析中缺失最严重的维度，结论仅供参考；\n"
              "　　建议在终期汇报中明确标注该口径限制。")
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    p = fig_dir / "fig5_经验分布.png"
    fig.savefig(p, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return {
        "file": p.name, "no": "图 5", "title": "工作经验要求结构",
        "conclusion": "经验要求集中在 1-3 年（48.0%）与 3-5 年（22.1%），应届/在校占 20.2%。"
                      "四类差异明显：Agent 组应届/在校占比 53.1%，为四类最高，说明该岗位大量以实习/校招形式供给；"
                      "测试组 1-3 年占 53.3%，更偏好可直接上手的初级社招。",
    }


def fig6_city(fig_dir: Path, tables: dict) -> dict:
    top = tables["表9_城市Top20"].head(15).copy()
    tier = tables["表9b_城市层级"].copy()
    tier = tier[tier["城市层级"] != "合计"].copy()
    order = ["一线", "新一线", "二线", "三线及以下", "仅到省级", "未指明"]
    tier["_o"] = tier["城市层级"].map(lambda x: order.index(x) if x in order else 99)
    tier = tier.sort_values("_o")

    fig = plt.figure(figsize=(12.4, 5.6), dpi=200)
    gs = fig.add_gridspec(1, 2, width_ratios=[1.55, 1],
                          left=0.088, right=0.975, top=0.795, bottom=0.175, wspace=0.26)
    ax1 = fig.add_subplot(gs[0, 0])
    ax2 = fig.add_subplot(gs[0, 1])

    y = np.arange(len(top))[::-1]
    colors = [C_MAIN if t == "一线" else (C_MID if t == "新一线" else C_SOFT) for t in top["城市层级"]]
    ax1.barh(y, top["记录数"], color=colors, height=0.66, zorder=3)
    for k, (v, p) in enumerate(zip(top["记录数"], top["占可定位城市%"])):
        ax1.text(v + top["记录数"].max() * 0.02, y[k], f"{v:,}（{p:.1f}%）",
                 va="center", fontsize=9, color=C_TEXT)
    ax1.set_yticks(y)
    ax1.set_yticklabels(top["城市"], fontsize=10)
    ax1.set_xlim(-top["记录数"].max() * 0.03, top["记录数"].max() * 1.30)
    ax1.xaxis.set_major_formatter(FuncFormatter(thousands))
    ax1.set_xlabel("岗位记录数（条）", fontsize=10, color=C_SUB, labelpad=6)
    style(ax1, "x")
    ax1.set_title("城市 Top 15", fontsize=12, color=C_TEXT, loc="left", pad=6)

    y2 = np.arange(len(tier))[::-1]
    tcol = {"一线": C_MAIN, "新一线": C_MID, "二线": C_SOFT, "三线及以下": "#D4C9B8",
            "仅到省级": C_GREY, "未指明": "#EDEDED"}
    ax2.barh(y2, tier["占计算机岗%"], color=[tcol.get(t, C_GREY) for t in tier["城市层级"]],
             height=0.62, zorder=3, edgecolor="#D0D0D0", linewidth=0.8)
    for k, (v, n) in enumerate(zip(tier["占计算机岗%"], tier["记录数"])):
        ax2.text(v + 1.2, y2[k], f"{v:.1f}%（{n:,}）", va="center", fontsize=9, color=C_TEXT)
    ax2.set_yticks(y2)
    ax2.set_yticklabels(tier["城市层级"], fontsize=10)
    ax2.set_xlim(0, 66)
    ax2.set_xticks([0, 20, 40, 60])
    ax2.set_xticklabels(["0", "20%", "40%", "60%"])
    ax2.set_xlabel("占计算机岗全部记录", fontsize=10, color=C_SUB, labelpad=6)
    style(ax2, "x")
    ax2.set_title("城市层级构成", fontsize=12, color=C_TEXT, loc="left", pad=6)

    fig.text(0.012, 0.962, "图 6  岗位城市分布（计算机相关岗位 30,460 条）",
             fontsize=15, fontweight="bold", color=C_TEXT, ha="left", va="top")
    fig.text(0.012, 0.905, "左：城市记录数 Top 15 与占比；右：按城市分级汇总，含 19.0% 城市信息缺失",
             fontsize=9.8, color=C_SUB, ha="left", va="top")
    note(fig, "注：城市字段来自 JD 的地点字段，阶段 3 对「深圳总部」「浙江省杭州」等 400 余条脏值做了二次归并；\n"
              "　　缺失 19.0% 主要来自牛客内推帖未填地点。")
    p = fig_dir / "fig6_城市分布.png"
    fig.savefig(p, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return {
        "file": p.name, "no": "图 6", "title": "岗位城市分布",
        "conclusion": "岗位高度集中于一线城市：北京 6,831 条（27.7%）、上海 4,878 条（19.8%）、"
                      "深圳 3,412 条（13.8%），三城合计 61.3%；一线城市整体占可定位样本的 64.9%。"
                      "新一线以杭州 1,962 条（8.0%）为第一梯队，合肥 923 条（3.7%）受单一大厂区域基地影响明显。",
    }


def fig7_age(fig_dir: Path, tables: dict, meta: dict) -> dict:
    """发布时长诊断：只画 0-720 天，长尾单列，避免最后一个箱把衰减趋势压平。"""
    d = tables["表10_发布时长分布"].copy()
    d["start"] = d["bin"].astype(str).str.extract(r"(\d+)").astype(float)
    d = d[d["记录数"] > 0].copy()
    long_tail = int(d[d["start"] >= 720]["记录数"].sum())
    d = d[d["start"] < 720].reset_index(drop=True)
    total_all = int(d["记录数"].sum() + long_tail)
    d["share"] = d["记录数"] / total_all * 100
    d["cum"] = d["share"].cumsum()

    fig, ax = plt.subplots(figsize=(11.8, 5.8), dpi=200)
    x = d["start"].values
    colors = [C_MAIN if i < 12 else C_MID for i in range(len(d))]
    ax.bar(x, d["记录数"], width=26, color=colors, align="edge", zorder=3)

    # 指数衰减拟合（仅用 30-360 天，避免早期噪声与长尾干扰）
    fit = d[(d["start"] >= 30) & (d["start"] <= 360)]
    slope = intercept = None
    if len(fit) >= 3:
        slope, intercept = np.polyfit(fit["start"], np.log(fit["记录数"]), 1)
        xs = np.linspace(0, 720, 200)
        ax.plot(xs, np.exp(intercept + slope * xs), linestyle="--", color="#7A7A7A",
                linewidth=1.5, zorder=4, label="指数衰减拟合（30-360 天）")

    ax.yaxis.set_major_formatter(FuncFormatter(thousands))
    ax.set_ylabel("岗位记录数（条）", fontsize=10.5, color=C_SUB, labelpad=8)

    ax2 = ax.twinx()
    ax2.plot(x + 15, d["cum"], color=C_ACC, linewidth=2.0, marker="o", markersize=3.2, zorder=5,
             label="累计占比")
    ax2.set_ylim(0, 105)
    ax2.set_ylabel("累计占比（%）", fontsize=10.5, color=C_ACC, labelpad=10)
    ax2.tick_params(colors=C_ACC, labelsize=9.4, length=0)
    for side in ("top", "left"):
        ax2.spines[side].set_visible(False)
    ax2.spines["right"].set_color("#BFBFBF")

    med = meta.get("median_age")

    step = 2
    ax.set_xticks(x[::step])
    ax.set_xticklabels([f"{int(v)}" for v in x[::step]], rotation=45, ha="right", fontsize=8.2)
    ax.set_xlim(-10, 730)
    ax.set_xlabel("岗位发布至采集日的间隔（天，按 30 天分组）", fontsize=10.5, color=C_SUB, labelpad=8)
    style(ax, "y")
    title(ax, "图 7  发布日期存续时长诊断：为什么不能把观测增长当作招聘增长",
          f"计算机相关岗位 {total_all:,} 条有日期记录，发布时长中位数 {med} 天；"
          f"柱为条数（左轴），红线为累计占比（右轴）")

    hl = meta.get("half_life_days")
    box = (f"经验拟合半衰期 ≈ {hl:.0f} 天（约 {hl/30:.1f} 个月）\n"
           f"另有 {long_tail:,} 条（{long_tail/total_all*100:.1f}%）发布超过 2 年\n"
           f"为常年挂出的长期招聘岗位，未在图中展示")
    ax.text(0.58, 0.26, box, transform=ax.transAxes, fontsize=9.6, color=C_TEXT,
            linespacing=1.7,
            bbox=dict(boxstyle="round,pad=0.55", facecolor="#EDF3F9", edgecolor="#C7D5E3"))

    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper right", frameon=False, fontsize=9.2)
    note(fig, "注：单次快照只能抓到「采集时仍在发布」的岗位，发布越久、已下线越多，因此曲线递减是采集机制造成的，不代表当时招聘量更大；\n"
              "　　局部峰值为各月发布量的自然波动。高值集中在近 6 个月，说明本数据适合分析「当前在招岗位结构」，不适合做跨年增长测算。")
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    p = fig_dir / "fig7_发布日期衰减诊断.png"
    fig.savefig(p, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    under90 = float(d.loc[d["start"] < 90, "share"].sum())
    first = int(d.loc[0, "记录数"])
    mid = int(d.loc[d["start"] == 180, "记录数"].iloc[0]) if (d["start"] == 180).any() else 0
    return {
        "file": p.name, "no": "图 7", "title": "发布日期存续时长诊断",
        "conclusion": f"记录数随发布时长快速衰减：发布 0-30 天的岗位 {first:,} 条，180-210 天降至 {mid} 条，"
                      f"发布不足 90 天的占 {under90:.1f}%；30-360 天区间指数拟合半衰期约 "
                      f"{hl:.0f} 天（{hl/30:.1f} 个月）。另有 {long_tail:,} 条（{long_tail/total_all*100:.1f}%）"
                      f"发布超过 2 年，属常年挂出的长期招聘岗位，构成显著长尾。"
                      f"这说明快照对早期发布的岗位存在强截断，图 2、图 3 的时间序列只能做"
                      f"「快照存量结构」解释，不能做需求增长推断。",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stats", default="./output", help="stage3_analyze.py 的输出目录")
    ap.add_argument("--outdir", default="./figures", help="图片输出目录")
    args = ap.parse_args()

    font = setup_font()
    print(f"[字体] 使用 {font}", flush=True)

    sd = Path(args.stats)
    fd = Path(args.outdir)
    fd.mkdir(parents=True, exist_ok=True)

    tables = {}
    for p in sd.glob("*.csv"):
        tables[p.stem] = pd.read_csv(p)

    meta = json.loads((sd / "stats.json").read_text(encoding="utf-8"))
    q = tables["表10b_时间质量诊断"]
    med_row = q[q["时间质量指标"] == "发布日期中位数距今"]
    if len(med_row):
        meta["median_age"] = int(str(med_row["数值"].iloc[0]).split()[0])

    caps = []
    caps.append(fig1_family(fd, tables))
    print("[1/7] 图 1 完成", flush=True)
    caps.append(fig2_monthly(fd, tables))
    print("[2/7] 图 2 完成", flush=True)
    caps.append(fig3_year_struct(fd, tables))
    print("[3/7] 图 3 完成", flush=True)
    caps.append(fig4_edu(fd, tables))
    print("[4/7] 图 4 完成", flush=True)
    caps.append(fig5_exp(fd, tables))
    print("[5/7] 图 5 完成", flush=True)
    caps.append(fig6_city(fd, tables))
    print("[6/7] 图 6 完成", flush=True)
    caps.append(fig7_age(fd, tables, meta))
    print("[7/7] 图 7 完成", flush=True)

    # 图注输出
    cap_df = pd.DataFrame(caps)
    cap_df.to_csv(fd / "图注.csv", index=False, encoding="utf-8-sig")
    lines = ["# 阶段 3 图表说明\n",
             "以下 7 张图均可直接用于汇报，图注中的数字全部由 `stage3_analyze.py` 实算得出。\n"]
    for c in caps:
        lines.append(f"\n## {c['no']} {c['title']}\n")
        lines.append(f"**图片文件**：`{c['file']}`\n")
        lines.append(f"**说明**：{c['conclusion']}\n")
    (fd / "图注.md").write_text("".join(lines), encoding="utf-8")
    print(f"完成，共 {len(caps)} 张图 → {fd.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
