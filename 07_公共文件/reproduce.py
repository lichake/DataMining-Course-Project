"""Run with reproduce.cmd, optionally passing the starting stage number."""
import os, sys, subprocess, shutil, gzip, json
from pathlib import Path

_HERE = Path(__file__).resolve().parent
# 交付包里 reproduce.py 位于 07_公共文件/ 下，原版布局里直接位于项目根；向上找到含阶段 2 目录的那一级
root = next((p for p in (_HERE, *_HERE.parents) if any(p.glob("*阶段2_*/stage2_*"))), _HERE)
dest = Path(os.environ.get("JOB_REPRO_OUT", "D:/JobRepro_20261216/results")).resolve()
dest.mkdir(parents=True, exist_ok=True)
os.environ.update(PYTHONUTF8="1", PYTHONUNBUFFERED="1", MPLBACKEND="Agg",
                  MPLCONFIGDIR=str(dest / ".mpl"))
def _pick(*patterns: str) -> Path:
    """按顺序尝试多个通配，返回第一个命中：兼容「阶段N_…」原版布局与「0N_阶段N_…」交付包布局。"""
    for pat in patterns:
        hits = sorted(root.glob(pat))
        if hits:
            return hits[0]
    raise FileNotFoundError("找不到目录，已尝试：" + " | ".join(patterns))


src = {i: _pick(f"0{i}_阶段{i}_*/stage{i}_*", f"阶段{i}_*/stage{i}_*") for i in range(2, 6)}
src[6] = _pick("06_阶段6_时间切片分析/阶段6_时间切片分析", "阶段6_时间切片分析")
work = {i: dest / f"stage{i}" for i in src}
raw = _pick("数据与汇报材料/JobResearchHub-main/data/main", "JobResearchHub-main/data/main")

def run(i, *args):
    print(i, *args, flush=True)
    with (dest / (Path(args[0]).stem+str(i)+".log")).open("w", encoding="utf8") as log:
        subprocess.run([sys.executable,*args],cwd=work[i],stdout=log,stderr=subprocess.STDOUT,check=True)

def read(p):
    with (gzip.open if p.suffix==".gz" else open)(p,"rb") as f:
        for line in f:
            yield line.rstrip(b"\r\n")

def verify(i):
    import itertools
    rows=[]
    patterns = ["output/*.csv*"]
    if i == 6:
        patterns.extend(["tech_routes/output/*.csv*", "data/*.csv.gz"])
    for p in sorted(p for pattern in patterns for p in src[i].glob(pattern)):
        rel = p.relative_to(src[i])
        q=work[i]/rel
        diff=sum(a!=b for a,b in itertools.zip_longest(read(p),read(q)))
        note = ""
        if i == 6 and diff and p.name.startswith(("14_", "15_")):
            if sorted(read(p)) == sorted(read(q)):
                note = "（内容一致，仅行序不同）"
        rows.append(f"{rel if i == 6 else p.name}\t{diff}{note}")
    (dest/f"compare{i}.txt").write_text("文件\t差异行数（解压并统一换行）\n"+"\n".join(rows),encoding="utf8")
    print(i,rows,flush=True)

if __name__=="__main__":
    start=int(sys.argv[1]) if len(sys.argv)>1 else 1
    if start==1:
        import openpyxl
        wb=openpyxl.load_workbook(_pick("*阶段1*/阶段1*.xlsx", "阶段1*.xlsx"),read_only=True,data_only=True)
        files=sorted(raw.glob("jobs-*.jsonl.gz"))
        count=sum(1 for p in files for line in read(p) if line)
        info=[str(wb.sheetnames),f"{len(files)} shards, {count} jobs"]
        for sheet in wb:
            for row in sheet.iter_rows(values_only=True):
                if any(str(v).replace(",","").find(str(count))>=0 for v in row):
                    info.append(str(row))
        (dest/"stage1.txt").write_text("\n".join(info),encoding="utf8")
        print(info[:2],flush=True)
    full=work[2]/"output/clean_jobs.csv.gz"
    for i in range(max(2,start),7):
        d=work[i]
        shutil.copytree(src[i],d,dirs_exist_ok=True,ignore=shutil.ignore_patterns(
            "output","data","figures","*.xlsx","tables*.json","__pycache__","ppt_pages"))
        if i==2:
            run(i,"clean_jobs.py","--input",raw,"--outdir",d/"output")
        if i==3:
            run(i,"stage3_analyze.py","--input",full.with_name("clean_jobs_去重后.csv.gz"))
            run(i,"stage3_charts.py")
            run(i,"build_materials.py")
        if i==4:
            run(i,"build_lexicon.py")
            run(i,"run_all.py","--input",full,"--no-cache")
            run(i,"build_materials.py")
        if i==5:
            data=d/"data"
            data.mkdir(exist_ok=True)
            for p in (full,work[4]/"output/jd_tokens.csv.gz"):
                shutil.copy2(p,data/p.name)
            run(i,"run_all.py","--data-dir",data)
        if i==6:
            tokens = work[4]/"output/jd_tokens.csv.gz"
            for stage, path in [(2, full), (4, tokens)]:
                if not path.is_file():
                    raise FileNotFoundError(f"缺少 {path}，请先从阶段 {stage} 或更早阶段开始复现")
            run(i,"stage6_analyze.py","--jobs",full,"--tokens",tokens,"--no-cache")
            run(i,"build_xlsx.py")
            run(i,"tech_routes/build_routes.py","--tokens",tokens)
            run(i,"tech_routes/build_routes_xlsx.py")
        verify(i)
