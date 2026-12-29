# 阶段 5 · AI 对比、结果验证与研究结论（可复现包）

对应课程第 5 阶段的三件事：**做 AI 对比实验 → 做结果验证 → 写结论与局限**。
一条命令跑完，产出 13 张分析表、3 张图、1 本 16 页的 Excel 交付物。

---

## 1. 三分钟上手

```bash
pip install -r requirements.txt
python run_all.py
```

包内自带输入数据与分词缓存，**不需要重跑阶段 2/4**，全流程约 **45 秒**（分析 25s + 图表 3s + Excel 1s，视机器而定）。

跑完得到：

| 产物 | 位置 |
|---|---|
| Excel 交付物（16 页） | `阶段5_AI对比与结果验证.xlsx` |
| 分析表（13 张 CSV） | `output/*.csv`、`output/meta5.json` |
| 图（3 张，200dpi） | `figures/fig11_AI技能对比.png`、`fig12_来源结构对比.png`、`fig13_分类复核结果.png` |

分步运行（调试时用）：

```bash
python stage5_analyze.py       # 只出 CSV
python stage5_charts.py        # 只出图
python build_xlsx.py           # 只出 Excel
```

---

## 2. 目录结构

```
stage5_验证与结论/
├── run_all.py                   一键：分析 → 图表 → Excel
├── stage5_analyze.py            AI 对比 + 高频词验证 + 来源/时间验证 + 分类抽样
├── stage5_charts.py             fig11 / fig12 / fig13
├── build_xlsx.py                16 页 Excel 生成器（读 output/*.csv + narrative5.json）
├── jd_text.py                   分词与清洗模块（与阶段 4 同一份，词典路径取自本目录 lexicon/）
├── narrative5.json              ★ 结论、局限、方法、解读等全部文字（想改文案改这里）
├── ai_record.json               ★ 提问记录：模型、时间、参数、四段 prompt 原文
├── ai_answers/                  ★ 四份 AI 回答原文（agent / frontend / backend / testing .txt）
├── lexicon/
│   ├── tech_terms.json          阶段 4 技术词典（225 词 / 15 类）
│   ├── ai_extra_terms.json      阶段 5 AI 对比扩展词表（17 个工具名，单独标注来源）
│   ├── stopwords.txt            停用词（954 个）
│   └── userdict.txt             jieba 用户词典（29 词）
├── review/
│   ├── 分类复核结论.csv         ★ 60 条抽样的逐条判定（人工结论 / 复核说明 / 复核人）
│   └── 高频词复核.csv           ★ 22 个高频词的「技能义 / 泛指」判定
├── data/
│   ├── clean_jobs.csv.gz        阶段 2 清洗结果（74,655 条，含 JD 正文，43 MB）
│   └── jd_tokens.csv.gz         阶段 4 分词缓存（去重后 25,273 条）
├── output/                      跑出来的 CSV
└── figures/                     跑出来的图
```

带 ★ 的都是**输入型文件**：改它们再重跑，交付物会跟着变，不需要改代码。

---

## 3. 怎么换成你自己的 AI 提问记录（重要）

包里的四段回答是「按统一模板问一次」得到的原文，用于把流程跑通、把表结构定下来。
正式提交前建议换成**你自己向课程指定模型提问的原文**：

1. 把四段回答分别存成 `ai_answers/agent.txt`、`frontend.txt`、`backend.txt`、`testing.txt`（覆盖即可，格式不限，分点写更利于抽词）；
2. 打开 `ai_record.json`，改 `模型`、`提问时间`、`是否联网`、`参数设置` 四个字段（prompt 原文如与模板不同也一并改）；
3. `python run_all.py`

03—06 页的对比表会自动重算（技能词是程序从回答里抽的，不是手写的）。
注意：**回答里要用词表内的说法**（Spring Boot、Function Calling、测试用例……）才抽得出来；词典没有的工具名，往 `lexicon/ai_extra_terms.json` 里加一行即可。

---

## 4. 数据从哪来

| 文件 | 来源 | 说明 |
|---|---|---|
| `data/clean_jobs.csv.gz` | 阶段 2 `clean_jobs.py` 输出 | 74,655 条清洗后 JD，含 `full_jd` 正文、`job_family`、`edu_final`、`exp_final` 等 39 列 |
| `data/jd_tokens.csv.gz` | 阶段 4 `stage4_textmine.py` 输出 | 文本级去重后的 25,273 条分词结果（四类 5,743 条） |

脚本会自动定位（`--jobs / --tokens` 可显式指定；`run_all.py --data-dir` 可整目录切换）。
只换 `clean_jobs.csv.gz` 而不换分词缓存会导致四类词频与阶段 4 对不上，建议两个一起换，或重跑阶段 4。

