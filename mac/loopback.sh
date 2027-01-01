#!/bin/sh
# Gives this Mac the addresses every player gets here (127.0.0.2 to 127.0.0.31, 127.1.0.1 to 127.1.0.31; `sh loopback.sh 63`: up to 63). They exist only inside this computer; nobody outside can reach them. Gone after a restart: see READ ME.md. Take them away: sudo sh loopback.sh off
[ "$(id -u)" = 0 ] || { echo "Please run it with sudo."; exit 1; }
# Every address costs: with 254 of each the name service of macOS (mDNSResponder) kept a whole core busy for days and a lookup took seconds (31 Dec 2026). "off" takes all of them away, however many there are.
how=alias; n=31; [ "$1" = off ] && { how=-alias; n=254; }; case "$1" in ''|*[!0-9]*) ;; *) n=$1 ;; esac; [ $n -le 254 ] || n=254
i=1; while [ $i -le $n ]; do [ $i -gt 1 ] && /sbin/ifconfig lo0 $how 127.0.0.$i; /sbin/ifconfig lo0 $how 127.1.0.$i; i=$((i + 1)); done 2>/dev/null
/sbin/ifconfig lo0 | grep -c "inet 127\."
