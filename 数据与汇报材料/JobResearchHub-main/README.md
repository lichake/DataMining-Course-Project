# JobResearchHub

公开招聘网站采集、完整 JD 主库查询与竞赛经历分析工具。

> [!WARNING]
> 招聘信息具有时效性。代码采用 MIT 许可证，但第三方岗位正文不因此获得重新许可；使用或再分发数据前请阅读 [DATA_NOTICE.md](DATA_NOTICE.md)，并遵守来源网站规则、robots.txt 和适用法律。

项目的核心价值有两部分：可检索的大规模 JD 数据集，以及基于数据生成的分析报告与二次研究入口；查询、采集、重建和开发章节均为辅助工具说明。

## 快速开始

项目需要 Python 3.11 或更高版本。

```powershell
python -m pip install -e ".[dev]"
python scripts/data/query_dataset.py --summary
python scripts/data/verify_dataset.py
python scripts/data/query_dataset.py --source official --title "C++" --limit 1 --pretty
python -m pytest
```

查询命令直接读取 gzip 分片，不需要先解压 74,655 条 JD。

## 数据集

仓库只保留一套规范化主库，不再保存四份来源镜像、抓取原始响应或逐公司 Markdown 副本。

| 指标 | 数量 |
|---|---:|
| 完整 JD | 74,655 |
| 公司 | 2,333 |
| 官网来源 | 33,140 |
| 牛客来源 | 19,852 |
| 猎聘来源 | 17,177 |
| BOSS 来源 | 4,486 |

主库位于 `data/main/jobs-*.jsonl.gz`。每条记录保留完整 `full_jd`、结构化职责与要求、岗位元数据、主来源和重复来源引用。竞赛标签单独保存在 `data/main/competition_labels.jsonl.gz`，通过 `record_id` 关联，不复制 JD 正文。

详细格式、查询示例和重建方法见 [data/README.md](data/README.md)。分片数量、SHA-256、来源计数及数据订正见 [data/main/manifest.json](data/main/manifest.json)。

## 分析报告与二次研究

仓库不仅提供 JD 查询，也保留了基于完整主库生成的公开分析。报告正文不复制岗位全文，所有结论都可以回到 `data/main` 的 `record_id`、来源 URL 和采集时间核验。

| 分析方向 | 可以回答的问题 | 报告与脚本 |
|---|---|---|
| 竞赛信号分类 | 按岗位族、公司和出现比例比较竞赛信号，判断哪些竞赛在求职中更受重视？ | [竞赛分类](analysis/competition_classification.md)；`scripts/analysis/extract_competition_jobs.py` |
| 岗位族与公司竞赛画像 | 按岗位族内比例和公司覆盖比较，哪些竞赛在不同方向的求职中更受重视？ | [竞赛推荐分析](analysis/competition_recommendations.md)；`scripts/analysis/recommend_competition.py` |
| 开源与竞赛交叉 | JD 提及开源项目、GitHub 或社区的比例，以及与竞赛的重合度如何？ | [开源信号与竞赛全库分析](analysis/open_source_competition_analysis.md)；`scripts/analysis/analyze_open_source_competition.py` |
| 算法三重交叉 | 算法、明确开源要求和竞赛经历同时出现在哪些岗位、公司和技术栈？ | [算法、开源与竞赛三重交叉](analysis/algorithm_open_source_competition_analysis.md)；`scripts/analysis/analyze_algorithm_open_source_competition.py` |
| 学历层次 | 985、211、双一流和硕士/博士信号在 JD 中如何出现？ | [学历层次分析](analysis/education_tier_analysis.md) |
| 硕士岗位画像 | 硕士岗位的竞赛、论文和工程要求有什么特征？ | [硕士岗位画像](analysis/master_job_profile_analysis.md) |
| 机器人展商交叉 | 世界机器人博览会展商与招聘主库如何重合？ | [展商与 JD 交叉](analysis/world_robot_conference_expo_jd_analysis_2026.md)；[展商竞赛清单](analysis/wrc_expo_competition_companies_rm_rc_dsai_smartcar.md) |

这里的“更受重视”是基于 JD 出现次数、岗位族内比例和涉及公司覆盖数的可观测代理指标，不等同于招聘方公开给出的主观权重；具体岗位仍需回看原文。

### 鼓励继续分析

完整 JD 主库适合进行二次研究。可以在现有脚本基础上继续提出可复现的问题，例如：

- 比较不同来源、城市、公司规模或招聘类型的技术要求差异。
- 交叉分析算法、开源、竞赛、学历、论文、实习和语言要求，观察能力证据之间的组合关系。
- 按 `published_at`、`updated_at` 做时间切片，研究岗位关键词和技术栈的变化。
- 建立新的岗位分类或行业词表，并保留脚本、口径和抽样核验结果。
- 对高频公司或岗位族回到具体 `source.url` 阅读样本，检查关键词误检、别名和重复记录。

建议将新增分析保存到 `scripts/analysis/`，把公开摘要保存到 `analysis/`，并在报告中写明数据快照、分母、重叠计数规则和局限。欢迎基于这些公开数据提交新的分析或修正；贡献时请遵守[贡献指南](CONTRIBUTING.md)、[数据说明](DATA_NOTICE.md)以及来源网站的使用规则。

## 辅助：代表性公司

数据集同时覆盖综合科技公司、智能硬件、机器人和智能汽车企业。下表是 `company_index.csv` 中可直接核验的部分公司标签，不是合作方名单，也不代表相关公司认可或背书本项目。

