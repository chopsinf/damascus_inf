# damascus_inf

Part of Project Infinity.

Destiny 1 Crucible on PC: play with friends over the internet, with bots in the empty seats. This is an early test, so expect rough edges.

**There are no game files here, and we do not hand them out.** You need your own copy of Destiny for the Xbox One with its last update (build 56578).

## Start

1. Download `damascus_inf.zip` from [Releases](../../releases) and unpack it into a folder of its own.
2. Put your two folders of the game, `Destiny (Game)` and `Destiny (Update)`, beside `damascus_inf.exe`, just as you got them. Do not move, rename or merge anything inside: the program puts them together by itself, without extra space on the same drive.
3. Start `damascus_inf.exe`. The first start gets everything ready, after that it is quick.

Everything else happens in the game. You need Windows 10 or 11 (64 bit) and a graphics card with a current Vulkan driver.

The program is not signed, so Windows may warn you at the first start: choose "More info", then "Run anyway". If you host, the Windows firewall may ask about Python: that is the connection to your friends.

## Play with friends

Open the menu and go to the roster: **Play with friends** is at the top. In orbit, Y is the short way.

- **Host:** HOST A GAME, then COPY INVITATION, and send it to your friend. Bots and their skill are on the same page.
- **Join:** copy the invitation your friend sent you, then press JOIN WITH THE COPIED INVITATION.

Then choose the same playlist in the Crucible.

The two PCs talk to each other directly, so whoever has your invitation can see your internet address, and you see theirs. Only give it to people you want to play with.

## Problems

F8 in the game, or REPORT A PROBLEM in the settings, makes a small zip on your own PC. Nothing is sent by itself. Look at its picture before you share it: names can be read in it.

## Source and credits

GPL-2.0-or-later. The source is in the zip, in `app`. Large parts stand on the work of Project Tiger; the credits are in `app/server/data/CREDITS.md`.

A fan project for preservation. Not affiliated with Bungie, which owns Destiny.
