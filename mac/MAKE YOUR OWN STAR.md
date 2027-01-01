# Make your own star

A star is a computer that is always on and that your friends connect to once. After that everything goes through the friends list: who is there, fireteams, matches. Nobody has to host any more, and nobody needs your PC to be awake.
No Destiny is needed on the star. It carries the line between your friends and keeps the list; the match itself is held by the PC of one of the players.

## What you need
- A Mac (Apple Silicon or Intel) or a Windows 10/11 PC that stays on and does not go to sleep. Energy settings: never sleep.
- `damascus_inf.zip`, the same download as for playing.
- For friends outside your home: a free account at playit.gg. It gives your star an address on the internet; your router stays as it is, and your home address is not in the keys.
- Mac only: Python 3.11 or newer from python.org. Windows has it in the download.

## Windows
1. Unpack `damascus_inf.zip`, open that folder, click into the address bar, type `cmd`, press Enter.
2. `app\python\python.exe app\tools\mac\star.py setup`      makes the folder `damascus-star` in your user folder. The download can go.
3. `cd %USERPROFILE%\damascus-star`
4. `star name NAME`      what your star is called.
5. `star on`      it runs, without a window, now and every time you sign in. If the Windows firewall asks: Allow.

## Mac
1. Unpack `damascus_inf.zip`, open Terminal, type `cd ` (with a space), drag the unpacked folder into the window, press Enter.
2. `python3 app/tools/mac/star.py setup`      makes the folder `damascus-star` in your home folder.
3. `cd ~/damascus-star`
4. `sudo sh mac/autostart.sh`      once; asks for your Mac's password. It gives the Mac a few addresses that exist only inside it, now and after every restart.
   It finds out by itself how many your Mac takes (up to four minutes) and says so at the end: room for 18 people or for 50. Your star was set up before 1.0.9? Do this step once more while nobody is on it, then `./star restart`: the many addresses from before kept a whole core of the Mac busy.
5. `./star name NAME`, then `./star on`. macOS may ask whether Python may take connections: yes.

From here on `star` on Windows is `./star` on a Mac. After a restart the star comes back when you have signed in, not before.

## Friends from outside your home
1. Make an account on playit.gg, install their program on the star, and make a tunnel there: type UDP, to `127.0.0.1`, port `24454`.
2. `star tunnel ADDRESS`      with the address playit shows, name and number: `something.example:12345`.
3. Half a minute later `star status` says "Friends: can come from anywhere".

playit's program belongs to them, not to us. On a Mac it may be necessary to allow it in the settings, as Apple does not know its maker.

## A friend wants to join
`star new ANNA` makes a key for Anna and copies it. Send it to her, on Discord or wherever you talk. She picks "Connect with a star" in the game and pastes it, once, and is there from then on.
One key is for one person. Anna did something stupid, or posted her key somewhere? `star remove ANNA`. Nobody else notices.

## Looking after it
| | |
|---|---|
| `star status` | is it running, can friends get in, how busy is the computer |
| `star list` | who has a key, when they were last here, who is here now |
| `star remove NAME` | take a key back |
| `star tier NAME owner`, `own` or `fixed` | who may choose a name and a clan, see below |
| `star call NAME NEWNAME` / `star call NAME off` | give somebody a name yourself |
| `star names off` / `star names on` | nobody but the owners has a name of their own, or as before |
| `star restart` / `star off` / `star on` | |
| `star update off` / `star update on` | new versions by itself, or never |
| `star update back` | the version before |

It gets new versions by itself, every few hours, only while nobody searches or plays. Only what our own key has signed is taken. If a new version does not come up within a minute, the one before comes back.

## Names and clans
On your star people are called what you say. Whoever you say nothing about is "Guardian" and four digits, always the same ones, without a clan, and cannot change it. At home and on other stars they keep the name they chose.
- `star tier ANNA own`: Anna's own name and clan count.
- `star tier ANNA owner`: the same, and `star names off` does not touch it. You are one from the start; there may be more.
- `star tier ANNA fixed`: Guardian again, with the digits she had.
- `star call ANNA Night Owl`: she is called that, still without a clan. `star call ANNA off` takes it back.

All of it counts within seconds, also in the middle of a match, and nobody is thrown out. Bots that a member brings have names from the game's own list only. Whoever comes with the invitation of the day, without a key, is Guardian too, with the digits that belong to their place on the star.

## What it costs the computer
Measured on a Mac mini M1 with two players in a match: a fifth of one processor core and about 120 to 150 MB of memory. With nobody there next to nothing. More than two at once has not been measured yet. Its logs are cut off at a size, so they do not fill the disk.
All that your friends' games send each other passes through your internet line, once in and once out for every pair.

## Bots
Whoever of your members has bots switched on in the game brings them for everybody. A star of its own cannot do it yet: on a Mac bots come as far as the orbit and not into a match; on Windows it is not built in.

A star deals out 11 bots altogether. For more, write a number up to 44 into the file `mac/user/bots.txt` in your star's folder, then `star restart`. More than 11 has not been tried in a real evening yet.

## What you can see, and what you cannot
You run the computer everything passes through. Be fair about it and tell your friends:
- **Logs of their games arrive with you.** After every session, and when a game falls over, a small package goes to the star by itself: `mac/user/logs/from-friends`. Names, addresses, accounts and chat are taken out before it leaves their PC, as well as we can. They are there to find faults. Who does not want that makes a file `app\user\logs.txt` with the word `no`.
- You see who is there, when, their names in the game, what they do (orbit, searching, which mode), and with some skill their address on the internet.
- The line from every member to the star is encrypted, but the star itself opens it to pass it on. Somebody who changes the programs on the star could read along, the chat too. Join only a star of somebody you trust.
- You cannot see their characters' files, their PC, or their keys to other stars.

## What a member can and cannot see
A member sees the names of the others, what they do, their fireteams and the delay of their line. They cannot see the others' keys or logs, nor anything else on your computer. They do not get the others' addresses from the star.
Your own home address: with a tunnel it stays out of the keys, and your members do not get it. Without one, friends reach you directly, and then they know it.

## Yours alone
The folder `mac/user` holds the keys and the names. Never pass it on, never put it into a cloud folder, never show it in a stream. If it got out: `star remove` everybody and make new keys.
