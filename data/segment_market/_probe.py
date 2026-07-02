import re,html,sys
def clean(f):
    raw=open(f,encoding='utf-8',errors='ignore').read()
    txt=re.sub(r'<[^>]+>',' ',raw); txt=html.unescape(txt); txt=re.sub(r'[ \t]+',' ',txt)
    return txt.replace('​','').replace('\xa0',' ')
f=sys.argv[1]
kws=sys.argv[2].split('|')
txt=clean(f)
print('len',len(txt))
for m in re.finditer('isaggregat',txt):
    print('DISAGG:',repr(txt[m.start()-30:m.start()+300]))
for kw in kws:
    for m in re.finditer(re.escape(kw),txt):
        w=txt[m.start():m.start()+500]
        # only print if contains digits nearby (likely a table)
        if re.search(r'\d', w[len(kw):len(kw)+60]):
            print('::',kw,'::',repr(w[:400]))
            break
