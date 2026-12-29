#!/usr/bin/env python3
"""Build competition-oriented job and company recommendations from the analysis dataset."""

from __future__ import annotations

import argparse
import gzip
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = PROJECT_ROOT / "analysis" / ".work" / "competition_preferred_jobs.json"
DEFAULT_DATASET = PROJECT_ROOT / "data" / "main"
DEFAULT_OUTPUT = PROJECT_ROOT / "analysis" / "competition_recommendations.md"


FAMILY_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    (
        "机器人/具身智能与控制",
        ("机器人", "具身智能", "运动控制", "控制算法", "机械臂", "ros", "slam", "导航", "规划"),
    ),
    (
        "自动驾驶/无人系统",
        ("自动驾驶", "智能驾驶", "无人驾驶", "无人车", "智驾", "车路协同", "adas", "v2x"),
    ),
    (
        "AI/算法/计算机视觉",
        ("算法", "机器学习", "深度学习", "计算机视觉", "视觉", "感知", "大模型", "nlp", "推荐", "搜索"),
    ),
    (
        "嵌入式/硬件/芯片",
        ("嵌入式", "硬件", "芯片", "半导体", "fpga", "mcu", "电路", "电子", "驱动", "固件", "电源", "射频"),
    ),
    (
        "机械/结构/制造",
        ("机械", "结构工程", "结构设计", "机电", "工艺", "制造", "设备工程", "工业自动化", "模具"),
    ),
    (
        "数据/量化/商业分析",
        ("数据分析", "数据科学", "数据开发", "量化", "风控", "商业分析", "统计"),
    ),
    (
        "软件开发/平台工程",
        ("软件", "后端", "前端", "服务端", "客户端", "开发工程师", "测试开发", "devops", "云计算", "java", "python", "c++", "go"),
    ),
    (
        "产品/设计/运营",
        ("产品经理", "产品设计", "工业设计", "交互设计", "用户研究", "运营", "营销", "市场"),
    ),
    (
        "生物/医疗/化学",
        ("生物", "医疗", "医药", "临床", "药物", "化学", "医学"),
    ),
]

GENERIC_PREFIX = "未注明名称的"
NON_ACTIONABLE_CATEGORIES = {
    "未注明来源的奖项/获奖（可能非竞赛）",
}


def clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def norm(value: Any) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", clean(value).lower())


def md_cell(value: Any) -> str:
    return clean(value).replace("|", "/").replace("\n", " ") or "-"


