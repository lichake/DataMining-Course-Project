# -*- coding: utf-8 -*-
"""阶段 6 延伸｜四类岗位技术栈变化路线（Tech Stack Routes）

输入（直接复用阶段 6 产物，不重做清洗/匹配）：
  - ../data/base_3287.csv.gz           text-dedup 四类岗位样本 3,287 条（含 quarter / job_family4 / source_platform / title）
  - ../data/hits_terms_3287.csv.gz     242 词全文别名匹配命中矩阵（行序与 base 一致）
  - ../lexicon/tech_terms.json, ai_extra_terms.json
  - 阶段 4 jd_tokens.csv.gz            仅用于「词典外新词」的 token 口径补充

时间切片（3 期，解决 2025 季度 n 过小与 2026Q2 来源波动）：
  S1 = 2025 全年（2025Q1–Q4）
  S2 = 2026 上半年（2026Q1–Q2）
  S3 = 2026 年 7–8 月（2026Q3，数据截至 2026-08-17/18）

输出：
  output/01_样本量_族x阶段.csv
  output/02_词轨迹_族x阶段.csv
  output/03_节点证据.csv
  output/04_类别_族内检验.csv
  output/05_新词_token.csv
  output/06_前端子组_Webvs移动.csv
  output/07_路线汇总.csv
  output/meta_routes.json
  figures/fig1_四类岗位技术栈路线图.png
  figures/fig2_节点词三期轨迹.png
  figures/fig3_词典外新词_各族2026.png
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, fisher_exact

BASE = Path(__file__).resolve().parent
S6 = BASE.parent
OUT = BASE / "output"
FIG = BASE / "figures"
for d in (OUT, FIG):
    d.mkdir(parents=True, exist_ok=True)

FAM = ["Agent", "前端", "后端", "测试"]
STAGES = ["2025全年", "2026上半年", "2026年7-8月"]
T0 = time.time()


def log(m: str) -> None:
    print(f"[{time.time() - T0:5.1f}s] {m}", flush=True)


# ---------------------------------------------------------------- 统计工具
def two_prop(h1: int, n1: int, h2: int, n2: int) -> tuple[float, str]:
    """两比例检验：期望频数 >=5 用卡方（无校正），否则 Fisher 精确；全 0 返回 p=1。"""
    if n1 == 0 or n2 == 0:
        return (1.0, "NA")
    if h1 == 0 and h2 == 0:
        return (1.0, "NA")
    tab = [[int(h1), int(n1 - h1)], [int(h2), int(n2 - h2)]]
    try:
        _, p, _, exp = chi2_contingency(tab, correction=False)
        if (exp < 5).any() or (np.array(tab) == 0).any():
            raise ValueError
        return (float(p), "chi2")
    except Exception:
        return (float(fisher_exact(tab)[1]), "fisher")


def bh_fdr(p: np.ndarray) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    n = len(p)
    order = np.argsort(p)
    q = np.empty(n)
    prev = 1.0
    for i in range(n - 1, -1, -1):
        prev = min(prev, p[order[i]] * n / (i + 1))
        q[order[i]] = prev
    return q


# ---------------------------------------------------------------- 读入
log("读取阶段 6 基表与命中矩阵")
b = pd.read_csv(S6 / "data/base_3287.csv.gz", low_memory=False)
h = pd.read_csv(S6 / "data/hits_terms_3287.csv.gz", low_memory=False)
assert len(b) == len(h), (len(b), len(h))
assert b["record_id"].is_unique
df = pd.concat(
    [b[["record_id", "job_family4", "pub_date", "quarter", "year", "source_platform", "title"]].reset_index(drop=True),
     h.reset_index(drop=True)], axis=1)
TERMS = list(h.columns)
log(f"  rows={len(df)} terms={len(TERMS)}")

# 对齐自检：python 的别名匹配会包含 python3 等边界差异，合理匹配率应 > 0.98
chk = (b["full_jd"].str.lower().str.contains("python", regex=False).astype(int).values == h["python"].values).mean()
log(f"  行对齐自检 (contains 'python' vs 命中列) = {chk:.4f}")
assert chk > 0.98

lex = json.load(open(S6 / "lexicon/tech_terms.json", encoding="utf8"))["terms"]
extra = json.load(open(S6 / "lexicon/ai_extra_terms.json", encoding="utf8"))["terms"]
CAT_META = {t["canonical"].lower(): t["category"] for t in lex + extra}
CATS = sorted(set(CAT_META.values()))

# 时间阶段
df["stage"] = np.where(
    df["quarter"].str.startswith("2025"), STAGES[0],
    np.where(df["quarter"].isin(["2026Q1", "2026Q2"]), STAGES[1], STAGES[2]))

# ---------------------------------------------------------------- 路线定义（节点为人工按数据结果命名，词为词典内候选）
ROUTES = {
    "Agent": {
        "route": "PyTorch/TensorFlow 微调 → Prompt/RAG/Function Calling 应用 → MCP/上下文/评测 工程化 → Harness/Claude Code/Codex 工具链",
        "short": "模型微调 → 大模型应用 → Agent 工程化 → 工具链",
        "nodes": [
            ("模型/微调基础（退潮项）", ["pytorch", "tensorflow", "lora", "qwen", "deepseek", "python"]),
            ("大模型应用层（稳固+小升）", ["prompt", "rag", "function calling", "多模态", "推理"]),
            ("Agent 工程化（上升最快）", ["mcp", "上下文", "评测", "go", "java", "c++", "分布式"]),
            ("工具链/新词（2026 新出现）", []),
        ],
        "token_terms": ["harness", "claude", "codex", "cursor", "coding", "memory", "infra"],
        "token_note": "harness 0→10.3%、Claude 3.2→11.1%、Codex 0→5.2%、Cursor 3.2→6.1%、coding 4.8→16.1%、memory 3.2→13.3%、infra 0→8.0%（token 口径，2026 年 774 篇）",
    },
    "前端": {
        "route": "HTML/CSS/JS + Vue/React → 性能优化/跨端（Flutter/Electron）→ Android/iOS（Kotlin/Swift）→ 大模型/Agent 接入",
        "short": "Web 基础 → 性能优化/跨端 → 移动端原生 → 大模型/Agent",
        "nodes": [
            ("Web 基础（页面基础退、React 升）", ["html", "css", "http", "设计模式", "javascript", "react", "vue", "typescript", "node.js"]),
            ("性能优化/跨端", ["性能优化", "flutter", "electron"]),
            ("移动端原生（Kotlin/Swift）", ["kotlin", "swift", "android", "ios", "objective-c", "c++"]),
            ("大模型/Agent 接入", ["大模型", "agent"]),
        ],
        "token_terms": ["claude", "codex", "cursor", "coding", "copilot", "trae"],
        "token_note": "Claude 0→7.1%、Codex 0→4.5%、Cursor 0.5→5.9%、coding 1.4→9.5%、Copilot 0.5→3.2%、Trae 0.5→3.7%（token 口径，2026 年 493 篇）",
    },
    "后端": {
        "route": "Java/Spring（Spring MVC、设计模式）→ Go + 高并发/分布式 → 大模型/Agent（RAG、推理、评测）",
        "short": "传统 Java/Spring → Go/高并发 → 大模型/Agent 接入",
        "nodes": [
            ("传统 Java/Spring（写法退、Java 仍稳）", ["java", "spring", "spring mvc", "spring boot", "设计模式", "mysql", "redis", "linux"]),
            ("Go / 高并发 / 分布式", ["go", "高并发", "python", "分布式", "docker", "kubernetes"]),
            ("大模型/Agent 接入", ["agent", "大模型", "rag", "推理", "评测", "微调"]),
        ],
        "token_terms": ["claude", "codex", "cursor", "coding", "mcp"],
        "token_note": "coding 0.6→6.3%、Claude 0.6→3.1%、Cursor 0.3→2.4%、MCP 1.0→2.6%、Codex 0→1.5%（token 口径，2026 年 805 篇）",
    },
    "测试": {
        "route": "功能测试/用例 → 自动化测试（Python）→ 测试开发/工程化（CI/CD、性能、Go、Docker）→ 大模型评测/Agent 测试（评测、RAG）",
        "short": "功能/用例 → 自动化 → 测试开发/工程化 → 大模型评测/Agent",
        "nodes": [
            ("功能测试/用例（基线）", ["功能测试", "测试用例", "单元测试", "接口测试"]),
            ("自动化测试（Python）", ["自动化测试", "python"]),
            ("测试开发/工程化", ["测试开发", "ci/cd", "性能测试", "go", "java", "docker"]),
            ("大模型评测/Agent 测试", ["大模型", "agent", "评测", "rag", "模型训练"]),
        ],
        "token_terms": ["rag", "ci/cd", "docker", "ros"],
        "token_note": "RAG 0.5→5.3%、CI/CD 4.3→12.3%、Docker 2.4→5.8%、ROS 2.4→7.2%（token 口径，2026 年 414 篇）",
    },
}
for fam, cfg in ROUTES.items():
    for node, ts in cfg["nodes"]:
        for t in ts:
            assert t in TERMS, f"{fam} 节点词缺失: {t}"

# ---------------------------------------------------------------- 01 样本量
log("样本量 / 词轨迹")
rows = []
gs = df.groupby(["job_family4", "stage"]).size()
for fam in FAM:
    for st in STAGES:
        rows.append({"岗位族": fam, "阶段": st, "n": int(gs.get((fam, st), 0))})
samp = pd.DataFrame(rows)
piv_n = samp.pivot(index="岗位族", columns="阶段", values="n").reindex(FAM)[STAGES]
piv_n["2026_1-8月"] = piv_n[STAGES[1]] + piv_n[STAGES[2]]
piv_n["合计"] = piv_n[STAGES].sum(axis=1)
samp.to_csv(OUT / "01_样本量_族x阶段.csv", index=False, encoding="utf-8-sig")

# ---------------------------------------------------------------- 02 词轨迹全表（族×词×阶段）
tr = []
for fam in FAM:
    s = df[df["job_family4"] == fam]
    for st in STAGES:
        s2 = s[s["stage"] == st]
        n = len(s2)
        hits = s2[TERMS].sum().astype(int)
        for t in TERMS:
            tr.append({"岗位族": fam, "阶段": st, "n": n, "词": t, "类别": CAT_META.get(t, ""),
                       "命中": int(hits[t]), "覆盖率%": round(hits[t] / n * 100, 2) if n else np.nan})
traj = pd.DataFrame(tr)
traj.to_csv(OUT / "02_词轨迹_族x阶段.csv", index=False, encoding="utf-8-sig")

# ---------------------------------------------------------------- 03 节点证据 + 全词检验
log("族内检验 + 节点证据")
# 先对每个族 × 242 词做 2025 vs 2026 检验与 BH-FDR（与阶段6同口径）
year_base = df[df["stage"] == STAGES[0]]
year_late = df[df["stage"] != STAGES[0]]
all_test = []
for fam in FAM:
    a = year_base[year_base["job_family4"] == fam]
    c = year_late[year_late["job_family4"] == fam]
    n1, n2 = len(a), len(c)
    ps = []
    tmp = []
    A1 = a[TERMS].to_numpy()
    A2 = c[TERMS].to_numpy()
    for j, t in enumerate(TERMS):
        x1, x2 = int(A1[:, j].sum()), int(A2[:, j].sum())
        p, meth = two_prop(x1, n1, x2, n2)
        ps.append(p)
        tmp.append({"岗位族": fam, "词": t, "类别": CAT_META.get(t, ""), "n_2025": n1, "hit_2025": x1,
                    "cov_2025%": round(x1 / n1 * 100, 1) if n1 else np.nan,
                    "n_2026": n2, "hit_2026": x2, "cov_2026%": round(x2 / n2 * 100, 1) if n2 else np.nan,
                    "diff_pp": round(x2 / n2 * 100 - x1 / n1 * 100, 1) if n1 and n2 else np.nan,
                    "p": p, "检验": meth})
    q = bh_fdr(np.array(ps))
    for d, qq in zip(tmp, q):
        d["fdr"] = qq
    all_test += tmp
all_test = pd.DataFrame(all_test)
all_test["sig_fdr05"] = np.where(all_test["fdr"] < 0.05, "是", "否")
all_test = all_test.sort_values(["岗位族", "diff_pp"], ascending=[True, False])
all_test.to_csv(OUT / "03_全词_族x年检验.csv", index=False, encoding="utf-8-sig")

# 阶段宽表（供节点证据和 xlsx）
w = traj.pivot_table(index=["岗位族", "词", "类别"], columns="阶段", values="覆盖率%").reset_index()
for st in STAGES:
    if st not in w.columns:
        w[st] = np.nan
w = w.rename(columns={STAGES[0]: "cov_2025", STAGES[1]: "cov_2026H1", STAGES[2]: "cov_2026_7_8"})
w["diff_31_pp"] = (w["cov_2026_7_8"] - w["cov_2025"]).round(1)
w = w.merge(all_test[["岗位族", "词", "p", "fdr", "sig_fdr05"]], on=["岗位族", "词"], how="left")

# 来源分层方向一致性（只对节点候选词算）
src_dir = {}
for fam in FAM:
    s = df[df["job_family4"] == fam]
    for t in TERMS:
        vals = {}
        ok = True
        for src in ["official", "nowcoder"]:
            g = s[s["source_platform"] == src]
            a = g[g["stage"] == STAGES[0]]
            c = g[g["stage"] != STAGES[0]]
            if len(a) < 5 or len(c) < 5:
                ok = False
                break
            vals[f"{src}_2025"] = round(a[t].mean() * 100, 1)
            vals[f"{src}_2026"] = round(c[t].mean() * 100, 1)
            vals[f"{src}_d"] = round((c[t].mean() - a[t].mean()) * 100, 1)
        if ok:
            same = np.sign(vals["official_d"]) == np.sign(vals["nowcoder_d"])
            vals["source_same_dir"] = "是" if same else "否"
        else:
            vals["source_same_dir"] = "NA"
        src_dir[(fam, t)] = vals

evid = []
for fam in FAM:
    for node, ts in ROUTES[fam]["nodes"]:
        for t in ts:
            r = w[(w["岗位族"] == fam) & (w["词"] == t)].iloc[0]
            sv = src_dir.get((fam, t), {})
            vals = [r["cov_2025"], r["cov_2026H1"], r["cov_2026_7_8"]]
            if pd.notna(vals[0]) and pd.notna(vals[2]):
                if vals[0] < vals[1] <= vals[2] or vals[0] <= vals[1] < vals[2]:
                    shape = "单调升"
                elif vals[0] > vals[1] >= vals[2] or vals[0] >= vals[1] > vals[2]:
                    shape = "单调降"
                else:
                    shape = "波动"
            else:
                shape = "NA"
            evid.append({
                "岗位族": fam, "节点": node, "词": t, "类别": r["类别"],
                "2025全年%": r["cov_2025"], "2026上半年%": r["cov_2026H1"], "2026年7-8月%": r["cov_2026_7_8"],
                "Δ(7-8月−2025)pp": r["diff_31_pp"], "轨迹": shape,
                "p(2025vs2026)": round(float(r["p"]), 6) if pd.notna(r["p"]) else np.nan,
                "fdr": round(float(r["fdr"]), 4) if pd.notna(r["fdr"]) else np.nan,
                "fdr<0.05": r["sig_fdr05"],
                "官网_2025%": sv.get("official_2025"), "官网_2026%": sv.get("official_2026"),
                "牛客_2025%": sv.get("nowcoder_2025"), "牛客_2026%": sv.get("nowcoder_2026"),
                "两来源同向": sv.get("source_same_dir", "NA"),
            })
evid = pd.DataFrame(evid)
evid.to_csv(OUT / "03_节点证据.csv", index=False, encoding="utf-8-sig")

# ---------------------------------------------------------------- 04 类别族内检验
log("类别族内检验")
C = pd.DataFrame({c: df[[k for k in TERMS if CAT_META.get(k) == c]].max(axis=1) for c in CATS})
C = pd.concat([df[["job_family4", "stage"]].reset_index(drop=True), C.reset_index(drop=True)], axis=1)
cat_rows = []
for fam in FAM:
    s = C[C["job_family4"] == fam]
    a = s[s["stage"] == STAGES[0]]
    c26 = s[s["stage"] != STAGES[0]]
    n1, n2 = len(a), len(c26)
    ps, tmp = [], []
    M1 = a[CATS].to_numpy()
    M2 = c26[CATS].to_numpy()
    for j, cat in enumerate(CATS):
        x1, x2 = int(M1[:, j].sum()), int(M2[:, j].sum())
        p, meth = two_prop(x1, n1, x2, n2)
        ps.append(p)
        tmp.append({"岗位族": fam, "类别": cat, "n_2025": n1, "cov_2025%": round(x1 / n1 * 100, 1),
                    "n_2026": n2, "cov_2026%": round(x2 / n2 * 100, 1),
                    "diff_pp": round(x2 / n2 * 100 - x1 / n1 * 100, 1), "p": p, "检验": meth})
    for d, q in zip(tmp, bh_fdr(np.array(ps))):
        d["fdr"] = q
    cat_rows += tmp
cat_tab = pd.DataFrame(cat_rows)
cat_tab["sig_fdr05"] = np.where(cat_tab["fdr"] < 0.05, "是", "否")
cat_tab = cat_tab.sort_values(["岗位族", "diff_pp"], ascending=[True, False])
cat_tab.to_csv(OUT / "04_类别_族内检验.csv", index=False, encoding="utf-8-sig")

# ---------------------------------------------------------------- 05 新词 token 口径
log("词典外新词（token 口径）")
parser = argparse.ArgumentParser()
parser.add_argument("--tokens", type=Path)
tok_path = parser.parse_args().tokens or (
    sorted(S6.parent.glob("*阶段4_*/stage4_*/output/jd_tokens.csv.gz"))
    or sorted(S6.parent.parent.glob("*阶段4_*/stage4_*/output/jd_tokens.csv.gz"))
)[0]
toks = pd.read_csv(tok_path)
meta_map = dict(zip(b["record_id"], zip(b["job_family4"], b["year"])))
toks = toks[toks["record_id"].isin(meta_map)].copy()
toks["fam"] = [meta_map[r][0] for r in toks["record_id"]]
toks["yr"] = [meta_map[r][1] for r in toks["record_id"]]
toks["tset"] = toks["tokens"].fillna("").apply(lambda x: set(str(x).split()))
NEW_CANDS = ["harness", "codex", "claude", "cursor", "memory", "infra", "coding", "rlhf", "workflow",
             "幻觉", "openclaw", "copilot", "trae"]
new_rows = []
for fam in FAM:
    s = toks[toks["fam"] == fam]
    n1 = int((s["yr"] == 2025).sum())
    n2 = int((s["yr"] == 2026).sum())
    for w in NEW_CANDS:
        hit = s["tset"].apply(lambda st: w in st)
        d1 = int((hit & (s["yr"] == 2025)).sum())
        d2 = int((hit & (s["yr"] == 2026)).sum())
        if d1 + d2 < 8:
            continue
        new_rows.append({"岗位族": fam, "token": w, "n_2025": n1, "docs_2025": d1,
                         "rate_2025%": round(d1 / n1 * 100, 1) if n1 else np.nan,
                         "n_2026": n2, "docs_2026": d2,
                         "rate_2026%": round(d2 / n2 * 100, 1) if n2 else np.nan,
                         "diff_pp": round(d2 / n2 * 100 - d1 / n1 * 100, 1) if n1 and n2 else np.nan})
newtab = pd.DataFrame(new_rows).sort_values(["岗位族", "diff_pp"], ascending=[True, False])
newtab.to_csv(OUT / "05_新词_token.csv", index=False, encoding="utf-8-sig")

# ---------------------------------------------------------------- 06 前端子组
log("前端子组（Web vs 客户端/移动）")
f = df[df["job_family4"] == "前端"].copy()
cli_mask = f["title"].astype(str).str.contains("Android|iOS|客户端|鸿蒙|Flutter|移动端|kotlin|Swift", case=False)
f["子组"] = np.where(cli_mask, "客户端/移动", "Web/其他")
sub_n = f.groupby(["year", "子组"]).size().unstack(fill_value=0)
sub_n["合计"] = sub_n.sum(axis=1)
sub_n["客户端/移动占比%"] = (sub_n["客户端/移动"] / sub_n["合计"] * 100).round(1)
sub_rows = []
for sub in ["Web/其他", "客户端/移动"]:
    g = f[f["子组"] == sub]
    for t in ["html", "css", "javascript", "typescript", "react", "vue", "性能优化", "android", "ios",
              "kotlin", "swift", "objective-c", "大模型", "agent"]:
        a = g[g["year"] == 2025][t]
        c = g[g["year"] == 2026][t]
        sub_rows.append({"子组": sub, "指标": t, "n_2025": len(a), "2025%": round(a.mean() * 100, 1),
                         "n_2026": len(c), "2026%": round(c.mean() * 100, 1),
                         "diff_pp": round((c.mean() - a.mean()) * 100, 1)})
sub_f = pd.DataFrame(sub_rows)
sub_f.to_csv(OUT / "06_前端子组_Webvs移动.csv", index=False, encoding="utf-8-sig")
sub_n.to_csv(OUT / "06_前端子组_样本量.csv", encoding="utf-8-sig")

# ---------------------------------------------------------------- 07 路线汇总
def top_node_evidence(fam: str, node: str, k: int = 3) -> str:
    e = evid[(evid["岗位族"] == fam) & (evid["节点"] == node)].copy()
    if not len(e):
        return ""
    e["absd"] = e["Δ(7-8月−2025)pp"].abs()
    e = e.sort_values("absd", ascending=False).head(k)
    return "；".join(f"{r['词']} {r['2025全年%']:.0f}→{r['2026年7-8月%']:.0f}%" for _, r in e.iterrows())


route_rows = []
for fam in FAM:
    cfg = ROUTES[fam]
    nn = samp[samp["岗位族"] == fam].set_index("阶段")["n"].to_dict()
    route_rows.append({
        "岗位族": fam, "技术栈变化路线": cfg["route"], "简版": cfg["short"],
        "节点数": len([1 for _, ts in cfg["nodes"] if ts]),
        "2025 n": nn.get(STAGES[0]), "2026H1 n": nn.get(STAGES[1]), "2026年7-8月 n": nn.get(STAGES[2]),
        "新词补充(token)": cfg["token_note"],
        "节点证据": " | ".join(f"{node}: {top_node_evidence(fam, node)}" for node, ts in cfg["nodes"] if ts),
    })
route_tab = pd.DataFrame(route_rows)
route_tab.to_csv(OUT / "07_路线汇总.csv", index=False, encoding="utf-8-sig")

# ---------------------------------------------------------------- meta
meta = {
    "任务": "四类岗位技术栈变化路线（阶段6 延伸）",
    "输入": "阶段6 data/base_3287.csv.gz + data/hits_terms_3287.csv.gz（242词全文别名匹配）+ 阶段4 jd_tokens（新词补充）",
    "时间切片": {"2025全年": "2025Q1–Q4", "2026上半年": "2026Q1–Q2", "2026年7-8月": "2026Q3（数据截至2026-08-17）"},
    "样本量": {fam: {st: int(samp[(samp["岗位族"] == fam) & (samp["阶段"] == st)]["n"].iloc[0]) for st in STAGES} for fam in FAM},
    "规则": "节点=按阶段覆盖率排名与差值人工命名的技术主题；词=阶段6词典内候选；新词=阶段4 token 精确匹配（jieba）",
    "统计": "族内 2025 vs 2026 两比例检验（卡方/期望<5 Fisher）+ BH-FDR；另列官网/牛客分层同向性",
    "重要局限": [
        "2025 样本薄（Agent 63、测试 207、前端 217、后端 314），Agent 族词级 FDR 后无显著词；族内词级结论为探索性，需看效应量+两来源同向+时期单调性",
        "2026Q2 来源以牛客为主（前端 Q2 仅 88 条、后端 188 条），故把 2026H1 合并、并以 7-8 月为最新期，避免单季来源波动",
        "前端族口径含客户端/移动端岗位（标题含客户端/Android/iOS 等 2025 占 35.9%、2026 占 43.0%），Kotlin/Swift 上升既来自占比变化也来自组内要求提高",
        "结论只写「样本内 JD 技术词覆盖率变化」，不写「市场需求增长」；token 新词为切词口径，中文复合词会漏",
    ],
}
(OUT / "meta_routes.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
log("表输出完成，开始画图")

# ================================================================ 图表
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

for cand in [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]:
    if Path(cand).exists():
        fm.fontManager.addfont(cand)
        plt.rcParams["font.family"] = fm.FontProperties(fname=cand).get_name()
        break
plt.rcParams["axes.unicode_minus"] = False
TEXT, SUB = "#1A1A1A", "#595959"
FAM_COLOR = {"Agent": "#B5462F", "前端": "#2E5A88", "后端": "#4E8C6A", "测试": "#8C6D31"}

# ---------------- fig1 路线图（4 行 × 3–4 个节点盒子）
log("fig1 路线图")
fig, ax = plt.subplots(figsize=(14.5, 8.6), dpi=150)
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis("off")
ax.set_title("四类岗位技术栈变化路线（2025 → 2026 年 1–8 月，按发布时间；文本去重 n=3,287）",
             fontsize=15, color=TEXT, loc="left", pad=16)
ax.text(0.0, 0.962, "节点按「2025 基线 → 2026 上升最快/新出现」排序；括号内为词在 2025 全年 → 2026 年 7–8 月的 JD 覆盖率",
        fontsize=9.2, color=SUB, transform=ax.transAxes)

row_y = [0.78, 0.585, 0.39, 0.195]
for i, fam in enumerate(FAM):
    y = row_y[i]
    col = FAM_COLOR[fam]
    ax.add_patch(FancyBboxPatch((0.008, y - 0.045), 0.075, 0.09, boxstyle="round,pad=0.004,rounding_size=0.012",
                                linewidth=0, facecolor=col, alpha=0.92))
    ax.text(0.045, y + 0.012, fam, ha="center", va="center", fontsize=13.5, color="white", fontweight="bold")
    ns = samp[samp["岗位族"] == fam].set_index("阶段")["n"].to_dict()
    ax.text(0.045, y - 0.027, f"n={ns[STAGES[0]]}→{ns[STAGES[2]]}",
            ha="center", va="center", fontsize=7.6, color="white")
    nodes = ROUTES[fam]["nodes"]
    m = len(nodes)
    x0, x1 = 0.098, 0.992
    gap = 0.022
    bw = (x1 - x0 - gap * (m - 1)) / m
    for k, (node, ts) in enumerate(nodes):
        x = x0 + k * (bw + gap)
        ax.add_patch(FancyBboxPatch((x, y - 0.082), bw, 0.164, boxstyle="round,pad=0.004,rounding_size=0.012",
                                    linewidth=0.9, edgecolor=col, facecolor="#F7F9FC" if k < m - 1 else "#EEF4EC",
                                    alpha=0.98))
        ax.text(x + 0.012, y + 0.064, node, fontsize=8.8, color=TEXT, fontweight="bold", va="center")
        if ts:
            e = evid[(evid["岗位族"] == fam) & (evid["节点"] == node)].copy()
            e["absd"] = e["Δ(7-8月−2025)pp"].abs()
            e = e.sort_values("absd", ascending=False).head(3)
            lines = [f"{r['词']} {r['2025全年%']:.0f}→{r['2026年7-8月%']:.0f}%" for _, r in e.iterrows()]
            # 补充：节点内上升/下降最多的两个词，第 3 行放其余节点里变化最大的
            # 如果节点词多，额外显示“另: …”提示
            body = "\n".join(lines)
            ax.text(x + 0.012, y + 0.016, body, fontsize=7.6, color="#333333", va="center", linespacing=1.55)
        else:
            tk = [w for w in ROUTES[fam]["token_terms"] if w in set(newtab["token"])]
            nt = newtab[(newtab["岗位族"] == fam) & (newtab["token"].isin(tk))].sort_values("diff_pp", ascending=False).head(5)

            def _fmt(v):
                return "0" if v < 0.5 else (f"{v:.1f}" if v < 10 else f"{v:.0f}")

            lines = [f"{r['token']} {_fmt(r['rate_2025%'])}→{r['rate_2026%']:.1f}%" for _, r in nt.iterrows()]
            ax.text(x + 0.012, y - 0.018, "\n".join(lines), fontsize=7.2, color="#333333", va="center", linespacing=1.55)
        if k < m - 1:
            ax.add_patch(FancyArrowPatch((x + bw + 0.002, y), (x + bw + gap - 0.002, y),
                                         arrowstyle="-|>", mutation_scale=11, linewidth=1.3, color=col))

ax.text(0.0, 0.045,
        "注：覆盖率=该族 JD 命中该词（含别名）的占比；词级变化为族内 2025 vs 2026 比较（BH-FDR 在 242 词内校正）。"
        "Agent 族 2025 年仅 63 篇，词级 FDR 后无显著词；节点路线为「效应量+两来源同向+时期单调」的探索性归纳。",
        fontsize=7.6, color=SUB, transform=ax.transAxes)
ax.text(0.0, 0.018,
        "数据：阶段 6 base_3287（文本去重四类岗位）；2026 年 7–8 月含 7 月采集尖峰（796 条），两来源方向一致性与未去重对照见 output/。",
        fontsize=7.6, color=SUB, transform=ax.transAxes)
fig.savefig(FIG / "fig1_四类岗位技术栈路线图.png", bbox_inches="tight", facecolor="white")
plt.close(fig)

# ---------------- fig2 节点词三期轨迹（2×2）
log("fig2 二期轨迹")
PICK = {
    "Agent": ["tensorflow", "prompt", "rag", "mcp", "上下文", "评测"],
    "前端": ["html", "react", "性能优化", "kotlin", "大模型", "agent"],
    "后端": ["spring mvc", "java", "go", "高并发", "大模型", "agent"],
    "测试": ["功能测试", "自动化测试", "ci/cd", "性能测试", "大模型", "评测"],
}
fig, axes = plt.subplots(2, 2, figsize=(12.2, 7.4), dpi=150)
axes = axes.ravel()
palette = ["#8C8C8C", "#5B8DB8", "#4E8C6A", "#B5462F", "#8C6D31", "#7A5EA8"]
for ax, fam in zip(axes, FAM):
    s = df[df["job_family4"] == fam]
    for j, t in enumerate(PICK[fam]):
        vals = [s[s["stage"] == st][t].mean() * 100 for st in STAGES]
        ax.plot([0, 1, 2], vals, marker="o", ms=4.2, lw=1.8, color=palette[j % len(palette)],
                label=f"{t} {vals[-1]:.0f}%")
    ax.set_xticks([0, 1, 2])
    ns = [int(s[s["stage"] == st].shape[0]) for st in STAGES]
    ax.set_xticklabels([f"2025全年\nn={ns[0]}", f"2026上半年\nn={ns[1]}", f"2026年7-8月\nn={ns[2]}"], fontsize=8.2)
    ax.set_ylim(0, 100)
    ax.set_xlim(-0.12, 2.08)
    ax.set_title(f"{fam}：节点代表词的三期覆盖率轨迹", fontsize=11.5, color=TEXT, loc="left", pad=8)
    ax.set_ylabel("JD 覆盖率（%）", fontsize=8.8, color=SUB)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
    ax.grid(axis="y", color="#DDDDDD", lw=0.7); ax.set_axisbelow(True)
    ax.tick_params(colors=SUB, labelsize=8)
    ax.legend(frameon=False, fontsize=7.4, ncol=2, loc="upper left", columnspacing=0.9, handlelength=1.4)
fig.suptitle("四类岗位代表词的三期覆盖率轨迹（按发布时间，文本去重 n=3,287）", fontsize=13, color=TEXT, x=0.012, ha="left")
fig.text(0.012, -0.01,
         "注：2026Q2 来源以牛客为主（样本结构与相邻季度不同），故 2026 上半年合并为一期；Agent 族 2025 年 n=63，点估计波动大，仅作方向参考。",
         fontsize=8, color=SUB)
fig.tight_layout(rect=[0, 0.02, 1, 0.96])
fig.savefig(FIG / "fig2_节点词三期轨迹.png", bbox_inches="tight", facecolor="white")
plt.close(fig)

# ---------------- fig3 新词 2026 出现率
log("fig3 新词")
words = ["harness", "codex", "claude", "cursor", "coding", "memory"]
sub = newtab[newtab["token"].isin(words)].copy()
piv = sub.pivot_table(index="token", columns="岗位族", values="rate_2026%", aggfunc="first").reindex(words)
piv = piv.reindex(columns=FAM)
fig, ax = plt.subplots(figsize=(9.8, 4.2), dpi=150)
x = np.arange(len(words))
wbar = 0.19
for i, fam in enumerate(FAM):
    vals = piv[fam].fillna(0).values
    ax.bar(x + (i - 1.5) * wbar, vals, width=wbar, color=FAM_COLOR[fam], label=fam)
    for xi, v in zip(x + (i - 1.5) * wbar, vals):
        if v >= 3:
            ax.text(xi, v + 0.25, f"{v:.1f}", ha="center", fontsize=7, color=TEXT)
ax.set_xticks(x)
ax.set_xticklabels(words, fontsize=9.5)
ax.set_ylabel("2026 年 JD 出现率（%，token 口径）", fontsize=9)
ax.set_title("词典外新词：2026 年各族出现率（token 精确匹配；2025 年基本为 0）", fontsize=12, color=TEXT, loc="left", pad=10)
ax.legend(frameon=False, ncol=4, fontsize=8.5, loc="upper right")
for sp in ["top", "right"]:
    ax.spines[sp].set_visible(False)
ax.grid(axis="y", color="#DDDDDD", lw=0.7); ax.set_axisbelow(True)
ax.tick_params(colors=SUB, labelsize=8.5)
ax.set_ylim(0, max(1, piv.max().max()) * 1.25)
fig.text(0.01, -0.04, "注：token=阶段4 jieba 切词后的精确匹配；中文复合词（如「回归测试」）会被切分，中文新词以词典口径为准。",
         fontsize=7.6, color=SUB)
fig.savefig(FIG / "fig3_词典外新词_各族2026.png", bbox_inches="tight", facecolor="white")
plt.close(fig)

log("脚本完成")
print(piv.fillna(0).round(1).to_string())
