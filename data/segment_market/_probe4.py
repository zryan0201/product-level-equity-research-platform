import re,html,sys
def clean(f):
    raw=open(f,encoding='utf-8',errors='ignore').read()
    txt=re.sub(r'<[^>]+>',' ',raw); txt=html.unescape(txt); txt=re.sub(r'[ \t]+',' ',txt)
    return txt.replace('​','').replace('\xa0',' ')
f=sys.argv[1]
txt=clean(f)
# show every 'Systems' occurrence with a $ number within 80 chars after
for m in re.finditer('Systems', txt):
    tail=txt[m.start():m.start()+120]
    if re.search(r'Systems\s*\$?\s*[\d,]{4,}', tail):
        print(repr(txt[m.start()-40:m.start()+260]))
        print('---')
