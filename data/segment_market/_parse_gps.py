import pandas as pd, re, sys
from io import StringIO

target=sys.argv[1]
labels=[l.strip().lower() for l in sys.argv[2].split("|") if l.strip()]  # row labels to match
html=open(target,encoding='utf-8',errors='replace').read()
html=re.sub(r'<\?xml[^>]*\?>','',html)
try:
    tables=pd.read_html(StringIO(html),flavor='lxml')
except Exception:
    tables=pd.read_html(StringIO(html),flavor='bs4')

def numbers(cells):
    out=[]
    for c in cells:
        s=str(c)
        if s in ('nan','None'): continue
        m=re.fullmatch(r'\(?\$?\s*-?[\d,]+(?:\.\d+)?\)?', s.strip())
        if m:
            v=s.strip().replace('$','').replace(',','')
            neg=v.startswith('(')
            v=v.strip('()')
            try:
                f=float(v)
                out.append(-f if neg else f)
            except: pass
    return out

for i,t in enumerate(tables):
    t2=t.dropna(axis=1,how='all')
    # build row label from first non-nan cell
    rowmatch=False
    rows=[]
    for _,r in t2.iterrows():
        vals=list(r.values)
        first=str(vals[0]).strip().lower() if vals else ''
        lbl=first
        if any(lab in lbl for lab in labels) and len(lbl)<60:
            nums=numbers(vals[1:])
            rows.append((str(vals[0]).strip(), nums))
            rowmatch=True
    if rowmatch and len(rows)>=2:
        print("=== TABLE %d shape %r ==="%(i,t.shape))
        for lbl,nums in rows:
            print("  %-45s %s"%(lbl[:45], nums))
        print()
