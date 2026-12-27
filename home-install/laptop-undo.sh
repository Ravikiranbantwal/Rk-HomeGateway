# Puts the laptop back as it was. "wait" as in archer-undo.sh.
T=/tmp/trial
if [ "$1" = wait ]; then
	while [ "$(cut -d. -f1 /proc/uptime)" -lt "$(cat $T/until)" ]; do sleep 3; done
	[ -f $T/keep ] && exit 0
fi
logger -t rk-trial "putting everything back"
for s in rk-gate wan-failover; do /etc/init.d/$s stop; /etc/init.d/$s disable; done
rm -f /tmp/dnsmasq*.d/rk-gate.conf /tmp/.uci/network /tmp/.uci/firewall /tmp/.uci/dhcp /tmp/.uci/rk
rm -f /usr/sbin/rk-gate /etc/init.d/rk-gate /usr/sbin/rk-sync /usr/sbin/wan-failover /etc/init.d/wan-failover /etc/dropbear/rk_sync /root/.ssh/known_hosts
for f in network firewall dhcp rk; do cat $T/old/$f > /etc/config/$f; done
cat $T/old/sysupgrade.conf > /etc/sysupgrade.conf; sed -i '/^dhcp-broadcast$/d' /etc/dnsmasq.conf
cat $T/old/rk.uc > /usr/share/rpcd/ucode/rk.uc; cat $T/old/cut.nft > /usr/share/rk/cut.nft; cat $T/old/index.html > /www/rk/index.html
/etc/init.d/network reload; sleep 5
fw4 -q reload; sleep 1; fw4 -q reload; nft delete set inet fw4 rk_home   # the reload leaves the empty list behind
/etc/init.d/dnsmasq restart; /etc/init.d/rpcd restart
touch $T/undone
