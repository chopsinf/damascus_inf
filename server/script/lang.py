# SPDX-License-Identifier: GPL-2.0-or-later
# Parts: Copyright (c) 2026 Blam Network (bullshcript, MIT); Copyright 2026 Destiny 1 Preservation Project (server/crates/d1-bungiescript/src/bs, GPL-2.0-or-later). Rewritten in Python for this server.
"""BungieScript (.bs .es .esp .esu) read and turned into plain Python functions. Project Tiger goes by way of Lua text, Havok bytecode and a machine for it; here every script() is a Python generator, which gives itself up (yield) where the script sleeps.
What stays as in Lua: only nil and false are "no" (0 and "" are "yes"); lists count from 0 and end at the first nil; numbers are written as 4-byte floats; a name nobody declared is a member of self; a new name lives until its block ends.
  parse(text, path) -> [Decl]      Library(files).load(names) -> {name: Class}
A generator hands out: ("s", seconds) sleep | ("u", question, every seconds, its text) sleep_until | ("w", question, at most seconds, its text) sleep_until_timeout."""
import re, struct, types
GEN = types.GeneratorType
class BsError(Exception):
    def __init__(s, what, path="?", line=1): Exception.__init__(s, f"{path}:{line}: {what}"); s.what, s.path, s.line = what, path, line
def fnv(s):
    h = 0x811C9DC5
    for c in s.encode("latin-1", "replace"): h = h * 0x01000193 & 0xFFFFFFFF ^ c
    return h
def f32(x):
    try: x = struct.unpack("<f", struct.pack("<f", x))[0]
    except OverflowError: return float("inf")
    return int(x) if x == int(x) and abs(x) < 1e15 else x
