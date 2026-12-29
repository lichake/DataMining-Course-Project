# -*- coding: utf-8 -*-
"""阶段 4 一键跑：文本挖掘 → 词云/热力图 → Excel 交付物。

    python run_all.py                # 全流程（命中分词缓存约 10 秒；首次分词约 2.7 分钟）
    python run_all.py --no-cache     # 忽略分词缓存，强制重新分词
    python run_all.py --input xxx.csv.gz   # 换一份阶段 2 的 clean_jobs.csv.gz

顺序执行：
    1) stage4_textmine.py   词频 / TF-IDF / 技能对比 / 职责词 / 学历经验  → output/*.csv
    2) stage4_wordcloud.py  图 8 总体词云、图 9 四类词云、图 10 热力图 + 4 张单类词云 → figures/*.png
    3) build_xlsx.py        11 页 Excel  → 阶段4_文本挖掘与岗位对比.xlsx
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent


def run(label: str, script: str, extra: list[str] | None = None) -> None:
    print(f"\n{'=' * 68}\n>> {label}：{script}\n{'=' * 68}", flush=True)
    t0 = time.time()
    r = subprocess.run([sys.executable, str(BASE / script)] + (extra or []))
    if r.returncode != 0:
        sys.exit(f"\n[中断] {script} 运行失败（返回码 {r.returncode}），已停止。"
                 f"\n       请先看上面的报错；常见原因：没装依赖（pip install -r requirements.txt）"
                 f"或缺 clean_jobs.csv.gz。")
    print(f"[OK] {label} 完成，用时 {time.time() - t0:.1f} 秒", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="阶段 4 全流程一键运行")
    ap.add_argument("--input", default=None, help="阶段 2 的 clean_jobs.csv.gz；不填则自动搜索")
    ap.add_argument("--no-cache", action="store_true", help="忽略分词缓存，强制重新分词")
    args = ap.parse_args()

    extra = []
    if args.input:
        extra += ["--input", args.input]
    if args.no_cache:
        extra += ["--no-cache"]

    t0 = time.time()
    run("① 文本挖掘", "stage4_textmine.py", extra)
    run("② 词云与热力图", "stage4_wordcloud.py")
    run("③ Excel 交付物", "build_xlsx.py")

    # 列出产出，方便核对
    print(f"\n{'=' * 68}\n交付物（总用时 {time.time() - t0:.1f} 秒）\n{'=' * 68}")
    out = BASE / "output"
    figs = BASE / "figures"
    csvs = sorted(p.name for p in out.glob("*.csv"))
    pngs = sorted(p.name for p in figs.glob("*.png"))
    print(f"output/  {len(csvs)} 个 CSV，另有 meta.json / jd_tokens.csv.gz")
    for n in csvs:
        print(f"          - {n}")
    print(f"figures/ {len(pngs)} 张图（200dpi PNG）")
    for n in pngs:
        print(f"          - {n}")
    xlsx = BASE / "阶段4_文本挖掘与岗位对比.xlsx"
    print(f"Excel    {xlsx.name}（{'已生成' if xlsx.exists() else '未生成'}，11 页）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
