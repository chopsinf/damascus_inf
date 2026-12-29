# SPDX-License-Identifier: GPL-2.0-or-later
"""Carries the match packets of the test players on a Mac. Wine puts every UDP socket on a loopback address other than 127.0.0.1 onto all addresses at once (server/sock.c bind_to_interface), so there port 1200 can be had once and not by eleven copies.
So here is the real 127.0.0.N:1200 of every one of them, and their games (shim/src/net.rs, D1_RELAY=BASE) sit on 127.0.0.1:BASE+N and talk to 127.0.0.1:BASE. Between the two every packet has six bytes in front, the other side's address and port; outside it is as ever, and the bridge and the other players notice nothing. Between themselves the games need nobody.
relay.py BASE NUMBERS (2,3,4)      ends when its input ends. mac/crew_mac.py starts it"""
import os, select, socket, sys, threading
GAME = 1200; NET = os.environ.get('D1_NET', '0'); BOTS = (*range(2, 7), *range(20, 26)); BIG = 1 << 20
def udp(a):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, BIG); s.bind(a); s.setblocking(False); return s
    except OSError: s.close(); raise
def front(a): return socket.inet_aton(a[0]) + a[1].to_bytes(2, 'big')
def told(b):
    """(the other side, packet), or None for anything that is not on this computer."""
    return ((socket.inet_ntoa(b[:4]), int.from_bytes(b[4:6], 'big')), b[6:]) if len(b) >= 6 and b[0] == 127 and b[4:6] != b'\0\0' else None
class Relay:
    def __init__(s, base, bots):
        assert all(n in BOTS for n in bots), 'only for test players'; s.base = base; s.gate = udp(('127.0.0.1', base)); s.out = {}; s.count = [0, 0]
        try:
            for n in bots: s.out[n] = udp((f'127.0.{NET}.{n}', GAME))
        except OSError: s.close(); raise
        s.who = {x: ('127.0.0.1', base + n) for n, x in s.out.items()}
    def turn(s, wait=1.0):
        for x in select.select([s.gate, *s.who], [], [], wait)[0]:
            for _ in range(64):      # not one of them for ever
                try: b, a = x.recvfrom(65535)
                except BlockingIOError: break
                except OSError: continue      # Windows says here that nobody took the last one
                try:
                    if x is not s.gate: s.gate.sendto(front(a) + b, s.who[x]); s.count[1] += 1
                    elif a[0] == '127.0.0.1' and (o := s.out.get(a[1] - s.base)) and (t := told(b)): o.sendto(t[1], t[0]); s.count[0] += 1
                except OSError: pass      # full, or nobody there: a lost packet, as the game knows them
    def close(s): [x.close() for x in (s.gate, *s.out.values())]
def main():
    r = Relay(int(sys.argv[1]), [int(x) for x in sys.argv[2].split(',')]); threading.Thread(target=lambda: (sys.stdin.buffer.read(), os._exit(0)), daemon=True).start(); print('ready', flush=True)
    while True: r.turn()
if __name__ == '__main__': main()
