# -*- coding: utf-8 -*-
"""面向候选人的技术掌握清单：242 词 + 词典外精确品牌，统一全文别名匹配口径。
输出：
  output/15_精确技术_四类覆盖率.csv
  <工作区>/候选人技术掌握清单.xlsx
  <工作区>/候选人技术掌握清单.md
"""
from __future__ import annotations
import json, re, sys
from pathlib import Path
import pandas as pd
BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]   # 工作区根目录 .../终期汇报/终期汇报
sys.path.insert(0, str(BASE))
from stage5_analyze import build_matcher

FAM = ["Agent", "前端", "后端", "测试"]
jobs = pd.read_csv(BASE / "data/clean_jobs.csv.gz", low_memory=False)
toks = pd.read_csv(BASE / "data/jd_tokens.csv.gz", keep_default_na=False)
ded = jobs[jobs["record_id"].isin(set(toks["record_id"]))].copy()
texts = {f: ded.loc[ded["job_family4"] == f, "full_jd"].fillna("").str.lower().tolist() for f in FAM}
N = {f: len(texts[f]) for f in FAM}

# ---- 词表：阶段4(225) + 阶段5扩展(17) + 词典外精确品牌补充
lex = json.loads((BASE / "lexicon/tech_terms.json").read_text(encoding="utf-8"))["terms"]
ext = json.loads((BASE / "lexicon/ai_extra_terms.json").read_text(encoding="utf-8"))["terms"]
meta = {}
for t in lex:
    meta[t["canonical"].lower()] = dict(name=t["canonical"], cat=t.get("category", ""),
                                        aliases=t["aliases"] + [t["canonical"]], src="词典")
for t in ext:
    c = t["canonical"].lower()
    if c not in meta:
        meta[c] = dict(name=t["canonical"], cat=t.get("category", ""),
                       aliases=t["aliases"] + [t["canonical"]], src="词典")

EXTRA = {
 "claude": (["claude", "claude code"], "AI编码工具"),
 "cursor": (["cursor"], "AI编码工具"),
 "codex": (["codex"], "AI编码工具"),
 "harness": (["harness"], "AI编码工具"),
 "coding": (["coding", "vibe coding"], "AI编码工具"),
 "memory": (["memory"], "Agent工程"),
 "langgraph": (["langgraph"], "AI框架"),
 "canoe": (["canoe", "can oe"], "车载测试工具"),
 "hil": (["hil", "hardware-in-the-loop"], "车载测试工具"),
 "capl": (["capl"], "车载测试工具"),
 "labview": (["labview"], "车载测试工具"),
 "canape": (["canape"], "车载测试工具"),
 "dspace": (["dspace"], "车载测试工具"),
 "ros": (["ros", "ros2", "robot operating system"], "车载/机器人"),
 "adas": (["adas"], "车载/机器人"),
 "ecu": (["ecu"], "车载/机器人"),
 "pcba": (["pcba"], "硬件测试"),
 "fmea": (["fmea"], "硬件测试"),
 "aspice": (["aspice"], "硬件测试"),
 "dft": (["dft"], "硬件测试"),
 "emc": (["emc"], "硬件测试"),
 "loadrunner": (["loadrunner"], "测试工具"),
 "unittest": (["unittest"], "测试工具"),
 "gitlab": (["gitlab"], "工程实践"),
 "adb": (["adb"], "测试工具"),
 "jvm": (["jvm"], "系统基础"),
 "tomcat": (["tomcat"], "后端框架"),
 "robot framework": (["robot framework", "robotframework"], "测试工具"),
 "quality center": (["quality center"], "测试工具"),
 "wireshark": (["wireshark"], "测试工具"),
 "vector": (["vector"], "车载测试工具"),
}
for name, (ali, cat) in EXTRA.items():
    if name not in meta:
        meta[name] = dict(name=name, cat=cat, aliases=ali + [name], src="补充")

# ---- 统一全文匹配
rows = []
for k, m in meta.items():
    pat = build_matcher(m["aliases"])
    cov = {f: sum(1 for s in texts[f] if pat.search(s)) for f in FAM}
    p = {f: round(cov[f] / N[f] * 100, 1) for f in FAM}
    rows.append(dict(技术=m["name"], 类别=m["cat"], 来源=m["src"],
                     **{f + "命中数": cov[f] for f in FAM},
                     **{f + "覆盖率%": p[f] for f in FAM}))