| 领域 | 公司标签 | JD 数 | 来源标签 |
|---|---|---:|---|
| 综合科技 | 字节跳动 | 7,645 | 牛客、官网 |
| 综合科技 | 华为HUAWEI | 788 | 牛客 |
| 综合科技 | 腾讯 | 637 | 牛客、官网 |
| 智能硬件 | 小米 | 619 | 牛客、官网 |
| 机器人/无人机 | DJI（大疆创新） | 276 | 牛客、官网 |
| 机器人/自动化 | 海康机器人 | 239 | 官网 |
| 服务机器人 | 普渡科技 | 284 | 官网 |
| 协作机器人 | 深圳市越疆科技股份有限公司 | 131 | 官网 |
| 智能制造 | Bambu Lab（拓竹科技） | 70 | 牛客、官网 |
| 智能汽车 | 蔚来 | 567 | 牛客、官网 |
| 自动驾驶 | Momenta | 166 | BOSS、牛客、官网 |

这些数字是快照中的记录数，不是当前在招岗位数，也不是去重后的岗位标题数。同一公司的别名可能分别计数；需要严谨引用时，应回到具体记录的 `source.url` 和 `collected_at`。

核验代表性记录：

```powershell
$env:PYTHONUTF8 = "1"
python scripts/data/query_dataset.py --company "DJI（大疆创新）" --limit 1 --pretty
python scripts/data/query_dataset.py --company "Momenta" --limit 1 --pretty
```

## 辅助：数据核验

本项目不把汇总数字当作不可追溯的结论。公开数据提供四层核验入口：

1. 每条记录有稳定的 `record_id`、完整 `full_jd`、来源 URL 和采集时间（可用时）。
2. `manifest.json` 保存每个 gzip 分片的 SHA-256、记录数和来源计数。
3. `verify_dataset.py` 检查分片哈希、唯一 ID、完整 JD、来源汇总和标签引用。
4. 可重建报告明确列出生成脚本；一次性历史报告在 [analysis/README.md](analysis/README.md) 中单独标记，避免与可复现结果混淆。

```powershell
python scripts/data/verify_dataset.py
python scripts/data/query_dataset.py --summary
```

可信度也包括公开局限：`source.platform` 是历史归档时的主来源标签，不等同于对 URL 域名的再次认证，少量旧记录可能出现标签与 URL 域名不一致。来源敏感的分析应同时检查 `source.url` 与 `record_type`，不能只按标签下结论。

## 辅助：查询 JD

按公司、标题、主来源或竞赛类型过滤：

```powershell
python scripts/data/query_dataset.py --company "越疆" --limit 3 --pretty
python scripts/data/query_dataset.py --source nowcoder --title "算法" --limit 5
python scripts/data/query_dataset.py --category "RoboMaster" --limit 5 --pretty
```

默认输出 JSON Lines；加 `--pretty` 输出便于阅读的 JSON 数组。

## 辅助：采集官网岗位

安装基础依赖后可检查示例配置：

```powershell
official-jobs --config config/companies.example.json check
official-jobs --config config/companies.example.json plan
python scripts/sources/official/crawl_official.py check
```

复制并修改示例配置中的公司主页、招聘页、选择器或 API 映射后运行：

```powershell
official-jobs --config path/to/companies.json run
```

需要浏览器渲染时安装可选依赖：

```powershell
python -m pip install -e ".[browser]"
python -m playwright install chromium
```

采集器支持普通 HTML、JSON API、飞书招聘和部分北森/官网结构。网站结构会变化，正式采集前应先执行 `plan`，并仅采集明确允许访问的公开页面。

## 辅助：采集其他来源

BOSS、猎聘、牛客和官网的通用脚本入口均已保留：

```powershell
python scripts/sources/official/crawl_official.py --help
python scripts/sources/boss/crawl_boss.py --help
python scripts/sources/liepin/crawl_liepin_api.py --help
python scripts/sources/nowcoder/crawl_nowcoder.py --help
```

这些脚本把浏览器配置和结果写入 `output/`，遇到验证码或安全验证时暂停，不包含绕过逻辑。登录方法、低速运行示例和输出格式见 [scripts/sources/README.md](scripts/sources/README.md)。

## 辅助：重建竞赛分析

分类完整主库并生成记录级标签：

```powershell
python scripts/analysis/extract_competition_jobs.py `
  --dataset-root data/main `
  --output-dir analysis/.work `
  --public-output analysis/competition_classification.md `
  --labels-output data/main/competition_labels.jsonl.gz
```

生成岗位族、行业和公司推荐报告：

```powershell
python scripts/analysis/recommend_competition.py `
  --input analysis/.work/competition_preferred_jobs.json `
  --dataset-root data/main `
  --output analysis/competition_recommendations.md
```

公开分类报告只保留统计摘要；详细工作文件写入被忽略的 `analysis/.work/`。报告索引、口径和历史快照说明见 [analysis/README.md](analysis/README.md)。

## 辅助：项目结构

```text
analysis/             可发布的分析报告与索引
config/               无凭据的采集配置示例
data/main/            唯一完整 JD 主库与分类标签
scripts/analysis/     可复现的通用竞赛分析
scripts/data/         主库压缩与查询工具
scripts/sources/      BOSS、猎聘和牛客采集入口
src/official_careers/ 官网招聘采集包
tests/                解析器和数据工具测试
```

## 辅助：开发

```powershell
python -m pip install -e ".[dev]"
python -m compileall -q src scripts tests
python -m pytest
```

贡献规则见 [CONTRIBUTING.md](CONTRIBUTING.md)。代码许可证见 [LICENSE](LICENSE)。
