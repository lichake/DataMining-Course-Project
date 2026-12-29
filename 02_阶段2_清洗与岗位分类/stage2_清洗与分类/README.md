# 阶段 2｜数据清洗与岗位分类（可本地复现）

本目录是「近三年计算机专业高校毕业生求职现状与岗位需求调研分析」的第二阶段清洗工程，输入是 JobResearchHub 公开招聘 JD 主库（74,655 条），输出清洗后数据集与四类岗位分类结果。

## 1. 目录结构

```
stage2_清洗与分类/
├── clean_jobs.py                     # 主脚本（唯一入口，单文件可跑）
├── rules/
│   └── job_family_rules.json         # 岗位分类规则（可编辑，改完直接重跑）
├── requirements.txt
├── README.md
└── output/                           # 运行产物（脚本自动创建）
```

## 2. 环境与运行

```bash
python -m pip install -r requirements.txt      # pandas>=2.0, openpyxl>=3.1

# 指向数据集目录（含 jobs-*.jsonl.gz），也可以直接指单个 .jsonl.gz 文件
python clean_jobs.py --input ../JobResearchHub-main/data/main --outdir ./output
# 也可以省略 --input：脚本会自己找 jobs-*.jsonl.gz 所在的目录
python clean_jobs.py
```

常用参数：

| 参数 | 默认 | 说明 |
|---|---|---|
| `--input` | 可省略 | 数据集目录（含 jobs-*.jsonl.gz）或单个 jsonl.gz；不填则自动在附近 4 层目录内搜索，找不到会给出提示 |
| `--outdir` | `./output` | 输出目录 |
| `--sim-threshold` | `0.85` | JD 相似度去重阈值（0–1，越大越严格） |
| `--no-dedup` | 关 | 跳过去重，只做字段清洗与分类 |
| `--preview-rows` | `3000` | 预览 CSV 的行数 |
| `--review-per-class` | `20` | 每个岗位族抽样复核条数 |
| `--seed` | `42` | 抽样随机种子 |

全量 74,655 条在本机约 **90–100 秒**跑完（8 核 / 8 GB 内存），内存峰值约 2.5 GB。

## 3. 输出文件

| 文件 | 内容 |
|---|---|
| `clean_jobs.csv.gz` | 全量清洗结果，74,655 行 × 40 列，含 JD 正文（UTF-8-BOM，Excel 可直接打开需先解压） |
| `clean_jobs_预览3000条.csv` | 前 3,000 行、去掉 JD 正文，可直接用 Excel 打开检查 |
| `clean_jobs_去重后.csv.gz` | 只保留 `keep=1` 的分析主表（约 7.07 万行），不含 JD 正文 |
| `清洗前后统计.xlsx` | 9 个子表：总体对比、字段完整率对比、岗位分类分布、四类口径分布、四类岗位样本量、年份×四类、年份×来源、城市分布、薪资解析情况 |
| `分类抽样核验记录.csv` | 每个岗位族 20 条抽样，含「人工复核_是否正确 / 应属类别 / 复核人 / 备注」四个空列，供人工填写 |
| `分类边界可疑样本.csv` | 自动挑出的规则边界样本（正文兜底、硬件/非技术误伤风险、未分类），供重点复核 |
| `岗位分类规则表.csv` | 分类规则自动导出（优先级、关键词、判定说明） |
| `clean_log.txt` | 运行日志：读取条数、各步清洗结果、去重相似度分位数、耗时 |

## 4. 清洗规则说明

### 4.1 日期

| 原始形态 | 处理 |
|---|---|
| `2026-07-14T06:18:45+00:00` | 取前 10 位为日期 |
| 13 位毫秒时间戳串（2,753 条） | 按毫秒转 UTC 日期 |
| `0001-01-01` 占位（5,614 条） | 判为缺失 |
| `null` / 空串 | 判为缺失 |

清洗后有效 39,829 条（53.4%），缺失 34,826 条。`date_source` 字段保留判定来源，便于审计。

### 4.2 城市

原始 `locations` 写法 1,803 种（`北京-通州区`、`深圳·南山区·科技园`、`安徽省·合肥市`）。规则：按 `- · — / 、 ,` 切分 → 跳过以「省」结尾的片段 → 取第一个地级市片段 → 去掉「市/省/自治区」后缀 → 套用直辖市别名表。输出 `city`、`city_tier`（一线 / 新一线 / 其他 / 缺失）和 `locations_raw`（原始写法）。

### 4.3 薪资

把 `salary.display` 统一换算为**月薪（元）**：

