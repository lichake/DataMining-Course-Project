# -*- coding: utf-8 -*-
"""阶段 5 · AI 对比与结果验证（分析脚本）

输入：
  data/clean_jobs.csv.gz    阶段 2 清洗结果（74,655 条，含 JD 正文）
  data/jd_tokens.csv.gz     阶段 4 分词缓存（文本去重后 25,273 条，四类 5,743 条）
  lexicon/tech_terms.json   阶段 4 技术词典（225 词）
  lexicon/ai_extra_terms.json  阶段 5 的 AI 对比扩展词表（AI 常提、词典未收的工具名）
  ai_answers/*.txt          四类岗位的 AI 回答原文
  ai_record.json            提问记录（模型、时间、prompt 原文）
  review/复核结论.csv       人工复核结论（分类抽样、高频词核验）

输出：output/ 下 15 张 CSV + meta5.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from jd_text import JdTokenizer  # noqa: E402

FAM = ["Agent", "前端", "后端", "测试"]
SRC_CN = {"official": "官网", "nowcoder": "牛客", "liepin": "猎聘", "boss": "BOSS"}

LOG_T0 = time.time()


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ---------------------------------------------------------------- 文本匹配口径

def _pat(alias: str) -> str:
    """别名转正则：字母数字开头/结尾加边界，避免 go 命中 google、c 命中 css。"""
    p = re.escape(alias.lower())
    if alias[0].isalnum():
        p = r"(?<![a-z0-9])" + p
    if alias[-1].isalnum():
        p = p + r"(?![a-z0-9])"
    return p


def build_matcher(aliases: list[str]) -> re.Pattern:
    al = sorted({a.lower() for a in aliases if a}, key=len, reverse=True)
    return re.compile("|".join(_pat(a) for a in al))


# ---------------------------------------------------------------- 学历 / 经验（与阶段 3/4 同规则）

def norm_edu(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() in ("", "nan", "None"):
        return "未标注"
    s = str(v).strip()
    if "不限" in s:
        return "学历不限"
    if "博士" in s:
        return "博士"
    if "硕士" in s or "研究生" in s:
        return "硕士"
    if "本科" in s:
        return "本科"
    if any(k in s for k in ("大专", "专科", "高职", "高中", "中专", "初中")):
        return "大专及以下"
    return "未标注"


def parse_exp_years(v):
    if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() in ("", "nan", "None"):
        return None
    s = str(v).strip()
    if "应届" in s or "在校" in s or "毕业生" in s:
        return -1
    if "不限" in s or ("无经验" in s and "年以上" not in s):
        return -2
    nums = [int(n) for n in re.findall(r"\d+", s)]
    nums = [n for n in nums if n <= 40]
    if not nums:
        return None
    if "以内" in s:
        return 0
    return min(nums)


def exp_bucket(v) -> str:
    y = parse_exp_years(v)
    if y is None:
        return "未标注"
    if y == -1:
        return "应届/在校"
    if y == -2:
        return "经验不限"
    if y <= 0:
        return "1年以内"
    if y <= 3:
        return "1-3年"
    if y <= 5:
        return "3-5年"
    if y <= 10:
        return "5-10年"
    return "10年以上"


EDU_ORDER = ["大专及以下", "本科", "硕士", "博士", "学历不限"]
EXP_ORDER = ["应届/在校", "1年以内", "1-3年", "3-5年", "5-10年", "10年以上", "经验不限"]


def pct_rows(tab: pd.DataFrame, order: list[str]) -> pd.DataFrame:
    rows = []
    base = tab[[c for c in order if c in tab.columns]].sum(axis=1)
    for f in tab.index:
        row = {"岗位类别": f, "可判定样本数": int(base[f])}
        for c in order:
            if c in tab.columns:
                row[f"{c}%"] = round(tab.loc[f, c] / base[f] * 100, 1) if base[f] else 0.0
        rows.append(row)
    return pd.DataFrame(rows)


def save(df: pd.DataFrame, out: Path, name: str) -> None:
    df.to_csv(out / name, index=False, encoding="utf-8-sig")
    log(f"      → {name}（{len(df)} 行 × {len(df.columns)} 列）")


# ---------------------------------------------------------------- 输入自动定位

def auto_path(explicit: str | None, candidates: list[Path], what: str) -> Path:
    if explicit:
        p = Path(explicit).expanduser().resolve()
        if p.is_dir():
            p = p / candidates[0].name
        if not p.exists():
            raise SystemExit(f"找不到{what}：{p}")
        return p
    here = Path.cwd().resolve()
    for base in (Path(__file__).resolve().parent, Path.cwd()):
        for cand in candidates:
            p = base / cand
            if p.exists():
                return p
    for cand in candidates:
        for p in Path(__file__).resolve().parent.rglob(cand.name):
            return p
    raise SystemExit(f"找不到{what}（{'、'.join(c.name for c in candidates)}）。"
                     f"请用 --input 指定路径，或把文件放到 {Path(__file__).resolve().parent / candidates[0].parent}")


# ---------------------------------------------------------------- 主体

def main() -> None:
    ap = argparse.ArgumentParser(description="阶段 5 · AI 对比与结果验证")
    ap.add_argument("--jobs", default=None, help="clean_jobs.csv.gz 路径（默认自动查找 data/）")
    ap.add_argument("--tokens", default=None, help="jd_tokens.csv.gz 路径（默认自动查找 data/）")
    ap.add_argument("--ai-dir", default=None, help="AI 回答所在目录（默认 ai_answers/）")
    ap.add_argument("--record", default=None, help="提问记录 ai_record.json（默认包内根目录）")
    ap.add_argument("--review-dir", default=None, help="人工复核结论目录（默认 review/）")
    ap.add_argument("--outdir", default=None, help="输出目录（默认 output/）")
    ap.add_argument("--seed", type=int, default=20261214, help="分类抽样随机种子")
    ap.add_argument("--sample-n", type=int, default=60, help="分类复核抽样条数")
    args = ap.parse_args()

    jobs_p = auto_path(args.jobs, [BASE / "data" / "clean_jobs.csv.gz"], "清洗结果 clean_jobs.csv.gz")
    toks_p = auto_path(args.tokens, [BASE / "data" / "jd_tokens.csv.gz"], "分词缓存 jd_tokens.csv.gz")
    ai_dir = Path(args.ai_dir).resolve() if args.ai_dir else BASE / "ai_answers"
    rec_p = Path(args.record).resolve() if args.record else BASE / "ai_record.json"
    review_dir = Path(args.review_dir).resolve() if args.review_dir else BASE / "review"
    out = Path(args.outdir).resolve() if args.outdir else BASE / "output"
    out.mkdir(parents=True, exist_ok=True)

    log(f"[0/6] 读入数据：{jobs_p.name} / {toks_p.name}")
    jobs = pd.read_csv(jobs_p, low_memory=False)
    jobs["full_jd"] = jobs["full_jd"].fillna("")
    toks = pd.read_csv(toks_p, keep_default_na=False)
    ded_ids = set(toks["record_id"])
    ded = jobs[jobs["record_id"].isin(ded_ids)].copy()          # 文本去重后 25,273 条
    four = ded[ded["job_family4"].isin(FAM)].copy()             # 四类 5,743 条
    log(f"      全量 {len(jobs):,} 条；去重语料 {len(ded):,} 条；四类 {len(four):,} 条")

    tok = JdTokenizer()

    # ---- 词典（阶段4 225 词 + 阶段5 扩展词）
    lex = json.loads((BASE / "lexicon" / "tech_terms.json").read_text(encoding="utf-8"))["terms"]
    extra = json.loads((BASE / "lexicon" / "ai_extra_terms.json").read_text(encoding="utf-8"))["terms"]
    term_meta: dict[str, dict] = {}
    for t in lex:
        term_meta[t["canonical"].lower()] = {"名称": t["canonical"], "类别": t.get("category", ""),
                                             "来源": "阶段4技术词典", "aliases": t["aliases"] + [t["canonical"]]}
    for t in extra:
        c = t["canonical"].lower()
        if c not in term_meta:
            term_meta[c] = {"名称": t["canonical"], "类别": t.get("category", ""),
                            "来源": "阶段5扩展词表", "aliases": t["aliases"] + [t["canonical"]]}
    log(f"      词表：阶段4 {len(lex)} 词 + 扩展 {len(extra)} 词，合计 {len(term_meta)} 词")

    # ---- 分词口径的类内文档数（阶段4 口径，用于对照列）
    tok_docs = {f: 0 for f in FAM}
    tok_df: dict[str, Counter] = {f: Counter() for f in FAM}
    tok_all: Counter = Counter()
    tok_docs_all = 0
    for fam, s in zip(toks["job_family4"], toks["tokens"]):
        ws = s.split()
        st = set(ws)
        tok_all.update(st)
        tok_docs_all += 1
        if fam in tok_df:
            tok_df[fam].update(st)
            tok_docs[fam] += 1

    # 全文匹配用正则（先建好：AI 回答抽取的兜底匹配也要用它）
    matchers = {k: build_matcher(v["aliases"]) for k, v in term_meta.items()}

    # ================================================================ 1) AI 回答解析
    log("[1/6] 解析 AI 回答，抽取技能词")
    rec = json.loads(rec_p.read_text(encoding="utf-8"))
    answers: dict[str, str] = {}
    for f in FAM:
        fp = ai_dir / Path(rec["回答文件"][f]).name
        answers[f] = fp.read_text(encoding="utf-8").strip() if fp.exists() else ""

    tech_lower = {k for k, v in term_meta.items() if v["来源"] == "阶段4技术词典"}
    ai_terms: dict[str, list[str]] = {}
    for f in FAM:
        text = answers[f]
        ws = set(tok.tokenize(text))
        hit = {w.lower() for w in ws if w.lower() in term_meta}
        low = text.lower()
        for k in term_meta:                                # 词典没抽到的，用带边界的别名再匹配一次
            if k not in hit and matchers[k].search(low):
                hit.add(k)
        ai_terms[f] = sorted(hit)
        log(f"      {f}: {len(hit)} 个技能词 → {'、'.join(term_meta[k]['名称'] for k in ai_terms[f])}")

    # ================================================================ 2) 全文匹配覆盖率
    log("[2/6] 计算全文匹配覆盖率（四类各 5,743 文档分库，词表 242 词）")
    texts = {}
    for f in FAM:
        texts[f] = four.loc[four["job_family4"] == f, "full_jd"].str.lower().tolist()
    n_docs = {f: len(texts[f]) for f in FAM}

    cov = {f: {} for f in FAM}
    for f in FAM:
        ts = texts[f]
        for k in term_meta:
            m = matchers[k]
            cov[f][k] = sum(1 for s in ts if m.search(s))

    def cov_pct(f: str, k: str) -> float:
        return round(cov[f][k] / n_docs[f] * 100, 1) if n_docs[f] else 0.0

    def other_max(f: str, k: str) -> float:
        return max(cov_pct(g, k) for g in FAM if g != f)

    # ---- 03 / 04 表用的“真实高频技能词”Top 列表（仅阶段4技术词典，避免扩展词干扰）
    real_top = {}
    for f in FAM:
        rows = [(k, cov[f][k]) for k in tech_lower if cov[f][k] > 0]
        rows.sort(key=lambda x: (-x[1], x[0]))
        real_top[f] = [(k, c) for k, c in rows[:15]]

    # ================================================================ 3) AI 技能对比
    log("[3/6] 生成 AI 技能对比表")
    rows_a, rows_s, rows_m = [], [], []
    TIERS = [("一致（本类高频）", 20.0, 1e9), ("基本一致（中等频次）", 8.0, 20.0),
             ("偏弱（样本中较少见）", 2.0, 8.0), ("未见/极少（过度强调或泛化）", 0.0, 2.0)]
    for f in FAM:
        ks = sorted(ai_terms[f], key=lambda k: -cov[f][k])
        n_hit_a = n_hit_b = n_hit_c = n_hit_d = 0
        for i, k in enumerate(ks, 1):
            c = cov_pct(f, k)
            om = other_max(f, k)
            if c >= 20:
                tier, n_hit_a = TIERS[0][0], n_hit_a + 1
            elif c >= 8:
                tier, n_hit_b = TIERS[1][0], n_hit_b + 1
            elif c >= 2:
                tier, n_hit_c = TIERS[2][0], n_hit_c + 1
            else:
                tier, n_hit_d = TIERS[3][0], n_hit_d + 1
            # 阶段4 词表口径（token）对照：多词术语在词表里被拆开，故可能为 0
            tk_cov = round(tok_df[f].get(k, 0) / tok_docs[f] * 100, 1) if tok_docs[f] else 0.0
            note = f"本类覆盖率 {c}%，其他类最高 {om}%"
            if tk_cov == 0 and " " in k:
                note += "；多词术语，阶段4 词表口径未单独统计（被拆为单词）"
            rows_a.append({
                "岗位类别": f, "序号": i, "技能词": term_meta[k]["名称"], "技能类别": term_meta[k]["类别"] or "—",
                "词表来源": term_meta[k]["来源"], "本类文档数": n_docs[f], "本类命中数": int(cov[f][k]),
                "本类覆盖率%": c, "其他类最高覆盖率%": om,
                "属本类特征词": "是" if (c >= 10 and om < 3) else "否",
                "阶段4词表口径覆盖率%": tk_cov if tk_cov else "—",
                "判定": tier, "说明": note,
            })

        top15 = [k for k, _ in real_top[f]]
        missed = [k for k in top15 if k not in ai_terms[f]]
        recall = (len(top15) - len(missed)) / len(top15) * 100 if top15 else 0
        rows_s.append({
            "岗位类别": f, "AI提及技能词数": len(ks),
            "一致(≥20%)": n_hit_a, "基本一致(8–20%)": n_hit_b, "偏弱(2–8%)": n_hit_c, "未见(<2%)": n_hit_d,
            "命中率%(≥8%)": round((n_hit_a + n_hit_b) / len(ks) * 100, 1) if ks else 0.0,
            "真实Top15技能词数": len(top15),
            "AI覆盖真实Top15数": len(top15) - len(missed),
            "真实Top15覆盖率%(召回)": round(recall, 1),
            "遗漏的真实Top5": "、".join(term_meta[k]["名称"] for k in missed[:5]),
        })
        for j, k in enumerate(top15, 1):
            rows_m.append({
                "岗位类别": f, "真实排名": j, "技能词": term_meta[k]["名称"],
                "技能类别": term_meta[k]["类别"] or "—", "本类覆盖率%": cov_pct(f, k),
                "其他类最高覆盖率%": other_max(f, k),
                "阶段4词表口径覆盖率%": round(tok_df[f].get(k, 0) / tok_docs[f] * 100, 1) if tok_docs[f] else 0.0,
                "AI是否提及": "是" if k in ai_terms[f] else "否",
            })

    df_a = pd.DataFrame(rows_a)
    df_s = pd.DataFrame(rows_s)
    df_m = pd.DataFrame(rows_m)
    save(df_a, out, "01_AI技能对比明细.csv")
    save(df_s, out, "02_AI对比汇总.csv")
    save(df_m, out, "03_真实高频技能词_AI是否覆盖.csv")

    # ================================================================ 4) 学历/经验对比
    log("[4/6] 学历 / 经验对比（AI 概括 vs 四类真实分布）")
    four_raw = jobs[(jobs["keep"] == 1) & (jobs["is_cs_job"] == 1) & (jobs["job_family4"].isin(FAM))].copy()
    four_raw["edu2"] = four_raw["edu_final"].map(norm_edu)
    four_raw["exp2"] = four_raw["exp_final"].map(exp_bucket)
    edu_tab = pd.crosstab(four_raw["job_family4"], four_raw["edu2"]).reindex(index=FAM).fillna(0).astype(int)
    exp_tab = pd.crosstab(four_raw["job_family4"], four_raw["exp2"]).reindex(index=FAM).fillna(0).astype(int)
    edu_pct = pct_rows(edu_tab, EDU_ORDER).set_index("岗位类别")
    exp_pct = pct_rows(exp_tab, EXP_ORDER).set_index("岗位类别")

    rows_e = []
    for f in FAM:
        text = answers[f]
        bullet = ""
        for ln in text.splitlines():
            if ln.strip().startswith("3"):
                bullet = re.sub(r"^[3３][）).、:：\s]+", "", ln.strip())
                break
        bullet = re.sub(r"^学历(与)?经验[:：]\s*", "", bullet)
        parts = re.split(r"[；;。]", bullet)
        ai_edu = next((p.strip() for p in parts
                       if any(k in p for k in ("学历", "本科", "硕士", "大专", "博士", "研究生"))), bullet)
        ai_exp = next((p.strip() for p in parts
                       if any(k in p for k in ("经验", "应届", "年以上", "实习"))), "")

        e_row = edu_pct.loc[f]
        e_base = int(e_row["可判定样本数"])
        b, m, d, z = e_row.get("本科%", 0), e_row.get("硕士%", 0), e_row.get("博士%", 0), e_row.get("大专及以下%", 0)
        dist_edu = f"本科 {b}%、硕士 {m}%、博士 {d}%、大专及以下 {z}%（可判定 {e_base} 条）"
        if "大专" in ai_edu and z < 3:
            verdict = f"偏松：AI 提到大专，样本大专及以下仅 {z}%"
        elif "大专" in ai_edu:
            verdict = f"一致：AI 提到大专，样本大专及以下 {z}%"
        elif re.search(r"硕士\s*(较少|少见|不多|比例不高)", ai_edu):
            verdict = f"一致：AI 指出硕士少见，样本硕士仅 {m}%"
        elif ("硕士优先" in ai_edu) or ("硕士及以上" in ai_edu):
            if m + d >= 10:
                verdict = f"一致：AI 要求硕士优先，样本硕士及以上 {round(m + d, 1)}%"
            else:
                verdict = f"略偏严：AI 要求硕士优先，样本硕士及以上仅 {round(m + d, 1)}%"
        elif "硕士" in ai_edu:
            verdict = f"部分一致：AI 提到硕士但未当作门槛，样本硕士 {m}%（本科 {b}%）"
        elif "本科" in ai_edu and b >= 85:
            verdict = f"一致：AI 以本科为主，样本本科占 {b}%"
        else:
            verdict = "部分一致：AI 未给出结构化的学历口径，样本以本科为主"
        rows_e.append({"岗位类别": f, "维度": "学历", "AI概括原文": ai_edu, "真实分布": dist_edu,
                       "样本量(可判定)": e_base, "自动判定": verdict})

        x_row = exp_pct.loc[f]
        x_base = int(x_row["可判定样本数"])
        yq, o13, o35, o510 = (x_row.get("应届/在校%", 0), x_row.get("1-3年%", 0),
                              x_row.get("3-5年%", 0), x_row.get("5-10年%", 0))
        dist_exp = f"应届/在校 {yq}%、1-3年 {o13}%、3-5年 {o35}%、5-10年 {o510}%（可判定 {x_base} 条）"
        if re.search(r"3[—\-~－]\s*5", ai_exp):
            if o35 >= 25:
                verdict = f"一致：AI 称 3-5 年需求多，样本 3-5 年 {o35}%"
            else:
                verdict = f"偏严：AI 称 3-5 年需求较多，样本 3-5 年仅 {o35}%（1-3 年 {o13}% 才是最大段）"
        elif "应届" in ai_exp and re.search(r"(较少|相对较少|不多)", ai_exp):
            verdict = (f"一致：AI 指出应届岗较少，样本应届 {yq}%" if yq < 25
                       else f"不符：AI 称应届岗较少，但样本应届占 {yq}%")
        elif "应届" in ai_exp and yq >= 25:
            verdict = f"一致：AI 提到应届可投，样本应届/在校 {yq}%"
        elif re.search(r"1[—\-~－]\s*3", ai_exp) and o13 >= 30:
            verdict = f"一致：AI 称 1-3 年为主，样本 1-3 年 {o13}% 为最大经验段"
        else:
            verdict = f"部分一致：样本以应届/1-3 年为主（{yq}% / {o13}%），AI 未明确经验段"
        rows_e.append({"岗位类别": f, "维度": "经验", "AI概括原文": ai_exp or bullet, "真实分布": dist_exp,
                       "样本量(可判定)": x_base, "自动判定": verdict})

    df_e = pd.DataFrame(rows_e)
    save(df_e, out, "04_学历经验对比.csv")

    # ================================================================ 5) 岗位差异对比
    log("[5/6] 岗位差异对比 + 高频词验证 + 来源/时间验证 + 分类抽样")
    rows_d = []
    for f in FAM:
        feat = [(k, cov[f][k]) for k in tech_lower
                if cov_pct(f, k) >= 10 and other_max(f, k) < 3]
        feat.sort(key=lambda x: (-cov_pct(f, x[0]), x[0]))
        feats = feat[:8]
        hit_n = sum(1 for k, _ in feats if k in ai_terms[f])
        uniq = [k for k in ai_terms[f] if all(k not in ai_terms[g] for g in FAM if g != f)]
        rows_d.append({
            "岗位类别": f, "AI独有技能词（其他三类未提）": "、".join(term_meta[k]["名称"] for k in uniq) or "—",
            "AI独有词数": len(uniq),
            "真实特征词Top8（本类≥10%且他类<3%）": "、".join(f"{term_meta[k]['名称']}({cov_pct(f, k)}%)" for k, _ in feats),
            "AI命中特征词数": hit_n, "特征词命中率%": round(hit_n / len(feats) * 100, 1) if feats else 0.0,
        })
    df_d = pd.DataFrame(rows_d)
    save(df_d, out, "05_岗位差异对比.csv")

    # ---------------- 高频词验证：四类各 Top8 + 总体 Top8，给 3 条原文片段
    top_words: list[tuple[str, str]] = []
    for f in FAM:
        order = [k for k, _ in sorted(tok_df[f].items(), key=lambda x: (-x[1], x[0]))][:8]
        for w in order:
            top_words.append((f, w))
    overall = [w for w, _ in sorted(tok_all.items(), key=lambda x: (-x[1], x[0]))[:8]]
    for w in overall:
        top_words.append(("总体", w))
    seen, dedup_words = set(), []
    for f, w in top_words:
        if (f, w) in seen:
            continue
        seen.add((f, w))
        dedup_words.append((f, w))

    def snippet(word: str, fam: str, k: int = 3) -> list[str]:
        pool = four if fam in FAM else ded
        sub = toks[toks["record_id"].isin(set(pool["record_id"]))]
        if fam in FAM:
            sub = sub[sub["job_family4"] == fam]
        ids = []
        for rid, s in zip(sub["record_id"], sub["tokens"]):
            if word in s.split():
                ids.append(rid)
            if len(ids) >= 20:
                break
        out_s = []
        text_map = pool.set_index("record_id")["full_jd"]
        for rid in ids:
            t = re.sub(r"\s+", " ", str(text_map.get(rid, "")))
            m = re.search(re.escape(word), t, re.I)
            if not m:
                continue
            a = max(0, m.start() - 40)
            b = min(len(t), m.end() + 40)
            out_s.append("…" + t[a:b] + "…")
            if len(out_s) >= k:
                break
        return out_s

    review_word = {}
    rw_p = review_dir / "高频词复核.csv"
    if rw_p.exists():
        rwd = pd.read_csv(rw_p, keep_default_na=False)
        review_word = {str(r["词"]).lower(): (r["人工核验"], r.get("备注", "")) for _, r in rwd.iterrows()}

    rows_v = []
    for f, w in dedup_words:
        sn = snippet(w, f)
        meta = term_meta.get(w.lower(), {})
        if f in FAM:
            doc_n, hit_n = tok_docs[f], tok_df[f].get(w, 0)
        else:
            doc_n, hit_n = tok_docs_all, tok_all.get(w, 0)
        rj, note = review_word.get(w.lower(), ("待复核", ""))
        rows_v.append({
            "验证范围": f, "词": w, "技能类别": meta.get("类别", "—") or "—",
            "出现次数(词表口径)": int(hit_n), "命中JD数": int(hit_n),
            "覆盖率%": round(hit_n / doc_n * 100, 1) if doc_n else 0.0,
            "原文片段1": sn[0] if len(sn) > 0 else "（未找到）",
            "原文片段2": sn[1] if len(sn) > 2 else "",
            "原文片段3": sn[2] if len(sn) > 3 else "",
            "自动核验(片段确实含该词)": "是" if sn else "否",
            "人工核验": rj, "备注": note,
        })
    df_v = pd.DataFrame(rows_v)
    save(df_v, out, "06_高频词验证.csv")

    # ---------------- 来源结构对比
    cs = jobs[(jobs["keep"] == 1) & (jobs["is_cs_job"] == 1)].copy()
    cs["edu2"] = cs["edu_final"].map(norm_edu)
    cs["exp2"] = cs["exp_final"].map(exp_bucket)
    cs["is_four"] = cs["job_family4"].isin(FAM)
    rows_src = []
    for src, g in cs.groupby("source_platform"):
        four_g = g[g["is_four"]]
        rows_src.append({
            "来源": SRC_CN.get(src, src), "岗位数": len(g), "占比%": round(len(g) / len(cs) * 100, 1),
            "四类合计": len(four_g), "四类占本来源%": round(len(four_g) / len(g) * 100, 1),
            "Agent%": round((four_g["job_family4"] == "Agent").mean() * 100, 1) if len(four_g) else 0.0,
            "前端%": round((four_g["job_family4"] == "前端").mean() * 100, 1) if len(four_g) else 0.0,
            "后端%": round((four_g["job_family4"] == "后端").mean() * 100, 1) if len(four_g) else 0.0,
            "测试%": round((four_g["job_family4"] == "测试").mean() * 100, 1) if len(four_g) else 0.0,
            "本科占本科可判定%": round((g.loc[g["edu2"] == "本科"].shape[0]) /
                                max(1, g[g["edu2"].isin(["大专及以下", "本科", "硕士", "博士", "学历不限"])].shape[0]) * 100, 1),
            "硕士及以上%": round((g["edu2"].isin(["硕士", "博士"]).sum()) /
                             max(1, g[g["edu2"].isin(["大专及以下", "本科", "硕士", "博士", "学历不限"])].shape[0]) * 100, 1),
            "应届占比%": round((g.loc[g["exp2"] == "应届/在校"].shape[0]) /
                            max(1, g[g["exp2"].isin(EXP_ORDER)].shape[0]) * 100, 1),
            "经验可判定%": round((g["exp2"] != "未标注").mean() * 100, 1),
            "学历可判定%": round((g["edu2"] != "未标注").mean() * 100, 1),
            "薪资可换算%": round((g["salary_flag"] == "已解析").mean() * 100, 1),
            "日期缺失%": round(g["pub_year"].isna().mean() * 100, 1),
            "平均JD字数": int(g["jd_len"].mean()),
            "薪资中位数(万元/年)": round(g.loc[g["salary_flag"] == "已解析", "salary_annual_wan"].median(), 1)
            if (g["salary_flag"] == "已解析").any() else None,
        })
    df_src = pd.DataFrame(rows_src).sort_values("岗位数", ascending=False)
    save(df_src, out, "07_来源结构对比.csv")

    # ---------------- 来源 × 类内 Top 词（看来源差异是否影响技能结论）
    tk_src = toks.merge(jobs[["record_id", "source_platform"]], on="record_id", how="left")
    rows_st = []
    for f in FAM:
        base = tk_src[tk_src["job_family4"] == f]
        overall_top = [w for w, _ in sorted(
            Counter(w for s in base["tokens"] for w in set(s.split())).items(),
            key=lambda x: (-x[1], x[0]))[:15]]
        for src, g in base.groupby("source_platform"):
            cnt = Counter(w for s in g["tokens"] for w in set(s.split()))
            top10 = [w for w, _ in sorted(cnt.items(), key=lambda x: (-x[1], x[0]))[:10]]
            ov = len(set(top10) & set(overall_top))
            rows_st.append({
                "岗位类别": f, "来源": SRC_CN.get(src, src), "文档数": len(g),
                "本来源Top10词": "、".join(top10),
                "与总体Top15重合数": ov, "重合率%": round(ov / 10 * 100, 1),
            })
    df_st = pd.DataFrame(rows_st)
    save(df_st, out, "08_来源×类内Top词.csv")

    # ---------------- 时间覆盖
    rows_y = []
    for yr, g in cs[cs["pub_year"].notna()].groupby("pub_year"):
        rec = {"年份": int(yr), "岗位数": len(g)}
        for src, s in SRC_CN.items():
            rec[f"{s}岗位数"] = int((g["source_platform"] == src).sum())
        rows_y.append(rec)
    df_y = pd.DataFrame(rows_y).sort_values("年份")
    save(df_y, out, "09_年度×来源.csv")

    mo = cs[cs["pub_date"].notna()].copy()
    mo["月份"] = mo["pub_date"].astype(str).str.slice(0, 7)
    df_mo = mo.groupby("月份").size().reset_index(name="岗位数")
    save(df_mo, out, "10_月度序列.csv")

    dated = cs["pub_date"].notna()
    last_date = cs.loc[dated, "pub_date"].max()
    first_date = cs.loc[dated, "pub_date"].min()
    y26 = cs[cs["pub_year"] == 2026]
    rows_b = [
        {"项目": "数据采集截止日", "值": str(last_date), "说明": "全部数据中最晚的发布时间"},
        {"项目": "最早发布时间", "值": str(first_date), "说明": "全部数据中最早的发布时间"},
        {"项目": "2026 年可覆盖天数", "值": f"{pd.Timestamp(str(last_date)).day_of_year} / 365",
         "说明": "2026 年数据只覆盖 1 月 1 日至截止日，占全年约 "
               f"{pd.Timestamp(str(last_date)).day_of_year / 365 * 100:.1f}%"},
        {"项目": "有日期岗位占比", "值": f"{dated.mean() * 100:.1f}%", "说明": f"缺日期 {int((~dated).sum()):,} 条（猎聘、BOSS 无日期字段）"},
        {"项目": "2026 年岗位数（有日期）", "值": f"{len(y26):,}", "说明": f"占全部有日期岗位 {len(y26) / dated.sum() * 100:.1f}%"},
        {"项目": "能否据年度条数判断增长", "值": "不能", "说明": "单次快照+存量半衰期约 159 天，年度条数同时受采集时点、平台覆盖与存量衰减影响（见阶段 3 表 10b）"},
    ]
    df_b = pd.DataFrame(rows_b)
    save(df_b, out, "11_时间边界说明.csv")

    # ---------------- 分类抽样复核
    log("      分层抽样 %d 条（种子 %d）" % (args.sample_n, args.seed))
    rng = np.random.RandomState(args.seed)
    base_strat = {"agent": 10, "frontend": 10, "backend": 10, "test": 10, "algorithm": 5, "other_tech": 4,
                  "embedded": 1, "data": 2, "ops": 1, "security": 1, "hardware": 2, "nontech": 2, "unclassified": 2}
    factor = args.sample_n / sum(base_strat.values())
    strat = {k: max(1, int(round(v * factor))) for k, v in base_strat.items()}
    pool = jobs[jobs["keep"] == 1]
    picks = []
    for fam, k in strat.items():
        g = pool[pool["job_family"] == fam]
        k = min(k, len(g))
        idx = rng.choice(g.index.values, size=k, replace=False)
        picks.append(g.loc[idx])
    smp = pd.concat(picks).reset_index(drop=True)
    smp.insert(0, "复核编号", [f"R{i:03d}" for i in range(1, len(smp) + 1)])

    def excerpt(s: str, n: int = 200) -> str:
        s = re.sub(r"\s+", " ", str(s)).strip()
        return s[:n] + ("…" if len(s) > n else "")

    smp["JD节选"] = [excerpt(s) for s in smp["full_jd"]]
    smp["来源"] = smp["source_platform"].map(lambda x: SRC_CN.get(x, x))

    rv_p = review_dir / "分类复核结论.csv"
    if rv_p.exists():
        rv = pd.read_csv(rv_p, keep_default_na=False)
        rv_map = {str(r["record_id"]): (r["人工结论"], r["复核说明"],
                                       (r["复核人"] if "复核人" in r.index else ""))
                  for _, r in rv.iterrows()}
    else:
        rv_map = {}
    smp["人工结论"] = smp["record_id"].map(lambda x: rv_map.get(str(x), ("待复核", "", ""))[0])
    smp["复核说明"] = smp["record_id"].map(lambda x: rv_map.get(str(x), ("待复核", "", ""))[1])
    smp["复核人"] = smp["record_id"].map(lambda x: rv_map.get(str(x), ("待复核", "", "待填"))[2] or "待填")

    df_r = smp[["复核编号", "record_id", "job_family", "job_family4", "title", "company_name", "city", "来源",
                "classify_confidence", "job_family_reason", "JD节选", "人工结论", "复核说明", "复核人"]].rename(columns={
        "record_id": "record_id", "job_family": "自动分类", "job_family4": "四类归属", "title": "岗位标题",
        "company_name": "公司", "city": "城市", "classify_confidence": "置信度", "job_family_reason": "分类依据"})
    save(df_r, out, "12_分类复核抽样.csv")

    rows_r = []
    for fam, g in df_r.groupby("自动分类"):
        ok = (g["人工结论"] == "合理").sum()
        part = (g["人工结论"] == "存疑").sum()
        bad = (g["人工结论"] == "不合理").sum()
        pend = (g["人工结论"].isin(["待复核", ""])).sum()
        rows_r.append({"分类": fam, "抽样数": len(g), "合理": ok, "存疑": part, "不合理": bad, "待复核": pend,
                       "合理率%": round(ok / len(g) * 100, 1) if len(g) else 0.0})
    df_rs = pd.DataFrame(rows_r).sort_values("抽样数", ascending=False)
    tot = {"分类": "合计", "抽样数": len(df_r), "合理": (df_r["人工结论"] == "合理").sum(),
           "存疑": (df_r["人工结论"] == "存疑").sum(), "不合理": (df_r["人工结论"] == "不合理").sum(),
           "待复核": (df_r["人工结论"].isin(["待复核", ""])).sum(),
           "合理率%": round((df_r["人工结论"] == "合理").mean() * 100, 1)}
    df_rs = pd.concat([df_rs, pd.DataFrame([tot])], ignore_index=True)
    save(df_rs, out, "13_复核汇总.csv")

    # ---------------- meta
    meta = {
        "数据": {"jobs": len(jobs), "dedup": len(ded), "four_dedup": len(four), "four_raw": int(len(four_raw)),
               "cs_keep": int(len(cs))},
        "语料口径": {"文本分析": "阶段4 文本级去重后 25,273 条（四类 5,743）",
                 "覆盖率": "阶段5 用全文别名匹配（大小写不敏感），与阶段4 的 token 口径并列对照",
                 "学历经验": "四类 %d 条（未做文本去重，与阶段 3/4 一致）" % len(four_raw)},
        "AI实验": {"编号": rec.get("实验编号"), "模型": rec.get("模型"), "提问时间": rec.get("提问时间"),
                 "是否联网": rec.get("是否联网")},
        "抽样": {"seed": args.seed, "n": int(len(df_r))},
        "时间": {"最早": str(first_date), "最晚": str(last_date)},
        "耗时秒": round(time.time() - LOG_T0, 1),
    }
    (out / "meta5.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"[6/6] 完成，用时 {time.time() - LOG_T0:.1f} 秒；输出目录 {out}")


if __name__ == "__main__":
    main()
