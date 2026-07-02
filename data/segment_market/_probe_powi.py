import re,html,sys
def clean(f):
    raw=open(f,encoding='utf-8',errors='ignore').read()
    txt=re.sub(r'<[^>]+>',' ',raw); txt=html.unescape(txt); txt=re.sub(r'[ \t]+',' ',txt)
    return txt
f=sys.argv[1]
txt=clean(f)
print('len',len(txt))
found=False
for m in re.finditer('isaggregat',txt):
    found=True
    print('DISAGG:',repr(txt[m.start()-40:m.start()+260]))
if not found: print('no disaggregation keyword')
for p in [m.start() for m in re.finditer('Communications',txt)]:
    w=txt[p:p+420]
    if 'Computer' in w and 'Industrial' in w:
        print('EM:',repr(w[:320]))
