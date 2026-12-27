# The watcher of the Jio box when the box before it is gone, and when memory is low
. /lab/phones.sh; house; F='cat /tmp/rk-watch /etc/rk-watch 2>/dev/null | sed "s/^[0-9]\{9,\} //" | tr "\n" " "'
W() { at $1 '(/usr/sbin/rk-box watch 4 >/dev/null 2>&1 </dev/null &)'; }
until_it() { local t=$(now); while [ "$(at $1 "$F")" != "$2" ] && [ $(since $t) -lt ${3}000 ]; do sleep .5; done; at $1 "$F"; }
gone() { local n=0; while [ -n "$(pid $1)" ] && [ $n -lt $2 ]; do sleep 1; n=$((n+1)); done; [ -n "$(pid $1)" ] || echo off; }
date -s "2026-12-27 10:00:00" >/dev/null; W jio; W archer
at archer 'sed "s/^MemAvailable.*/MemAvailable: 1000 kB/" /proc/meminfo > /tmp/mem; mount --bind /tmp/mem /proc/meminfo'; check "little memory: it says so, and waits for the night" "$(until_it archer 'memory ' 30)" "memory "
at ext 'wifi down radio1'; check "no link: Wi-Fi off and on" "$(until_it jio 'link wifi link - ' 60)" "link wifi link - "; check "then a restart, also at day" "$(gone jio 90) $(cat /boxes/jio/etc/rk-watch | cut -d' ' -f2-)" "off restart link -"
sleep 1; box jio 4 5; sleep 8; W jio; check "still no link: it stays on" "$(until_it jio 'link restart link no ' 70)" "link restart link no "; check "the Archer still waits" "$(at archer "$F")" "memory "
at ext 'wifi up radio1'; check "the link is back" "$(until_it jio 'restart link yes ' 60)" "restart link yes "; [ "$(all_up)" = 524 ] || sleep 10; check "all boxes answer" "$(all_up)" 524
date -s "2026-12-27 23:31:00" >/dev/null; check "at 5 the Archer restarts" "$(gone archer 40) $(cat /boxes/archer/etc/rk-watch | cut -d' ' -f2-)" "off restart memory -"
