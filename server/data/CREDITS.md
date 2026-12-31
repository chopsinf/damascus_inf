# Credits

This project stands on other people's work. First of all: **Project Tiger**, the **Destiny 1 Preservation Project**, **Project Infinity**, and **Ad Astra**. This page says what comes from whom. First the program, then the files in this folder one by one.

## The program

- **Project Tiger** and the Destiny 1 Preservation Project by aknumbers (GPL-2.0-or-later): the formats and messages of the game's services, and many solutions, rewritten here with changes and named in a comment beside the code. Among them the pictures between the world's steps, the rules for frame rates, recoil and the mouse, the Tower, bounties, the flow of a match, and the team play of the bots.
- **d1native**, from Project Tiger's `native/` folder (GPL-2.0-or-later): the translator of the console's shaders, `app/source/shim/gcn`. Its own credits are in `CREDITS-d1native.md` there. Changed here since 23 December 2026: `gcn_translate.c`, `gcn_translate.h`, `gcn.c`, `spirv.h`; `rect_gs.c` is one function taken out of its `draw.c`; `gcn.h` and `spirv.c` are unchanged. `shim/src/vk.rs` follows the structure of `draw.c`, rewritten in Rust.
- **shadPS4** (GPL-2.0-or-later, Copyright shadPS4 Emulator Project): d1native and Project Tiger build on it.
- **ash** (MIT or Apache-2.0, Maik Klein and contributors): Vulkan for Rust, unchanged, with both licence texts in `app/source/shim/vendor/ash`.
- **tiger-pkg** (v4nguard) and the package notes that Project Tiger names: the layout of the game's package files.
- **AMD**: the public manual "Sea Islands Series Instruction Set Architecture".
- **Python** (Python Software Foundation) and **OpenSSL** (The OpenSSL Project Authors, Apache License 2.0): `app/python`, licence texts in `LICENSE.txt` there. `vcruntime140.dll` and `vcruntime140_1.dll` are Microsoft's.

Destiny, its name, code, texts, pictures and sounds belong to Bungie. This project is not affiliated with Bungie, Microsoft or Sony. If your work is in here and not named, or named wrongly, please tell us: it will be put right.

## The files in this folder

`profile-titan.bin` is `ps4/fixtures/56578/characters/profile-tutorial-t.bin` from the Project Tiger source (Destiny 1
Preservation Project, GPL-2.0-or-later), unchanged: a new Titan's profile, encoded for build 56578.
`f2t1-d100000000000501.bin` (level, light, emblem of the name plate) is from `rosters-f0-tutorial` of the same project, unchanged.
`f0t1-d100000000000501.bin` (how the character looks to others: gear and abilities) is from the same folder, unchanged on disk; the chosen look is written in when served.
`items/` is `characters/inventory-tutorial` of the same project, unchanged: the items the new Titan's profile refers to.

The files are now in two sets. `unarmed/` holds the ones described above. `geared/` holds the same Titan with three weapons, from the same
project, unchanged: `profile-geared-385-director-c.bin` (here `profile-titan.bin`), `rosters-f0-geared/` and `inventory/`.

`items.tsv` is made from `fixtures/56578/items/item-art-arrangement.tsv` and `item-default-dyes.tsv` of the same project (GPL-2.0-or-later).

`matchmaking.json` is `fixtures/56578/matchmaking/configurations.json` of the same project, unchanged: configurations the live service once sent.

`schemas.tsv` and `fields.tsv` (from `fixtures/56578/rtti`) and `activities.tsv`, `worlds.tsv`, `slice-sets.tsv` and `bundles.tsv` (from `fixtures/56578/worlds`) are also that project's, unchanged: the layouts of the game's structures, and which map each activity uses.
- `locked-dyes.tsv`: from the reference project (GPL-2.0-or-later), item-locked-dyes.tsv.

