# SPDX-License-Identifier: GPL-2.0-or-later
"""What lies about in the worlds and what it gives: plants and ore, chests, and the five golden chests of each of the four old worlds.
  a plant or ore: one of its material. Recorded on the real servers (Ad Astra, lovingly, Jim: captures/ps3/traffic/20260911-192704, a stack of Spinmetal goes from 13 to 14), one harvest, so nobody knows whether it was ever more. In the same recording the place is switched off 61.6 s after that and another one on after 251.0 s (openworld.py).
  what a console tells when it is taken: out of the player's own packages (tools/pickups.py); all plants of a world have the same number
  a chest: now and then an engram, by the table of engrams.py (Project Tiger's number). Otherwise NOTHING yet. No recording has one, and both other projects say of their amounts that they made them up. D1_PATROL_CHEST=MATERIAL[,GLIMMER] sets a number.
  a golden chest: once for each character. The order of the prizes is always the same, whichever is opened first: a player's guide, matched with the game's items by Ad Astra (gold_chest_rewards.json; its notes say where guides disagree). The flag that takes the chest out of the world afterwards: Project Tiger, gold-chest-discoveries.tsv.
Whoever runs the place tells the server of the player it concerns (mission.hear), and that one writes it down."""
import base64, json, os, random, struct, threading, time
PLANT = {0xDE9CB611: 1594, 0x62258C96: 1593, 0x1E12E2E3: 1591, 0x94A0CCCA: 1592, 0xC85133B0: 4550}      # Spinmetal, Helium Filaments, Spirit Bloom, Relic Iron, Wormspore
CHEST = {0x7C4067D2, 0xE0B355E5, 0x567F0BAD, 0x9C385120, 0xA618CA58}
HERE = {"patrol_deltas_com01": 1594, "patrol_accel_com01": 1593, "patrol_shat_com01": 1591, "patrol_plains_com01": 1592, "hiveship_patrols_1": 4550, "plaguelands_patrol": 1594}
RARE = 1979      # an Encrypted Engram (engrams.py); without the table of the engrams it comes opened
# what the console tells -> where the character's flag is; then the five prizes: Titan, Hunter, Warlock (or one for all), or (what, how many)
GOLD = [({0x72079A33: 276, 0x72079A32: 277, 0x72079A31: 278, 0x72079A30: 279, 0x72079A37: 280}, [(224, 36, 412), 2031, (320, 132, 508), 2285, (3537, 3534, 3540)]),
        ({0x3FF08B9E: 281, 0x3FF08B9F: 282, 0x3FF08B9C: 283, 0x3FF08B9D: 284, 0x3FF08B9A: 285}, [2289, RARE, (291, 103, 479), [872, 1], 2253]),
        ({0x9D3626DA: 286, 0x9D3626DB: 287, 0x9D3626D8: 288, 0x9D3626D9: 289, 0x9D3626DE: 290}, [2294, 1581, (341, 153, 529), (282, 94, 470), (278, 90, 466)]),
        ({0x6AD105A4: 291, 0x6AD105A5: 292, 0x6AD105A6: 293, 0x6AD105A7: 294, 0x6AD105A0: 295}, [2278, [714, 2], (272, 90, 460), 2272, (285, 84, 473)])]
GOLDEN = {t: (at, l) for at, l in GOLD for t in at}
COUNT, TOLD = [0], set()
def chest():
    """(material, Glimmer) or None"""
    try: l = [int(x) for x in os.environ.get("D1_PATROL_CHEST", "").split(",")]
    except ValueError: return None
    return (*l, 0)[:2] if 0 < len(l) < 3 and all(0 <= x < 1000 for x in l) and any(l) else None
def picked(b):
    """What somebody took up from the ground or out of a chest (layout 0x80800CB6): (who, the thing's number, where), or None. By bits, for the reference in it has no length in the tables: 25 bits in every report Ad Astra (lovingly, Jim) has, collectible_incident.go, 588 bits in all."""
    if len(b) != 74 or b[-1] & 15: return None
    n = int.from_bytes(b, "big") >> 4; at = lambda a, w: n >> 588 - a - w & (1 << w) - 1; p = struct.unpack("<3f", struct.pack("<3I", *(at(460 + 32 * i, 32) for i in range(3))))
    return (at(225, 64).to_bytes(8, "big"), at(428, 32), p) if all(abs(x) < 1e5 for x in p) else None
