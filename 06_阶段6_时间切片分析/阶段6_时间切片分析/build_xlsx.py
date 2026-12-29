# -*- coding: utf-8 -*-
"""阶段 6 交付物 Excel 生成器：把 output/*.csv 汇总成 17 页工作簿。

用法：python build_xlsx.py
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

BASE = Path(__file__).resolve().parent
OUT = BASE / "output"
XLSX = BASE / "阶段6_时间切片分析.xlsx"

NAVY, LIGHT = "2E5A88", "E8EEF5"
_THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
FILL_HDR = PatternFill("solid", fgColor="FF" + NAVY)
FILL_LIGHT = PatternFill("solid", fgColor="FF" + LIGHT)


def _a(h="left", v="center", wrap=False):
    return Alignment(horizontal=h, vertical=v, wrap_text=wrap)


def read(name: str) -> pd.DataFrame:
    return pd.read_csv(OUT / name, encoding="utf-8-sig")


def write_table(ws, df: pd.DataFrame, title: str, note: str, start_row: int = 1, p_cols=()):
    ws.cell(start_row, 1, title).font = Font(bold=True, size=13, color="FF1A1A1A")
    ws.cell(start_row + 1, 1, note).font = Font(size=9, color="FF595959")
    ws.cell(start_row + 1, 1).alignment = _a(wrap=True)
    hr = start_row + 3
    for j, c in enumerate(df.columns, 1):
        cell = ws.cell(hr, j, str(c))
        cell.font = Font(bold=True, size=10, color="FFFFFFFF")
        cell.fill = FILL_HDR
        cell.alignment = _a("center", "center", True)
        cell.border = BOX
    for i, row in enumerate(df.itertuples(index=False), hr + 1):
        for j, v in enumerate(row, 1):
            cell = ws.cell(i, j, None if pd.isna(v) else v)
            cell.font = Font(size=10)
            cell.alignment = _a("left", "center", False)
            cell.border = BOX
            if df.columns[j - 1] in p_cols and isinstance(v, float):
                cell.number_format = "0.00E+00"
        if (i - hr) % 2 == 0:
            for j in range(1, len(df.columns) + 1):
                ws.cell(i, j).fill = FILL_LIGHT
    # 列宽
    for j, c in enumerate(df.columns, 1):
        vals = [str(c)] + [("" if pd.isna(v) else str(v)) for v in df[c].head(200)]
        w = max(sum(2 if ord(ch) > 127 else 1 for ch in s) for s in vals)
        ws.column_dimensions[get_column_letter(j)].width = min(42, max(10, w + 2))
    ws.freeze_panes = ws.cell(hr + 1, 1)
    return hr + len(df) + 2


def sheet_overview(wb: Workbook):
    ws = wb.active
    ws.title = "00_总览"
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 96
    r = 1
    ws.cell(r, 1, "阶段 6｜发布时间切片下的岗位关键词与技术栈变化").font = Font(bold=True, size=15)
    r += 1
    ws.cell(r, 1, "窗口 2025-01 ~ 2026-08-18 ｜ 四类重点岗位（Agent/前端/后端/测试）｜ 文本去重 n=3,287 ｜ 主索引=published_at ｜ 关键词口径沿用阶段 5（242 词 / 19 类）").font = Font(size=9, color="FF595959")
    r += 2

    def block(title, lines):
        nonlocal r
        ws.cell(r, 1, title).font = Font(bold=True, size=11, color="FF2E5A88")
        r += 1
        for ln in lines:
            c = ws.cell(r, 1, ln)
            c.font = Font(size=10)
            c.alignment = _a(wrap=True)
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
            ws.row_dimensions[r].height = 30 if len(ln) > 60 else 16
            r += 1
        r += 1

    block("一、结论（样本内份额/结构变化，不代表市场需求增长）", [
        "1. 2025 → 2026（1–8 月），19 个技术类别中 7 个覆盖率变化通过 BH-FDR<0.05；242 个词中 43 个通过。",
        "2. 大类：大模型 19.9%→52.7%（+32.8pp）、AI 框架 15.1%→24.5%（+9.4pp）、系统基础 +6.3pp、微调 +3.9pp、推理 +1.7pp；前端基础 15.1%→8.6%（−6.5pp）、后端框架 −3.2pp。",
        "3. 词级上升 Top：agent +30.2pp、大模型 +27.1、go +13.9、评测 +12.1、rag +11.5、python +11.2、推理 +10.0、算法 +9.5、prompt +9.3、function calling +9.2、上下文 +8.9、多模态 +7.2。",
        "4. 词级下降（FDR<0.05）：html −5.6、css −3.7、设计模式 −3.2、spring mvc −1.6、sass −0.7。",
        "5. 涨幅里 58% 来自「岗位构成变化」而非「同族要求变严」：Agent 岗占比 7.9%（63/801）→31.1%（774/2,486）。shift-share：大模型 Δ+32.8pp = 构成 +19.2 + 族内 +13.6；AI 框架 +9.4pp 中 91.5% 是构成；编程语言 +3.3pp 全部来自族内（python/go 在各类岗位里都变多）。",
        "6. 剔除构成后仍在涨的族内项：大模型 +13.6pp、系统基础 +4.9pp、编程语言 +3.9pp；测试类 −2.5pp 是构成(−7.1) 与族内(+4.6) 相抵，不能写成「测试要求下降」。",
        "7. 词典外新词（token 口径，2026 年新出现 ≥15 篇）：harness 91 篇、codex 77 篇、幻觉 49 篇、openclaw 30 篇。",
        "8. 稳健性：大模型类在 5 种口径下 +25.6~+36.9pp；前端基础均为负；测试类符号不稳（官网 −3.4 / 牛客 +0.5），不解读。",
    ])

    key = pd.DataFrame([
        ("主分析语料", "3,287 条（四类 × 窗口 × 文本去重）；未去重对照 4,846 条"),
        ("年度样本", "2025 年 801 条 ｜ 2026 年 1–8 月 2,486 条"),
        ("季度样本", "126 / 218 / 244 / 213 / 887 / 638 / 961（2026Q3 仅 8 月 1–18 日）"),
        ("词表口径", "242 词 / 19 类（阶段4 基础 225 + 阶段5 扩展 17）；全文别名正则匹配"),
        ("显著词", "43 / 242（BH-FDR<0.05）"),
        ("显著类别", "7 / 19（大模型、AI框架、系统基础、微调、推理、后端框架、前端基础）"),
        ("岗位构成漂移", "Agent 7.9%→31.1%；官网 39.7%→67.9%；牛客 60.3%→32.1%"),
        ("核心分解", "大模型 +32.8pp = 岗位构成 +19.2pp + 同族内 +13.6pp（构成占 58.4%）"),
    ], columns=["指标", "取值"])
    ws.cell(r, 1, "二、关键数字").font = Font(bold=True, size=11, color="FF2E5A88")
    r += 1
    r = write_table(ws, key, "", "", start_row=r)

    block("三、方法口径", [
        "样本：阶段4/5 清洗表 job_family4∈{Agent,前端,后端,测试}，pub_date∈[2025-01-01, 2026-08-18]，date_valid=1；主分析=record_id∈阶段4 jd_tokens（文本去重）。",
        "覆盖率：一条 JD 命中该词（或该类别任一词）的占比；类别命中会高估覆盖，仅作大类视图。",
        "检验：两比例卡方（期望<5 用 Fisher 精确）+ BH-FDR；趋势=Cochran-Armitage（季度序号 0..6）；分解=shift-share（构成效应 Σ(w26−w25)p25 + 族内效应 Σw26(p26−p25)）。",
        "稳健性对照：未去重 4,846 / 仅官网 / 仅牛客 / 剔除 2026-07 / 主口径。",
        "2025 年季度样本 126–244 条、Agent 族 2025 年仅 63 条、月度多月 <60 条 → 季度/月度只作展示轴，主推断是 2025 全年 vs 2026 年 1–8 月。",
    ])
    block("四、局限", [
        "单次快照 + 存量右截断（半衰期约 159 天）→ 条数下降不代表需求下降，只能读样本内份额变化。",
        "2026Q3 仅含 8 月 1–18 日（961 条），2026 年不等长于 2025 年全年（2026 仅 8 个月）。",
        "来源结构漂移（官网 39.7%→67.9%）：官网与牛客 JD 写法不同，已按来源分层的稳健性对照（见 15_稳健性）。",
        "词典固定，新词靠 token 口径补充（12/13 页），中文 token 含模板/泛词噪声。",
    ])
    block("五、本工作簿页面", [
        "01_数据字典 ｜ 02–04_样本量与构成 ｜ 05_类别对比 ｜ 06_词级对比 ｜ 07–08_趋势 ｜ 09–10_结构分解 ｜ 11_族内分层 ｜ 12–13_新词 ｜ 14_月度序列 ｜ 15_稳健性 ｜ 16_图表说明",
        "原始明细：output/*.csv（17 张表）、data/base_3287.csv.gz、data/hits_terms_3287.csv.gz、figures/*.png",
    ])
    ws.sheet_view.showGridLines = False


def main():
    wb = Workbook()
    sheet_overview(wb)

    specs = [
        ("01_数据字典", "01_数据字典.csv", "字段清单、覆盖率与本阶段用途", ""),
        ("02_样本量_季度x岗位族", "02_样本量_季度x岗位族.csv", "季度 × 四类岗位（主分析语料，文本去重 3,287 条）", ""),
        ("03_样本量_季度x来源", "03_样本量_季度x来源.csv", "季度 × 来源平台（official=官网，nowcoder=牛客）；来源结构逐季漂移，是混杂因素", ""),
        ("04_年度构成对比", "04_年度对比_岗位族与来源.csv", "2025 全年 vs 2026 年 1–8 月：岗位族占比与来源占比", ""),
        ("05_类别_2025vs2026", "07_年度对比_类别.csv", "19 个技术类别覆盖率对比；p=两比例检验，p_fdr=BH-FDR，sig_fdr05=是否显著", "按 diff_pp 降序；类别命中=类内任一词命中", ("p", "p_fdr")),
        ("06_词级_2025vs2026", "08_年度对比_词.csv", "242 个技术词覆盖率对比（按 diff_pp 降序）；含 95% Wilson 区间", "sig_fdr05=是 表示 BH-FDR<0.05", ("p", "p_fdr")),
        ("07_类别_季度趋势", "09_趋势_类别.csv", "Cochran-Armitage 趋势检验（季度 0..6）；slope_pp_per_q=每季度覆盖率斜率", "2026Q3 仅含 8 月，趋势偏保守", ("p", "p_fdr")),
        ("08_词级_季度趋势", "10_趋势_词.csv", "242 个词的季度趋势检验（按斜率降序）；sig_fdr05 为 BH-FDR<0.05", "与年度对比方向一致者更可信", ("p", "p_fdr")),
        ("09_结构分解_类别", "11_shift_share_类别.csv", "覆盖率变化 = 岗位构成效应 + 同族内要求变化（pp）；series 恒等：delta = comp + within", ""),
        ("10_结构分解_词", "12_shift_share_词.csv", "242 个词的 shift-share 分解（按 delta_pp 降序）；composition_share=构成效应/总变化", ""),
        ("11_族内分层_词级", "13_族内分层_词级.csv", "词 × 岗位族 × 年度的覆盖率明细，供核对分解与做族内解读", ""),
        ("12_新词_上升下降", "14_新词上升下降_token口径.csv", "阶段4 分词 token 口径（2025 vs 2026 文档出现率，出现≥30 篇）；in_lexicon=是否在 242 词表内；script=en/cn；中文 token 含模板/泛词噪声", ""),
        ("13_2026新出现token", "15_2026新出现token.csv", "2025 年未出现、2026 年 ≥15 篇的 token（英文或词表内），按 2026 文档数降序", ""),
        ("14_月度序列_类别", "16_月度序列_类别.csv", "月度 × 类别覆盖率（2025-01 ~ 2026-08）；2025 年月度样本 22–140 条，仅示方向", ""),
        ("15_稳健性_类别", "17_稳健性_类别.csv", "5 种口径下 19 个类别的 2025 vs 2026 差异（pp）与 p：主口径/未去重/仅官网/仅牛客/剔除2026-07", "看方向是否一致，不看绝对值", ("p",)),
    ]
    for sheet, fn, title, note, *rest in specs:
        pcols = rest[0] if rest else ()
        ws = wb.create_sheet(sheet)
        df = read(fn)
        write_table(ws, df, title, note, p_cols=pcols)
        ws.sheet_view.showGridLines = False

    # 图表说明页
    ws = wb.create_sheet("16_图表说明")
    figs = pd.DataFrame([
        ("fig1_样本量与构成.png", "四类重点岗位季度样本量（按发布时间，文本去重 n=3,287）", "季度样本 126–244（2025）/ 638–961（2026）；Agent 柱高占比逐季上升"),
        ("fig2_类别覆盖率_2025vs2026.png", "19 个技术类别 JD 覆盖率：2025 vs 2026（1–8 月）", "哑铃图；* 为 FDR<0.05；大模型 +32.8pp 最长，前端基础 −6.5pp"),
        ("fig3_词级变化_top20.png", "覆盖率上升/下降最大的技术关键词（FDR<0.05）", "上升 14 个 / 下降 5 个；agent、大模型、go、评测、rag 领先"),
        ("fig4_类别_季度热力图.png", "各类别 JD 覆盖率的季度走势（%，按 2026 覆盖率降序）", "大模型 20→28→42→53→62 持续上行；前端基础 15→13→13→6→6 下行"),
        ("fig5_shift_share_分解.png", "覆盖率变化的结构分解：构成效应 vs 族内效应", "大模型：构成 19.2 + 族内 13.6；AI框架：构成 8.6 + 族内 0.8"),
        ("fig6_月度趋势_代表类别.png", "代表类别的月度覆盖率与当月样本量", "2026-07 单月样本 796 条为峰值；月度曲线仅示方向"),
    ], columns=["文件", "图名", "读法要点"])
    write_table(ws, figs, "图表清单与图注", "文件位置：阶段6_时间切片分析/figures/")
    ws.sheet_view.showGridLines = False

    wb.save(XLSX)
    print("saved", XLSX)


if __name__ == "__main__":
    main()
