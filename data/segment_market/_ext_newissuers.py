import re,html,sys

def tables(path):
    data=open(path,encoding="utf-8",errors="ignore").read()
    tbls=re.findall(r'<table.*?</table>', data, re.S|re.I)
    out=[]
    for t in tbls:
        rows=[]
        for tr in re.findall(r'<tr.*?</tr>', t, re.S|re.I):
            cells=re.findall(r'<t[dh].*?</t[dh]>', tr, re.S|re.I)
            vals=[]
            for c in cells:
                txt=html.unescape(re.sub(r'<[^>]+>','',c))
                txt=txt.replace('\xa0',' ').strip()
                vals.append(txt)
            if any(v for v in vals):
                rows.append([v for v in vals if v!=''])
        if rows:
            out.append(rows)
    return out

if __name__=="__main__":
    path=sys.argv[1]
    kw=[k.lower() for k in sys.argv[2:]]
    ts=tables(path)
    for i,rows in enumerate(ts):
        flat=" ".join(" ".join(r) for r in rows).lower()
        if all(k in flat for k in kw):
            print("###### TABLE %d ######"%i)
            for r in rows:
                print(" | ".join(r))
            print()
