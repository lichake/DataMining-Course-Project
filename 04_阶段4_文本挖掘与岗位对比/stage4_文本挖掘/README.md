# 阶段 4｜招聘文本挖掘与四类岗位对比（可复现完整包）

**这个包是「拿到手就能跑完」的**：自带阶段 2 的带正文清洗结果（`data/clean_jobs.csv.gz`，约 42 MB）、
分词缓存、技术词典与停用词、以及已经跑好的一份结果（`output/`、`figures/`、`阶段4_文本挖掘与岗位对比.xlsx`）。
在本地重跑不会改变结论，只是把 CSV、词云图、Excel 重新算一遍（数字逐字节一致，已实测）。

## 0. 三分钟上手

```bash
pip install -r requirements.txt
python run_all.py
```

- 命中包内自带的分词缓存：全流程约 **10 秒**（文本挖掘 5 s + 画图 5 s + Excel 1 s）。
- 删掉缓存或加 `--no-cache` 强制重算：分词 25,273 条 JD 约 **2.5 分钟**（沙箱实测 141 秒）。

跑完直接产出：

| 产出 | 位置 |
|---|---|
| 12 张统计表 CSV | `output/` |
| 7 张图（200dpi PNG） | `figures/` |
| 11 页 Excel 交付物 | `阶段4_文本挖掘与岗位对比.xlsx` |

> 重跑后 CSV 与 Excel 跟包内这份**逐格一致**（已实测）；PNG 会按你本机的中文字体重新排版，
> 字形度量与包内图略有差别（换行位置、个别字号），图的内容和结论不变。

## 1. 环境

```bash
pip install pandas numpy matplotlib wordcloud jieba openpyxl
# 或 pip install -r requirements.txt
```

沙箱实测：Python 3.11.1、pandas 3.1.0（另测 pandas 2.2.3 同样跑通）、numpy 2.3.5、matplotlib 3.10.9、
wordcloud 1.9.6、jieba 0.42.1、openpyxl 3.1.5。内存峰值约 1.5 GB，纯 CPU，不需 GPU。

兼容性：`jd_text.py` **自己解析** `lexicon/userdict.txt` 并逐词 `jieba.add_word`，不调用 `jieba.load_userdict` ——
不同版本 jieba 的 `load_userdict` 对列数宽容度不同，有的版本要求每行必须是「词 词频 [词性]」两列以上，
遇到只写一个词的行会报 `IndexError: list index out of range`。现在「词」「词 词频」「词 词频 词性」三种写法都认。
词频也一律**显式传整数**（用 `jieba.suggest_freq` 估算，失败则给 2000 兜底）：少数 jieba 版本的 `add_word`
不认 `freq=None`，内部直接 `float(freq)` 会抛 `TypeError: float() argument must be ... not 'NoneType'`。

中文字体自动探测（Windows 微软雅黑 / macOS 苹方 / Linux Noto Sans CJK / 包内 `fonts/NotoSansCJKSC.otf`），
无需手动配置；若词云出现方块，把任一中文字体（.ttf/.otf）丢进 `fonts/` 目录即可（脚本优先加载该目录）。

## 2. 数据从哪来

`data/clean_jobs.csv.gz` = 阶段 2 `clean_jobs.py` 的输出（30,460 条计算机相关岗位，含 `full_jd` 正文）。

- 包内这份就是本次分析用的同一份文件（43,677,382 字节），**不用另外去阶段 2 的包里找**。
- 想换数据：把自己的 `clean_jobs.csv.gz` 放到 `data/` 覆盖，或 `python run_all.py --input D:\路径\clean_jobs.csv.gz`。
- 缓存带指纹（输入文件大小 + 技术词典 + 用户词典内容），换数据 / 改词典会自动重算，不会张冠李戴。

## 3. 分步运行（想单独跑某一步时）

