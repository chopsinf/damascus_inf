"""Read the game's package files (little-endian, version 24). Blocks are unpacked by the game's own decoder: tiger_release_final.exe is laid out in memory
(never started) and its OodleLZDecoder functions are called. Files are only opened for reading. Package layout: scripts/d1_pkg.py of the reference project (GPL-2.0-or-later)."""
import struct,ctypes as C,json,mmap,re,functools,hashlib
from pathlib import Path
R=Path(__file__).resolve().parents[3]; P=R/'game/mount/packages'; BLOCK=0x40000
SIZE,INIT,SOME=0xf03390,0xf03610,0xf036e0
class Decoder:
    def __init__(s):
        d=(R/'game/mount/tiger_release_final.exe').read_bytes(); pe=struct.unpack_from('<I',d,0x3c)[0]; n,=struct.unpack_from('<H',d,pe+6); so,=struct.unpack_from('<H',d,pe+20); o=pe+24; base,=struct.unpack_from('<Q',d,o+24); size,hd=struct.unpack_from('<II',d,o+56)
        k=C.WinDLL('kernel32'); k.VirtualAlloc.restype=C.c_void_p; k.VirtualAlloc.argtypes=[C.c_void_p,C.c_size_t,C.c_uint32,C.c_uint32]
        b=k.VirtualAlloc(base,size,0x3000,0x40); assert b==base,'preferred address is taken'
        C.memmove(b,d[:hd],hd)
        for i in range(n):
            vs,va,rs,rp=struct.unpack_from('<4I',d,o+so+40*i+8)
            if rs: C.memmove(b+va,d[rp:rp+rs],rs)
        crt=C.CDLL('msvcrt'); trap=k.VirtualAlloc(None,4096,0x3000,0x40); C.memmove(trap,b'\xcc'*64+b'\x31\xc0\xc3',67)   # any other import stops the process instead of doing something
        for a,name in json.load(open(R/'logs/iat.json')).items():
            f=name.split('!')[1]; t=C.cast(getattr(crt,f),C.c_void_p).value if f in('memmove','memset','memcpy') else trap
            C.memmove(b+int(a,16),struct.pack('<Q',t),8)
        for a in (0x1705ce8,): C.memmove(b+a,struct.pack('<Q',trap+64),8)   # the decoder's own log
        C.memset(b+0x29f14f8,0,8); q=C.c_int64; s.k=[crt,k]
        s.size=C.CFUNCTYPE(q,C.c_int)(b+SIZE); s.init=C.CFUNCTYPE(C.c_void_p,C.c_int,q,C.c_void_p)(b+INIT); s.some=C.CFUNCTYPE(C.c_int,C.c_void_p,C.c_void_p,q,q,q,C.c_void_p,q,C.c_int,C.c_int,C.c_void_p)(b+SOME)
        s.n=max(0x10000,s.size(1)); s.scratch=C.create_string_buffer(s.n+64); s.out=C.create_string_buffer(BLOCK+0x1000); s.res=(C.c_int*16)()
    def unpack(s,raw):
        m=C.addressof(s.scratch)+15&~15; o=C.addressof(s.out)+15&~15; i=C.create_string_buffer(raw,len(raw)+64); ia=C.addressof(i); dec=s.init(-1,BLOCK,m); d=c=0
        while d<BLOCK and c<len(raw):
            if not s.some(dec,o,d,BLOCK,BLOCK-d,ia+c,len(raw)-c,0,0,s.res) or not s.res[0]: break
            d+=s.res[0]; c+=s.res[1]
        if c!=len(raw): raise ValueError(f'unpacked {d}, used {c} of {len(raw)}')
        return C.string_at(o,d)
class Package:
    def __init__(s,path):
        s.path=path; f=open(path,'rb'); s.d=d=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ); s.id,=struct.unpack_from('<H',d,4); s.patch,s.lang=struct.unpack_from('<HH',d,0x20)
        n,o=struct.unpack_from('<II',d,0xb4); s.entries=[]
        for i in range(n): r,w,x=struct.unpack_from('<IIQ',d,o+16*i); s.entries.append((r,w,x&0x3fff,(x>>14&0x3fff)<<4,x>>28&0x3fffffff))
        n,o=struct.unpack_from('<II',d,0xd0); s.blocks=[struct.unpack_from('<IIHH',d,o+32*i)+(d[o+32*i+12:o+32*i+32],) for i in range(n)]
        n,o=struct.unpack_from('<II',d,0xec); s.named=[struct.unpack_from('<II',d,o+68*i)+(d[o+68*i+8:o+68*i+68].split(b'\0')[0].decode('latin1'),) for i in range(n)]
class Set:
    def __init__(s,only=None):
        s.best={}; s.files={}; s.dec=Decoder()
        for p in P.glob('*.pkg'):
            m=re.match(r'(.*)_(\d+)\.pkg$',p.name)
            if not m or '_unp' in p.name: continue
            with open(p,'rb') as f: h=f.read(0x24)
            i,=struct.unpack_from('<H',h,4); patch,lang=struct.unpack_from('<HH',h,0x20)
            if lang>1: continue
            v=s.best.get(i)
            if not v or (-lang,patch)>v[0]: s.best[i]=((-lang,patch),p)
    @functools.lru_cache(None)
    def package(s,i): return Package(s.best[i][1]) if i in s.best else None
    def file(s,p,patch):
        q=p.path.with_name(p.path.name.rsplit('_',1)[0]+f'_{patch}.pkg')
        if q not in s.files:
            with open(q,'rb') as f: s.files[q]=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
        return s.files[q]
    @functools.lru_cache(512)
    def block(s,i,n):
        p=s.package(i); o,z,patch,fl,sha=p.blocks[n]; raw=s.file(p,patch)[o:o+z]
        if hashlib.sha1(raw).digest()!=sha: raise ValueError(f'block {i:x}/{n}: SHA-1 differs')
        x=s.dec.unpack(raw) if fl&1 else raw
        return x+bytes(BLOCK-len(x))
    def split(s,t): return (t>>13&0x3ff)+((t>>23&3)-1)*0x400,t&0x1fff
    def ok(s,t):
        if not t&0x80000000 or not t>>23&3 or t>>25&0x3f: return False
        i,e=s.split(t); p=s.package(i); return bool(p) and e<len(p.entries)
    def cls(s,t): i,e=s.split(t); return s.package(i).entries[e][0]
    def tag(s,t):
        i,e=s.split(t); r,w,b,o,z=s.package(i).entries[e]; out=bytearray()
        while len(out)<z: out+=s.block(i,b)[o:o+z-len(out)]; b+=1; o=0
        return bytes(out)
def arr(d,o,want=None):
    """list field {u64 count, i64 distance} -> count, first element, class of the elements"""
    n,r=struct.unpack_from('<Qq',d,o)
    if not n: return 0,0,0
    h=o+8+r
    if n>1<<20 or not 4<=h<=len(d)-16: raise ValueError(f'no list at {o:x}')
    mark,m,c=struct.unpack_from('<IQI',d,h-4)
    if mark!=0x80800184 or m!=n: raise ValueError(f'no list at {o:x}: {mark:x} {m}')
    if want and c!=want: raise ValueError(f'list at {o:x} has class {c:x}')
    return n,h+16,c
