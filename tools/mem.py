"""Read-only look into the running game's memory. mem.py find HEX [HEX..] : where these bytes are; mem.py read ADDR LEN"""
import ctypes as C, sys, subprocess, re
k=C.WinDLL('kernel32',use_last_error=True); k.OpenProcess.restype=C.c_void_p; k.VirtualQueryEx.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_size_t]; k.ReadProcessMemory.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_size_t,C.c_void_p]
class M(C.Structure): _fields_=[('b',C.c_uint64),('ab',C.c_uint64),('ap',C.c_uint32),('x',C.c_uint32),('n',C.c_uint64),('st',C.c_uint32),('pr',C.c_uint32),('ty',C.c_uint32),('y',C.c_uint32)]
def game():
    o=subprocess.run(['tasklist','/FI','IMAGENAME eq tiger_release_final.exe','/FO','CSV','/NH'],capture_output=True,text=True).stdout; p=re.findall(r'"tiger[^"]*","(\d+)"',o); assert p,'game not running'
    return k.OpenProcess(0x410,False,int(p[0]))
def read(h,a,n):
    b=(C.c_char*n)(); g=C.c_size_t(); k.ReadProcessMemory(h,a,b,n,C.byref(g)); return b.raw[:g.value]
def regions(h):
    a,m=0,M()
    while a<1<<47 and k.VirtualQueryEx(h,a,C.byref(m),C.sizeof(m)):
        if m.st==0x1000 and m.pr&0xff in (2,4,8,0x20,0x40) and not m.pr&0x100: yield m.b,m.n
        a=m.b+m.n
def find(h,pats,most=40):
    r={p:[] for p in pats}
    for a,n in regions(h):
        for o in range(0,n,1<<26):
            b=read(h,a+o,min((1<<26)+64,n-o))
            for p in pats:
                i=-1
                while len(r[p])<most and (i:=b.find(p,i+1))>=0 and i<1<<26: r[p].append(a+o+i)
    return r
if __name__=='__main__':
    h=game()
    if sys.argv[1]=='read':
        a=int(sys.argv[2],16); b=read(h,a,int(sys.argv[3],0))
        for i in range(0,len(b),16): print(f'{a+i:x} {b[i:i+16].hex(" ",2)}  '+''.join(chr(x) if 32<=x<127 else '.' for x in b[i:i+16]))
    else:
        for p,v in find(h,[bytes.fromhex(x) for x in sys.argv[2:]]).items(): print(p.hex(),len(v),[hex(x) for x in v])
