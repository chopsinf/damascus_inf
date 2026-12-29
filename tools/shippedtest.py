"""The parts of a release start with the Python that lies in it, which looks in no folder by itself: shippedtest.py [damascus_inf.zip]. On 27 Dec 2026 the party's line did not (logbox), and every other test had passed."""
import sys, os, re, zipfile, tempfile, subprocess, shutil
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); z = sys.argv[1] if len(sys.argv) > 1 else os.path.join(R, 'damascus_inf.zip'); d = tempfile.mkdtemp(); bad = 0
try:
    zipfile.ZipFile(z).extractall(d); py = os.path.join(d, 'app', 'python', 'python.exe'); e = {k: os.environ[k] for k in ('SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'USERPROFILE', 'LOCALAPPDATA') if k in os.environ}
    p = subprocess.Popen([py, '-I', '-u', os.path.join(d, 'app', 'tools', 'bridge.py')], cwd=os.path.join(d, 'app'), env=dict(e, D1_PARTY='1'), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    try: t = p.communicate('', timeout=6)[0]
    except subprocess.TimeoutExpired: p.kill(); t = p.communicate()[0]
    ok = 'ModuleNotFoundError' not in t and 'ImportError' not in t and 'NameError' not in t; bad += not ok; print('ok ' if ok else 'BAD', 'bridge.py starts', '' if ok else t[-400:])
    for n in ('main', 'party', 'crew', 'player', 'report', 'update', 'live'):      # what each imports, one level: found with the paths it sets itself or its starter has set
        t = open(os.path.join(d, 'app', 'tools', n + '.py'), encoding='utf-8').read(); own = {f[:-3] for s in ('tools', 'server') for f in os.listdir(os.path.join(d, 'app', s)) if f.endswith('.py')}; std = sys.stdlib_module_names
        want = {w.strip().split(' ')[0].split('.')[0] for l in re.findall(r'(?:^|[\s;:])import ([\w., ]+)', t) for w in l.split(',') if w.strip()}; miss = sorted(w for w in want if w + '.py' in os.listdir(os.path.join(R, 'tools')) and w not in own and w not in std); bad += bool(miss); print('BAD' if miss else 'ok ', n + '.py', 'lacks ' + ', '.join(miss) if miss else 'has its parts')
finally: shutil.rmtree(d, ignore_errors=True)
print('shipped test:', 'pass' if not bad else f'{bad} BAD'); sys.exit(bool(bad))
