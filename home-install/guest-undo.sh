# Puts a box back as it was before guest-install.sh. "wait" first waits until /tmp/guest/until, and does nothing if /tmp/guest/keep exists by then.
cd /tmp/guest || exit 1
if [ "$1" = wait ]; then
	while [ "$(cut -d. -f1 /proc/uptime)" -lt "$(cat until)" ]; do sleep 3; done
	[ -f keep ] && exit 0
fi
logger -t rk-guest "putting everything back"
rm -f /tmp/.uci/network /tmp/.uci/wireless /tmp/.uci/firewall
grep -q rk_lane_cable /etc/config/network && swconfig dev switch1 vlan 4 set ports ''
for f in network wireless firewall; do [ ! -f old/$f ] || cat old/$f > /etc/config/$f; done
ubus call network reload
sleep 5
[ ! -f /etc/hotplug.d/iface/60-rk-lane ] || { rm /etc/hotplug.d/iface/60-rk-lane; nft delete table netdev rk_lane; sed -i '/60-rk-lane$/d' /etc/sysupgrade.conf; }
fw4 -q reload; sleep 1; fw4 -q reload
if [ -d old/files ]; then
	for f in $(cd old/files; find . -type f); do cat old/files/$f > /$f; done
	/etc/init.d/dnsmasq restart; /etc/init.d/rpcd restart
fi
touch undone
