# -*- coding: utf-8 -*-
"""AI 与真实数据集逐类核对 → PPT 页面版图（960×540 版式，图片区 600×234pt，比例 2.571）
输出：ppt_pages/figures/fig19_AI逐类_Agent前端.png、fig20_AI逐类_后端测试.png
配色沿用 make_ppt_figures.py。
BLUE=AI 提及且本类高频(≥8%，说对)；RED=AI 提及但<8%(说得太满)；GRAY=AI 未提但本类真实高频(系统遗漏)
"""
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import Patch

OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(parents=True, exist_ok=True)
for cand in [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]:
    if Path(cand).exists():
        fm.fontManager.addfont(cand)
        plt.rcParams["font.family"] = fm.FontProperties(fname=cand).get_name()
        break
plt.rcParams["axes.unicode_minus"] = False

INK, SUB, MUTED = "#1A2230", "#4A5568", "#5E6B7C"
RED, BLUE, GRAY = "#B5462F", "#2E5A88", "#8895A4"
GRID = "#E3E6EC"
DPI = 200
COLOR = {"ok": BLUE, "over": RED, "miss": GRAY}


def clean(ax, axis="x"):
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=SUB, labelsize=9.5, length=0)
    ax.grid(axis=axis, color=GRID, lw=0.7)
    ax.set_axisbelow(True)
    ax.spines["left"].set_color(GRID)


def panel(ax, title, rows, xmax=100):
    """rows: list of (word, pct, kind)；按 pct 降序绘制"""
    rows = sorted(rows, key=lambda r: r[1], reverse=True)
    y = np.arange(len(rows))
    for i, (w, v, k) in enumerate(rows):
        ax.barh(i, v, height=0.72, color=COLOR[k], zorder=3)
        ax.text(v + 1.3, i, f"{v:.1f}%", va="center", fontsize=8.8, color=INK, zorder=4)
    ax.set_yticks(y)
    ax.set_yticklabels([r[0] for r in rows], fontsize=9.6, color=SUB)
    ax.invert_yaxis()
    ax.set_xlim(0, xmax)
    ax.set_xticks([0, 20, 40, 60, 80])
    ax.set_xticklabels(["0", "20", "40", "60", "80"], fontsize=8.8)
    ax.set_title(title, fontsize=12.5, color=INK, loc="left", pad=8, fontweight="bold")
    clean(ax)
    for s in ["left"]:
        ax.spines[s].set_visible(False)


def legend(fig):
    fig.legend(handles=[
        Patch(color=BLUE, label="AI 提及且本类高频 ≥8%（说对）"),
        Patch(color=RED, label="AI 提及但本类 <8%（说得太满）"),
        Patch(color=GRAY, label="AI 未提但本类真实高频（系统遗漏）"),
    ], loc="upper center", bbox_to_anchor=(0.5, 0.985), ncol=3, frameon=False,
        fontsize=9.6, labelcolor=SUB, handlelength=1.2, columnspacing=1.8)


# ---------------- fig19：Agent + 前端
agent = [
    ("agent", 86.5, "ok"), ("大模型", 86.3, "ok"), ("python", 64.3, "miss"),
    ("rag", 39.4, "ok"), ("推理", 32.7, "miss"), ("prompt", 31.8, "ok"),
    ("上下文", 24.9, "miss"), ("llamaindex", 7.3, "over"), ("dify", 4.3, "over"), ("faiss", 1.0, "over"),
]
frontend = [
    ("javascript", 45.6, "ok"), ("react", 36.5, "ok"), ("html", 34.2, "ok"),
    ("算法", 33.4, "miss"), ("vue", 30.7, "ok"), ("java", 29.1, "miss"),
    ("数据结构", 28.6, "miss"), ("android", 27.0, "miss"), ("ios", 17.1, "miss"),
    ("kotlin", 16.3, "miss"),
]
fig, axes = plt.subplots(1, 2, figsize=(12.86, 5.0), dpi=DPI)
panel(axes[0], "Agent（n=1,074）", agent)
panel(axes[1], "前端（n=1,144）", frontend)
legend(fig)
fig.subplots_adjust(left=0.075, right=0.985, top=0.88, bottom=0.08, wspace=0.36)
p = OUT / "fig19_AI逐类_Agent前端.png"
fig.savefig(p, dpi=DPI, bbox_inches="tight", facecolor="white")
plt.close(fig)
from PIL import Image
im = Image.open(p)
print(p.name, im.size, round(im.size[0] / im.size[1], 3))

# ---------------- fig20：后端 + 测试
backend = [
    ("java", 52.5, "ok"), ("算法", 50.4, "miss"), ("c++", 48.5, "miss"),
    ("python", 43.4, "ok"), ("高并发", 41.6, "ok"), ("数据结构", 38.8, "miss"),
    ("go", 36.5, "ok"), ("linux", 27.0, "miss"), ("操作系统", 23.2, "miss"),
    ("spring", 15.4, "ok"),
]
testing = [
    ("python", 47.8, "miss"), ("测试用例", 37.3, "ok"), ("自动化测试", 33.2, "ok"),
    ("c++", 27.3, "miss"), ("性能测试", 24.7, "ok"),
    ("pytest", 4.3, "over"), ("jenkins", 3.6, "over"), ("jira", 3.2, "over"),
    ("jmeter", 3.1, "over"), ("selenium", 3.0, "over"), ("postman", 2.2, "over"),
    ("appium", 1.3, "over"), ("charles", 1.2, "over"), ("禅道", 1.1, "over"), ("fiddler", 0.8, "over"),
]
fig, axes = plt.subplots(1, 2, figsize=(12.86, 5.0), dpi=DPI)
panel(axes[0], "后端（n=1,952）", backend)
panel(axes[1], "测试（n=1,573）· AI 给的 10 个工具全部 <5%", testing)
legend(fig)
fig.subplots_adjust(left=0.075, right=0.985, top=0.88, bottom=0.08, wspace=0.36)
p = OUT / "fig20_AI逐类_后端测试.png"
fig.savefig(p, dpi=DPI, bbox_inches="tight", facecolor="white")
plt.close(fig)
im = Image.open(p)
print(p.name, im.size, round(im.size[0] / im.size[1], 3))
