# -*- coding: utf-8 -*-
"""把阶段 3 的统计 CSV 汇总成 buildxlsx 需要的 JSON 素材。"""
import json
from pathlib import Path
import pandas as pd

# 路径自动定位到脚本所在目录，不用改任何绝对路径
BASE = Path(__file__).resolve().parent
O = BASE / "output"
F = BASE / "figures"

def rd(name):
    return pd.read_csv(O / f"{name}.csv")

def put(df):
    rows = []
    for r in df.itertuples(index=False):
        row = []
        for v in r:
            if isinstance(v, float) and pd.isna(v):
                row.append(None)
            elif hasattr(v, "item"):
                row.append(v.item())
            else:
                row.append(v)
        rows.append(row)
    return {"headers": [str(c) for c in df.columns], "rows": rows}

T = {}
T["t1"] = put(rd("表1_岗位数量总览"))
T["t2"] = put(rd("表2_岗位类别分布"))
T["t3"] = put(rd("表3_四类岗位对比"))
T["t4"] = put(rd("表4_年度趋势"))
T["t5"] = put(rd("表5_年度×四类"))
t6 = rd("表6_月度序列")[["月份", "记录数", "环比%", "是否完整月", "来源_official", "来源_nowcoder"]]
t6 = t6.rename(columns={"来源_official": "来源_官网", "来源_nowcoder": "来源_牛客"})
T["t6"] = put(t6)
T["t7"] = put(rd("表7_学历分布"))
T["t8"] = put(rd("表8_经验分布"))
T["t9"] = put(rd("表9_城市Top20"))
T["t9b"] = put(rd("表9b_城市层级"))
t10 = rd("表10_发布时长分布").rename(columns={"bin": "发布时长分组"})
T["t10"] = put(t10)
t10b = rd("表10b_时间质量诊断")
t10b["数值"] = t10b["数值"].map(lambda v: int(v) if isinstance(v, str) and v.isdigit() else v)
T["t10b"] = put(t10b)
T["t7b"] = put(rd("表7b_城市层级×学历"))

def slim(df, key):
    out = df[[key, "计算机岗记录数", "占可判定样本%"] +
             [f"{k}占可判定%" for k in ["Agent", "前端", "后端", "测试"]]].copy()
    out.columns = [key, "计算机岗记录数", "占可判定%", "Agent占比%", "前端占比%", "后端占比%", "测试占比%"]
    return out

T["t7s"] = put(slim(rd("表7_学历分布"), "学历/经验要求"))
T["t8s"] = put(slim(rd("表8_经验分布"), "经验要求"))

caps = pd.read_csv(F / "图注.csv")
T["caps"] = put(caps[["no", "title", "file", "conclusion"]])

stats = json.loads((O / "stats.json").read_text(encoding="utf-8"))
T["meta"] = stats

json.dump(T, open(BASE / "tables3.json", "w", encoding="utf-8"), ensure_ascii=False)
print("已写出", BASE / "tables3.json")
print({k: (len(v["rows"]) if isinstance(v, dict) and "rows" in v else "-") for k, v in T.items()})
print("t5 headers", T["t5"]["headers"])
print("t6 headers", T["t6"]["headers"])
print("t10 headers", T["t10"]["headers"])
