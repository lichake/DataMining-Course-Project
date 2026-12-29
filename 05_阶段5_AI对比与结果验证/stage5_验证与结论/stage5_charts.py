# -*- coding: utf-8 -*-
"""阶段 5 · 图表（AI 对比 / 来源差异 / 分类复核）

用法（默认读 ./output，写 ./figures）：
    python stage5_charts.py
    python stage5_charts.py --stats ./output --outdir ./figures

图：
    fig11_AI技能对比.png      左：AI 提及技能词的分层命中；右：命中率与真实 Top15 召回
    fig12_来源结构对比.png     官网/牛客/猎聘/BOSS 四项关键结构指标差异
    fig13_分类复核结果.png     分层抽样 60 条的合理率（含样本量标注）
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager as fm

BASE = Path(__file__).resolve().parent

C_TEXT = "#2B2B2B"
C_SUB = "#6B6B6B"
C_ACC = "#B5462F"
C_MAIN = "#2E5A88"
C_MID = "#6E9BC5"
C_SOFT = "#B0A695"
C_GREY = "#C9C9C9"
C_GRID = "#E4E1DA"

FAM = ["Agent", "前端", "后端", "测试"]

FONT_CANDIDATES = [
    str(BASE / "fonts"),
    str(BASE.parent / "stage3_统计分析" / "fonts"),
    "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyh.ttf", "C:/Windows/Fonts/simhei.ttf",
    "/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]


def find_font() -> str:
    for cand in FONT_CANDIDATES:
        p = Path(cand)
        if p.is_dir():
            for f in sorted(list(p.glob("*.otf")) + list(p.glob("*.ttf"))):
                if "SC" in f.name or "Hei" in f.name or "Han" in f.name:
                    return str(f)
            files = sorted(list(p.glob("*.otf")) + list(p.glob("*.ttf")))
            if files:
                return str(files[0])
        elif p.exists():
            return str(p)
    raise FileNotFoundError("没找到中文字体，请把任一中文字体（.ttf/.otf）放到 阶段5_验证与结论/fonts/ 下")


def style(ax) -> None:
    ax.set_facecolor("white")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#BFBBB2")
    ax.tick_params(colors=C_SUB, labelsize=9)
    ax.grid(axis="y", color=C_GRID, lw=0.8)
    ax.set_axisbelow(True)


def note(fig, text: str) -> None:
    fig.text(0.012, 0.015, text, fontsize=8.6, color=C_SUB, va="bottom", ha="left", linespacing=1.55)


def fig11(S: Path, F: Path) -> None:
    a = pd.read_csv(S / "01_AI技能对比明细.csv")
    s = pd.read_csv(S / "02_AI对比汇总.csv").set_index("岗位类别").loc[FAM]
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 4.9), gridspec_kw={"width_ratios": [1.25, 1]})
    fig.patch.set_facecolor("white")

    ax = axes[0]
    style(ax)
    tiers = [("一致（本类高频）", "一致 ≥20%", C_MAIN), ("基本一致（中等频次）", "基本一致 8–20%", C_MID),
             ("偏弱（样本中较少见）", "偏弱 2–8%", C_SOFT), ("未见/极少（过度强调或泛化）", "未见 <2%", C_GREY)]
    left = np.zeros(len(FAM))
    y = np.arange(len(FAM))[::-1]
    for key, label, col in tiers:
        vals = np.array([(a[(a["岗位类别"] == f) & (a["判定"] == key)]).shape[0] for f in FAM])
        ax.barh(y, vals, left=left, color=col, edgecolor="white", lw=0.8, height=0.62, label=label)
        for yi, l, v in zip(y, left, vals):
            if v >= 2:
                ax.text(l + v / 2, yi, f"{v}", ha="center", va="center", fontsize=8.6,
                        color="white" if col in (C_MAIN, C_MID) else C_TEXT)
        left += vals
    for yi, f in zip(y, FAM):
        ax.text(left[FAM.index(f)] + 0.25, yi, f"共 {int(left[FAM.index(f)])} 词", va="center",
                fontsize=9, color=C_TEXT)
    ax.set_yticks(y, FAM, fontsize=10.5, color=C_TEXT)
    ax.set_xlabel("AI 回答中抽出的技能词数", fontsize=9.5, color=C_SUB)
    ax.set_title("AI 提到的技能词，在真实 JD 中处于什么频次段", fontsize=12, color=C_TEXT, pad=10, loc="left")
    ax.legend(loc="upper left", bbox_to_anchor=(0.0, -0.175), fontsize=8.6, frameon=False,
              ncol=2, handlelength=1.4, columnspacing=1.2)
    ax.set_xlim(0, left.max() * 1.22)

    ax = axes[1]
    style(ax)
    x = np.arange(len(FAM))
    hit = s["命中率%(≥8%)"].values
    rec = s["真实Top15覆盖率%(召回)"].values
    ax.bar(x - 0.19, hit, width=0.36, color=C_MAIN, label="AI 技能词命中率（覆盖率≥8%）")
    ax.bar(x + 0.19, rec, width=0.36, color=C_SOFT, label="真实 Top15 技能词被 AI 覆盖")
    for xi, v in zip(x - 0.19, hit):
        ax.text(xi, v + 1.6, f"{v:.0f}%", ha="center", fontsize=8.8, color=C_MAIN)
    for xi, v in zip(x + 0.19, rec):
        ax.text(xi, v + 1.6, f"{v:.0f}%", ha="center", fontsize=8.8, color="#8A7F6D")
    ax.set_xticks(x, FAM, fontsize=10.5, color=C_TEXT)
    ax.set_ylim(0, 100)
    ax.set_ylabel("%", fontsize=9.5, color=C_SUB)
    ax.set_title("双向对照：AI 提的准不准 / 全不全", fontsize=12, color=C_TEXT, pad=10, loc="left")
    ax.legend(loc="upper left", bbox_to_anchor=(0.0, -0.175), fontsize=8.6, frameon=False,
              ncol=2, handlelength=1.4, columnspacing=1.2)

    fig.subplots_adjust(left=0.075, right=0.985, top=0.86, bottom=0.29, wspace=0.16)
    note(fig, "口径：技能词由同一份技术词典（225 词 + 17 个扩展词）从 AI 回答中抽出，覆盖率=该类 5,743 篇去重 JD 中命中该词的文档占比（全文别名匹配）。\n"
              "左图「未见<2%」不代表 AI 说错，只表示该词在本批样本里很少出现——这正是「泛化」的来源。四类样本量：Agent 1,074 / 前端 1,144 / 后端 1,952 / 测试 1,573。")
    fig.savefig(F / "fig11_AI技能对比.png", dpi=200, facecolor="white")
    plt.close(fig)


def fig12(S: Path, F: Path) -> None:
    d = pd.read_csv(S / "07_来源结构对比.csv")
    order = ["官网", "牛客", "猎聘", "BOSS"]
    d = d.set_index("来源").loc[[o for o in order if o in d["来源"].values]]
    panels = [("硕士及以上%", "硕士及以上占比（可判定学历）", "%"),
              ("应届占比%", "应届/在校占比（可判定经验）", "%"),
              ("薪资可换算%", "薪资可解析比例", "%"),
              ("日期缺失%", "发布日期缺失率", "%")]
    fig, axes = plt.subplots(2, 2, figsize=(11.6, 7.4))
    fig.patch.set_facecolor("white")
    colors = [C_MAIN, C_MID, C_SOFT, C_ACC]
    for ax, (col, title, unit) in zip(axes.ravel(), panels):
        style(ax)
        v = d[col].values
        ax.bar(d.index, v, color=colors, width=0.58)
        for i, vv in enumerate(v):
            ax.text(i, vv + max(v) * 0.03, f"{vv:.1f}{unit}", ha="center", fontsize=9.4, color=C_TEXT)
        ax.set_title(title, fontsize=11, color=C_TEXT, pad=8, loc="left")
        ax.set_ylim(0, max(v) * 1.22 if max(v) > 0 else 1)
        for lab in ax.get_xticklabels():
            lab.set_color(C_TEXT)
            lab.set_fontsize(10)
    fig.suptitle("四个数据来源的结构差异（计算机类岗位 30,460 条）", fontsize=13.5, color=C_TEXT,
                 x=0.055, ha="left", y=0.975)
    fig.subplots_adjust(left=0.075, right=0.985, top=0.90, bottom=0.155, wspace=0.18, hspace=0.38)
    note(fig, "官网、牛客有发布日期，猎聘与 BOSS 无日期字段；官网薪资多为「面议」故可解析率极低；牛客以校招/实习为主故应届占比高。\n"
              "→ 结论中所有涉及「学历/经验/薪资/时间」的统计都受来源构成影响，应按来源分层看（见 07、08 表），不能直接外推到整个市场。")
    fig.savefig(F / "fig12_来源结构对比.png", dpi=200, facecolor="white")
    plt.close(fig)


def fig13(S: Path, F: Path) -> None:
    d = pd.read_csv(S / "13_复核汇总.csv")
    d = d[d["分类"] != "合计"].copy()
    d["n"] = d["抽样数"]
    d = d.sort_values(["合理率%", "抽样数"], ascending=[True, False])
    fig, ax = plt.subplots(figsize=(9.6, 5.6))
    fig.patch.set_facecolor("white")
    style(ax)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=C_GRID, lw=0.8)
    y = np.arange(len(d))
    cols = [C_MAIN if r >= 80 else (C_MID if r >= 60 else C_SOFT) for r in d["合理率%"]]
    ax.barh(y, d["合理率%"], color=cols, height=0.62)
    for yi, r, n in zip(y, d["合理率%"], d["n"]):
        ax.text(r + 1.5, yi, f"{r:.0f}%（n={n}）", va="center", fontsize=8.8, color=C_TEXT)
    ax.set_yticks(y, d["分类"], fontsize=9.6, color=C_TEXT)
    ax.set_xlim(0, 127)
    ax.set_xlabel("人工复核判定「合理」的比例（%）", fontsize=9.5, color=C_SUB)
    ax.set_title("分类准确性复核：分层抽样 60 条，合理 45 / 存疑 9 / 不合理 6", fontsize=12.5,
                 color=C_TEXT, pad=12, loc="left")
    fig.subplots_adjust(left=0.145, right=0.975, top=0.88, bottom=0.16)
    note(fig, "四类岗位合计合理率 82.5%（33/40）；n<3 的类别（embedded、security、ops、data、nontech、unclassified）比例波动大，仅作提示。\n"
              "错判集中在：AI 相关岗（前端被 AI 词吸走）、硬件/整车测试、施工 HSE 被「安全」召回、CNC 被「技术」召回、BMS 落入非技术。")
    fig.savefig(F / "fig13_分类复核结果.png", dpi=200, facecolor="white")
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(description="阶段 5 图表")
    ap.add_argument("--stats", default=str(BASE / "output"), help="stage5_analyze.py 的输出目录")
    ap.add_argument("--outdir", default=str(BASE / "figures"), help="图片输出目录")
    args = ap.parse_args()
    S = Path(args.stats).expanduser().resolve()
    F = Path(args.outdir).expanduser().resolve()
    F.mkdir(parents=True, exist_ok=True)
    font = find_font()
    fm.fontManager.addfont(font)
    plt.rcParams["font.sans-serif"] = [fm.FontProperties(fname=font).get_name(), "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    print(f"[字体] {font}")

    fig11(S, F)
    fig12(S, F)
    fig13(S, F)
    print("图表已输出：fig11_AI技能对比 / fig12_来源结构对比 / fig13_分类复核结果")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
