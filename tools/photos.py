import gzip
import json,re,io,os,base64,unicodedata,urllib.request,urllib.parse,concurrent.futures as cf
from PIL import Image
R=json.load(open('/home/user/vb/photos/rosters.json'))
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
def norm(s): return re.sub(r'[^a-z]','',unicodedata.normalize('NFKD',str(s)).encode('ascii','ignore').decode().lower())
def big(u):
    if 'images.sidearmdev.com' in u:
        u=re.sub(r'width=\d+','width=240',u);u=re.sub(r'height=\d+','height=240',u)
        if 'gravity=' not in u: u+='&gravity=north'
        return u
    if re.search(r'[?&]width=\d+',u): return re.sub(r'width=\d+','width=300',u)
    return u
os.makedirs('/home/user/vb/photos/cache',exist_ok=True)
def dl(u):
    fn='/home/user/vb/photos/cache/'+re.sub(r'[^A-Za-z0-9]','_',u)[-180:]
    if os.path.exists(fn): return open(fn,'rb').read()
    try:
        d=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25).read()
        open(fn,'wb').write(d);return d
    except Exception: return None
def proc(d):
    try:
        im=Image.open(io.BytesIO(d)).convert('RGB')
    except Exception: return None
    w,h=im.size
    if w<40 or h<40: return None
    s=min(w,h);x=(w-s)//2;y=0 if h>w else 0
    if h>w: y=int(min(h-s,h*0.04))
    im=im.crop((x,y,x+s,y+s)).resize((128,128),Image.LANCZOS)
    b=io.BytesIO();im.save(b,'WEBP',quality=72);return 'data:image/webp;base64,'+base64.b64encode(b.getvalue()).decode()
stats={}
for y in ('2025','2026'):
    idx=json.load(gzip.open(f'/home/user/vb/out/{y}/index.json.gz','rt'))
    jobs=[]
    for i,p in enumerate(idx['players']):
        t,n,no=p[0],p[1],p[2]
        r=R.get(f'{y}|{t}')
        if not r or not r['p']: continue
        byname={norm(a):(a,b,c) for a,b,c in r['p']}
        hit=byname.get(norm(n))
        if not hit:
            last=norm(str(n).split(' ')[-1])
            c=[v for k,v in byname.items() if k.endswith(last) and (no is None or str(v[1])==str(no))]
            if len(c)==1: hit=c[0]
        if not hit and no is not None:
            c=[v for v in r['p'] if str(v[1])==str(no)]
            first=norm(str(n).split(' ')[0])
            c=[v for v in c if norm(v[0]).startswith(first[:3])]
            if len(c)==1: hit=c[0]
        if hit: jobs.append((i,big(hit[2])))
    def work(j):
        i,u=j;d=dl(u);return i,(proc(d) if d else None)
    out={}
    with cf.ThreadPoolExecutor(16) as ex:
        for i,v in ex.map(work,jobs):
            if v: out[i]=v
    os.makedirs(f'/home/user/vb/out/{y}/ph',exist_ok=True)
    sh={}
    for i,v in out.items(): sh.setdefault(i%40,{})[i]=v
    for k in range(40): json.dump(sh.get(k,{}),open(f'/home/user/vb/out/{y}/ph/{k}.json','w'),separators=(',',':'))
    stats[y]=(len(idx['players']),len(jobs),len(out))
    print(y,stats[y],sum(os.path.getsize(f'/home/user/vb/out/{y}/ph/{k}.json') for k in range(40)))
