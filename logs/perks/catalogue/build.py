"""build.py: perks.tsv, trees.tsv, trees.json, slots.tsv, items.tsv and stats.tsv straight from the game's package files; no running game needed (about 10 s).
trees.json has the form of server/data/gear.json, plus names; every item that has a tree or stats is in items.json in that same form."""
from texts import *; import json,os,sys; from collections import Counter,defaultdict
S=Set(); CL=S.tag(0x80a58000); SV=S.tag(0x80a58001); T=Texts(S,u32(CL,0x370)); NOBODY=0x811c9dc5
clean=lambda s: ' '.join(s.replace('\0','').split())
def text(d,o):
    x=clean(T(d,o)); return '' if x.startswith('?') and ':' in x and len(x)<15 else x
rel=lambda d,o: o+struct.unpack_from('<q',d,o)[0] if struct.unpack_from('<q',d,o)[0] else None
def table(root,at,stride,want):
    d=S.tag(u32(root,at)); n,f,_=arr(d,8,want); return d,n,[f+stride*k for k in range(n)]
def out(name,head,rows):
    with open(name,'w',encoding='utf-8',newline='\n') as f: f.write('\t'.join(head)+'\n'); [f.write('\t'.join(str(v).replace('\t',' ') for v in r)+'\n') for r in rows]
    print(name,len(rows),'rows')
pairs=lambda l: ' '.join(f'{a}:{b}' for a,b in l); nums=lambda l: ' '.join(map(str,l))
# ---- stats
d,n,R=table(CL,0x2b0,56,0x808033cd); STAT=[text(d,b+8) for b in R]; out('stats.tsv',['stat','hash','name','description'],[(k,u32(d,b),STAT[k],text(d,b+16)) for k,b in enumerate(R)])
d,n,R=table(SV,0x448,16,0x80801870); CUR=[]
def points(d,o,fmt,k):
    n,r=struct.unpack_from('<Qq',d,o); return [struct.unpack_from(fmt,d,o+8+r+16+k*i) for i in range(n)] if n else []
for b in R: q=rel(d,b+8); CUR.append(dict(level=points(d,q,'<ii',8),quality=points(d,q+16,'<if',8),slots=[[a[1],a[2]] for a in points(d,q+32,'<BBh',4)]) if q else dict(level=[],quality=[],slots=[]))
json.dump(CUR,open('curves.json','w'),separators=(',',':'))
# ---- trees
g,NT,GR=table(SV,0x468,24,0x808017cb); c,_,CR=table(CL,0x2d0,16,0x808033d1)
def stats(d,o): n,p,k=arr(d,o); return [[d[p+16*z+12],i32(d,p+16*z)] for z in range(n)] if k==0x80801787 else []
def scaled(d,o):
    n,p,k=arr(d,o); r=[[d[p+16*z+12],*(round(v,4) for v in struct.unpack_from('<ff',d,p+16*z+4)),d[p+16*z+13]] for z in range(n)] if k==0x80801787 else []
    return r if any(x[1:]!=[1.0,1.0,255] for x in r) else []
def perks(d,o): n,p,k=arr(d,o); return [i16(d,p+2*z) for z in range(n)] if k==0x80804628 else []
def octets(d,o): n,p,k=arr(d,o); return list(d[p:p+n]) if k==0x80800005 else []
def read_tree(t):
    d=S.tag(u32(g,GR[t]+16)); e=S.tag(u32(c,CR[t]+8)); N,p,_=arr(d,0x10); _,q,_=arr(e,8); m,sl,_=arr(d,0x20)
    r=dict(hash=u32(g,GR[t]),track=u16(d,0x30),slots=[u32(d,sl+8*i+4)&0xff for i in range(m)],nodes=[])
    for j in range(N):
        b,cb=p+64*j,q+0x48*j; a,s,_=arr(d,b+0x18); k=rel(d,b+0x28); ca,cs,_=arr(e,cb); steps=[]; i=0
        for y in range(a):
            B=s+0x90*y; z,o,_=arr(d,B); opts=[]
            for v in range(z):
                O=o+0x58*v; gn,gp,gk=arr(d,O); E=[d[gp+16*w:gp+16*w+16] for w in range(gn)] if gk==0x808018e8 else []; X=cs+0x30*i; i+=1
                gives=[[u32(x,0),x[4]] for x in E if u32(x,0) not in(NOBODY,0) and x[4]!=255]; kinds=[[x[11],u32(x,12)] for x in E if x[11]!=255 and u32(x,12)<5]
                opts.append(dict(**(dict(gives=gives) if gives else {}),**(dict(kinds=kinds) if kinds else {}),stats=stats(d,O+0x10),perks=perks(d,O+0x20),**(dict(scale=scaled(d,O+0x10)) if scaled(d,O+0x10) else {}),name=text(e,X),text=text(e,X+8)))
            pre=octets(d,B+0x40); steps.append(dict(options=opts,needs=u32(d,B+0x30),level=d[B+0x34],**(dict(after=pre) if pre else {})))
        assert i==ca,(t,j)
        pre=octets(d,b+8); r['nodes'].append(dict(hash=u32(d,b),group=u32(d,b+0x38),flags=u32(d,b+0x3c),seed=d[k] if k else 255,steps=steps,row=struct.unpack_from('<h',e,cb+0x40)[0],column=struct.unpack_from('<h',e,cb+0x42)[0],**(dict(before=pre) if pre else {})))
    return r
