# Can the address of a network change? At the start, after reading the settings again, off and on, and a network restart
boxes; wait_ping 192.168.3.2 40 >/dev/null
a() { echo "$1: $(for b in ext jio; do at $b 'for i in $(ls /sys/class/net | grep "^phy.-\(ap0\|sta0\)$"); do printf "%s %s  " $i $(cut -c1-2,12-14 /sys/class/net/$i/address); done'; done | tr '\n' ' ')"; }
a start; for n in 1 2 3; do for b in ext jio; do at $b "uci set wireless.home5.dtim_period=$n; uci set wireless.default_radio1.dtim_period=$n; uci commit wireless; wifi reload"; done 2>/dev/null; sleep 5; a "reload $n"; done
for n in 1 2 3; do for b in ext jio; do at $b "wifi down; wifi up"; done; sleep 6; a "off and on $n"; done; for b in ext jio; do at $b "/etc/init.d/network restart"; done; sleep 8; a "network restart"
