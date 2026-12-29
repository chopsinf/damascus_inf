# SPDX-License-Identifier: GPL-2.0-or-later
"""The owner's side of tools/update.py. sign.py new: makes the key once (outside of the project, never in a release). sign.py ZIP: writes latest.json beside it, to go up with the zip as files of the release v<version>.
Whoever has the key can run programs on every player's PC. Without it no update can be made any more: people would have to download by hand once."""
import hashlib, json, os, re, secrets, subprocess, sys, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import update
KEY = Path(os.environ.get('D1_SIGNKEY') or Path.home() / '.damascus_inf' / 'release-key.json')
def prime(bits):
    small = [p for p in range(3, 2000, 2) if all(p % q for q in range(3, int(p ** .5) + 1, 2))]
    while True:
        p = secrets.randbits(bits) | 3 << bits - 2 | 1
        if any(p % q == 0 for q in small) or p % update.E == 1: continue
        d, s = p - 1, 0
        while d % 2 == 0: d //= 2; s += 1
        def good(a):
            x = pow(a, d, p)
            if x in (1, p - 1): return True
            for _ in range(s - 1):
                x = x * x % p
                if x == p - 1: return True
            return False
        if all(good(secrets.randbelow(p - 3) + 2) for _ in range(40)): return p
def make(bits=3072):
    while True:
        p, q = prime(bits // 2), prime(bits // 2)
        if abs(p - q).bit_length() > bits // 2 - 100: return dict(n=hex(p * q), d=hex(pow(update.E, -1, (p - 1) * (q - 1))))
def sign(d, key):
    n = int(key['n'], 16); return format(pow(int.from_bytes(update.padded(update.words(d), (n.bit_length() + 7) // 8), 'big'), int(key['d'], 16), n), 'x')
def latest(z, key):
    b = Path(z).read_bytes(); v = zipfile.ZipFile(z).read('app/version.txt').decode().strip(); d = dict(version=v, size=len(b), sha256=hashlib.sha256(b).hexdigest()); d['sign'] = sign(d, key); assert update.signed(d, int(key['n'], 16)); return d
if __name__ == '__main__':
    if sys.argv[1] == 'new':
        if KEY.exists(): sys.exit('there is a key already')
        KEY.parent.mkdir(parents=True, exist_ok=True); k = make(); KEY.write_text(json.dumps(k)); subprocess.run(['icacls', str(KEY), '/inheritance:r', '/grant:r', f'{os.environ["USERNAME"]}:F'], capture_output=True)
        f = Path(update.__file__); t = f.read_text('utf-8'); f.write_text(re.sub(r'(?m)^N = \w+', f'N = {k["n"]}', t, count=1), 'utf-8', newline='\n'); print('key made, public half written into update.py')
    else:
        k = json.loads(KEY.read_text())
        if int(k['n'], 16) != update.N: sys.exit('*** update.py has the public half of another key')
        d = latest(sys.argv[1], k); Path(sys.argv[1]).with_name('latest.json').write_text(json.dumps(d)); print('latest.json for', d['version'], d['size'])
