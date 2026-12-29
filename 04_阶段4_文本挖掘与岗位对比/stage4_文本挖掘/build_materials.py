# -*- coding: utf-8 -*-
"""把阶段 4 的统计 CSV 汇总成生成 xlsx 用的 JSON 素材（tables4.json）。"""
import json
from pathlib import Path

import pandas as pd

O = Path(__file__).resolve().parent / "output"
T = {}


def put(df: pd.DataFrame) -> dict:
    rows = []
    for r in df.itertuples(index=False):
        row = []
        for v in r:
            if isinstance(v, float) and pd.isna(v):
                row.append(None)
            elif v is None:
                row.append(None)
            elif hasattr(v, "item"):
                row.append(v.item())
            else:
                row.append(v)
        rows.append(row)
    return {"headers": [str(c) for c in df.columns], "rows": rows}


def rd(name: str) -> pd.DataFrame:
    return pd.read_csv(O / name)


meta = json.loads((O / "meta.json").read_text(encoding="utf-8"))
T["meta"] = meta

# 总体词频 Top100
f = rd("词频_总体_Top200.csv").head(100)[
    ["排名", "词", "出现次数", "出现该词的JD数", "文档覆盖率%", "技能类别", "技术词"]].copy()
f["技能类别"] = f["技能类别"].fillna("—")
T["freq"] = put(f)

# 高频技能分类表：总体覆盖率 >= 2% 的全部技能
s = rd("技能分类表.csv")
s = s[s["总体覆盖率%"] >= 2].copy()
s = s[["技能类别", "技能", "总体覆盖率%", "Agent覆盖率%", "前端覆盖率%",
       "后端覆盖率%", "测试覆盖率%", "优势类别", "优势差值pp"]]
s = s.sort_values(["技能类别", "总体覆盖率%"], ascending=[True, False])
T["skill"] = put(s)

# 四类词频对照（前 45）
w = rd("词频_四类对比矩阵.csv").head(45)[
    ["词", "四类合计次数", "Agent_次数", "前端_次数", "后端_次数", "测试_次数",
     "Agent_覆盖率%", "前端_覆盖率%", "后端_覆盖率%", "测试_覆盖率%", "技能类别"]].copy()
w["技能类别"] = w["技能类别"].fillna("—")
T["four"] = put(w)

# TF-IDF 四类 Top30
t = rd("TFIDF_四类_Top30.csv")[
    ["岗位类别", "排名", "词", "类内次数", "类内文档覆盖率%", "df", "idf", "TFIDF",
     "lift", "其他类最高覆盖率%", "区分度判别", "技能类别"]].copy()
t["技能类别"] = t["技能类别"].fillna("—")
T["tfidf"] = put(t)

# 职责词（每类 Top12）
d = rd("职责_Top20_四类.csv")
d = d[d["排名"] <= 12][["岗位类别", "排名", "词", "出现次数", "职责段落覆盖率%"]]
T["duty"] = put(d)

# 学历 / 经验
T["edu"] = put(rd("学历_四类占比.csv"))
T["exp"] = put(rd("经验_四类占比.csv"))

# 技能类别汇总
c = rd("技能类别_四类对比.csv")[["技能类别", "技能数", "Agent平均覆盖率%", "前端平均覆盖率%",
                                 "后端平均覆盖率%", "测试平均覆盖率%", "最强类别"]]
T["cat"] = put(c)

# 模板重复诊断（前 10）
T["templ"] = put(rd("模板化JD_重复诊断.csv").head(10))

out = Path(__file__).resolve().parent / "tables4.json"
json.dump(T, open(out, "w", encoding="utf-8"), ensure_ascii=False)
print({k: (len(v["rows"]) if isinstance(v, dict) and "rows" in v else "-") for k, v in T.items()})
