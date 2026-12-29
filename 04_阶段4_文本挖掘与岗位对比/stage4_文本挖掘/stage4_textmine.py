# -*- coding: utf-8 -*-
"""阶段 4 · 招聘文本挖掘：词频 / TF-IDF / 技能分类 / 职责抽取

用法（不传参数会自动寻找阶段 2 的 clean_jobs.csv.gz）：
    python stage4_textmine.py
    python stage4_textmine.py --input ../stage2_.../output/clean_jobs.csv.gz --outdir ./output

输出：
    jd_tokens.csv.gz            分词后语料（record_id / 类别 / token 串）
    词频_总体_Top200.csv        总体高频词（含文档覆盖率、技术词类别）
    词频_总体_全量.csv          全量词表（次数 ≥ 3）
    词频_四类对比矩阵.csv       四类岗位逐词对照（次数 + 覆盖率）
    词频_四类_Top50.csv         每类 Top50（长表，便于直接画图）
    TFIDF_四类_Top30.csv        每类 TF-IDF Top30（含 tf/df/idf/lift/其他类覆盖率）
    TFIDF_四类_矩阵.csv         四类 TF-IDF 宽表（每类 Top30 的并集）
    技能分类表.csv              词典内技能按类别的覆盖率对比
    技能类别_四类对比.csv       15 个技能类别在四类的平均覆盖率
    职责_Top20_四类.csv         从「岗位职责」段落抽出的高频动作词
    学历经验_四类.csv           学历 / 经验分布在四类的对照（供对比矩阵使用）
    meta.json                   语料规模、参数、口径
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import re
import sys
import time
from collections import Counter
from pathlib import Path

import pandas as pd

from jd_text import LEXICON, USERDICT, JdTokenizer

BASE = Path(__file__).resolve().parent
INPUT_NAME = "clean_jobs.csv.gz"
FAST_INPUT_NAME = "clean_jobs_去重后.csv.gz"
SKIP_DIRS = {".venv", "venv", "env", "node_modules", "__pycache__", ".git",
             ".idea", ".vscode", "site-packages", "fonts", "figures"}


def auto_input(start: Path, max_depth: int = 4) -> Path | None:
    """没传 --input 时自动找阶段 2 的带正文文件（clean_jobs.csv.gz）。"""
    start = start.resolve()
    seen: list[Path] = []
    for root in (start, start.parent, start.parent.parent):
        if not root.exists():
            continue
        queue = [(root, 0)]
        while queue:
            d, depth = queue.pop(0)
            if d in seen:
                continue
            seen.append(d)
            cand = d / INPUT_NAME
            if cand.is_file() and cand.stat().st_size > 5_000_000:
                return cand
            if depth < max_depth:
                try:
                    subs = [x for x in sorted(d.iterdir())
                            if x.is_dir() and x.name not in SKIP_DIRS and not x.name.startswith(".")]
                except (PermissionError, OSError):
                    subs = []
                queue.extend((x, depth + 1) for x in subs)
    return None


def cache_signature(inp: Path) -> str:
    """分词缓存指纹：输入数据 + 技术词典 + 用户词典。改这三样会重算，改停用词不会。"""
    h = hashlib.md5()
    h.update(f"{inp.name}|{inp.stat().st_size}".encode())
    for p in (LEXICON, USERDICT):
        if p.exists():
            h.update(p.read_bytes())
    return h.hexdigest()


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)



# ---------------------------------------------------------------- 学历 / 经验归并
# 与阶段 3 保持同一套规则，保证两阶段口径一致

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


# ---------------------------------------------------------------- 段落切分

RE_DUTY = re.compile(r"(岗位职责|工作职责|职位描述|工作内容|职责描述|岗位描述|工作范围|职位职责)"
                     r"|responsibilit|what you.{0,3}ll do|job description|your role")
RE_REQ = re.compile(r"(任职要求|任职资格|岗位要求|职位要求|任职条件|技能要求|资格要求|加分项|我们希望你|我们需要你"
                    r"|职位要求|要求如下|任职资格描述"
                    r"|requirement|qualification|what we.{0,3}re looking for|about you|skills)")


def duty_section(text: str) -> str:
    """取出「岗位职责」段落；找不到就返回空串。"""
    if not text:
        return ""
    s = re.sub(r"[\r\n\t]+", "。", str(text))
    m1 = RE_DUTY.search(s)
    if not m1:
        return ""
    start = m1.end()
    m2 = RE_REQ.search(s, start)
    seg = s[start:m2.start()] if m2 else s[start:start + 1500]
    return seg[:1500]


# ---------------------------------------------------------------- 主流程

def main() -> int:
    ap = argparse.ArgumentParser(description="阶段 4 招聘文本挖掘：词频 / TF-IDF / 技能对比")
    ap.add_argument("--input", default=None,
                    help=f"阶段 2 的 {INPUT_NAME}（含 JD 正文）；不填则自动搜索")
    ap.add_argument("--outdir", default=str(BASE / "output"), help="输出目录")
    ap.add_argument("--top-n", type=int, default=200, help="总体词频表输出前 N 条，默认 200")
    ap.add_argument("--min-count", type=int, default=3, help="全量词表最小出现次数，默认 3")
    ap.add_argument("--no-cache", action="store_true", help="忽略 jd_tokens.csv.gz 缓存，重新分词")
    args = ap.parse_args()

    t0 = time.time()
    if args.input:
        inp = Path(args.input).expanduser().resolve()
    else:
        found = auto_input(BASE)
        if found is None:
            print("[错误] 没传 --input，且附近目录内没找到 " + INPUT_NAME)
            print("       它是阶段 2 clean_jobs.py 的输出（含 full_jd 正文，约 42 MB）")
            return 1
        inp = found
        log(f"[自动定位] 找到输入 {inp}")
    if not inp.exists():
        log(f"[错误] 找不到输入文件：{inp}")
        return 1

    out = Path(args.outdir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    log(f"[1/7] 读取 {inp.name}")
    cols = ["record_id", "company_name", "title", "job_family", "job_family4", "is_cs_job", "keep",
            "full_jd", "edu_final", "exp_final", "recruit_type", "salary_mid_month",
            "salary_flag", "pub_year", "city"]
    df = pd.read_csv(inp, low_memory=False, usecols=[c for c in cols])
    df = df[(df["keep"] == 1) & (df["is_cs_job"] == 1)].copy()
    df["full_jd"] = df["full_jd"].fillna("")
    n_raw = len(df)
    log(f"      计算机相关岗位 {n_raw:,} 条；其中四类 {int((df.job_family4 != '其他').sum()):,} 条")

    # 学历/经验是结构化字段，不受「文本去重」影响，口径沿用阶段 3 的四类 7,674 条
    four_raw = df[df["job_family4"] != "其他"].copy()

    # ---- 文本级去重：跨公司重复投递的模板 JD，只保留 1 条代表
    # （阶段 2 的去重是「公司+标题+城市」分组内的，跨公司同文不会被它抓到）
    norm = (df["full_jd"].str.replace(r"\s+", "", regex=True)
            .str.replace(r"[，。、；：()（）【】\[\]/*\-—…·“”\"\']", "", regex=True)
            .str.replace(r"[A-Za-z0-9]", lambda m: m.group(0).lower(), regex=True))
    df["_h"] = norm.apply(lambda x: hashlib.md5(x.encode("utf-8")).hexdigest())
    rep_count = df["_h"].value_counts()
    templ = df[df["_h"].map(rep_count) >= 3].copy()
    if len(templ):
        rows, = (templ.groupby("_h").size().sort_values(ascending=False).head(20).to_frame("重复条数"),)
        diag = []
        for h, n in rows["重复条数"].items():
            g = templ[templ["_h"] == h]
            diag.append({"重复条数": int(n), "岗位类别": g["job_family4"].mode().iloc[0],
                         "标题": str(g["title"].mode().iloc[0])[:50],
                         "涉及公司数": int(g["company_name"].nunique()) if "company_name" in g else None,
                         "JD 开头": str(g["full_jd"].iloc[0])[:120].replace("\n", " ")})
        pd.DataFrame(diag).to_csv(out / "模板化JD_重复诊断.csv",
                                  index=False, encoding="utf-8-sig")
    df = df.drop_duplicates("_h", keep="first").reset_index(drop=True)
    log(f"      文本级去重：{n_raw:,} → {len(df):,} 条（删掉 {n_raw - len(df):,} 条重复模板，"
        f"{int((rep_count >= 3).sum())} 个模板被重复投递 ≥3 次）")
    log(f"      去重后四类 {int((df.job_family4 != '其他').sum()):,} 条")

    tok = JdTokenizer()

    # ---------------- 分词（带缓存）
    cache = out / "jd_tokens.csv.gz"
    cache_meta = out / "jd_tokens.meta.json"
    sig = cache_signature(inp)
    need_tok = True
    if cache.exists() and not args.no_cache:
        try:
            c = pd.read_csv(cache, usecols=["record_id", "n_tokens"])
            sig_ok = True
            if cache_meta.exists():
                sig_ok = json.loads(cache_meta.read_text(encoding="utf-8")).get("signature") == sig
            else:
                sig_ok = False   # 老缓存没有指纹，无法确认是否同一份数据，宁可重算
            if sig_ok and int(c["n_tokens"].sum()) > 0 and set(df["record_id"]).issubset(set(c["record_id"])):
                log(f"[2/7] 复用分词缓存 {cache.name}（{len(c):,} 条，已覆盖本次语料）；加 --no-cache 可强制重算")
                cached = pd.read_csv(cache, keep_default_na=False)
                df = df.merge(cached[["record_id", "tokens", "n_tokens", "duty_tokens"]],
                              on="record_id", how="left")
                df["tokens"] = df["tokens"].fillna("")
                need_tok = False
            elif not sig_ok:
                log("      [提示] 输入数据或技术词典/用户词典有变化，缓存失效，重新分词")
        except Exception as e:  # 缓存坏了就重算
            log(f"      [提示] 缓存不可用（{e}），重新分词")

    if need_tok:
        log("[2/7] 分词（技术词典 + jieba + 停用词）…")
        tokens_all, duty_all = [], []
        four = df["job_family4"] != "其他"
        for i, (text, is_four) in enumerate(zip(df["full_jd"], four), 1):
            ws = tok.tokenize(text)
            tokens_all.append(" ".join(ws))
            duty_all.append(" ".join(tok.tokenize(duty_section(text))) if is_four else "")
            if i % 5000 == 0:
                log(f"      {i:,} / {len(df):,}")
        df["tokens"] = tokens_all
        df["duty_tokens"] = duty_all
        df["n_tokens"] = [len(s.split()) for s in tokens_all]
        log(f"      平均每条 JD {df['n_tokens'].mean():.1f} 个词项，共 {int(df['n_tokens'].sum()):,} 个")
        keep_cols = ["record_id", "job_family4", "job_family", "title", "n_tokens", "tokens", "duty_tokens"]
        df[keep_cols].to_csv(cache, index=False, encoding="utf-8-sig", compression="gzip")
        cache_meta.write_text(json.dumps({"signature": sig, "n_docs": int(len(df)),
                                          "input": inp.name, "input_bytes": int(inp.stat().st_size)},
                                         ensure_ascii=False), encoding="utf-8")
        log(f"      已写 {cache.name}（指纹 {sig[:8]}…）")

    # 停用词后置过滤：改停用词表后不必重新分词，重跑本脚本即生效
    stop = tok.stop
    df["tokens"] = df["tokens"].map(lambda s: " ".join(w for w in s.split() if w not in stop))
    df["duty_tokens"] = df["duty_tokens"].map(lambda s: " ".join(w for w in s.split() if w not in stop))
    df["n_tokens"] = df["tokens"].str.split().str.len()
    log(f"      平均每条 JD {df['n_tokens'].mean():.1f} 个词项，共 {int(df['n_tokens'].sum()):,} 个")

    # ---------------- 词频
    log("[3/7] 词频统计（总体 + 四类）")
    cnt_all: Counter = Counter()
    df_all: Counter = Counter()
    for s in df["tokens"]:
        ws = s.split()
        cnt_all.update(ws)
        df_all.update(set(ws))
    total_tokens = sum(cnt_all.values())
    N_DOC = len(df)

    cat_of = tok.category          # 规范名 -> 类别
    canon = tok.canon              # 小写规范名 -> 规范名

    def meta_of(w: str) -> tuple[str, str]:
        c = cat_of.get(w) or cat_of.get(canon.get(w, ""), "")
        return c, ("是" if c else "否")

    rows = []
    for w, n in cnt_all.most_common():
        if n < args.min_count:
            continue
        c, is_tech = meta_of(w)
        rows.append({"词": w, "出现次数": n, "出现该词的JD数": df_all[w],
                     "文档覆盖率%": round(df_all[w] / N_DOC * 100, 2),
                     "词频占比%": round(n / total_tokens * 100, 3),
                     "技能类别": c, "技术词": is_tech})
    freq_all = pd.DataFrame(rows)
    freq_all.insert(0, "排名", range(1, len(freq_all) + 1))
    freq_all.to_csv(out / "词频_总体_全量.csv", index=False, encoding="utf-8-sig")
    freq_all.head(args.top_n).to_csv(out / "词频_总体_Top200.csv", index=False, encoding="utf-8-sig")
    log(f"      总体词表 {len(freq_all):,} 个词（次数≥{args.min_count}），Top10："
        + "、".join(freq_all.head(10)["词"].tolist()))

    # 四类
    FAM = ["Agent", "前端", "后端", "测试"]
    sub = df[df["job_family4"] != "其他"].copy()
    fam_cnt: dict[str, Counter] = {f: Counter() for f in FAM}
    fam_df: dict[str, Counter] = {f: Counter() for f in FAM}
    fam_docs: dict[str, int] = {}
    fam_tokens: dict[str, int] = {}
    for fam, grp in sub.groupby("job_family4"):
        for s in grp["tokens"]:
            ws = s.split()
            fam_cnt[fam].update(ws)
            fam_df[fam].update(set(ws))
        fam_docs[fam] = len(grp)
        fam_tokens[fam] = sum(fam_cnt[fam].values())
    log("      四类样本量：" + "、".join(f"{f} {fam_docs[f]:,}" for f in FAM))

    # 长表 Top50
    long_rows = []
    for f in FAM:
        for r, (w, n) in enumerate(fam_cnt[f].most_common(50), 1):
            c, is_tech = meta_of(w)
            long_rows.append({"岗位类别": f, "排名": r, "词": w, "出现次数": n,
                              "该类文档覆盖率%": round(fam_df[f][w] / fam_docs[f] * 100, 2),
                              "该类词频占比%": round(n / fam_tokens[f] * 100, 3),
                              "技能类别": c, "技术词": is_tech})
    pd.DataFrame(long_rows).to_csv(out / "词频_四类_Top50.csv", index=False, encoding="utf-8-sig")

    # 宽表：四类并集（按四类合计次数排序前 150）
    union = Counter()
    for f in FAM:
        union.update(fam_cnt[f])
    wide = []
    for w, tot in union.most_common(150):
        c, is_tech = meta_of(w)
        row = {"词": w, "四类合计次数": tot, "技能类别": c, "技术词": is_tech}
        for f in FAM:
            row[f"{f}_次数"] = fam_cnt[f][w]
        for f in FAM:
            row[f"{f}_覆盖率%"] = round(fam_df[f][w] / fam_docs[f] * 100, 2)
        wide.append(row)
    pd.DataFrame(wide).to_csv(out / "词频_四类对比矩阵.csv", index=False, encoding="utf-8-sig")

    # ---------------- TF-IDF
    log("[4/7] TF-IDF（文档级 IDF + 类内 TF）")
    # idf = ln((1+N)/(1+df)) + 1，沿用 sklearn smooth_idf 的写法
    def idf(dfw: int) -> float:
        return math.log((1 + N_DOC) / (1 + dfw)) + 1.0

    tfidf_rows, tfidf_wide = [], {}
    for f in FAM:
        scores = {}
        for w, n in fam_cnt[f].items():
            if fam_df[f][w] < 20:          # 至少 20 篇 JD 出现，压掉偶发词
                continue
            tf = n / fam_tokens[f] * 100   # 类内词频（百分比）
            score = (1 + math.log(n)) * idf(df_all[w])
            scores[w] = (score, tf, n)
        top = sorted(scores.items(), key=lambda kv: -kv[1][0])[:30]
        for r, (w, (score, tf, n)) in enumerate(top, 1):
            c, is_tech = meta_of(w)
            oth = max((fam_df[g][w] / fam_docs[g] * 100) for g in FAM if g != f)
            cov = fam_df[f][w] / fam_docs[f] * 100
            ratio = cov / oth if oth > 0 else 99.0
            if ratio >= 2 and oth < 5:
                judge = "本类特有"
            elif ratio >= 1.5:
                judge = "本类显著"
            else:
                judge = "本类偏高"
            tfidf_rows.append({
                "岗位类别": f, "排名": r, "词": w, "类内次数": n,
                "类内文档覆盖率%": round(cov, 2), "tf%": round(tf, 3),
                "df": df_all[w], "idf": round(idf(df_all[w]), 3),
                "TFIDF": round(score, 2), "lift": round(ratio, 2),
                "其他类最高覆盖率%": round(oth, 2),
                "区分度判别": judge,
                "技能类别": c, "技术词": is_tech})
            tfidf_wide.setdefault(w, {})[f] = round(score, 2)
    tfidf_long = pd.DataFrame(tfidf_rows)
    tfidf_long.to_csv(out / "TFIDF_四类_Top30.csv", index=False, encoding="utf-8-sig")

    wide_rows = []
    for w, d in tfidf_wide.items():
        cats, is_tech = meta_of(w)
        best = max(d, key=lambda k: d.get(k, 0))
        row = {"词": w, "最强类别": best, "技能类别": cats, "技术词": is_tech}
        for f in FAM:
            row[f"{f}_TFIDF"] = d.get(f)
        wide_rows.append(row)
    pd.DataFrame(wide_rows).sort_values("最强类别").to_csv(
        out / "TFIDF_四类_矩阵.csv", index=False, encoding="utf-8-sig")

    # ---------------- 技能分类表
    log("[5/7] 技能分类表（词典内 225 个技术词 × 四类覆盖率）")
    skill_rows = []
    for term in tok.terms:
        w = term["canonical"]
        if df_all[w] < 30:
            continue
        cov = {f: fam_df[f][w] / fam_docs[f] * 100 for f in FAM}
        overall = df_all[w] / N_DOC * 100
        best = max(cov, key=lambda k: cov[k])
        skill_rows.append({
            "技能类别": term["category"], "技能": w,
            "总体JD数": df_all[w], "总体覆盖率%": round(overall, 2),
            "Agent覆盖率%": round(cov["Agent"], 2), "前端覆盖率%": round(cov["前端"], 2),
            "后端覆盖率%": round(cov["后端"], 2), "测试覆盖率%": round(cov["测试"], 2),
            "优势类别": best, "优势类覆盖率%": round(cov[best], 2),
            "优势差值pp": round(cov[best] - sorted(cov.values())[-2], 2) if len(cov) > 1 else 0,
        })
    skill_tbl = pd.DataFrame(skill_rows).sort_values(
        ["技能类别", "总体覆盖率%"], ascending=[True, False])
    skill_tbl.to_csv(out / "技能分类表.csv", index=False, encoding="utf-8-sig")

    cat_rows = []
    for cat, grp in skill_tbl.groupby("技能类别"):
        row = {"技能类别": cat, "技能数": len(grp),
               "代表技能": "、".join(grp.head(4)["技能"].tolist())}
        for f in FAM:
            row[f"{f}平均覆盖率%"] = round(grp[f"{f}覆盖率%"].mean(), 2)
        best = max(FAM, key=lambda f: row[f"{f}平均覆盖率%"])
        row["最强类别"] = best
        cat_rows.append(row)
    cat_tbl = pd.DataFrame(cat_rows).sort_values("最强类别")
    cat_tbl.to_csv(out / "技能类别_四类对比.csv", index=False, encoding="utf-8-sig")

    # ---------------- 职责抽取
    log("[6/7] 岗位职责段落高频词")
    duty_cnt = {f: Counter() for f in FAM}
    duty_df = {f: Counter() for f in FAM}
    duty_docs = {f: 0 for f in FAM}
    for fam, grp in sub.groupby("job_family4"):
        for s in grp["duty_tokens"]:
            ws = s.split()
            if len(ws) < 5:
                continue
            duty_docs[fam] += 1
            duty_cnt[fam].update(ws)
            duty_df[fam].update(set(ws))
    duty_rows = []
    for f in FAM:
        for r, (w, n) in enumerate(duty_cnt[f].most_common(20), 1):
            c, is_tech = meta_of(w)
            duty_rows.append({"岗位类别": f, "排名": r, "词": w, "出现次数": n,
                              "职责段落覆盖率%": round(duty_df[f][w] / max(duty_docs[f], 1) * 100, 2),
                              "技能类别": c})
    duty_tbl = pd.DataFrame(duty_rows)
    duty_tbl.to_csv(out / "职责_Top20_四类.csv", index=False, encoding="utf-8-sig")

    # ---------------- 学历 / 经验 对照
    log("[7/7] 学历 / 经验对照（供对比矩阵填表）")
    edu_order = ["大专及以下", "本科", "硕士", "博士", "学历不限"]
    exp_order = ["应届/在校", "1年以内", "1-3年", "3-5年", "5-10年", "10年以上", "经验不限"]
    four_raw["edu2"] = four_raw["edu_final"].map(norm_edu)
    four_raw["exp2"] = four_raw["exp_final"].map(exp_bucket)
    edu_tab = pd.crosstab(four_raw["job_family4"], four_raw["edu2"])
    edu_tab = edu_tab.reindex(index=FAM).fillna(0).astype(int)
    exp_tab = pd.crosstab(four_raw["job_family4"], four_raw["exp2"])
    exp_tab = exp_tab.reindex(index=FAM).fillna(0).astype(int)

    def pct_rows(tab: pd.DataFrame, order: list[str]) -> pd.DataFrame:
        rows = []
        base = tab[[c for c in order if c in tab.columns]].sum(axis=1)
        for f in tab.index:
            row = {"岗位类别": f, "可判定样本数": int(base[f])}
            for c in order:
                if c in tab.columns:
                    row[f"{c}%"] = round(tab.loc[f, c] / base[f] * 100, 1) if base[f] else 0
            rows.append(row)
        return pd.DataFrame(rows)

    edu_pct = pct_rows(edu_tab, edu_order)
    exp_pct = pct_rows(exp_tab, exp_order)
    edu_pct.to_csv(out / "学历_四类占比.csv", index=False, encoding="utf-8-sig")
    exp_pct.to_csv(out / "经验_四类占比.csv", index=False, encoding="utf-8-sig")

    meta = {
        "corpus": "阶段2 clean_jobs.csv.gz，keep=1 且 is_cs_job=1，并做文本级去重（同文只留 1 条）",
        "n_docs_raw": int(n_raw), "n_dedup_removed": int(n_raw - N_DOC),
        "n_docs": int(N_DOC), "n_four": int(len(sub)),
        "n_docs_by_family": {f: int(fam_docs[f]) for f in FAM},
        "total_tokens": int(total_tokens), "avg_tokens": round(float(df["n_tokens"].mean()), 1),
        "median_tokens": int(df["n_tokens"].median()),
        "vocab_size": int(len(freq_all)), "vocab_min_count": args.min_count,
        "tech_terms": len(tok.terms), "stopwords": len(tok.stop),
        "tfidf_formula": "TFIDF=(1+ln(tf_class))*(ln((1+N)/(1+df))+1), N=%d 文档" % N_DOC,
        "idf_scope": "文档级 IDF，df 取全库（%d 条）中出现该词的 JD 数" % N_DOC,
        "min_df_for_tfidf": 20,
        "edu_exp_scope": "四类 %d 条（未做文本去重，与阶段 3 口径一致）" % len(four_raw),
        "duty_paragraph_coverage": {f: int(duty_docs[f]) for f in FAM},
        "elapsed_sec": round(time.time() - t0, 1),
    }
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"完成，用时 {time.time() - t0:.1f} 秒；输出目录 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
