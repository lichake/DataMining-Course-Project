# -*- coding: utf-8 -*-
"""
阶段 3 · 岗位数量与时间趋势分析 —— 统计计算脚本

输入：阶段 2 输出的 clean_jobs_去重后.csv.gz
输出：output/ 下的统计表（CSV）与 stats.json（供绘图脚本使用）

运行：
    python stage3_analyze.py --input ../stage2_清洗与分类/output/clean_jobs_去重后.csv.gz --outdir ./output

口径说明（写进汇报时必须保留）：
    1. 主口径 = 计算机相关岗位（is_cs_job=1），分母 30,460；
    2. 四类岗位 = Agent / 前端 / 后端 / 测试，合计 7,674，只占计算机岗 25.2%，
       其余为算法、数据、运维、安全、嵌入式、其他技术岗，不能把四类当全部；
    3. 全库 70,742 含非技术岗（27,305）、硬件岗（7,932）、未分类（5,045），做趋势分析时需单列。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------- 常量

# 数据采集截止日（阶段 1 已确认：2026-07-29 ~ 2026-08-18）
DEFAULT_COLLECT_END = "2026-08-18"

# 类别中文名
FAMILY_CN = {
    "nontech": "非技术职能",
    "other_tech": "其他技术岗",
    "hardware": "硬件/制造",
    "algorithm": "算法",
    "unclassified": "未分类",
    "backend": "后端开发",
    "embedded": "嵌入式",
    "test": "测试",
    "agent": "Agent/智能体",
    "frontend": "前端开发",
    "data": "数据",
    "security": "安全",
    "ops": "运维",
}

FOUR = ["agent", "frontend", "backend", "test"]
FOUR_CN = {"agent": "Agent", "frontend": "前端", "backend": "后端", "test": "测试"}

# 学位档（顺序即展示顺序）
EDU_ORDER = ["大专及以下", "本科", "硕士", "博士", "学历不限", "未标注"]

# 经验档
EXP_ORDER = ["应届/在校", "1年以内", "1-3年", "3-5年", "5-10年", "10年以上", "经验不限", "未标注"]

# 城市分级（第一财经 2024 中国城市分级，节选）
TIER1 = {"北京", "上海", "广州", "深圳"}
TIER_NEW1 = {"成都", "杭州", "重庆", "西安", "苏州", "武汉", "天津", "南京", "郑州",
             "长沙", "东莞", "佛山", "宁波", "青岛", "合肥"}
TIER2 = {"昆明", "沈阳", "无锡", "厦门", "福州", "温州", "金华", "哈尔滨", "大连",
         "贵阳", "南宁", "泉州", "石家庄", "长春", "南昌", "惠州", "常州", "嘉兴",
         "徐州", "南通", "太原", "保定", "珠海", "中山", "兰州", "临沂", "潍坊",
         "烟台", "绍兴"}

# 省级行政区（用于从城市串里剥掉省名）
PROVINCES = [
    "黑龙江省", "内蒙古自治区", "新疆维吾尔自治区", "广西壮族自治区", "宁夏回族自治区",
    "西藏自治区", "香港特别行政区", "澳门特别行政区",
    "内蒙古", "新疆维吾尔", "广西壮族", "宁夏回族", "新疆", "广西", "宁夏", "西藏",
    "河北省", "山西省", "辽宁省", "吉林省", "江苏省", "浙江省", "安徽省", "福建省",
    "江西省", "山东省", "河南省", "湖北省", "湖南省", "广东省", "海南省", "四川省",
    "贵州省", "云南省", "陕西省", "甘肃省", "青海省", "台湾省",
]
MUNICIPALITIES = {"北京市": "北京", "上海市": "上海", "天津市": "天津", "重庆市": "重庆"}

# 无法定位到具体城市的写法
NON_CITY = {"缺失", "", "中国", "全国", "全部地区", "远程", "不限", "nan", "None"}

# 英文城市名 → 中文
EN_CITY = {
    "Shanghai": "上海", "Beijing": "北京", "Shenzhen": "深圳", "Guangzhou": "广州",
    "Hangzhou": "杭州", "Zhongshan": "中山", "Singapore": "新加坡",
}

# 城市名尾部要剥离的后缀
CITY_SUFFIX = ["总部", "分部", "分公司", "办事处", "基地", "园区", "研究院"]


# ---------------------------------------------------------------- 工具函数

def log(msg: str) -> None:
    print(msg, flush=True)


def normalize_city(raw) -> tuple[str, str]:
    """城市名二次归并（对阶段 2 的补充修正）。

    返回 (规范城市名, 归并说明)。无法定位时城市名为「未指明」。
    """
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return "未指明", "空值"
    s = str(raw).strip()
    if s in NON_CITY or s.lower() in NON_CITY:
        return "未指明", "非具体城市写法"

    # 英文城市
    if s in EN_CITY:
        return EN_CITY[s], "英文名映射"
    if re.fullmatch(r"[A-Za-z\s\-\.]+", s):
        return "境外/未指明", "非中文城市名"

    # 直辖市全称
    if s in MUNICIPALITIES:
        return MUNICIPALITIES[s], "直辖市全称去后缀"

    # 剥掉尾部机构后缀
    for suf in CITY_SUFFIX:
        if s.endswith(suf) and len(s) > len(suf):
            s = s[: -len(suf)]
            break

    # 剥掉省名
    for p in PROVINCES:
        if s.startswith(p) and len(s) > len(p):
            s = s[len(p):]
            break
        if s == p:
            return f"{p}（仅到省级）", "仅到省级"

    # 「杭州市桐庐县」「湖州（安吉）」→ 取第一个「市」之前
    m = re.match(r"^(.+?市)", s)
    if m:
        s = m.group(1)
    s = re.sub(r"[（(].*?[)）]", "", s)          # 去括号补充
    s = re.sub(r"(市|县|区|新区)$", "", s)        # 去行政后缀
    s = s.strip()
    if not s:
        return "未指明", "清洗后为空"
    return s, "已归并"


def city_tier(city: str) -> str:
    if city in ("未指明", "境外/未指明"):
        return "未指明"
    if city in TIER1:
        return "一线"
    if city in TIER_NEW1:
        return "新一线"
    if city in TIER2:
        return "二线"
    if city.endswith("（仅到省级）"):
        return "仅到省级"
    return "三线及以下"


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
    if "大专" in s or "专科" in s or "高职" in s:
        return "大专及以下"
    if "高中" in s or "中专" in s or "初中" in s:
        return "大专及以下"
    return "未标注"


def parse_exp_years(v):
    """从经验文本里解析最低年限，返回 int 或 None。"""
    if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() in ("", "nan", "None"):
        return None
    s = str(v).strip()
    if "应届" in s or "在校" in s or "毕业生" in s:
        return -1                      # 特殊值：应届
    if "不限" in s or "无经验" in s and "年以上" not in s:
        return -2                      # 特殊值：经验不限
    nums = [int(n) for n in re.findall(r"\d+", s)]
    nums = [n for n in nums if n <= 40]      # 过滤掉年份误写（如 1-2025年）
    if not nums:
        return None
    lo = min(nums)
    if "以内" in s:
        return 0
    return lo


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


def pct(a, b) -> float:
    return round(a / b * 100, 2) if b else 0.0


def chi2_p(a: pd.Series, b: pd.Series) -> float | None:
    """两列离散变量的卡方独立性检验 p 值。"""
    try:
        from scipy.stats import chi2_contingency
        tab = pd.crosstab(a, b)
        tab = tab.loc[tab.sum(axis=1) > 0, tab.sum(axis=0) > 0]
        if tab.shape[0] < 2 or tab.shape[1] < 2:
            return None
        _, p, _, _ = chi2_contingency(tab)
        return float(p)
    except Exception:
        return None


# ---------------------------------------------------------------- 主流程

INPUT_NAME = "clean_jobs_去重后.csv.gz"
SKIP_DIRS = {".venv", "venv", "env", "node_modules", "__pycache__", ".git",
             ".idea", ".vscode", "site-packages", "fonts"}


def auto_input(start: Path, max_depth: int = 3) -> Path | None:
    """没传 --input 时，从脚本所在目录向上、以及兄弟目录里找阶段 2 的产物。"""
    start = start.resolve()
    roots = [start, start.parent, start.parent.parent]
    seen: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        queue = [(root, 0)]
        while queue:
            d, depth = queue.pop(0)
            if d in seen:
                continue
            seen.append(d)
            cand = d / INPUT_NAME
            if cand.is_file() and cand.stat().st_size > 1_000_000:   # 空文件/占位不算
                return cand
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
        description="阶段 3 岗位数量与时间趋势统计（不传 --input 会自动寻找阶段 2 的输出）")
    ap.add_argument("--input", default=None,
                    help=f"阶段 2 输出的 {INPUT_NAME}；不填则自动在附近目录搜索")
    ap.add_argument("--outdir", default="./output", help="输出目录")
    ap.add_argument("--collect-end", default=DEFAULT_COLLECT_END, help="数据采集截止日 YYYY-MM-DD")
    args = ap.parse_args()

    if args.input:
        inp = Path(args.input)
    else:
        found = auto_input(Path(__file__).resolve().parent)
        if found is None:
            log("[错误] 没传 --input，且在附近 3 层目录内没找到 " + INPUT_NAME)
            log("       请先跑阶段 2 生成它，或显式指定路径：")
            log("       python stage3_analyze.py --input <阶段2输出目录>/" + INPUT_NAME)
            return 1
        inp = found
        log(f"[自动定位] 未指定 --input，已找到 {inp}")

    if not inp.exists():
        log(f"[错误] 找不到输入文件：{inp}")
        log("       请确认路径，或用 阶段2 的 clean_jobs.py 重新生成")
        return 1
    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)
    collect_end = pd.Timestamp(args.collect_end)

    log(f"[1/6] 读取 {inp}")
    df = pd.read_csv(inp, low_memory=False)
    log(f"      共 {len(df):,} 条 × {df.shape[1]} 列")

    # ---- 基础字段
    df["pub_dt"] = pd.to_datetime(df["pub_date"], errors="coerce")
    df["age_days"] = (collect_end - df["pub_dt"]).dt.days
    df["city2"], df["city_note"] = zip(*df["city"].map(normalize_city))
    df["tier2"] = df["city2"].map(city_tier)
    df["edu2"] = df["edu_final"].map(norm_edu)
    df["exp2"] = df["exp_final"].map(exp_bucket)
    df["fam_cn"] = df["job_family"].map(FAMILY_CN).fillna(df["job_family"])

    total = len(df)
    cs = df[df["is_cs_job"] == 1].copy()
    four = cs[cs["job_family4"].isin(FOUR_CN.values())].copy()
    n_cs, n_four = len(cs), len(four)
    log(f"      全库 {total:,} / 计算机岗 {n_cs:,} / 四类 {n_four:,}")

    tables: dict[str, pd.DataFrame] = {}

    # ---------------------------------------------------------- 表1 总体规模
    log("[2/6] 表1-表3 岗位数量")
    t1 = pd.DataFrame([
        ["原始抓取记录数", 74655, "阶段 2 清洗前的全量 JD 记录"],
        ["去重后保留记录数", total, "公司+归一标题+城市分组内 JD 相似度 <0.85，视为不同岗位"],
        ["覆盖公司数", df["company_name"].nunique(), "按 company_name 去重"],
        ["计算机相关岗位数", n_cs, "is_cs_job=1，剔除硬件/制造、非技术职能、未分类"],
        ["四类重点岗位数", n_four, "Agent + 前端 + 后端 + 测试，占计算机岗 " + f"{pct(n_four, n_cs)}%"],
        ["有可解析发布日期的记录数", int(df["pub_dt"].notna().sum()),
         "占全库 " + f"{pct(int(df['pub_dt'].notna().sum()), total)}%，时间类分析的分母"],
        ["采集截止日", args.collect_end, "采集区间 2026-07-29 ~ 2026-08-18 的单次快照"],
        ["发布日期跨度", f"{df['pub_dt'].min():%Y-%m-%d} ~ {df['pub_dt'].max():%Y-%m-%d}",
         "最早一条为极端长尾，主体集中在近两年"],
    ], columns=["指标", "数值", "口径说明"])
    tables["表1_岗位数量总览"] = t1

    # ---------------------------------------------------------- 表2 岗位类别
    fam = (df.groupby(["job_family", "fam_cn"]).size().reset_index(name="记录数")
           .sort_values("记录数", ascending=False))
    fam["是否计算机岗"] = fam["job_family"].map(lambda k: "是" if k in set(cs["job_family"]) else "否")
    fam["占全库%"] = fam["记录数"].map(lambda n: pct(n, total))
    fam["占计算机岗%"] = fam.apply(
        lambda r: pct(r["记录数"], n_cs) if r["是否计算机岗"] == "是" else None, axis=1)
    fam["占四类%"] = fam["job_family"].map(
        lambda k: pct(int((four["job_family"] == k).sum()), n_four) if k in FOUR else None)
    fam = fam.rename(columns={"job_family": "类别代码", "fam_cn": "岗位类别"})
    tables["表2_岗位类别分布"] = fam

    # ---------------------------------------------------------- 表3 四类对比
    rows = []
    for k in FOUR:
        s = four[four["job_family4"] == FOUR_CN[k]]
        sal = s[s["salary_flag"] == "已解析"]["salary_mid_month"]
        rows.append({
            "岗位类别": FOUR_CN[k],
            "记录数": len(s),
            "占计算机岗%": pct(len(s), n_cs),
            "占四类%": pct(len(s), n_four),
            "平均JD字数": int(s["jd_len"].mean()) if len(s) else 0,
            "_sal": sal.median() if len(sal) else np.nan,
            "薪资中位数(元/月)": round(sal.median(), 0) if len(sal) else None,
            "薪资有效样本": int(len(sal)),
            "一线城市占比%": pct(int((s["tier2"] == "一线").sum()), int((s["tier2"] != "未指明").sum())),
            "本科及以上占比%": pct(int(s["edu2"].isin(["本科", "硕士", "博士"]).sum()),
                              int(s["edu2"].ne("未标注").sum())),
            "实习岗占比%": pct(int((s["recruit_type"] == "实习").sum()), len(s)),
            "有发布日期占比%": pct(int(s["pub_dt"].notna().sum()), len(s)),
        })
    t3 = pd.DataFrame(rows)
    t3 = t3[["岗位类别", "记录数", "占计算机岗%", "占四类%", "薪资中位数(元/月)", "薪资有效样本",
             "一线城市占比%", "本科及以上占比%", "实习岗占比%", "平均JD字数", "有发布日期占比%"]]
    tables["表3_四类岗位对比"] = t3

    # ---------------------------------------------------------- 表4 年度趋势
    log("[3/6] 表4-表6 时间趋势")
    def year_block(frame: pd.DataFrame, label: str) -> pd.DataFrame:
        yrs = [2021, 2022, 2023, 2024, 2025, 2026]
        rec = []
        for y in yrs:
            sub = frame[frame["pub_dt"].dt.year == y]
            h1 = sub[sub["pub_dt"].dt.month <= 8]
            rec.append({
                "年份": str(y),
                "记录数": len(sub),
                "占该口径有日期记录%": pct(len(sub), int(frame["pub_dt"].notna().sum())),
                "1-8月记录数（同月可比）": len(h1),
                "有日期记录数": len(sub),
            })
        rec.append({
            "年份": "时间缺失",
            "记录数": int(frame["pub_dt"].isna().sum()),
            "占该口径有日期记录%": None,
            "1-8月记录数（同月可比）": None,
            "有日期记录数": 0,
        })
        rec.append({
            "年份": "合计",
            "记录数": len(frame),
            "占该口径有日期记录%": 100.0 if len(frame) else 0,
            "1-8月记录数（同月可比）": None,
            "有日期记录数": int(frame["pub_dt"].notna().sum()),
        })
        out_df = pd.DataFrame(rec)
        out_df.insert(0, "统计口径", label)
        return out_df

    t4 = pd.concat([year_block(df, f"全库（{total:,} 条）"),
                    year_block(cs, f"计算机相关岗位（{n_cs:,} 条）")], ignore_index=True)
    tables["表4_年度趋势"] = t4

    # ---------------------------------------------------------- 表5 年度×四类
    f4d = four[four["pub_dt"].notna()].copy()
    f4d["年份"] = f4d["pub_dt"].dt.year.astype(str)
    cnt = pd.crosstab(f4d["年份"], f4d["job_family4"])
    cnt = cnt.reindex(columns=[FOUR_CN[k] for k in FOUR]).fillna(0).astype(int)
    cnt = cnt.loc[[y for y in ["2023", "2024", "2025", "2026"] if y in cnt.index]]
    cnt["合计"] = cnt.sum(axis=1)
    share = (cnt.drop(columns="合计").div(cnt["合计"], axis=0) * 100).round(2)
    t5 = cnt.reset_index().rename(columns={"年份": "发布年份"})
    for col in share.columns:
        t5[f"{col}占比%"] = share[col].values
    t5.insert(1, "占该年四类样本%", t5["合计"].map(lambda n: pct(n, int(cnt["合计"].sum()))))
    tables["表5_年度×四类"] = t5

    # ---------------------------------------------------------- 表6 月度序列
    mon = (cs[cs["pub_dt"].notna()]
           .groupby(cs["pub_dt"].dt.to_period("M").astype(str))
           .agg(记录数=("record_id", "count")))
    mon.index.name = "月份"
    mon = mon.loc[[i for i in mon.index if i >= "2024-01"]].reset_index()
    src = (cs[cs["pub_dt"].notna()]
           .groupby([cs["pub_dt"].dt.to_period("M").astype(str), "source_platform"])
           .size().unstack(fill_value=0))
    src = src.loc[[i for i in src.index if i >= "2024-01"]].reset_index()
    src.columns = ["月份"] + [f"来源_{c}" for c in src.columns[1:]]
    t6 = mon.merge(src, on="月份", how="left")
    t6["是否完整月"] = t6["月份"].map(lambda m: "否（仅至 08-18）" if m == "2026-08" else "是")
    t6["环比%"] = t6["记录数"].pct_change().mul(100).round(2)
    tables["表6_月度序列"] = t6

    # ---------------------------------------------------------- 表7 学历
    log("[4/6] 表7-表8 学历与经验")
    def dist_table(col: str, order: list[str], label: str) -> pd.DataFrame:
        rows = []
        base_cs = cs[col].ne("未标注").sum()
        for v in order:
            n_cs_v = int((cs[col] == v).sum())
            rec = {"学历/经验要求" if col == "edu2" else "经验要求": v,
                   "计算机岗记录数": n_cs_v,
                   "占计算机岗%": pct(n_cs_v, len(cs)),
                   "占可判定样本%": pct(n_cs_v, base_cs) if v != "未标注" else None}
            for k in FOUR:
                sub = four[four["job_family4"] == FOUR_CN[k]]
                base = sub[col].ne("未标注").sum()
                n = int((sub[col] == v).sum())
                rec[f"{FOUR_CN[k]}记录数"] = n
                rec[f"{FOUR_CN[k]}占可判定%"] = pct(n, base) if v != "未标注" else None
            rows.append(rec)
        t = pd.DataFrame(rows)
        t.loc[len(t)] = [f"合计（可判定 {base_cs:,} 条）", base_cs, pct(base_cs, len(cs)), 100.0] + \
                        [None] * (len(t.columns) - 4)
        return t

    edu_t = dist_table("edu2", EDU_ORDER, "学历")
    exp_t = dist_table("exp2", EXP_ORDER, "经验")
    # 补充：卡方检验（四类之间的结构差异是否显著）
    p_edu = chi2_p(four[four["edu2"] != "未标注"]["job_family4"],
                   four[four["edu2"] != "未标注"]["edu2"])
    p_exp = chi2_p(four[four["exp2"] != "未标注"]["job_family4"],
                   four[four["exp2"] != "未标注"]["exp2"])
    tables["表7_学历分布"] = edu_t
    tables["表8_经验分布"] = exp_t

    # 学历×城市层级 交叉（补充洞察）
    ct = pd.crosstab(cs["tier2"], cs["edu2"])
    ct = ct.reindex(index=["一线", "新一线", "二线", "三线及以下", "仅到省级", "未指明"],
                    columns=EDU_ORDER, fill_value=0)
    tables["表7b_城市层级×学历"] = ct.reset_index().rename(columns={"tier2": "城市层级"})

    # ---------------------------------------------------------- 表9 城市
    log("[5/6] 表9-表10 城市与时间质量")
    city_cnt = cs[cs["city2"].ne("未指明")]["city2"].value_counts()
    t9 = city_cnt.head(20).reset_index()
    t9.columns = ["城市", "记录数"]
    t9["占计算机岗%"] = t9["记录数"].map(lambda n: pct(n, n_cs))
    t9["占可定位城市%"] = t9["记录数"].map(lambda n: pct(n, int(cs["city2"].ne("未指明").sum())))
    t9["城市层级"] = t9["城市"].map(city_tier)
    t9.insert(0, "排名", range(1, len(t9) + 1))
    tables["表9_城市Top20"] = t9

    tier = (cs.groupby("tier2").size().reset_index(name="记录数")
            .rename(columns={"tier2": "城市层级"}))
    tier["占计算机岗%"] = tier["记录数"].map(lambda n: pct(n, n_cs))
    order = ["一线", "新一线", "二线", "三线及以下", "仅到省级", "未指明"]
    tier["_o"] = tier["城市层级"].map(lambda x: order.index(x) if x in order else 99)
    tier = tier.sort_values("_o").drop(columns="_o")
    tier.loc[len(tier)] = ["合计", len(cs), 100.0]
    tables["表9b_城市层级"] = tier

    # 城市归并修正记录
    fixed = df[df["city_note"].isin(["已归并"]) & df["city"].astype(str).ne(df["city2"])]
    sample_fix = (fixed[["city", "city2"]].drop_duplicates().head(30)
                  .rename(columns={"city": "原始城市串", "city2": "归并后"}))
    tables["表9c_城市归并修正示例"] = sample_fix

    # ---------------------------------------------------------- 表10 发布时长诊断
    ag = cs.dropna(subset=["age_days"]).copy()
    bins = list(range(0, 721, 30))          # 24 个 30 天区间 + 一个「720 天以上」
    ag["bin"] = pd.cut(ag["age_days"], bins=bins + [99999], right=False,
                       labels=[f"{b}-{b+30}天" for b in bins[:-1]] + ["720天以上"])
    dg = ag.groupby("bin", observed=False).size().reset_index(name="记录数")
    dg["占比%"] = dg["记录数"].map(lambda n: pct(n, len(ag)))
    dg["累计占比%"] = dg["占比%"].cumsum().round(2)
    tables["表10_发布时长分布"] = dg

    # 半衰期估算：用 0-360 天的分箱做对数线性拟合
    fit = dg[dg["bin"].isin([f"{b}-{b+30}天" for b in range(30, 361, 30)])].copy()
    fit["x"] = np.arange(30, 361, 30)
    fit = fit[fit["记录数"] > 0]
    try:
        slope, intercept = np.polyfit(fit["x"], np.log(fit["记录数"]), 1)
        half_life = float(np.log(2) / (-slope)) if slope < 0 else None
    except Exception:
        slope, half_life = None, None

    over365 = int((ag["age_days"] > 365).sum())
    quality = pd.DataFrame([
        ["有可解析发布日期的计算机岗记录", len(ag), f"占计算机岗 {pct(len(ag), n_cs)}%"],
        ["发布日期中位数距今", f"{int(ag['age_days'].median())} 天", "距今 = 采集日 - 发布日"],
        ["发布日期均值距今", f"{ag['age_days'].mean():.0f} 天", "长尾拉高均值"],
        ["发布超过 365 天的记录", over365, f"占可定位记录 {pct(over365, len(ag))}%"],
        ["发布超过 730 天的记录", int((ag["age_days"] > 730).sum()),
         f"占可定位记录 {pct(int((ag['age_days'] > 730).sum()), len(ag))}%"],
        ["存量衰减半衰期（经验估算）",
         f"{half_life:.0f} 天" if half_life else "无法拟合",
         "按 30-360 天分箱做指数拟合，仅用于说明偏差方向"],
        ["2026 年 8 月记录数", int((cs["pub_dt"].dt.to_period("M").astype(str) == "2026-08").sum()),
         "采集截至 08-18，该月不完整，作趋势时须剔除或标注"],
    ], columns=["时间质量指标", "数值", "说明"])
    tables["表10b_时间质量诊断"] = quality

    # ---------------------------------------------------------- 写出 CSV
    log("[6/6] 写出统计表")
    for name, t in tables.items():
        p = out / f"{name}.csv"
        t.to_csv(p, index=False, encoding="utf-8-sig")
        log(f"      {p.name}  ({len(t)} 行)")

    meta = {
        "total": total,
        "n_cs": n_cs,
        "n_four": n_four,
        "n_company": int(df["company_name"].nunique()),
        "collect_end": args.collect_end,
        "date_cover_all": pct(int(df["pub_dt"].notna().sum()), total),
        "date_cover_cs": pct(len(ag), n_cs),
        "half_life_days": round(half_life, 1) if half_life else None,
        "p_edu": p_edu,
        "p_exp": p_exp,
        "four_counts": {FOUR_CN[k]: int((four["job_family4"] == FOUR_CN[k]).sum()) for k in FOUR},
        "edu_dist": {k: int((cs["edu2"] == k).sum()) for k in EDU_ORDER},
        "exp_dist": {k: int((cs["exp2"] == k).sum()) for k in EXP_ORDER},
        "tier_dist": {k: int(v) for k, v in cs["tier2"].value_counts().items()},
    }
    (out / "stats.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"      stats.json")

    # 供绘图使用的中间数据
    plot_dir = out / "_plotdata"
    plot_dir.mkdir(exist_ok=True)
    dg.to_csv(plot_dir / "age_bins.csv", index=False, encoding="utf-8-sig")
    t6.to_csv(plot_dir / "monthly.csv", index=False, encoding="utf-8-sig")
    fam.to_csv(plot_dir / "family.csv", index=False, encoding="utf-8-sig")
    ct.reset_index().to_csv(plot_dir / "tier_edu.csv", index=False, encoding="utf-8-sig")
    log("\n完成。统计表已写入 " + str(out.resolve()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
