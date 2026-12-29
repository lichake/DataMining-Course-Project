#!/usr/bin/env python3
"""Analyze open-source and competition signals across the complete JD dataset."""

from __future__ import annotations

import argparse
import gzip
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET = ROOT / "data" / "main"
DEFAULT_OUTPUT = ROOT / "analysis" / "open_source_competition_analysis.md"

BROAD = ("开源", "github", "gitee", "gitlab", "hugging face", "huggingface", "hackster")
STRICT = ("开源项目", "开源社区", "开源贡献", "开源代码", "参与开源", "贡献开源", "github", "gitee", "gitlab", "hugging face", "huggingface", "hackster")
ROLES = (
    ("软件开发/平台工程", ("软件", "后端", "前端", "服务端", "客户端", "开发工程师", "测试开发", "devops", "云计算", "java", "python", "c++", "go")),
    ("AI/算法/计算机视觉", ("算法", "机器学习", "深度学习", "计算机视觉", "视觉", "感知", "大模型", "nlp", "推荐", "搜索")),
    ("机器人/具身智能与控制", ("机器人", "具身智能", "运动控制", "控制算法", "机械臂", "ros", "slam", "导航", "规划")),
    ("嵌入式/硬件/芯片", ("嵌入式", "硬件", "芯片", "半导体", "fpga", "mcu", "电路", "电子", "驱动", "固件", "电源", "射频")),
    ("自动驾驶/无人系统", ("自动驾驶", "智能驾驶", "无人驾驶", "无人车", "智驾", "车路协同", "adas", "v2x")),
)
FEATURES = {
    "C++/Python": ("c++", "python"),
    "团队协作/沟通": ("团队协作", "沟通能力", "跨团队", "协作能力", "合作能力"),
    "项目/落地/工程实践": ("项目经验", "工程实践", "项目落地", "产品落地", "量产", "实机", "交付"),
    "AI/模型部署": ("模型部署", "推理部署", "模型优化", "深度学习", "机器学习", "大模型", "llm", "ai"),
    "数学/算法基础": ("数学基础", "算法基础", "数据结构", "算法能力", "概率统计", "线性代数"),
    "硕士/博士": ("硕士", "研究生", "博士"),
    "Linux/ROS": ("linux", "ros", "ros2"),
    "本科": ("本科", "学士"),
    "论文/顶会/SCI/EI": ("论文", "顶会", "sci", "ei", "icra", "iros", "cvpr"),
    "实习经历": ("实习经历", "实习经验", "实习生", "实习过"),
    "英语": ("英语", "英文", "cet-4", "cet-6", "雅思", "托福"),
    "985/211/双一流": ("985", "211", "双一流"),
}


def clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def has(value: Any, terms: tuple[str, ...]) -> bool:
    value = clean(value)
    for term in terms:
        if term in {"ai", "go"}:
            # Avoid matching short tokens inside unrelated words.
            if re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", value):
                return True
        elif term.isascii() and term in value:
            return True
        elif term in value:
            return True
    return False


