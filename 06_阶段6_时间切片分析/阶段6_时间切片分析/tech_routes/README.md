# tech_routes｜四类岗位技术栈变化路线（阶段 6 延伸）

**产出**：`四类岗位技术栈变化路线.xlsx`（8 页）+ 3 张图 + `交付说明.md`

## 复现步骤

```bash
# 环境：D:/JobRepro_20261216/env（pandas / numpy / scipy / matplotlib / openpyxl）
cd 阶段6_时间切片分析/tech_routes
python build_routes.py        # 计算 + 出图（约 1 分钟）
python build_routes_xlsx.py   # 生成工作簿（约 5 秒）
```

## 输入依赖（均只读，不修改）

| 输入 | 用途 |
|---|---|
| `../data/base_3287.csv.gz` | 3,287 条四类岗位基表（2025-01 ~ 2026-08-17，文本去重） |
| `../data/hits_terms_3287.csv.gz` | 242 词 × 3,287 条命中矩阵（阶段 6 全文别名匹配） |
| `../lexicon/tech_terms.json`、`ai_extra_terms.json` | 词 → 类别映射 |
| `../../阶段4_*/stage4_*/output/jd_tokens.csv.gz` | 词典外新词的 token 口径统计 |

## 输出编号对照

| 文件 | 内容 | xlsx 页 |
|---|---|---|
| `output/01_样本量_族x阶段.csv` | 4 族 × 3 阶段样本量 | 01 页附注 |
| `output/02_词轨迹_族x阶段.csv` | 242 词在每族每阶段的覆盖率 | 02 节点证据底表 |
| `output/03_全词_族x年检验.csv` | 族内 2025 vs 2026 检验 + BH-FDR + 两来源同向 | 03 全词检验 |
| `output/03_节点证据.csv` | 路线节点的词级证据（三期覆盖率、Δ、p、FDR、来源分层） | 02 节点证据 |
| `output/04_类别_族内检验.csv` | 19 类别 × 4 族的族内年度检验 | 04 类别族内检验 |
| `output/05_新词_token.csv` | 词典外新词 2025 vs 2026（token 精确匹配，≥10 篇） | 05 新词_token |
| `output/06_前端子组_样本量.csv` / `06_前端子组_Webvs移动.csv` | 前端拆 Web/其他 与 客户端/移动 的子组对比 | 06 / 07 页 |
| `output/07_路线汇总.csv` | 四条路线文本 + 节点证据摘要 | 01 路线汇总 |
| `output/meta_routes.json` | 样本量、切片定义、规则、局限 | 00 总览 |

## 图表

- `fig1_四类岗位技术栈路线图.png`：4 行 × 4 节点流程，每节点下挂代表词覆盖率（2025 全年 → 2026 年 7–8 月）。
- `fig2_节点词三期轨迹.png`：每族 6–7 个代表词的三期覆盖率折线。
- `fig3_词典外新词_各族2026.png`：harness / claude / codex / cursor 等新词在四族的 2025 vs 2026 出现率。

## 口径要点

- 时间切片：S1 = 2025 全年，S2 = 2026H1（Q1–Q2），S3 = 2026 年 7–8 月（截至 08-17）。
- 检验：族内两比例检验（期望<5 用 Fisher）+ BH-FDR；2025 年 Agent 仅 63 条，词级 FDR 后无显著词，结论靠「效应量 + 来源同向 + 三期单调」三项共同支撑。
- 只写样本内 JD 词覆盖率变化，不写「市场需求增长」。
