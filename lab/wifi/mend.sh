# The watcher of a box, looking every 4 seconds instead of every 5 minutes
. /lab/phones.sh; house; F='cat /tmp/rk-watch /etc/rk-watch 2>/dev/null | sed "s/^[0-9]\{9,\} //" | tr "\n" " "'
W() { at $1 '(/usr/sbin/rk-box watch 4 >/dev/null 2>&1 </dev/null &)'; }
until_it() { local t=$(now); while [ "$(at $1 "$F")" != "$2" ] && [ $(since $t) -lt ${3}000 ]; do sleep .5; done; at $1 "$F"; }
date -s "2026-12-27 10:00:00" >/dev/null   # 15:30 in India
W jio; W archer; sleep 20; check "all is well: it does nothing" "$(at jio "$F")$(at archer "$F")" ""
at jio 'hostapd_cli -i phy4-ap0 disable' >/dev/null; check "a network is off: Wi-Fi off and on, and that helped" "$(until_it jio 'wifi wifi yes ' 80)" "wifi wifi yes "; check "it works again" "$(at jio 'hostapd_cli -i phy4-ap0 status' | grep -c ENABLED) $(at jio 'logread | grep -c "rk-watch: trouble"')" "1 1"
at jio 'uci set wireless.broken=wifi-iface; uci set wireless.broken.device=radio9; uci set wireless.broken.mode=ap; uci commit wireless'; check "something it can't repair" "$(until_it jio 'wifi wifi wifi - ' 60)" "wifi wifi wifi - "; sleep 25; check "it waits for the night" "$([ -n "$(pid jio)" ] && echo on) $(at jio "$F")" "on wifi wifi wifi - "
date -s "2026-12-27 23:31:00" >/dev/null; n=0; while [ -n "$(pid jio)" ] && [ $n -lt 60 ]; do sleep .5; n=$((n+1)); done; check "5 in the morning: one restart" "$([ -n "$(pid jio)" ] || echo off) $(cat /boxes/jio/etc/rk-watch | cut -d' ' -f2-)" "off restart wifi -"
sleep 1; box jio 4 5; wait_ping 192.168.3.4 40; W jio; check "not repaired, and it knows" "$(until_it jio 'wifi restart wifi no ' 50)" "wifi restart wifi no "; sleep 15; check "no second restart" "$([ -n "$(pid jio)" ] && echo on)" on
at jio 'uci delete wireless.broken; uci commit wireless'; check "repaired by hand: a new start" "$(until_it jio 'restart wifi yes ' 30)" "restart wifi yes "
