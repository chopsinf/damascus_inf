# mac/: a star, the computer that is always on

Setting one up, in plain words, for anybody: **MAKE YOUR OWN STAR.md**. This page is for whoever works on it. The folder is called `mac` because the first star is a Mac mini; a star on Windows runs the same files.

| | |
|---|---|
| `star.py` | the owner's tool: new, list, remove, status, name, tunnel, bots, on, off, update, setup |
| `keep.py` | always running: starts `host.py`, starts it again, puts new versions in place while nobody plays, goes back when one does not come up |
| `host.py` | the star: `server.py` (our server without a player), the party line (`tools/party.py`, `bridge.py`), the letter box for logs |
| `autostart.sh`, `loopback.sh`, the `.plist` | Mac: `keep.py` and playit at every login; the addresses inside the Mac at every start (root runs its own copy in `/Library/Application Support/damascus/`) |
| `site/` | what our programs take from Windows elsewhere, for a Mac: ciphers, sockets |
| `crew_mac.py`, `relay.py` | bots on a Mac, whole games in Wine without a picture |
| `mactest.py`, `ownertest.py`, `crewmactest.py`, `check/`, `game*` | tests and measurements; not in a release |

## How new versions arrive
`mac/` travels in `damascus_inf.zip` as `app/tools/mac`, not as `app/mac`: every copy up to v0.1.8 refuses a release with an unknown folder and would never update again. `tools/checkzip.py` MAC names the files, exactly these and nothing else. `keep.py place()` says where each belongs in a star's flat folder.
Never touched: `mac/user`, `playit`, `python` (Mac), `wine`, `winebots`, `game`, `logs`, and `run` but for our own programs in it. What was replaced lies in `update/old` until the next version.

## What lies where
`mac/user/`: `keep.log` (starts, versions), `host.log`, `server.log` (each cut off at 20 MB), `state.json` (how it goes), `logs/from-friends`, the keys, the invitation. Private, all of it.

## Tests
`python mac/ownertest.py` (three minutes), `python mac/mactest.py`, `python mac/crewmactest.py`.