---

## 5. 口径（改之前先读这四条）

1. **覆盖率口径**：阶段 5 用「全文别名匹配」（大小写不敏感，字母数字首尾加边界：避免 `go` 命中 `google`、`c` 命中 `css`），分母是对应类的去重 JD 数；阶段 4 的覆盖率是分词后的 token 口径，两者在明细表里并列给出，差异通常在 1 个百分点内。
2. **判定阈值**：本类覆盖率 ≥20% 记「一致（本类高频）」；8—20% 记「基本一致」；2—8% 记「偏弱」；<2% 记「未见/极少（过度强调或泛化）」。**「未见」不等于 AI 说错**，只表示这个词在这批样本里很少见。
3. **遗漏口径**：真实 Top15 只取阶段 4 技术词典里的词（不含扩展词），按本类覆盖率排序；AI 没提到的记为遗漏，召回率 = 命中数 / 15。
4. **学历经验口径**：四类 7,674 条（未做文本去重），与阶段 3/4 完全一致；分母是「可判定」条数，不是全部条数。

抽样复核：全量 `keep=1`（70,742 条）按 `job_family` 分层，四类各 10 条，算法 5、other_tech 4、data 2、hardware 2、nontech 2、unclassified 2、embedded/ops/security 各 1，共 60 条；随机种子 `20261214`。
**换种子后抽样编号会变，`review/分类复核结论.csv` 里的 `record_id` 就对不上了**（12 页对应位置会显示「待复核」），这是我们故意留的保护——不会把昨天的判断套到新样本上。

---

## 6. 参数表

| 参数 | 作用 | 默认 |
|---|---|---|
| `--jobs` | `clean_jobs.csv.gz` 路径 | 自动查找 `data/` |
| `--tokens` | `jd_tokens.csv.gz` 路径 | 自动查找 `data/` |
| `--ai-dir` | AI 回答目录 | `ai_answers/` |
| `--record` | 提问记录 json | `ai_record.json` |
| `--review-dir` | 人工复核目录 | `review/` |
| `--outdir` | CSV 输出目录 | `output/` |
| `--seed` | 分类抽样随机种子 | `20261214` |
| `--sample-n` | 抽样总条数（按比例缩放各层） | `60` |
| `--skip-charts` | 只跑分析+Excel（run_all） | 关 |

---

## 7. 已知问题（写结论时要带上的边界）

- **阶段 4 的多词术语口径**：阶段 4 的分词缓存用空格拼接 token，导致 `spring boot`、`function calling`、`code review` 这类带空格的技术词在词频表里被拆成单词统计（排名偏低）。阶段 5 的 AI 对比统一改用全文匹配口径规避了这个问题，明细表里对这类词标注「阶段 4 口径：—」。这不影响阶段 3/4 的四类主要结论，但**两份交付物的同一词覆盖率可能差 1 个百分点左右**，不是算错。
- **AI 对比是 n=1**：单模型、单次、单轮、2026-12-14 提问；模型版本更新后回答会变。结论只能说明「这一次回答与本批样本的差异」，不能用于评判「AI 有没有常识」。
- **分类是规则法**：四类复核合理率 82.5%（33/40），非四类类别明显更低（other_tech 25%、unclassified 0%），所以报告只对四类做词频与门槛分析。
- **BOSS 文本噪声**：占样本 7.5% 的 BOSS 来源含「分享、活跃、刚刚、机器人」类页面残留，是该来源 Top 词的一部分（09 页已标注）。
- **日期缺失**：猎聘、BOSS 无日期字段，合计占计算机类岗位的 39.7%；因此来源分布、年度分布都只能基于有日期的那 60.3%。
- **字体**：图里中文默认探测系统字体（Windows 微软雅黑 / macOS 苹方 / Linux Noto Sans CJK）；探测不到就把任一中文字体（.ttf/.otf）放进 `fonts/` 目录。包内图用 Noto Sans CJK SC 渲染，你在 Windows 上重跑会换成雅黑，版式有像素级差异，属正常现象。
- **重跑一致性**：同样的输入、同样的种子，CSV 是逐字节可复现的；PNG 会按本机字体重新渲染，画面内容不变。

---

## 8. 如果你只想改文字，不想跑数

`narrative5.json` 里是全部成文内容（总览、提问说明、四类解读、8 条学历经验补注、7 条结论、10 条局限、复核要点、12 条方法口径），改完直接 `python build_xlsx.py` 就能重新生成 16 页 Excel，不用等分析。
