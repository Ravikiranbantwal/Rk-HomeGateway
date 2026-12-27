# Runs on the Archer. Expects /tmp/trial/{old,home-devices,setup-backup.sh,rk_sync.pub}, the new files in place, and the undo timer running.
set -e
cd /tmp/trial; [ -f old/network ] && [ -s home-devices ] && [ -z "$(uci changes)" ]
cp home-devices /tmp/home-devices
sh setup-backup.sh
laptop=$(sed -n 's/^\([^ ]*\) RK-Router.*/\1/p' home-devices)
uci set dhcp.rk_router=host; uci set dhcp.rk_router.name=RK-Router; uci set dhcp.rk_router.mac=$laptop; uci set dhcp.rk_router.ip=192.168.3.210
# the laptop's port also carries Airtel (2) and ACT (3), with a tag; home stays without one
if [ -n "$PORT" ]; then uci set network.@switch_vlan[1].ports="4 ${PORT}t 7t"; uci set network.@switch_vlan[2].ports="3 ${PORT}t 7t"; fi
fw4 check 2>&1 | tail -1
uci commit
grep -q ' rk-sync$' /etc/dropbear/authorized_keys 2>/dev/null || echo "command=\"/usr/sbin/rk-list\",no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty $(cat rk_sync.pub) rk-sync" >> /etc/dropbear/authorized_keys
for f in /usr/sbin/rk-gate /etc/init.d/rk-gate /usr/sbin/rk-list; do grep -qx $f /etc/sysupgrade.conf || echo $f >> /etc/sysupgrade.conf; done
ip -4 addr show dev br-lan | grep -q 'inet 192.168.3.5/' || ip addr add 192.168.3.5/24 dev br-lan   # without restarting the home network
fw4 -q reload
/etc/init.d/dnsmasq restart
[ -z "$PORT" ] || { swconfig dev switch1 vlan 2 set ports "4 ${PORT}t 7t"; swconfig dev switch1 vlan 3 set ports "3 ${PORT}t 7t"; }   # now, without restarting the switch
/etc/init.d/rk-gate enable; /etc/init.d/rk-gate start
echo installed
