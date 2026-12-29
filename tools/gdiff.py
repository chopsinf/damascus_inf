"""Apply W3C GDIFF (version 4) patches. Every COPY is bounds-checked against the base file."""
import struct, sys

class GdiffError(Exception): pass

def apply(base: bytes, d: bytes) -> bytes:
    if d[:5] != b"\xd1\xff\xd1\xff\x04":
        raise GdiffError("not a GDIFF v4 file")
    out, p, n = bytearray(), 5, len(base)
    fm = {249: ">HB", 250: ">HH", 251: ">Hi", 252: ">iB", 253: ">iH", 254: ">ii", 255: ">qi"}
    while True:
        if p >= len(d): raise GdiffError("no EOF opcode")
        op = d[p]; p += 1
        if op == 0: break
        if op <= 248:
            if op == 247: ln = struct.unpack_from(">H", d, p)[0]; p += 2
            elif op == 248: ln = struct.unpack_from(">i", d, p)[0]; p += 4
            else: ln = op
            if ln < 0 or p + ln > len(d): raise GdiffError("DATA overruns patch")
            out += d[p:p+ln]; p += ln
        else:
            f = fm[op]; off, ln = struct.unpack_from(f, d, p); p += struct.calcsize(f)
            if off < 0 or ln < 0 or off + ln > n: raise GdiffError(f"COPY {off:#x}+{ln:#x} outside base {n:#x}")
            out += base[off:off+ln]
    if p != len(d): raise GdiffError(f"{len(d)-p} trailing bytes")
    return bytes(out)

if __name__ == "__main__":
    b, g, o = sys.argv[1:4]
    r = apply(open(b, "rb").read(), open(g, "rb").read())
    with open(o, "xb") as f: f.write(r)
    print(len(r), o)
