#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
clean_jobs.py —— JobResearchHub 招聘 JD 主库清洗与岗位分类脚本（阶段 2）

功能
----
1. 读取 data/main/jobs-*.jsonl.gz 全部分片，不做任何修改（源文件只读）
2. 统一日期格式：13 位毫秒时间戳串 → 日期；0001-01-01 占位与空值 → 缺失
3. 统一城市：拆分省/市/区写法，归并到地级市，并给出城市层级
4. 统一薪资：把 K / 元·月 / 元·天 / 万·年 / 面议 解析为「月薪（元）」与「年薪（万元）」，异常与不确定值单独标记
5. 统一学历与经验：结构化字段优先，缺失时用 JD 正文正则兜底
6. 岗位去重：公司 + 归一化标题 + 城市 分组，组内用 JD 5-gram Jaccard 相似度判定重复，保留信息最全的一条
7. 岗位分类：按 rules/job_family_rules.json 的优先级规则判定细分岗位族（job_family）与四类口径（job_family4）
8. 输出清洗后数据集（CSV / CSV.GZ）、清洗前后统计、分类抽样核验记录、边界可疑样本

用法
----
    python clean_jobs.py --input ../JobResearchHub-main/data/main --outdir ./output
    python clean_jobs.py --input ../JobResearchHub-main/data/main --outdir ./output --sim-threshold 0.85
    python clean_jobs.py --input ../JobResearchHub-main/data/main --outdir ./output --no-dedup

依赖：pandas>=2.0（见 requirements.txt）
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

# --------------------------------------------------------------------------------------
# 常量
# --------------------------------------------------------------------------------------
CITY_TIER1 = {"北京", "上海", "广州", "深圳"}
CITY_TIER_NEW1 = {
    "成都", "杭州", "重庆", "西安", "苏州", "武汉", "南京", "天津", "郑州", "长沙",
    "东莞", "佛山", "宁波", "青岛", "沈阳", "昆明", "合肥", "无锡",
}
CITY_ALIAS = {
    "北京市": "北京", "上海市": "上海", "天津市": "天津", "重庆市": "重庆",
    "深圳市": "深圳", "广州市": "广州", "杭州市": "杭州", "南京市": "南京",
    "苏州市": "苏州", "成都市": "成都", "武汉市": "武汉", "西安市": "西安",
    "合肥市": "合肥", "长沙市": "长沙", "郑州市": "郑州", "青岛市": "青岛",
    "宁波市": "宁波", "东莞市": "东莞", "佛山市": "佛山", "无锡市": "无锡",
    "厦门市": "厦门", "福州市": "福州", "济南市": "济南", "沈阳市": "沈阳",
    "大连市": "大连", "长春市": "长春", "哈尔滨市": "哈尔滨", "石家庄市": "石家庄",
    "南昌市": "南昌", "太原市": "太原", "贵阳市": "贵阳", "南宁市": "南宁",
    "昆明市": "昆明", "珠海市": "珠海", "中山市": "中山", "惠州市": "惠州",
    "远程": "远程", "全国": "全国",
}

# 学历正则：按“门槛从高到低”排列，取命中的最高一档
EDU_PATTERNS = [
    ("博士", re.compile(r"博士")),
    ("硕士", re.compile(r"硕士|研究生学历|硕士研究生")),
    ("本科", re.compile(r"本科|学士")),
    ("大专", re.compile(r"大专|专科")),
]
EDU_UNLIMITED = re.compile(r"学历不限|不限学历|无学历要求")

EXP_RANGE = re.compile(r"(\d+)\s*[-~至到]\s*(\d+)\s*年")
EXP_ABOVE = re.compile(r"(\d+)\s*年以上")
EXP_FRESH = re.compile(r"应届|在校生|实习转正|无经验要求|经验不限")

SALARY_NEGOTIABLE = re.compile(r"面议|待定|保密")
SALARY_ANOMALY = re.compile(r"9999999|99999")
SALARY_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*[-~—]\s*(\d+(?:\.\d+)?)")
SALARY_MONTHS = re.compile(r"(\d{1,2})\s*薪")

WORK_DAYS_PER_MONTH = 21.75

# --------------------------------------------------------------------------------------
# 日志
# --------------------------------------------------------------------------------------
class Log:
    def __init__(self, path: Path | None = None):
        self.lines: list[str] = []
        self.path = path

    def __call__(self, msg: str) -> None:
        line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        self.lines.append(line)

    def dump(self) -> None:
        if self.path:
            self.path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------------------
