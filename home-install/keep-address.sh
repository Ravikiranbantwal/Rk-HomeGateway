#!/bin/sh
# On the Extender: writes down the addresses its 5 GHz networks have now, because a restart can swap them. The Jio box looks for one of them.
# The Wi-Fi of this box has a break of some seconds. signal-install.sh update starts this.
for i in $(ubus call network.wireless status | jsonfilter -e '@.*.interfaces[*].section'); do
	d=$(ubus call network.wireless status | jsonfilter -e "@.*.interfaces[@.section='$i'].ifname")
	case $i in link5 | home5) [ -n "$d" ] && uci set wireless.$i.macaddr="$(cat /sys/class/net/$d/address)" && echo "$i keeps the address of $d";; esac
done
uci commit wireless; (sleep 2; wifi reload) >/dev/null 2>&1 </dev/null &
