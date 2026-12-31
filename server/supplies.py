# SPDX-License-Identifier: GPL-2.0-or-later
"""supplies.py: what the Enclave gives on any day (the user, 30 Dec 2026: to test Trials and the Lighthouse in the week without touching the calendar): a Trials Passage, Passage Coins, the ammo syntheses, and one at a time a Spark of Light and a Subclass Boost, which the player uses himself in the Tower (uses.boost). Ours, no vendor of the game sells it like this.
Brother Vance, his days and his prices stay as they are (career.sale). A card from here is the same as his: nine wins, three losses, boons for coins before its first match."""
import career, objects, uses
def state(player):
    """none, new, begun, flawless or over."""
    k = career.of(player)
    if not career.held(player): return "none"
    if career.flawless(k): return "flawless"
    if k["wins"] >= career.FULL or k["losses"] >= career.END: return "over"
    return "begun" if k["played"] or k["wins"] or k["losses"] or "1" in k["boons"] else "new"
def told(player):
    """supplies.txt for the page: the card, the coins, then the stacks: number, name, how many, how many at most; and "first" while A Guardian Rises is before this character: until then the game lets nobody into the Tower."""
    if not objects.ESTATE or not player.slots: return ""
    with player.lock:
        k = career.of(player); l = [("card", state(player), k["wins"], k["losses"], k["boons"], int(busy(player))), ("coins", k["coins"], career.PURSE)]
        return "".join("\t".join(map(str, x)) + "\n" for x in l + [("stack", c, uses.named(c), career.amount(player, c), career.most(c)) for c in (*uses.SYNTHS, uses.SPARK, uses.BOOST) if c in objects.facts()[0]] + [("first", 1)] * (player.novice() and 130 not in __import__("story").gone(player)))
def busy(player): return player.track not in (None, 0xFFFF)      # in a match or a mission: a card changed now would take the wrong result
def card(player, sure=False):
    """A new Passage. What has something on it goes only when asked for twice."""
    with player.lock:
        s = state(player); k = career.of(player)
        if s == "new": raise ValueError("you hold a new Passage already")
        if busy(player): raise ValueError("not during a match or a mission")
        if s in ("begun", "flawless") and not sure: raise ValueError(f"your Passage has {k['wins']} wins and {k['losses']} losses: choose again to replace it")
        career.discard(player); player.tell(career.ID, 8); player.save(); return "a new Trials Passage"
def coins(player):
    """As many as a character begins with: three boons."""
    with player.lock:
        n = career.PURSE - career.of(player)["coins"]
        if n <= 0: raise ValueError(f"you have {career.of(player)['coins']} Passage Coins, enough for all three boons")
        career.add(player, career.COIN, n); player.tell(career.COIN, 8); player.save(); return f"{n} Passage Coins"
def stock(player, c):
    """A stack filled up to what the game allows."""
    one = c in (uses.SPARK, uses.BOOST)
    if c not in uses.SYNTHS and not one: raise ValueError("that is not given out here")
    if c not in objects.facts()[0]: raise ValueError("the list of items is not made yet")
    with player.lock:
        top = career.most(c); n = top - (career.amount(player, c) or 0)
        if n <= 0: raise ValueError(f"no more than {top} of {uses.named(c)}")
        if one:
            if why := uses.pointless(player, c): raise ValueError(why)
            n = 1
        if not career.add(player, c, n): raise ValueError("no room in the inventory")
        player.tell(c, 8); player.save(); return f"{n} of {uses.named(c)}"
def order(player, x):
    """The rest of a line of closet.txt after "supply": card | card new | coins | stack ITEM"""
    if not objects.ESTATE: raise ValueError("only with things of one's own (D1_ESTATE)")
    if not player.slots: raise ValueError("no character yet")
    a = x.split()
    if a[:1] == ["card"]: return card(player, a[1:] == ["new"])
    if a == ["coins"]: return coins(player)
    if len(a) == 2 and a[0] == "stack": return stock(player, int(a[1]))
    raise ValueError(f"unknown order {x}")
