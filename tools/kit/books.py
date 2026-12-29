# SPDX-License-Identifier: GPL-2.0-or-later
"""Names, texts and pictures of the items, out of the game files on this very PC: server/data/catalogue.json, flavour.json, icons.*, drip.json, banners.bin, jobs.json. Without them the Enclave is empty, nothing drops after a match, and Shaxx's bounties cannot be picked up.
They are the game's, so no kit carries them; do not pass them on. books.py   (after setup.py; what is there already stays)"""
import os, subprocess, sys, time; from pathlib import Path
R = Path(__file__).resolve().parent; R = R if (R / 'server').is_dir() else R.parents[1]; D = R / 'server' / 'data'; C = R / 'logs' / 'perks' / 'catalogue'; e = dict(os.environ, D1_USER=os.environ.get('D1_USER') or str(R / 'user7')); t = time.time()
J, B = D / 'jobs.json', D / 'jobs-base.json'; J.exists() and B.exists() and J.stat().st_mtime < B.stat().st_mtime and J.unlink()      # a newer table of the bounties came with a newer kit
STEPS = [('bounties', 'jobs.json', [['tools/jobwords.py', R]]), ('names', 'catalogue.json', [['build.py', C], ['tools/catalogue.py', R]]), ('texts', 'flavour.json', [['tools/flavour.py', R, '88']]), ('pictures', 'drip.json', [['tools/ui/icons.py', R, 'make']]), ('emblems', 'banners.bin', [['tools/ui/banners.py', R]])]      # 88: where an item's entry names its lines in italics
print('Reading names and pictures out of your game files, about a minute ...', flush=True)
for what, f, l in STEPS:
    if (D / f).exists(): continue
    for script, at, *more in l:
        with open(R / 'logs' / 'books.txt', 'a', encoding='utf-8') as h: bad = subprocess.run([sys.executable, script, *more], cwd=at, env=e, stdout=h, stderr=h).returncode
        if bad: print(f'  {what}: did not work, the reason is in logs/books.txt. You can play all the same.'); break
    else: print(f'  {what}: done', flush=True)
print(f'  {time.time() - t:.0f} seconds')