def jobs(dataset: Path) -> Iterable[dict[str, Any]]:
    for path in sorted(dataset.glob("jobs-*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for number, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                item = json.loads(line)
                if not isinstance(item, dict):
                    raise ValueError(f"Expected object at {path}:{number}")
                yield item


def all_text(job: dict[str, Any]) -> str:
    return " ".join(clean(job.get(key)) for key in ("title", "responsibilities", "requirements", "full_jd"))


def is_broad(job: dict[str, Any]) -> bool:
    return has(all_text(job), BROAD)


def is_strict(job: dict[str, Any]) -> bool:
    requirements = clean(job.get("requirements"))
    return has(requirements if requirements else job.get("full_jd"), STRICT)


def role(job: dict[str, Any]) -> str:
    title = clean(job.get("title"))
    body = clean(job.get("requirements"))
    for name, terms in ROLES:
        if has(title, terms):
            return name
    for name, terms in ROLES:
        if has(body, terms):
            return name
    return "其他岗位"


def percent(n: int, d: int) -> str:
    return f"{n / d * 100:.2f}%" if d else "0.00%"


def md_table(headers: tuple[str, ...], rows: Iterable[tuple[Any, ...]]) -> str:
    result = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    result.extend("| " + " | ".join(str(x).replace("|", "/") for x in row) + " |" for row in rows)
    return "\n".join(result)


def build(jobs_all: list[dict[str, Any]], labels: list[dict[str, Any]], dataset: Path) -> str:
    broad = [job for job in jobs_all if is_broad(job)]
    strict = [job for job in jobs_all if is_strict(job)]
    by_id = {str(job.get("record_id")): job for job in jobs_all}
    competition_ids = {str(label.get("record_id")) for label in labels} & by_id.keys()
    strict_ids = {str(job.get("record_id")) for job in strict}
    broad_ids = {str(job.get("record_id")) for job in broad}
    strict_comp = [by_id[rid] for rid in strict_ids & competition_ids]
    broad_comp_ids = broad_ids & competition_ids
    source_all = Counter(clean(job.get("source", {}).get("platform")) or "unknown" for job in jobs_all)
    source_strict = Counter(clean(job.get("source", {}).get("platform")) or "unknown" for job in strict)
    role_all = Counter(role(job) for job in strict)
    role_comp = Counter(role(job) for job in strict_comp)
    company_all = Counter(str(job.get("company_name") or "未标注") for job in strict)
    company_comp = Counter(str(job.get("company_name") or "未标注") for job in strict_comp)
    strict_blobs = [clean(job.get("requirements")) or clean(job.get("full_jd")) for job in strict]
    comp_blobs = [clean(job.get("requirements")) or clean(job.get("full_jd")) for job in strict_comp]
    feature_all = Counter(name for blob in strict_blobs for name, terms in FEATURES.items() if has(blob, terms))
    feature_comp = Counter(name for blob in comp_blobs for name, terms in FEATURES.items() if has(blob, terms))
    category_counts = Counter(category for label in labels if str(label.get("record_id")) in broad_comp_ids for category in label.get("competition_categories", []))
    signal_counts = Counter(term for job in jobs_all for term in BROAD if has(all_text(job), (term,)))
    signal_counts["hugging face"] = sum(
        1 for job in jobs_all if has(all_text(job), ("hugging face", "huggingface"))
    )

    lines = [
        "# 开源信号与竞赛经历：招聘 JD 全库分析", "",
        f"> 生成时间：{datetime.now(timezone.utc).isoformat(timespec='seconds')}；数据目录：`{dataset.as_posix()}`",
        "> 统计对象是主库中的规范化 JD 记录，不是当前在线岗位数量，也不是按标题去重后的岗位数。", "",
        "## 结论摘要", "",
        f"- 全部 JD：**{len(jobs_all):,}** 条；竞赛标签命中 **{len(competition_ids):,}** 条（{percent(len(competition_ids), len(jobs_all))}）。",
        f"- 全文出现开源、GitHub 等信号：**{len(broad):,}** 条（{percent(len(broad), len(jobs_all))}）。",
        f"- 任职要求/加分项明确写出开源项目、社区、贡献或代码平台：**{len(strict):,}** 条（{percent(len(strict), len(jobs_all))}）。",
        f"- 严格开源与竞赛交集：**{len(strict_comp):,}** 条，占竞赛 JD {percent(len(strict_comp), len(competition_ids))}，占严格开源 JD {percent(len(strict_comp), len(strict))}。", "",
        "严格口径适合判断招聘要求；宽口径适合观察岗位正文中的生态信号。", "",
        "## 数据来源", "",
        md_table(("来源", "全部 JD", "占全部", "严格开源 JD", "占严格开源"), ((source, f"{source_all[source]:,}", percent(source_all[source], len(jobs_all)), f"{source_strict[source]:,}", percent(source_strict[source], len(strict))) for source in ("official", "nowcoder", "liepin", "boss"))), "",
        "## 开源信号", "",
        "宽口径扫描标题、职责、要求和完整 JD；严格口径只扫描 `requirements`，要求为空时才回退到 `full_jd`。信号之间可以重叠。", "",
        md_table(("信号", "全文命中 JD"), ((term, f"{signal_counts[term]:,}") for term in ("开源", "github", "gitlab", "hugging face", "hackster", "gitee"))), "",
        "## 主要岗位组", "",
        "岗位组按标题优先、正文补充的关键词规则分类，不等同于企业正式职能序列。", "",
        md_table(("岗位组", "严格开源 JD", "占严格开源", "其中有竞赛标签", "占交集"), ((name, f"{role_all[name]:,}", percent(role_all[name], len(strict)), f"{role_comp[name]:,}", percent(role_comp[name], len(strict_comp))) for name in ("软件开发/平台工程", "AI/算法/计算机视觉", "机器人/具身智能与控制", "其他岗位", "嵌入式/硬件/芯片", "自动驾驶/无人系统"))), "",
        "## 代表性公司", "",
        "按严格开源 JD 记录数排序；记录数受公司别名、招聘批次和平台覆盖影响。", "",
        md_table(("公司", "严格开源 JD", "开源×竞赛 JD"), ((company, f"{company_all[company]:,}", f"{company_comp[company]:,}") for company, _ in company_all.most_common(25))), "",
        "## 任职要求特征", "",
        "特征之间可以重叠，不能相加为 100%。", "",
        md_table(("特征", "JD 数", "占严格开源"), ((name, f"{feature_all[name]:,}", percent(feature_all[name], len(strict))) for name in FEATURES)), "",
        "### 开源与竞赛交集", "",
        md_table(("特征", "JD 数", "占交集"), ((name, f"{feature_comp[name]:,}", percent(feature_comp[name], len(strict_comp))) for name in FEATURES)), "",
        "## 交集中的竞赛类型", "",
        "竞赛类别来自 `competition_labels.jsonl.gz` 的既有分类；一个 JD 可命中多个类别。", "",
        md_table(("竞赛类别", "开源×竞赛 JD"), ((category, f"{count:,}") for category, count in category_counts.most_common(20))), "",
        "## 解读与限制", "",
        "1. 开源不是多数岗位的硬门槛，但在软件、AI、机器人和开发者工具岗位中是可验证的能力证据。",
        "2. 开源与竞赛的交集主要落在软件、AI/算法和机器人系统工程；纯嵌入式/硬件岗位相对少，但工程证据仍有价值。",
        "3. 交集岗位普遍同时关注 C++/Python、项目落地、团队协作和算法基础。",
        "4. 论文、顶会、SCI/EI 等是宽松关键词信号，不等于所有岗位的硬性要求。",
        "5. 关键词分类和竞赛标签不能替代人工阅读；公司记录数不代表当前招聘规模或公司背书。",
        "6. 严谨引用时应回到具体记录的 `source.url` 和 `collected_at`。", "",
        "## 可复现命令", "",
        "```powershell", "python scripts/analysis/analyze_open_source_competition.py", "python scripts/analysis/analyze_open_source_competition.py --dataset-root data/main --output analysis/open_source_competition_analysis.md", "```", "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-root", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    all_jobs = list(jobs(args.dataset_root))
    labels_path = args.dataset_root / "competition_labels.jsonl.gz"
    with gzip.open(labels_path, "rt", encoding="utf-8") as stream:
        labels = [json.loads(line) for line in stream if line.strip()]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(build(all_jobs, labels, args.dataset_root), encoding="utf-8")
    print(f"wrote {args.output} ({len(all_jobs):,} jobs; {len(labels):,} labels)")


if __name__ == "__main__":
    main()
