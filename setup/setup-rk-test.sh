set -e
uci -q delete network.lan.ipaddr || true
uci set network.rktest=interface; uci set network.rktest.proto=static; uci set network.rktest.ipaddr=192.168.50.1/24
uci set dhcp.rktest=dhcp; uci set dhcp.rktest.interface=rktest; uci set dhcp.rktest.start=100; uci set dhcp.rktest.limit=100; uci set dhcp.rktest.leasetime=1h; uci set dhcp.rktest.dhcpv4=server
# lan is the way out to the home network: hide 192.168.50.x behind this router's own address there
uci set firewall.@zone[0].masq=1; uci -q delete firewall.@zone[0].masq_src || true; uci add_list firewall.@zone[0].masq_src=192.168.50.0/24
uci set firewall.rktest=zone; uci set firewall.rktest.name=rktest; uci -q delete firewall.rktest.network || true; uci add_list firewall.rktest.network=rktest
uci set firewall.rktest.input=REJECT; uci set firewall.rktest.output=ACCEPT; uci set firewall.rktest.forward=REJECT
uci set firewall.rktest_out=forwarding; uci set firewall.rktest_out.src=rktest; uci set firewall.rktest_out.dest=lan; uci set firewall.rktest_out.family=ipv4
uci set firewall.rktest_dns=rule; uci set firewall.rktest_dns.name=Test-WiFi-DNS; uci set firewall.rktest_dns.src=rktest; uci set firewall.rktest_dns.proto='tcp udp'; uci set firewall.rktest_dns.dest_port=53; uci set firewall.rktest_dns.target=ACCEPT
uci set firewall.rktest_dns.ipset=rk_allowed   # devices that wait for approval get an address, nothing else
uci set firewall.rktest_dhcp=rule; uci set firewall.rktest_dhcp.name=Test-WiFi-DHCP; uci set firewall.rktest_dhcp.src=rktest; uci set firewall.rktest_dhcp.proto=udp; uci set firewall.rktest_dhcp.dest_port=67; uci set firewall.rktest_dhcp.family=ipv4; uci set firewall.rktest_dhcp.target=ACCEPT
uci set firewall.rktest_home=rule; uci set firewall.rktest_home.name=Test-WiFi-not-into-home; uci set firewall.rktest_home.src=rktest; uci set firewall.rktest_home.dest=lan; uci set firewall.rktest_home.proto=all; uci set firewall.rktest_home.family=ipv4; uci set firewall.rktest_home.target=REJECT
uci -q delete firewall.rktest_home.dest_ip || true; for n in 192.168.0.0/16 10.0.0.0/8 172.16.0.0/12; do uci add_list firewall.rktest_home.dest_ip=$n; done
# only allowed devices get internet; the page adds and removes them
uci set firewall.rk_allowed=ipset; uci set firewall.rk_allowed.name=rk_allowed; uci -q delete firewall.rk_allowed.match || true; uci add_list firewall.rk_allowed.match=src_mac
uci set firewall.rk_allowed.timeout=0   # lets a guest have an end time; the others stay for good
uci set firewall.rk_kicked=ipset; uci set firewall.rk_kicked.name=rk_kicked; uci -q delete firewall.rk_kicked.match || true; uci add_list firewall.rk_kicked.match=src_mac; uci set firewall.rk_kicked.timeout=0   # kicked devices, each with an end time
uci set firewall.rk_cut=include; uci set firewall.rk_cut.type=nftables; uci set firewall.rk_cut.path=/usr/share/rk/cut.nft; uci set firewall.rk_cut.position=chain-pre; uci set firewall.rk_cut.chain=forward
uci set firewall.rk_guests=include; uci set firewall.rk_guests.type=script; uci set firewall.rk_guests.path=/usr/share/rk/guests.sh; uci set firewall.rk_guests.fw4_compatible=1
uci set firewall.rktest_wait=rule; uci set firewall.rktest_wait.name=Test-WiFi-wait; uci set firewall.rktest_wait.src=rktest; uci set firewall.rktest_wait.dest=lan; uci set firewall.rktest_wait.proto=all; uci set firewall.rktest_wait.ipset='!rk_allowed'; uci set firewall.rktest_wait.target=REJECT
uci set wireless.radio0.band=2g; uci set wireless.radio0.channel=11; uci set wireless.radio0.htmode=HT20; uci set wireless.radio0.country=IN
W=wireless.default_radio0; uci set $W.network=rktest; uci set $W.ssid=Test-WiFi; uci set $W.encryption=psk2+ccmp; uci set $W.disabled=1
# this Wi-Fi card reports missing answers that are not real, which kept dropping a phone with a strong signal
uci set wireless.default_radio0.disassoc_low_ack=0
uci set wireless.default_radio0.isolate=1   # devices on this Wi-Fi cannot reach each other
uci commit; fw4 check 2>&1 | tail -2; echo configured
