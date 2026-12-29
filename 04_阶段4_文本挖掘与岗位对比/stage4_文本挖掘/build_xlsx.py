# -*- coding: utf-8 -*-
"""阶段 4 交付物 Excel 生成器：把 output/*.csv 汇总成 11 页工作簿。

用法：
    python build_xlsx.py                    # 生成 阶段4_文本挖掘与岗位对比.xlsx
    python build_xlsx.py --out 自定义.xlsx

依赖：pandas、openpyxl（先跑 stage4_textmine.py 产出 output/*.csv）。

页面：00_总览 / 01_对比矩阵 / 02_岗位画像 / 03_总体词频 / 04_技能分类表 /
      05_四类词频 / 06_TF-IDF / 07_职责词 / 08_学历经验 / 09_方法口径 / 10_图表清单
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

BASE = Path(__file__).resolve().parent
OUT = BASE / "output"

CSV_DEPS = [
    "词频_总体_Top200.csv", "技能分类表.csv", "词频_四类对比矩阵.csv", "TFIDF_四类_Top30.csv",
    "职责_Top20_四类.csv", "学历_四类占比.csv", "经验_四类占比.csv", "词频_四类_Top50.csv",
    "模板化JD_重复诊断.csv", "meta.json",
]

# ------------------------------------------------------------------ 样式
NAVY, LIGHT, ACC = "2E5A88", "E8EEF5", "B5462F"
_THIN = Side(style="thin", color="000000")
BOX = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
FILL_NAVY = PatternFill("solid", fgColor="FF" + NAVY)
FILL_LIGHT = PatternFill("solid", fgColor="FF" + LIGHT)


def _f(bold=False, size=10, color="000000"):
    """颜色统一写成 8 位 ARGB；黑色留空 = 用默认字体色（与原表一致）。"""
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
    "tdTop": dict(font=_f(), al=_a(v="top", wrap=True), border=BOX),
    "tdC": dict(font=_f(), al=_a("center", wrap=True), border=BOX),
    "num": dict(font=_f(), al=_a("right"), border=BOX, fmt="#,##0"),
    "dec": dict(font=_f(), al=_a("right"), border=BOX, fmt="0.0"),
    "dec2": dict(font=_f(), al=_a("right"), border=BOX, fmt="0.00"),
    "kpiName": dict(font=_f(True, 10), fill=FILL_LIGHT, al=_a(), border=BOX),
    "kpiNum": dict(font=_f(True, 12, "1F3F63"), al=_a("right"), border=BOX, fmt="#,##0"),
    "kpiDec": dict(font=_f(True, 12, "1F3F63"), al=_a("right"), border=BOX, fmt="0.0"),
    "note": dict(font=_f(False, 10, "333333"), al=_a(wrap=True)),
    "qa": dict(font=_f(False, 10, "1A1A1A"), al=_a(v="top", wrap=True), border=BOX),
    "qq": dict(font=_f(True, 10), fill=FILL_LIGHT, al=_a(v="top", wrap=True), border=BOX),
    "dim": dict(font=_f(True, 10, "1F3F63"), fill=FILL_LIGHT, al=_a(wrap=True), border=BOX),
    "cell": dict(font=_f(False, 9), al=_a(v="top", wrap=True), border=BOX),
    "alert": dict(font=_f(True, 10, ACC), al=_a(wrap=True), border=BOX),
}


def C(v, style):
    """一个单元格：值 + 样式名。"""
    return {"v": v, "style": style}


# ------------------------------------------------------------------ 行高估算（与原表同一套公式）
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


# ------------------------------------------------------------------ 写表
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
    # 原表用的是「像素」口径的列宽/行高，写到 xlsx 时换算成 Excel 的字符宽与磅值
    for k, w in (cols or {}).items():
        ws.column_dimensions[k].width = round(w * 0.95, 1)
    for k, h in (heights or {}).items():
        ws.row_dimensions[int(k)].height = round(h * 0.75, 2)
    if freeze:
        ws.freeze_panes = freeze
    return ws


# ------------------------------------------------------------------ 各页
def page00(T):
    meta = T["meta"]
    rows = [
        [C("阶段 4 交付｜招聘文本挖掘与四类岗位对比", "title"), None, None],
        [C(f"语料：计算机相关岗位 {meta['n_docs_raw']:,} 条 → 按 JD 文本去重 {meta['n_docs']:,} 条 ｜ "
           f"对比样本：四类 {meta['n_four']:,} 篇（原始 7,674 条）｜ 技术词典 {meta['tech_terms']} 条 / 15 类 ｜ "
           f"停用词 {meta['stopwords']} 个", "sub"), None, None],
        [None, None, None],
    ]
    merges = ["A1:C1", "A2:C2"]

    rows.append([C("一、文本语料规模", "block"), None, None])
    b1 = len(rows)
    merges.append(f"A{b1}:C{b1}")
    rows.append([C("指标", "th"), C("数值", "th"), C("说明", "thLeft")])
    kpis = [
        ["计算机相关岗位（原始）", meta["n_docs_raw"], "kpiNum", "阶段 2 的 keep=1 且 is_cs_job=1"],
        ["文本去重后语料", meta["n_docs"], "kpiNum", f"同一 JD 文本只保留 1 条，删 {meta['n_dedup_removed']} 条（17.0%）"],
        ["四类岗位文本样本", meta["n_four"], "kpiNum", "Agent / 前端 / 后端 / 测试，四类合计"],
        ["总词项数", meta["total_tokens"], "kpiNum", "分词 + 去停用词后的词项总量"],
        ["平均每条 JD 词项数", meta["avg_tokens"], "kpiDec", f"中位数 {meta['median_tokens']} 个；长 JD 多为 Agent 岗"],
        ["词表规模", meta["vocab_size"], "kpiNum", "出现次数 ≥ 3 的不同词"],
        ["技术词典条目", meta["tech_terms"], "kpiNum", "15 个类别，别名统一归并（k8s→kubernetes、springboot→spring boot）"],
        ["停用词数量", meta["stopwords"], "kpiNum", "通用虚词 + JD 模板词 + 英文停用词"],
    ]
    for k in kpis:
        rows.append([C(k[0], "kpiName"), C(k[1], k[2]), C(k[3], "note")])
    rows.append([None, None, None])

    rows.append([C("二、四条核心发现", "block"), None, None])
    b2 = len(rows)
    merges.append(f"A{b2}:C{b2}")
    FIND = [
        ["① 文本级去重是必要前置",
         "阶段 2 的去重按「公司+归一标题+城市」分组，抓不到「不同公司投同一份 JD 模板」这种情况。本次检测出 5,187 条同文重复（17.0%），777 个模板被投递 ≥3 次，最大一份是「算法工程师」，被 52 家公司共投 463 次；Agent 类样本因此从 1,665 条降到 1,074 条（-35.5%）。若不做这一步，Agent 词频 Top10 会被 claw / opencode / 市面上 这类模板词占领（细节见 09 页）。"],
        ["② 四类的差异在「能力层」，不只是工具层",
         "后端：高并发 41.7%、分布式 32.5%、数据库 30.0%、mysql 24.4%、redis 20.1%；前端：react 36.5%、vue 30.7%、css 33.5%、性能优化 32.0%；测试：测试用例 35.6%、自动化测试 33.3%、性能测试 24.7%、测试开发 11.8%；Agent：大模型 86.9%、agent 85.9%、rag 39.4%、评测 32.7%、prompt 31.8%、微调 28.0%。同一个工具词在四类的覆盖率能差 3–10 倍（docker 后端 13.7%、前端 4.1%），说明区分度来自能力组合而不是单个工具。"],
        ["③ 学历与经验门槛呈清晰梯度",
         "硕士及以上：Agent 24.7% > 测试 11.6% > 后端 8.4% > 前端 3.6%（Agent 的博士占 11.8%，集中在算法/研究型岗）；本科集中度前端最高（95.0%）；大专及以下测试最高（4.1%）。经验上 Agent 应届/在校 53.1%、前端 45.3%、后端 35.2%、测试 19.3% —— 测试是四类中最「要熟手」的岗位，与其实习岗仅 19.9% 相互印证。"],
        ["④ 高频 ≠ 区分度，必须同时看 TF-IDF 与覆盖率",
         "java 总体覆盖率 14.5%，但在四类中都高（后端 52.5%、Agent 34.8%、前端 29.1%），区分度低；反之 harness、接口测试、缺陷管理、向量数据库 这类词只在单一类别出现，lift 达 7–113 倍，才是岗位的技能指纹。第 06 页同时给出 TFIDF、lift 与其他类最高覆盖率，避免把「大家都在说的词」当成「该岗位的特色」。"],
    ]
    for q in FIND:
        rows.append([C(q[0], "qq"), C(q[1], "qa"), None])
        merges.append(f"B{len(rows)}:C{len(rows)}")
    rows.append([None, None, None])

    rows.append([C("三、交付物索引", "block"), None, None])
    b3 = len(rows)
    merges.append(f"A{b3}:C{b3}")
    rows.append([C("交付物", "th"), C("文件 / 位置", "thLeft"), C("对应本工作簿", "thLeft")])
    IDX = [
        ["文本预处理代码", "jd_text.py（清洗 + 技术词典 + jieba + 停用词）", "—"],
        ["技术词典与停用词", "lexicon/tech_terms.json、stopwords.txt、userdict.txt", "09_方法口径"],
        ["总体词频表", "output/词频_总体_Top200.csv、词频_总体_全量.csv", "03_总体词频"],
        ["高频技能分类表", "output/技能分类表.csv（225 条技术词 × 四类覆盖率）", "04_技能分类表"],
        ["四类岗位词频表", "output/词频_四类_Top50.csv、词频_四类对比矩阵.csv", "05_四类词频"],
        ["TF-IDF 结果表", "output/TFIDF_四类_Top30.csv、TFIDF_四类_矩阵.csv", "06_TF-IDF"],
        ["岗位职责高频词", "output/职责_Top20_四类.csv", "07_职责词"],
        ["总体与分类词云", "figures/fig8_词云_总体.png、fig9_词云_四类.png、词云_*.png", "10_图表清单"],
        ["岗位技能对比矩阵", "本工作簿 01 页 + 交付说明.md 第二节", "01_对比矩阵"],
        ["四类岗位需求画像", "本工作簿 02 页 + 交付说明.md 第三节", "02_岗位画像"],
    ]
    for q in IDX:
        rows.append([C(q[0], "qq"), C(q[1], "tdL"), C(q[2], "tdC")])

    heights = {1: 34, 2: 34, b1: 26, b2: 26, b3: 26}
    for i, q in enumerate(FIND):
        heights[b2 + 1 + i] = height_for([q[1]], [112], 10)
    return dict(name="00_总览", rows=rows, merges=merges,
                cols={"A": 26, "B": 52, "C": 60}, heights=heights)


def page01():
    rows = [
        [C("一、四类岗位技能对比矩阵（数据版，可直接替换模板）", "title"), None, None, None, None],
        [C("单元格内为「该类 JD 的文档覆盖率」＝含该词的 JD 数 ÷ 该类 JD 数；括号内为 TF-IDF 特有词或排名信息。"
           "覆盖率口径为去重语料（Agent 1,074 / 前端 1,144 / 后端 1,952 / 测试 1,573），学历经验为四类全量 7,674 条。", "sub"),
         None, None, None, None],
        [C("维度", "th"), C("Agent", "th"), C("前端", "th"), C("后端", "th"), C("测试", "th")],
    ]
    MAT = [
        ["核心技能",
         "大模型 86.9%、agent 85.9%、python 64.3%、算法 61.2%、框架 55.7%、架构 42.5%、rag 39.4%、推理 33.6%、评测 32.7%、prompt 31.8%、微调 28.0%、多模态 28.8%",
         "javascript 43.0%、react 36.5%、css 33.5%、html 32.9%、vue 30.7%、性能优化 32.0%、组件 29.8%、算法 33.8%、数据结构 28.3%",
         "java 52.5%、算法 50.6%、c++ 48.5%、python 43.4%、高并发 41.7%、数据结构 38.3%、go 36.5%、分布式 32.5%、架构 38.1%、linux 27.0%",
         "测试 88.2%、python 47.8%、测试用例 35.6%、自动化测试 33.3%、性能测试 24.7%、linux 21.0%、软件测试 21.4%、测试开发 11.8%、接口测试 5.8%、缺陷 17.8%"],
        ["常见工具",
         "docker 8.5%、mysql 5.1%、redis 4.9%、kubernetes 4.8%、ci/cd 4.3%、git 3.8%；模型侧工具：langchain 20.9%、多智能体 19.1%、知识库 18.8%、mcp 14.4%、llamaindex 7.3%、向量数据库 5.6%、dify 4.3%",
         "webpack 12.9%、node.js 15.6%、git 6.3%、docker 4.1%、ci/cd 3.9%、agile 2.3%；npm/pnpm 等包管理器提及分散，未进 Top50",
         "mysql 24.4%、redis 20.1%、docker 13.7%、kubernetes 10.7%、kafka 10.1%、oracle 6.5%、git 6.3%、ci/cd 5.8%、rocketmq 2.4%",
         "selenium 3.0%、postman 2.2%、缺陷管理 5.1%、jenkins 3.6%、jira 3.2%、ci/cd 8.8%、自动化测试 33.3%、性能测试 24.7%"],
        ["技术框架",
         "pytorch 17.0%、tensorflow 9.6%、agent 框架（langchain / langgraph / autogen / llamaindex）；TF-IDF 特有词：harness、向量数据库、多智能体、autogen、langgraph、沙箱、mcp、记忆、llamaindex",
         "react 36.5%、vue 30.7%、小程序 9.9%、flutter 5.6%、electron 5.9%、harmonyos 5.5%；android 27.0%、ios 17.1%（大前端含移动端）；TF-IDF 特有：flutter、小程序、dom、webpack、mvvm、gulp",
         "spring 18.4%、mybatis 9.5%、dubbo 3.0%、rocketmq 2.4%、hibernate 2.7%、mvc 4.5%；TF-IDF 特有：spring、jvm、mybatis、rocketmq、rabbitmq、dubbo、mvc、hibernate、nosql",
         "以「测试类型」而非框架区分：接口测试（TF-IDF lift 113×）、缺陷管理（99×）、测试计划（72×）、兼容性测试（39×）、回归测试（13×）、selenium、hil（车规硬件在环）"],
        ["学历要求",
         "本科 75.2%、硕士 12.9%、博士 11.8% → 硕士及以上 24.7%（四类最高），博士主要来自算法/研究型岗",
         "本科 95.0%（四类最高）、硕士 3.0%、博士 0.6%、大专 1.3% → 学历门槛最集中",
         "本科 91.1%、硕士 7.1%、博士 1.3%、大专 0.4%",
         "本科 83.9%、硕士 10.0%、博士 1.6%、大专及以下 4.1%（四类最高）"],
        ["经验要求",
         "应届/在校 53.1%（最高）、1-3 年 35.1%、3-5 年 10.2%、5 年以上 1.2%；实习岗占全部招聘的 60.2%",
         "应届/在校 45.3%、1-3 年 40.3%、3-5 年 12.9%、5 年以上 1.3%；实习岗 47.0%",
         "1-3 年 37.7%、应届/在校 35.2%、3-5 年 18.6%、5-10 年 6.7%；实习岗 36.9%",
         "1-3 年 53.3%（最集中）、3-5 年 19.8%、应届/在校 19.3%（最低）、5-10 年 4.2%；实习岗 19.9%"],
        ["岗位职责",
         "职责段落高频：agent、大模型、数据、模型、评测、工具、推理、训练 → 做「模型能力到产品」的工程化：工具调用、记忆、编排、评测体系",
         "前端、android、客户端、性能、交互、组件、页面 → 做「界面与交互」的实现与优化：组件化、首屏性能、跨端适配",
         "数据、高并发、架构、架构设计、分布式、性能、服务 → 做「服务端系统」的设计与保障：接口、存储、并发、稳定性",
         "测试、验证、测试用例、自动化测试、缺陷、报告 → 做「质量保障」：用例设计、自动化脚本、缺陷跟踪与回归"],
        ["薪资与招聘形态",
         "月薪中位数 32,500 元（四类最高）、有效样本 182 条、一线城市 71.3%、平均 JD 736 字（最长）",
         "26,750 元、样本 366 条、一线城市 75.0%（最高）、平均 590 字",
         "25,400 元、样本 981 条、一线城市 70.4%、平均 575 字",
         "21,000 元（最低）、样本 761 条、一线城市 60.5%、平均 628 字"],
    ]
    for r in MAT:
        rows.append([C(r[0], "dim"), C(r[1], "cell"), C(r[2], "cell"), C(r[3], "cell"), C(r[4], "cell")])
    rows.append([C("读表提示", "dim"),
                 C("覆盖率对该类 JD 的样本量敏感：Agent 1,074 篇、测试 1,573 篇，小样本类的百分比波动更大；"
                   "跨类比较请同时看 06 页的 lift（本类覆盖率 ÷ 其他类最高覆盖率），lift ≥ 2 才算「本类显著」。", "qa"),
                 None, None, None])

    heights = {}
    for i in range(3, len(rows) + 1):
        row = rows[i - 1] or []
        cells = [row[j]["v"] if j < len(row) and row[j] else "" for j in range(5)]
        heights[i] = height_for(cells, [12, 46, 46, 46, 46], 9.5)
    return dict(name="01_对比矩阵", rows=rows,
                merges=["A1:E1", "A2:E2", f"B{len(rows)}:E{len(rows)}"],
                cols={"A": 12, "B": 46, "C": 46, "D": 46, "E": 46},
                heights={1: 34, 2: 42, 3: 28, **heights}, freeze="B4")


def page02():
    rows = [
        [C("二、四类岗位需求画像", "title"), None, None],
        [C("画像中的数字全部来自本次统计：覆盖率＝含该词的 JD 占比（去重语料），学历经验为四类全量口径，"
           "薪资/实习占比引自阶段 3 表 3。学习建议只针对「这些 JD 反复要求的东西」，不打通用技能路线。", "sub"), None, None],
        [C("岗位", "th"), C("需求画像（数量 · 技能 · 工具 · 门槛 · 差异）", "th"), C("对计算机专业学生的技能准备建议", "th")],
    ]
    P = [
        ["Agent（智能体 / 大模型应用）",
         "【数量】1,665 条，占计算机岗 5.47%、占四类 21.7%，列四类第三；文本去重后 1,074 篇。\n"
         "【技能】大模型 86.9%、agent 85.9%、python 64.3%、算法 61.2%、rag 39.4%、评测 32.7%、prompt 31.8%、微调 28.0%、多模态 28.8%。\n"
         "【工具】langchain 20.9%、多智能体 19.1%、知识库 18.8%、mcp 14.4%、pytorch 17.0%、llamaindex 7.3%、向量数据库 5.6%。\n"
         "【门槛】本科 75.2%、硕士 12.9%、博士 11.8%（硕士及以上 24.7%，四类最高）；应届/在校 53.1%，实习岗占 60.2%，薪资中位 32,500 元（最高）。\n"
         "【差异】TF-IDF 特有词是 harness、向量数据库、多智能体、沙箱、记忆、llamaindex —— 强调「评测体系、工具调用、记忆、编排」这类应用工程能力，而不是后端那套高并发/分布式。",
         "① Python 必须熟，能独立写一个带接口的服务（FastAPI/Flask 起步）；② 真正理解 Prompt→Function Calling→RAG→微调 的链路，RAG 要动手做过：切分、Embedding、向量库、召回评估；"
         "③ 做一个有「工具调用 + 记忆 + 评测集」的小 agent，能说清指标怎么定（任务完成率、工具调用正确率）；④ 补评测意识：会构造测试集、算准确率，这是 JD 里 32.7% 提到的能力，也是学生最缺的；"
         "⑤ 想冲研究型/算法岗（博士占 11.8%），需要有论文或竞赛/开源项目支撑。"],
        ["前端（含大前端 / 客户端）",
         "【数量】1,476 条，占计算机岗 4.85%、占四类 19.2%，四类第四；去重后 1,144 篇。\n"
         "【技能】javascript 43.0%、react 36.5%、css 33.5%、html 32.9%、vue 30.7%、性能优化 32.0%、组件 29.8%、算法 33.8%。\n"
         "【工具】webpack 12.9%、node.js 15.6%、git 6.3%；跨端与移动：android 27.0%、ios 17.1%、小程序 9.9%、flutter 5.6%、harmonyos 5.5%。\n"
         "【门槛】本科 95.0%（四类最高）、硕士 3.0%；应届/在校 45.3%，实习岗 47.0%，薪资中位 26,750 元。\n"
         "【差异】TF-IDF 特有词 flutter、小程序、dom、webpack、mvvm、electron —— 「大前端」属性明显（约 1/4 的 JD 同时要移动端），比后端更看重框架生态与首屏性能，学历门槛最低。",
         "① HTML/CSS/JS 三件套要能徒手写，别只停在框架调用；② React 与 Vue 至少精通一个，能手写组件、懂状态管理与渲染机制；"
         "③ 工程化必学：webpack/vite 配置、包管理、构建体积与首屏优化（32% 的 JD 提性能优化）；④ 补一个跨端方向（小程序 / Flutter / React Native）＋ 一个原生方向（Android 或 iOS），选择面会明显变宽；"
         "⑤ 准备 2–3 个可演示的在线项目与 GitHub，前端岗对学历的容忍度最高、对作品最敏感。"],
        ["后端（服务端开发）",
         "【数量】2,674 条，占计算机岗 8.78%、占四类 34.8%，四类第一；去重后 1,952 篇。\n"
         "【技能】java 52.5%、算法 50.6%、c++ 48.5%、python 43.4%、高并发 41.7%、数据结构 38.3%、go 36.5%、分布式 32.5%、linux 27.0%。\n"
         "【工具】mysql 24.4%、redis 20.1%、docker 13.7%、kubernetes 10.7%、kafka 10.1%、oracle 6.5%；框架 spring 18.4%、mybatis 9.5%、dubbo 3.0%。\n"
         "【门槛】本科 91.1%、硕士 7.1%；1-3 年 37.7%、应届 35.2%、3-5 年 18.6%，实习岗 36.9%，薪资中位 25,400 元。\n"
         "【差异】TF-IDF 特有词 spring、jvm、mybatis、rocketmq、dubbo、mvc、hibernate —— 典型的 Java 服务端栈，且大模型 18.4%、agent 13.2% 说明「后端 + AI 应用」正在成为加分项。",
         "① 主语言选一门并吃透（Java 岗位量最大，Go/C++ 次之），理解 JVM/内存模型或运行时机制；② 数据库是硬门槛：索引、事务、隔离级别、慢查询，mysql 24.4% 是四类里最高的单工具覆盖率；"
         "③ 缓存与消息队列各会一个（Redis、Kafka/RocketMQ），并能讲清缓存穿透/雪崩、消息幂等；④ 分布式基础：CAP、一致性哈希、限流熔断、分库分表；"
         "⑤ Docker/K8s 会用到能跑起来；⑥ 算法题要练（50.6% 的 JD 提到算法），并补一个大模型接入的小项目提高区分度。"],
        ["测试（测试开发 / 质量保障）",
         "【数量】1,859 条，占计算机岗 6.10%、占四类 24.2%，四类第二；去重后 1,573 篇。\n"
         "【技能】测试用例 35.6%、自动化测试 33.3%、性能测试 24.7%、python 47.8%、测试开发 11.8%、接口测试 5.8%、缺陷 17.8%、linux 21.0%。\n"
         "【工具】selenium 3.0%、postman 2.2%、缺陷管理 5.1%、jenkins 3.6%、jira 3.2%、ci/cd 8.8%。\n"
         "【门槛】本科 83.9%、硕士 10.0%、大专及以下 4.1%（最高）；1-3 年 53.3%（最集中）、应届仅 19.3%，实习岗 19.9%，薪资中位 21,000 元（最低）。\n"
         "【差异】TF-IDF 特有词是接口测试（lift 113×）、缺陷管理（99×）、测试计划（72×）、兼容性测试、selenium、hil —— 市场要的是「会写自动化、懂 CI 的测开」，不是手工点测；应届比例最低、要熟手，这是四类里唯一「不靠实习进门」的岗位。",
         "① Python 必须能写测试代码（pytest/unittest），这是 47.8% 覆盖率的第一技能；② 接口测试是核心入口：懂 HTTP、会用 Postman/requests、能设计用例（等价类、边界值）；"
         "③ 性能测试会 JMeter/Locust，能读压测报告；④ Linux + Shell + 一门数据库（造数、查数据）；⑤ CI/CD 与缺陷流程（Jenkins/Git + Jira），理解「质量门禁」；"
         "⑥ 方向建议走测试开发（测开）或专项测试（性能/安全/车规 HIL），前者薪资与后端接近，后者行业壁垒高。"],
    ]
    for r in P:
        rows.append([C(r[0], "qq"), C(r[1], "qa"), C(r[2], "qa")])

    heights = {1: 34, 2: 40, 3: 28}
    for i, r in enumerate(P):
        heights[4 + i] = height_for([r[1], r[2]], [78, 78], 10)
    return dict(name="02_岗位画像", rows=rows, merges=["A1:C1", "A2:C2"],
                cols={"A": 20, "B": 78, "C": 78}, heights=heights, freeze="B4")


def page03(T):
    meta = T["meta"]
    n = meta["n_docs"]
    rows = [
        [C(f"三、总体词频 Top 100（计算机相关岗位 {n:,} 条）", "title"), None, None, None, None, None, None],
        [C(f"排序按出现次数；「文档覆盖率」＝含该词的 JD 数 ÷ {n:,}，比绝对次数更稳（长 JD 不占优势）。"
           "技能类别为该词在技术词典中的类别，— 表示通用词/领域词，不属于技能词典。", "sub"),
         None, None, None, None, None, None],
        [C("排名", "th"), C("词", "th"), C("出现次数", "th"), C("含该词的 JD 数", "th"),
         C("文档覆盖率%", "th"), C("技能类别", "th"), C("技术词", "th")],
    ]
    for r in T["freq"]["rows"]:
        rows.append([C(r[0], "tdC"), C(r[1], "tdL"), C(r[2], "num"), C(r[3], "num"),
                     C(r[4], "dec2"), C(r[5], "tdC"), C(r[6], "tdC")])
    return dict(name="03_总体词频", rows=rows, merges=["A1:G1", "A2:G2"],
                cols={"A": 8, "B": 20, "C": 14, "D": 18, "E": 16, "F": 14, "G": 10},
                heights={1: 34, 2: 40, 3: 30}, freeze="C4")


def page04(T):
    meta = T["meta"]
    rows = [
        [C(f"四、高频技能分类表（技术词典 {meta['tech_terms']} 条中总体覆盖率 ≥ 2% 的全部技能）", "title"),
         None, None, None, None, None, None, None, None],
        [C("覆盖率＝含该词的 JD 占比。「优势差值pp」＝最优类别覆盖率 − 次优类别覆盖率（百分点），"
           "越大说明该技能的岗位指向越单一。完整 225 条见 output/技能分类表.csv。", "sub"),
         None, None, None, None, None, None, None, None],
        [C("技能类别", "th"), C("技能", "th"), C("总体覆盖率%", "th"), C("Agent%", "th"), C("前端%", "th"),
         C("后端%", "th"), C("测试%", "th"), C("优势类别", "th"), C("优势差值pp", "th")],
    ]
    for r in T["skill"]["rows"]:
        rows.append([C(r[0], "tdL"), C(r[1], "tdL"), C(r[2], "dec2"), C(r[3], "dec2"),
                     C(r[4], "dec2"), C(r[5], "dec2"), C(r[6], "dec2"), C(r[7], "tdC"), C(r[8], "dec")])
    return dict(name="04_技能分类表", rows=rows, merges=["A1:I1", "A2:I2"],
                cols={"A": 14, "B": 16, "C": 14, "D": 10, "E": 10, "F": 10, "G": 10, "H": 12, "I": 12},
                heights={1: 34, 2: 40, 3: 30}, freeze="C4")


def page05(T):
    rows = [
        [C("五、四类岗位词频对照（前 45 词）", "title"), None, None, None, None, None, None, None, None, None, None],
        [C("左侧 4 列为出现次数，右侧 4 列为该类内部覆盖率。同一词在四类的覆盖率差异即「岗位指向性」，"
           "例如 mysql 后端 24.4% 而前端 2.7%。", "sub"), None, None, None, None, None, None, None, None, None, None],
        [C("词", "th"), C("四类合计", "th"), C("Agent", "th"), C("前端", "th"), C("后端", "th"), C("测试", "th"),
         C("Agent%", "th"), C("前端%", "th"), C("后端%", "th"), C("测试%", "th"), C("技能类别", "th")],
    ]
    for r in T["four"]["rows"]:
        rows.append([C(r[0], "tdL"), C(r[1], "num"), C(r[2], "num"), C(r[3], "num"), C(r[4], "num"), C(r[5], "num"),
                     C(r[6], "dec"), C(r[7], "dec"), C(r[8], "dec"), C(r[9], "dec"), C(r[10], "tdC")])
    return dict(name="05_四类词频", rows=rows, merges=["A1:K1", "A2:K2"],
                cols={"A": 20, "B": 12, "C": 11, "D": 11, "E": 11, "F": 11, "G": 11, "H": 11,
                      "I": 11, "J": 11, "K": 14},
                heights={1: 34, 2: 36, 3: 30}, freeze="B4")


def page06(T):
    meta = T["meta"]
    rows = [
        [C("六、四类岗位 TF-IDF Top 30", "title")] + [None] * 11,
        [C(f"公式：TFIDF =（1 + ln 类内次数）×（ln((1+N)/(1+df)) + 1），N = {meta['n_docs']:,} 篇；df 为全库中含该词的 JD 数。"
           "lift ＝ 本类覆盖率 ÷ 其他三类最高覆盖率，≥2 视为本类显著、≥2 且其他类 <5% 视为本类特有。", "sub")] + [None] * 11,
        [C("岗位类别", "th"), C("排名", "th"), C("词", "th"), C("类内次数", "th"), C("类内覆盖率%", "th"),
         C("df", "th"), C("idf", "th"), C("TFIDF", "th"), C("lift", "th"), C("其他类最高%", "th"),
         C("区分度", "th"), C("技能类别", "th")],
    ]
    for r in T["tfidf"]["rows"]:
        rows.append([C(r[0], "tdC"), C(r[1], "tdC"), C(r[2], "tdL"), C(r[3], "num"), C(r[4], "dec"),
                     C(r[5], "num"), C(r[6], "dec2"), C(r[7], "dec"), C(r[8], "dec"), C(r[9], "dec"),
                     C(r[10], "tdC"), C(r[11], "tdC")])
    return dict(name="06_TF-IDF", rows=rows, merges=["A1:L1", "A2:L2"],
                cols={"A": 10, "B": 7, "C": 18, "D": 11, "E": 12, "F": 9, "G": 9, "H": 10,
                      "I": 9, "J": 12, "K": 11, "L": 14},
                heights={1: 34, 2: 44, 3: 30}, freeze="D4")


def page07(T):
    cov = T["meta"].get("duty_paragraph_coverage", {})
    cov_txt = " / ".join(f"{k} {cov[k]:,}" for k in ("Agent", "前端", "后端", "测试")) if cov else "见 output/meta.json"
    rows = [
        [C("七、岗位职责段落高频词（每类 Top12）", "title"), None, None, None, None],
        [C(f"先按「岗位职责/工作职责/职位描述」等标记切出职责段落，再单独分词统计"
           f"（覆盖率分母为能切出职责段落的 JD 数：{cov_txt}）。", "sub"), None, None, None, None],
        [C("岗位类别", "th"), C("排名", "th"), C("词", "th"), C("出现次数", "th"), C("职责段落覆盖率%", "th")],
    ]
    for r in T["duty"]["rows"]:
        rows.append([C(r[0], "tdC"), C(r[1], "tdC"), C(r[2], "tdL"), C(r[3], "num"), C(r[4], "dec")])
    return dict(name="07_职责词", rows=rows, merges=["A1:E1", "A2:E2"],
                cols={"A": 12, "B": 8, "C": 20, "D": 14, "E": 20}, heights={1: 34, 2: 42, 3: 30}, freeze="A4")


def page08(T):
    rows = [
        [C("八、学历与经验要求：四类对照", "title")] + [None] * 6,
        [C("口径为四类全部 7,674 条（未做文本去重，与阶段 3 一致）；只统计「可判定」样本，未标注不计入分母。", "sub")] + [None] * 6,
    ]
    a = len(rows) + 1
    rows.append([C("学历", "block")] + [None] * 6)
    rows.append([C("岗位类别", "th"), C("可判定样本", "th"), C("大专及以下%", "th"), C("本科%", "th"),
                 C("硕士%", "th"), C("博士%", "th"), C("学历不限%", "th")])
    for r in T["edu"]["rows"]:
        rows.append([C(r[0], "tdC"), C(r[1], "num"), C(r[2], "dec"), C(r[3], "dec"),
                     C(r[4], "dec"), C(r[5], "dec"), C(r[6], "dec")])
    b = len(rows) + 1
    rows.append([C("工作经验", "block")] + [None] * 6)
    rows.append([C("岗位类别", "th"), C("可判定样本", "th"), C("应届/在校%", "th"), C("1年以内%", "th"),
                 C("1-3年%", "th"), C("3-5年%", "th"), C("5年以上%", "th")])
    for r in T["exp"]["rows"]:
        rows.append([C(r[0], "tdC"), C(r[1], "num"), C(r[2], "dec"), C(r[3], "dec"),
                     C(r[4], "dec"), C(r[5], "dec"), C(r[6], "dec")])
    rows.append([C("注：经验字段仅 34.4% 可判定（原始字段大面积缺失，靠 JD 正文正则兜底），是本维度结论最弱的一环；"
                   "测试类「1-3 年最集中、应届最低」的结论与实习岗占比 19.9% 相互印证，可交叉支持。", "note")] + [None] * 6)
    return dict(name="08_学历经验", rows=rows,
                merges=["A1:G1", "A2:G2", f"A{a}:G{a}", f"A{b}:G{b}", f"A{len(rows)}:G{len(rows)}"],
                cols={"A": 14, "B": 14, "C": 15, "D": 12, "E": 12, "F": 12, "G": 14},
                heights={1: 34, 2: 40, 4: 26, 10: 26, len(rows): 46})


def page09(T):
    meta = T["meta"]
    rows = [
        [C("九、方法与口径（可复现参数）", "title"), None, None],
        [C("全部参数在脚本里可改；改词表或停用词后重跑 stage4_textmine.py 即可生效（停用词为后置过滤，不需重新分词）。", "sub"), None, None],
        [C("环节", "th"), C("设置", "th"), C("说明", "thLeft")],
    ]
    dedup_pct = round(meta["n_dedup_removed"] / meta["n_docs_raw"] * 100, 1)
    M = [
        ["语料范围", "keep=1 且 is_cs_job=1", f"阶段 2 的计算机相关岗位 {meta['n_docs_raw']:,} 条，剔除硬件/制造、非技术职能、未分类"],
        ["文本去重", "去掉空白与标点后取 MD5，同文只留 1 条",
         f"删 {meta['n_dedup_removed']:,} 条（{dedup_pct:.1f}%），{meta['n_docs']:,} 条进入文本统计；学历经验不参与去重"],
        ["清洗规则", "去 HTML/脚本/链接/邮箱/电话，全角转半角，压缩空白，英文小写", "保留 + # . / - 等技术符号，避免 c++/c#/node.js 被破坏"],
        ["技术词保护", f"{meta['tech_terms']} 条词典 + 最长优先别名匹配", "命中即整词落地，不被 jieba 切碎：spring boot、react native、function calling 等"],
        ["中文分词", "jieba 精确模式，HMM 关闭，加载 29 个补充词", "关闭 HMM 减少生造词；中文技术词（向量数据库、分库分表）加入用户词典"],
        ["停用词", f"{meta['stopwords']} 个（通用虚词 + JD 模板词 + 英文停用词）", "过滤后为后置步骤，改词表无需重新分词；词表见 lexicon/stopwords.txt"],
        ["词频指标", "出现次数 + 文档覆盖率（df / N）", "覆盖率更稳，避免长 JD 靠篇幅取胜"],
        ["TF-IDF", "（1+ln tf）×（ln((1+N)/(1+df))+1），sklearn smooth_idf 写法",
         f"IDF 用文档级 df（{meta['n_docs']:,} 篇），TF 用类内词频；至少出现在 {meta.get('min_df_for_tfidf', 20)} 篇 JD 才入选"],
        ["区分度判别", "lift = 本类覆盖率 ÷ 其他类最高覆盖率", "lift≥2 且其他类<5% 记「本类特有」，≥1.5 记「本类显著」"],
        ["职责抽取", "正则切「岗位职责」段，止于「任职要求」等标记",
         "切不到就跳过；四类共 " + f"{sum(meta.get('duty_paragraph_coverage', {}).values()):,}" + " 篇切出职责段落"],
        ["学历/经验归并", "与阶段 3 同一套规则（norm_edu / exp_bucket）", "保证阶段 3、4 数字可对齐；经验仅 34.4% 可判定"],
    ]
    for r in M:
        rows.append([C(r[0], "qq"), C(r[1], "tdTop"), C(r[2], "tdTop")])

    b = len(rows) + 2
    rows.append([C("文本级去重诊断：被重复投递最多的 JD 模板（前 10）", "block"), None, None])
    rows.append([C("重复条数", "th"), C("岗位类别", "th"), C("标题", "th"), C("涉及公司数", "th")])
    for r in T["templ"]["rows"]:
        rows.append([C(r[0], "num"), C(r[1], "tdC"), C(r[2], "tdL"), C(r[3], "num")])
    top = T["templ"]["rows"][0] if T["templ"]["rows"] else ["—", "—", "—", "—"]
    rows.append([C(f"注：这份诊断表也解释了为什么阶段 4 必须先做文本级去重 —— 最长的一份模板被 {top[3]} 家公司共投 {top[0]} 次"
                   f"（占总语料 {top[0] / meta['n_docs_raw'] * 100:.1f}%），若按记录计数，它的专有词会直接占据 Agent 类词频 Top3。", "note"),
                 None, None])

    heights = {1: 34, 2: 36, 3: 26, b: 26}
    for i in range(3, b - 2):
        c = rows[i]
        heights[i + 1] = height_for([c[1]["v"], c[2]["v"]], [40, 88], 10)
    return dict(name="09_方法口径", rows=rows,
                merges=["A1:C1", "A2:C2", f"A{b}:C{b}", f"A{len(rows)}:C{len(rows)}"],
                cols={"A": 16, "B": 44, "C": 88}, heights=heights)


def page10():
    rows = [
        [C("十、词云与热力图清单", "title"), None, None, None],
        [C("3 张合成图 + 4 张单类词云，均为 200dpi PNG，位于 figures/ 目录，可直接插入 PPT。", "sub"), None, None, None],
        [C("文件", "th"), C("图名", "th"), C("读法", "thLeft"), None],
    ]
    F = [
        ["fig8_词云_总体.png", "图 8 总体词云", "字号＝出现次数，115 词；看「整体技能池」的构成，但注意高频词里混有通用词（数据、模型、工具）。"],
        ["fig9_词云_四类.png", "图 9 四类词云对照（2×2）", "每类取自身 Top85，版式一致可横向比字号；子标题带该类样本量。"],
        ["词云_Agent.png / 词云_前端.png / 词云_后端.png / 词云_测试.png", "四张单类词云", "与图 9 同源，适合单页汇报或与画像段落并排。"],
        ["fig10_技能类别热力图.png", "图 10 技能类别覆盖率热力图", "15 个技能类别 × 四类岗位的平均覆盖率；用来一眼看出「哪类的哪类能力被强调」。"],
    ]
    for q in F:
        rows.append([C(q[0], "tdL"), C(q[1], "tdL"), C(q[2], "tdL"), None])
    heights = {1: 34, 2: 32, 3: 26}
    for i, r in enumerate(F):
        heights[4 + i] = height_for([r[0], r[2]], [40, 90], 10)
    return dict(name="10_图表清单", rows=rows, merges=["A1:D1", "A2:D2"],
                cols={"A": 40, "B": 30, "D": 4, "C": 90}, heights=heights)


# ------------------------------------------------------------------ 入口
def ensure_tables() -> dict:
    missing = [n for n in CSV_DEPS if not (OUT / n).exists()]
    if missing:
        sys.exit("[错误] output/ 里缺少：" + "、".join(missing) +
                 "\n       请先运行：python stage4_textmine.py（或直接用 python run_all.py）")
    p = BASE / "tables4.json"
    need = not p.exists()
    if not need:
        t = p.stat().st_mtime
        need = any((OUT / n).stat().st_mtime > t for n in CSV_DEPS)
    if need:
        print("[1/2] 汇总 tables4.json …")
        subprocess.run([sys.executable, str(BASE / "build_materials.py")], check=True)
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser(description="阶段 4：生成 11 页交付物 Excel")
    ap.add_argument("--out", default=str(BASE / "阶段4_文本挖掘与岗位对比.xlsx"),
                    help="输出 xlsx 路径")
    args = ap.parse_args()

    T = ensure_tables()
    print("[2/2] 写 Excel …")
    wb = Workbook()
    wb.remove(wb.active)
    for page in (page00(T), page01(), page02(), page03(T), page04(T), page05(T),
                 page06(T), page07(T), page08(T), page09(T), page10()):
        add_sheet(wb, page["name"], page["rows"], page.get("merges", ()), page.get("cols"),
                  page.get("heights"), page.get("freeze"))

    out = Path(args.out).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    print(f"[完成] {out}（{len(wb.sheetnames)} 页：{'、'.join(wb.sheetnames)}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
