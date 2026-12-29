# -*- coding: utf-8 -*-
"""阶段 6 · 发布时间切片下的岗位关键词与技术栈变化分析（可复现分析主脚本）

口径（沿用阶段 2/4/5，不重做清洗与分类）：
  - 样本：四类重点岗位 job_family4 ∈ {Agent, 前端, 后端, 测试}
  - 时间：pub_date ∈ [2025-01-01, 2026-08-18]（数据采集截止 2026-08-18，2026Q3 仅含 8 月）
  - 主分析语料：阶段 4 文本去重后（record_id ∈ jd_tokens），n = 3,287
  - 关键词口径：阶段 5 同一词表（225 基础词 + 17 扩展词 = 242 词 / 18 类），全文别名正则匹配
  - 主时间轴：published_at（季度为主、月度为细）；updated_at 不参与

输出：output/*.csv、figures/*.png、data/base_3287.csv.gz、data/term_hits.csv.gz、output/meta6.json
"""
from __future__ import annotations

import argparse
import html
import json
from collections import Counter
import math
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, fisher_exact, norm

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
OUT = BASE / "output"
DATA = BASE / "data"
FIG = BASE / "figures"
for d in (OUT, DATA, FIG):
    d.mkdir(parents=True, exist_ok=True)

FAM = ["Agent", "前端", "后端", "测试"]
WIN_LO, WIN_HI = "2025-01", "2026-08"
QUARTERS = ["2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3"]
FAM_COLORS = {"Agent": "#B5462F", "前端": "#2E5A88", "后端": "#4E8C6A", "测试": "#8C6D31"}

T0 = time.time()


def log(msg: str) -> None:
    print(f"[{time.time() - T0:6.1f}s] {msg}", flush=True)


def p_join(pat: str) -> Path:
    # 交付包布局里阶段 6 多套了一层（06_阶段6_…/阶段6_…/），同级的阶段 4/5 在上一级，故两级都找
    hits = sorted(ROOT.glob(pat)) or sorted(ROOT.parent.glob(pat))
    if not hits:
        raise FileNotFoundError(pat)
    return hits[0]


# ---------------------------------------------------------------- 匹配口径（与阶段 5 完全一致）
def _pat(alias: str) -> str:
    p = re.escape(alias.lower())
    if alias[0].isalnum():
        p = r"(?<![a-z0-9])" + p
    if alias[-1].isalnum():
        p = p + r"(?![a-z0-9])"
    return p


def build_matcher(aliases: list[str]) -> re.Pattern:
    al = sorted({a.lower() for a in aliases if a}, key=len, reverse=True)
    return re.compile("|".join(_pat(a) for a in al))


