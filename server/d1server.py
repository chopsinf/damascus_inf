# SPDX-License-Identifier: GPL-2.0-or-later
"""Local stand-in for Destiny's online services. Listens on 127.0.0.1 only.
usage: d1server.py [LOGFILE]"""
import hashlib, http.server, os, socket, struct, sys, threading, time, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import switches; SAID = []; switches.settle(log=SAID.append)      # before all others: they read the switches as they are loaded
import bap, near
HOST = near.HOST; BIND = near.BIND; STUN_PORTS = (3074, 3075)
LOG = open(sys.argv[1], "a", encoding="utf-8", buffering=1) if len(sys.argv) > 1 else sys.stdout
_t0 = time.time(); _lock = threading.Lock()
def log(*a):
    with _lock: print(f"{time.time()-_t0:8.3f}", *a, file=LOG, flush=True)
import career; career.SAY[0] = log
def hexs(b, n=96): return b[:n].hex(" ") + (f" ... {len(b)} bytes" if len(b) > n else "")

def stun(port):
    """Bungie's own address discovery. Layout from exe+0x2adcb0 and 0x2ac2bb:
    request  >HH    version 1, step
    reply    >HHIHIH version 1, step, address ^ key, port ^ key, second server address and port (same keys)
    Any reply to step 2 means an open NAT."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: s.bind((BIND, port))
    except OSError as e: return log("STUN", port, "unavailable:", e)
    log("STUN listening on", port); n = lambda h: struct.unpack(">I", socket.inet_aton(h))[0]
    while True:
        try: d, a = s.recvfrom(2048)
        except ConnectionResetError: continue
        if len(d) != 4 or d[:2] != b"\0\1": log(f"STUN {port} unexpected from {a}: {hexs(d)}"); continue
        step = d[3]; ip = MAPPED or a[0].replace(near.NET, "127.0.0."); log(f"STUN step {step} from {a[0]}:{a[1]} -> you are {ip}:{a[1]}")
        s.sendto(struct.pack(">HHIHIH", 1, step, n(ip) ^ 0x76C3F6BC, a[1] ^ 0xF6BC, n(HOST) ^ 0x76C3F6BC, (port + 1) ^ 0xF6BC), a)
# ---- protobuf writing ----
def vi(n):
    o = b""
    while True:
        b, n = n & 0x7f, n >> 7; o += bytes([b | (0x80 if n else 0)])
        if not n: return o
def pv(f, n): return vi(f << 3) + vi(n)
def pb(f, b): return vi(f << 3 | 2) + vi(len(b)) + b
def pb_read(b):
    """Top-level fields of a message, for the log."""
    i, out = 0, []
    def rv():
        nonlocal i; n = s = 0
        while True:
            c = b[i]; i += 1; n |= (c & 0x7f) << s; s += 7
            if c < 0x80: return n
    try:
        while i < len(b):
            t = rv(); f, w = t >> 3, t & 7
            if w == 0: out.append((f, rv()))
            elif w == 2: n = rv(); out.append((f, b[i:i+n])); i += n
            elif w in (1, 5): n = 8 if w == 1 else 4; out.append((f, b[i:i+n])); i += n
            else: out.append((f, f"wire type {w}?")); break
    except IndexError: out.append(("cut short", i))
    return out

# ---- sign-on. Fields and their traps are documented by the reference project (ps4/design/signon-and-entitlement.md and
# d1-responder's signon_success, GPL-2.0-or-later); this is a rewrite. ----
BAP_PORT = 3075
def signon(query, body):
    build = query.get("build", [""])[0]; log("SIGN-ON build", build, "platform", query.get("platform"))
    for f, v in pb_read(body): log("   field", f, "=", v if isinstance(v, int) else f"{len(v)} bytes {v[:60]!r}")
    ok = pb(1, bytes(16)) + pb(2, bytes(16)) + pb(3, bytes(16)) + pb(4, b"d1-xb1-local-token") + pv(5, 4102444800)  # keys, token, expiry in 2100
    ok += pv(6, struct.unpack("<I", socket.inet_aton(HOST))[0]) + pv(7, BAP_PORT)                                   # next server; this address is little-endian
    url = b"http://cdn.deadorbit.net/manifest.bin"; conf = struct.pack("<II", 0x123456, 100) + vi(len(url)) + url + struct.pack("<I", 0)
    return (pv(1, 0) + pb(2, ok) + pb(4, pv(1, 0) + pv(2, 0) + pb(3, conf)) + pv(5, 1) + pb(6, build.encode()[:63]) + pv(12, int(time.time()))
            + pb(13, b"live") + pv(14, struct.unpack(">I", socket.inet_aton(HOST))[0]))

PACKAGES = os.environ.get("D1_GAME", "") + "/packages"; LANGS = (0, 1)  # neutral, English
LISTED = threading.Lock()
def manifest():
    """The content list, kept in the user folder: opening 2111 packages for the first time took a laptop longer than the 20 s the game waits. Read again only when a name, size or date in "packages" is another one, or the rule for what stands in it (the number before the names)."""
    with LISTED:
        now = hashlib.sha256(b"2" + repr(sorted((e.name, e.stat().st_size, int(e.stat().st_mtime)) for e in os.scandir(PACKAGES))).encode()).digest(); f = os.path.join(os.environ.get("D1_USER") or ".", "content-list.bin")
        try:
            with open(f, "rb") as h: b = h.read()
            if b[:32] == now and hashlib.sha256(b[64:]).digest() == b[32:64]: log("content list: kept from before"); return b[64:]
        except OSError: pass
        out = read_manifest()
        try:
            with open(f + ".new", "wb") as h: h.write(now + hashlib.sha256(out).digest() + out)
            os.replace(f + ".new", f)
        except OSError as e: log("content list not kept:", e)
        return out
def read_manifest():
    """Every installed package as {offer 0, name, package id, unique id}, read from the packages' own headers."""
    out, n = b"", 0
    for e in sorted(os.scandir(PACKAGES), key=lambda e: e.name):
        # The three boot packages (three versions each, one id; this build takes "unp4") are the game's own business: it loads them before it has asked anybody. Whatever stands in this list it gives back on the way to the title, after every error that signs a player out,
        # and until 28 Dec 2026 "unp4" stood in it: the title screen was gone, and the game halted for good ("failed to load bootstrap unpatchable", exe+5F36C0) in the state `cleanup`.
        if not e.name.endswith(".pkg") or e.name.endswith(("_unpatchable_0.pkg", "_unp3_0.pkg", "_unp4_0.pkg")): continue
        with open(e.path, "rb") as f: h = f.read(0x140)
        if struct.unpack_from("<H", h, 0x22)[0] not in LANGS: continue
        pid, uid = struct.unpack_from("<H", h, 4)[0], struct.unpack_from("<Q", h, 8)[0]
        out += pb(3, pv(1, 0) + pb(2, ("packages/" + e.name).encode()) + pv(3, pid) + pv(4, uid)); n += 1
    log(f"content list: {n} packages, {len(out)} bytes"); return out + pb(5, b"")

