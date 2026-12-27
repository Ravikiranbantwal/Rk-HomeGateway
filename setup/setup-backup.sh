# Makes the Archer step aside while the laptop is the main router, and take over again when the laptop is off.
# After a restart it always begins as the full router, as before.
set -e
touch /etc/config/rk; uci set rk.gate=gate; uci set rk.gate.role=backup
uci -q delete network.lan.ipaddr || true; uci add_list network.lan.ipaddr=192.168.3.1/24; uci add_list network.lan.ipaddr=192.168.3.5/24   # .5 always opens the Archer itself
# the same allowed list as on the laptop, which sends every change; /tmp/home-devices has "ID name [hide]" on each line
uci set firewall.rk_home=ipset; uci set firewall.rk_home.name=rk_home; uci -q delete firewall.rk_home.match || true; uci add_list firewall.rk_home.match=src_mac; uci set firewall.rk_home.timeout=0; uci -q delete firewall.rk_home.entry || true
while read -r id name hide; do uci add_list firewall.rk_home.entry=$(echo $id | tr 'A-F' 'a-f'); [ "$name" != RK-Router ] || laptop=$id; done < /tmp/home-devices
uci set firewall.rk_home_wait=rule; uci set firewall.rk_home_wait.name=RK-Home-wait; uci set firewall.rk_home_wait.src=lan; uci set firewall.rk_home_wait.dest=wan; uci set firewall.rk_home_wait.proto=all; uci set firewall.rk_home_wait.ipset='!rk_home'; uci set firewall.rk_home_wait.target=REJECT
uci -q del_list firewall.rk_pages.src_mac="!$laptop" || true; uci add_list firewall.rk_pages.src_mac="!$laptop"   # so the laptop can send the list
uci set dhcp.lan.force=1; uci -q delete dhcp.lan.dhcp_option || true; uci add_list dhcp.lan.dhcp_option=3,192.168.3.1; uci add_list dhcp.lan.dhcp_option=6,192.168.3.1