df = pd.DataFrame(rows)
df.to_csv(BASE / "output/15_精确技术_四类覆盖率.csv", index=False, encoding="utf-8-sig")

# ---- 分桶：语言与计算机基础 / 岗位能力与方法 / 精确框架·平台·工具
BASIC_CATS = {"编程语言", "系统基础", "前端基础"}
BASIC_NAMES = {"算法", "数据结构", "操作系统", "计算机网络", "设计模式", "高并发", "分布式", "多线程", "性能优化", "机器学习", "深度学习", "计算机视觉", "图形学", "推荐系统", "搜索排序", "音视频", "事务", "索引", "缓存", "负载均衡", "网关", "中间件", "消息队列", "微服务", "分库分表"}
ABILITY_CATS = {"测试"}
ABILITY_NAMES = {"测试用例", "自动化测试", "性能测试", "功能测试", "测试开发", "单元测试", "接口测试", "回归测试", "安全测试", "白盒测试", "黑盒测试", "兼容性测试", "冒烟测试", "持续测试", "缺陷管理", "评测", "微调", "模型训练", "推理", "多模态", "上下文", "知识库", "提示词"}
def bucket(r):
    n, c = r["技术"], r["类别"]
    if c in BASIC_CATS or n in BASIC_NAMES: return "语言与计算机基础"
    if n in ABILITY_NAMES or (c == "测试" and not re.search(r"[a-z]", n)): return "岗位能力与方法"
    return "精确框架·平台·工具"
df["分组"] = df.apply(bucket, axis=1)

def tier(p):
    if p >= 20: return "核心必会"
    if p >= 8: return "强烈建议"
    if p >= 2: return "加分项"
    return "细分/长尾"
for f in FAM:
    df[f + "分层"] = df[f + "覆盖率%"].map(tier)

# ---- 写 Excel（直接 openpyxl，避免 ExcelWriter 的 active sheet 兼容问题）
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
xlsx = ROOT / "候选人技术掌握清单.xlsx"
wb = openpyxl.Workbook()
wb.remove(wb.active)

def add_sheet(title, d):
    ws = wb.create_sheet(title)
    ws.append(list(d.columns))
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1E4FA8")
        c.alignment = Alignment(horizontal="center")
    for row in d.itertuples(index=False, name=None):
        ws.append(list(row))
    for i, col in enumerate(d.columns, 1):
        width = max(10, min(28, int(d[col].astype(str).str.len().max() if len(d) else 10) + 2, 28))
        width = max(width, len(str(col)) * 1.6 + 2)
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "A2"

ov = pd.DataFrame({"岗位类别": FAM, "去重JD数": [N[f] for f in FAM],
                   "核心必会(≥20%)": [int((df[f + "分层"] == "核心必会").sum()) for f in FAM],
                   "强烈建议(8-20%)": [int((df[f + "分层"] == "强烈建议").sum()) for f in FAM],
                   "加分项(2-8%)": [int((df[f + "分层"] == "加分项").sum()) for f in FAM]})
add_sheet("00_总览", ov)
for f in FAM:
    sub = df[df[f + "覆盖率%"] > 0].sort_values(f + "覆盖率%", ascending=False)
    add_sheet(f, sub[["技术", "分组", "类别", f + "覆盖率%", f + "命中数", f + "分层", "来源"]].reset_index(drop=True))
sw = ["selenium", "pytest", "jmeter", "postman", "jenkins", "appium", "charles"]
hw = ["hil", "canoe", "ros", "labview", "capl", "adas", "fmea"]
add_sheet("测试_两赛道工具", pd.DataFrame({"通用软件测试工具": sw, "车载硬件测试工具": hw}))

