# JD 分析

本目录的主报告是[开源信号与竞赛经历：招聘 JD 全库分析](open_source_competition_analysis.md)。它面向通用招聘研究，不包含个人经历或个体化建议，统计对象是 `data/main` 中的全部规范化 JD。

算法、开源与竞赛的三重交叉见[算法、开源与竞赛：JD 三重交叉分析](algorithm_open_source_competition_analysis.md)，由 `scripts/analysis/analyze_algorithm_open_source_competition.py` 生成。

## 重建主报告

```powershell
python scripts/analysis/analyze_open_source_competition.py
python scripts/analysis/analyze_algorithm_open_source_competition.py
```

两个脚本都直接读取 `data/main/jobs-*.jsonl.gz` 和 `competition_labels.jsonl.gz`，分别生成开源/竞赛综合报告和算法/开源/竞赛三重交叉报告；均可通过 `--dataset-root` 和 `--output` 覆盖默认路径。

## 其他分析

以下专题快照保留用于追溯；新的综合结论以主报告为准：

- `competition_classification.md`：竞赛标签分类摘要。
- `competition_recommendations.md`：岗位族、行业和公司竞赛画像。
- `education_tier_analysis.md`：985、211、双一流及学历门槛快照。
- `master_job_profile_analysis.md`：硕士岗位与竞赛经历画像快照。
- `world_robot_conference_expo_jd_analysis_2026.md`：机器人博览会展商与 JD 交叉快照。
- `wrc_expo_competition_companies_rm_rc_dsai_smartcar.md`：展商竞赛信号清单。

## 口径说明

- 主库当前快照为 74,655 条 JD；报告不会复制完整 JD，正文只保存在 `data/main`。
- 关键词分类允许一个 JD 命中多个特征或竞赛类别，分类计数不能简单相加。
- 记录数是采集快照中的数量，不是当前在线岗位数；严谨引用应回到具体记录的 `source.url` 和 `collected_at`。
