# Runs on the laptop. Expects /tmp/trial/{old,home-devices,setup-main.sh,admin-only-provider.sh,admins,archer-key}, the new files in place, and the undo timer running.
set -e
cd /tmp/trial; [ -f old/network ] && [ -s home-devices ] && [ -s admins ] && [ -z "$(uci changes)" ]
cp home-devices /tmp/home-devices
sh setup-main.sh
sh admin-only-provider.sh $(cat admins)
laptop=$(sed -n 's/^\([^ ]*\) RK-Router.*/\1/p' home-devices)
uci set dhcp.rk_router=host; uci set dhcp.rk_router.name=RK-Router; uci set dhcp.rk_router.mac=$laptop; uci set dhcp.rk_router.ip=192.168.3.210
fw4 check 2>&1 | tail -1
uci commit
mkdir -p /root/.ssh; echo "192.168.3.5 $(cat archer-key)" > /root/.ssh/known_hosts; chmod 700 /root/.ssh; chmod 600 /root/.ssh/known_hosts
for f in /usr/sbin/rk-gate /etc/init.d/rk-gate /usr/sbin/rk-sync /usr/sbin/wan-failover /etc/init.d/wan-failover /etc/dropbear/rk_sync /root/.ssh/known_hosts; do grep -qx $f /etc/sysupgrade.conf || echo $f >> /etc/sysupgrade.conf; done
/etc/init.d/network reload
sleep 6
fw4 -q reload; sleep 1; fw4 -q reload   # the second one knows the new ways out
/etc/init.d/dnsmasq restart
/etc/init.d/rpcd restart
for s in wan-failover rk-gate; do /etc/init.d/$s enable; /etc/init.d/$s start; done
echo installed
