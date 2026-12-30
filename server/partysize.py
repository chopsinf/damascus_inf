# SPDX-License-Identifier: GPL-2.0-or-later
"""How many people an activity allows: data/partysize.tsv, out of the game's own definitions (tools/partysize.py). Used for story, strikes, raids and patrol only; Crucible, Tower and orbit never ask.
The first gate is the game's own: before a start the leader's console compares its fireteam with this record (exe+704150: too many is start status 9, too few 8) and orbit ends the attempt with reason 280, error.fireteam_size_requirment_failed. shim/src/director.rs (solo) sees to it for SOLO.
The second is here: whoever comes to the host although it is full gets a join result other than 0, which the console takes as "rejected host join" (exe+311e6f). Its seven numbers have no names in this build; which one Bungie used for "full" is not known, 1 is sent."""
import os
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "partysize.tsv"); BOOK = {}
# A Guardian Rises and its last film. The game's data say 1 to 3, as for all 158 story missions. The user, who played it: for one person only (28 Dec 2026). So this is their word and not a number read from the game.
SOLO = {int(x) for x in os.environ.get("D1_SOLO", "164,165").split(",") if x.isdigit() and int(x)}
def of(i):
    """(fewest, largest fireteam, most players), or None for a number the game does not have."""
    if not BOOK:
        with open(FILE, encoding="utf-8") as f: BOOK.update({int(a): (int(b), int(c), int(d)) for a, b, c, d in (l.split() for l in f if l[0].isdigit())})
    return (1, 1, 1) if i in SOLO else BOOK.get(i)
def full(i, seats, who):
    """Is there no room for this account? Its own older connection does not count."""
    n = of(i); return bool(n) and len({bytes(h.join[0x20:0x28]) for h in seats.values() if h.join} - {who}) >= n[2]
