# -*- coding: utf-8 -*-
"""阶段 6 → 汇报 PPT 的页面版图（字号/比例按 960×540 版式重绘）
输出：ppt_pages/figures/fig13..fig18.png
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import FancyBboxPatch

BASE = Path(__file__).resolve().parent.parent          # 阶段6_时间切片分析/
OUT = BASE / "ptt" if False else BASE / "ppt_pages" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
O6 = BASE / "output"
OR = BASE / "tech_routes" / "output"

for cand in [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]:
    if Path(cand).exists():
        fm.fontManager.addfont(cand)
        plt.rcParams["font.family"] = fm.FontProperties(fname=cand).get_name()
        break
plt.rcParams["axes.unicode_minus"] = False

INK, SUB = "#1A2230", "#4A5568"
MUTED = "#5E6B7C"
RED, BLUE, GRAY = "#B5462F", "#2E5A88", "#9AA7B4"
GRID = "#E3E6EC"
DPI = 200

sizes = {}

def save(fig, name):
    p = OUT / name
    fig.savefig(p, dpi=DPI, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    from PIL import Image
    w, h = Image.open(p).size
    sizes[name] = (w, h, round(w / h, 3))
    print(name, w, h, round(w / h, 3))


def clean(ax, axis="x"):
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=SUB, labelsize=12)
    ax.grid(axis=axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


# ---------------------------------------------------------------- fig13 类别覆盖率
cat = pd.read_csv(O6 / "07_年度对比_类别.csv")
d = cat.sort_values("cov_2026_pct")
fig, ax = plt.subplots(figsize=(10.4, 5.9), dpi=DPI)
y = np.arange(len(d))
for i, (_, r) in enumerate(d.iterrows()):
    ax.plot([r["cov_2025_pct"], r["cov_2026_pct"]], [i, i], color="#C9CFD9", lw=2.2, zorder=1)
ax.scatter(d["cov_2025_pct"], y, s=85, color=GRAY, label="2025 全年（n=801）", zorder=3)
ax.scatter(d["cov_2026_pct"], y, s=92, color=RED, label="2026 年 1—8 月（n=2,486）", zorder=3)
for i, (_, r) in enumerate(d.iterrows()):
    star = "*" if r["sig_fdr05"] == "是" else ""
    ax.text(max(r["cov_2025_pct"], r["cov_2026_pct"]) + 1.6, i, f"{r['diff_pp']:+.1f}{star}",
            va="center", fontsize=11.2, color=INK)
ax.set_yticks(y)
ax.set_yticklabels(d["category"], fontsize=12.2)
ax.set_xlim(0, 100)
ax.set_xticks([0, 20, 40, 60, 80])
ax.set_xlabel("类别覆盖率（% 的 JD 至少命中类内 1 词）", fontsize=12, color=SUB)
ax.set_title("19 个技术类别的 JD 覆盖率：2025 vs 2026（1—8 月）", fontsize=15.5, color=INK, loc="left", pad=12)
clean(ax, "x")
ax.legend(frameon=False, fontsize=11.2, loc="lower right", handletextpad=0.4)
fig.tight_layout()
save(fig, "fig13_类别覆盖率.png")

# ---------------------------------------------------------------- fig14 shift-share
ss = pd.read_csv(O6 / "11_shift_share_类别.csv").sort_values("delta_pp")
fig, ax = plt.subplots(figsize=(10.4, 5.9), dpi=DPI)
yy = np.arange(len(ss))
ax.barh(yy - 0.18, ss["composition_pp"], height=0.34, color=BLUE, label="岗位构成变化（Agent 占比 7.9%→31.1%）")
ax.barh(yy + 0.18, ss["within_family_pp"], height=0.34, color=RED, label="同岗位族内要求变化")
for i, (_, r) in enumerate(ss.iterrows()):
    ax.text(25.0, i, f"{r['delta_pp']:+.1f}", va="center", ha="right", fontsize=10.2, color=INK)
ax.axvline(0, color="#9AA3AF", lw=0.9)
ax.set_yticks(yy)
ax.set_yticklabels(ss["category"], fontsize=12.2)
ax.set_xlabel("对覆盖率总变化的贡献（百分点）", fontsize=12, color=SUB)
ax.set_title("覆盖率变化的结构分解：岗位构成变了，还是同族要求变了", fontsize=15.5, color=INK, loc="left", pad=30)
ax.set_xlim(-9.5, 25.8)
clean(ax, "x")
ax.legend(frameon=False, fontsize=9.6, loc="upper right", bbox_to_anchor=(1.005, 1.075))
fig.tight_layout()
save(fig, "fig14_shift_share.png")

# ---------------------------------------------------------------- fig15 词级变化
t = pd.read_csv(O6 / "08_年度对比_词.csv")
sig = t[t["sig_fdr05"] == "是"]
up = sig[sig["diff_pp"] > 0].sort_values("diff_pp", ascending=False).head(14)
down = sig[sig["diff_pp"] < 0].sort_values("diff_pp").head(5)
d3 = pd.concat([up, down]).sort_values("diff_pp").reset_index(drop=True)   # y=0 在底部 → 正值在上
fig, ax = plt.subplots(figsize=(10.4, 5.9), dpi=DPI)
cols = [RED if v > 0 else BLUE for v in d3["diff_pp"]]
ax.barh(np.arange(len(d3)), d3["diff_pp"], color=cols, height=0.66)
for i, v in enumerate(d3["diff_pp"]):
    ax.text(v + (0.35 if v >= 0 else -0.35), i, f"{v:+.1f}", va="center",
            ha="left" if v >= 0 else "right", fontsize=10.5, color=INK)
ax.set_yticks(np.arange(len(d3)))
ax.set_yticklabels(d3["term"], fontsize=11.8)
ax.axvline(0, color="#9AA3AF", lw=0.9)
ax.set_xlim(-7.5, 34)
ax.set_xlabel("覆盖率变化（百分点，2026 年 1—8 月 − 2025 全年）", fontsize=12, color=SUB)
ax.set_title(f"覆盖率变化最大的技术词（FDR<0.05 共 {int((t['sig_fdr05'] == '是').sum())} 词；图示升 14 / 降 5）",
             fontsize=15.5, color=INK, loc="left", pad=12)
clean(ax, "x")
fig.tight_layout()
save(fig, "fig15_词级变化.png")

# ---------------------------------------------------------------- fig16 季度热力图
hm_all = pd.read_csv(O6 / "05_覆盖率_季度x类别.csv")
QUARTERS = ["2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3"]
PICK = ["大模型", "AI框架", "系统基础", "编程语言", "测试", "微调", "推理", "云原生", "后端框架", "前端基础"]
hm = hm_all.pivot_table(index="category", columns="quarter", values="cov_pct").reindex(index=PICK, columns=QUARTERS)
fig, ax = plt.subplots(figsize=(10.4, 5.9), dpi=DPI)
im = ax.imshow(hm.values, aspect="auto", cmap="YlOrRd", vmin=0, vmax=85)
ax.set_xticks(range(len(QUARTERS)))
ax.set_xticklabels(QUARTERS, fontsize=12)
ax.set_yticks(range(len(hm.index)))
ax.set_yticklabels(hm.index, fontsize=12.2)
for i in range(hm.shape[0]):
    for j in range(hm.shape[1]):
        v = hm.values[i, j]
        ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=12,
                color="white" if v > 52 else "#333333")
ax.set_title("10 个代表类别的季度覆盖率（%，按发布时间）", fontsize=15.5, color=INK, loc="left", pad=12)
cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
cb.ax.tick_params(labelsize=10.5)
cb.outline.set_visible(False)
for s in ax.spines.values():
    s.set_visible(False)
ax.tick_params(length=0, colors=SUB)
fig.tight_layout()
save(fig, "fig16_季度热力图.png")

# ---------------------------------------------------------------- fig18 词典外新词
nw = pd.read_csv(OR / "05_新词_token.csv")
WORDS = ["harness", "codex", "claude", "cursor", "coding", "memory"]
FAMS = ["Agent", "前端", "后端", "测试"]
FCOL = {"Agent": "#B5462F", "前端": "#2E5A88", "后端": "#4E8C6A", "测试": "#8C6D31"}
fig, ax = plt.subplots(figsize=(10.4, 5.9), dpi=DPI)
x = np.arange(len(WORDS))
w = 0.2
for k, fam in enumerate(FAMS):
    vals = []
    for wd in WORDS:
        s = nw[(nw["岗位族"] == fam) & (nw["token"] == wd)]
        vals.append(float(s["rate_2026%"].iloc[0]) if len(s) else 0.0)
    bars = ax.bar(x + (k - 1.5) * w, vals, width=w * 0.92, color=FCOL[fam], label=fam)
    for b, v in zip(bars, vals):
        if v > 0.3:
            ax.text(b.get_x() + b.get_width() / 2, v + 0.25, f"{v:.1f}", ha="center", fontsize=9.2, color=INK)
ax.set_xticks(x)
ax.set_xticklabels(WORDS, fontsize=13)
ax.set_ylabel("2026 年 JD 出现率（%，token 口径）", fontsize=12, color=SUB)
ax.set_ylim(0, 19.5)
ax.set_yticks([0, 5, 10, 15])
ax.set_title("词典外新词的 2026 年出现率：四类岗位中都是 Agent 岗最高", fontsize=15.5, color=INK, loc="left", pad=12)
clean(ax, "y")
ax.legend(frameon=False, ncol=4, fontsize=11.5, loc="upper right")
fig.tight_layout()
save(fig, "fig18_新词_token.png")

# ---------------------------------------------------------------- fig17 四类岗位技术栈路线（宽版）
ev = pd.read_csv(OR / "03_节点证据.csv")
R = {}
R["Agent"] = {"n": "n=63→341", "color": "#B5462F", "nodes": [
    ("模型 / 微调基础", [("pytorch", 0), ("tensorflow", 0), ("qwen", 0)]),
    ("大模型应用层", [("function calling", 0), ("prompt", 0), ("rag", 0)]),
    ("Agent 工程化", [("评测", 0), ("上下文", 0), ("mcp", 0)]),
    ("工具链（2026 新词）", [("harness", 1), ("claude", 1), ("codex", 1)]),
]}
R["前端"] = {"n": "n=217→164", "color": "#2E5A88", "nodes": [
    ("Web 基础", [("html", 0), ("css", 0), ("react", 0)]),
    ("性能优化 / 跨端", [("性能优化", 0), ("electron", 0), ("flutter", 0)]),
    ("移动端原生", [("kotlin", 0), ("swift", 0), ("android", 0)]),
    ("大模型 / Agent 接入", [("agent", 0), ("大模型", 0)]),
]}
R["后端"] = {"n": "n=314→284", "color": "#2E7D5B", "nodes": [
    ("传统 Java / Spring", [("spring", 0), ("设计模式", 0), ("spring boot", 0)]),
    ("Go / 高并发 / 分布式", [("go", 0), ("高并发", 0), ("python", 0)]),
    ("大模型 / Agent 接入", [("agent", 0), ("大模型", 0), ("推理", 0)]),
]}
R["测试"] = {"n": "n=207→172", "color": "#8C6D31", "nodes": [
    ("功能测试 / 用例", [("测试用例", 0), ("功能测试", 0), ("单元测试", 0)]),
    ("自动化测试（Python）", [("python", 0), ("自动化测试", 0)]),
    ("测试开发 / 工程化", [("ci/cd", 0), ("docker", 0), ("go", 0)]),
    ("大模型评测 / Agent 测试", [("大模型", 0), ("agent", 0), ("评测", 0)]),
]}


def rate(fam, term, token):
    if token:
        s = nw[(nw["岗位族"] == fam) & (nw["token"] == term)]
        if len(s) == 0:
            return 0, 0
        return float(s["rate_2025%"].iloc[0]), float(s["rate_2026%"].iloc[0])
    s = ev[(ev["岗位族"] == fam) & (ev["词"] == term)]
    return float(s["2025全年%"].iloc[0]), float(s["2026年7-8月%"].iloc[0])


def fint(v):
    return int(round(v))


fig = plt.figure(figsize=(15.8, 5.95), dpi=DPI)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis("off")

ax.text(0.012, 0.975, "四类岗位技术栈变化路线（2025 全年 → 2026 年 7—8 月，按发布时间，文本去重 n=3,287）",
        fontsize=14.5, color=INK, fontweight="bold", va="top")
ax.text(0.988, 0.972, "数值 = 该词在族内 JD 中的覆盖率（%），2025 全年 → 2026 年 7—8 月",
        fontsize=10.5, color=SUB, ha="right", va="top")

rows = ["Agent", "前端", "后端", "测试"]
x0, x1 = 0.108, 0.988
gap = 0.010
row_h = 0.168
tops = [0.885, 0.690, 0.495, 0.300]

for fam, yt in zip(rows, tops):
    cfg = R[fam]
    col = cfg["color"]
    yb = yt - row_h
    # 家族标签
    ax.add_patch(FancyBboxPatch((0.012, yb), 0.084, row_h, boxstyle="round,pad=0,rounding_size=0.012",
                                linewidth=0, facecolor=col))
    ax.text(0.054, yt - row_h * 0.40, fam, ha="center", va="center", fontsize=14.5,
            color="white", fontweight="bold")
    ax.text(0.054, yt - row_h * 0.74, cfg["n"], ha="center", va="center", fontsize=9.8, color="white")
    nodes = cfg["nodes"]
    k = len(nodes)
    w = (x1 - x0 - gap * (k - 1)) / k
    for j, (node, terms) in enumerate(nodes):
        bx = x0 + j * (w + gap)
        ax.add_patch(FancyBboxPatch((bx, yb), w, row_h, boxstyle="round,pad=0,rounding_size=0.012",
                                    linewidth=1.4, edgecolor=col, facecolor="#F7F9FC"))
        ax.text(bx + 0.011, yt - 0.034, node, fontsize=12.2, color=INK, fontweight="bold", va="center")
        for q, (term, token) in enumerate(terms):
            a, b = rate(fam, term, token)
            ax.text(bx + 0.011, yt - 0.070 - q * 0.036, f"{term}  {fint(a)}→{fint(b)}%",
                    fontsize=11.2, color="#333333", va="center")
        if j < k - 1:
            ax.text(bx + w + gap / 2, yt - row_h / 2, "→", ha="center", va="center",
                    fontsize=14, color="#8A96A8")

ax.text(0.012, 0.070,
        "注：节点按「2025 基线 → 2026 年 7—8 月覆盖率变化」归纳；工具链一列为 jieba 分词 token 精确匹配（2026 年 774 篇）；"
        "Agent 2025 年仅 63 条，词级 FDR 后无显著词，族内节点为「效应量 + 两来源同向 + 三期单调」的探索性归纳。",
        fontsize=9.8, color=SUB, va="center")
save(fig, "fig17_技术栈路线.png")

(OUT / "_sizes.json").write_text(json.dumps(sizes, ensure_ascii=False, indent=1), encoding="utf-8")
print("done")