TREES=[read_tree(t) for t in range(NT)]; json.dump(TREES,open('trees.json','w',encoding='utf-8'),separators=(',',':'),ensure_ascii=False)
rows=[]; P=defaultdict(Counter); PX=defaultdict(Counter); PT=defaultdict(set)
for t,r in enumerate(TREES):
    for j,x in enumerate(r['nodes']):
        for y,s in enumerate(x['steps']):
            for z,o in enumerate(s['options']):
                rows.append((t,j,y,z,o['name'],nums(o['perks']),pairs(o['stats']),' '.join(f'{a}*{lo}..{hi}'+('' if by==255 else f'@{by}') for a,lo,hi,by in o.get('scale',[])),x['row'],x['column'],'%08x'%x['hash'],'' if x['group']==NOBODY else '%08x'%x['group'],x['flags'],'' if x['seed']==255 else x['seed'],'' if s['needs']==NOBODY else '%08x'%s['needs'],s['level'],nums(x.get('before',[])),nums(s.get('after',[])),' '.join('%08x:%d'%tuple(v) for v in o.get('gives',[])),pairs(o.get('kinds',[])),o['text']))
                for k in o['perks']: P[k][(o['name'],o['text'])]+=1; PX[k][len(o['perks'])]+=1; PT[k].add(t)
out('trees.tsv',['tree','node','step','option','name','perks','stats','stat_factors','row','column','node_hash','group','flags','seed_byte','needs_group','level','nodes_before','step_after','abilities','ability_kinds','text'],rows)
out('slots.tsv',['tree','hash','track','nodes','seed_bytes_highest'],[(t,'%08x'%r['hash'],r['track'],len(r['nodes']),nums(r['slots'])) for t,r in enumerate(TREES)])
# ---- items
BUCKET={2:'primary',3:'special',4:'heavy',6:'subclass',7:'helmet',8:'arms',9:'chest',10:'legs',11:'class item',12:'artifact',13:'vehicle',14:'ghost',25:'emblem'}
TIER={0:'currency',1:'common',2:'uncommon',3:'rare',4:'legendary',5:'exotic'}; CLASS={0xd60e6ba5:'titan',0xd74ebfb3:'hunter',0x82e15a90:'warlock'}
M={}; MF=R_=Path(__file__).resolve().parents[4]/'more learning data/ps4/d1-server/crates/d1-responder/src/rewards/tables/items.tsv'
if not MF.exists(): M={int(l):[l]+['']*12 for l in open(Path(__file__).resolve().parents[3]/'server/data/endgame.txt')}   # on another PC: only the numbers of what counts as endgame gear, taken from our own catalogue; the catalogue comes out the same
for l in open(MF,encoding='utf-8') if MF.exists() else ():
    if l[0]!='#': x=l.rstrip('\n').split('\t'); M[int(x[0])]=x
