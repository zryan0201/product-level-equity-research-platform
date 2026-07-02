import re,html,sys
def clean(f):
    raw=open(f,encoding='utf-8',errors='ignore').read()
    txt=re.sub(r'<[^>]+>',' ',raw); txt=html.unescape(txt); txt=re.sub(r'[ \t]+',' ',txt)
    return txt.replace('​','').replace('\xa0',' ')
f=sys.argv[1]
txt=clean(f)
# Find revenue note: look for "Disaggregation of Revenue" or the table where Systems and CS&I both have $ figures
for pat in ['Disaggregation of Revenue','Revenue Recognition','disaggregated','Total revenue']:
    for m in re.finditer(re.escape(pat),txt):
        seg=txt[m.start():m.start()+700]
        if 'Systems' in seg and ('CS&I' in seg or 'Aftermarket' in seg or 'aftermarket' in seg):
            print('=== %s @ %d ==='%(pat,m.start()))
            print(seg)
            print()