# ---- 写 Markdown
L = []
L.append("# 四类岗位技术掌握清单（候选人参考版）\n")
L.append("> 数据来源：2025-01 至 2026-08 招聘 JD，文本去重后四类共 5,743 篇（Agent 1,074 / 前端 1,144 / 后端 1,952 / 测试 1,573）。")
L.append("> 覆盖率 = 该岗 JD 中明确点名该技术的比例（全文别名匹配，大小写不敏感）。**这是「多少 JD 白纸黑字写了它」，不是「学会它有多重要」，也不是「全市场需求占比」。**\n")
L.append("## 怎么用这份清单\n")
L.append("1. **先按「核心必会 ≥20%」打底**：这是该岗超过 1/5 的 JD 都明确要求的硬门槛，漏了会直接被筛掉。")
L.append("2. **再按「强烈建议 8–20%」拉开差距**：多数 Ale/主力岗位要求，简历上有明显加分。")
L.append("3. **「加分项 2–8%」「细分/长尾 <2%」按目标赛道挑**：工具品牌大多在这一层，不必全学，选定方向后学 2–3 个即可。")
L.append("4. **精确品牌点名率低 ≠ 不重要**：JD 常写「熟悉主流测试工具」而不点名，工具也可互相替换；覆盖率只用来排学习优先级，别当作「这个工具没用」。\n")

INTRO = {
 "Agent": "面向大模型/智能体应用与工程化：Python 打底，RAG / Prompt / Function Calling 是核心，再往评测、微调、Agent 框架与工具链延伸。",
 "前端": "JS/TS + 主流框架为核心，但真实岗位比想象更宽：移动端（Android/iOS/Kotlin/Swift）与计算机基础是隐形门槛。",
 "后端": "Java/Go + C++/Python 语言功底、算法与高并发/分布式是底盘，再叠加 Spring、数据库、缓存、消息队列与云原生。",
 "测试": "先分清赛道：通用软件测试以 Python + 用例/自动化/性能为主；车载·硬件·嵌入式测试另有一套工具（CANoe/HIL/LabVIEW），两套不要混学。",
}
for f in FAM:
    L.append(f"\n## {f}（n={N[f]}）\n")
    L.append(INTRO[f] + "\n")
    for g in ["语言与计算机基础", "精确框架·平台·工具", "岗位能力与方法"]:
        sub = df[(df["分组"] == g) & (df[f + "覆盖率%"] > 0)].sort_values(f + "覆盖率%", ascending=False)
        # 只列 >=2% 的，长尾在下面单独提示
        main = sub[sub[f + "覆盖率%"] >= 2]
        if len(main) == 0: continue
        L.append(f"### {g}\n")
        L.append("| 层级 | 技术 / 工具 | 覆盖率 | 命中数 |")
        L.append("|---|---|---:|---:|")
        for _, r in main.iterrows():
            L.append(f"| {r[f+'分层']} | {r['技术']} | {r[f+'覆盖率%']}% | {int(r[f+'命中数'])} |")
        L.append("")
    tail = df[(df[f + "覆盖率%"] > 0) & (df[f + "覆盖率%"] < 2)].sort_values(f + "覆盖率%", ascending=False)
    if len(tail):
        sample = "、".join(f"{r['技术']} {r[f+'覆盖率%']}%" for _, r in tail.head(18).iterrows())
        L.append(f"<details><summary>细分/长尾（<2%，共 {len(tail)} 项，按目标方向选学）</summary>\n\n{sample}\n\n</details>\n")

# 测试岗赛道对照
jobs2 = pd.read_csv(BASE / "data/clean_jobs.csv.gz", low_memory=False)
ded2 = jobs2[jobs2["record_id"].isin(set(toks["record_id"]))]
t = ded2[ded2["job_family4"] == "测试"].copy(); t["full_jd"] = t["full_jd"].fillna("")
hwre = re.compile(r"pcba|硬件测试|车载|车机|车云|嵌入式|板级|射频|音频信号|工控|整机测试|可靠性测试|环境试验|emc|fmea|canoe|hil|capl|labview|ecu|adas|dspace|vector", re.I)
t["赛道"] = t["full_jd"].map(lambda s: "车载/硬件/嵌入式" if hwre.search(s) else "通用软件/互联网")
nsw = int((t["赛道"] == "通用软件/互联网").sum()); nhw = int((t["赛道"] == "车载/硬件/嵌入式").sum())
def cov_in(sub, kw):
    pat = build_matcher([kw, kw.lower()])
    return round(100 * sum(1 for s in sub["full_jd"].str.lower() if pat.search(s)) / len(sub), 1)
