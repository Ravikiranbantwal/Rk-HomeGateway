# Puts the Archer back as it was. "wait" first waits until /tmp/trial/until, and does nothing if /tmp/trial/keep exists by then.
T=/tmp/trial
if [ "$1" = wait ]; then
	while [ "$(cut -d. -f1 /proc/uptime)" -lt "$(cat $T/until)" ]; do sleep 3; done
	[ -f $T/keep ] && exit 0
fi
logger -t rk-trial "putting everything back"
/etc/init.d/rk-gate stop; /etc/init.d/rk-gate disable
rm -f /tmp/dnsmasq*.d/rk-gate.conf /tmp/.uci/network /tmp/.uci/firewall /tmp/.uci/dhcp /tmp/.uci/rk
rm -f /etc/config/rk /usr/sbin/rk-gate /etc/init.d/rk-gate /usr/sbin/rk-list
for f in network firewall dhcp; do cat $T/old/$f > /etc/config/$f; done
cat $T/old/authorized_keys > /etc/dropbear/authorized_keys; cat $T/old/sysupgrade.conf > /etc/sysupgrade.conf
# the laptop loses Airtel and ACT here, so it lets go of the house by itself
swconfig dev switch1 vlan 2 set ports '4 7t'; swconfig dev switch1 vlan 3 set ports '3 7t'
echo 1 > /proc/sys/net/ipv4/conf/br-lan/promote_secondaries
ip -4 addr show dev br-lan | grep -q 'inet 192.168.3.1/' || ip addr add 192.168.3.1/24 dev br-lan
ip addr del 192.168.3.5/24 dev br-lan
fw4 -q reload; nft delete set inet fw4 rk_home   # the reload leaves the empty list behind
# with its old settings the address service refuses to start while the laptop still gives out addresses
i=0; while [ $i -lt 45 ] && ping -q -c1 -W1 192.168.3.6; do sleep 1; i=$((i + 1)); done; sleep 2
/etc/init.d/dnsmasq restart
for i in 1 2 3 4 5 6; do ping -q -c1 -W1 -I 192.168.3.1 192.168.3.254; sleep 1; done
touch $T/undone
