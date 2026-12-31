# SPDX-License-Identifier: GPL-2.0-or-later
"""Which numbers there are. Everybody in a party has one: it is the last part of their address (127.0.0.N), and their account is counted from it. This is the only place where they are written down; server/near.py, tools/bridge.py, party.py, crew.py, main.py and mac/relay.py read it here.
Until 31 Dec 2026 a star had room for ten people, 7 to 11 and 26 to 30, and the eleventh was turned away. 12 to 19 were kept for test copies only, everything from 32 on was refused by the line (tools/bridge.py, SPEAKS 3 now: an older copy is told to start again and updates itself)."""
STAR = 31      # a host without a game (mac/host.py)
EACH = 11      # bots one PC brings at most: with one person a full match of six against six
BOTS = (*range(2, 7), *range(20, 26), *range(64, 97))      # four PCs full of them. More: raise the 97, up to 128; shim/src/teams.rs takes everybody from 64 on for a bot
CARRIED = 11      # so many bots a star deals out altogether, the first ones of BOTS. Another number: bots.txt in the star's own folder, read at its start (mac/host.py), up to all 44. More only after a measurement: with 33 stand-ins on one PC the answers took seconds when a search began (tools/herdtest.py, 31 Dec 2026)
OLD = (*range(7, 12), *range(26, 32))      # people, as every version knows them; a new installation wishes for one of these, the star gives another where that is taken
PEOPLE = (*OLD, *range(32, 64), *range(12, 20))      # in the order in which a star gives them away: 12 to 19 last, tests on the mini use them while nobody is there (tools/farm.py)
LIGHT = range(128, 255)      # kept free for bots without a game
MOST = 254      # no number is ever above this
