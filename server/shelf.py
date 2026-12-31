# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounties that cannot be finished here are not offered (D1_SHELF): the list is data/uncounted.tsv, and nothing else decides it.
The game fills the board by itself: from each kind of card it draws a fixed number for the day, out of the clock and the vendor's own number (read in the program of our build, exe+104FAC0: 3, 2 and 1 for the Vanguard, 6 for the Crucible, 6 for the SIVA strikes). It draws first and looks afterwards whether a card may be shown, so a card that is hidden leaves its place empty: it draws no other, and we add none.
What hides a card is its own flag, the one that says "handed in, until the shelf is new" (jobs.json "gone"). Only the game is told: what somebody carries, has done or has handed in stays as it is."""
import os
import objects
ON = os.environ.get("D1_SHELF") == "1"; FILE = os.path.join(objects.HERE, "data", "uncounted.tsv")
def cards():
    """{card: what is missing}"""
    def read():
        with open(FILE, encoding="utf-8") as f: return {int(r[0]): r[2] for r in (l.rstrip("\n").split("\t") for l in f if l[:1].isdigit()) if len(r) < 4 or os.environ.get(r[3]) != "1"}
    if not (ON and objects.ESTATE): return {}
    try: return objects.once(FILE, read)
    except (OSError, ValueError, IndexError): return {}
def flags():
    """The flags that hide them."""
    import jobs
    l = cards(); b = jobs.book(); return [int(b["gone"][k]) for k, c in b["sales"].items() if c in l and k in b["gone"]] if l else []