swf, hwf = t[t["赛道"] == "通用软件/互联网"], t[t["赛道"] == "车载/硬件/嵌入式"]
L.append("\n## 特别提示：测试岗的两条赛道（别学错方向）\n")
L.append(f"1,573 篇测试 JD 中，约 **{nhw} 篇（{round(nhw/len(t)*100,1)}%）** 含车载/硬件/嵌入式线索，{nsw} 篇为通用软件/互联网。两类的精确工具几乎不重叠：\n")
L.append("| 通用软件/互联网测试（n=%d） | 覆盖率 | 车载/硬件/嵌入式测试（n=%d） | 覆盖率 |" % (nsw, nhw))
L.append("|---|---:|---|---:|")
sw_list = ["pytest", "selenium", "jmeter", "postman", "jenkins", "appium", "charles"]
hw_list = ["hil", "canoe", "ros", "labview", "capl", "adas", "fmea"]
for a, b in zip(sw_list, hw_list):
    L.append(f"| {a} | {cov_in(swf,a)}% | {b} | {cov_in(hwf,b)}% |")
L.append("\n> 投递前先看目标公司/岗位属于哪一类：软件测试练 Python + 用例/自动化/接口；车载硬件测试则要看 CANoe、HIL、CAPL、LabVIEW、CAN 总线、ASPICE 等。\n")

L.append("\n---\n")
L.append("### 口径与边界\n")
L.append("- 分母为文本去重后各类 JD 数；同一 JD 命中多个技术会分别计数，故各行百分比不可相加。")
L.append("- 精确品牌点名率低（如测试工具普遍 <5%）主要因为 JD 多用「熟悉主流工具」等泛指表达或自研工具链，**不是这些技能不需要**；清单用覆盖率排学习优先级，不作重要性判定。")
L.append("- 完整 242+ 词四类覆盖率见 `阶段5_AI对比与验证_完整包_.../output/15_精确技术_四类覆盖率.csv` 与 `候选人技术掌握清单.xlsx`。")

# ---- 附录：纯软件测试（剔除车载/硬件 509 篇）三口径对照
hwre2 = re.compile(r"pcba|硬件测试|车载|车机|车云|嵌入式|板级|射频|音频信号|工控|整机测试|可靠性测试|环境试验|emc|fmea|can oe|canoe|hil|capl|labview|ecu|adas|dspace|vector", re.I)
t2 = ded2[ded2["job_family4"] == "测试"].copy()
t2["赛道"] = t2["full_jd"].map(lambda s: "车载/硬件/嵌入式" if hwre2.search(s) else "纯软件/互联网")
sw2 = t2[t2["赛道"] == "纯软件/互联网"]["full_jd"].str.lower().tolist()
hw2 = t2[t2["赛道"] == "车载/硬件/嵌入式"]["full_jd"].str.lower().tolist()
all2 = t2["full_jd"].str.lower().tolist()
G = {"全量1573": all2, "纯软件1064": sw2, "车载硬件509": hw2}
N2 = {k: len(v) for k, v in G.items()}
cmp_rows = []
for k, m in meta.items():
    pat = build_matcher(m["aliases"])
    cov = {g: sum(1 for s in ss if pat.search(s)) for g, ss in G.items()}
    p = {g: round(cov[g] / N2[g] * 100, 1) for g in G}
    cmp_rows.append(dict(技术=m["name"], 类别=m["cat"],
                         全量命中=cov["全量1573"], 全量覆盖率=p["全量1573"],
                         纯软件命中=cov["纯软件1064"], 纯软件覆盖率=p["纯软件1064"],
                         车载硬件命中=cov["车载硬件509"], 车载硬件覆盖率=p["车载硬件509"],
                         差值_纯软件减全量=round(p["纯软件1064"] - p["全量1573"], 1)))
