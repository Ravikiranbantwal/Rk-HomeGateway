#!/bin/sh
# The firewall forgets guests when it reloads. This puts them back with the time they have left.
[ -f /tmp/rk-guests ] || exit 0
read -r now rest < /proc/uptime
now=${now%.*}
while read -r list mac end; do
	[ "$end" -gt "$now" ] && nft add element inet fw4 $list "{ $mac timeout $((end - now))s }"
done < /tmp/rk-guests
exit 0
