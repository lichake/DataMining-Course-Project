# -*- coding: utf-8 -*-
"""阶段 5 一键跑完：分析 → 图表 → Excel。

用法：
    python run_all.py
    python run_all.py --data-dir D:\\data          # 换数据目录（需含 clean_jobs.csv.gz、jd_tokens.csv.gz）
    python run_all.py --answers-dir D:\\my_answers  # 换 AI 回答目录（四份 txt，文件名 agent/frontend/backend/testing）
    python run_all.py --review-dir D:\\review       # 换人工复核结论目录
    python run_all.py --seed 20261214 --skip-charts
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
PY = sys.executable


def run(label: str, cmd: list[str]) -> None:
    print(f"\n{'=' * 68}\n>> {label}\n{'=' * 68}", flush=True)
    t0 = time.time()
    r = subprocess.run(cmd)
    if r.returncode != 0:
        print(f"[失败] {label} 退出码 {r.returncode}")
        raise SystemExit(r.returncode)
    print(f"[OK] {label} 完成，用时 {time.time() - t0:.1f} 秒", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="阶段 5 一键运行")
    ap.add_argument("--data-dir", default=None, help="含 clean_jobs.csv.gz 与 jd_tokens.csv.gz 的目录")
    ap.add_argument("--answers-dir", default=None, help="AI 回答目录（默认 ai_answers/）")
    ap.add_argument("--review-dir", default=None, help="人工复核目录（默认 review/）")
    ap.add_argument("--seed", type=int, default=20261214)
    ap.add_argument("--skip-charts", action="store_true")
    args = ap.parse_args()

    a = [PY, str(BASE / "stage5_analyze.py"), "--seed", str(args.seed)]
    if args.data_dir:
        d = Path(args.data_dir).expanduser().resolve()
        a += ["--jobs", str(d / "clean_jobs.csv.gz"), "--tokens", str(d / "jd_tokens.csv.gz")]
    if args.answers_dir:
        a += ["--ai-dir", str(Path(args.answers_dir).expanduser().resolve())]
    if args.review_dir:
        a += ["--review-dir", str(Path(args.review_dir).expanduser().resolve())]

    run("① AI 对比与结果验证（输出 13 张 CSV）", a)
    if not args.skip_charts:
        run("② 图表（fig11 / fig12 / fig13）", [PY, str(BASE / "stage5_charts.py")])
    run("③ Excel 交付物（16 页）", [PY, str(BASE / "build_xlsx.py")])
    print("\n全部完成。产物：output/*.csv、figures/fig11~13.png、阶段5_AI对比与结果验证.xlsx")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