def hash_literal(t): return int(t, 16) if re.fullmatch(r"0[xX][0-9A-Fa-f]{1,8}", t) else None
# ---- words
TOKEN = re.compile(r"""(?P<sp>[ \t\f]+)|(?P<cont>\\(?:\r\n|\n|\r))|(?P<hex>0[xX][0-9A-Fa-f]*)|(?P<num>(?:\d[\d.]*|\.\d[\d.]*)(?:[eE][+-]?\d+)?)|(?P<name>[A-Za-z_]\w*)|(?P<op>\*\*|==|!=|<=|>=|<>|[()\[\]{},:.;=+\-*/%<>@])|(?P<str>["'])""", re.A)
ESC = {'"': '"', "'": "'", "\\": "\\", "a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v"}
def tokens(src, path="?"):
    """[(kind, text, value, line, start, end)]; kinds: name num str op nl in out end."""
    src = src.replace("\r\n", "\n").replace("\r", "\n"); out, ind, i, line, n = [], [0], 0, 1, len(src)
    def err(w): raise BsError(w, path, line)
    while i < n:
        col = 0      # a new line of the script begins
        while i < n and src[i] in " \t\f": col = (col // 8 + 1) * 8 if src[i] == "\t" else col + 1; i += 1
        if i >= n: break
        if src[i] == "#":
            while i < n and src[i] != "\n": i += 1
        if i >= n: break
        if src[i] == "\n": i += 1; line += 1; continue
        if col > ind[-1]: ind.append(col); out.append(("in", "", 0, line, i, i))
        else:
            while col < ind[-1]: ind.pop(); out.append(("out", "", 0, line, i, i))
            if col != ind[-1]: err("unindent does not match any outer indentation level")
        depth = 0
        while True:
            while i < n and src[i] in " \t\f": i += 1
            if i >= n or src[i] in "#\n":
                here = line
                while i < n and src[i] != "\n": i += 1
                last = i >= n
                if not last: i += 1; line += 1
                if depth > 0 and not last: continue
                out.append(("nl", "", 0, here, i, i)); break
            m = TOKEN.match(src, i)
            if not m: err(f"unexpected character '{src[i]}'")
            k, t, at = m.lastgroup, m.group(), i; i = m.end()
            if k == "cont": line += 1
            elif k == "name": out.append(("name", t, 0, line, at, i))
            elif k == "op": depth += (t in "([{") - (t in ")]}"); out.append(("op", t, 0, line, at, i))
            elif k in ("num", "hex"):
                try: v = int(t, 16) if k == "hex" else float(t)
                except ValueError: err(f"malformed number near '{t}'")
                if i < n and (src[i].isalnum() or src[i] == "_"): err(f"malformed number near '{t}'")
                out.append(("num", t, v, line, at, i))
            elif k == "str":
                s = []; first = line
                while True:
                    if i >= n or src[i] == "\n": err("unfinished string")
                    c = src[i]; i += 1
                    if c == t: break
                    if c != "\\": s.append(c); continue
                    if i >= n: err("unfinished string")
                    c = src[i]; i += 1
                    if c == "\n": line += 1; s.append(c)
                    elif c in ESC: s.append(ESC[c])
                    elif c == "x":
                        if not re.match("[0-9A-Fa-f]{2}", src[i:i+2]): err("invalid \\x escape")
                        s.append(chr(int(src[i:i+2], 16))); i += 2
                    elif c.isdigit():
                        d = re.match(r"\d{1,3}", src[i-1:]).group(); i += len(d) - 1
                        if int(d) > 255: err("escape sequence too large")
                        s.append(chr(int(d)))
                    else: s.append("\\" + c)
                out.append(("str", "".join(s), 0, first, at, i))
    while len(ind) > 1: ind.pop(); out.append(("out", "", 0, line, i, i))
    out.append(("end", "", 0, line, i, i)); return out
# ---- what a file declares
class Decl:
    def __init__(s, name, kind, path, line=1, base=None):
        s.name, s.kind, s.path, s.line, s.base = name, kind, path, line, base; s.bundle, s.hard_wipe, s.start = None, False, None; s.fields, s.methods, s.threads, s.commands, s.delegates, s.values, s.implements = [], [], [], [], [], {}, []
    order = property(lambda s: [f.name for f in s.fields])
class Field:
    def __init__(s, **k): s.__dict__.update(k)
class Type:
    """name<args>[count]"""
    def __init__(s, name, args=(), count=None): s.name, s.args, s.count = name, list(args), count
    def __str__(s): return s.name + (f"<{', '.join(str(a) if isinstance(a, Type) else format(a, 'g') for a in s.args)}>" if s.args else "") + (f"[{s.count:g}]" if s.count is not None else "")
    element = property(lambda s: Type(s.name, s.args) if s.count is not None else s.args[0] if s.name in ("static_array", "dynamic_array", "static_stack") and s.args and isinstance(s.args[0], Type) else None)
class Start:
    def __init__(s): s.activities, s.slice, s.phase, s.phases, s.transition, s.regions, s.time = None, None, None, [], None, {}, None
NOT_FIELD = {"script", "delegate", "command_script", "implements", "def", "pass"}; MEMBER_DECO = {"member_counts", "objective", "placed", "startup", "task"}
class Parser:
    def __init__(s, src, path):
        s.path = path.replace("\\", "/").lstrip("@"); s.src = src.replace("\r\n", "\n").replace("\r", "\n"); s.ext = s.path.rsplit(".", 1)[-1].lower()
        if s.ext not in ("bs", "es", "esp", "esu"): raise BsError("not a BungieScript source (.bs/.es/.esp/.esu)", s.path)
        s.t = tokens(s.src, s.path); s.i = 0
    def err(s, what, t=None): t = t or s.t[s.i]; raise BsError(f"{what} near '{t[1] or t[0]}'", s.path, t[3])
    def at(s, x): t = s.t[s.i]; return t[1] == x and t[0] in ("op", "name")
    def take(s, x):
        if s.at(x): s.i += 1; return True
        return False
    def next(s): t = s.t[s.i]; s.i += t[0] != "end"; return t
    def need(s, x):
        if not s.at(x): s.err(f"'{x}' expected")
        return s.next()
    def kind(s, k):
        if s.t[s.i][0] != k: s.err(f"{k} expected")
        return s.next()
    def name(s): return s.kind("name")[1]
    def lines(s):
        while s.t[s.i][0] == "nl": s.i += 1
    def layout(s):
        while s.t[s.i][0] in ("nl", "in", "out"): s.i += 1
    def ended(s): return s.t[s.i][0] in ("out", "end")
    # -- a file
    def file(s):
        s.lines(); out = []
        if s.ext != "bs":
            stem = s.path.rsplit("/", 1)[-1].rsplit(".", 1)[0]; d = Decl(("c_encounter__" if s.ext == "es" else "") + stem, "class", s.path); lead = s.head(d, s.decorators(), True)
            while s.t[s.i][0] != "end": s.member(d, lead); lead = []; s.lines()
            if lead: s.err(f"@{lead[0][0]} decorates a member")
            return [d]
        while s.t[s.i][0] != "end":
            deco = s.decorators(); t = s.t[s.i]
            if not (s.at("class") or s.at("struct") or s.at("enum")): s.err("'class', 'struct' or 'enum' expected")
            k = s.next()[1]; d = Decl(s.name(), k, s.path, t[3]); s.need(":") if not s.at(":") else s.next()
            if s.t[s.i][0] == "name": d.base = s.name(); s.need(":")
            s.head(d, deco, False)
            if k != "class" and (d.bundle is not None or d.start): s.err("@activity_bundle and @activity decorate a class", t)
            s.kind("nl"); s.lines(); s.kind("in"); v = 0
            while not s.ended():
                if k != "enum": s.member(d, [])
                elif s.take("pass"): s.kind("nl")
                else:
                    n = s.name()
                    if s.take("="): neg = s.take("-"); v = s.kind("num")[2]; v = -v if neg else v
                    s.kind("nl"); d.values[n] = v; v += 1
                s.lines()
            s.next(); out.append(d); s.lines()
        return out
    # -- what stands above: @...
    def decorators(s):
        out = []
        while s.take("@"):
            t = s.kind("name"); s.need("("); out.append((t[1], t, s.decorator(t))); s.need(")")
            if t[1] in MEMBER_DECO and s.t[s.i][0] == "name": break
            if s.at("@"): continue
            s.kind("nl"); s.lines()
        return out
    def hashed(s, d):
        t = s.t[s.i]; h = fnv(t[1]) if t[0] == "str" else hash_literal(t[1]) if t[0] == "num" else None
        if h is None: s.err(f"@{d[1]} takes a name or a 0x<hash>", t)
        s.i += 1; return h, t[1]
    def slice(s, d):
        if s.t[s.i][0] == "str" and not s.t[s.i][1]: s.err(f"@{d[1]} takes a slice name")
        return s.hashed(d)
    def whole(s, d):
        t = s.t[s.i]
        if t[0] != "num" or not t[1].isdigit(): s.err(f"@{d[1]} takes whole numbers")
        s.i += 1; return int(t[2])
    def decorator(s, t):
        n = t[1]
        if n in ("activity_bundle", "spawn_transition"): return s.hashed(t)
        if n in ("placed", "hard_wipe", "startup"): return None
        if n == "member_counts": return s.counts(t)
        if n == "objective": return s.aim(t)
        if n == "task": return s.task(t)
        if n == "activity":
            l = []
            while True:
                x = s.kind("str")
                if not x[1]: s.err("@activity takes activity names", x)
                l.append(x[1])
                if not s.take(","): return l
        if n == "start_slice": a = s.slice(t); return a, s.hashed(t) if s.take(",") else None
        if n == "phase": a = s.hashed(t); s.need(","); b = s.slice(t); return a, b, s.hashed(t) if s.take(",") else None
        if n == "region_spawn_transition": r = s.whole(t); s.need(","); return r, s.hashed(t)[0]
        if n == "time_of_day":
            x = s.kind("num")
            if x[1][:2] not in ("0x", "0X") and not 0 <= x[2] < 1: s.err("@time_of_day takes a fraction of the day, 0 up to 1", x)
            return float(x[2]) if x[1][:2] not in ("0x", "0X") else 0.0
        s.err(f"unknown decorator '@{n}'", t)
    def counts(s, d):
        s.layout()
        if s.take("["):
            l = []; s.layout()
            while not s.at("]"):
                l.append(s.counts(d)); s.layout()
                if not s.take(","): break
                s.layout()
            s.layout(); s.need("]"); return l
        if s.take("{"):
            m = {}; s.layout()
            while not s.at("}"):
                t = s.t[s.i]; h = fnv(t[1]) if t[0] == "name" else hash_literal(t[1]) if t[0] == "num" else None
                if h is None: s.err("@member_counts keys are member names or 0x<hash>")
                s.i += 1; s.need(":"); v = s.counts(d)
                if h in m: s.err(f"@member_counts names '{t[1]}' twice")
                m[h] = (t[1], v); s.layout()
                if not s.take(","): break
                s.layout()
            s.layout(); s.need("}"); return m
        return s.whole(d)
    def aim(s, d):
        s.layout()
        if not s.take("{"): return s.member_path(d)
        m = {}; s.layout()
        while not s.at("}"):
            k = s.name()
            if k in m: s.err(f"@objective names '{k}' twice")
            s.need(":"); m[k] = s.aim(d); s.layout()
            if not s.take(","): break
            s.layout()
        s.layout(); s.need("}"); return m
    def member_path(s, d):
        if s.t[s.i][0] != "name": s.err(f"@{d[1]} takes a member name")
        p = s.name()
        while True:
            if s.take("."): p += "." + s.name()
            elif s.take("["): p += "[" + s.kind("num")[1] + "]"; s.need("]")
            else: return p
    def task(s, d):
        h, n = s.hashed(d); m = dict(hash=h, name=n, squad=None, condition=None, objective=None)
        while s.take(","):
            k = s.kind("name"); s.need(":")
            if k[1] not in ("squad", "condition", "objective") or m[k[1]]: s.err(f"@task takes squad:, condition: and objective: once each, not '{k[1]}'", k)
            m[k[1]] = s.name() if k[1] == "condition" else s.member_path(d)
        return m
    def head(s, d, deco, member):
        lead, st = [], []
        for n, t, v in deco:
            if n in MEMBER_DECO:
                if not member: s.err(f"@{n} decorates a member", t)
                lead.append((n, t, v)); continue
            if lead: s.err(f"@{n} goes above the member's decorators", t)
            if n == "hard_wipe":
                if s.ext != "esp": s.err("@hard_wipe decorates a phase (.esp) file", t)
                if d.hard_wipe: s.err("@hard_wipe is written once", t)
                d.hard_wipe = True
            elif n == "activity_bundle":
                if d.bundle is not None: s.err("an encounter takes one @activity_bundle", t)
                d.bundle = v[0]
            else: st.append((n, t, v))
        if not st: return lead
        a = d.start = Start(); seen = set()
        for n, t, v in st:
            if n not in ("phase", "region_spawn_transition") and n in seen: s.err(f"@{n} is written once", t)
            seen.add(n)
            if n == "activity": a.activities = v
            elif n == "start_slice": a.slice, a.phase = v
            elif n == "spawn_transition": a.transition = v[0]
            elif n == "time_of_day": a.time = v
            elif n == "phase": a.phases.append(v)
            elif v[0] in a.regions: s.err(f"@region_spawn_transition names region {v[0]} twice", t)
            else: a.regions[v[0]] = v[1]
        if a.activities is None: s.err("the start decorators need an @activity", st[0][1])
        for p in a.phases:
            if p[2] and not any(q[2] is None and q[0][0] == p[2][0] != p[0][0] for q in a.phases): s.err(f"@phase(\"{p[0][1]}\") runs under row '{p[2][1]}', which is not another @phase with a row of its own", st[0][1])
        if a.slice:
            here = [p for p in a.phases if p[1][0] == a.slice[0]]
            if here and not a.phase: s.err(f"@start_slice(\"{a.slice[1]}\") needs the @phase that owns the start state", st[0][1])
            if a.phase and not any(p[0][0] == a.phase[0] for p in here): s.err(f"@start_slice names phase '{a.phase[1]}', which is not a @phase in {a.slice[1]}", st[0][1])
        return lead
    # -- a member
    def member(s, d, lead):
        more = s.decorators()
        for n, t, v in more:
            if n not in MEMBER_DECO: s.err(f"@{n} heads the file or its class")
        deco = lead + more; t = s.t[s.i]; up = sum(x[0] == "startup" for x in deco); other = [x for x in deco if x[0] != "startup"]
        if up and not s.at("script"): s.err("@startup decorates a script")
        if other and (t[0] != "name" or t[1] in NOT_FIELD or t[1] == "static" and s.t[s.i+1][1] == "def"): s.err(f"@{other[0][0]} decorates a member")
        if up > 1: s.err("a script takes one @startup")
        if s.take("pass"): s.kind("nl"); return
        if s.take("script"): n = s.name(); s.need("("); s.need(")"); s.need(":"); d.threads.append((n, s.suite(), up > 0, t[3])); return
        if s.take("delegate"): n = s.name(); p = s.params(); s.kind("nl"); d.delegates.append((n, p)); return
        if s.take("command_script"): n = s.name(); p = s.params(); s.need(":"); d.commands.append((n, p, s.suite(), t[3])); return
        if s.take("implements"): a = s.name(); d.implements.append((a, s.name())); s.kind("nl"); return
        static = s.take("static")
        if s.take("def"):
            n = s.name(); own = None
            if s.take("."): own, n = n, s.name()
            p = s.params(); s.need(":"); d.methods.append((own, n, p, s.suite(), static, t[3])); return
        ty = s.type(); n = s.name(); ty.count = s.array() if s.at("[") else ty.count; default = s.expr() if s.take("=") else None; bind = None
        if s.take("bind"): s.need("("); bind = [] if s.at(")") else s.exprs(); s.need(")")
        s.kind("nl"); f = Field(name=n, type=ty, default=default, bind=bind, static=static, line=t[3], counts=None, aim=None, placed=False, tasks=[])
        for k, dt, v in other:
            if k == "task":
                if any(x["hash"] == v["hash"] for x in f.tasks): s.err(f"'{n}' takes @task {v['name']} once", t)
                f.tasks.append(v)
            else:
                a = {"member_counts": "counts", "objective": "aim", "placed": "placed"}[k]
                if getattr(f, a) not in (None, False): s.err(f"'{n}' takes one @{k}", t)
                setattr(f, a, True if k == "placed" else v)
        d.fields.append(f)
    def type(s):
        n = s.name(); a = []
        if s.take("<"):
            while True:
                a.append(s.next()[2] if s.t[s.i][0] == "num" else s.type())
                if not s.take(","): break
            s.need(">")
        return Type(n, a, s.array() if s.at("[") else None)
    def array(s): s.need("["); n = s.kind("num")[2]; s.need("]"); return n
    def params(s):
        s.need("("); p = []
        if not s.at(")"):
            p.append(s.name())
            while s.take(","): p.append(s.name())
        s.need(")"); return p
    # -- bodies: statements are tuples (word, line, ...)
    def suite(s):
        if s.t[s.i][0] != "nl": return s.simple()
        s.lines(); s.kind("in"); b = []
        while not s.ended(): b += s.statement(); s.lines()
        s.next(); return b
    def simple(s):
        l = [s.small()]
        while s.take(";"):
            if s.t[s.i][0] == "nl": break
            l.append(s.small())
        s.kind("nl"); return l
    def statement(s):
        line = s.t[s.i][3]
        if s.take("if"):
            br, other = [], None
            while True:
                c = s.expr(); s.need(":"); br.append((c, s.suite())); s.lines()
                if s.take("elif"): continue
                if s.take("else"): s.need(":"); other = s.suite()
                return [("if", line, br, other)]
        if s.take("while"): c = s.expr(); s.need(":"); return [("while", line, c, s.suite())]
        if s.take("for"):
            n = [s.name()]
            while s.take(","): n.append(s.name())
            s.need("in"); e = s.expr(); s.need(":"); return [("for", line, n, e, s.suite())]
        if s.take("switch"):
            e = s.expr(); s.need(":"); s.kind("nl"); s.lines(); s.kind("in"); cases, other = [], None
            while not s.ended():
                if s.take("case"): v = s.expr(); s.need(":"); cases.append((v, s.suite()))
                elif s.take("default"): s.need(":"); other = s.suite()
                else: s.err("'case' or 'default' expected")
                s.lines()
            s.next(); return [("switch", line, e, cases, other)]
        return s.simple()
    def small(s):
        t = s.t[s.i]; line = t[3]
        if s.take("return"): return ("return", line, [] if s.t[s.i][0] == "nl" else s.exprs())
        if s.take("break"): return ("break", line)
        if s.take("pass"): return ("pass", line)
        if s.take("local"):
            n = [s.name()]
            while s.take(","): n.append(s.name())
            return ("local", line, n, s.expr() if s.take("=") else None)
        l = s.exprs()
        if s.take("="): return ("set", line, l, s.expr())
        if len(l) != 1: s.err("'=' expected")
        if l[0][0] != "call": s.err("statement has no effect", t)
        return ("do", line, l[0])
    def exprs(s):
        l = [s.expr()]
        while s.take(","): l.append(s.expr())
        return l
    def expr(s):
        l = s.and_()
        while s.at("or"): n = s.next()[3]; l = ("or", n, l, s.and_())
        return l
    def and_(s):
        l = s.not_()
        while s.at("and"): n = s.next()[3]; l = ("and", n, l, s.not_())
        return l
    def not_(s):
        n = s.t[s.i][3]
        if s.take("not"): return ("not", n, s.not_())
        l = s.sum(); c = ("==", "!=", "<", "<=", ">", ">=")
        if s.t[s.i][0] == "op" and s.t[s.i][1] in c:
            o = s.next(); r = s.sum()
            if s.t[s.i][0] == "op" and s.t[s.i][1] in c: s.err("chained comparisons are not supported")
            return ("cmp", o[3], o[1], l, r)
        return l
    def sum(s):
        l = s.term()
        while s.at("+") or s.at("-"): o = s.next(); l = ("bin", o[3], o[1], l, s.term())
        return l
    def term(s):
        l = s.factor()
        while s.at("*") or s.at("/") or s.at("%"): o = s.next(); l = ("bin", o[3], o[1], l, s.factor())
        return l
    def factor(s):
        n = s.t[s.i][3]
        if s.take("-"): return ("neg", n, s.factor())
        if s.take("+"): return s.factor()
        b = s.postfix()
        if s.at("**"): o = s.next(); return ("bin", o[3], "**", b, s.factor())
        return b
    def postfix(s):
        e = s.atom()
        while True:
            n = s.t[s.i][3]
            if s.take("."): e = ("attr", n, e, s.name())
            elif s.take("["): e = ("index", n, e, s.expr()); s.need("]")
            elif s.take("("): a = [] if s.at(")") else s.exprs(); s.need(")"); e = ("call", e[1], e, a)
            else: return e
    def atom(s):
        k, t, v, n, a, b = s.t[s.i]
        if k == "num": s.i += 1; return ("num", n, v if t[:2] in ("0x", "0X") else f32(v), t)
        if k == "str": s.i += 1; return ("str", n, t)
        if k == "name": s.i += 1; return {"true": ("const", n, True), "false": ("const", n, False), "nil": ("const", n, None)}.get(t, ("name", n, t))
        if s.take("("):
            l = s.exprs(); s.need(")"); return l[0] if len(l) == 1 else ("tuple", n, l)
        if s.take("["):
            l = []
            while not s.at("]"):
                l.append(s.expr())
                if not s.take(","): break
            s.need("]"); return ("list", n, l)
        s.err("expression expected")
def parse(src, path): return Parser(src, path).file()
def walk(x):
    """Every tuple of a body, inner ones too."""
    if isinstance(x, (list, tuple)):
        if isinstance(x, tuple) and x and isinstance(x[0], str): yield x
        for y in x: yield from walk(y)
SLEEPS = ("sleep", "sleep_until", "sleep_until_timeout")
BUILTIN = {"print", "assert", "len", "schema", "is_instance", "allocate", "enum_to_int", "pick_random_count", "event_message", "event_error", "event_warning", "vector4", "range", *SLEEPS}
NATIVE = {"get_outer", "get_activity_option_bool", "get_activity_option_integer", "get_activity_option_string_hash", "get_activity_option_bool_array", "get_activity_option_integer_array", "initialize", "set_activity_complete", "get_current_activity_time", "insertion_point", "is_complete", "d_finalize", "d_restore_from_game_state", "d_on_player_enter", "d_startup", "player_entered", "name", "outer_pointer", "threads", "fields", "slot_bindings"}
class Many(tuple):
    """What a def gives back that returns more than one value."""
class Class:
    """A decl ready to run: fields in order, methods {name: function(self, ..)}, threads {name: (generator function, startup)}."""
    def __init__(s, d): s.decl, s.name, s.kind, s.path, s.base = d, d.name, d.kind, d.path, None; s.fields, s.methods, s.threads, s.members, s.delegates, s.source = list(d.fields), {}, {}, set(), {n for n, _ in d.delegates}, ""
def sleepers(decls, sleepy, many):
    """Adds the names of functions that sleep, or call one that does (they are asked with "yield from"), and of those that give back more than one value. By name alone: a call through a handle does not say whose function it is, so the pack knows the names of all scripts together."""
    calls = {}
    for d in decls:
        for own, n, p, body, st, line in d.methods:
            c = calls.setdefault(f"{own}_{n}_impl" if own else n, set())
            for x in walk(body):
                if x[0] == "call" and (x[2][0] == "name" and x[2][2] in SLEEPS): c.add(None)
                elif x[0] == "call" and x[2][0] in ("name", "attr"): c.add(x[2][-1])
                if x[0] == "return" and len(x[2]) > 1: many.add(f"{own}_{n}_impl" if own else n)
    while l := {n for n, c in calls.items() if n not in sleepy and (None in c or c & sleepy)}: sleepy |= l
class Library:
    """Scripts by name. read(name) -> (text, path) or None; what a script needs is read when it is asked for."""
    def __init__(s, read, env): s.read, s.env, s.decls, s.classes, s.missing, s.sleepy, s.many = read, env, {}, {}, set(), set(), set()
    def add(s, decls):
        for d in decls: s.decls[d.name] = d
    def need(s, names):
        """The decls of these names and everything their members are made of."""
        todo = list(names); new = []
        while todo:
            n = todo.pop()
            if n in s.missing: continue
            d = s.decls.get(n)
            if d is None:
                got = s.read(n)
                if got is None: s.missing.add(n); continue
                s.add(parse(*got)); d = s.decls.get(n)
                if d is None: s.missing.add(n); continue
            if n in s.classes or d in new: continue
            new.append(d); todo += [t.name for f in d.fields for t in s.types(f.type)] + ([d.base] if d.base else [])
        return new
    def types(s, t): yield t; yield from (y for a in t.args if isinstance(a, Type) for y in s.types(a))
    def load(s, names):
        new = s.need(names)
        sleepers(new, s.sleepy, s.many)
        for d in new: s.classes[d.name] = Class(d)
        for d in new: s.classes[d.name].base = s.classes.get(d.base)
        for d in new: Maker(s, s.classes[d.name]).make()
        return s.classes
    def chain(s, c):
        while c: yield c; c = c.base
class Maker:
    """One decl -> Python text -> functions."""
    def __init__(s, lib, c): s.lib, s.c, s.d, s.out = lib, c, c.decl, []
    def make(s):
        d, c, lib = s.d, s.c, s.lib; chain = list(lib.chain(c)); s.members = set(NATIVE)
        for k in chain: x = k.decl; s.members |= {f.name for f in x.fields} | {n for n, *_ in x.threads} | {n for o, n, *_ in x.methods if not o} | {n for n, *_ in x.commands} | {n for n, _ in x.delegates} | {n for _, n in x.implements}
        c.members = s.members; dele = {n for k in chain for n, _ in k.decl.delegates} | {"d_finalize", "d_restore_from_game_state", "d_on_player_enter", "d_startup"}; names = {}
        for i, (own, n, p, body, st, line) in enumerate(d.methods):
            n = f"{own}_{n}_impl" if own else n + "_impl" if n in dele else n; s.function(f"m{i}", p, body, n in lib.sleepy); names[f"m{i}"] = n
        for i, (n, body, up, line) in enumerate(d.threads): s.function(f"t{i}", [], body, True)
        for i, (n, p, body, line) in enumerate(d.commands): s.function(f"c{i}", p, body, False, True); names[f"c{i}"] = n
        s.out.append("def bind_(self):\n    V = self.V"); s.scopes = [{}]; s.lam = 0
        for f in d.fields:
            if f.bind is not None: s.out.append(f"    if not one(C(V[{f.name!r}], 'import_only_bind'{''.join(', ' + s.val(a) for a in f.bind)})): return False")
        if any(n == "user_import" and not o for o, n, *_ in d.methods): s.out.append("    R(C(self, 'user_import'))")
        s.out.append("    return True"); c.source = "\n".join(s.out); g = dict(lib.env); exec(compile(c.source, "<script " + d.path + ">", "exec"), g)
        for k in reversed(chain[1:]): c.methods.update(k.methods); c.threads.update(k.threads)
        c.methods.update({n: g[k] for k, n in names.items()}); c.threads.update({n: (g[f"t{i}"], up) for i, (n, _, up, _) in enumerate(d.threads)}); c.bind = g["bind_"]
        if len(chain) > 1: c.fields = [f for f in chain[1].fields if f.name not in {x.name for x in d.fields}] + c.fields
        for f in c.fields: f.value = s.constant(f)
    def constant(s, f):
        """A field's value before anything ran."""
        e = f.default
        if e is None: return None
        neg = e[0] == "neg"; e = e[2] if neg else e
        if e[0] == "num": return -e[2] if neg else e[2]
        if e[0] == "const": return e[2]
        if e[0] == "str": return fnv(e[2]) if f.type.name == "string_hash" else e[2]
        if e[0] == "attr" and e[2][0] == "name": return s.lib.env["enum"](e[2][2], e[3], s.lib)
        if e[0] in ("tuple", "list"): return s.lib.env["Arr"](s.constant(Field(default=x, type=f.type)) for x in e[2])
        raise BsError("a member's default is a plain value", s.d.path, f.line)
    # -- names of a body: scopes of {script name: python name}
    def function(s, py, params, body, gen, command=False):
        s.scopes, s.n, s.lam, s.gen, s.command = [{}], 0, 0, gen, command; p = [s.fresh(x) for x in params]
        s.out.append(f"def {py}(self{''.join(f', {x}=None' for x in p)}, *_):"); s.out.append("    V = self.V" + ("; A = []" if command else "")); s.block(body, 1)
        if command: s.out.append("    return A")
        if gen: s.out.append("    if 0: yield")
    def fresh(s, n): s.n += 1; s.scopes[-1][n] = p = f"l_{n}_{s.n}"; return p
    def local(s, n):
        for x in reversed(s.scopes):
            if n in x: return x[n]
    def fail(s, line, w): raise BsError(w, s.d.path, line)
    def line(s, d, t): s.out.append("    " * d + t)
    def block(s, body, d):
        s.scopes.append({}); at = len(s.out)
        for x in body: s.statement(x, d)
        if len(s.out) == at: s.line(d, "pass")
        s.scopes.pop()
    def statement(s, x, d):
        k, line = x[:2]
        if s.command:
            if k == "pass": return
            if k != "do" or x[2][2][0] != "name" or s.local(x[2][2][2]): s.fail(line, "a command script body holds atom calls only")
            return s.line(d, f"A.append(({x[2][2][2]!r}, ({''.join(s.val(a) + ', ' for a in x[2][3])})))")
        if k == "do":
            c = x[2]; n = c[2][2] if c[2][0] == "name" and not s.local(c[2][2]) else None
            if n in SLEEPS: return s.sleep(n, c, line, d)
            return s.line(d, s.val(c))
        if k == "set":
            new = [t[2] for t in x[2] if t[0] == "name" and not s.local(t[2]) and not s.member(t[2])]; v = s.val(x[3], many=len(x[2]) > 1)
            if len(x[2]) > 1: s.line(d, f"_m = spread({v}, {len(x[2])})")
            for i, t in enumerate(x[2]):
                val = f"_m[{i}]" if len(x[2]) > 1 else v
                if t[0] == "name": s.line(d, f"{s.fresh(t[2]) if t[2] in new and not s.scopes[-1].get(t[2]) else s.local(t[2]) or f'V[{t[2]!r}]'} = {val}")
                elif t[0] == "attr": s.line(d, f"put({s.val(t[2])}, {t[3]!r}, {val})")
                elif t[0] == "index": s.line(d, f"put({s.val(t[2])}, {s.val(t[3])}, {val})")
                else: s.fail(line, "cannot assign to this expression")
            return
        if k == "local":
            v = s.val(x[3], many=len(x[2]) > 1) if x[3] else None; hidden = {n: s.scopes[-1].pop(n, None) for n in x[2]}; p = [s.fresh(n) for n in x[2]]
            if x[3] and any(e[0] == "name" and e[2] in x[2] for e in walk(x[3])): v = s.val(x[3], many=len(x[2]) > 1); s.line(d, f"{' = '.join(p)} = None")      # Lua: the new name is there already while its value is worked out
            return s.line(d, f"{', '.join(p)} = " + (f"spread({v}, {len(p)})" if len(p) > 1 and v else v or ", ".join(["None"] * len(p))))
        if k == "if":
            for i, (c, b) in enumerate(x[2]): s.line(d, f"{'el' if i else ''}if {s.yes(c)}:"); s.block(b, d + 1)
            if x[3] is not None: s.line(d, "else:"); s.block(x[3], d + 1)
            return
        if k == "while": s.line(d, f"while {s.yes(x[2])}:"); return s.block(x[3], d + 1)
        if k == "for":
            e = x[3]; f = e[2][2] if e[0] == "call" and e[2][0] == "name" and not s.local(e[2][2]) else None
            if f == "range":
                if len(x[2]) != 1 or not 1 <= len(e[3]) <= 2: s.fail(line, "range takes one or two bounds and one loop variable")
                src = f"span({', '.join(s.val(a) for a in ([('num', line, 0)] if len(e[3]) == 1 else []) + e[3])})"
            elif len(x[2]) > 2: s.fail(line, "a collection loop takes one or two variables")
            else: src = f"{'each' if len(x[2]) == 1 else 'pairs'}({s.val(e)})"
            s.scopes.append({}); p = [s.fresh(n) for n in x[2]]; s.line(d, f"for {', '.join(p)} in {src}:"); s.block(x[4], d + 1); s.scopes.pop(); return
        if k == "switch":
            s.n += 1; v = f"_s{s.n}"; s.line(d, f"{v} = {s.val(x[2])}")
            for i, (c, b) in enumerate(x[3]): s.line(d, f"{'el' if i else ''}if eq({v}, {s.val(c)}):"); s.block(b, d + 1)
            if x[4] is not None: s.line(d, "else:" if x[3] else "if 1:"); s.block(x[4], d + 1)
            return
        if k == "return":
            v = [s.val(a) for a in x[2]]; return s.line(d, "return" + (f" {v[0]}" if len(v) == 1 else f" Many(({', '.join(v)}))" if v else ""))
        if k == "break": s.line(d, "break")
    def sleep(s, n, c, line, d):
        a = c[3]
        if n == "sleep":
            if len(a) != 1: s.fail(line, "sleep takes one argument")
            return s.line(d, f'yield ("s", {s.val(a[0])})')
        if not 1 <= len(a) <= 2 or n == "sleep_until_timeout" and len(a) != 2: s.fail(line, f"{n} takes a condition and a {'period' if n == 'sleep_until' else 'timeout'}")
        s.lam += 1; q = s.yes(a[0]); s.lam -= 1; s.line(d, f'yield ("{"u" if n == "sleep_until" else "w"}", lambda: {q}, {s.val(a[1]) if len(a) > 1 else 1}, {text(a[0])!r})')
    # -- expressions
    def member(s, n): return n in s.members
    def yes(s, e):
        """As a Python condition."""
        k = e[0]
        if k == "not": return f"not ({s.yes(e[2])})"
        if k in ("and", "or"): return f"({s.yes(e[2])} {k} {s.yes(e[3])})"
        if k == "cmp": return s.val(e)
        if k == "const": return str(bool(e[2]))
        if k in ("num", "str"): return "True"
        return f"((_t := {s.val(e)}) is not None and _t is not False)"
    def val(s, e, many=False):
        k, line = e[:2]
        if k == "name":
            if (p := s.local(e[2])): return p
            if e[2] == "self": return "self"
            if s.member(e[2]): return f"V[{e[2]!r}]"
            if e[2] in s.lib.env["KNOWN"] or e[2] in s.lib.decls: return f"static({e[2]!r})"
            return f"V[{e[2]!r}]"
        if k in ("num", "const"): return repr(e[2])
        if k == "str": return repr(e[2])
        if k == "attr": return f"G({s.val(e[2])}, {e[3]!r})"
        if k == "index": return f"X({s.val(e[2])}, {s.val(e[3])})"
        if k == "list": return f"Arr(({''.join(s.val(a) + ', ' for a in e[2])}))"
        if k == "not": return f"(not {s.yes(e[2])})"
        if k == "neg": return f"(-{s.val(e[2])})"
        if k == "and": return f"({s.val(e[3])} if {s.yes_t(e[2])} else _t)"
        if k == "or": return f"(_t if {s.yes_t(e[2])} else {s.val(e[3])})"
        if k == "bin" and e[2] == "+": return f"add({s.val(e[3])}, {s.val(e[4])})"      # with a text on either side it joins
        if k == "bin": return f"div({s.val(e[3])}, {s.val(e[4])})" if e[2] == "/" else f"({s.val(e[3])} {e[2]} {s.val(e[4])})"
        if k == "cmp":
            a, b = s.val(e[3]), s.val(e[4])
            if e[2] in ("==", "!="):
                for u, v, o in ((e[3], b, a), (e[4], a, b)):
                    if u == ("const", u[1], None): return f"({v} {'is' if e[2] == '==' else 'is not'} None)"
                return f"({'not ' if e[2] == '!=' else ''}eq({a}, {b}))"
            return f"({a} {e[2]} {b})"
        if k == "tuple": s.fail(line, "a vector literal is only a member default")
        if k == "call": return s.call(e, many)
        s.fail(line, k)
    def yes_t(s, e): return f"((_t := {s.val(e)}) is not None and _t is not False)"
    def call(s, e, many):
        f, a = e[2], "".join(", " + s.val(x) for x in e[3]); n = f[-1] if f[0] in ("attr", "name") else None
        if f[0] == "attr": t = f"C({s.val(f[2])}, {f[3]!r}{a})"
        elif f[0] == "name":
            if (p := s.local(f[2])): t = f"{p}({a[2:]})"
            elif s.member(f[2]): t = f"C(self, {f[2]!r}{a})"
            elif f[2] in s.lib.env["KNOWN"] or f[2] in s.lib.decls: s.fail(e[1], f"{f[2]} is not a function")
            elif f[2] in BUILTIN:
                if f[2] in SLEEPS or f[2] == "range": s.fail(e[1], f"{f[2]} is a statement here")
                return f"must({s.val(e[3][0])}, {text(e[3][0])!r})" if f[2] == "assert" and len(e[3]) == 1 else f"b_{f[2]}({a[2:]})"
            else: t = f"C(self, {f[2]!r}{a})"
        else: t = f"{s.val(f)}({a[2:]})"
        if n in s.lib.sleepy: t = f"((yield from _g) if type(_g := {t}) is GEN else _g)" if s.gen and not s.lam else f"R({t})"
        return t if many or n not in s.lib.many else f"one({t})"
def text(e):
    """An expression in the script's words, for notes."""
    k = e[0]
    if k == "name": return e[2]
    if k == "num": return e[3] if len(e) > 3 else str(e[2])
    if k == "str": return f'"{e[2]}"'
    if k == "const": return {True: "true", False: "false", None: "nil"}[e[2]]
    if k == "attr": return f"{text(e[2])}.{e[3]}"
    if k == "index": return f"{text(e[2])}[{text(e[3])}]"
    if k == "call": return f"{text(e[2])}({', '.join(map(text, e[3]))})"
    if k == "not": return f"not {text(e[2])}"
    if k == "neg": return f"-{text(e[2])}"
    if k in ("and", "or"): return f"{text(e[2])} {k} {text(e[3])}"
    if k in ("bin", "cmp"): return f"{text(e[3])} {e[2]} {text(e[4])}"
    return "[" + ", ".join(map(text, e[2])) + "]"