def whose(place, who, n):
    """The seat of whom an event names; n, who told it, if it is nobody here."""
    return next((i for i, h in place.seats.items() if who in (bytes(h.join[0x28:0x30]), bytes(h.join[0x28:0x30][::-1]))), n)
def heard(place, host, m):
    """Any activity against the game's enemies: a golden chest is no matter of the patrols alone."""
    x = picked(bytes(m[0xD8:0xD8 + struct.unpack_from("<I", m, 0xD4)[0]]))
    if x and x[1] in GOLDEN: n = whose(place, x[0], host.seat); place.log(f"   FOUND: seat {n} opened a golden chest, {x[1]:08x} at {[round(a) for a in x[2]]}"); tell(place, n, x[1])
def tell(place, n, token):
    """To each player's own server; it knows by the name in it whether it is meant."""
    import mission, near
    COUNT[0] += 1; h = place.seats.get(n)
    if not h: return
    q = base64.urlsafe_b64encode(json.dumps(dict(what="found", act=getattr(place, "index", 0) or 8, item=token, world=str(getattr(place, "world", "")), id=f"{near.ME}-{place.start:.0f}-f{COUNT[0]}", who=[h.join[0x20:0x28][::-1].hex()])).encode()).decode()
    threading.Thread(target=lambda: (mission.hear(q, place.log), list(near.others(f"mission?{q}"))), daemon=True).start()
def got(t, token, world, i, log, r=random):
    """t: one's own game. Once for each number."""
    import career, objects
    p = t.player
    if i in TOLD or not p.slots or not objects.ESTATE: return
    TOLD.add(i)
    with p.lock:
        said = golden(p, token, r) if token in GOLDEN else plain(p, token, world)
        if said: p.save()
        went = token in PLANT and "node" or (token in CHEST or token in GOLDEN) and "chest"; went = bool(went) and __import__("prey").did(p, went, world, log)      # bounties that ask for it; a chest counts also where it holds nothing
    if said or went: t.dress("with something found"); said and log(f"   FOUND: {said}")
def stack(p, c, n):
    import career
    k = career.add(p, c, n)
    if k: p.tell(c, 3)
    return k
def plain(p, token, world):
    if token in PLANT: l = [(PLANT[token], 1)]
    elif token in CHEST and (x := chest()): l = [(HERE.get(world), x[0]), (869, x[1])]
    elif token in CHEST: l = []
    else: return None
    more = __import__("engrams").found(p, "chest", random.Random()) if token in CHEST else None; return ", ".join([*(f"{k} of {c}" for c, n in l if c and n and (k := stack(p, c, n))), *filter(None, [more])])
def golden(p, token, r):
    import career, objects
    at, l = GOLDEN[token]; have = career.of(p).setdefault("golden", [])
    if at[token] in have: return None
    x = l[sum(a in have for a in at.values())]; x = x[p.look.cls] if isinstance(x, tuple) else x
    if isinstance(x, list): done = stack(p, *x); said = f"{done} of {x[0]}"
    else:
        if x == RARE and (e := __import__("engrams")).on():
            try: said = e.hand(p, RARE, r)
            except ValueError: return None      # no room: the chest is there again the next time
            have.append(at[token]); return f"golden chest {sum(a in have for a in at.values())} of 5: {said}"
        if x == RARE:
            t = objects.item_table(); have_ = p.all_kinds(); q = sorted(c for c, i in objects.book().items() if i.get("rarity") == "rare" and i.get("shown") and t.get(c, {}).get("place") == 6 and c not in have_ and objects.offered(i, p.cls())); x = r.choice(q) if q else 0
        done = x and career.won(p, x, r); said = objects.called(x) if x else ""
    if not done: return None      # no room: the chest is there again the next time
    have.append(at[token]); return f"golden chest {sum(a in have for a in at.values())} of 5: {said}"
def places(p):
    """Where the flags of those stand that this character has opened: the game itself leaves them out then."""
    import career
    return set(career.of(p).get("golden", ())) if p.slots else set()
