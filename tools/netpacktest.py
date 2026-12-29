# SPDX-License-Identifier: GPL-2.0-or-later
"""Is server/data/ground.bin the same ground as the .net files (without the few jumps out of a person's recordings, netpack.surveyed)? Every map: the text byte for byte, then the finished ground cell by cell, in the same order, once from the file and once from the pack; both also through tools/known.py. In a folder of its own. netpacktest.py [MAP..]"""
import os, sys, tempfile, time, zlib; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import netpack, ground, known
def same(a, b, sign=True):
    assert list(a.cells) == list(b.cells) and a.good == b.good and a.walk == b.walk and set(a.goals) == set(b.goals) and a.next == b.next and a.netted == b.netted, a.name
    for i, c in a.cells.items(): d = b.cells[i]; assert c.p == d.p and (not sign or str(c.p) == str(d.p)) and c.n == d.n and list(c.out) == list(d.out) and list(c.leap.items()) == list(d.leap.items()), (a.name, i)
real, none, cut = Path(netpack.PATHS), Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp()); less = 0; maps = sys.argv[1:] or sorted(netpack.head()); slow = []
have = {f.stem for f in real.glob('*.net')}; assert not have or sys.argv[1:] or have == set(maps), have ^ set(maps)
for m in maps:
    if m in have:
        a = (real / (m + '.net')).read_bytes(); b = netpack.surveyed(a); less += a.count(b'\n') - b.count(b'\n'); assert a.startswith(b); (cut / (m + '.net')).write_bytes(b); assert netpack.text(m) == b and netpack.check(m) == zlib.crc32(b), m
        netpack.PATHS = str(cut); l = netpack.lines(m); a = ground.from_net(m)
    netpack.PATHS = str(none); t = time.perf_counter(); g = ground.from_net(m); slow.append((time.perf_counter() - t, m)); assert len(g.good) > 150, m
    if m in have: assert netpack.lines(m) == l; same(a, g)
    h = known.load(m, folder=str(none), recs=str(none)); w = []; k = known.load(m, folder=str(none), recs=str(none), say=w.append); assert w == ['ready'], (m, w); same(h, k, False);      # known.py keeps whole hundredths: -0.0 comes back as 0.0
    assert len(h.good) > 150
netpack.PATHS = str(none); assert ground.from_net('pvp_nowhere') is None and netpack.check('pvp_nowhere') == 0
f = netpack.FILE; netpack.FILE = str(none / 'bad.bin'); b = bytearray(open(f, 'rb').read()); b[-900] ^= 4; open(netpack.FILE, 'wb').write(b)
try: netpack.text(maps[-1] if not sys.argv[1:] else 'pvp_wilderness_town'); raise SystemExit('a damaged pack was not noticed')
except (ValueError, IndexError, netpack.lzma.LZMAError): pass
print(len(maps), 'maps the same,', len(have & set(maps)), 'of them compared with their files, which have', less, 'jumps out of recordings more; slowest from the pack:', '%.2f s %s' % max(slow))