def display_source_path(path: Path) -> str:
    """Keep generated reports portable instead of embedding local absolute paths."""
    try:
        return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def deduplicate_analysis_jobs(jobs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Merge repeated classified records while preserving all categories."""
    groups: dict[str, dict[str, Any]] = {}
    for job in jobs:
        key = "|".join(
            [
                norm(job.get("company_name")),
                norm(job.get("title")),
                norm(job.get("requirements_text")),
            ]
        )
        existing = groups.get(key)
        if existing is None:
            existing = dict(job)
            existing["competition_categories"] = list(job.get("competition_categories", []))
            groups[key] = existing
            continue
        existing["competition_categories"] = list(
            dict.fromkeys(
                existing.get("competition_categories", [])
                + job.get("competition_categories", [])
            )
        )
    result = list(groups.values())
    return result, len(jobs) - len(result)


def iter_dataset_jobs(dataset_root: Path) -> Iterable[dict[str, Any]]:
    shards = sorted(dataset_root.glob("jobs-*.jsonl.gz"))
    if shards:
        for path in shards:
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                for line_number, line in enumerate(stream, start=1):
                    if not line.strip():
                        continue
                    job = json.loads(line)
                    if not isinstance(job, dict):
                        raise ValueError(f"Expected an object at {path}:{line_number}")
                    yield job
        return

    # Support both the source-project layout (root/companies/*) and the
    # Support the canonical main layout (data/main/*/jobs.json).
    companies_root = dataset_root / "companies"
    # Prefer the canonical data/main/* layout when its index is present.
    search_root = (
        dataset_root
        if (dataset_root / "company_index.csv").exists()
        else (companies_root if companies_root.is_dir() else dataset_root)
    )
    for path in sorted(search_root.glob("*/jobs.json")):
        payload = load_json(path)
        if isinstance(payload, dict):
            records = payload.get("jobs", [])
        else:
            records = payload
        if isinstance(records, list):
            yield from (item for item in records if isinstance(item, dict))


def build_record_lookup(dataset_root: Path) -> tuple[dict[str, dict[str, Any]], dict[str, Counter[str]]]:
    by_id: dict[str, dict[str, Any]] = {}
    industries: dict[str, Counter[str]] = defaultdict(Counter)
    for job in iter_dataset_jobs(dataset_root):
        record_id = clean(job.get("record_id"))
        if record_id:
            by_id[record_id] = job
        company = clean(job.get("company_name"))
        industry = clean(job.get("industry"))
        if company and industry:
            industries[company][industry] += 1
    return by_id, industries


def classify_family(job: dict[str, Any]) -> str:
    title = clean(job.get("title"))
    requirements = " ".join(
        clean(job.get(field))
        for field in ("requirements_text", "requirements", "full_jd", "responsibilities")
        if clean(job.get(field))
    )
    for family, words in FAMILY_PATTERNS:
        if any(re.search(re.escape(word), title, re.I) for word in words):
            return family
    for family, words in FAMILY_PATTERNS:
        if any(re.search(re.escape(word), requirements, re.I) for word in words):
            return family
    return "其他岗位"


def category_is_named(category: str) -> bool:
    return not category.startswith(GENERIC_PREFIX) and category not in NON_ACTIONABLE_CATEGORIES


def top_category_rows(
    counts: Counter[tuple[str, str]],
    totals: Counter[str],
    company_sets: dict[tuple[str, str], set[str]],
    *,
    limit_per_group: int = 5,
    min_count: int = 1,
) -> list[tuple[str, str, int, float, int]]:
    grouped: dict[str, list[tuple[str, int, float, int]]] = defaultdict(list)
    for (group, category), count in counts.items():
        if count < min_count:
            continue
        rate = count / max(1, totals[group])
        grouped[group].append((category, count, rate, len(company_sets[(group, category)])))
    rows: list[tuple[str, str, int, float, int]] = []
    for group, items in grouped.items():
        items.sort(key=lambda item: (-item[2], -item[1], item[0]))
        rows.extend((group, *item) for item in items[:limit_per_group])
    return rows


def top_named_categories(
    category_counts: Counter[str],
    category_companies: dict[str, set[str]],
    category_families: dict[str, Counter[str]],
    company_category_counts: Counter[tuple[str, str]],
    *,
    limit: int = 25,
) -> list[dict[str, Any]]:
    named = [category for category in category_counts if category_is_named(category)]
    named.sort(key=lambda category: (-category_counts[category], category))
    result: list[dict[str, Any]] = []
    for category in named[:limit]:
        companies = sorted(
            (
                (count, company)
                for (company, item), count in company_category_counts.items()
                if item == category and count >= 1
            ),
            key=lambda item: (-item[0], item[1]),
        )
        families = ", ".join(
            f"{family}（{count}）"
            for family, count in category_families[category].most_common(3)
        )
        result.append(
            {
                "category": category,
                "jobs": category_counts[category],
                "companies": len(category_companies[category]),
                "families": families or "-",
                "top_companies": ", ".join(f"{company}（{count}）" for count, company in companies) or "-",
            }
        )
    return result


def top_competition_pairs(
    pair_counts: Counter[tuple[str, str]],
    pair_companies: dict[tuple[str, str], set[str]],
    pair_families: dict[tuple[str, str], Counter[str]],
    category_counts: Counter[str],
    *,
    limit: int = 30,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for (left, right), count in pair_counts.most_common():
        if count < 2:
            continue
        denominator = max(1, min(category_counts[left], category_counts[right]))
        rows.append(
            {
                "left": left,
                "right": right,
                "jobs": count,
                "relative_rate": count / denominator,
                "companies": len(pair_companies[(left, right)]),
                "families": ", ".join(
                    f"{family}（{family_count}）"
                    for family, family_count in pair_families[(left, right)].most_common(3)
                ),
            }
        )
        if len(rows) >= limit:
            break
    return rows


def dominant_industry(industries: Counter[str]) -> str:
    return industries.most_common(1)[0][0] if industries else "未标注行业"


def render_report(
    *,
    generated_at: str,
    source_path: Path,
    jobs: list[dict[str, Any]],
    family_totals: Counter[str],
    family_category_counts: Counter[tuple[str, str]],
    family_category_companies: dict[tuple[str, str], set[str]],
    industry_totals: Counter[str],
    industry_category_counts: Counter[tuple[str, str]],
    industry_category_companies: dict[tuple[str, str], set[str]],
    category_counts: Counter[str],
    category_companies: dict[str, set[str]],
    category_families: dict[str, Counter[str]],
    company_category_counts: Counter[tuple[str, str]],
    pair_counts: Counter[tuple[str, str]],
    pair_companies: dict[tuple[str, str], set[str]],
    pair_families: dict[tuple[str, str], Counter[str]],
    dedup_enabled: bool,
) -> str:
    named_counts = Counter({key: value for key, value in category_counts.items() if category_is_named(key)})
    generic_counts = Counter({key: value for key, value in category_counts.items() if not category_is_named(key)})
    family_rows = top_category_rows(
        family_category_counts, family_totals, family_category_companies, limit_per_group=5
    )
    industry_rows = top_category_rows(
        industry_category_counts, industry_totals, industry_category_companies, limit_per_group=4, min_count=1
    )
    named_rows = top_named_categories(
        named_counts, category_companies, category_families, company_category_counts
    )
    pair_rows = top_competition_pairs(
        pair_counts, pair_companies, pair_families, named_counts
    )

    lines = [
        "# 竞赛经历与岗位/公司推荐分析",
        "",
        f"- 生成时间：{generated_at}",
        "- 数据来源：`data/main/`（分类中间结果可重建，未作为持久数据保存）",
        f"- 纳入竞赛相关 JD 模板：{len(jobs)}",
        f"- 涉及公司：{len({job['company_name'] for job in jobs})}",
        f"- 去重模式：{'开启（默认）' if dedup_enabled else '关闭（保留全部匹配记录）'}",
        "- 统计单位：已经过地点模板去重的 JD；一个 JD 命中多个竞赛类型时分别计数。",
        "- 推荐原则：同时参考出现次数和岗位族内部比例；比例高但样本很小的结果不作为强结论。",
        "- 岗位族由岗位名称优先、任职要求补充判断，不代表正式职位序列。",
        "",
        "## 先看结论",
        "",
        "1. 算法/视觉岗位最常见的是 ACM/ICPC/CCPC、Kaggle，以及 AI/机器学习类竞赛；如果目标是算法岗，程序设计竞赛和数据竞赛的迁移性最高。",
        "2. 机器人/具身智能岗位更集中于 RoboMaster、Robocon、RoboCup，以及泛机器人竞赛；机器人项目经历通常比单纯写“获奖”更有解释力。",
        "3. 嵌入式/硬件/芯片岗位更常见电赛、RM、硬件/嵌入式类竞赛；电赛是跨硬件、控制、嵌入式岗位最稳定的通用信号。",
        "4. 自动驾驶/无人系统岗位更常出现程序设计/算法类竞赛；智能车样本量较小，相关 JD 更多落在嵌入式和机器人岗位族。",
        "5. 泛“竞赛经历/国家级竞赛”出现很多，但无法据此判断具体赛事；这类记录适合作为加分项，不能替代具名赛事。",
        "",
        "## 岗位族偏好的竞赛类型",
        "",
        "比例=该竞赛类型命中的 JD 数 / 该岗位族全部竞赛相关 JD。岗位族至少 1 个 JD 命中才展示。",
        "",
        "| 岗位族 | 竞赛类型 | JD 数 | 岗位族内比例 | 涉及公司数 |",
        "|---|---|---:|---:|---:|",
    ]
    for family, category, count, rate, companies in family_rows:
        lines.append(f"| {family} | {category} | {count} | {rate:.1%} | {companies} |")

    lines.extend(
        [
            "",
            "## 公司行业偏好的竞赛类型",
            "",
            "行业字段来自原始岗位记录；行业样本少于 1 个命中 JD 的组合不展示。",
            "",
            "| 行业 | 竞赛类型 | JD 数 | 行业内比例 | 涉及公司数 |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for industry, category, count, rate, companies in industry_rows:
        lines.append(f"| {industry} | {category} | {count} | {rate:.1%} | {companies} |")

    lines.extend(
        [
            "",
            "## 具名赛事画像",
            "",
            "按 JD 数排序；“主要岗位族”与“出现较多的公司”用于定位投递方向，不代表公司招聘的全部岗位。公司列保留该竞赛在同一公司出现至少 1 个 JD 的公司，不再截断数量。",
            "",
            "| 竞赛类型 | JD 数 | 公司数 | 主要岗位族 | 出现较多的公司 |",
            "|---|---:|---:|---|---|",
        ]
    )
    for row in named_rows:
        lines.append(
            f"| {row['category']} | {row['jobs']} | {row['companies']} | "
            f"{md_cell(row['families'])} | {md_cell(row['top_companies'])} |"
        )

    lines.extend(
        [
            "",
            "## 经常同时出现的竞赛名称",
            "",
            "仅统计同一个 JD 同时命中的两个具名赛事；泛“竞赛经历”等类别不参与组合。相对共现率=组合 JD 数 / 两个赛事中较少者的 JD 数，用于辅助判断组合紧密程度。",
            "",
            "| 竞赛组合 | 同时出现 JD | 相对共现率 | 公司数 | 主要岗位族 |",
            "|---|---:|---:|---:|---|",
        ]
    )
    if pair_rows:
        for row in pair_rows:
            lines.append(
                f"| {row['left']} + {row['right']} | {row['jobs']} | "
                f"{row['relative_rate']:.1%} | {row['companies']} | {md_cell(row['families'])} |"
            )
    else:
        lines.append("| 没有至少 2 个 JD 同时出现的具名赛事组合 | 0 | - | 0 | - |")

    company_job_counts = Counter(job["company_name"] for job in jobs)
    company_families: dict[str, Counter[str]] = defaultdict(Counter)
    company_industries: dict[str, Counter[str]] = defaultdict(Counter)
    company_categories: dict[str, Counter[str]] = defaultdict(Counter)
    for job in jobs:
        company = job["company_name"]
        company_families[company][job["family"]] += 1
        company_industries[company][job["industry"]] += 1
        for category in job["categories"]:
            company_categories[company][category] += 1

    lines.extend(
        [
            "",
            "## 公司竞赛画像",
            "",
            "展示所有至少有 1 个竞赛相关 JD 的公司；具名赛事优先，若公司只有泛竞赛信号则保留泛类别。公司岗位数量多不等于所有岗位都要求该竞赛。",
            "",
            "| 公司 | 主要行业 | 竞赛相关 JD | 主要岗位族 | 更常出现的竞赛 |",
            "|---|---|---:|---|---|",
        ]
    )
    company_rows: list[tuple[int, str, str, str, str]] = []
    for company, total in company_job_counts.items():
        if total < 1:
            continue
        categories = company_categories[company]
        named = [category for category in categories if category_is_named(category)]
        selected_categories = named or list(categories)
        selected_categories.sort(key=lambda category: (-categories[category], category))
        industry = company_industries[company].most_common(1)[0][0] if company_industries[company] else "未标注行业"
        families = ", ".join(
            f"{family}（{count}）" for family, count in company_families[company].most_common(2)
        )
        category_text = ", ".join(
            f"{category}（{categories[category]}）" for category in selected_categories[:3]
        )
        company_rows.append((total, company, industry, families, category_text or "-"))
    for total, company, industry, families, category_text in sorted(
        company_rows, key=lambda row: (-row[0], row[1])
    ):
        lines.append(
            f"| {md_cell(company)} | {md_cell(industry)} | {total} | "
            f"{md_cell(families)} | {md_cell(category_text)} |"
        )

    lines.extend(
        [
            "",
            "## 泛竞赛信号（不宜直接据此选择赛事）",
            "",
            "这些类别在 JD 中出现频率高，但没有给出具体赛事名称；建议把它们作为方向提示，回到具体岗位 JD 复核。",
            "",
            "| 泛类别 | JD 数 |",
            "|---|---:|",
        ]
    )
    for category, count in generic_counts.most_common():
        lines.append(f"| {category} | {count} |")

    lines.extend(
        [
            "",
            "## 使用建议",
            "",
            "- 机器人/具身智能求职：优先展示 RM、RC、RoboCup、机器人项目中的控制/感知/规划实作，并补充完整项目角色。",
            "- 算法/视觉求职：优先展示 ACM/ICPC/CCPC、Kaggle、NOI/IOI 或公开数据集挑战赛，说明算法、指标和工程落地。",
            "- 嵌入式/芯片求职：优先展示电赛、RM、FPGA/嵌入式类竞赛，说明硬件架构、控制链路、调试和实测结果。",
            "- 机械/结构求职：竞赛名称本身不如结构设计、机械创新、工程训练和实物交付证据重要；应保留图纸、样机和指标。",
            "- 只有“国家级竞赛/获奖”而没有赛事名的 JD，不能推断为电赛、智能车或其他具体比赛。",
            "",
            "## 口径与限制",
            "",
            "- 本报告只分析 JD 原文明确提到的竞赛、比赛、赛事或获奖信号，不根据公司名称或岗位名称虚构偏好。",
            "- 一个岗位可同时命中多个竞赛类型，因此类型计数之和大于岗位数是正常现象。",
            "- 行业字段缺失时归入“未标注行业”；岗位族是关键词粗分，适合做投递筛选，不替代人工阅读 JD。",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def build_report(
    input_path: Path,
    dataset_root: Path,
    output_path: Path,
    *,
    dedup_enabled: bool = True,
) -> dict[str, Any]:
    source = load_json(input_path)
    raw_jobs = [job for job in source.get("jobs", []) if isinstance(job, dict)]
    jobs, duplicate_records = (
        deduplicate_analysis_jobs(raw_jobs) if dedup_enabled else (raw_jobs, 0)
    )
    by_record_id, company_industries = build_record_lookup(dataset_root)

    family_totals: Counter[str] = Counter()
    family_category_counts: Counter[tuple[str, str]] = Counter()
    family_category_companies: dict[tuple[str, str], set[str]] = defaultdict(set)
    industry_totals: Counter[str] = Counter()
    industry_category_counts: Counter[tuple[str, str]] = Counter()
    industry_category_companies: dict[tuple[str, str], set[str]] = defaultdict(set)
    category_counts: Counter[str] = Counter()
    category_companies: dict[str, set[str]] = defaultdict(set)
    category_families: dict[str, Counter[str]] = defaultdict(Counter)
    company_category_counts: Counter[tuple[str, str]] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    pair_companies: dict[tuple[str, str], set[str]] = defaultdict(set)
    pair_families: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)

    enriched: list[dict[str, Any]] = []
    for job in jobs:
        company = clean(job.get("company_name")) or "未标注公司"
        family = classify_family(job)
        source_job = by_record_id.get(clean(job.get("record_id")), {})
        industry = clean(source_job.get("industry"))
        if not industry:
            industry = dominant_industry(company_industries.get(company, Counter()))
        categories = [
            clean(category)
            for category in job.get("competition_categories", [])
            if clean(category) and clean(category) not in NON_ACTIONABLE_CATEGORIES
        ]
        # Older classification artifacts may contain only the non-competition
        # award bucket; omit those records from all recommendation statistics.
        if not categories:
            continue
        enriched_job = {
            "company_name": company,
            "title": clean(job.get("title")),
            "family": family,
            "industry": industry,
            "categories": categories,
        }
        enriched.append(enriched_job)
        family_totals[family] += 1
        industry_totals[industry] += 1
        for category in categories:
            family_category_counts[(family, category)] += 1
            family_category_companies[(family, category)].add(company)
            industry_category_counts[(industry, category)] += 1
            industry_category_companies[(industry, category)].add(company)
            category_counts[category] += 1
            category_companies[category].add(company)
            category_families[category][family] += 1
            company_category_counts[(company, category)] += 1
        named_categories = sorted(
            {category for category in categories if category_is_named(category)}
        )
        for pair in combinations(named_categories, 2):
            pair_counts[pair] += 1
            pair_companies[pair].add(company)
            pair_families[pair][family] += 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        render_report(
            generated_at=datetime.now(tz=timezone.utc).isoformat(),
            source_path=input_path,
            jobs=enriched,
            family_totals=family_totals,
            family_category_counts=family_category_counts,
            family_category_companies=family_category_companies,
            industry_totals=industry_totals,
            industry_category_counts=industry_category_counts,
            industry_category_companies=industry_category_companies,
            category_counts=category_counts,
            category_companies=category_companies,
            category_families=category_families,
            company_category_counts=company_category_counts,
            pair_counts=pair_counts,
            pair_companies=pair_companies,
            pair_families=pair_families,
            dedup_enabled=dedup_enabled,
        ),
        encoding="utf-8",
    )
    return {
        "input_jobs": len(raw_jobs),
        "jobs": len(enriched),
        "companies": len({job["company_name"] for job in enriched}),
        "families": len(family_totals),
        "industries": len(industry_totals),
        "dedup_enabled": dedup_enabled,
        "duplicate_records_merged": duplicate_records,
        "output": str(output_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--dataset-root", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--no-dedup",
        action="store_true",
        help="关闭推荐阶段的 JD 去重，保留输入中的全部匹配记录",
    )
    args = parser.parse_args()
    summary = build_report(
        args.input.resolve(),
        args.dataset_root.resolve(),
        args.output.resolve(),
        dedup_enabled=not args.no_dedup,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
