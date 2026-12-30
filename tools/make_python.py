# SPDX-License-Identifier: GPL-2.0-or-later
"""A small Python of our own for the release, out of the one installed on this PC (python.org's build; its licence allows passing it on and goes along): make_python.py OUT PROGRAM.py ..
Only the parts of the standard library which the named programs can reach, compiled, in one zip, under made-up paths. Nothing is downloaded. python314._pth shuts out every other Python on the PC and its settings."""
import ast, importlib.util, marshal, os, shutil, subprocess, sys, sysconfig, zipfile; from pathlib import Path
B = Path(sys.base_prefix); LIB = Path(sysconfig.get_path('stdlib')); TAG = f'python{sys.version_info[0]}{sys.version_info[1]}'
MODULES = ('_ctypes', '_lzma', '_multiprocessing', '_queue', '_socket', 'select', 'unicodedata'); FILES = ('python.exe', f'{TAG}.dll', 'vcruntime140.dll', 'vcruntime140_1.dll')      # of the first only those that are asked for
NOT = {'resource', 'test', 'tkinter', 'idlelib', 'turtle', 'turtledemo', 'ensurepip', 'lib2to3', 'pydoc', 'pydoc_data', 'unittest', 'doctest', 'venv', 'asyncio', 'sqlite3', 'curses', 'xmlrpc', 'pdb', 'bdb', 'cProfile', 'profile', 'site-packages', 'ssl', '_pyrepl', 'antigravity', 'this', '_pydecimal', '_pydatetime', '_pyio', 'tarfile'}      # reached only by ways we never take
WHOLE = ('encodings', 'multiprocessing', 'concurrent', 'ctypes', 'importlib', 'json', 'collections', 'zipfile', 'compression')      # these fetch their parts by name
SPOKEN = ('__init__', 'aliases', 'utf', 'cp', 'ascii', 'latin_1', 'charmap', 'mbcs', 'oem', 'idna', 'punycode', 'raw_unicode_escape', 'unicode_escape', 'iso8859_1', 'undefined')      # of the tables of letters: what Windows can be set to
SITE = '''"""The folder of a program is where it finds its neighbours, as with every other Python (a ._pth file takes that away), except with -I; and what it prints is UTF-8."""
import os, sys
def _folder(a):
    i = 0
    while i < len(a) and a[i][:1] == '-' and len(a[i]) > 1:
        if a[i][1:2] in 'XW': i += 1 if len(a[i]) > 2 else 2; continue
        if a[i][:2] == '--': i += 1; continue
        if 'I' in a[i] or 'P' in a[i]: return None
        if 'c' in a[i] or 'm' in a[i]: return ''
        i += 1
    return os.path.dirname(os.path.abspath(a[i])) if i < len(a) and a[i] != '-' else ''
_f = _folder(sys.orig_argv[1:])
if _f is not None: sys.path.insert(0, _f)
for _s in (sys.stdout, sys.stderr): _s and _s.reconfigure(encoding='utf-8', errors='backslashreplace')
del _f, _s, _folder
'''
def needs(src, package=''):
    """Every module a source names, also deep inside a function."""
    for x in ast.walk(ast.parse(src)):
        if isinstance(x, ast.Import): yield from (a.name for a in x.names)
        elif isinstance(x, ast.ImportFrom):
            base = '.'.join(package.split('.')[:len(package.split('.')) - x.level + 1]) if x.level else ''; m = '.'.join(p for p in (base, x.module or '') if p)
            if m: yield m; yield from (f'{m}.{a.name}' for a in x.names)
def library(programs):
    """{module: file} of the standard library, and the names of the .pyd it asks for."""
    got, pyd, todo = {}, set(), ['site', 'os', 'io', 'abc', 'codecs', 'stat', 'ntpath', 'zipimport', 'runpy', 'warnings', 'traceback', 'linecache', 'locale', 'tokenize', '_colorize']
    for w in WHOLE: todo += [str(p.relative_to(LIB).with_suffix('')).replace(os.sep, '.').removesuffix('.__init__') for p in (LIB / w).rglob('*.py') if '__pycache__' not in p.parts and (w != 'encodings' or p.stem.startswith(SPOKEN))]
    for f in programs: todo += needs(Path(f).read_text(encoding='utf-8'))
    while todo:
        m = todo.pop()
        if m in got or m.split('.')[0] in NOT: continue
        if m in MODULES: pyd.add(m)
        p = LIB.joinpath(*m.split('.')); f = p / '__init__.py' if (p / '__init__.py').is_file() else p.with_suffix('.py')
        if not f.is_file(): continue
        got[m] = f; package = m if f.name == '__init__.py' else m.rpartition('.')[0]; todo += needs(f.read_text(encoding='utf-8'), package); m.count('.') and todo.append(m.rpartition('.')[0])
    return got, pyd