```bash
python stage4_textmine.py     # ① 词频 / TF-IDF / 技能对比 / 职责词 / 学历经验 → output/*.csv
python stage4_wordcloud.py    # ② 图 8 总体词云、图 9 四类词云、图 10 热力图 + 4 张单类词云 → figures/*.png
python build_xlsx.py          # ③ 11 页 Excel：阶段4_文本挖掘与岗位对比.xlsx
python build_materials.py     # （可选）把 CSV 汇成 tables4.json，build_xlsx.py 会自动调用
```

`stage4_textmine.py` 常用参数：

| 参数 | 默认 | 说明 |
|---|---|---|
| `--input` | 自动搜索 | 阶段 2 的 `clean_jobs.csv.gz`；不填会在自身及上两级目录里找（`data/` 能命中） |
| `--outdir` | `./output` | 输出目录 |
| `--top-n` | 200 | 总体词频表输出前 N 条 |
| `--min-count` | 3 | 全量词表的最小出现次数 |
| `--no-cache` | 关 | 忽略 `jd_tokens.csv.gz` 强制重新分词（改技术词典、或从停用词表里**删词**时必须加） |

`build_xlsx.py` 另有 `--out` 可指定 xlsx 路径；`stage4_wordcloud.py` 无参数，直接读 `output/` 里的 CSV。

> 改词表的规则：**往 `lexicon/stopwords.txt` 里加停用词不用重分词**（停用词是后置过滤，重跑 5 秒生效）；
> 改 `tech_terms.json`、`userdict.txt` 或从停用词表里删词，要 `--no-cache` 重新分词。

## 4. 目录

```
run_all.py                 一键跑三步（推荐入口）
stage4_textmine.py         主流程：文本去重 → 分词 → 词频 → TF-IDF → 技能分类 → 职责词 → 学历经验
stage4_wordcloud.py        图 8 / 图 9 / 图 10 + 4 张单类词云
build_xlsx.py              11 页 Excel 交付物（openpyxl 还原版式，内容与已交付 xlsx 逐格一致）
build_materials.py         汇总 CSV → tables4.json（Excel 的中间素材）
build_lexicon.py           由 ROWS 生成 lexicon/tech_terms.json（225 条 / 15 类）
jd_text.py                 预处理与分词模块（清洗 / 技术词整词抽取 / jieba / 停用词），可 import
data/clean_jobs.csv.gz     输入：阶段 2 带正文清洗结果（30,460 条，约 42 MB）
lexicon/
  tech_terms.json          技术词典：规范名 + 类别 + 别名（225 条 / 15 类）
  stopwords.txt            停用词 954 个（虚词 / JD 模板词 / 英文 / 低信息量词）
  userdict.txt             jieba 补充词 29 个
output/                    统计结果（见下表）
figures/                   fig8 / fig9 / fig10 + 词云_Agent|前端|后端|测试.png
fonts/                     （可选，包内默认空；系统字体探测不到时把任一中文字体放进来）
阶段4_文本挖掘与岗位对比.xlsx   11 页交付物（跑 build_xlsx.py 会覆盖重写）
交付说明.md                 结论、口径、汇报话术（与 xlsx 配套的文字版）
```

`output/` 内容：

| 文件 | 内容 |
|---|---|
| `jd_tokens.csv.gz`、`jd_tokens.meta.json` | 分词结果全量（record_id / 类别 / tokens / duty_tokens）+ 缓存指纹 |
| `词频_总体_Top200.csv`、`词频_总体_全量.csv` | 总体词频（含文档覆盖率、技能类别、是否技术词） |
| `词频_四类_Top50.csv`、`词频_四类对比矩阵.csv` | 四类词频（长表 / 宽表） |
| `TFIDF_四类_Top30.csv`、`TFIDF_四类_矩阵.csv` | TF-IDF（含 df / idf / lift / 区分度判别） |
| `技能分类表.csv` | 225 条技术词 × 总体与四类覆盖率、优势类别、优势差值 |
| `技能类别_四类对比.csv` | 15 个技能类别在四类的平均覆盖率（图 10 的数据源） |
| `职责_Top20_四类.csv` | 「岗位职责」段落的高频词（每类 Top12 进 Excel 07 页） |
| `学历_四类占比.csv`、`经验_四类占比.csv` | 学历/经验对照（四类全量 7,674 条，与阶段 3 同口径） |
| `模板化JD_重复诊断.csv` | 重复投递最多的 20 个 JD 模板 |
| `meta.json` | 语料规模、词表规模、TF-IDF 公式、各步耗时 |