ERA=[(0,'1a'),(2348,'1b'),(2920,'1c'),(3480,'2a'),(5383,'2b'),(5700,'3a'),(6806,'3b')]   # inferred: items lie in the order they were added; borders set by hand from known names
it,NI,IR=table(SV,0x288,24,0x808016bd); ct,_,CI=table(CL,0x1d0,16,0x808033e8); rows=[]; ALL=[]; BOOK={}; OWN=defaultdict(list); byname={}
for k in range(NI):
    h=u32(it,IR[k]); d=S.tag(u32(it,IR[k]+16)); assert u32(d,0x78)==h; ctag=u32(ct,CI[k]+8); e=S.tag(ctag) if S.ok(ctag) else None
    st=[]; own=[]; tree=None; r=rel(d,0x50)
    if r: 
        n,p,q=arr(d,r); st=[[u32(d,p+8*z),i32(d,p+8*z+4)] for z in range(n)] if q==0x8080190c else []; own=perks(d,r+16)
    r=rel(d,0x58)
    if r and u32(d,r-4)==0x808017bd: tree=u16(d,r); tree=tree if tree<NT else None
    r=rel(d,0x30); group=u32(d,r+0x1c) if r else NOBODY; quality=u16(d,r+8) if r else 0
    q=rel(d,0x18); place=d[q+0x18] if q and u32(d,q-4)==0x80801706 else 255
    b,ti=d[0x88],d[0x8a]; name=text(e,0x78) if e else ''; kind=text(e,0x80) if e else ''; cl=CLASS.get(u32(e,0x98),'') if e else ''
    dam=[]
    if tree is not None and b in(2,3,4):
        for x in TREES[tree]['nodes']:
            v=[w['options'][0]['name'].split()[0].lower() for w in x['steps'] if w['options'] and w['options'][0]['name'].endswith(' Damage') and w['options'][0]['name'].split()[0] in('Kinetic','Solar','Arc','Void')]
            if v: dam=v; break
    m=M.get(h); infusable=group!=NOBODY; slot=BUCKET.get(b,''); gear=slot and b in(2,3,4,7,8,9,10,11,12,14)
    if b in(2,3,4,7,8,9,10,11): 
        for v in own: OWN[v].append(name)
    era=[a for i,a in ERA if i<=k][-1]
    end=int(bool(name and m and gear and ti in(4,5) and infusable and tree is not None and 'ngram' not in kind+name))
    row=(k,h,name,kind,slot or f'#{b}',cl,TIER.get(ti,ti),'/'.join(dam),'' if tree is None else tree,int(infusable),end,era,quality,int(bool(m)),(m[11] if m and gear else ''),(m[12] if m and gear and len(m)>12 and m[12]!='-' else ''),nums(own),pairs(st)); ALL.append(row)
    if gear: rows.append(row)
    if tree is not None or st: BOOK[str(k)]=dict(hash=h,name=name,stats=st,perks=own,tree=tree,place=place)
head=['content','hash','name','type','slot','class','rarity','damage','tree','infusable','endgame','era','quality','in_public_list','public_max','public_int_disc_str','own_perks','base_stats']
out('items.tsv',head,rows); out('all-items.tsv',head,ALL); json.dump(BOOK,open('items.json','w',encoding='utf-8'),separators=(',',':'),ensure_ascii=False)
# ---- perks
d,NP,PR=table(SV,0x558,8,0x808017b1); used=defaultdict(list)
for r in rows:
    if r[8]!='' and r[10]:
        for x in TREES[r[8]]['nodes']:
            for s in x['steps']:
                for o in s['options']:
                    for v in o['perks']: 
                        if r[2] not in used[v]: used[v].append(r[2])
lines=[]
for k in range(NP):
    b=PR[k]; v=[x for x in P[k].most_common() if x[0][0] or x[0][1]]; names=Counter(); 
    for (a,_),w in v: names[a]+=w
    best=names.most_common(1)[0][0] if names else ''; tx=next((t for (a,t),_ in v if a==best),''); alone=PX[k][1]; w=sum(PX[k].values())
    how='tree option' if best else 'option without text' if w else 'item itself' if OWN[k] else 'not used'
    lines.append((k,'%08x'%u32(d,b),best,tx,how,w,w-alone,' | '.join(a for a,_ in names.most_common()[1:6]),len(PT[k]),' | '.join(used[k][:6]),' | '.join(dict.fromkeys(OWN[k][:200]).keys())[:300],d[b+4:b+8].hex()))
out('perks.tsv',['perk','hash','name','description','from','options','options_with_other_perks','other_names','trees','endgame_items','items_that_have_it_themselves','raw'],lines)
print(Counter(x[4] for x in lines)); print('endgame',Counter((r[4],r[6]) for r in rows if r[10]))
sys.stdout.flush(); os._exit(0)
