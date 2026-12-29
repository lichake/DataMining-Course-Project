# -*- coding: utf-8 -*-
"""阶段 4 · 词云与技能热力图

用法（默认读 ./output，写 ./figures）：
    python stage4_wordcloud.py
    python stage4_wordcloud.py --stats ./output --outdir ./figures

图：
    fig8_词云_总体.png        总体 JD 词云（30,460 条）
    fig9_词云_四类.png        2×2 四类岗位词云（同一套版式便于对比）
    词云_Agent.png / 词云_前端 / 词云_后端 / 词云_测试.png   单张（可直接插 PPT）
    fig10_技能类别热力图.png   15 个技能类别在四类的平均覆盖率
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
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image
from wordcloud import WordCloud

BASE = Path(__file__).resolve().parent

C_TEXT = "#2B2B2B"
C_SUB = "#6B6B6B"
C_ACC = "#B5462F"
C_MAIN = "#2E5A88"
C_MID = "#6E9BC5"
C_SOFT = "#B0A695"
C_GREY = "#C9C9C9"

FAM_COLOR = {"Agent": C_ACC, "前端": C_MID, "后端": C_MAIN, "测试": C_SOFT}
FAM_ORDER = ["Agent", "前端", "后端", "测试"]

FONT_CANDIDATES = [
    str(BASE / "fonts"), str(BASE.parent / "stage3_统计分析" / "fonts"),
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf",
    "/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/Supplemental/Songti.ttc",
]


def find_font() -> str:
    """找一个能渲染中文的字体文件。优先 .otf/.ttf，其次系统 ttc。"""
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
    raise FileNotFoundError("没找到中文字体，请把任一中文字体放到 stage4_文本挖掘/fonts/ 下")


def gradient_cmap(hex_base: str) -> LinearSegmentedColormap:
    base = matplotlib.colors.to_rgb(hex_base)
    light = tuple(1 - (1 - c) * 0.22 for c in base)
    dark = tuple(c * 0.58 for c in base)
    return LinearSegmentedColormap.from_list("g", [light, base, dark])


def rounded_mask(w: int, h: int, radius: int = 46) -> np.ndarray:
    """带圆角的矩形蒙版。wordcloud 的约定：像素值 0 = 可填充，255 = 屏蔽。"""
    img = np.zeros((h, w), dtype=np.uint8)
    yy, xx = np.ogrid[0:h, 0:w]
    corners = [(radius, radius), (radius, w - radius - 1),
               (h - radius - 1, radius), (h - radius - 1, w - radius - 1)]
    for cy, cx in corners:
        in_corner = ((yy < radius) | (yy > h - radius - 1)) & ((xx < radius) | (xx > w - radius - 1))
        far = (yy - cy) ** 2 + (xx - cx) ** 2 > radius ** 2
        img[in_corner & far] = 255
    return img


def note(fig, text: str) -> None:
    fig.text(0.012, 0.012, text, fontsize=8.8, color=C_SUB, va="bottom", ha="left", linespacing=1.6)


def main() -> int:
    ap = argparse.ArgumentParser(description="阶段 4 词云与热力图")
    ap.add_argument("--stats", default=str(BASE / "output"), help="stage4_textmine.py 的输出目录")
    ap.add_argument("--outdir", default=str(BASE / "figures"), help="图片输出目录")
    args = ap.parse_args()

    S = Path(args.stats).expanduser().resolve()
    F = Path(args.outdir).expanduser().resolve()
    F.mkdir(parents=True, exist_ok=True)
    font = find_font()
    fm.fontManager.addfont(font)
    plt.rcParams["font.sans-serif"] = [fm.FontProperties(fname=font).get_name(), "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    print(f"[字体] {font} -> {plt.rcParams['font.sans-serif'][0]}")

    import json
    meta = json.loads((S / "meta.json").read_text(encoding="utf-8"))
    freq = pd.read_csv(S / "词频_总体_全量.csv")
    four = pd.read_csv(S / "词频_四类_Top50.csv")
    cats = pd.read_csv(S / "技能类别_四类对比.csv")
    n_docs = meta["n_docs"]
    n_raw = meta.get("n_docs_raw", n_docs)
    fam_n = meta["n_docs_by_family"]

    # ---------------------------------------------------------- 图 8 总体词云
    top = freq.head(115)
    wc = WordCloud(font_path=font, width=2200, height=1250, background_color="white",
                   mask=rounded_mask(2200, 1250, 60),
                   max_words=115, margin=9, prefer_horizontal=0.92,
                   relative_scaling=0.38, min_font_size=14, max_font_size=170,
                   random_state=7, colormap=gradient_cmap(C_MAIN))
    wc.generate_from_frequencies(dict(zip(top["词"], top["出现次数"])))

    fig, ax = plt.subplots(figsize=(11.4, 6.4), dpi=200)
    ax.imshow(wc, interpolation="bilinear")
    ax.axis("off")
    fig.text(0.012, 0.965, f"图 8  招聘文本总体词云（计算机相关岗位 {n_docs:,} 条唯一 JD）",
             fontsize=15, fontweight="bold", color=C_TEXT, ha="left", va="top")
    fig.text(0.012, 0.912,
             f"原始 {n_raw:,} 条记录按 JD 文本去重后 {n_docs:,} 条；字号 = 出现次数，已剔除 {meta['stopwords']} 个停用词",
             fontsize=9.6, color=C_SUB, ha="left", va="top")
    note(fig, "注：已剔除停用词（岗位职责、熟悉、熟练等 900 余个模板词）。词频高只说明该词在样本中出现得多，"
              "不等价于技能重要性；\n　　叠加「文档覆盖率」与四类对照后才有区分意义（见图 9、图 10）。")
    fig.tight_layout(rect=(0, 0.06, 1, 0.90))
    p = F / "fig8_词云_总体.png"
    fig.savefig(p, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"[1/3] {p.name}")

    # ---------------------------------------------------------- 图 9 四类词云
    clouds = {}
    for fam in FAM_ORDER:
        d = four[four["岗位类别"] == fam].head(85)
        wc = WordCloud(font_path=font, width=1200, height=800, background_color="white",
                       mask=rounded_mask(1200, 800, 40),
                       max_words=85, margin=7, prefer_horizontal=0.92,
                       relative_scaling=0.38, min_font_size=11, max_font_size=110,
                       random_state=11, colormap=gradient_cmap(FAM_COLOR[fam]))
        wc.generate_from_frequencies(dict(zip(d["词"], d["出现次数"])))
        clouds[fam] = wc

    # 合成 2×2
    fig, axes = plt.subplots(2, 2, figsize=(12.2, 8.4), dpi=200)
    info = {f: f"n={fam_n[f]:,}" for f in FAM_ORDER}
    for ax, fam in zip(axes.ravel(), FAM_ORDER):
        ax.imshow(clouds[fam], interpolation="bilinear")
        ax.set_title(f"{fam}　{info[fam]}", fontsize=13, color=FAM_COLOR[fam],
                     loc="left", pad=8, fontweight="bold")
        ax.axis("off")
    fig.text(0.012, 0.975, "图 9  四类岗位词云对照", fontsize=15, fontweight="bold",
             color=C_TEXT, ha="left", va="top")
    fig.text(0.012, 0.928,
             "每类各取自身 Top85 词，字号按该类内出现次数缩放；四张图版式一致，可直接横向比较字号大小",
             fontsize=9.6, color=C_SUB, ha="left", va="top")
    note(fig, "注：图中只反映该类内部的高频词差异（如 Agent 侧的 rag、微调、prompt；测试侧的测试用例、自动化测试、性能测试），\n"
              "　　跨类区分度要看 TF-IDF 表——高频但四类都出现的词（如 mysql、java）区分度低。")
    fig.tight_layout(rect=(0, 0.058, 1, 0.905))
    p = F / "fig9_词云_四类.png"
    fig.savefig(p, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"[2/3] {p.name}")

    for fam in FAM_ORDER:
        fig, ax = plt.subplots(figsize=(6.6, 4.6), dpi=200)
        ax.imshow(clouds[fam], interpolation="bilinear")
        ax.set_title(f"{fam} 词云　{info[fam]}", fontsize=14, color=FAM_COLOR[fam],
                     loc="left", pad=10, fontweight="bold")
        ax.axis("off")
        fig.tight_layout()
        fig.savefig(F / f"词云_{fam}.png", bbox_inches="tight", facecolor="white")
        plt.close(fig)

    # ---------------------------------------------------------- 图 10 技能类别热力图
    order = ["Agent", "前端", "后端", "测试"]
    d = cats.copy()
    d["max"] = d[[f"{f}平均覆盖率%" for f in order]].max(axis=1)
    d = d.sort_values("max", ascending=True).reset_index(drop=True)
    M = d[[f"{f}平均覆盖率%" for f in order]].values.astype(float)

    fig, ax = plt.subplots(figsize=(8.2, 7.4), dpi=200)
    cmap = LinearSegmentedColormap.from_list("h", ["#F7F9FB", "#CFE0EF", "#6E9BC5", "#2E5A88"])
    im = ax.imshow(M, cmap=cmap, aspect="auto", vmin=0, vmax=M.max() * 1.0)
    ax.set_xticks(range(len(order)))
    ax.set_xticklabels(order, fontsize=11, color=C_TEXT)
    ax.set_yticks(range(len(d)))
    ax.set_yticklabels(d["技能类别"], fontsize=10.2, color=C_TEXT)
    for i in range(len(d)):
        for j in range(len(order)):
            v = M[i, j]
            ax.text(j, i, f"{v:.1f}", ha="center", va="center", fontsize=8.8,
                    color="white" if v > M.max() * 0.55 else C_TEXT)
    ax.set_title("图 10  技能类别在四类岗位的平均覆盖率（%）", fontsize=13.5,
                 color=C_TEXT, loc="left", pad=12)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xticks(np.arange(-0.5, len(order), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(d), 1), minor=True)
    ax.grid(which="minor", color="white", linewidth=2.2)
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=8, length=0)
    cb.set_label("平均覆盖率 %", fontsize=9, color=C_SUB)
    note(fig, "注：单元格为该类别下全部技能的「文档覆盖率」均值，反映该类岗位对某一类能力的整体强调程度；\n"
              "　　例如测试类在「测试」类别上显著高于其他三类，Agent 类在「大模型」类别上最高。")
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(F / "fig10_技能类别热力图.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("[3/3] fig10_技能类别热力图.png")

    print(f"完成，输出目录 {F}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
