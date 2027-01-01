#!/bin/sh
# Starts everything by itself. Two halves, because only the addresses need the owner's password:
#   sh autostart.sh          the host and the playit tunnel, as you, when you log in (~/Library/LaunchAgents)
#   sudo sh autostart.sh     the addresses inside this Mac, at every start (/Library/LaunchDaemons)
# mac/star.py on and off do the first one for you.
#                            It tries 31, 63 and 96 numbers and keeps the most this Mac takes without getting busy: room for 18, 50 and 50 people, with 96 for more bots too. Four minutes at most; it does nothing while somebody is on the star.
#   sudo sh autostart.sh 31  exactly so many, 31 to 254, without trying
# Each with "off" at the end takes its half away again. Nothing in ~/damascus is deleted.
M=$(cd "$(dirname "$0")" && pwd); D=$(dirname "$M"); OFF=$1
if [ "$(id -u)" = 0 ]; then
    S="/Library/Application Support/damascus"; L=/Library/LaunchDaemons/local.damascus.loopback.plist
    # who is on this star now; its party.txt goes when it ends, and an old one says nothing
    here() { /usr/bin/find "$M/user/party.txt" -mmin -1 2>/dev/null | /usr/bin/grep -q . && /usr/bin/awk -F '\t' '$1 == "person" && NF > 4 && $4 != "offline" && $NF != "you" || $1 == "player" && $5 != "you" && $5 != "bot" { n = 1 } END { exit !n }' "$M/user/party.txt"; }
    here && { echo "Somebody is on the star: this would throw them out. Nothing was changed; do it again when nobody is there."; exit 1; }
    /bin/launchctl bootout system/local.damascus.loopback 2>/dev/null
    if [ "$OFF" = off ]; then
        /bin/rm -f "$L" "$S/loopback.sh"; /bin/rmdir "$S" 2>/dev/null; /bin/sh "$M/loopback.sh" off >/dev/null
        echo "The addresses are gone and will not come back after a restart."; exit 0
    fi
    there() { /sbin/ifconfig lo0 | /usr/bin/grep -c "inet 127\."; }
    # hundredths of a second the name service has worked so far
    worked() { /bin/ps -axo time=,comm= | /usr/bin/awk '$2 == "/usr/sbin/mDNSResponder" { n = split($1, t, /[:.]/); s = t[n]; m = 100; for (i = n - 1; i > 0; i--) { s += t[i] * m; m *= 60 } print s; exit }'; }
    # quiet: in ten seconds it worked for less than one; it gets a minute to settle
    calm() { k=0; while [ $k -lt 6 ]; do k=$((k + 1)); a=$(worked); sleep 10; b=$(worked); [ -n "$a" ] && [ -n "$b" ] && LOAD=$(((b - a) / 10)) && [ "$LOAD" -lt 10 ] && return 0; done; return 1; }
    put() { /bin/sh "$M/loopback.sh" off >/dev/null; /bin/sh "$M/loopback.sh" "$1" >/dev/null; [ "$(there)" -ge $((2 * $1)) ]; }
    case "$OFF" in
    '') MANY=31; for n in 31 63 96; do
            [ $n -gt 31 ] && here && { echo "Somebody has come: it stays at $MANY numbers. Do this again when nobody is there."; break; }
            put $n || { echo "Only $(there) addresses are there."; exit 1; }
            if calm; then echo "$n numbers: the name service works $LOAD % of the time, good."; MANY=$n; else echo "$n numbers: the name service stays at ${LOAD:-?} %, too many."; break; fi
        done ;;
    *[!0-9]*) echo "31 to 254, please."; exit 1 ;;
    *) MANY=$OFF; [ "$MANY" -ge 31 ] && [ "$MANY" -le 254 ] || { echo "31 to 254, please."; exit 1; } ;;
    esac
    put "$MANY" || { echo "Only $(there) addresses are there."; exit 1; }
    # root runs these copies: they belong to root and nobody else can change them
    /usr/bin/install -d -o root -g wheel -m 755 "$S" && /usr/bin/install -o root -g wheel -m 755 "$M/loopback.sh" "$S/loopback.sh" && /usr/bin/sed -i '' "s/ n=31;/ n=$MANY;/" "$S/loopback.sh" && /usr/bin/install -o root -g wheel -m 644 "$M/local.damascus.loopback.plist" "$L" && /bin/launchctl bootstrap system "$L" || { echo "That did not work."; exit 1; }
    i=0; while n=$(there); [ "$n" -lt $((2 * MANY)) ] && [ $i -lt 30 ]; do i=$((i + 1)); sleep 1; done; [ "$n" -ge $((2 * MANY)) ] && echo "Done: $n addresses for $MANY numbers, now and after every restart. Start the star anew: ./star restart" || { echo "Only $n addresses are there."; exit 1; }
    exit 0
fi
A=$HOME/Library/LaunchAgents; U=gui/$(id -u); mkdir -p "$A"
agent() {   # name, then the program and what it is given
    N=local.damascus.$1; shift; /bin/launchctl bootout "$U/$N" 2>/dev/null; [ "$OFF" = off ] && { rm -f "$A/$N.plist"; echo "$N is off"; return; }
    { printf '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><dict>\n<key>Label</key><string>%s</string>\n<key>ProgramArguments</key><array>' "$N"
      for x; do printf '<string>%s</string>' "$x"; done
      printf '</array>\n<key>WorkingDirectory</key><string>%s</string>\n<key>RunAtLoad</key><true/><key>KeepAlive</key><true/><key>ThrottleInterval</key><integer>15</integer><key>ProcessType</key><string>Interactive</string>\n</dict></plist>\n' "$D"; } > "$A/$N.plist"
    i=0; until /bin/launchctl bootstrap "$U" "$A/$N.plist" 2>/dev/null; do i=$((i + 1)); [ $i -gt 8 ] && { echo "$N could not be started"; return; }; sleep 1; done; echo "$N is on"      # the old one may still be ending
}
P=$D/playit
{ [ "$OFF" = off ] || [ -f "$P/playit.toml" ]; } && agent tunnel "$P/playit-macos-universal/playitd" --secret-path "$P/playit.toml" --socket-path "$P/playitd.sock" --log-path "$P/playitd.log"
agent host "${STAR_PYTHON:-$D/python/bin/python3}" -u "$M/keep.py"      # it starts host.py, starts it again, and puts new versions in place
