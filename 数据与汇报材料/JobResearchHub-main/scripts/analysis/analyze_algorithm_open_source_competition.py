#!/usr/bin/env python3
"""Analyze the three-way intersection of algorithm, open-source, and competition signals."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from analyze_open_source_competition import clean, has, is_strict, jobs, md_table, percent


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET = ROOT / "data" / "main"
DEFAULT_OUTPUT = ROOT / "analysis" / "algorithm_open_source_competition_analysis.md"

# Algorithm identification is intentionally explicit. Title hits take priority over body hits.
ALGORITHM_TITLE = (
    "算法", "algorithm", "机器学习", "machine learning", "深度学习", "deep learning",
    "计算机视觉", "computer vision", "视觉", "感知", "推荐", "搜索", "nlp", "llm",
    "大模型", "数据科学", "强化学习", "slam",
)
ALGORITHM_BODY = ALGORITHM_TITLE + (
    "算法基础", "算法设计", "模型训练", "模型优化", "推理部署", "特征工程",
    "路径规划", "运动规划", "自然语言处理", "数据挖掘", "预测模型",
)

ALGORITHM_SUBTYPES = (
    ("计算机视觉/感知", ("计算机视觉", "computer vision", "视觉", "感知", "目标检测", "图像", "点云", "3d视觉")),
    ("机器学习/深度学习", ("机器学习", "machine learning", "深度学习", "deep learning", "大模型", "llm", "nlp", "自然语言处理", "强化学习", "模型训练")),
    ("推荐/搜索/广告", ("推荐", "搜索", "广告", "风控")),
    ("机器人算法/规划控制", ("机器人", "slam", "路径规划", "运动规划", "控制算法", "导航")),
    ("数据科学/量化", ("数据科学", "data science", "数据挖掘", "数据分析", "量化", "统计")),
)

ALGORITHM_FEATURES = {
    "Python": ("python",),
    "C++": ("c++",),
    "PyTorch/TensorFlow": ("pytorch", "tensorflow", "mindspore"),
    "Linux/CUDA": ("linux", "cuda", "cudnn"),
    "模型训练/调优": ("模型训练", "模型优化", "调参", "微调", "fine-tuning", "finetune"),
    "模型部署/推理": ("模型部署", "推理部署", "推理优化", "部署上线", "tensorrt", "onnx"),
    "数学/算法基础": ("数学基础", "算法基础", "数据结构", "算法能力", "概率统计", "线性代数"),
    "项目/工程落地": ("项目经验", "工程实践", "项目落地", "产品落地", "实机", "交付", "量产"),
    "论文/顶会/SCI/EI": ("论文", "顶会", "sci", "ei", "icra", "iros", "cvpr"),
    "硕士/博士": ("硕士", "研究生", "博士"),
    "实习经历": ("实习经历", "实习经验", "实习生", "实习过"),
    "英语": ("英语", "英文", "cet-4", "cet-6", "雅思", "托福"),
}


def is_algorithm(job: dict[str, Any]) -> bool:
    title = clean(job.get("title"))
    body = clean(job.get("requirements")) or clean(job.get("full_jd"))
    return has(title, ALGORITHM_TITLE) or has(body, ALGORITHM_BODY)


def subtype(job: dict[str, Any]) -> str:
    title = clean(job.get("title"))
    body = clean(job.get("requirements")) or clean(job.get("full_jd"))
    for name, terms in ALGORITHM_SUBTYPES:
        if has(title, terms):
            return name
    for name, terms in ALGORITHM_SUBTYPES:
        if has(body, terms):
            return name
    return "通用算法/其他"


def platform(job: dict[str, Any]) -> str:
    source = job.get("source")
    return clean(source.get("platform")) if isinstance(source, dict) else "unknown"


def build_report(all_jobs: list[dict[str, Any]], labels: list[dict[str, Any]], dataset: Path) -> str:
    by_id = {str(job.get("record_id")): job for job in all_jobs}
    algorithm = [job for job in all_jobs if is_algorithm(job)]
    open_source = [job for job in all_jobs if is_strict(job)]
    competition_ids = {str(label.get("record_id")) for label in labels} & by_id.keys()
    ids = {
        "algorithm": {str(job.get("record_id")) for job in algorithm},
        "open_source": {str(job.get("record_id")) for job in open_source},
        "competition": competition_ids,
    }
    pairs = {
        "algorithm ∩ open-source": ids["algorithm"] & ids["open_source"],
        "algorithm ∩ competition": ids["algorithm"] & ids["competition"],
        "open-source ∩ competition": ids["open_source"] & ids["competition"],
    }
    triple_ids = ids["algorithm"] & ids["open_source"] & ids["competition"]
    triple = [by_id[rid] for rid in triple_ids]
    algorithm_open = [by_id[rid] for rid in pairs["algorithm ∩ open-source"]]
    algorithm_comp = [by_id[rid] for rid in pairs["algorithm ∩ competition"]]

    source_all = Counter(platform(job) for job in all_jobs)
    source_algorithm = Counter(platform(job) for job in algorithm)
    source_algorithm_open = Counter(platform(job) for job in algorithm_open)
    source_triple = Counter(platform(job) for job in triple)
    subtype_algorithm = Counter(subtype(job) for job in algorithm)
    subtype_triple = Counter(subtype(job) for job in triple)
    company_triple = Counter(str(job.get("company_name") or "未标注") for job in triple)
    triple_blobs = [clean(job.get("requirements")) or clean(job.get("full_jd")) for job in triple]
    feature_triple = Counter(name for blob in triple_blobs for name, terms in ALGORITHM_FEATURES.items() if has(blob, terms))
    signal_terms = tuple(dict.fromkeys(ALGORITHM_TITLE + ALGORITHM_BODY))
    signal_counts = Counter(term for job in algorithm for term in signal_terms if has(clean(job.get("title")) + " " + clean(job.get("requirements")), (term,)))
    category_counts = Counter(
        category
        for label in labels
        if str(label.get("record_id")) in triple_ids
        for category in label.get("competition_categories", [])
    )

    lines = [
        "# 算法、开源与竞赛：JD 三重交叉分析",
        "",
        f"> 生成时间：{datetime.now(timezone.utc).isoformat(timespec='seconds')}；数据目录：`{dataset.as_posix()}`",
        "> 统计对象为主库全部规范化 JD，不是当前在线岗位数量，也不是按标题去重后的岗位数量。",
        "",
        "## 核心结论",
        "",
        f"- 全部 JD：**{len(all_jobs):,}** 条。算法信号命中 **{len(algorithm):,}** 条（{percent(len(algorithm), len(all_jobs))}）。",
        f"- 明确开源要求命中 **{len(open_source):,}** 条（{percent(len(open_source), len(all_jobs))}）；竞赛标签命中 **{len(competition_ids):,}** 条（{percent(len(competition_ids), len(all_jobs))}）。",
        f"- 算法 ∩ 开源：**{len(algorithm_open):,}** 条，占算法 JD {percent(len(algorithm_open), len(algorithm))}，占开源 JD {percent(len(algorithm_open), len(open_source))}。",
        f"- 算法 ∩ 竞赛：**{len(algorithm_comp):,}** 条，占算法 JD {percent(len(algorithm_comp), len(algorithm))}，占竞赛 JD {percent(len(algorithm_comp), len(competition_ids))}。",
        f"- **算法 ∩ 开源 ∩ 竞赛：{len(triple):,} 条**，占算法 JD {percent(len(triple), len(algorithm))}，占算法开源交集 {percent(len(triple), len(algorithm_open))}，占算法竞赛交集 {percent(len(triple), len(algorithm_comp))}。",
        "",
        "三重交集代表同时具备算法工作内容、明确开源证据要求和竞赛经历信号的岗位集合；它比单独搜索任一关键词更适合观察高技术密度岗位。",
        "",
        "## 统计口径",
        "",
        "- **算法信号**：岗位标题优先识别算法、机器学习、深度学习、视觉、感知、推荐、搜索、NLP、LLM、数据科学、强化学习、SLAM 等；标题未命中时扫描 `requirements`，要求为空才回退到 `full_jd`。",
        "- **开源信号**：沿用主分析的严格口径，只在 `requirements` 中识别开源项目、开源社区、开源贡献、GitHub/GitLab/Gitee、Hugging Face、Hackster 等；要求为空才回退到 `full_jd`。",
        "- **竞赛信号**：使用 `competition_labels.jsonl.gz` 中已有的 `record_id` 标签；一个 JD 可命中多个竞赛类别。",
        "",
        "## 来源分布",
        "",
        md_table(("来源", "全部 JD", "算法 JD", "算法∩开源", "三重交集"), ((source, f"{source_all[source]:,}", f"{source_algorithm[source]:,}", f"{source_algorithm_open[source]:,}", f"{source_triple[source]:,}") for source in ("official", "nowcoder", "liepin", "boss"))),
        "",
        "## 算法子类型",
        "",
        "子类型同样采用标题优先、正文补充规则；一个岗位只归入一个主子类型，便于比较结构。",
        "",
        md_table(("算法子类型", "算法 JD", "占算法", "三重交集", "占三重交集"), ((name, f"{subtype_algorithm[name]:,}", percent(subtype_algorithm[name], len(algorithm)), f"{subtype_triple[name]:,}", percent(subtype_triple[name], len(triple))) for name in ("计算机视觉/感知", "机器学习/深度学习", "推荐/搜索/广告", "机器人算法/规划控制", "数据科学/量化", "通用算法/其他"))),
        "",
        "## 三重交集的任职要求特征",
        "",
        "特征来自三重交集岗位的 `requirements`，要求为空时使用 `full_jd`；特征之间可以重叠。",
        "",
        md_table(("特征", "JD 数", "占三重交集"), ((name, f"{feature_triple[name]:,}", percent(feature_triple[name], len(triple))) for name in ALGORITHM_FEATURES)),
        "",
        "## 三重交集中的公司",
        "",
        "按三重交集 JD 记录数排序。记录数受公司别名、招聘批次和平台覆盖影响，不代表公司当前招聘规模或正式人才政策。",
        "",
        md_table(("公司", "三重交集 JD"), ((company, f"{count:,}") for company, count in company_triple.most_common(25))),
        "",
        "## 三重交集中的竞赛类型",
        "",
        "类别来自现有竞赛分类标签；同一 JD 可同时命中多个类别，数量不能相加为三重交集总数。",
        "",
        md_table(("竞赛类别", "三重交集 JD", "占三重交集"), ((category, f"{count:,}", percent(count, len(triple))) for category, count in category_counts.most_common(20))),
        "",
        "## 关键词信号（算法 JD 内）",
        "",
        "以下是算法 JD 标题与任职要求中出现过的算法词，属于信号计数而非互斥分类。",
        "",
        md_table(("信号", "算法 JD 命中"), ((term, f"{signal_counts[term]:,}") for term in ("算法", "机器学习", "深度学习", "计算机视觉", "视觉", "感知", "推荐", "搜索", "大模型", "nlp", "llm", "slam"))),
        "",
        "## 结论解读",
        "",
        "1. 算法岗位是开源和竞赛交集的主要承载者：开源项目、代码平台和竞赛经历通常被用来共同验证编码、建模和工程能力。",
        "2. 三重交集不等于“必须同时具备三项”，因为开源和竞赛部分可能是加分项；它反映的是 JD 文本中三种能力证据的共现。",
        "3. 三重交集中的岗位重点通常是视觉/感知、机器学习/深度学习、推荐搜索和机器人算法，纯硬件岗位不是主体。",
        "4. C++、Python、模型训练/部署、数学基础、项目落地和论文信号应结合阅读；关键词命中不能判断硬性门槛、技术深度或岗位级别。",
        "5. 来源平台结构、公司别名和招聘快照会影响数量。严谨引用应回到记录的 `source.url`、`collected_at` 和原始 JD。",
        "",
        "## 可复现命令",
        "",
        "```powershell",
        "python scripts/analysis/analyze_algorithm_open_source_competition.py",
        "python scripts/analysis/analyze_algorithm_open_source_competition.py --dataset-root data/main --output analysis/algorithm_open_source_competition_analysis.md",
        "```",
        "",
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
    args.output.write_text(build_report(all_jobs, labels, args.dataset_root), encoding="utf-8")
    print(f"wrote {args.output} ({len(all_jobs):,} jobs; {len(labels):,} labels)")


if __name__ == "__main__":
    main()
