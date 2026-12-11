import json,re,sys,os,html,urllib.request,urllib.parse,concurrent.futures as cf
D=json.load(open('/home/user/vb/photos/domains.json'))
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
PATHS=['/sports/volleyball/roster/season/{y}','/sports/womens-volleyball/roster/season/{y}','/sports/womens-volleyball/roster/{y}','/sports/volleyball/roster/{y}','/sports/wvball/roster/{y}','/sports/w-volley/roster/{y}','/sports/wvb/roster/{y}','/sports/womens-volleyball/roster/{y}-{y2}','/sports/volleyball/roster/{y}-{y2}']
def fetch(u):
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25)
        return r.status,r.geturl(),r.read().decode('utf8','ignore')
    except Exception as e: return getattr(e,'code',0),u,''
def nuxt(h):
    m=re.search(r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>',h,re.S)
    if not m: return []
    try: a=json.loads(m.group(1))
    except Exception: return []
    def R(i,d=0):
        if d>7: return None
        v=a[i]
        if isinstance(v,dict): return {k:R(x,d+1) if isinstance(x,int) else x for k,x in v.items()}
        if isinstance(v,list):
            if v and isinstance(v[0],str) and v[0] in('Reactive','ShallowReactive','Ref','ShallowRef'): return R(v[1],d+1) if len(v)>1 else None
            return [R(x,d+1) if isinstance(x,int) else x for x in v]
        return v
    out=[];seen=set()
    for i,v in enumerate(a):
        if isinstance(v,dict) and 'jersey_number' in v and 'player' in v and 'roster_id' in v:
            o=R(i);p=o.get('player') or {}
            if not isinstance(p,dict): continue
            name=p.get('full_name') or f"{p.get('first_name','')} {p.get('last_name','')}".strip()
            ph=o.get('photo') if isinstance(o.get('photo'),dict) else p.get('master_photo') if isinstance(p.get('master_photo'),dict) else None
            if not ph or not name or name in seen: continue
            title=str(ph.get('title') or '').lower()
            if 'silhouette' in title: continue
            url=ph.get('url');ss=ph.get('srcset')
            if isinstance(ss,str):
                c=[x.strip().split(' ')[0] for x in ss.split(',') if x.strip()]
                if c: url=c[0]
            if url: seen.add(name);out.append((name,str(o.get('jersey_number') or '') or None,url))
    return out
def parse(h,base):
    out=nuxt(h)
    if out: return out
    # nextgen sidearm cards
    for m in re.finditer(r'aria-label="([^"]+?) jersey number ([0-9]+)[^"]*full bio"[^>]*>(.{0,2500}?)</picture>',h,re.S):
        name,no,blk=html.unescape(m.group(1)),m.group(2),m.group(3)
        im=re.search(r'src="(https://images\.sidearmdev\.com/[^"]+)"',blk)
        if im: out.append((name,no,html.unescape(im.group(1))))
    if out: return out
    # nextgen cards without jersey number in label
    for m in re.finditer(r'aria-label="([^"]+?) full bio"[^>]*>(.{0,2500}?)</picture>',h,re.S):
        im=re.search(r'src="(https://images\.sidearmdev\.com/[^"]+)"',m.group(2))
        if im: out.append((html.unescape(m.group(1)),None,html.unescape(im.group(1))))
    if out: return out
    # legacy sidearm
    idx=[m.start() for m in re.finditer(r'<li class="sidearm-roster-player[ "]',h)]
    for k,st in enumerate(idx):
        b=h[st:idx[k+1] if k+1<len(idx) else st+20000]
        nm=re.search(r'aria-label="([^"]+?) - View (?:Profile|Full Bio)"',b,re.I) or re.search(r'sidearm-roster-player-name.*?<a[^>]*>\s*([^<]+?)\s*</a>',b,re.S)
        no=re.search(r'sidearm-roster-player-jersey-number[^>]*>\s*([0-9]+)',b)
        im=re.search(r'(?:data-src|src)="([^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"',b,re.I)
        if nm and im: out.append((html.unescape(nm.group(1)).strip(),no.group(1) if no else None,urllib.parse.urljoin(base,html.unescape(im.group(1)))))
    return out
PREV={}
try: PREV=json.load(open('/home/user/vb/photos/rosters.json'))
except Exception: pass
def team(args):
    tid,y=args;dom=D.get(tid)
    pv=PREV.get(f'{y}|{tid}')
    if pv and pv['p']: return tid,y,pv['url'],pv['p']
    if not dom: return tid,y,None,[]
    for p in PATHS:
        u=dom+p.format(y=y,y2=str(y+1)[2:])
        st,fu,h=fetch(u)
        if st==200 and h:
            ps=parse(h,fu)
            if ps: return tid,y,u,ps
    return tid,y,None,[]
if __name__=='__main__':
    teams=sys.argv[1].split(',') if len(sys.argv)>1 and sys.argv[1]!='all' else sorted(D)
    jobs=[(t,y) for t in teams for y in (2025,2026)]
    res={}
    with cf.ThreadPoolExecutor(12) as ex:
        for tid,y,u,ps in ex.map(team,jobs):
            res[f'{y}|{tid}']={'url':u,'p':ps}
    json.dump(res,open('/home/user/vb/photos/rosters.json' if len(sys.argv)>1 and sys.argv[1]=='all' else '/tmp/rtest.json','w'))
    ok=sum(1 for v in res.values() if v['p']);print('found',ok,'of',len(res),'players',sum(len(v['p']) for v in res.values()))
    for k,v in list(res.items())[:40]:
        if not v['p']: print('miss',k)
