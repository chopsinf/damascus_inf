#!/bin/sh
# Starts everything by itself. Two halves, because only the addresses need the owner's password:
#   sh autostart.sh          the host and the playit tunnel, as you, when you log in (~/Library/LaunchAgents)
#   sudo sh autostart.sh     the addresses inside this Mac, at every start (/Library/LaunchDaemons)
# mac/star.py on and off do the first one for you.
#   sudo sh autostart.sh 31  only the addresses for the numbers up to 31, as before 0.1.63
# Each with "off" at the end takes its half away again. Nothing in ~/damascus is deleted.
M=$(cd "$(dirname "$0")" && pwd); D=$(dirname "$M"); OFF=$1
if [ "$(id -u)" = 0 ]; then
    S="/Library/Application Support/damascus"; L=/Library/LaunchDaemons/local.damascus.loopback.plist
    /bin/launchctl bootout system/local.damascus.loopback 2>/dev/null
    if [ "$OFF" = off ]; then
        /bin/rm -f "$L" "$S/loopback.sh"; /bin/rmdir "$S" 2>/dev/null; /bin/sh "$M/loopback.sh" off >/dev/null
        echo "The addresses are gone and will not come back after a restart."; exit 0
    fi
    MANY=254; case "$OFF" in ''|*[!0-9]*) ;; *) MANY=$OFF ;; esac
    [ "$MANY" -ge 31 ] && [ "$MANY" -le 254 ] || { echo "31 to 254, please."; exit 1; }
    [ "$MANY" -lt 254 ] && /bin/sh "$M/loopback.sh" off >/dev/null
    # root runs these copies: they belong to root and nobody else can change them
    /usr/bin/install -d -o root -g wheel -m 755 "$S" && /usr/bin/install -o root -g wheel -m 755 "$M/loopback.sh" "$S/loopback.sh" && /usr/bin/sed -i '' "s/-le 254 /-le $MANY /" "$S/loopback.sh" && /usr/bin/install -o root -g wheel -m 644 "$M/local.damascus.loopback.plist" "$L" && /bin/launchctl bootstrap system "$L" || { echo "That did not work."; exit 1; }
    i=0; while n=$(/sbin/ifconfig lo0 | grep -c "inet 127\."); [ "$n" -lt $((2 * MANY)) ] && [ $i -lt 30 ]; do i=$((i + 1)); sleep 1; done; [ "$n" -ge $((2 * MANY)) ] && echo "Done: $n addresses, now and after every restart." || { echo "Only $n addresses are there."; exit 1; }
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