cmp = pd.DataFrame(cmp_rows)
cmp.to_csv(BASE / "output/16_纯软件测试_三口径对照.csv", index=False, encoding="utf-8-sig")
add_sheet("纯软件测试_三口径对照", cmp.sort_values("纯软件覆盖率", ascending=False).reset_index(drop=True))

L.append("\n## 附录：纯软件测试（剔除车载/硬件 509 篇，n=1,064）三口径对照\n")
L.append("把 1,573 篇测试 JD 按正文硬件/车载线索拆成「纯软件/互联网 1,064」与「车载/硬件/嵌入式 509」，同一技术三口径覆盖率如下（%）。**用途**：回答「如果只算软件测试，工具到底占多少」。\n")
L.append("| 技术 | 全量 1,573 | 纯软件 1,064 | 车载硬件 509 | 说明 |")
L.append("|---|---:|---:|---:|---|")
cmp_keys = ["python", "测试用例", "自动化测试", "性能测试", "功能测试", "测试开发", "java", "go", "c++", "linux", "shell", "ci/cd",
            "接口测试", "单元测试", "回归测试", "安全测试", "缺陷管理", "sql",
            "pytest", "selenium", "jmeter", "postman", "jenkins", "jira", "charles", "appium", "fiddler", "禅道", "loadrunner",
            "canoe", "hil", "capl", "labview", "ros", "adas", "fmea"]
for k in cmp_keys:
    r = cmp[cmp["技术"].str.lower() == k.lower()]
    if not len(r): continue
    r = r.iloc[0]
    s, h = r["纯软件覆盖率"], r["车载硬件覆盖率"]
    if s < 1 and h >= 2: note = "车载/硬件侧专用"
    elif h < 1 and s >= 2: note = "软件侧专用"
    elif s - h >= 6: note = "两赛道通用（软件侧偏高）"
    elif h - s >= 6: note = "两赛道通用（硬件侧偏高）"
    else: note = "两赛道通用"
    L.append(f"| {r['技术']} | {r['全量覆盖率']} | {r['纯软件覆盖率']} | {r['车载硬件覆盖率']} | {note} |")
L.append("\n**三条结论**：\n")
L.append("1. **剔除硬件测试后，软件测试工具依然全部 <5%**：pytest 3.9%、selenium 3.3%、jmeter 3.6%、postman 2.3%、jenkins 3.0%、jira 2.3%。这再次证明「工具占比低」不是被硬件测试稀释出来的，主因是 JD 用「熟悉主流工具」等泛指表达、或要求自研工具链。")
L.append("2. **真正拉开两赛道的是语言与领域工具**：纯软件侧 Java 27.4% / Go 13.6% / SQL 6.5% / 接口测试 6.7% 明显更高；车载硬件侧则是 CANoe 11.0% / HIL 13.6% / LabVIEW 6.3% / CAPL 5.1% / ADAS 5.9%，在纯软件组几乎为 0。")
L.append("3. **通用底盘两赛道一致**：Python 47.1% vs 49.3%、测试用例 34.8% vs 42.6%、自动化测试 30.3% vs 39.3%，说明无论哪个赛道，编码能力与测试方法论都是硬门槛。")
L.append("\n> 拆分口径：正文命中 `pcba|硬件测试|车载|车机|车云|嵌入式|板级|射频|音频信号|工控|整机测试|可靠性测试|环境试验|emc|fmea|canoe|hil|capl|labview|ecu|adas|dspace|vector` 任一即归入车载/硬件组（509 篇），其余为纯软件/互联网（1,064 篇）。这是正文线索判定，非人工逐条复核，边界仍可能有少量交叉。")
L.append("\n> 完整 273 词三口径对照见 `阶段5_AI对比与验证_完整包_.../output/16_纯软件测试_三口径对照.csv` 与工作簿 `纯软件测试_三口径对照` 页。")

(ROOT / "候选人技术掌握清单.md").write_text("\n".join(L), encoding="utf-8")
wb.active = 0
wb.save(xlsx)
print("written:", ROOT / "候选人技术掌握清单.md")
print("written:", xlsx)
print("written:", BASE / "output/15_精确技术_四类覆盖率.csv")
print("词表", len(df), "各类核心必会数", {f: int((df[f+"分层"]=="核心必会").sum()) for f in FAM})