def code(src, name): return importlib.util.MAGIC_NUMBER + (1).to_bytes(4, 'little') + bytes(8) + marshal.dumps(compile(src, name, 'exec', dont_inherit=True, optimize=2))      # 1: never compared with a source file; without the help texts, a quarter of it
def make(out, programs, redist=None):
    out = Path(out); shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True); got, pyd = library(programs)
    for f in FILES: shutil.copyfile((redist / f) if redist and f.startswith('vcruntime') else B / f, out / f)
    for f in [f'{m}.pyd' for m in sorted(pyd)] + (['libffi-8.dll'] if '_ctypes' in pyd else []): shutil.copyfile(B / 'DLLs' / f, out / f)
    shutil.copyfile(B / 'LICENSE.txt', out / 'LICENSE.txt')
    if not (f := B / 'DLLs' / 'libcrypto-3.dll').is_file(): raise SystemExit(f'*** {f} is missing: Windows 10 would be slow without it')
    shutil.copyfile(f, out / f.name)      # OpenSSL (Apache licence, named below): Windows 10 knows no ChaCha20, and server/aes.py would work it out in Python, twenty times slower
    (out / 'WHAT IS THIS.txt').write_text(f'Python {sys.version.split()[0]} from python.org, made smaller: only what this program uses. It is not installed anywhere and touches no other Python. Its licence is in LICENSE.txt.\nvcruntime140.dll and vcruntime140_1.dll are Microsoft\'s Visual C++ runtime, which Microsoft lets programs bring along.\nlibcrypto-3.dll is OpenSSL 3, copyright The OpenSSL Project Authors, under the Apache License 2.0 (its text is in LICENSE.txt), unchanged from python.org.\n', encoding='utf-8')
    with zipfile.ZipFile(out / f'{TAG}.zip', 'w') as z:      # not packed: it starts faster, and the big zip packs it anyway
        for m, f in sorted({**got, 'sitecustomize': None}.items()):
            n = m.replace('.', '/') + ('/__init__' if f and f.name == '__init__.py' else ''); z.writestr(zipfile.ZipInfo(n + '.pyc'), code(f.read_bytes() if f else SITE, f'{TAG}/{n}.py'))
    (out / f'{TAG}._pth').write_text(f'{TAG}.zip\n.\nimport site\n'); return out
def try_out(folder, programs):
    """Does it start with nothing else around, and does it find everything the programs name?"""
    names = sorted({m.split('.')[0] for f in programs for m in needs(Path(f).read_text(encoding='utf-8'))} & (sys.stdlib_module_names - NOT)); t = 'import sys\nfor m in sys.argv[1:]:\n    try: __import__(m)\n    except ImportError as e: print(m, e)\n[print("outside:", p) for p in sys.path if p and not p.lower().startswith(sys.prefix.lower())]'
    q = subprocess.run([str(Path(folder) / 'python.exe'), '-c', t, *names], capture_output=True, text=True, env={'SYSTEMROOT': os.environ['SYSTEMROOT'], 'PATH': os.environ['SYSTEMROOT'] + r'\System32', 'PYTHONPATH': 'C:\\nowhere', 'PYTHONHOME': 'C:\\nowhere'}, cwd=os.environ['SYSTEMROOT'])
    if q.returncode or q.stdout.strip(): raise SystemExit(f'*** the small Python does not do: {q.stdout}{q.stderr}')
    return names
if __name__ == '__main__': make(sys.argv[1], sys.argv[2:]); print('has', ', '.join(try_out(sys.argv[1], sys.argv[2:])))
