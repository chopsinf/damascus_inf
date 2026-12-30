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
- `mission/*.json` and `jobs-more*.json`: the steps of story missions, and the bounties and quests of the other vendors, after Project Tiger (GPL-2.0-or-later; `tools/missiondata.py`, `tools/jobs.py`). None of these tables goes along in a release.

## Ad Astra

Knowledge and code from Ad Astra, a server for the PS3 builds of Destiny, used with its owner's permission.

lovingly, Jim

## Project Infinity

Knowledge and code from Project Infinity, for the same Xbox One build, used with its owner's permission.
