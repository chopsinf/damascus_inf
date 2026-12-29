"""Texts of the investment data: a reference is {i16 library, u16, u32 hash}; libraries are a list of the globals (class 0x80803473, tag at +16), each names a string index (0x8080035a) whose table at +0x18 is English."""
from pkg import *; import functools
u32=lambda d,o: struct.unpack_from('<I',d,o)[0]; u16=lambda d,o: struct.unpack_from('<H',d,o)[0]; i16=lambda d,o: struct.unpack_from('<h',d,o)[0]; i32=lambda d,o: struct.unpack_from('<i',d,o)[0]
def library(S,tag):
    d=S.tag(tag); n,f,_=arr(d,8,0x80800070)
    if not n: return {}
    hs=struct.unpack_from(f'<{n}I',d,f); t=S.tag(u32(d,0x18)); k,p,_=arr(t,8,0x8080058c); parts=[]
    for i in range(k):
        b=p+32*i; r,=struct.unpack_from('<q',t,b+8); ln,_,shift=struct.unpack_from('<3H',t,b+20); raw=t[b+8+r:b+8+r+ln]; parts.append(raw_text(raw,shift))
    m,q,_=arr(t,0x48,0x8080033e); assert m==n,(hex(tag),m,n); out={}
    for i in range(n):
        r,c=struct.unpack_from('<qQ',t,q+16*i); a=q+16*i+r; assert not c or (a>=p and (a-p)%32==0 and (a-p)//32+c<=k); out[hs[i]]=''.join(parts[(a-p)//32:(a-p)//32+c]) if c else ''
    return out
def raw_text(raw,shift):
    """every character (not byte) is stored `shift` too low"""
    return ''.join(chr(ord(c)+shift) for c in raw.decode('utf-8','replace'))
class Texts:
    def __init__(s,S,at):
        s.S=S; d=S.tag(at); s.n,f,_=arr(d,8,0x80803473); s.tags=[u32(d,f+24*i+16) for i in range(s.n)]
    @functools.lru_cache(None)
    def lib(s,i): return library(s.S,s.tags[i])
    def __call__(s,d,o):
        i,h=i16(d,o),u32(d,o+4)
        return '' if i<0 else s.lib(i).get(h,f'?{i}:{h:08x}')
