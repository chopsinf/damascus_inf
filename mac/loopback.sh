#!/bin/sh
# Gives this Mac the addresses every player gets here (127.0.0.2 to 127.0.0.254, 127.1.0.1 to 127.1.0.254). They exist only inside this computer; nobody outside can reach them. Gone after a restart: see READ ME.md. Take them away: sudo sh loopback.sh off
[ "$(id -u)" = 0 ] || { echo "Please run it with sudo."; exit 1; }
how=alias; [ "$1" = off ] && how=-alias
i=1; while [ $i -le 254 ]; do [ $i -gt 1 ] && /sbin/ifconfig lo0 $how 127.0.0.$i; /sbin/ifconfig lo0 $how 127.1.0.$i; i=$((i + 1)); done 2>/dev/null
/sbin/ifconfig lo0 | grep -c "inet 127\."
