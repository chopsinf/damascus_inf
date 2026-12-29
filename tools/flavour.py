"""flavour.py: server/data/flavour.json, {item: the lines in italics below its name}, straight from the game's packages (read only). Holds the game's texts: for the user's own PCs, never in the friend kit.
flavour.py probe NAME: every text in that item's entry, and where it stands."""
import sys, os, json; from pathlib import Path
R = Path(__file__).resolve().parent.parent; out = R / 'server' / 'data' / 'flavour.json'; os.chdir(R / 'logs' / 'perks' / 'catalogue'); sys.path.insert(0, '.')
from texts import *
S = Set(); CL = S.tag(0x80a58000); T = Texts(S, u32(CL, 0x370)); d = S.tag(u32(CL, 0x1d0)); n, f, _ = arr(d, 8, 0x808033e8)
def text(e, o):
    i, h = i16(e, o), u32(e, o + 4)
    if not 0 <= i < T.n or h in (0, 0x811c9dc5): return ''
    try: x = ' '.join(T(e, o).replace('\0', '').split())
    except Exception: return ''
    return '' if x.startswith('?') and ':' in x and len(x) < 15 else x
def entry(k): t = u32(d, f + 16 * k + 8); return S.tag(t) if S.ok(t) else None
if sys.argv[1:2] == ['probe']:
    for k in range(n):
        e = entry(k)
        if e and text(e, 0x78) == sys.argv[2]: print(k, [(hex(o), x[:70]) for o in range(0, len(e) - 8, 4) if (x := text(e, o))])
else:
    AT = int(sys.argv[1], 16); r = {k: x for k in range(n) if (e := entry(k)) and len(e) > AT + 8 and (x := text(e, AT))}
    out.write_text(json.dumps(r, ensure_ascii=False, separators=(',', ':')), encoding='utf-8'); print(len(r), 'items', out.stat().st_size >> 10, 'KB')