`figures/` 内容：`fig8_词云_总体.png`（图 8）、`fig9_词云_四类.png`（图 9，2×2）、`fig10_技能类别热力图.png`（图 10）、
`词云_Agent.png` / `词云_前端.png` / `词云_后端.png` / `词云_测试.png`（单类高清版）。全部 200 dpi，可直接插 PPT。

`阶段4_文本挖掘与岗位对比.xlsx` 11 页：`00_总览`（语料规模 + 四条核心发现 + 交付物索引）、`01_对比矩阵`、
`02_岗位画像`（含学习建议）、`03_总体词频`、`04_技能分类表`、`05_四类词频`、`06_TF-IDF`、`07_职责词`、
`08_学历经验`、`09_方法口径`、`10_图表清单`。

## 5. 口径要点（写论文/汇报时必须交代的 4 条）

1. **文本语料做了文档级去重**：同一篇 JD 文本（去空白标点后 MD5 相同）只保留 1 条，30,460 → 25,273 条（−17.0%）。
   原因是跨公司重复投递的模板 JD 占比很高（最大一份被 52 家公司投了 463 次）。
   **学历/经验不受影响**，仍用四类全量 7,674 条，保证与阶段 3 的数字对齐。
2. **技术词先整词抽取再分词**：225 条词典按「最长别名优先 + 词边界」匹配，`spring boot`、`react native`、
   `c++`、`node.js`、`function calling` 不会被切碎；余下文本才交给 jieba（HMM 关闭）。
3. **词频同时给出现次数与文档覆盖率**：覆盖率 = 含该词的 JD 数 ÷ 语料条数。长 JD 重复同一个词会抬高次数，
   覆盖率不受此影响，本文结论以覆盖率为主。
4. **TF-IDF 是「文档级 IDF + 类内 TF」**：`TFIDF=(1+ln tf)×(ln((1+N)/(1+df))+1)`，`tf` 为类内词频，
   `df` 取全库文档频次（N=25,273）；只统计出现在 ≥20 篇 JD 的词。配套 `lift = 本类覆盖率 ÷ 其他类最高覆盖率`，
   用于判断「本类特有 / 本类显著 / 本类偏高」。

## 6. 已知问题（写结论时要带上的边界）

- 经验字段仅 34.4% 可判定（原始字段缺失，阶段 2 用 JD 正文正则兜底），经验类结论样本量小。
- 文本去重只做精确匹配，改几个字的近似模板不会被合并；如需更严格可上 SimHash/MinHash。
- Agent 类文本样本最小（1,074 篇），高 lift 新词（长程、autogen 等）背后可能只有几十篇 JD，只能作趋势描述。
- 词典与停用词是人工维护的，换年份数据后需要复核（`mcp`、`langgraph` 这类词两年前几乎不存在）。
- 词云/热力图的 PNG 由本机字体渲染：包内图用的是 Noto Sans CJK SC，Windows 上会换成微软雅黑，
  版式会有几像素的差别，属于正常现象（不是跑错了）。
- `01_对比矩阵`、`02_岗位画像`、`09_方法口径` 里的解读文字是定稿文案（数字与本次结果一致）；数据页
  （03~08）每格都来自 CSV，改了数据会跟着变，静态页不会自动改写 —— 这点在换数据时要留意。