# Makes the laptop able to be the main router. Airtel is network 2 and ACT is network 3 on its cable; home stays as it is.
# It takes over only when Airtel or ACT really works here, see /usr/sbin/rk-gate.
set -e
uci set rk.gate=gate; uci set rk.gate.role=main
uci set network.lan.proto=static; uci set network.lan.ipaddr=192.168.3.210/24; uci set network.lan.gateway=192.168.3.1; uci set network.lan.metric=50; uci -q delete network.lan.dns || true; uci add_list network.lan.dns=1.1.1.1
uci set network.wan=interface; uci set network.wan.device=eth0.2; uci set network.wan.proto=dhcp; uci set network.wan.metric=10; uci set network.wan.peerdns=0
uci set network.wan2=interface; uci set network.wan2.device=eth0.3; uci set network.wan2.proto=dhcp; uci set network.wan2.metric=20; uci set network.wan2.peerdns=0
# only allowed devices on the home network get internet; /tmp/home-devices has "ID name [hide]" on each line
uci set firewall.rk_home=ipset; uci set firewall.rk_home.name=rk_home; uci -q delete firewall.rk_home.match || true; uci add_list firewall.rk_home.match=src_mac; uci set firewall.rk_home.timeout=0; uci -q delete firewall.rk_home.entry || true
uci set rk.gate.wifi=Home-WiFi
while read -r id name hide; do
	id=$(echo $id | tr 'A-F' 'a-f'); d=rk.d$(echo $id | tr -d :)
	uci add_list firewall.rk_home.entry=$id; uci set $d=device; uci set $d.name="$name"; [ -z "$hide" ] || uci set $d.hide=1
done < /tmp/home-devices
# the same as on the Archer, where it once cured "IP configuration failed" on phones behind the other boxes
grep -qx dhcp-broadcast /etc/dnsmasq.conf 2>/dev/null || echo dhcp-broadcast >> /etc/dnsmasq.conf
# home addresses are given out only while this box is the main router
uci -q delete dhcp.lan.ignore || true; uci set dhcp.lan.dhcpv4=disabled
uci set dhcp.@dnsmasq[0].max_ttl=60; uci set dhcp.@dnsmasq[0].noresolv=1; uci -q delete dhcp.@dnsmasq[0].server || true; for d in 1.1.1.1 8.8.8.8; do uci add_list dhcp.@dnsmasq[0].server=$d; done
z=$(uci show firewall | sed -n "s/^firewall\.\(.*\)\.name='wan'$/\1/p")
uci -q delete firewall.$z.network || true; for w in wan wan2; do uci add_list firewall.$z.network=$w; done
uci set firewall.$z.input=REJECT; uci set firewall.$z.forward=DROP; uci set firewall.$z.masq=1; uci set firewall.$z.mtu_fix=1
for s in rktest rkguest; do
	uci set firewall.${s}_wan=forwarding; uci set firewall.${s}_wan.src=$s; uci set firewall.${s}_wan.dest=wan; uci set firewall.${s}_wan.family=ipv4
	for r in home wait; do uci set firewall.${s}_$r.dest='*'; done   # the same rules on every way out
done

# The other boxes trust the laptop, so nobody may go through it to their pages.
uci -q batch <<-U
	set firewall.rk_through=rule
	set firewall.rk_through.name='Router-pages-not-through-here'
	set firewall.rk_through.src='lan'
	set firewall.rk_through.dest='lan'
	set firewall.rk_through.proto='tcp'
	set firewall.rk_through.dest_ip='192.168.3.0/29'
	set firewall.rk_through.dest_port='22 80 443'
	set firewall.rk_through.target='REJECT'
U