## Mission scripts (28 Dec 2026)
- `scripts.zip`: the BungieScript files of Project Tiger (Destiny 1 Preservation Project), `packs-authored/bungiescript`, text unchanged, packed by `tools/packscripts.py`. Its `overlay` folder is GPL-2.0-or-later; the base scripts beside it are by craftycodie / Blam Network (MIT).
- `server/script/lang.py`: after `server/crates/d1-bungiescript/src/bs` (GPL-2.0-or-later), itself after bullshcript by Blam Network (MIT); rewritten in Python.
- `server/script/host.py`, `server/script/verbs.py`: after `server/crates/d1-bungiescript/src/host` and `src/hks/scheduler.rs` (GPL-2.0-or-later); rewritten in Python.
- `server/script/sink.py`, `server/script/films.py`, `server/script/__init__.py`: after `server/crates/d1-activity-host/src/script_host` (`sink.rs`, `instance.rs`, `mod.rs`), `raid_runtime.rs`, `lua/convert.rs` and `d1-activity/src/objective_body.rs` (GPL-2.0-or-later); rewritten in Python.
- `tools/scriptdata.py`: the places of the fields after that project's `bs_bundles.rs` and `sensor_type4_derive.rs` (GPL-2.0-or-later). What it writes comes from the player's own game packages and is in no release.
- `itemfacts.tsv`, `shop.tsv`, `flags.tsv`, `newborn.json`: numbers read out of the game's own packages by `tools/itemfacts.py`, `tools/shop.py`, `tools/newborn.py`; the places of the fields after Project Tiger (docs/state/vendors.md, grants-and-entitlements.md, native-gear-extract.rs, GPL-2.0-or-later).
- `collected.tsv`: which flags stand for a found emblem, shader, ship, sparrow, horn or emote, from Project Tiger's server/config/collection-flags.tsv (GPL-2.0-or-later), checked against the packages (`tools/collections_.py`).
- `pve/plans.json`: where each story mission, strike, patrol and raid begins, from Project Tiger's activity-insertions-0129.tsv (GPL-2.0-or-later); `pve/retail.json`: its public_areas.rs; the other files in `pve/` are made from the game's own packages by tools/pvedata.py.
- `partysize.tsv`: how many people an activity allows, made from the game's own packages by tools/partysize.py; checked against Project Tiger's fixtures/56578/activities/catalog.json (GPL-2.0-or-later).
- `missions.tsv`, `events.tsv`: which flag says that a mission is done and which that it is next, which step of a quest waits for which mission: after Project Tiger's docs/catalogs/story-completion-effects.tsv, activity-completion-effects.tsv and quest-objective-events.tsv (GPL-2.0-or-later; `tools/newborn.py`, `tools/questevents.py`).
- `mission/*.json` and `jobs-more*.json`: the steps of story missions, and the bounties and quests of the other vendors, after Project Tiger (GPL-2.0-or-later; `tools/missiondata.py`, `tools/jobs.py`). Which of these tables may go along in a release, and only when the missions do, stands in `tools/checkzip.py` (WITH).
- `newborn-base.json`: which mission opens which (server/config/story-chain.tsv, docs/catalogs/story-completion-effects.tsv) and what a mission is worth in experience (server/config/xp-rules.yaml, measured on the real servers), from Project Tiger (GPL-2.0-or-later); the order after the game's own questlines. `tools/newborn.py` adds the rest from the player's own packages.
- `firstclear.tsv`: what a mission gave the first time, as Project Tiger saw it in recordings of the real servers: its server/config/story-rewards.yaml (GPL-2.0-or-later; `tools/firstclear.py`).
- `queststeps.tsv`: what a step of a quest gives in experience, from Project Tiger's server/config/quest-step-xp.tsv (GPL-2.0-or-later); where recordings of the real servers show a step (Ad Astra; lovingly, Jim), their amount.
- `gearxp.json` is read out of the game's own packages on the player's PC (tools/gearxp.py). That gear begins with nothing earned, what it gets for enemies, bounties and Motes, and that a node's price stands in its step: Project Tiger (GPL-2.0-or-later) and recordings of the real servers of July 2026 (Ad Astra; lovingly, Jim).
- `killxp.tsv`: what each enemy is worth in experience, from Project Tiger's server/config/xp-rules.yaml (GPL-2.0-or-later), measured in retail by one of its players; which amounts recordings of the real servers show too (Ad Astra; lovingly, Jim) stands in the file. `killunits.tsv` is read out of the game's own packages by `tools/killunits.py`, after the same project's incident_defs.rs.
- killtags.tsv (made on each PC by tools/killtags.py), server/prey.py: which event of a kill names the race, the gun or the ability, and that only one's own kills count: Project Tiger (d1-oracle incident_defs.rs, d1-state bounty.rs), GPL-2.0-or-later.
- `engram-base.json` and `engram-drops.tsv`: what an engram can hold and how often there is one. Both stood on Bungie's servers; these are Project Tiger's reconstruction and its own numbers (server/config/economy/engram-pools.json and loot-policy.json, GPL-2.0-or-later; the last year's items picked by the sources in Bungie's own manifest). `engrams.tsv` and `killranks.tsv` are made from the player's own packages (`tools/engramdata.py`, `tools/killranks.py`, after that project's economy_tables.rs and incident_defs.rs), and the way a drop comes into the world is its find too (d1-state/src/loot.rs).
- `missions.tsv` and `payouts.tsv` are made from the player's own packages by `tools/missionbook.py`; the flags agree with Project Tiger's tables in all 159 rows that project has.

The base scripts are "Fukugen Daihon" by craftycodie, Blam Network (github.com/Blam-Network/tiger, commit 4df10940, 21 Oct 2026), written by hand from the game's bundle data, as Project Tiger names them in `packs-authored/bungiescript/README.md`. The copy we have carries no licence text of its own, only the word MIT; that licence reads:

> Copyright (c) 2026 craftycodie, Blam Network
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

Where the text of a script here differs from theirs, it says so in the script itself ("Changed 2026-12-30 by ..."); those changes are ours, GPL-2.0-or-later.

## Ad Astra

Knowledge and code from Ad Astra, a server for the PS3 builds of Destiny, used with its owner's permission.

lovingly, Jim

## Project Infinity

Knowledge and code from Project Infinity, for the same Xbox One build, used with its owner's permission.
- `raidloot.tsv`: what the chests of a raid hold, from Project Tiger's docs/catalogs/raid-chest-loot.tsv (GPL-2.0-or-later; `tools/raidloot.py`; the odds are theirs). `raidpoints.tsv` comes out of the player's own packages (`tools/raidpoints.py`), `events-ps4.tsv` out of that project's list of the game's events and ours (`tools/raidevents.py`).
- `ranks.tsv`, `fieldtests.tsv`, `social.tsv`: out of the player's own packages (`tools/rankdata.py`, `tools/fieldtestdata.py`, `tools/socialdata.py`); how the people of the Reef move after Project Tiger (GPL-2.0-or-later).