| 原文形态 | 换算 |
|---|---|
| `17-19K*15` | ×1000，月数取 15 |
| `15K-25K 元/月` | 原值 |
| `360-640元/天` | ×21.75 工作日 |
| `20-30万/年` | ÷12 |
| `面议 / 薪资面议` | `salary_flag=面议`，不换算 |
| `0-9999999K*12` | `salary_flag=异常占位` |
| `300-500`（无单位） | `salary_flag=无法解析`，保留原文 |

输出 `salary_min_month / max_month / mid_month / months / annual_wan / flag / unit`。月薪中位数落在 500–200000 元之外的判为 `异常区间`。

### 4.4 学历与经验

`education.display` 覆盖仅 18.6%，因此采用**结构化字段优先、JD 正文正则兜底**：正文按「博士 > 硕士 > 本科 > 大专 > 不限」取最高门槛，合并后 `edu_final` 覆盖提升到 80.7%；`exp_final` 由「N-M年 / N年以上 / 应届」正则补齐，覆盖 40.6%。

### 4.5 去重

1. **分组键**：`company_name + title_norm + city`。`title_norm` 去掉 `【批次】`、`(J10794)` 这类编号、括号内容与城市名后小写去空格。
2. **组内判定**：对 JD 正文做 5-gram 字符 shingle，计算 Jaccard 相似度；按「来源优先级 official>nowcoder>liepin>boss → 有发布时间优先 → 正文更长优先」的顺序贪心聚类，与已保留代表相似度 ≥ 阈值即判重复。
3. **输出**：`dup_group_id`、`is_duplicate`、`dup_of_record`、`dup_similarity`、`keep`。

阈值敏感性（同一份数据、同一套规则）：见交付工作簿「阈值敏感性」表。

### 4.6 岗位分类

按 `rules/job_family_rules.json` 的 `priority` 顺序判定，**标题优先，正文兜底**：

```
hardware（强硬件，最先排除）
  → test → agent → frontend → backend → algorithm → data → ops → security → embedded
  → nontech（产品/职能）  → other_tech（技术兜底）  → unclassified
```

三条关键机制：

- **英文词边界**：纯英文关键词按 `(?<![A-Za-z])kw(?![A-Za-z])` 匹配，避免 `AI` 命中 `AIGC`、`Test` 命中 `Latest`。
- **否决词（veto）**：`nontech` 遇到「研发/开发/算法/前端/后端/测试/架构/技术」等强技术词时让位，避免把「研发经理」「测试主管」判成职能岗；`agent` 遇到「产品经理/运营/销售」时让位，避免「数据产品经理（Data Agent 方向）」被判成 Agent 岗。
- **已剔除的坑**：`化工` 会被「优化工程师」跨词命中、`生产` 会被「原生产品」命中、`质量` 会误伤「软件质量工程师」，这三个短词已从 hardware 关键词中移除。

产出两个口径：

- `job_family`：13 个细分族（hardware / test / agent / frontend / backend / algorithm / data / ops / security / embedded / nontech / other_tech / unclassified）
- `job_family4`：四类对比口径（Agent / 前端 / 后端 / 测试 / 其他）
- `is_cs_job`：1 表示计算机相关岗位（排除 hardware、nontech、unclassified），四类占比应以它为分母

置信度字段 `classify_confidence`：`high` = 标题命中关键词，`medium` = 正文兜底命中，`low` = 未分类。

## 5. 调参建议

- 想让四类样本更多：在 `rules/*.json` 对应族的 `title_kw` 里补技术栈词，或放宽 `jd_kw` 兜底（目前 agent 需 2 个正文信号，其余 1 个）。
- 邻域误判（如「AI 测试开发工程师」被判测试而非 Agent）：调整 `priority` 里 test 与 agent 的先后即可，无需改代码。
- 去重过松/过严：改 `--sim-threshold`；建议先用 `clean_log.txt` 里的相似度分位数判断分布是否双峰。

## 6. 已知局限

1. 未分类池 5,045 条（7.1%）主要是制造业、能源、医疗类官网的职能与一线岗（仓管员、讲解员、质检员等），已通过 `is_cs_job=0` 排除在分析之外，但仍建议人工抽查。
2. 官网与猎聘来源无薪资、学历、经验的结构化字段，这两项全靠正文正则；正文未写的仍然缺失（学历仍缺 19.3%）。
3. 城市字段缺失 18,961 条（25.4%），已标为 `city=缺失`，城市维度分析需声明分母。
4. 去重只合并「公司+标题+城市」组内的高相似 JD；同一岗位换标题发布（如「后端开发工程师」vs「服务端研发工程师」）无法识别。
5. 分类仅依据标题与正文关键词，不涉及语义模型；`classify_confidence=medium` 的 1,057 条建议全部人工过一遍。
