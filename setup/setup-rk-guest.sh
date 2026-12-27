# Guest-WiFi: a second Wi-Fi without a password. Nobody on it gets internet until the owner gives them time on the page.
set -e
uci set network.rkguest=interface; uci set network.rkguest.proto=static; uci set network.rkguest.ipaddr=192.168.60.1/24
uci set dhcp.rkguest=dhcp; uci set dhcp.rkguest.interface=rkguest; uci set dhcp.rkguest.start=100; uci set dhcp.rkguest.limit=100; uci set dhcp.rkguest.leasetime=1h; uci set dhcp.rkguest.dhcpv4=server
uci -q del_list firewall.@zone[0].masq_src=192.168.60.0/24 || true; uci add_list firewall.@zone[0].masq_src=192.168.60.0/24
uci set firewall.rkguest=zone; uci set firewall.rkguest.name=rkguest; uci -q delete firewall.rkguest.network || true; uci add_list firewall.rkguest.network=rkguest
uci set firewall.rkguest.input=REJECT; uci set firewall.rkguest.output=ACCEPT; uci set firewall.rkguest.forward=REJECT   # no page of this laptop opens from here
uci set firewall.rkguest_out=forwarding; uci set firewall.rkguest_out.src=rkguest; uci set firewall.rkguest_out.dest=lan; uci set firewall.rkguest_out.family=ipv4
# its own list, so an ID copied from Test-WiFi gives nothing here
uci set firewall.rk_guest=ipset; uci set firewall.rk_guest.name=rk_guest; uci -q delete firewall.rk_guest.match || true; uci add_list firewall.rk_guest.match=src_mac; uci set firewall.rk_guest.timeout=0
uci set firewall.rkguest_dns=rule; uci set firewall.rkguest_dns.name=Guest-WiFi-DNS; uci set firewall.rkguest_dns.src=rkguest; uci set firewall.rkguest_dns.proto='tcp udp'; uci set firewall.rkguest_dns.dest_port='53 5301-5399'; uci set firewall.rkguest_dns.ipset=rk_guest; uci set firewall.rkguest_dns.target=ACCEPT
uci set firewall.rkguest_dhcp=rule; uci set firewall.rkguest_dhcp.name=Guest-WiFi-DHCP; uci set firewall.rkguest_dhcp.src=rkguest; uci set firewall.rkguest_dhcp.proto=udp; uci set firewall.rkguest_dhcp.dest_port=67; uci set firewall.rkguest_dhcp.family=ipv4; uci set firewall.rkguest_dhcp.target=ACCEPT
uci set firewall.rkguest_home=rule; uci set firewall.rkguest_home.name=Guest-WiFi-not-into-home; uci set firewall.rkguest_home.src=rkguest; uci set firewall.rkguest_home.dest=lan; uci set firewall.rkguest_home.proto=all; uci set firewall.rkguest_home.family=ipv4; uci set firewall.rkguest_home.target=REJECT
uci -q delete firewall.rkguest_home.dest_ip || true; for n in 192.168.0.0/16 10.0.0.0/8 172.16.0.0/12; do uci add_list firewall.rkguest_home.dest_ip=$n; done
uci set firewall.rkguest_wait=rule; uci set firewall.rkguest_wait.name=Guest-WiFi-wait; uci set firewall.rkguest_wait.src=rkguest; uci set firewall.rkguest_wait.dest=lan; uci set firewall.rkguest_wait.proto=all; uci set firewall.rkguest_wait.ipset='!rk_guest'; uci set firewall.rkguest_wait.target=REJECT
uci set firewall.rk_cut_guest=include; uci set firewall.rk_cut_guest.type=nftables; uci set firewall.rk_cut_guest.path=/usr/share/rk/cut-guest.nft; uci set firewall.rk_cut_guest.position=chain-pre; uci set firewall.rk_cut_guest.chain=forward
uci set firewall.rk_guest_speed=include; uci set firewall.rk_guest_speed.type=nftables; uci set firewall.rk_guest_speed.path=/usr/share/rk/guest-speed.nft; uci set firewall.rk_guest_speed.position=table-pre
W=wireless.rk_guest; uci set $W=wifi-iface; uci set $W.device=radio0; uci set $W.mode=ap; uci set $W.network=rkguest; uci set $W.ssid=Guest-WiFi; uci set $W.encryption=none; uci set $W.isolate=1; uci set $W.disassoc_low_ack=0
# devices blocked on Test-WiFi are blocked here too
if uci -q get wireless.default_radio0.maclist >/dev/null; then uci set $W.macfilter=deny; uci -q delete $W.maclist || true; for m in $(uci get wireless.default_radio0.maclist); do uci add_list $W.maclist=$m; done; fi
# After checking: uci commit; /etc/init.d/network reload; /etc/init.d/dnsmasq restart; wait until Guest-WiFi is up; /etc/init.d/firewall reload
# (the last one is needed only this first time: the running firewall does not know the new network yet)
