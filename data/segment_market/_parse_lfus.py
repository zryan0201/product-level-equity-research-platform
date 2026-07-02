import pandas as pd, re, sys
from io import StringIO
base="/sessions/inspiring-practical-bell/mnt/Capstone/Technology Full Pipeline/data/raw/sec/filings/"
f=base+"LFUS/10-Q_2026-05-06_000162828026031041.htm"
html=open(f,encoding='utf-8',errors='replace').read()
tables=pd.read_html(StringIO(html),flavor='lxml')
out=[]
out.append("num tables %d"%len(tables))
hits=[]
for i,t in enumerate(tables):
    txt=" ".join(map(str,t.values.flatten()))
    if re.search(r'Electronics',txt) and re.search(r'Transportation',txt) and re.search(r'Industrial',txt):
        hits.append(i)
out.append("hit tables: %r"%hits)
for i in hits:
    t=tables[i]
    out.append("=== TABLE %d shape %r ==="%(i,t.shape))
    out.append(t.to_string())
    out.append("")
open(base+"../_lfus_out.txt","w").write("\n".join(out))
print("done")
