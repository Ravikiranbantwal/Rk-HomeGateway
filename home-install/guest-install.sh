# Adds Guest-WiFi on a running box. /tmp/guest needs setup.sh (setup-guest-lane.sh on the laptop, setup-guest-box.sh on the others) and guest-undo.sh.
# LANE, RADIO and CABLE as in setup-guest-box.sh. Undoes itself after 10 minutes, unless /tmp/guest/keep exists by then.
set -e
cd /tmp/guest; [ -s setup.sh ] && [ -s guest-undo.sh ] && [ -z "$(uci changes)" ]
rm -rf old keep undone; mkdir old; chmod 700 old
for f in network wireless firewall; do [ ! -f /etc/config/$f ] || cp /etc/config/$f old/; done
[ ! -d new ] || for f in $(cd new; find . -type f); do mkdir -p old/files/$(dirname $f); cp /$f old/files/$f; done   # the page, on the laptop
echo $(( $(cut -d. -f1 /proc/uptime) + ${KEEP_SECONDS:-600} )) > until
(sh /tmp/guest/guest-undo.sh wait >/tmp/guest/undo.log 2>&1 </dev/null &)
export LANE RADIO CABLE; sh setup.sh
fw4 check 2>&1 | tail -1
uci commit
[ ! -f /etc/hotplug.d/iface/60-rk-lane ] || ACTION=ifup INTERFACE=lan sh /etc/hotplug.d/iface/60-rk-lane
[ -z "$CABLE" ] || swconfig dev switch1 vlan 4 set ports "${CABLE}t 7t" || true   # now, without restarting the switch
ubus call network reload
sleep 6
fw4 -q reload; sleep 1; fw4 -q reload   # the second one knows the new network
if [ -d new ]; then
	for f in $(cd new; find . -type f); do cat new/$f > /$f; done
	/etc/init.d/dnsmasq restart; /etc/init.d/rpcd restart
fi
echo installed