# ---------------------------------------------------------------- 统计工具
def wilson(h: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (math.nan, math.nan)
    p = h / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    hw = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (100 * (c - hw), 100 * (c + hw))


def two_prop_test(h1: int, n1: int, h2: int, n2: int) -> tuple[float, str]:
    """两比例卡方（不校正）；期望频数 <5 时改用 Fisher 精确检验。"""
    if n1 == 0 or n2 == 0:
        return (math.nan, "NA")
    tbl = [[h1, n1 - h1], [h2, n2 - h2]]
    try:
        _, p, _, exp = chi2_contingency(tbl, correction=False)
        if exp.min() < 5:
            _, p = fisher_exact(tbl, alternative="two-sided")
            return (float(p), "fisher")
        return (float(p), "chi2")
    except Exception:
        return (float(fisher_exact(tbl)[1]), "fisher")


def bh_fdr(p: np.ndarray) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    ok = ~np.isnan(p)
    q = np.full_like(p, np.nan)
    pv = p[ok]
    n = len(pv)
    if n == 0:
        return q
    order = np.argsort(pv)
    ranked = pv[order] * n / np.arange(1, n + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.clip(ranked, 0, 1)
    q[ok] = out
    return q


def trend_test(h: np.ndarray, n: np.ndarray, x: np.ndarray) -> tuple[float, float, float]:
    """Cochran-Armitage 趋势检验。返回 (斜率 pp/季度, z, p)。"""
    h = np.asarray(h, float)
    n = np.asarray(n, float)
    x = np.asarray(x, float)
    N = n.sum()
    if N == 0:
        return (math.nan, math.nan, math.nan)
    pbar = h.sum() / N
    if pbar <= 0 or pbar >= 1:
        return (math.nan, math.nan, math.nan)
    T = (x * (h - n * pbar)).sum()
    var = pbar * (1 - pbar) * ((n * x * x).sum() - (n * x).sum() ** 2 / N)
    if var <= 0:
        return (math.nan, math.nan, math.nan)
    z = T / math.sqrt(var)
    p = 2 * norm.sf(abs(z))
    # 加权最小二乘斜率（权重 = 季度样本量）
    xb = (n * x).sum() / N
    yb = (n * (h / np.where(n == 0, 1, n))).sum() / N
    num = (n * (x - xb) * (h / np.where(n == 0, 1, n) - yb)).sum()
    den = (n * (x - xb) ** 2).sum()
    slope = 100 * num / den if den > 0 else math.nan
    return (slope, z, float(p))


def save(df: pd.DataFrame, name: str, index: bool = False) -> None:
    df.to_csv(OUT / name, index=index, encoding="utf-8-sig")
    log(f"  saved {name}  {df.shape}")


def clean_text_basic(s: str) -> str:
    """与阶段 4 相同的轻量清洗（去标签/实体/全角转半角/小写），供无 full_jd 对照集使用。"""
    if not isinstance(s, str):
        return ""
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]{0,200}>", " ", s)
    s = html.unescape(s)
    out = []
    for ch in s:
        o = ord(ch)
        if 0xFF01 <= o <= 0xFF5E:
            out.append(chr(o - 0xFEE0))
        elif o == 0x3000:
            out.append(" ")
        else:
            out.append(ch)
    s = "".join(out).lower()
    return re.sub(r"[\s\u3000\xa0]+", " ", s).strip()


# ================================================================ 1) 读入与基表
log("读入阶段 4/5 清洗表 + 阶段 4 jd_tokens + 词典")
parser = argparse.ArgumentParser()
parser.add_argument("--jobs", type=Path)
parser.add_argument("--tokens", type=Path)
parser.add_argument("--no-cache", action="store_true")
args = parser.parse_args()
token_path = args.tokens or p_join("*阶段4_*/stage4_*/output/jd_tokens.csv.gz")
jobs = pd.read_csv(args.jobs or p_join("*阶段5_*/stage5_*/data/clean_jobs.csv.gz"), low_memory=False)
jobs["full_jd"] = jobs["full_jd"].fillna("")
tok_ids = set(pd.read_csv(token_path, usecols=["record_id"])["record_id"])

lex = json.loads((BASE / "lexicon" / "tech_terms.json").read_text(encoding="utf-8"))["terms"]
extra = json.loads((BASE / "lexicon" / "ai_extra_terms.json").read_text(encoding="utf-8"))["terms"]
term_meta: dict[str, dict] = {}
for t in lex:
    term_meta[t["canonical"].lower()] = {"term": t["canonical"], "category": t.get("category", ""),
                                          "source": "阶段4基础词", "aliases": t["aliases"] + [t["canonical"]]}
for t in extra:
    c = t["canonical"].lower()
    if c not in term_meta:
        term_meta[c] = {"term": t["canonical"], "category": t.get("category", ""),
                        "source": "阶段5扩展词", "aliases": t["aliases"] + [t["canonical"]]}
TERMS = list(term_meta)
CATS = sorted({v["category"] for v in term_meta.values()})
log(f"  词表 {len(TERMS)} 词 / {len(CATS)} 类（基础 {len(lex)} + 扩展 {len(extra)}）")

four = jobs[jobs["job_family4"].isin(FAM)].copy()
four = four[four["pub_date"].notna()]
four["ym"] = four["pub_date"].str[:7]
w = four[(four["ym"] >= WIN_LO) & (four["ym"] <= WIN_HI)].copy()
w["text_dedup"] = w["record_id"].isin(tok_ids)
base = w[w["text_dedup"]].copy()                     # 主分析语料 3,287
undedup = w[w["keep"] == 1].copy()                   # 对照：阶段2 去重口径（未做文本去重） 4,846
log(f"窗口内四类 未去重={len(undedup):,}  文本去重={len(base):,}（含重复文本全量 {len(w):,}）")

base["quarter"] = base["pub_date"].str[:4] + "Q" + ((base["pub_date"].str[5:7].astype(int) - 1) // 3 + 1).astype(str)
base["year"] = base["pub_date"].str[:4]
base["q_idx"] = base["quarter"].map({q: i for i, q in enumerate(QUARTERS)})
base["ygroup"] = np.where(base["year"] == "2025", "2025", "2026(1-8)")

# 数据字典
dict_rows = [
    ("record_id", "岗位记录唯一 id", "—", "主键 / 回连"),
    ("full_jd", "JD 全文（清洗后）", "100%", "词命中匹配对象"),
    ("job_family4", "四类重点岗位标签（Agent/前端/后端/测试）", "100%", "族分层因子"),
    ("pub_date", "发布日期（published_at）", f"{base['pub_date'].notna().mean()*100:.1f}%", "主时间索引"),
    ("quarter", "发布季度（2025Q1–2026Q3，2026Q3 仅 8 月）", "100%", "主展示轴 / 趋势检验 x"),
    ("ym", "发布年月（YYYY-MM）", "100%", "月度细序列"),
    ("source_platform", "来源平台（official=官网 / nowcoder=牛客）", "100%", "来源分层稳健性"),
    ("date_valid", "发布日期是否有效（阶段3口径）", "100%（筛选后）", "入组条件 date_valid=1"),
    ("date_source", "发布日期来源（原始字段/标题解析等）", "—", "追溯用"),
    ("text_dedup", "是否在阶段4文本去重集合内（record_id∈jd_tokens）", "—", "主口径=是；未去重作对照"),
]
save(pd.DataFrame(dict_rows, columns=["字段", "含义", "覆盖率/取值", "本阶段用途"]), "01_数据字典.csv")

# 基表落盘（精简列）
keep_cols = ["record_id", "job_family4", "pub_date", "quarter", "ym", "q_idx", "year", "ygroup",
             "source_platform", "date_valid", "date_source", "title", "city_tier", "edu_final", "exp_final", "full_jd"]
base[keep_cols].to_csv(DATA / "base_3287.csv.gz", index=False, compression="gzip")
log(f"  saved data/base_3287.csv.gz  {base.shape[0]} rows")

# ================================================================ 2) 词命中矩阵
log("全文别名匹配：242 词 × 3,287 条")
matchers = {k: build_matcher(v["aliases"]) for k, v in term_meta.items()}


def compute_hits(df: pd.DataFrame, cache: Path) -> pd.DataFrame:
    if not args.no_cache and cache.exists():
        h = pd.read_csv(cache, low_memory=False)
        log(f"  loaded cache {cache.name}  {h.shape}")
        return h
    ts = df["full_jd"].str.lower().tolist()
    cols = {}
    for k in TERMS:
        m = matchers[k]
        cols[k] = np.fromiter((1 if m.search(t) else 0 for t in ts), dtype=np.int8, count=len(ts))
    h = pd.DataFrame(cols, index=df["record_id"].values)
    h.to_csv(cache, index=False, compression="gzip")
    log(f"  saved {cache.name}  {h.shape}")
    return h


H = compute_hits(base, DATA / "hits_terms_3287.csv.gz")       # 3287 × 242（词列）
H.insert(0, "quarter", base["quarter"].values)
H.insert(0, "job_family4", base["job_family4"].values)
H.insert(0, "year", base["ygroup"].values)

# 类别命中（类内任一 → 1）
cat_terms = {c: [k for k in TERMS if term_meta[k]["category"] == c] for c in CATS}
C = pd.DataFrame({c: (H[ks].values.max(axis=1)) for c, ks in cat_terms.items()}, index=base.index)
C["quarter"] = base["quarter"].values
C["job_family4"] = base["job_family4"].values
C["ygroup"] = base["ygroup"].values
C["year"] = base["year"].values
C["ym"] = base["ym"].values
C["source_platform"] = base["source_platform"].values
C["q_idx"] = base["q_idx"].values

# ================================================================ 3) 样本量矩阵
log("样本量矩阵")
fam_q = pd.crosstab(base["quarter"], base["job_family4"]).reindex(index=QUARTERS, columns=FAM, fill_value=0)
fam_q["合计"] = fam_q.sum(axis=1)
fam_q["Agent占比%"] = (fam_q["Agent"] / fam_q["合计"] * 100).round(1)
fam_q.index.name = "季度"
save(fam_q.reset_index(), "02_样本量_季度x岗位族.csv")

src_q = pd.crosstab(base["quarter"], base["source_platform"]).reindex(index=QUARTERS, fill_value=0)
for c in ["official", "nowcoder"]:
    if c not in src_q:
        src_q[c] = 0
src_q = src_q[["official", "nowcoder"]]
src_q.columns = ["官网(official)", "牛客(nowcoder)"]
src_q["合计"] = src_q.sum(axis=1)
src_q["牛客占比%"] = (src_q["牛客(nowcoder)"] / src_q["合计"] * 100).round(1)
src_q.index.name = "季度"
save(src_q.reset_index(), "03_样本量_季度x来源.csv")

# 年度（2025 vs 2026 1-8）族/来源构成
yr = base["ygroup"].values
fam_y = pd.crosstab(base["ygroup"], base["job_family4"]).reindex(index=["2025", "2026(1-8)"], columns=FAM, fill_value=0)
fam_y["合计"] = fam_y.sum(axis=1)
for c in FAM:
    fam_y[c + "_share%"] = (fam_y[c] / fam_y["合计"] * 100).round(1)
src_y = pd.crosstab(base["ygroup"], base["source_platform"]).reindex(index=["2025", "2026(1-8)"], fill_value=0)
for c in ["official", "nowcoder"]:
    if c not in src_y:
        src_y[c] = 0
src_y = src_y[["official", "nowcoder"]]
src_y.columns = ["官网", "牛客"]
src_y["合计"] = src_y.sum(axis=1)
for c in ["官网", "牛客"]:
    src_y[c + "_share%"] = (src_y[c] / src_y["合计"] * 100).round(1)
y_cmp = fam_y.join(src_y, rsuffix="_src")
y_cmp.index.name = "时期"
save(y_cmp.reset_index(), "04_年度对比_岗位族与来源.csv")

# ================================================================ 4) 覆盖率：季度×词 / 类别
log("覆盖率：季度×类别 / 季度×词")

def quarter_table(mat: pd.DataFrame, cols: list[str], name_key: str) -> pd.DataFrame:
    rows = []
    for q in QUARTERS:
        idx = (mat["quarter"] == q).values
        n = int(idx.sum())
        for c in cols:
            h = int(mat.loc[idx, c].sum())
            lo, hi = wilson(h, n)
            rows.append({name_key: c, "quarter": q, "n": n, "hits": h,
                         "cov_pct": round(h / n * 100, 2) if n else math.nan,
                         "wilson_lo": round(lo, 1), "wilson_hi": round(hi, 1)})
    return pd.DataFrame(rows)

cat_q = quarter_table(C, CATS, "category")
cat_q["category"] = pd.Categorical(cat_q["category"], categories=CATS, ordered=True)
cat_q = cat_q.sort_values(["quarter", "category"])
save(cat_q, "05_覆盖率_季度x类别.csv")

# 季度×词（按词聚合到长表）
rows = []
for k in TERMS:
    row = C.copy()
    row["h"] = H[k].values
    g = row.groupby("quarter")["h"].agg(["sum", "count"]).reindex(QUARTERS)
    for q, r in g.iterrows():
        n = int(r["count"]); h = int(r["sum"])
        lo, hi = wilson(h, n)
        rows.append({"term": k, "category": term_meta[k]["category"], "quarter": q,
                     "n": n, "hits": h, "cov_pct": round(h / n * 100, 2),
                     "wilson_lo": round(lo, 1), "wilson_hi": round(hi, 1)})
term_q = pd.DataFrame(rows)
save(term_q, "06_覆盖率_季度x词.csv")

# ================================================================ 5) 2025 vs 2026(1-8) 主对比
log("2025 vs 2026(1-8) 类别 + 词 主对比")

def year_compare(mat: pd.DataFrame, cols: list[str], meta: dict, name_key: str) -> pd.DataFrame:
    out = []
    for c in cols:
        h25 = int(mat.loc[(mat["year"] == "2025").values, c].sum())
        n25 = int((mat["year"] == "2025").sum())
        h26 = int(mat.loc[(mat["year"] == "2026").values, c].sum())
        n26 = int((mat["year"] == "2026").sum())
        p, method = two_prop_test(h25, n25, h26, n26)
        lo25, hi25 = wilson(h25, n25)
        lo26, hi26 = wilson(h26, n26)
        c25 = h25 / n25 * 100
        c26 = h26 / n26 * 100
        d = {"term" if name_key == "term" else "category": c,
             "category": meta.get(c, "") if name_key == "term" else c,
             "n_2025": n25, "hits_2025": h25, "cov_2025_pct": round(c25, 1),
             "ci25_lo": round(lo25, 1), "ci25_hi": round(hi25, 1),
             "n_2026": n26, "hits_2026": h26, "cov_2026_pct": round(c26, 1),
             "ci26_lo": round(lo26, 1), "ci26_hi": round(hi26, 1),
             "diff_pp": round(c26 - c25, 1), "p": p, "method": method}
        out.append(d)
    df = pd.DataFrame(out)
    df["p_fdr"] = bh_fdr(df["p"].values)
    df["sig_fdr05"] = np.where(df["p_fdr"] < 0.05, "是", "")
    df = df.sort_values("diff_pp", ascending=False).reset_index(drop=True)
    return df

cat_cmp = year_compare(C, CATS, {}, "category")
save(cat_cmp, "07_年度对比_类别.csv")
# 词级表单独构建（注意：5 个词名与类别名重叠，不可把词列 assign 进类别表）
T2 = H[TERMS].copy()
T2["year"] = base["year"].values
T2["job_family4"] = base["job_family4"].values
term_cmp = year_compare(T2, TERMS, {k: term_meta[k]["category"] for k in TERMS}, "term")
save(term_cmp, "08_年度对比_词.csv")

# ================================================================ 6) 趋势检验（季度）
log("趋势检验：Cochran-Armitage（季度 0..6）")
x = np.arange(len(QUARTERS), dtype=float)

tr_rows = []
for c in CATS:
    g = C.groupby("quarter")[c].agg(["sum", "count"]).reindex(QUARTERS)
    slope, z, p = trend_test(g["sum"].values, g["count"].values, x)
    tr_rows.append({"category": c, "slope_pp_per_q": round(slope, 2) if not math.isnan(slope) else math.nan,
                    "z": round(z, 2), "p": p})
tr_cat = pd.DataFrame(tr_rows)
tr_cat["p_fdr"] = bh_fdr(tr_cat["p"].values)
tr_cat["sig_fdr05"] = np.where(tr_cat["p_fdr"] < 0.05, "是", "")
tr_cat = tr_cat.sort_values("slope_pp_per_q", ascending=False)
save(tr_cat, "09_趋势_类别.csv")

tr_rows = []
for k in TERMS:
    g = pd.DataFrame({"q": base["quarter"].values, "h": H[k].values}).groupby("q")["h"].agg(["sum", "count"]).reindex(QUARTERS)
    slope, z, p = trend_test(g["sum"].values, g["count"].values, x)
    tr_rows.append({"term": k, "category": term_meta[k]["category"],
                    "slope_pp_per_q": round(slope, 2) if not math.isnan(slope) else math.nan,
                    "z": round(z, 2), "p": p})
tr_term = pd.DataFrame(tr_rows)
tr_term["p_fdr"] = bh_fdr(tr_term["p"].values)
tr_term["sig_fdr05"] = np.where(tr_term["p_fdr"] < 0.05, "是", "")
tr_term = tr_term.sort_values("slope_pp_per_q", ascending=False)
save(tr_term, "10_趋势_词.csv")

# ================================================================ 7) shift-share 结构分解
log("shift-share 分解：构成效应 vs 族内效应")
fam_share = pd.crosstab(base["ygroup"], base["job_family4"], normalize="index").reindex(index=["2025", "2026(1-8)"], columns=FAM)
n_by = pd.crosstab(base["ygroup"], base["job_family4"]).reindex(index=["2025", "2026(1-8)"], columns=FAM)


def shift_share(mat: pd.DataFrame, cols: list[str], meta: dict, name_key: str) -> pd.DataFrame:
    rows = []
    for c in cols:
        p25 = {}; p26 = {}
        for f in FAM:
            i25 = (mat["year"] == "2025") & (mat["job_family4"] == f)
            i26 = (mat["year"] == "2026") & (mat["job_family4"] == f)
            p25[f] = mat.loc[i25, c].mean() if i25.sum() else 0.0
            p26[f] = mat.loc[i26, c].mean() if i26.sum() else 0.0
        w25 = fam_share.loc["2025"].values
        w26 = fam_share.loc["2026(1-8)"].values
        v25 = np.array([p25[f] for f in FAM]); v26 = np.array([p26[f] for f in FAM])
        P25 = float((w25 * v25).sum() * 100); P26 = float((w26 * v26).sum() * 100)
        comp = float(((w26 - w25) * v25).sum() * 100)
        within = float((w26 * (v26 - v25)).sum() * 100)
        delta = P26 - P25
        small = int(min(n_by.loc["2025"].min(), 0))  # 任一族 2025 样本 <30 则标小样本
        rows.append({name_key: c, "category": meta.get(c, "") if name_key == "term" else c,
                     "cov_2025_pct": round(P25, 1), "cov_2026_pct": round(P26, 1),
                     "delta_pp": round(delta, 1), "composition_pp": round(comp, 1),
                     "within_family_pp": round(within, 1),
                     "composition_share": round(comp / delta, 3) if abs(delta) >= 0.5 else math.nan,
                     "n_2025": int(n_by.loc["2025"].sum()), "n_2026": int(n_by.loc["2026(1-8)"].sum()),
                     "note": "2025 年 Agent 族 n=63，族内率估计不稳"})
    df = pd.DataFrame(rows)
    return df.sort_values("delta_pp", ascending=False).reset_index(drop=True)

ss_cat = shift_share(C, CATS, {}, "category")
save(ss_cat, "11_shift_share_类别.csv")
ss_term = shift_share(T2, TERMS, {k: term_meta[k]["category"] for k in TERMS}, "term")
save(ss_term, "12_shift_share_词.csv")

# 族内分层明细（词级，供附录/核对）
rows = []
for k in TERMS:
    for f in FAM:
        i25 = (base["year"].values == "2025") & (base["job_family4"].values == f)
        i26 = (base["year"].values == "2026") & (base["job_family4"].values == f)
        h25 = int(H[k].values[i25].sum()); h26 = int(H[k].values[i26].sum())
        rows.append({"term": k, "category": term_meta[k]["category"], "job_family4": f,
                     "n_2025": int(i25.sum()), "hits_2025": h25,
                     "cov_2025_pct": round(h25 / i25.sum() * 100, 1) if i25.sum() else math.nan,
                     "n_2026": int(i26.sum()), "hits_2026": h26,
                     "cov_2026_pct": round(h26 / i26.sum() * 100, 1) if i26.sum() else math.nan})
fam_term = pd.DataFrame(rows)
fam_term["diff_pp"] = (fam_term["cov_2026_pct"] - fam_term["cov_2025_pct"]).round(1)
save(fam_term, "13_族内分层_词级.csv")

# ================================================================ 8) 新词发现（token 口径）
log("新词发现：阶段 4 分词 token，2025 vs 2026")
toks = pd.read_csv(token_path, keep_default_na=False)
ids = set(base["record_id"])
toks = toks[toks["record_id"].isin(ids)].copy()
y_map = dict(zip(base["record_id"], base["year"]))          # '2025' / '2026'
toks["yg"] = toks["record_id"].map(y_map)
cnt = {"2025": Counter(), "2026": Counter()}
ndoc = {"2025": 0, "2026": 0}
for yg, s in zip(toks["yg"], toks["tokens"]):
    ws = set(w for w in s.split() if len(w) >= 2 and not re.fullmatch(r"[\d.%/+-]+", w))
    cnt[yg].update(ws) if yg in cnt else None
    ndoc[yg] += 1
alias_set = set()
for v in term_meta.values():
    alias_set.add(v["term"].lower()); alias_set.update(a.lower() for a in v["aliases"])
stop = set()
sp = BASE / "lexicon" / "stopwords_jd.txt"
if sp.exists():
    stop = {l.strip() for l in sp.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")}
NOISE = {"byteintern", "corporate", "在校生", "为期", "全体", "期间", "获得", "一门", "致力于", "隶属于", "立足于"}
rows = []
for w in sorted(set(cnt["2025"]) | set(cnt["2026"])):
    if w in stop or w in NOISE:
        continue
    d25 = cnt["2025"].get(w, 0); d26 = cnt["2026"].get(w, 0)
    r25 = d25 / ndoc["2025"] * 100; r26 = d26 / ndoc["2026"] * 100
    is_en = bool(re.fullmatch(r"[a-z][a-z0-9 \-/\+.#]*", w))
    rows.append({"token": w, "docs_2025": d25, "rate_2025_pct": round(r25, 2),
                 "docs_2026": d26, "rate_2026_pct": round(r26, 2),
                 "diff_pp": round(r26 - r25, 2),
                 "in_lexicon": "是" if w.lower() in alias_set else "",
                 "script": "en" if is_en else "cn",
                 "n_docs_2025": ndoc["2025"], "n_docs_2026": ndoc["2026"]})
newtok = pd.DataFrame(rows)
newtok = newtok[(newtok["docs_2025"] + newtok["docs_2026"]) >= 30].sort_values("diff_pp", ascending=False).reset_index(drop=True)
save(newtok, "14_新词上升下降_token口径.csv")
emerged = newtok[(newtok["docs_2025"] == 0) & (newtok["docs_2026"] >= 15) &
                 ((newtok["script"] == "en") | (newtok["in_lexicon"] == "是"))].sort_values("docs_2026", ascending=False)
save(emerged, "15_2026新出现token.csv")

# ================================================================ 9) 月度序列（类别）
log("月度序列")
month_rows = []
for ym, g in base.groupby("ym"):
    n = len(g)
    for c in CATS:
        h = int(C.loc[g.index, c].sum())
        month_rows.append({"month": ym, "n": n, "category": c, "hits": h, "cov_pct": round(h / n * 100, 2)})
month_cat = pd.DataFrame(month_rows).sort_values(["month", "category"])
save(month_cat, "16_月度序列_类别.csv")

# ================================================================ 10) 稳健性
log("稳健性对照：未去重 / 来源分层 / 剔除 2026-07")
# (b) 未去重 4,846 条：用同一词表重新匹配（走缓存）
H_u = compute_hits(undedup, DATA / "hits_terms_undedup.csv.gz")
C_u = pd.DataFrame({c: H_u[[k for k in TERMS if term_meta[k]["category"] == c]].values.max(axis=1) for c in CATS},
                   index=H_u.index)
undedup["year"] = undedup["pub_date"].str[:4]
C_u["year"] = undedup["year"].values
C_u["source_platform"] = undedup["source_platform"].values
C_u["ym"] = undedup["pub_date"].str[:7].values

# (c/d) 来源分层（主口径内）
# (e) 剔除 2026-07
rob_rows = []


def add_rob(label: str, mat: pd.DataFrame, year_col: str = "year"):
    m = mat[mat[year_col].isin(["2025", "2026"])]
    n25 = int((m[year_col] == "2025").sum()); n26 = int((m[year_col] == "2026").sum())
    for c in CATS:
        h25 = int(m.loc[m[year_col] == "2025", c].sum()); h26 = int(m.loc[m[year_col] == "2026", c].sum())
        p, _ = two_prop_test(h25, n25, h26, n26)
        rob_rows.append({"analysis": label, "category": c, "n_2025": n25, "n_2026": n26,
                         "cov_2025_pct": round(h25 / n25 * 100, 1), "cov_2026_pct": round(h26 / n26 * 100, 1),
                         "diff_pp": round((h26 / n26 - h25 / n25) * 100, 1), "p": p})

add_rob("主口径(去重 3,287)", C)
add_rob("未去重(阶段2口径 4,846)", C_u)
add_rob("仅官网(official)", C[C["source_platform"] == "official"])
add_rob("仅牛客(nowcoder)", C[C["source_platform"] == "nowcoder"])
C_no7 = C[C["ym"] != "2026-07"]
add_rob("剔除2026-07", C_no7)
rob = pd.DataFrame(rob_rows)
save(rob, "17_稳健性_类别.csv")

# 未去重年度参数记录（供对账）
undo_stats = {"未去重条数": int(len(undedup)), "去重条数": int(len(base)), "窗口": [WIN_LO, WIN_HI],
              "四类全窗口未去重": int(len(w))}

# ================================================================ 11) 汇总 meta
meta = {
    "阶段": "阶段6 时间切片分析（published_at 主索引）",
    "时间窗": {"起点": "2025-01", "终点": "2026-08-18", "说明": "2026Q3 仅含 8 月 1-18 日，季度样本 961 条中 8 月占全部"},
    "样本": {"主分析语料(文本去重)": int(len(base)), "未去重对照": int(len(undedup)),
             "2025": int((base["year"] == "2025").sum()), "2026(1-8)": int((base["year"] == "2026").sum()),
             "四类×全窗口(含重复文本)": int(len(w))},
    "词表": {"总词数": len(TERMS), "基础词(阶段4)": len(lex), "扩展词(阶段5)": len(extra), "类别数": len(CATS)},
    "匹配口径": "全文别名正则匹配（大小写不敏感，字母数字边界），与阶段5一致",
    "统计": {"两比例": "卡方(无校正)，期望<5用 Fisher 精确", "多重比较": "BH-FDR", "趋势": "Cochran-Armitage(季度0..6)",
             "分解": "shift-share：构成效应=Σ(w26-w25)p25；族内效应=Σw26(p26-p25)"},
    "已知局限": [
        "单次快照 + 存量右截断：年度条数不代表市场需求增长，只读样本内份额/结构变化",
        "2025 年季度格子薄（126/218/244/213），月度更薄（Agent 2025 部分月份 0-3 条）",
        "Agent 族 2025 年 n=63，族内率不稳，分解需谨慎",
        "词典为固定词表，新词/新技术的出现看 token 口径补充（14/15 表）",
    ],
    "耗时秒": round(time.time() - T0, 1),
}
(OUT / "meta6.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
log("meta6.json written. 分析完成，开始画图")

# ================================================================ 12) 图表
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm

for cand in [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]:
    if Path(cand).exists():
        fm.fontManager.addfont(cand)
        plt.rcParams["font.family"] = fm.FontProperties(fname=cand).get_name()
        break
plt.rcParams["axes.unicode_minus"] = False
TEXT, SUB = "#1A1A1A", "#595959"


def _clean(ax):
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=SUB, labelsize=9)
    ax.grid(axis="y", color="#DDDDDD", linewidth=0.7, alpha=0.7)
    ax.set_axisbelow(True)


# fig1 样本量与构成
fig, ax = plt.subplots(figsize=(9.5, 4.8), dpi=150)
bottom = np.zeros(len(QUARTERS))
for f in FAM:
    v = fam_q[f].values.astype(float)
    ax.bar(QUARTERS, v, bottom=bottom, color=FAM_COLORS[f], label=f, width=0.62)
    bottom += v
for i, t in enumerate(fam_q["合计"].values):
    ax.text(i, t + 12, f"n={int(t)}", ha="center", fontsize=8.8, color=TEXT)
ax.set_ylim(0, bottom.max() * 1.18)
ax.set_ylabel("岗位数（条）", fontsize=9.5, color=SUB)
ax.set_title("四类重点岗位季度样本量（按发布时间，文本去重 n=3,287）", fontsize=12, color=TEXT, loc="left", pad=10)
ax.legend(frameon=False, ncol=4, fontsize=9, loc="upper left")
_clean(ax)
ax.text(0.0, -0.17, "注：2026Q3 仅含 8 月 1–18 日；2025 年各季度样本 126–244 条，季度仅作展示轴，主对比为 2025 全年 vs 2026 年 1–8 月。",
        transform=ax.transAxes, fontsize=8.0, color=SUB)
fig.tight_layout()
fig.savefig(FIG / "fig1_样本量与构成.png", bbox_inches="tight")
plt.close(fig)

# fig2 类别覆盖率 2025 vs 2026 哑铃
d2 = cat_cmp.sort_values("cov_2026_pct")
fig, ax = plt.subplots(figsize=(9.5, 6.2), dpi=150)
y = np.arange(len(d2))
for i, (_, r) in enumerate(d2.iterrows()):
    ax.plot([r["cov_2025_pct"], r["cov_2026_pct"]], [i, i], color="#C9C9C9", lw=1.6, zorder=1)
ax.scatter(d2["cov_2025_pct"], y, s=42, color="#9AA7B4", label="2025 全年 (n=801)", zorder=3)
ax.scatter(d2["cov_2026_pct"], y, s=46, color="#B5462F", label="2026 年 1–8 月 (n=2,486)", zorder=3)
for i, (_, r) in enumerate(d2.iterrows()):
    star = "*" if r["sig_fdr05"] == "是" else ""
    ax.text(max(r["cov_2025_pct"], r["cov_2026_pct"]) + 1.2, i, f"{r['diff_pp']:+.1f}pp{star}", va="center", fontsize=8.2, color=TEXT)
ax.set_yticks(y)
ax.set_yticklabels(d2["category"], fontsize=9)
ax.set_xlabel("类别覆盖率（% 的 JD 至少命中类内 1 词）", fontsize=9.5, color=SUB)
ax.set_title(f"{len(CATS)} 个技术类别的 JD 覆盖率：2025 vs 2026（1–8 月）", fontsize=12, color=TEXT, loc="left", pad=10)
ax.set_xlim(0, min(105, d2["cov_2026_pct"].max() + 14))
ax.grid(axis="x", color="#E3E3E3", lw=0.7)
ax.set_axisbelow(True)
for s in ["top", "right"]:
    ax.spines[s].set_visible(False)
ax.legend(frameon=False, fontsize=8.6, loc="lower right")
ax.text(0.0, -0.12, "注：* 表示 BH-FDR<0.05；数值为 2026 较 2025 的变化（百分点）。类别命中=类内任一词命中，单类多词会高估覆盖。",
        transform=ax.transAxes, fontsize=8.0, color=SUB)
fig.tight_layout()
fig.savefig(FIG / "fig2_类别覆盖率_2025vs2026.png", bbox_inches="tight")
plt.close(fig)

# fig3 词级变化 top20（显著优先）
sig = term_cmp[term_cmp["sig_fdr05"] == "是"]
pool = sig if len(sig) >= 6 else term_cmp
up = pool[pool["diff_pp"] > 0].sort_values("diff_pp", ascending=False).head(14)
down = pool[pool["diff_pp"] < 0].sort_values("diff_pp").head(10)
d3 = pd.concat([down, up]).drop_duplicates(subset=["term"]).sort_values("diff_pp")
fig, ax = plt.subplots(figsize=(9.5, 6.4), dpi=150)
cols = ["#B5462F" if v > 0 else "#2E5A88" for v in d3["diff_pp"]]
ax.barh(np.arange(len(d3)), d3["diff_pp"], color=cols, height=0.62)
for i, v in enumerate(d3["diff_pp"]):
    ax.text(v + (0.25 if v >= 0 else -0.25), i, f"{v:+.1f}", va="center", ha="left" if v >= 0 else "right", fontsize=8.0, color=TEXT)
ax.set_yticks(np.arange(len(d3)))
ax.set_yticklabels(d3["term"], fontsize=8.6)
ax.axvline(0, color="#999999", lw=0.8)
ax.set_xlabel("覆盖率变化（百分点，2026 1–8 月 − 2025 全年）", fontsize=9.5, color=SUB)
ax.set_title(f"覆盖率上升/下降最大的技术关键词（{'FDR<0.05' if len(sig)>=6 else '未校正 p'}；上升 {len(up)} 个 / 下降 {len(down)} 个）", fontsize=12, color=TEXT, loc="left", pad=10)
ax.grid(axis="x", color="#E3E3E3", lw=0.7); ax.set_axisbelow(True)
for s in ["top", "right"]:
    ax.spines[s].set_visible(False)
fig.tight_layout()
fig.savefig(FIG / "fig3_词级变化_top20.png", bbox_inches="tight")
plt.close(fig)

# fig4 类别×季度热力图
hm = cat_q.pivot_table(index="category", columns="quarter", values="cov_pct")
hm = hm.reindex(index=cat_cmp.sort_values("cov_2026_pct", ascending=False)["category"], columns=QUARTERS)
fig, ax = plt.subplots(figsize=(9.6, 6.6), dpi=150)
im = ax.imshow(hm.values, aspect="auto", cmap="YlOrRd", vmin=0, vmax=min(95, np.nanmax(hm.values)))
ax.set_xticks(range(len(QUARTERS))); ax.set_xticklabels(QUARTERS, fontsize=8.8)
ax.set_yticks(range(len(hm.index))); ax.set_yticklabels(hm.index, fontsize=8.8)
for i in range(hm.shape[0]):
    for j in range(hm.shape[1]):
        v = hm.values[i, j]
        ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=7.4, color="white" if v > 55 else "#333333")
ax.set_title("各类别 JD 覆盖率的季度走势（%，按 2026 覆盖率降序）", fontsize=12, color=TEXT, loc="left", pad=10)
cb = fig.colorbar(im, ax=ax, fraction=0.022, pad=0.02); cb.ax.tick_params(labelsize=8)
ax.text(0.0, -0.10, "注：数值为该季度内至少命中类内 1 词的 JD 占比；2025 年格子样本 126–244 条，单格波动大，仅示方向不作推断。",
        transform=ax.transAxes, fontsize=8.0, color=SUB)
fig.tight_layout()
fig.savefig(FIG / "fig4_类别_季度热力图.png", bbox_inches="tight")
plt.close(fig)

# fig5 shift-share 分解（类别）
d5 = ss_cat.sort_values("delta_pp")
fig, ax = plt.subplots(figsize=(9.5, 6.0), dpi=150)
yy = np.arange(len(d5))
ax.barh(yy - 0.18, d5["composition_pp"], height=0.34, color="#2E5A88", label="岗位构成变化（Agent 占比 7.9%→31.1%）")
ax.barh(yy + 0.18, d5["within_family_pp"], height=0.34, color="#B5462F", label="同岗位族内要求变化")
ax.axvline(0, color="#999999", lw=0.8)
ax.set_yticks(yy); ax.set_yticklabels(d5["category"], fontsize=8.8)
ax.set_xlabel("对覆盖率总变化的贡献（百分点）", fontsize=9.5, color=SUB)
ax.set_title("覆盖率变化的结构分解：是「岗位构成变了」还是「同族要求变了」", fontsize=12, color=TEXT, loc="left", pad=10)
ax.grid(axis="x", color="#E3E3E3", lw=0.7); ax.set_axisbelow(True)
for s in ["top", "right"]:
    ax.spines[s].set_visible(False)
ax.legend(frameon=False, fontsize=8.6, loc="lower right")
ax.text(0.0, -0.12, "注：总变化 = 构成效应 + 族内效应（精确恒等）；2025 年 Agent 族 n=63，族内率估计存在不确定性。",
        transform=ax.transAxes, fontsize=8.0, color=SUB)
fig.tight_layout()
fig.savefig(FIG / "fig5_shift_share_分解.png", bbox_inches="tight")
plt.close(fig)

# fig6 月度趋势（5 个代表类别）
pick = ["大模型", "AI框架", "云原生", "测试", "后端框架"]
pick = [c for c in pick if c in CATS]
months = sorted(month_cat["month"].unique())
palette = ["#B5462F", "#2E5A88", "#4E8C6A", "#8C6D31", "#7A5EA8"]
ns = month_cat.groupby("month")["n"].first().reindex(months)
fig, (ax, axn) = plt.subplots(2, 1, figsize=(9.6, 5.4), dpi=150, sharex=True,
                             gridspec_kw={"height_ratios": [3.4, 1.0], "hspace": 0.08})
for i, c in enumerate(pick):
    sv = month_cat[month_cat["category"] == c].set_index("month")["cov_pct"].reindex(months)
    ax.plot(range(len(months)), sv.values, marker="o", ms=2.8, lw=1.5, color=palette[i % len(palette)], label=c)
ax.set_ylabel("覆盖率（%）", fontsize=9.5, color=SUB)
ax.set_title("代表类别的月度覆盖率（按发布时间，文本去重 n=3,287）", fontsize=12, color=TEXT, loc="left", pad=10)
ax.legend(frameon=False, ncol=5, fontsize=8.4, loc="upper left")
ax.grid(axis="y", color="#DDDDDD", lw=0.7); ax.set_axisbelow(True)
for s_ in ["top", "right"]:
    ax.spines[s_].set_visible(False)
ax.tick_params(colors=SUB, labelsize=9)
axn.bar(range(len(months)), ns.values, color="#B9C2CC", width=0.62)
axn.set_ylabel("当月 n", fontsize=8.6, color=SUB)
axn.set_xticks(range(len(months)))
axn.set_xticklabels([m.replace("-", "/") for m in months], rotation=90, fontsize=7.2, color=SUB)
axn.set_ylim(0, ns.max() * 1.25)
for s_ in ["top", "right"]:
    axn.spines[s_].set_visible(False)
axn.tick_params(colors=SUB, labelsize=7.6)
axn.text(0.0, -0.82, "注：下方面板为当月样本量；2026-07 样本 796 条为单月峰值，2026-08 截至 18 日；2025 年多月样本 <60 条，月度曲线仅示方向。",
         transform=axn.transAxes, fontsize=8.0, color=SUB)
fig.savefig(FIG / "fig6_月度趋势_代表类别.png", bbox_inches="tight")
plt.close(fig)

log("图表完成")
print(json.dumps({"done": True, "seconds": round(time.time() - T0, 1)}, ensure_ascii=False))
