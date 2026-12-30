# SPDX-License-Identifier: GPL-2.0-or-later
"""What the bots write to their team, and what they make of what is written to them (text chat, server/chat.py). It goes from the bot's head to its server; its hands do not stop for it.
Only what the bot itself saw, felt or is about to do is said. Words of a person in the team are orders: ORDERS. The bots of one head already know what each other saw (player.py Side), so between them this changes nothing; it is for the person, and from the person."""
import os, random, re, threading, time, urllib.parse, urllib.request
NET = f"127.0.{os.environ.get('D1_NET', '0')}."
ORDERS = [("revive", r"\b(rez|res|revive|pick me|get me up|help me up|need a (rez|res))\b"), ("heavy", r"\bheavy\b"), ("back", r"\b(back up|fall back|get back|back off|retreat|run|get out)\b"), ("hold", r"\b(hold|wait|stay|camp|chill|slow)\b"), ("follow", r"\b(follow|on me|with me|to me|come here|come to|group up|stick|regroup|help)\b"), ("push", r"\b(push|go|rush|attack|in|move)\b")]
LASTS = dict(revive=20, heavy=40, hold=15, follow=30, push=15, back=8); YES = dict(revive=("omw", "coming", "got you"), heavy=("getting heavy", "on heavy"), hold=("holding", "ok waiting", "ok"), follow=("on you", "ok coming", "behind you"), push=("pushing", "going in", "lets go"), back=("backing up", "ok back"))
SAY = dict(seen=("{many} {where}", "enemy {where}", "{where}", "contact {where}", "watch {where}"), weak=("hes one", "one shot {where}", "weak {where}", "hes weak", "one shot"), down=("im down, hes {where}", "he got me, {where}", "down", "dead", "im dead", "he got me", "watch {where}"), rez=("got your rez", "going for the rez", "rezzing"), heavy=("getting heavy", "heavy is mine", "grabbing heavy", "im on heavy"), super_=("super ready", "got super", "super up", "i have super"), alone=("last one", "just me"), won=("nice", "gg", "good round"))
EVERY = dict(seen=9, weak=6, down=5, rez=8, heavy=20, super_=60, alone=30, won=10)
TALKS = (None, None, None, 60, 45, 25, 15)      # how a bot is in one match: seconds between two things it says of itself, None: it says nothing (it still answers a person). Drawn anew for every match
AGAIN, SAME = 45, 40      # seconds until a place is named again, and until the same words come again
def order(text):
    t = text.lower().replace("'", "")
    return None if re.search(r"\b(dont|no|not|never|stop)\b", t) else next((k for k, r in ORDERS if re.search(r, t)), None)
class Words:
    """The voice of one team's bots, and their ear. One for each team and head."""
    def __init__(s, rng=random): s.r = rng; s.last = {}; s.any = -9; s.read = {}; s.told = {}; s.match = None; s.by = {}; s.named = {}; s.texts = {}
    def talks(s, n): return 0 if s.match is None else random.Random(f"{s.match} {n}").choice(TALKS)
    def say(s, n, kind, now, **k):
        """Bot n says something of this kind, if nobody of the team just did."""
        if now - s.last.get(kind, -99) < EVERY.get(kind, 5) or now - s.any < 1.6: return False
        gap = s.talks(n); at = k.get("where", "x")
        if gap is None or now - s.by.get(n, -99) < gap: return False
        if at and now - s.named.get(at, -99) < AGAIN: at = ""      # the team has just been told of that place
        l = [t for x in SAY[kind] if at or "{where}" not in x for t in [x.format(**{"many": "one", "where": "here", **k})] if now - s.texts.get(t, -99) >= SAME]
        if not l: return False
        t = s.r.choice(l); s.last[kind] = s.any = s.by[n] = s.texts[t] = now
        if k.get("where") and k["where"] in t: s.named[k["where"]] = now
        s.write(n, t); return True
    def write(s, n, text, scope="team"):
        def go():
            try: urllib.request.urlopen(f"http://{NET}{n}:8090/local/say?{scope}:{urllib.parse.quote(text)}", timeout=2).read()
            except Exception: pass
        threading.Thread(target=go, daemon=True).start()
    def listen(s, n, f, now):
        """New lines at bot n (user N/chat.txt) that a team mate wrote. -> [(name, order or None, text)]; what was there before the first look does not count."""
        try: t = os.stat(f); t = t.st_mtime_ns, t.st_size      # the time alone is not enough: two lines within one tick of the clock have the same (seen on GitHub's machine, 29 Dec 2026)
        except OSError: s.read.setdefault(n, (0, 0)); return []
        if n in s.read and s.read[n][0] == t: return []
        try:
            with open(f, encoding="utf-8") as h: l = [x.split("\t") for x in h.read().splitlines()]
        except (OSError, UnicodeDecodeError): return []
        l = [x for x in l if len(x) == 6 and x[0].isdigit()]; was = s.read.get(n); s.read[n] = (t, max((int(x[0]) for x in l), default=0)); was = was and (was if s.read[n][1] >= was[1] else (0, 0))      # the server began anew
        return [(x[4], order(x[5]), x[5]) for x in l if was and int(x[0]) > was[1] and x[3] == "mate" and time.time() * 1000 - int(x[1]) < 8000]
