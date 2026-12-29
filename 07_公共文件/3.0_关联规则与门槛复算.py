"""从项目根目录运行。读取阶段 2、4 结果，按岗位执行 Apriori，最大项集长度为 2。"""
from pathlib import Path
import os,gzip,csv,json,statistics,itertools,collections
root=Path(__file__).resolve().parent
d=Path(os.getenv('JOB_REPRO_OUT','D:/JobRepro_20261216/results'))
lex_hits=sorted(root.parent.glob('*阶段4_*/stage4_*/lexicon/tech_terms.json')) or sorted(root.glob('*阶段4_*/stage4_*/lexicon/tech_terms.json'))
lex=json.loads(lex_hits[0].read_text(encoding='utf8'))
vocab={x['canonical'].lower() for x in lex['terms']}
def read(f):
    with gzip.open(d/f,'rt',encoding='utf-8-sig',newline='') as stream:
        yield from csv.DictReader(stream)
csv.field_size_limit(3000000)
docs={r['record_id']:(r['job_family4'],set(r['tokens'].lower().split())&vocab) for r in read('stage4/output/jd_tokens.csv.gz') if r['job_family4'] in ['Agent','前端','后端','测试']}
jobs=[r for r in read('stage2/output/clean_jobs.csv.gz') if r['keep']=='1' and r['job_family4'] in ['Agent','前端','后端','测试']]
out=[]
for fam in ['Agent','前端','后端','测试']:
    tx=[x for f,x in docs.values() if f==fam]
    n=len(tx)
    singles=collections.Counter(itertools.chain.from_iterable(tx))
    frequent={a for a,c in singles.items() if c/n>=.05}
    pairs=collections.Counter(pair for t in tx for pair in itertools.combinations(sorted(t&frequent),2))
    rules=[]
    for (a,b),c in pairs.items():
        if c/n<.05:continue
        for x,y in [(a,b),(b,a)]:
            conf=c/singles[x]
            lift=conf*n/singles[y]
            if conf>=.5 and lift>1:
                rules.append([fam,x,y,n,singles[x],singles[y],c,c/n,conf,lift])
    rules.sort(key=lambda r:(-r[-1],-r[-3],r[1],r[2]))
    out.extend(rules)
    print(fam,len(rules))
    sub=[r for r in jobs if r['job_family4']==fam]
    for kind in ['实习','校园招聘','未标注']:
        count=sum(r['recruit_type']==kind for r in sub)
        print(kind,count,len(sub),f'{count/len(sub):.1%}')
    paid=[r for r in sub if r['record_id'] in docs and r['salary_flag']=='已解析' and r['salary_mid_month']]
    print('paid',len(paid),statistics.median(float(r['salary_mid_month']) for r in paid))
    if fam=='后端':
        for flag in (True,False):
            vals=[float(r['salary_mid_month']) for r in paid if (('docker' in docs[r['record_id']][1])==flag)]
            print('提及Docker',flag,len(vals),statistics.median(vals))
with (root/'3.0_四类岗位关联规则.csv').open('w',encoding='utf-8-sig',newline='') as stream:
    w=csv.writer(stream)
    w.writerow('岗位 前项 后项 文本数 前项篇数 后项篇数 共现篇数 支持度 置信度 提升度'.split())
    w.writerows(out)

