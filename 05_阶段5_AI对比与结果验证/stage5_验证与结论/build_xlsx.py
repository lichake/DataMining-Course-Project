# -*- coding: utf-8 -*-
"""阶段 5 交付物 Excel 生成器：把 output/*.csv + narrative5.json 汇总成 16 页工作簿。

用法：
    python build_xlsx.py
    python build_xlsx.py --out 自定义.xlsx
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

BASE = Path(__file__).resolve().parent
OUT = BASE / "output"

NAVY, LIGHT, ACC = "2E5A88", "E8EEF5", "B5462F"
_THIN = Side(style="thin", color="000000")
BOX = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
FILL_NAVY = PatternFill("solid", fgColor="FF" + NAVY)
FILL_LIGHT = PatternFill("solid", fgColor="FF" + LIGHT)


def _f(bold=False, size=10, color="000000"):
    return Font(bold=bold, size=size, color=None if color.upper() == "000000" else "FF" + color.upper())


def _a(h="left", v="center", wrap=False):
    return Alignment(horizontal=h, vertical=v, wrap_text=wrap)


STYLES = {
    "title": dict(font=_f(True, 15, "1A1A1A"), al=_a()),
    "sub": dict(font=_f(False, 10, "595959"), al=_a(wrap=True)),
    "block": dict(font=_f(True, 11, NAVY), al=_a()),
    "th": dict(font=_f(True, 10, "FFFFFF"), fill=FILL_NAVY, al=_a("center", wrap=True), border=BOX),
    "thLeft": dict(font=_f(True, 10, "FFFFFF"), fill=FILL_NAVY, al=_a("left", wrap=True), border=BOX),
    "tdL": dict(font=_f(), al=_a(wrap=True), border=BOX),
    "tdTop": dict(font=_f(False, 9), al=_a(v="top", wrap=True), border=BOX),
    "tdC": dict(font=_f(False, 9), al=_a("center", wrap=True), border=BOX),
    "tdR": dict(font=_f(False, 9), al=_a("right", wrap=True), border=BOX, fmt="0.0"),
    "tdInt": dict(font=_f(False, 9), al=_a("right"), border=BOX, fmt="#,##0"),
    "kpiName": dict(font=_f(True, 10), fill=FILL_LIGHT, al=_a(), border=BOX),
    "kpiNum": dict(font=_f(True, 12, "1F3F63"), al=_a("right"), border=BOX, fmt="#,##0"),
    "note": dict(font=_f(False, 10, "333333"), al=_a(wrap=True)),
    "small": dict(font=_f(False, 9, "6B6B6B"), al=_a(wrap=True)),
    "qa": dict(font=_f(False, 10, "1A1A1A"), al=_a(v="top", wrap=True), border=BOX),
    "qq": dict(font=_f(True, 10), fill=FILL_LIGHT, al=_a(v="top", wrap=True), border=BOX),
    "quote": dict(font=_f(False, 10, "1A1A1A"), fill=FILL_LIGHT, al=_a(v="top", wrap=True), border=BOX),
    "verdict": dict(font=_f(True, 9, "1F3F63"), al=_a(v="top", wrap=True), border=BOX),
    "alert": dict(font=_f(True, 10, ACC), al=_a(wrap=True), border=BOX),
}


def C(v, style):
    return {"v": v, "style": style}


def disp_w(s) -> int:
    return sum(2 if ord(ch) > 255 else 1 for ch in str(s if s is not None else ""))


def lines_for(text, width) -> int:
    avail = max((width or 10) - 1, 4)
    return sum(max(1, math.ceil(disp_w(seg) / avail)) for seg in str(text if text is not None else "").split("\n"))


def height_for(cells, widths, size=10) -> int:
    lines = 1
    for c, w in zip(cells, widths):
        lines = max(lines, lines_for(c, w))
    return min(math.floor((lines * size * 1.55 + 12) * 4 / 3 + 0.5), 560)


def add_sheet(wb, name, rows, merges=(), cols=None, heights=None, freeze=None):
    ws = wb.create_sheet(name)
    for ri, row in enumerate(rows, start=1):
        for ci, c in enumerate(row, start=1):
            if c is None:
                continue
            st = STYLES[c["style"]]
            cell = ws.cell(row=ri, column=ci, value=c["v"])
            cell.font = st["font"]
            cell.alignment = st["al"]
            if st.get("fill") is not None:
                cell.fill = st["fill"]
            if st.get("border") is not None:
                cell.border = st["border"]
            if st.get("fmt"):
                cell.number_format = st["fmt"]
    for m in merges:
        ws.merge_cells(m)
    for k, w in (cols or {}).items():
        ws.column_dimensions[k].width = round(w * 0.95, 1)
    for k, h in (heights or {}).items():
        ws.row_dimensions[int(k)].height = round(h * 0.75, 2)
    if freeze:
        ws.freeze_panes = freeze
    return ws


# ------------------------------------------------------------------ 工具
COLS = list("ABCDEFGHIJKL")


def add_table(rows, heights, header, data, widths, styles=None, size=9.5, hdr_row=None):
    """往 rows 里追加一张表，并顺手算行高。返回 (表头行号, 末行行号)。"""
    styles = styles or ["tdL"] * len(header)
    hdr_row = hdr_row or (len(rows) + 1)
    rows.append([C(h, "th") for h in header])
    for r in data:
        rows.append([C(v, styles[i]) for i, v in enumerate(r)])
        heights[len(rows)] = height_for(r, widths, size)
    heights[hdr_row] = height_for(header, widths, 10)
    return hdr_row, len(rows)


def block(rows, merges, heights, text, ncol, width, style="block"):
    rows.append([C(text, style)] + [None] * (ncol - 1))
    merges.append(f"A{len(rows)}:{COLS[ncol - 1]}{len(rows)}")
    heights[len(rows)] = height_for([text], [width], 11 if style == "block" else 10)


# ------------------------------------------------------------------ 各页
def page00(N, meta):
    rows, merges, heights = [], [], {}
    rows.append([C("阶段 5 交付｜AI 对比、结果验证与研究结论", "title"), None, None, None])
    rows.append([C(N["meta"]["副标题"], "sub"), None, None, None])
    rows.append([None] * 4)
    merges += ["A1:D1", "A2:D2"]
    heights[1], heights[2] = 34, 34

    block(rows, merges, heights, "一、一句话结论", 4, 130)
    rows.append([C(N["总览"]["一句话"], "quote"), None, None, None])
    merges.append(f"A{len(rows)}:D{len(rows)}")
    heights[len(rows)] = height_for([N["总览"]["一句话"]], [126], 10)
    rows.append([None] * 4)

    block(rows, merges, heights, "二、关键数字", 4, 130)
    kpi = [
        ["74,655", "主数据集 JD 总量 / 公司数 2,333 家（官网 45.9%、牛客 28.6%、猎聘 17.9%、BOSS 7.5%）"],
        ["30,460", "计算机相关岗位（占清洗后 70,742 条的 43.1%），文本去重后 25,273 条"],
        ["5,743", "四类岗位去重语料：Agent 1,074 / 前端 1,144 / 后端 1,952 / 测试 1,573（未去重 7,674 条）"],
        ["74 行 / 60 条", "AI 技能词对比明细行数（四类合计）/ 分类复核抽样条数"],
        ["75.0% / 82.5%", "分类复核整体合理率 / 四类岗位合理率（33/40）"],
    ]
    for k in kpi:
        rows.append([C(k[0], "kpiName"), C(k[1], "tdL"), None, None])
        merges.append(f"B{len(rows)}:D{len(rows)}")
        heights[len(rows)] = height_for([k[1]], [114], 10)
    rows.append([None] * 4)

    block(rows, merges, heights, "三、八条要点", 4, 130)
    for i, t in enumerate(N["总览"]["要点"], 1):
        rows.append([C(f"{i}", "tdC"), C(t, "qa"), None, None])
        merges.append(f"B{len(rows)}:D{len(rows)}")
        heights[len(rows)] = height_for([t], [118], 10)
    rows.append([None] * 4)

    block(rows, merges, heights, "四、交付物索引", 4, 130)
    data = [[a, b] for a, b in N["总览"]["交付物"]]
    for r in data:
        rows.append([C(r[0], "qq"), C(r[1], "tdL"), None, None])
        merges.append(f"B{len(rows)}:D{len(rows)}")
        heights[len(rows)] = height_for([r[1]], [118], 10)

    return dict(name="00_总览", rows=rows, merges=merges, heights=heights,
                cols={"A": 22, "B": 46, "C": 34, "D": 34})


def page01(N, rec):
    rows, merges, heights = [], [], {}
    rows.append([C("AI 提问记录｜一次可复现的对照实验", "title"), None, None])
    rows.append([C("四类岗位各提问一次，除【类别】外 prompt 完全一致；单轮、不追问、可以原样复现。"
                   "要换成自己向指定模型提问的结果，覆盖 ai_answers/*.txt 与 ai_record.json 后重跑 run_all.py 即可。", "sub"), None, None])
    rows.append([None] * 3)
    merges += ["A1:C1", "A2:C2"]
    heights[1], heights[2] = 34, 30

    block(rows, merges, heights, "一、实验参数（对应 ai_record.json）", 3, 130)
    fields = [("实验编号", rec.get("实验编号", "")), ("提问时间", rec.get("提问时间", "")),
              ("模型", rec.get("模型", "")), ("是否联网", rec.get("是否联网", "")),
              ("参数设置", rec.get("参数设置", "")), ("提问方式", rec.get("提问方式", "")),
              ("记录人 / 用途", rec.get("记录人", ""))]
    for k, v in fields:
        rows.append([C(k, "kpiName"), C(v, "qa"), None])
        merges.append(f"B{len(rows)}:C{len(rows)}")
        heights[len(rows)] = height_for([v], [112], 10)
    rows.append([None] * 3)

    block(rows, merges, heights, "二、统一 prompt 模板", 3, 130)
    rows.append([C(rec.get("prompt模板", ""), "quote"), None, None])
    merges.append(f"A{len(rows)}:C{len(rows)}")
    heights[len(rows)] = height_for([rec.get("prompt模板", "")], [128], 10)
    rows.append([None] * 3)

    block(rows, merges, heights, "三、四类岗位的实际提问", 3, 130)
    add_table(rows, heights, ["岗位类别", "prompt 原文", "回答文件"],
              [[f, rec["prompts"][f], rec["回答文件"][f]] for f in ["Agent", "前端", "后端", "测试"]],
              [12, 96, 22], styles=["tdC", "tdL", "tdL"], size=9.5)
    rows.append([None] * 3)

    block(rows, merges, heights, "四、设计说明", 3, 130)
    for t in N["提问记录"]["说明"]:
        rows.append([C(t, "qa"), None, None])
        merges.append(f"A{len(rows)}:C{len(rows)}")
        heights[len(rows)] = height_for([t], [128], 10)
    rows.append([None] * 3)

    block(rows, merges, heights, "五、可控性（为什么这样问）", 3, 130)
    for t in N["提问记录"]["统一性"]:
        rows.append([C("· " + t, "qa"), None, None])
        merges.append(f"A{len(rows)}:C{len(rows)}")
        heights[len(rows)] = height_for([t], [126], 10)
    rows.append([None] * 3)

    block(rows, merges, heights, "六、这个设计不能证明什么", 3, 130)
    for t in N["提问记录"]["局限"]:
        rows.append([C(t, "alert"), None, None])
        merges.append(f"A{len(rows)}:C{len(rows)}")
        heights[len(rows)] = height_for([t], [126], 10)

    return dict(name="01_AI提问记录", rows=rows, merges=merges, heights=heights,
                cols={"A": 12, "B": 96, "C": 22})


def page02(N, rec, ans, ai_terms):
    rows, merges, heights = [], [], {}
    rows.append([C("AI 回答原文与技能词抽取结果", "title"), None, None, None])
    rows.append([C("回答原文照录（仅清理空行）；技能词由与阶段 4 同一份词典（225 词 + 17 个扩展词）抽取，抽取结果与 03 页逐词对应。", "sub"), None, None, None])
    rows.append([None] * 4)
    merges += ["A1:D1", "A2:D2"]
    heights[1], heights[2] = 34, 30

    block(rows, merges, heights, "一、四类回答", 4, 130)
    data = []
    for f in ["Agent", "前端", "后端", "测试"]:
        data.append([f, ans[f], "、".join(ai_terms[f]), len(ai_terms[f])])
    add_table(rows, heights, ["岗位类别", "模型回答原文", "抽出的技能词（规范名）", "词数"],
              data, [12, 76, 40, 8], styles=["tdC", "tdL", "tdL", "tdC"], size=9.5)
    rows.append([None] * 4)
    block(rows, merges, heights, "二、说明", 4, 130)
    for t in ["① 四段回答都是同一个模型、同一个模板、同一天（2026-12-14 22:52）产出的，没有任何人工改写。",
              "② 抽取时先跑技术词典整词匹配（「Function Calling」「Spring Boot」这类多词术语不会被切碎），再用 jieba 补漏；词典没收录的工具名（Milvus、Faiss、vLLM、JMeter、Pytest、禅道…）由 lexicon/ai_extra_terms.json 兜底匹配。",
              "③ 顺带说一句：AI 回答里出现过的「Python」「Go」「Linux」这类词，也都在 03 页的对比里，因此在「AI 有没有提到」这一列是「是」——但 03 页只统计可归入词表的技能词，未使用的泛化表述不计入。"]:
        rows.append([C(t, "qa"), None, None, None])
        merges.append(f"A{len(rows)}:D{len(rows)}")
        heights[len(rows)] = height_for([t], [126], 10)

    return dict(name="02_AI回答原文", rows=rows, merges=merges, heights=heights,
                cols={"A": 12, "B": 76, "C": 40, "D": 8})


def page03(detail):
    rows, merges, heights = [], [], {}
    rows.append([C("AI 技能词 vs 真实 JD：逐词对比（全文匹配口径）", "title"), None, None, None])
    rows.append([C("覆盖率=该类 5,743 篇去重 JD 中命中该词的文档占比（全文别名匹配，大小写不敏感）；"
                   "「阶段 4 口径」为分词后的 token 覆盖率，含空格的多词术语在阶段 4 词表统计中被拆开，故为「—」。", "sub"), None, None, None])
    rows.append([None] * 5)
    merges += ["A1:I1", "A2:I2"]
    heights[1], heights[2] = 34, 44

    d = detail.copy()
    data = [[r["岗位类别"], r["技能词"], r["技能类别"], r["本类覆盖率%"], r["其他类最高覆盖率%"],
             r["属本类特征词"], r["阶段4词表口径覆盖率%"], r["判定"], r["说明"]] for _, r in d.iterrows()]
    add_table(rows, heights, ["岗位类别", "技能词", "技能类别", "本类覆盖率%", "他类最高%", "本类特征词",
                               "阶段4口径%", "判定", "说明"],
              data, [10, 14, 10, 11, 10, 10, 11, 22, 56],
              styles=["tdC", "tdL", "tdC", "tdR", "tdR", "tdC", "tdC", "tdL", "tdTop"], size=9.5, hdr_row=4)
    return dict(name="03_AI技能对比", rows=rows, merges=merges, heights=heights,
                cols={"A": 10, "B": 14, "C": 10, "D": 11, "E": 10, "F": 10, "G": 11, "H": 22, "I": 56},
                freeze="A5")


def page04(summary, missed):
    rows, merges, heights = [], [], {}
    NC = 9
    rows.append([C("AI 遗漏了什么：真实 Top15 技能词覆盖情况", "title"), None, None])
    rows.append([C("真实 Top15 仅取阶段 4 技术词典词条（避免扩展词干扰），按本类覆盖率排序；「AI 是否提及」= 该词是否出现在对应那一类的 AI 回答里。", "sub"), None, None])
    rows.append([None] * 3)
    merges += ["A1:I1", "A2:I2"]
    heights[1], heights[2] = 34, 44

    block(rows, merges, heights, "一、四类汇总", NC, 102)
    data = [[r["岗位类别"], r["AI提及技能词数"], r["一致(≥20%)"], r["基本一致(8–20%)"], r["偏弱(2–8%)"],
             r["未见(<2%)"], r["命中率%(≥8%)"], r["AI覆盖真实Top15数"], r["真实Top15覆盖率%(召回)"]]
            for _, r in summary.iterrows()]
    add_table(rows, heights, ["岗位类别", "AI 提及词数", "一致", "基本一致", "偏弱", "未见",
                               "命中率%", "Top15 命中", "Top15 召回%"],
              data, [10, 11, 7, 9, 7, 7, 9, 10, 12],
              styles=["tdC"] + ["tdInt"] * 6 + ["tdC", "tdR"], size=9.5)
    rows.append([None] * 3)

    block(rows, merges, heights, "二、真实 Top15 明细（缺失=AI 未提及）", NC, 102)
    data = [[r["岗位类别"], r["真实排名"], r["技能词"], r["技能类别"], r["本类覆盖率%"],
             r["其他类最高覆盖率%"], r["阶段4词表口径覆盖率%"], r["AI是否提及"]] for _, r in missed.iterrows()]
    add_table(rows, heights, ["岗位类别", "真实排名", "技能词", "技能类别", "本类覆盖率%",
                               "他类最高%", "阶段4口径%", "AI 是否提及"],
              data, [10, 8, 14, 12, 12, 11, 12, 12],
              styles=["tdC", "tdC", "tdL", "tdC", "tdR", "tdR", "tdR", "tdC"], size=9.5)
    return dict(name="04_AI遗漏高频词", rows=rows, merges=merges, heights=heights,
                cols={"A": 10, "B": 11, "C": 14, "D": 12, "E": 12, "F": 11, "G": 12, "H": 12})


def page05(edu, N):
    rows, merges, heights = [], [], {}
    rows.append([C("学历与经验：AI 概括 vs 四类真实分布", "title"), None, None])
    rows.append([C("真实分布取四类 7,674 条（未做文本去重，与阶段 3/4 一致）；百分比分母为「可判定」条数。"
                   "「自动判定」由规则给出，「人工补注」是对该判定的解释。", "sub"), None, None])
    rows.append([None] * 5)
    merges += ["A1:F1", "A2:F2"]
    heights[1], heights[2] = 34, 30

    data = []
    for _, r in edu.iterrows():
        data.append([r["岗位类别"], r["维度"], r["AI概括原文"], r["真实分布"], r["自动判定"],
                     N["学历经验说明"].get(f"{r['岗位类别']}-{r['维度']}", "")])
    add_table(rows, heights, ["岗位类别", "维度", "AI 概括原文", "真实分布（四类含去重前 7,674 条）",
                               "自动判定", "人工补注"],
              data, [10, 7, 34, 40, 34, 60],
              styles=["tdC", "tdC", "tdL", "tdL", "verdict", "tdTop"], size=9.5, hdr_row=4)
    return dict(name="05_学历经验对比", rows=rows, merges=merges, heights=heights,
                cols={"A": 10, "B": 7, "C": 34, "D": 40, "E": 34, "F": 60}, freeze="A5")


def page06(diff, N):
    rows, merges, heights = [], [], {}
    NC = 6
    rows.append([C("岗位差异：AI 的区分 vs 样本的区分", "title"), None, None])
    rows.append([C("「真实特征词」= 本类覆盖率 ≥10% 且其他三类最高覆盖率 <3% 的技能词（最多取 8 个）；「AI 独有」= 只出现在该类 AI 回答里的技能词。", "sub"), None, None])
    rows.append([None] * 4)
    merges += ["A1:D1", "A2:D2"]
    heights[1], heights[2] = 34, 30

    data = [[r["岗位类别"], r["AI独有词数"], r["AI独有技能词（其他三类未提）"],
             r["真实特征词Top8（本类≥10%且他类<3%）"], r["AI命中特征词数"], r["特征词命中率%"]] for _, r in diff.iterrows()]
    add_table(rows, heights, ["岗位类别", "AI独有词数", "AI 独有的提法", "样本特征词 Top8", "命中数", "命中率%"],
              data, [10, 9, 44, 44, 8, 9], styles=["tdC", "tdC", "tdTop", "tdTop", "tdC", "tdR"],
              size=9.5, hdr_row=4)
    rows.append([None] * 4)

    block(rows, merges, heights, "怎么读这张表", NC, 130)
    for t in N["回答解读"]["总体"]:
        rows.append([C("· " + t, "qa"), None, None, None])
        merges.append(f"A{len(rows)}:D{len(rows)}")
        heights[len(rows)] = height_for([t], [126], 10)
    return dict(name="06_岗位差异对比", rows=rows, merges=merges, heights=heights,
                cols={"A": 10, "B": 9, "C": 44, "D": 44, "E": 8, "F": 9})


def page07(v):
    rows, merges, heights = [], [], {}
    rows.append([C("高频词验证：这些词真的出现在招聘文本里吗", "title"), None, None, None])
    rows.append([C("四类各取阶段 4 词表 Top8 + 总体 Top8，共 40 行（22 个去重词）；每词给出 3 条真实片段（命中位置前后 40 字），"
                   "并自动核验片段确实包含该词。「人工核验」区分技能义与通用泛指。", "sub"), None, None, None])
    rows.append([None] * 4)
    merges += ["A1:I1", "A2:I2"]
    heights[1], heights[2] = 34, 56

    data = []
    for _, r in v.iterrows():
        data.append([r["验证范围"], r["词"], r["技能类别"], r["覆盖率%"], r["原文片段1"], r["原文片段2"],
                     r["原文片段3"], r["人工核验"], r["备注"]])
    add_table(rows, heights, ["范围", "词", "技能类别", "覆盖率%", "原文片段 1", "原文片段 2", "原文片段 3",
                               "人工核验", "备注"],
              data, [8, 12, 10, 8, 40, 40, 40, 10, 34],
              styles=["tdC", "tdL", "tdC", "tdR", "tdTop", "tdTop", "tdTop", "tdC", "tdTop"],
              size=9.0, hdr_row=4)
    return dict(name="07_高频词验证", rows=rows, merges=merges, heights=heights,
                cols={"A": 8, "B": 12, "C": 10, "D": 8, "E": 40, "F": 40, "G": 40, "H": 10, "I": 34},
                freeze="A5")


def page08(src):
    rows, merges, heights = [], [], {}
    rows.append([C("来源差异：四个平台的结构对比", "title"), None, None, None, None])
    rows.append([C("计算机类岗位 30,460 条（keep=1 且 is_cs_job=1）。四来源差异是全篇最需要注意的偏差源：它同时影响岗位构成、学历经验、薪资与时间口径。", "sub"), None, None, None, None])
    rows.append([None] * 5)
    merges += ["A1:E1", "A2:E2"]
    heights[1], heights[2] = 34, 30

    block(rows, merges, heights, "一、按来源分层的结构指标", 5, 140)
    metrics = [("岗位数", "岗位数", "int"), ("占比%", "占全部计算机岗%", "r"), ("四类合计", "四类岗位数", "int"),
               ("四类占本来源%", "四类占本来源%", "r"), ("Agent%", "Agent 占四类%", "r"),
               ("前端%", "前端 占四类%", "r"), ("后端%", "后端 占四类%", "r"), ("测试%", "测试 占四类%", "r"),
               ("本科占本科可判定%", "本科占比（可判定学历）", "r"), ("硕士及以上%", "硕士及以上占比", "r"),
               ("应届占比%", "应届/在校占比（可判定经验）", "r"), ("经验可判定%", "经验可判定比例", "r"),
               ("学历可判定%", "学历可判定比例", "r"), ("薪资可换算%", "薪资可解析比例", "r"),
               ("日期缺失%", "发布日期缺失率", "r"), ("平均JD字数", "平均 JD 字数", "int"),
               ("薪资中位数(万元/年)", "薪资中位数（万元/年）", "r")]
    srcs = list(src["来源"])
    rows.append([C("指标", "th")] + [C(s, "th") for s in srcs])
    heights[len(rows)] = height_for(["指标"] + srcs, [30] * (len(srcs) + 1), 10)
    for col, label, kind in metrics:
        vals = [src.set_index("来源").loc[s, col] for s in srcs]
        rows.append([C(label, "kpiName")] + [C("" if pd.isna(v) else v, "tdInt" if kind == "int" else "tdR") for v in vals])
        heights[len(rows)] = 22
    rows.append([None] * 5)

    block(rows, merges, heights, "二、怎么读", 5, 140)
    for t in ["① 岗位构成差异最大：猎聘与 BOSS 以测试为主（39.9% / 48.1%），官网 Agent 占 25.6%。这意味着「总体四类份额」会随来源权重摆动，报告里的份额一定要标注来源构成。",
              "② 学历/经验差异：官网硕士及以上 29.4%（研究型岗位多）、牛客应届 54.1%（校招平台），猎聘/BOSS 几乎没有应届（2.2% / 0.4%）。",
              "③ 可比性问题：官网薪资 99.2% 是「面议」无法换算，猎聘/BOSS 100% 无日期——所以「薪资中位数」「年度趋势」只能分别依赖单一或部分来源，不能当全市场结论。",
              "④ 建议：涉及薪资/时间/经验时，用「按来源分层 + 标注 n」的方式呈现（见 09 页与 fig12）。"]:
        rows.append([C(t, "qa"), None, None, None, None])
        merges.append(f"A{len(rows)}:E{len(rows)}")
        heights[len(rows)] = height_for([t], [94], 10)
    return dict(name="08_来源结构对比", rows=rows, merges=merges, heights=heights,
                cols={"A": 30, "B": 16, "C": 16, "D": 16, "E": 16})


def page09(st):
    rows, merges, heights = [], [], {}
    NC = 6
    rows.append([C("来源 × 类内 Top 词：换了平台，技能结论还成立吗", "title"), None, None, None, None])
    rows.append([C("每类在每个来源内取词频 Top10，与「该类全样本 Top15」比较重合数；重合率=重合数/10。文档数为去重语料。", "sub"), None, None, None, None])
    rows.append([None] * 5)
    merges += ["A1:E1", "A2:E2"]
    heights[1], heights[2] = 34, 30

    data = [[r["岗位类别"], r["来源"], r["文档数"], r["本来源Top10词"], r["与总体Top15重合数"], r["重合率%"]] for _, r in st.iterrows()]
    add_table(rows, heights, ["岗位类别", "来源", "文档数", "本来源 Top10 词", "与总体 Top15 重合数", "重合率%"],
              data, [10, 8, 8, 70, 12, 9], styles=["tdC", "tdC", "tdInt", "tdTop", "tdC", "tdR"],
              size=9.5, hdr_row=4)
    rows.append([None] * 5)
    block(rows, merges, heights, "结论与噪声提示", NC, 117)
    for t in ["① 官网、牛客与总体高度一致（重合率 90—100%），说明「四类技能结构」这个结论在主要来源上是稳的。",
              "② 猎聘、BOSS 的重合率低一些（60—90%），一部分原因是样本量小（如 BOSS Agent 仅 27 篇），一部分原因是文本噪声——BOSS 的 Top10 里能看到「分享、活跃、刚刚、机器人、机器人」这类页面元素，属于抓取残留，不是技能词。",
              "③ 因此：跨来源比较技能词时，优先用官网+牛客（合计 74.5% 样本）作基准，猎聘/BOSS 只作补充验证。"]:
        rows.append([C(t, "qa"), None, None, None, None, None])
        merges.append(f"A{len(rows)}:F{len(rows)}")
        heights[len(rows)] = height_for([t], [117], 10)
    return dict(name="09_来源×类内Top词", rows=rows, merges=merges, heights=heights,
                cols={"A": 10, "B": 8, "C": 8, "D": 70, "E": 12, "F": 9})


def page10(bnd, yr, mo):
    rows, merges, heights = [], [], {}
    rows.append([C("时间覆盖与边界：2026 年只到 8 月 18 日", "title"), None, None, None])
    rows.append([C("这一页是「不做什么」的依据：单次快照 + 日期缺失 + 采集窗口不均，决定了本报告不做趋势与预测。", "sub"), None, None, None])
    rows.append([None] * 4)
    merges += ["A1:C1", "A2:C2"]
    heights[1], heights[2] = 34, 30

    block(rows, merges, heights, "一、时间边界清单", 3, 130)
    add_table(rows, heights, ["项目", "值", "说明"],
              [[r["项目"], r["值"], r["说明"]] for _, r in bnd.iterrows()],
              [26, 22, 76], styles=["kpiName", "tdC", "tdL"], size=9.5)
    rows.append([None] * 3)

    block(rows, merges, heights, "二、发布年份 × 来源（仅含有日期的岗位）", 3, 130)
    cols = [c for c in yr.columns if c != "年份"]
    add_table(rows, heights, cols, [[r[c] for c in cols] for _, r in yr.iterrows()],
              [12] + [14] * (len(cols) - 1), styles=["tdC"] + ["tdInt"] * (len(cols) - 1), size=9.5)
    rows.append([None] * 3)

    block(rows, merges, heights, "三、月度序列（最近 12 个月）", 3, 130)
    tail = mo.tail(12)
    add_table(rows, heights, ["月份", "岗位数", "备注"],
              [[r["月份"], int(r["岗位数"]), "官网批量抓取叠加" if str(r["月份"]) == "2026-07" else ""]
               for _, r in tail.iterrows()],
              [16, 14, 60], styles=["tdC", "tdInt", "tdL"], size=9.5)
    rows.append([None] * 3)

    block(rows, merges, heights, "四、为什么不能读成「增长」", 3, 130)
    for t in ["① 2026 只有 230 天（63%），2025 是全年；目前 2026 已 11,467 条 >> 2025 的 4,318 条，如果按「条数越多越热」解读就会得出荒谬结论——这正说明条数受采集时点支配。",
              "② 阶段 3 测得存量半衰期约 159 天：同一批岗位半年内会被替换掉大半，快照越晚，「当年」条数越少，年度对比天然向下偏。",
              "③ 月度分布不均：2026-07 一个月 4,027 条（官网按「当前在招」批量抓取），2026-02 只有 547 条，这不是需求波动，是抓取窗口效应。",
              "④ 结论：只谈「份额 / 结构」，不谈「总量 / 增长」；如要谈时间，必须换成多次采样或带发布日期的纵向设计。"]:
        rows.append([C(t, "qa"), None, None, None])
        merges.append(f"A{len(rows)}:C{len(rows)}")
        heights[len(rows)] = height_for([t], [126], 10)
    return dict(name="10_时间覆盖与边界", rows=rows, merges=merges, heights=heights,
                cols={"A": 26, "B": 22, "C": 76})


def page11(rv):
    rows, merges, heights = [], [], {}
    rows.append([C("人工复核记录：分层抽样 60 条逐条判读", "title"), None, None, None, None, None, None, None])
    rows.append([C("抽样：全量 keep=1 按岗位类别分层，四类各 10 条，其余按 5/4/2/2/2/2/1/1/1 分配，共 60 条，随机种子 20261214。"
                   "判读依据：岗位标题 + JD 节选（前 200 字）；三档结论——合理 / 存疑（跨类边界）/ 不合理。", "sub"), None, None, None, None, None, None])
    rows.append([None] * 7)
    merges += ["A1:G1", "A2:G2"]
    heights[1], heights[2] = 34, 32

    data = []
    for _, r in rv.iterrows():
        data.append([r["复核编号"], r["自动分类"], r["岗位标题"], r["置信度"], r["人工结论"], r["复核说明"],
                     r["JD节选"], r.get("复核人", "待填")])
    add_table(rows, heights, ["编号", "自动分类", "岗位标题", "置信度", "人工结论", "复核说明", "JD 节选", "复核人"],
              data, [6, 10, 30, 7, 8, 40, 54, 12],
              styles=["tdC", "tdC", "tdL", "tdC", "verdict", "tdTop", "tdTop", "tdC"], size=9.0, hdr_row=4)
    return dict(name="11_分类复核记录", rows=rows, merges=merges, heights=heights,
                cols={"A": 6, "B": 10, "C": 30, "D": 7, "E": 8, "F": 40, "G": 54, "H": 12}, freeze="A5")


def page12(rs, N):
    rows, merges, heights = [], [], {}
    NC = 7
    rows.append([C("复核汇总与错判类型", "title"), None, None, None, None, None])
    rows.append([C("按岗位类别汇总 60 条抽样的判定结果；「待复核」= 该 record_id 在 review/分类复核结论.csv 里没有对应行（换种子重抽会出现）。", "sub"), None, None, None, None, None])
    rows.append([None] * 6)
    merges += ["A1:G1", "A2:G2"]
    heights[1], heights[2] = 34, 40

    block(rows, merges, heights, "一、分类型汇总", NC, 68)
    add_table(rows, heights, ["分类", "抽样数", "合理", "存疑", "不合理", "待复核", "合理率%"],
              [[r["分类"], r["抽样数"], r["合理"], r["存疑"], r["不合理"], r["待复核"], r["合理率%"]] for _, r in rs.iterrows()],
              [14, 10, 8, 8, 9, 9, 10], styles=["kpiName"] + ["tdC"] * 5 + ["tdR"], size=9.5)
    rows.append([None] * 6)

    block(rows, merges, heights, "二、四类错判模式", NC, 68)
    for t in N["复核要点"]:
        rows.append([C(t, "qa"), None, None, None, None, None, None])
        merges.append(f"A{len(rows)}:G{len(rows)}")
        heights[len(rows)] = height_for([t], [68], 10)
    rows.append([None] * 6)

    block(rows, merges, heights, "三、复核说明", NC, 68)
    for t in ["① 复核记录里的 record_id 是主键，可以回溯到 clean_jobs.csv.gz 里的原文（按 record_id 过滤即可）。",
              "② 本表判定目前标注为「预复核（待人工确认）」，交付前建议小组内再抽 15 条复看，并把 review/分类复核结论.csv 的『复核人』列改成实际姓名后重跑 run_all.py。",
              "③ 存疑不等于错：例如 Agentic RL 既可归 Agent 也可归算法，这类跨界岗位在真实招聘中本身就难以二分。"]:
        rows.append([C(t, "qa"), None, None, None, None, None])
        merges.append(f"A{len(rows)}:F{len(rows)}")
        heights[len(rows)] = height_for([t], [66], 10)
    return dict(name="12_复核汇总", rows=rows, merges=merges, heights=heights,
                cols={"A": 14, "B": 10, "C": 8, "D": 8, "E": 9, "F": 9, "G": 10})


def page13(N):
    rows, merges, heights = [], [], {}
    rows.append([C("研究局限说明（写结论时必须带上的边界）", "title"), None, None, None, None])
    rows.append([C("以下 10 条按「时间 / 来源 / 缺失 / 去重 / 分类 / 口径 / 噪声 / 实验设计 / 词表 / 外效」排列，每条都给出影响与应对方式。", "sub"), None, None, None, None])
    rows.append([None] * 5)
    merges += ["A1:E1", "A2:E2"]
    heights[1], heights[2] = 34, 30

    data = [[r["编号"], r["类别"], r["局限"], r["影响"], r["应对"]] for r in N["局限"]]
    add_table(rows, heights, ["编号", "类别", "局限（事实）", "影响（对结论的威胁）", "应对 / 在报告中的处理"],
              data, [6, 10, 52, 38, 38], styles=["tdC", "tdC", "tdTop", "tdTop", "tdTop"],
              size=9.5, hdr_row=4)
    return dict(name="13_研究局限", rows=rows, merges=merges, heights=heights,
                cols={"A": 6, "B": 10, "C": 52, "D": 38, "E": 38}, freeze="A5")


def page14(N):
    rows, merges, heights = [], [], {}
    rows.append([C("最终研究结论", "title"), None, None])
    rows.append([C("七条结论，每条都给「论述」与「证据位置」，可直接改写进终期报告正文。", "sub"), None, None])
    rows.append([None] * 3)
    merges += ["A1:C1", "A2:C2"]
    heights[1], heights[2] = 34, 30

    for c in N["结论"]:
        rows.append([C(f"{c['编号']}｜{c['标题']}", "qq"), None, None])
        merges.append(f"A{len(rows)}:C{len(rows)}")
        heights[len(rows)] = height_for([c["编号"] + c["标题"]], [126], 10)
        for para in c["论述"]:
            rows.append([C("· " + para, "qa"), None, None])
            merges.append(f"A{len(rows)}:C{len(rows)}")
            heights[len(rows)] = height_for([para], [124], 10)
        rows.append([C("证据：" + c["证据"], "small"), None, None])
        merges.append(f"A{len(rows)}:C{len(rows)}")
        heights[len(rows)] = 22
        rows.append([None] * 3)
    return dict(name="14_最终结论", rows=rows, merges=merges, heights=heights,
                cols={"A": 40, "B": 40, "C": 40})


def page15(N):
    rows, merges, heights = [], [], {}
    rows.append([C("方法口径（复现实验必须对齐的 12 条）", "title"), None, None])
    rows.append([C("本页对应 README「口径四条」与交付说明第四节；改任何一条都要在报告里说明。", "sub"), None, None])
    rows.append([None] * 3)
    merges += ["A1:C1", "A2:C2"]
    heights[1], heights[2] = 34, 30

    data = [[k, v] for k, v in N["方法"]]
    add_table(rows, heights, ["项目", "口径 / 实现"], data, [28, 96],
              styles=["kpiName", "tdL"], size=9.5, hdr_row=4)
    return dict(name="15_方法口径", rows=rows, merges=merges, heights=heights,
                cols={"A": 28, "B": 96}, freeze="A5")


def main() -> int:
    ap = argparse.ArgumentParser(description="阶段 5 Excel 生成器")
    ap.add_argument("--out", default=str(BASE / "阶段5_AI对比与结果验证.xlsx"))
    ap.add_argument("--stats", default=str(OUT))
    args = ap.parse_args()
    S = Path(args.stats).expanduser().resolve()
    N = json.loads((BASE / "narrative5.json").read_text(encoding="utf-8"))
    rec = json.loads((BASE / "ai_record.json").read_text(encoding="utf-8"))
    meta = json.loads((S / "meta5.json").read_text(encoding="utf-8"))

    detail = pd.read_csv(S / "01_AI技能对比明细.csv")
    summary = pd.read_csv(S / "02_AI对比汇总.csv")
    missed = pd.read_csv(S / "03_真实高频技能词_AI是否覆盖.csv")
    edu = pd.read_csv(S / "04_学历经验对比.csv")
    diff = pd.read_csv(S / "05_岗位差异对比.csv")
    ver = pd.read_csv(S / "06_高频词验证.csv")
    src = pd.read_csv(S / "07_来源结构对比.csv")
    st = pd.read_csv(S / "08_来源×类内Top词.csv")
    yr = pd.read_csv(S / "09_年度×来源.csv")
    mo = pd.read_csv(S / "10_月度序列.csv")
    bnd = pd.read_csv(S / "11_时间边界说明.csv")
    rv = pd.read_csv(S / "12_分类复核抽样.csv")
    rs = pd.read_csv(S / "13_复核汇总.csv")

    # AI 回答原文 + 抽取的技能词（按词典顺序）
    ans, ai_terms = {}, {}
    for f in ["Agent", "前端", "后端", "测试"]:
        fp = BASE / Path(rec["回答文件"][f])
        ans[f] = fp.read_text(encoding="utf-8").strip() if fp.exists() else ""
        sub = detail[detail["岗位类别"] == f].sort_values("本类覆盖率%", ascending=False)
        ai_terms[f] = sub["技能词"].tolist()

    pages = [page00(N, meta), page01(N, rec), page02(N, rec, ans, ai_terms), page03(detail),
             page04(summary, missed), page05(edu, N), page06(diff, N), page07(ver),
             page08(src), page09(st), page10(bnd, yr, mo), page11(rv), page12(rs, N),
             page13(N), page14(N), page15(N)]

    wb = Workbook()
    wb.remove(wb.active)
    for p in pages:
        add_sheet(wb, p["name"], p["rows"], p.get("merges", ()), p.get("cols"), p.get("heights"), p.get("freeze"))
    out = Path(args.out).expanduser().resolve()
    wb.save(out)
    print(f"Excel 已生成：{out}（{len(wb.sheetnames)} 页）")
    print("  " + " / ".join(wb.sheetnames))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