class Web(http.server.BaseHTTPRequestHandler):
    timeout = 30      # who connects and says nothing
    def handle(self):
        try: super().handle()
        except ConnectionError: pass      # who only looked whether we are here (near.hang_up)
    def do_any(self):
        far = near.far(self.client_address[0]); size = self.headers.get("Content-Length") or "0"
        if not size.isdigit() or int(size) > (4096 if far else 1 << 24): return self.send_error(413)
        if "Origin" in self.headers or "Sec-Fetch-Site" in self.headers: return self.send_error(403)      # a page in somebody's browser: neither the game nor our tools send these
        body = self.rfile.read(int(size)); url = self.headers.get("X-Original-Url", self.path); u = urllib.parse.urlsplit(url); q = urllib.parse.parse_qs(u.query)
        if far and not u.path.startswith("/local/"): near.turned_away(self.client_address[0]) and log(f"another PC asked for {url[:60]!r}: refused"); return self.send_error(404)
        if not u.path.startswith("/local/"): log(f"{self.command} {url} ({len(body)} bytes)"); [log("   ", k + ":", v[:90]) for k, v in self.headers.items() if k not in ("X-Original-Url", "Content-Length")]
        if u.path.startswith("/local/"): a = near.answer(u.path[7:], u.query, log, body, self.client_address[0]); code, out = (200, a) if a is not None else (404, b"")
        elif u.path == "/SignOn": code, out = 200, signon(q, body)
        elif u.path == "/manifest.bin": code, out = 200, manifest()
        else: code, out = 404, b""; log("    no answer for this yet; starts", hexs(body, 48))
        self.send_response(code); self.send_header("Content-Type", "application/octet-stream"); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out); u.path.startswith("/local/") or log(f"    -> {code}, {len(out)} bytes")
    do_GET = do_POST = do_PUT = do_HEAD = do_any
    def log_message(self, *a): pass

MAPPED = None
if __name__ == "__main__":
    for p in STUN_PORTS: threading.Thread(target=stun, args=(p,), daemon=True).start()
    threading.Thread(target=bap.serve, args=(BIND, BAP_PORT, log), daemon=True).start()
    threading.Thread(target=type('Many', (http.server.ThreadingHTTPServer,), dict(request_queue_size=256))((BIND, 8090), Web).serve_forever, daemon=True).start()      # 256 may wait: Python's own number is 5, and with 33 bots on a star the others were turned away and tried again half a second later (31 Dec 2026)
    log("build", os.environ.get("D1_BUILD") or "not known"); log(*SAID); switches.keep(os.environ.get("D1_USER") or ".") and log("the account as it was is kept in", switches.KEPT); log("ready"); threading.Thread(target=lambda: os.path.isdir(PACKAGES) and manifest(), daemon=True).start()      # before the game asks
    try:
        while True: time.sleep(3600)
    except KeyboardInterrupt: pass
