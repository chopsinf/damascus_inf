# SPDX-License-Identifier: GPL-2.0-or-later
"""refund.py: messages 903 (give something to a vendor) and 905 (return what was bought) (D1_SOCIAL=1 with D1_ESTATE=1). Layouts and the rule after Project Tiger, docs/state/vendors.md (GPL-2.0-or-later): what was paid is written down when it is paid, for today's price cannot say it; a return takes the thing and gives back just that, once.
When it may still be returned is for the game to say: it shows the button or not, and no number for it is known here. An engram given to a Cryptarch is a 903 too (engrams.py)."""
import os, struct
import objects
THINGS = objects.THING
def on(): return os.environ.get("D1_SOCIAL") == "1" and objects.ESTATE
def note(player, h, costs):
    if not on(): return
    import career
    l = career.of(player).setdefault("bought", {}); have = {*player.has(), *player.vault, *player.post()}
    for k in [k for k in l if int(k) not in have]: del l[k]      # what is gone cannot come back under the same number
    l[str(h)] = [[c, n] for c, n in costs.items()]
def asked(player, n, b):
    import schema
    m = schema.decode(0x80801734 if n == 903 else 0x80801E76, b)[0]; i, c = struct.unpack_from("<Q", m, 8)[0], struct.unpack_from("<H", m, 16)[0]
    return back(player, i, c if not i else None)
def back(player, i, c=None):
    """The thing with this id goes back. -> what to say; ValueError with the reason, and then nothing has changed."""
    import career
    with player.lock:
        if not i: raise ValueError(f"a stack ({c}): what was paid for one is not kept")
        if z := __import__("engrams").given(player, i): return z
        h = objects.by_id(i); l = career.of(player).setdefault("bought", {})
        if h is None or h not in player.has(): raise ValueError(f"no item {i:x} on this character")
        if (p := l.get(str(h))) is None: raise ValueError(f"{objects.called(h)} was not bought from a vendor")
        if h in player.gear.values(): raise ValueError(f"{objects.called(h)} is worn")
        if player.marks().get(f"{i:x}", 0) & 1: raise ValueError(f"{objects.called(h)} is locked")
        full = [c for c, n in p if (a := career.amount(player, c)) is not None and a + n > career.most(c)]
        if full: raise ValueError(f"no room for what was paid: {objects.called(full[0])}")
        name = objects.called(h); player.part(h); objects.LIGHTS.pop(h, None); objects.EARNED.pop(h, None); del l[str(h)]; [career.add(player, c, n) for c, n in p]; [player.tell(c, 8) for c, _ in p]; player.save(); return f"{name}, and back came {', '.join(f'{n} of {objects.called(c)}' for c, n in p) or 'nothing, it was free'}"