# 读取
# --------------------------------------------------------------------------------------
def load_records(input_path: Path, log: Log) -> list[dict]:
    """读取数据集目录下的 jobs-*.jsonl.gz；也支持直接传单个 .jsonl.gz / .jsonl 文件。"""
    files: list[Path] = []
    if input_path.is_dir():
        files = sorted(input_path.glob("jobs-*.jsonl.gz"))
        if not files:
            files = sorted(input_path.glob("*.jsonl.gz"))
    elif input_path.is_file():
        files = [input_path]
    if not files:
        raise FileNotFoundError(f"未找到 jobs-*.jsonl.gz：{input_path}")

    records: list[dict] = []
    for fp in files:
        opener = gzip.open if fp.suffix == ".gz" else open
        n = 0
        with opener(fp, "rt", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                records.append(json.loads(line))
                n += 1
        log(f"读取分片 {fp.name}：{n:,} 条")
    log(f"合计读取 {len(records):,} 条记录，{len(files)} 个文件")
    return records


# --------------------------------------------------------------------------------------
# 字段清洗
# --------------------------------------------------------------------------------------
def parse_date(value) -> tuple[str | None, str, str]:
    """返回 (ISO 日期 或 None, 原始类型标记, 清洗说明)。"""
    if value is None:
        return None, "missing", "空值"
    s = str(value).strip()
    if not s:
        return None, "missing", "空字符串"
    if re.fullmatch(r"\d{13}", s):
        try:
            dt = datetime.fromtimestamp(int(s) / 1000, tz=timezone.utc)
            return dt.strftime("%Y-%m-%d"), "epoch13", "13位毫秒时间戳转换"
        except (ValueError, OSError):
            return None, "invalid", "时间戳越界"
    if re.fullmatch(r"\d{10}", s):
        try:
            dt = datetime.fromtimestamp(int(s), tz=timezone.utc)
            return dt.strftime("%Y-%m-%d"), "epoch10", "10位秒级时间戳转换"
        except (ValueError, OSError):
            return None, "invalid", "时间戳越界"
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        year = int(m.group(1))
        if year < 2000:
            return None, "placeholder", f"占位日期 {m.group(0)}"
        return f"{year:04d}-{m.group(2)}-{m.group(3)}", "iso", "ISO 字符串"
    return None, "invalid", f"无法识别：{s[:20]}"


def norm_city(locations) -> tuple[str, str]:
    """归并城市：跳过省级片段，取第一个地级市片段。返回 (城市, 原始写法)。"""
    if not isinstance(locations, (list, tuple)) or len(locations) == 0:
        return "缺失", ""
    raw = str(locations[0]).strip()
    parts = [x.strip() for x in re.split(r"[-·—/、,，\s]+", raw) if x.strip()]
    if not parts:
        return "缺失", raw
    pick = None
    for seg in parts:
        if not seg.endswith("省"):
            pick = seg
            break
    if pick is None:
        pick = parts[0]
    pick = re.sub(r"(市|省|特别行政区|自治区)$", "", pick)
    pick = CITY_ALIAS.get(pick, pick)
    return (pick or "缺失"), raw


def city_tier(city: str) -> str:
    if city in ("缺失", ""):
        return "缺失"
    if city in CITY_TIER1:
        return "一线"
    if city in CITY_TIER_NEW1:
        return "新一线"
    if city in ("远程", "全国"):
        return "远程/全国"
    return "其他"


def parse_salary(display, salary_obj: dict | None) -> dict:
    """把薪资原文统一为月薪（元）。返回 min/max/mid/months/annual/flag。"""
    out = {
        "salary_min_month": None, "salary_max_month": None, "salary_mid_month": None,
        "salary_months": None, "salary_annual_wan": None, "salary_flag": "空值",
        "salary_unit": "",
    }
    raw = "" if display is None else str(display).strip()
    if not raw:
        return out

    d = raw.lower().replace("·", "*").replace("／", "/").replace(" ", "")
    months = None
    m_months = SALARY_MONTHS.search(d)
    if m_months:
        months = int(m_months.group(1))
    elif isinstance(salary_obj, dict) and salary_obj.get("months"):
        try:
            months = int(salary_obj["months"]) or None
        except (TypeError, ValueError):
            months = None

    if SALARY_NEGOTIABLE.search(d):
        out.update(salary_flag="面议", salary_months=months, salary_unit="面议")
        return out
    if SALARY_ANOMALY.search(d):
        out.update(salary_flag="异常占位", salary_months=months, salary_unit="异常")
        return out

    m = SALARY_RANGE.search(d)
    if not m:
        out.update(salary_flag="无法解析", salary_months=months)
        return out
    lo, hi = float(m.group(1)), float(m.group(2))

    if "k" in d or "千" in d:
        factor, unit = 1000.0, "K/月"
    elif "万" in d:
        if "年" in d:
            factor, unit = 10000.0 / 12.0, "万/年"
        else:
            factor, unit = 10000.0, "万/月"
    elif "天" in d:
        factor, unit = WORK_DAYS_PER_MONTH, "元/天"
    elif "元/月" in d or "/月" in d or "元每月" in d:
        factor, unit = 1.0, "元/月"
    elif lo >= 1000 and hi >= 1000:
        factor, unit = 1.0, "元/月(推断)"
    else:
        out.update(salary_flag="无法解析", salary_months=months, salary_unit="缺单位")
        return out

    lo_m, hi_m = lo * factor, hi * factor
    mid = (lo_m + hi_m) / 2.0
    if mid < 500 or mid > 200000:
        out.update(salary_flag="异常区间", salary_min_month=round(lo_m, 2),
                   salary_max_month=round(hi_m, 2), salary_mid_month=round(mid, 2),
                   salary_months=months, salary_unit=unit)
        return out

    eff_months = months or 12
    out.update(
        salary_min_month=round(lo_m, 2), salary_max_month=round(hi_m, 2),
        salary_mid_month=round(mid, 2), salary_months=eff_months,
        salary_annual_wan=round(mid * eff_months / 10000.0, 2),
        salary_flag="已解析", salary_unit=unit,
    )
    return out


def extract_edu(text: str) -> str | None:
    if not text:
        return None
    for label, pat in EDU_PATTERNS:
        if pat.search(text):
            return label
    if EDU_UNLIMITED.search(text):
        return "不限"
    return None


def extract_exp(text: str) -> str | None:
    if not text:
        return None
    m = EXP_RANGE.search(text)
    if m:
        return f"{m.group(1)}-{m.group(2)}年"
    m = EXP_ABOVE.search(text)
    if m:
        return f"{m.group(1)}年以上"
    if EXP_FRESH.search(text):
        return "应届/不限"
    return None


def norm_recruit_type(field_value, title: str, jd: str) -> str:
    v = "" if field_value is None else str(field_value).strip()
    if v and v != "0":
        if "实习" in v:
            return "实习"
        if "校" in v or "应届" in v:
            return "校园招聘"
        if "社" in v:
            return "社会招聘"
        if "全职" in v or "正式" in v:
            return "全职/正式"
    blob = f"{title} {jd[:200]}"
    if "实习" in blob:
        return "实习"
    if "应届" in blob or "校招" in blob:
        return "校园招聘"
    if "社招" in blob:
        return "社会招聘"
    if v and re.search(r"\d+\s*[-~]\s*\d+\s*年", v):
        return "社会招聘"
    return "未标注"


TITLE_BRACKETS = re.compile(r"【[^】]*】|\([^)]*\)|（[^）]*）|\[[^\]]*\]|〔[^〕]*〕")
TITLE_JOBCODE = re.compile(r"[（(]?\bJ\d{3,}\b[）)]?", re.I)
TITLE_CITY = re.compile(
    "|".join(sorted({c for c in list(CITY_ALIAS) + list(CITY_ALIAS.values())}, key=len, reverse=True))
)


def norm_title(title: str) -> str:
    t = str(title or "")
    t = TITLE_BRACKETS.sub("", t)
    t = TITLE_JOBCODE.sub("", t)
    t = TITLE_CITY.sub("", t)
    t = t.replace("／", "/").replace("｜", "|")
    t = re.sub(r"[\s\u3000]+", "", t)
    t = re.sub(r"[-_—]+$", "", t)
    return t.strip().lower()


# --------------------------------------------------------------------------------------
# 岗位分类
# --------------------------------------------------------------------------------------
ASCII_KW = re.compile(r"^[A-Za-z0-9 +#./&\-]+$")


def _compile_kw(kw: str) -> re.Pattern:
    """中文按子串匹配；纯英文关键词按单词边界匹配，避免 AI 命中 AIGC、Test 命中 Latest。"""
    esc = re.escape(kw)
    if ASCII_KW.match(kw):
        esc = r"(?<![A-Za-z])" + esc + r"(?![A-Za-z])"
    return re.compile(esc, re.I)


def load_rules(path: Path) -> dict:
    rules = json.loads(path.read_text(encoding="utf-8"))
    for key, fam in rules["families"].items():
        fam["_title_re"] = [_compile_kw(k) for k in fam.get("title_kw", [])]
        fam["_jd_re"] = [_compile_kw(k) for k in fam.get("jd_kw", [])]
        fam["_veto_re"] = [_compile_kw(k) for k in fam.get("veto_kw", [])]
        fam.setdefault("exclude", False)
    return rules


def classify(title: str, jd: str, rules: dict) -> tuple[str, str, str, str]:
    """返回 (job_family, job_family4, 判定依据, 置信度)。

    判定顺序：
      1. hardware（强硬件排除，只看标题）
      2. 按 priority 顺序匹配标题
      3. 标题全无信号时，用 JD 正文兜底（agent 需 ≥2 个信号）
      4. 仍未命中 → 未分类
    """
    t = str(title or "")
    j = (jd or "")[:3000]
    fams = rules["families"]

    # 1) 硬件排除
    for kw, pat in zip(fams["hardware"]["title_kw"], fams["hardware"]["_title_re"]):
        if pat.search(t):
            return "hardware", "其他", f"标题含硬件/非软件词「{kw}」", "high"

    # 2) 标题按优先级匹配（hardware 已处理，跳过）
    for key in rules["priority"]:
        if key == "hardware":
            continue
        fam = fams[key]
        # 否决词：如 nontech 遇「研发经理」这类技术管理岗时让位给 other_tech
        if fam["_veto_re"] and any(p.search(t) for p in fam["_veto_re"]):
            continue
        for kw, pat in zip(fam.get("title_kw", []), fam["_title_re"]):
            if pat.search(t):
                return key, fam.get("family4", "其他"), f"标题含「{kw}」", "high"

    # 3) JD 正文兜底
    for key in rules["priority"]:
        if key == "hardware":
            continue
        fam = fams[key]
        hits = [kw for kw, pat in zip(fam.get("jd_kw", []), fam["_jd_re"]) if pat.search(j)]
        need = 2 if key == "agent" else 1
        if len(hits) >= need:
            return key, fam.get("family4", "其他"), f"正文命中「{', '.join(hits[:3])}」", "medium"

    return "unclassified", "其他", "标题与正文均无明确信号", "low"


# --------------------------------------------------------------------------------------
# 去重
# --------------------------------------------------------------------------------------
def jd_shingles(text: str, k: int = 5) -> frozenset:
    s = re.sub(r"[\s\u3000]+", "", text or "")
    s = re.sub(r"[，。、；：！？,.;:!?（）()【】\[\]“”\"'\-—_/\\|]+", "", s)
    s = s[:1500]
    if len(s) < k:
        return frozenset([s]) if s else frozenset()
    return frozenset(s[i:i + k] for i in range(len(s) - k + 1))


def jaccard(a: frozenset, b: frozenset) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / (len(a) + len(b) - inter)


SOURCE_PRIORITY = {"official": 4, "nowcoder": 3, "liepin": 2, "boss": 1}


def deduplicate(df: pd.DataFrame, threshold: float, log: Log) -> pd.DataFrame:
    df["_src_pri"] = df["source_platform"].map(SOURCE_PRIORITY).fillna(0).astype(int)
    df["_jd_len"] = df["jd_len"].fillna(0).astype(int)
    df = df.sort_values(
        ["_src_pri", "date_valid", "_jd_len"], ascending=[False, False, False]
    ).reset_index(drop=True)

    df["dup_group_id"] = ""
    df["is_duplicate"] = 0
    df["dup_of_record"] = ""
    df["dup_similarity"] = None
    df["keep"] = 1

    key = df["company_name"].fillna("") + "|" + df["title_norm"] + "|" + df["city"]
    df["_dup_key"] = key
    groups = df.groupby("_dup_key", sort=False)
    n_groups = len(groups)
    log(f"去重：按「公司+归一标题+城市」得到 {n_groups:,} 个候选组")

    shingle_cache: dict[int, frozenset] = {}
    dup_count = 0
    compared = 0
    sims: list[float] = []
    for gid, (_, sub) in enumerate(groups):
        rows = sub.index.tolist()
        if len(rows) < 2:
            continue
        reps: list[tuple[int, frozenset]] = []
        for pos in rows:  # 已按保留优先级排序
            if pos not in shingle_cache:
                shingle_cache[pos] = jd_shingles(df.at[pos, "full_jd"])
            sh = shingle_cache[pos]
            matched = None
            best = 0.0
            for rep_pos, rep_sh in reps:
                compared += 1
                sim = jaccard(sh, rep_sh)
                if sim > best:
                    best, matched = sim, rep_pos
            if reps:
                sims.append(round(best, 4))
            if matched is not None and best >= threshold:
                df.at[pos, "dup_group_id"] = f"G{gid:06d}"
                df.at[pos, "is_duplicate"] = 1
                df.at[pos, "dup_of_record"] = df.at[matched, "record_id"]
                df.at[pos, "dup_similarity"] = round(best, 4)
                df.at[pos, "keep"] = 0
                dup_count += 1
            else:
                reps.append((pos, sh))
                if len(reps) > 1:
                    df.at[pos, "dup_group_id"] = f"G{gid:06d}"

    if sims:
        arr = pd.Series(sims)
        q = arr.quantile([0.5, 0.75, 0.9, 0.95]).round(3).to_dict()
        log("去重：组内最佳相似度分位数 " + ", ".join(f"P{int(k*100)}={v}" for k, v in q.items()))
        for lo, hi in [(0.0, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.85), (0.85, 0.9), (0.9, 0.95), (0.95, 1.01)]:
            n = int(((arr >= lo) & (arr < hi)).sum())
            if n:
                log(f"  相似度 [{lo:.2f}, {min(hi,1.0):.2f})：{n:,} 条")
    log(f"去重：比对 {compared:,} 次，判定重复 {dup_count:,} 条，保留 {len(df) - dup_count:,} 条")
    return df


# --------------------------------------------------------------------------------------
# 统计
# --------------------------------------------------------------------------------------
def completeness(df: pd.DataFrame, specs: list[tuple]) -> list[dict]:
    """specs: [(列名, 显示名, 判定函数或 None)]；判定函数返回 True 表示“有值”。"""
    rows = []
    total = len(df)
    for col, label, pred in specs:
        if col not in df.columns:
            continue
        if pred is None:
            series = df[col]
            ok = series.notna() & (series.astype(str).str.strip() != "")
        else:
            ok = df.apply(pred, axis=1)
        nonnull = int(ok.sum())
        rows.append({
            "字段": label, "有值条数": nonnull, "缺失条数": int(total - nonnull),
            "完整率(%)": round(nonnull / total * 100, 2) if total else 0.0,
        })
    return rows


CS_EXCLUDE = ("hardware", "nontech", "unclassified")


def build_stats(raw: pd.DataFrame, clean: pd.DataFrame, kept: pd.DataFrame) -> dict[str, pd.DataFrame]:
    stats: dict[str, pd.DataFrame] = {}
    keep_all = kept
    cs = kept[kept["is_cs_job"] == 1]
    four = cs[cs["job_family4"] != "其他"]

    overview = pd.DataFrame([
        ["原始记录数", len(raw), "读取的全部 JD 记录"],
        ["去重判定为重复的记录数", int((clean["is_duplicate"] == 1).sum()), "公司+归一标题+城市 分组内 JD 相似度达阈值"],
        ["清洗后保留记录数", len(keep_all), "keep=1，进入后续分析"],
        ["去重保留率(%)", round(len(keep_all) / len(raw) * 100, 2) if len(raw) else 0, "保留 / 原始"],
        ["计算机相关岗位数（is_cs_job=1）", len(cs), "排除 hardware、nontech、unclassified 后的分析主体"],
        ["四类核心岗位数（Agent/前端/后端/测试）", len(four), "四类对比的分析样本"],
        ["四类占计算机相关岗位比例(%)", round(len(four) / len(cs) * 100, 2) if len(cs) else 0, "分母为 is_cs_job=1"],
        ["覆盖公司数（清洗前）", raw["company_name"].nunique(), "按 company_name 去重"],
        ["覆盖公司数（清洗后）", keep_all["company_name"].nunique(), "按 company_name 去重"],
        ["有可解析发布日期的记录数（清洗前）", int(raw["date_valid"].sum()), ""],
        ["有可解析发布日期的记录数（清洗后）", int(keep_all["date_valid"].sum()), ""],
        ["城市可归并的记录数（清洗后）", int((keep_all["city"] != "缺失").sum()), ""],
        ["薪资已解析的记录数（清洗后）", int((keep_all["salary_flag"] == "已解析").sum()), "月薪区间可换算"],
        ["学历可判定的记录数（清洗后）", int(keep_all["edu_final"].notna().sum()), "结构化字段 + 正文兜底"],
        ["经验可判定的记录数（清洗后）", int(keep_all["exp_final"].notna().sum()), "结构化字段 + 正文兜底"],
    ], columns=["指标", "数值", "说明"])
    stats["总体对比"] = overview

    comp_before = pd.DataFrame(completeness(raw, [
        ("title", "岗位名称", None),
        ("locations_raw", "城市", None),
        ("published_at_clean", "发布时间", None),
        ("salary_raw", "薪资原文", lambda r: bool(str(r["salary_raw"] or "").strip())),
        ("edu_struct", "学历（结构化字段）", None),
        ("skills_cnt", "技能标签", lambda r: (r["skills_cnt"] or 0) > 0),
        ("full_jd", "JD 正文", None),
        ("requirements", "任职要求", None),
    ])).assign(阶段="清洗前")

    comp_after = pd.DataFrame(completeness(keep_all, [
        ("title", "岗位名称", None),
        ("city", "城市（已归并）", lambda r: r["city"] != "缺失"),
        ("pub_date", "发布时间（已清洗）", None),
        ("salary_raw", "薪资原文", lambda r: bool(str(r["salary_raw"] or "").strip())),
        ("salary_mid_month", "薪资可换算月薪", lambda r: r["salary_flag"] == "已解析"),
        ("edu_final", "学历（含正文兜底）", None),
        ("exp_final", "经验（含正文兜底）", None),
        ("full_jd", "JD 正文", None),
        ("job_family", "岗位分类", None),
    ])).assign(阶段="清洗后")

    stats["字段完整率对比"] = pd.concat([comp_before, comp_after], ignore_index=True)[
        ["阶段", "字段", "有值条数", "缺失条数", "完整率(%)"]
    ]

    fam = (keep_all.groupby(["job_family", "job_family4"]).size()
           .reset_index(name="记录数").sort_values("记录数", ascending=False))
    fam["占全库比例(%)"] = (fam["记录数"] / len(keep_all) * 100).round(2)
    fam["占计算机相关岗位比例(%)"] = fam.apply(
        lambda r: None if r["job_family"] in CS_EXCLUDE
        else (round(r["记录数"] / len(cs) * 100, 2) if len(cs) else None), axis=1)
    stats["岗位分类分布"] = fam

    f4 = (keep_all.groupby("job_family4").size().reset_index(name="记录数")
          .sort_values("记录数", ascending=False))
    f4["占全库比例(%)"] = (f4["记录数"] / len(keep_all) * 100).round(2)
    stats["四类口径分布"] = f4

    f4cs = (four.groupby("job_family4").size().reset_index(name="记录数")
            .sort_values("记录数", ascending=False))
    f4cs["占四类合计比例(%)"] = (f4cs["记录数"] / len(four) * 100).round(2) if len(four) else 0
    f4cs["占计算机相关岗位比例(%)"] = (f4cs["记录数"] / len(cs) * 100).round(2) if len(cs) else 0
    stats["四类岗位样本量"] = f4cs

    cross = pd.crosstab(kept["pub_year"].fillna("缺失"), kept["job_family4"])
    cross = cross.reset_index().rename(columns={"pub_year": "发布年份"})
    stats["年份×四类"] = cross

    year_src = (kept.groupby([kept["pub_year"].fillna("缺失"), "source_platform"]).size()
                .unstack(fill_value=0).reset_index().rename(columns={"pub_year": "发布年份"}))
    stats["年份×来源"] = year_src

    city = (kept.groupby(["city", "city_tier"]).size().reset_index(name="记录数")
            .sort_values("记录数", ascending=False))
    city["占比(%)"] = (city["记录数"] / len(kept) * 100).round(2)
    stats["城市分布"] = city

    sal = keep_all[keep_all["salary_flag"] == "已解析"]
    sal_stats = pd.DataFrame([
        ["薪资已解析条数", len(sal)],
        ["月薪中位数（元）", round(sal["salary_mid_month"].median(), 2) if len(sal) else None],
        ["月薪均值（元）", round(sal["salary_mid_month"].mean(), 2) if len(sal) else None],
        ["年薪中位数（万元）", round(sal["salary_annual_wan"].median(), 2) if len(sal) else None],
        ["面议条数", int((keep_all["salary_flag"] == "面议").sum())],
        ["异常占位/区间条数", int(keep_all["salary_flag"].isin(["异常占位", "异常区间"]).sum())],
        ["无法解析条数", int((keep_all["salary_flag"] == "无法解析").sum())],
        ["空值条数", int((keep_all["salary_flag"] == "空值").sum())],
    ], columns=["薪资指标", "数值"])
    stats["薪资解析情况"] = sal_stats

    return stats


# --------------------------------------------------------------------------------------
# 抽样核验
# --------------------------------------------------------------------------------------
def make_review_sample(kept: pd.DataFrame, per_class: int, seed: int) -> pd.DataFrame:
    rows = []
    for fam, grp in kept.groupby("job_family"):
        n = min(per_class, len(grp))
        if n == 0:
            continue
        sample = grp.sample(n=n, random_state=seed)
        for _, r in sample.iterrows():
            rows.append({
                "record_id": r["record_id"],
                "来源平台": r["source_platform"],
                "公司": r["company_name"],
                "岗位名称": r["title"],
                "城市": r["city"],
                "机器判定_细分": r["job_family"],
                "机器判定_四类": r["job_family4"],
                "判定依据": r["job_family_reason"],
                "置信度": r["classify_confidence"],
                "JD节选": (r["full_jd"] or "")[:180].replace("\n", " "),
                "人工复核_是否正确(是/否)": "",
                "人工复核_应属类别": "",
                "复核人": "",
                "备注": "",
            })
    return pd.DataFrame(rows)


def make_boundary_sample(df: pd.DataFrame, limit_per_type: int = 60) -> pd.DataFrame:
    """挑出容易出错的边界样本，供重点复核。"""
    rows = []

    def add(sub: pd.DataFrame, reason: str):
        for _, r in sub.head(limit_per_type).iterrows():
            rows.append({
                "可疑类型": reason,
                "record_id": r["record_id"],
                "公司": r["company_name"],
                "岗位名称": r["title"],
                "机器判定_细分": r["job_family"],
                "判定依据": r["job_family_reason"],
                "置信度": r["classify_confidence"],
                "JD节选": (r["full_jd"] or "")[:160].replace("\n", " "),
                "待确认点": "",
            })

    add(df[(df["classify_confidence"] == "low")], "标题与正文均无信号（未分类）")
    add(df[(df["job_family"] == "agent") & (~df["title"].str.contains("agent|智能体", case=False, na=False))],
        "正文兜底判为 Agent，但标题无 agent/智能体")
    add(df[(df["job_family"] == "hardware") & (df["title"].str.contains("测试|开发|软件|算法", na=False))],
        "判为硬件，但标题含测试/开发/软件/算法")
    add(df[(df["job_family"] == "backend") & (df["title"].str.contains("数字|IC|芯片|设计", na=False))],
        "判为后端，但标题含数字/IC/芯片/设计")
    add(df[(df["job_family"].isin(["frontend", "backend"])) & (df["classify_confidence"] == "medium")],
        "前端/后端为正文兜底判定")
    add(df[(df["job_family"] == "nontech") & (df["full_jd"].str.contains("python|java|sql|代码", case=False, na=False))],
        "判为非技术，但正文含编程词")
    add(df[(df["job_family"] == "unclassified")], "完全未分类")
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------------------
SKIP_DIRS = {".venv", "venv", "env", "node_modules", "__pycache__", ".git",
             ".idea", ".vscode", "site-packages", "fonts"}


def auto_find_dataset(start: Path, max_depth: int = 4) -> Path | None:
    """没传 --input 时，在附近目录里找含 jobs-*.jsonl.gz 的数据目录（通常是 data/main）。"""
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
            try:
                if next(d.glob("jobs-*.jsonl.gz"), None) is not None:
                    return d
            except OSError:
                pass
            if depth < max_depth:
                try:
                    subs = [x for x in sorted(d.iterdir())
                            if x.is_dir() and x.name not in SKIP_DIRS and not x.name.startswith(".")]
                except (PermissionError, OSError):
                    subs = []
                queue.extend((x, depth + 1) for x in subs)
    return None


def main() -> int:
    ap = argparse.ArgumentParser(
        description="JobResearchHub JD 清洗与岗位分类（不传 --input 会自动寻找数据目录）")
    ap.add_argument("--input", default=None,
                    help="数据集目录（含 jobs-*.jsonl.gz）或单个 jsonl.gz 文件；不填则自动在附近搜索")
    ap.add_argument("--outdir", default="output", help="输出目录，默认 ./output")
    ap.add_argument("--rules", default=str(Path(__file__).parent / "rules" / "job_family_rules.json"),
                    help="岗位分类规则 json 路径")
    ap.add_argument("--sim-threshold", type=float, default=0.85, help="JD 相似度去重阈值，默认 0.85")
    ap.add_argument("--no-dedup", action="store_true", help="跳过去重（只做字段清洗与分类）")
    ap.add_argument("--preview-rows", type=int, default=3000, help="可直接用 Excel 打开的预览 CSV 行数")
    ap.add_argument("--review-per-class", type=int, default=20, help="每类抽样复核条数")
    ap.add_argument("--seed", type=int, default=42, help="抽样随机种子")
    ap.add_argument("--gzip-full", action="store_true", default=True, help="全量 CSV 是否 gzip 压缩（默认压缩）")
    args = ap.parse_args()

    t0 = time.time()
    if args.input:
        input_path = Path(args.input).expanduser().resolve()
    else:
        found = auto_find_dataset(Path(__file__).resolve().parent)
        if found is None:
            print("[错误] 没传 --input，且在附近目录内没找到 jobs-*.jsonl.gz")
            print("       请把 JobResearchHub-main.zip 解压，然后显式指定：")
            print("       python clean_jobs.py --input <解压目录>/data/main --outdir ./output")
            return 1
        input_path = found
        print(f"[自动定位] 未指定 --input，已找到 {input_path}")

    if input_path.suffix.lower() == ".zip":
        print("[错误] --input 指向的是 zip 压缩包，脚本读不了。请先解压：")
        print("       然后指向解压出来的 data/main 目录")
        return 1

    outdir = Path(args.outdir).expanduser().resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    log = Log(outdir / "clean_log.txt")
    log(f"输入：{input_path}")
    log(f"输出：{outdir}")
    log(f"去重阈值：{args.sim_threshold}；去重开关：{'关闭' if args.no_dedup else '开启'}")

    rules_path = Path(args.rules).expanduser().resolve()
    rules = load_rules(rules_path)
    log(f"载入分类规则：{rules_path.name}（{len(rules['families'])} 个岗位族）")

    # ---- 读取 ----
    records = load_records(input_path, log)
    raw = pd.DataFrame(records)
    for col in ["title", "company_name", "locations", "full_jd", "requirements", "skills"]:
        if col not in raw.columns:
            raw[col] = None
    raw["skills_cnt"] = raw["skills"].apply(lambda x: len(x) if isinstance(x, list) else 0)

    # 来源字段先展开，后续去重与统计都要用
    def _src(x, key):
        return (x or {}).get(key) if isinstance(x, dict) else None

    raw["source_platform"] = raw["source"].apply(lambda x: _src(x, "platform"))
    raw["record_type"] = raw["source"].apply(lambda x: _src(x, "record_type"))
    raw["source_url"] = raw["source"].apply(lambda x: _src(x, "url"))

    # ---- 日期 ----
    parsed = raw["published_at"].apply(parse_date)
    raw["published_at_clean"] = [p[0] for p in parsed]
    raw["date_source"] = [p[1] for p in parsed]
    raw["date_note"] = [p[2] for p in parsed]
    raw["date_valid"] = raw["published_at_clean"].notna()
    log(f"日期清洗：有效 {int(raw['date_valid'].sum()):,} 条，"
        f"缺失 {int((~raw['date_valid']).sum()):,} 条（其中占位 {int((raw['date_source']=='placeholder').sum()):,}，"
        f"13位时间戳转换 {int((raw['date_source']=='epoch13').sum()):,}）")

    # ---- 城市 ----
    city_pairs = raw["locations"].apply(norm_city)
    raw["city"] = [c[0] for c in city_pairs]
    raw["locations_raw"] = [c[1] for c in city_pairs]
    raw["city_tier"] = raw["city"].apply(city_tier)
    log(f"城市归并：可归并 {int((raw['city'] != '缺失').sum()):,} 条，缺失 {int((raw['city'] == '缺失').sum()):,} 条")

    # ---- 薪资 ----
    salaries = [
        parse_salary((row.get("salary") or {}).get("display") if isinstance(row.get("salary"), dict) else None,
                     row.get("salary") if isinstance(row.get("salary"), dict) else None)
        for row in records
    ]
    sal_df = pd.DataFrame(salaries)
    raw["salary_raw"] = [((r.get("salary") or {}) or {}).get("display") for r in records]
    for col in sal_df.columns:
        raw[col] = sal_df[col]
    log(f"薪资解析：已解析 {int((raw['salary_flag']=='已解析').sum()):,} 条，"
        f"面议 {int((raw['salary_flag']=='面议').sum()):,}，异常 {int(raw['salary_flag'].isin(['异常占位','异常区间']).sum()):,}")

    # ---- 学历 / 经验 ----
    raw["edu_struct"] = raw["education"].apply(
        lambda x: (x or {}).get("display") if isinstance(x, dict) else None)
    raw["edu_struct"] = raw["edu_struct"].replace({"": None})
    jd_text = (raw["requirements"].fillna("") + "\n" + raw["full_jd"].fillna(""))
    raw["edu_text"] = jd_text.apply(extract_edu)
    raw["edu_final"] = raw["edu_struct"].fillna(raw["edu_text"])
    raw["exp_final"] = raw["experience"].fillna(jd_text.apply(extract_exp))
    raw["exp_final"] = raw["exp_final"].replace({"": None})

    # ---- 招聘类型 ----
    raw["recruit_type"] = [
        norm_recruit_type(r.get("recruitment_type"), str(r.get("title") or ""), str(r.get("full_jd") or ""))
        for r in records
    ]

    # ---- 标题归一 + 分类 ----
    raw["title_norm"] = raw["title"].apply(norm_title)
    classified = [classify(t, j, rules) for t, j in zip(raw["title"], raw["full_jd"])]
    raw["job_family"] = [c[0] for c in classified]
    raw["job_family4"] = [c[1] for c in classified]
    raw["job_family_reason"] = [c[2] for c in classified]
    raw["classify_confidence"] = [c[3] for c in classified]
    raw["jd_len"] = raw["full_jd"].fillna("").str.len()
    raw["is_cs_job"] = (~raw["job_family"].isin(["hardware", "nontech", "unclassified"])).astype(int)
    log("岗位分类完成：" + ", ".join(
        f"{k}={v:,}" for k, v in raw["job_family4"].value_counts().items()))

    # ---- 去重 ----
    if args.no_dedup:
        raw["keep"] = 1
        raw["is_duplicate"] = 0
        raw["dup_group_id"] = ""
        raw["dup_of_record"] = ""
        raw["dup_similarity"] = None
        clean = raw.copy()
    else:
        clean = deduplicate(raw, args.sim_threshold, log)

    clean["pub_date"] = clean["published_at_clean"]
    clean["pub_year"] = clean["pub_date"].str[:4]
    clean["pub_month"] = clean["pub_date"].str[:7]
    kept = clean[clean["keep"] == 1].copy()

    # ---- 输出 ----
    out_cols = [
        "record_id", "source_platform", "record_type", "company_name", "title", "title_norm",
        "city", "city_tier", "locations_raw",
        "pub_date", "pub_year", "pub_month", "date_valid", "date_source", "date_note",
        "salary_raw", "salary_min_month", "salary_max_month", "salary_mid_month",
        "salary_months", "salary_annual_wan", "salary_unit", "salary_flag",
        "edu_struct", "edu_text", "edu_final", "exp_final", "recruit_type",
        "job_family", "job_family4", "is_cs_job", "job_family_reason", "classify_confidence",
        "dup_group_id", "is_duplicate", "dup_of_record", "dup_similarity", "keep",
        "jd_len", "full_jd", "source_url",
    ]
    clean["pub_date"] = clean["published_at_clean"]
    clean["pub_year"] = clean["pub_date"].str[:4]
    clean["pub_month"] = clean["pub_date"].str[:7]
    clean["source_platform"] = clean["source"].apply(
        lambda x: (x or {}).get("platform") if isinstance(x, dict) else None)
    clean["record_type"] = clean["source"].apply(
        lambda x: (x or {}).get("record_type") if isinstance(x, dict) else None)
    clean["source_url"] = clean["source"].apply(
        lambda x: (x or {}).get("url") if isinstance(x, dict) else None)
    for col in out_cols:
        if col not in clean.columns:
            clean[col] = None
    out_df = clean[out_cols]

    full_csv = outdir / "clean_jobs.csv.gz"
    out_df.to_csv(full_csv, index=False, encoding="utf-8-sig", compression="gzip")
    log(f"输出全量清洗结果：{full_csv.name}（{len(out_df):,} 行）")

    preview = out_df.drop(columns=["full_jd"]).head(args.preview_rows)
    preview_csv = outdir / f"clean_jobs_预览{len(preview)}条.csv"
    preview.to_csv(preview_csv, index=False, encoding="utf-8-sig")
    log(f"输出预览文件：{preview_csv.name}（{len(preview):,} 行，不含 JD 正文）")

    kept_out = out_df[out_df["keep"] == 1]
    analysis_csv = outdir / "clean_jobs_去重后.csv.gz"
    kept_out.drop(columns=["full_jd"]).to_csv(analysis_csv, index=False, encoding="utf-8-sig", compression="gzip")
    log(f"输出去重后数据集：{analysis_csv.name}（{len(kept_out):,} 行，不含 JD 正文）")

    # ---- 统计 ----
    stats = build_stats(raw, clean, kept)
    with pd.ExcelWriter(outdir / "清洗前后统计.xlsx", engine="openpyxl") as writer:
        for name, df in stats.items():
            df.to_excel(writer, sheet_name=name[:31], index=False)
    for name, df in stats.items():
        df.to_csv(outdir / f"统计_{name}.csv", index=False, encoding="utf-8-sig")
    log(f"输出统计表：清洗前后统计.xlsx（{len(stats)} 个子表）")

    # ---- 抽样核验 ----
    review = make_review_sample(kept, args.review_per_class, args.seed)
    review.to_csv(outdir / "分类抽样核验记录.csv", index=False, encoding="utf-8-sig")
    log(f"输出抽样核验记录：{len(review):,} 条（每类 {args.review_per_class} 条）")

    boundary = make_boundary_sample(kept if not args.no_dedup else clean)
    boundary.to_csv(outdir / "分类边界可疑样本.csv", index=False, encoding="utf-8-sig")
    log(f"输出边界可疑样本：{len(boundary):,} 条")

    # ---- 规则表 ----
    rule_rows = []
    for key in rules["priority"]:
        fam = rules["families"][key]
        rule_rows.append({
            "优先级": rules["priority"].index(key) + 1,
            "岗位族代码": key,
            "岗位族名称": fam["label"],
            "四类口径归属": fam.get("family4", "其他"),
            "标题关键词（命中即判）": "、".join(fam.get("title_kw", [])),
            "正文兜底关键词": "、".join(fam.get("jd_kw", [])),
            "判定说明": fam.get("note", ""),
        })
    pd.DataFrame(rule_rows).to_csv(outdir / "岗位分类规则表.csv", index=False, encoding="utf-8-sig")
    log("输出岗位分类规则表.csv")

    # ---- 日志 ----
    log(f"总耗时 {time.time() - t0:.1f} 秒")
    log.dump()
    print("\n完成。输出目录：", outdir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
