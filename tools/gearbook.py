"""Everything the match needs to know about an item, read from a running game that has it loaded: base stats, own perks, upgrade tree with every node's options.
gearbook.py CONTENT.. or CONTENT:TREE (an item that does not name its tree itself, as subclasses) [-p PID] : adds them to server/data/gear.json (made by reading the running game; stats are pairs of number and value)."""
import sys,struct,json,os,subprocess; sys.path.insert(0,'tools'); sys.path.insert(0,'server'); import mem
u=lambda b,o: struct.unpack_from('<I',b,o)[0]; i32=lambda b,o: struct.unpack_from('<i',b,o)[0]; F='server/data/gear.json'
def newest(): return int(subprocess.run(['powershell','-NoProfile','-Command',"(Get-Process tiger_release_final | Sort-Object StartTime | Select-Object -Last 1).Id"],capture_output=True,text=True).stdout)
def lst(d,at):
    """{count, 0, offset, 0} at `at` -> count, first record, layout"""
    if at+16>len(d): return 0,0,0
    c,r=u(d,at),u(d,at+8)
    if not c or not r or c>200 or at+8+r+16>len(d): return 0,0,0
    q=at+8+r; return c,q+0x10,u(d,q+8)
# kinds: [kind of ability, field 0 to 4] an option puts there (super, melee, jump, grenade, one all share); gives: [name, kind of ability it belongs to]
def stats(d,l,cls): return [[d[l[1]+16*z+12],i32(d,l[1]+16*z)] for z in range(l[0])] if l[2]==cls else []
SET=[]
def files(tag):
    if not SET: sys.path.insert(0,'tools/ui'); import pkg; SET.append(pkg.Set())
    try: b=bytes(0x1c)+SET[0].tag(tag)
    except Exception: return None
    return b if len(b)>0x100 and u(b,0x64)==0x80801728 else None
def main():
    a=sys.argv[1:]; pid=int(a[a.index('-p')+1]) if '-p' in a else newest(); force={int(x.split(':')[0]):int(x.split(':')[1]) for x in a if ':' in x}; want=[int(x) for i,x in enumerate(a) if x.isdigit() and (i==0 or a[i-1]!='-p')]+list(force); h=mem.k.OpenProcess(0x410,False,pid)
    D=[mem.read(h,p+o,min((1<<26)+0x10000,n-o)) for p,n in mem.regions(h) if 0x10e0000000<=p<0x1100000000 for o in range(0,n,1<<26)]
    def table(count,cls):
        k=struct.pack('<4I',count,0,cls,0)
        for d in D:
            i=d.find(k)
            if i>=0: return d[i+16:i+16+count*24]
        raise SystemExit('table %x not found'%cls)
    items,trees=table(8609,0x808016bd),table(1405,0x808017cb)
    def block(tag,mark,lo=0x80,hi=0x10000):
        p=struct.pack('<I',tag)
        for d in D:
            i=-1
            while (i:=d.find(p,i+1))>=4:
                z=u(d,i-4)
                if i%4==0 and lo<z<hi and mark(d,i): return d[i:i+z+16]
    book=json.load(open(F)) if os.path.exists(F) else {}
    for c in want:
        hs=u(items,c*24); x=block(u(items,c*24+16),lambda d,i: struct.pack('<I',hs) in d[i:i+0x180])
        if not x: print(c,'%08x'%hs,'not loaded'); continue
        s=x.find(struct.pack('<I',0x8080190c)); st=[[u(x,s+8+8*j),i32(x,s+12+8*j)] for j in range(u(x,s-8))] if s>0 else []
        own=[]; q=-1
        while (q:=x.find(struct.pack('<I',0x80804628),q+1))>=0: own+=[struct.unpack_from('<h',x,q+8+2*j)[0] for j in range(u(x,q-8))] if 0<u(x,q-8)<9 else []
        e=x.find(struct.pack('<I',0x808017bd)); t=force.get(c,u(x,e+4) if e>0 else None); r=dict(hash=hs,stats=st,perks=own,tree=None,nodes=[]); wants=t
        g=(None if '-f' in a else block(u(trees,t*24+16),lambda d,i: u(d,i+0x64)==0x80801728,0x100)) if t is not None and t<1405 else None
        if not g and t is not None and t<1405: g=files(u(trees,t*24+16))      # not worn, so not in memory: from the package, the same bytes 0x1c further on (-f: always)
        if g:
            r['tree']=t; r['track']=u(g,0x4c)&0xffff
            for j in range(u(g,0x2c)):
                n=0x6c+64*j; k,p,_=lst(g,n+0x18); sd=g[n+0x28+u(g,n+0x28)] if u(g,n+0x28) else 255; steps=[]
                for y in range(k):
                    S=p+0x90*y; k2,p2,_=lst(g,S); opts=[]
                    for z in range(k2): E=p2+0x58*z; m,w,q=lst(g,E+0x10),lst(g,E+0x20),lst(g,E); gives=[[u(g,q[1]+16*v),g[q[1]+16*v+4]] for v in range(q[0])] if q[2]==0x808018e8 else []; gives=[v for v in gives if v[0] not in (0x811c9dc5,0) and v[1]!=255]; kinds=[[g[q[1]+16*v+11],u(g,q[1]+16*v+12)] for v in range(q[0]) if g[q[1]+16*v+8:q[1]+16*v+11]==b'\xff\xff\xff'] if q[2]==0x808018e8 else []; kinds=[v for v in kinds if v[0]!=255 and v[1]<5]; opts.append(dict(**(dict(gives=gives) if gives else {}),**(dict(kinds=kinds) if kinds else {}),stats=stats(g,m,0x80801787),perks=[struct.unpack_from('<h',g,w[1]+2*v)[0] for v in range(w[0])] if w[2]==0x80804628 else []))
                    steps.append(dict(options=opts,needs=u(g,S+0x30),level=g[S+0x34]))
                r['nodes'].append(dict(hash=u(g,n),group=u(g,n+0x38),flags=u(g,n+0x3c),seed=sd,steps=steps))
        book[str(c)]=r; print(c,'%08x'%hs,'tree',r['tree'] if r['nodes'] else f'{wants} not loaded',len(r['nodes']),'nodes, stats',len(st),'perks',own)
    json.dump(book,open(F,'w'),separators=(',',':')); print(os.path.getsize(F),'bytes')
if __name__=='__main__': main()
