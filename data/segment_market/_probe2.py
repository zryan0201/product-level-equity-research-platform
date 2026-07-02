import re,html,sys
def clean(f):
    raw=open(f,encoding='utf-8',errors='ignore').read()
    txt=re.sub(r'<[^>]+>',' ',raw); txt=html.unescape(txt); txt=re.sub(r'[ \t]+',' ',txt)
    return txt.replace('​','').replace('\xa0',' ')
f=sys.argv[1]
anchor=sys.argv[2]
txt=clean(f)
i=0
n=0
while True:
    j=txt.find(anchor,i)
    if j<0: break
    print('==== match at',j,'====')
    print(txt[j-80:j+900])
    print()
    i=j+len(anchor); n+=1
    if n>6: break
