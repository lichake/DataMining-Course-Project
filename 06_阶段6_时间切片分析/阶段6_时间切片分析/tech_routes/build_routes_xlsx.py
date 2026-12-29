# -*- coding: utf-8 -*-
"""把 tech_routes/output/*.csv 汇总成工作簿：四类岗位技术栈变化路线.xlsx"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

BASE = Path(__file__).resolve().parent
OUT = BASE / "output"
XLSX = BASE / "四类岗位技术栈变化路线.xlsx"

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
    if note:
        ws.cell(start_row + 1, 1, note).font = Font(size=9, color="FF595959")
        ws.cell(start_row + 1, 1).alignment = _a(wrap=True)
    hr = start_row + (3 if note else 2)
    for j, c in enumerate(df.columns, 1):
        cell = ws.cell(hr, j, str(c))
        cell.font = Font(bold=True, size=10, color="FFFFFFFF")
        cell.fill = FILL_HDR
        cell.alignment = _a("center", "center", True)
        cell.border = BOX
    for i, row in enumerate(df.itertuples(index=False), hr + 1):
        for j, v in enumerate(row, 1):
            cell = ws.cell(i, j, None if (pd.isna(v) if not isinstance(v, (list, tuple)) else False) else v)
            cell.font = Font(size=10)
            cell.alignment = _a("left", "center", False)
            cell.border = BOX
            if df.columns[j - 1] in p_cols and isinstance(v, float):
                cell.number_format = "0.00E+00"
        if (i - hr) % 2 == 0:
            for j in range(1, len(df.columns) + 1):
                ws.cell(i, j).fill = FILL_LIGHT
    for j, c in enumerate(df.columns, 1):
        vals = [str(c)] + [("" if pd.isna(v) else str(v)) for v in df[c].head(200)]
        w = max(sum(2 if ord(ch) > 127 else 1 for ch in s) for s in vals)
        ws.column_dimensions[get_column_letter(j)].width = min(46, max(10, w + 2))
    ws.freeze_panes = ws.cell(hr + 1, 1)
    return hr + len(df) + 2


def sheet_overview(wb: Workbook):
    ws = wb.active
    ws.title = "00_总览"
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 92
    ws.column_dimensions["C"].width = 56
    ws.sheet_view.showGridLines = False
    r = 1
    ws.cell(r, 1, "阶段 6 延伸｜四类岗位技术栈变化路线（Tech Stack Routes）").font = Font(bold=True, size=15)
    r += 1
    ws.cell(r, 1, "时间窗 2025-01 ~ 2026-08-17（按发布时间）｜四类重点岗位 ｜ 文本去重 n=3,287 ｜ 词口径沿用阶段 6（242 词 / 19 类全文别名匹配）").font = Font(size=9, color="FF595959")
    r += 2
    ws.cell(r, 1, "一、四条路线（格式：xxx → xxx → ...）").font = Font(bold=True, size=11, color="FF2E5A88")
    r += 1
    rt = read("07_路线汇总.csv")
    hdr = ["岗位族", "技术栈变化路线", "节点证据（2025 全年 → 2026 年 7–8 月覆盖率）"]
    for j, h in enumerate(hdr, 1):
        c = ws.cell(r, j, h)
        c.font = Font(bold=True, size=10, color="FFFFFFFF")
        c.fill = FILL_HDR
        c.alignment = _a("center", "center", True)
        c.border = BOX
    r += 1
    for _, row in rt.iterrows():
        ws.cell(r, 1, row["岗位族"]).font = Font(bold=True, size=11, color="FF1A1A1A")
        ws.cell(r, 2, row["技术栈变化路线"]).font = Font(bold=True, size=10)
        ws.cell(r, 3, row["节点证据"])
        for j in range(1, 4):
            ws.cell(r, j).alignment = _a("left", "center", True)
            ws.cell(r, j).border = BOX
        ws.row_dimensions[r].height = 46
        r += 1
    r += 1

    def block(title, lines, height=20):
        nonlocal r
        ws.cell(r, 1, title).font = Font(bold=True, size=11, color="FF2E5A88")
        r += 1
        for ln in lines:
            c = ws.cell(r, 1, ln)
            c.font = Font(size=10)
            c.alignment = _a(wrap=True)
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
            ws.row_dimensions[r].height = height if len(ln) > 55 else 16
            r += 1
        r += 1

    block("二、怎么读这张表", [
        "1. 每个岗位族给一条 3–4 个节点的路线，节点按「2025 已高/在退 → 2026 上升最快/新出现」排序；节点名是主题，括号里是代表词的 JD 覆盖率（2025 全年 → 2026 年 7–8 月）。",
        "2. 时间切片：S1=2025 全年（2025Q1–Q4）、S2=2026 上半年（Q1–Q2）、S3=2026 年 7–8 月（数据截至 2026-08-17）。族内样本：Agent 63/433/341、前端 217/329/164、后端 314/521/284、测试 207/242/172。",
        "3. 统计：族内 2025 vs 2026 两比例检验（卡方，期望<5 用 Fisher）+ BH-FDR（242 词内校正）；另看官网/牛客分层是否同向、三期是否单调。",
        "4. 结论只写「样本内 JD 技术词覆盖率变化」，不写「市场需求增长」；词表固定 242 词，2026 新工具词看 token 口径补充。",
    ], height=34)
    block("三、四条路线一句话版", [
        "Agent：模型/微调基础（PyTorch/TensorFlow/LoRA/Qwen 退）→ Prompt/RAG/Function Calling 应用 → MCP/上下文/评测/Go·Java·C++ 工程化 → Harness/Claude Code/Codex 工具链。",
        "前端：HTML/CSS/JS + Vue/React → 性能优化/跨端（Flutter/Electron）→ Android/iOS 移动端（Kotlin/Swift）→ 大模型/Agent 接入。",
        "后端：Java/Spring（Spring MVC/设计模式等写法退）→ Go + 高并发/分布式 → 大模型/Agent 接入（RAG/推理/评测）。",
        "测试：功能测试/用例（基线）→ 自动化测试（Python）→ 测试开发/工程化（CI/CD、性能、Go、Docker）→ 大模型评测/Agent 测试（评测、RAG）。",
    ], height=30)
    block("四、必须同时说明的局限", [
        "1. 2025 年样本薄（Agent 仅 63 条）：Agent 族词级 FDR 后 0 个显著词；词级结论是探索性的，靠「效应量大 + 官网/牛客同向 + 三期单调」三条一起撑；类别级检验可看 04 表。",
        "2. 来源结构漂移：2026Q2 以牛客为主（前端 Q2 仅 88 条），故 2026 上半年合并成一期、以 7–8 月为最新期。前端 html/css 总体下降主要来自牛客侧（48.5→33.8），官网侧未降（26.4→30.1），因此只能写「页面基础词相对重要性下降」，不能写「全网前端不再要求 HTML」。",
        "3. 前端族口径包含客户端/移动端岗位（标题含客户端/Android/iOS 等：2025 占 35.9%、2026 占 43.0%）；Kotlin/Swift 上升 = 占比变化 + 组内要求提高（移动端组内 Kotlin 17.9→38.7）共同作用，见 06/07 页。",
        "4. 2026 年 7–8 月含 7 月采集尖峰（796 条，占 2026 年 32%）；两来源方向一致性、未去重对照见 02 页两来源列与阶段 6 稳健性表。",
        "5. token 新词为 jieba 切词精确匹配，中文复合词会被切分（如「回归测试」），中文新词以词典口径为准。",
    ], height=42)
    block("五、工作簿页面", [
        "01_路线汇总 ｜ 02_节点证据 ｜ 03_全词检验（族×年，242 词）｜ 04_类别族内检验 ｜ 05_新词_token ｜ 06_前端子组样本量 ｜ 07_前端子组词覆盖 ｜ 图在 figures/",
    ])


def main():
    wb = Workbook()
    sheet_overview(wb)
    specs = [
        ("01_路线汇总", "07_路线汇总.csv", "四条岗位技术栈路线及节点证据", "「节点证据」=每个节点里变化最大的 3 个词（2025 全年 → 2026 年 7–8 月覆盖率）", ()),
        ("02_节点证据", "03_节点证据.csv", "路线节点用到的 75 个词：三期覆盖率、检验、来源一致性", "fdr=族内 242 词 BH 校正；两来源同向=官网与牛客 2025→2026 方向一致（NA 表示某来源样本<5）", ("p(2025vs2026)", "fdr")),
        ("03_全词检验", "03_全词_族x年检验.csv", "242 词 × 4 族：2025 vs 2026 覆盖率、差值、p、FDR", "按族内 diff_pp 降序；sig_fdr05=是 才可称统计显著", ("p", "fdr")),
        ("04_类别族内检验", "04_类别_族内检验.csv", "19 类 × 4 族：2025 vs 2026 覆盖率变化与 BH-FDR", "类别=类内任一词命中，会高估覆盖；只作大类视图", ("p", "fdr")),
        ("05_新词_token", "05_新词_token.csv", "词典外英文新词：各族 2025/2026 出现率（token 精确匹配）", "仅列 2025+2026 合计 ≥8 篇的候选；中文复合词会漏切", ()),
        ("06_前端子组样本量", "06_前端子组_样本量.csv", "前端族按标题拆 Web/其他 vs 客户端/移动：样本量与占比", "客户端/移动=标题含 Android/iOS/客户端/鸿蒙/Flutter/移动端/kotlin/Swift", ()),
        ("07_前端子组词覆盖", "06_前端子组_Webvs移动.csv", "前端两个子组的关键词 2025 vs 2026 覆盖率", "组内对比，避免「移动端岗位变多」误读为「所有前端都要求 Kotlin」", ()),
    ]
    for sheet, fn, title, note, pcols in specs:
        ws = wb.create_sheet(sheet)
        ws.sheet_view.showGridLines = False
        df = read(fn)
        write_table(ws, df, title, note, start_row=1, p_cols=pcols)
    wb.save(XLSX)
    print(f"saved {XLSX}  sheets={len(wb.sheetnames)}")


if __name__ == "__main__":
    main()
