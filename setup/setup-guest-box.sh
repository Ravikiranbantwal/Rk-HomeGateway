# On the Archer, the extender and the Jio box: sends out Guest-WiFi on 2.4 GHz and passes guests on to the laptop in their own lane.
# Usage: LANE=5 RADIO=radio0 sh setup-guest-box.sh        each box has its own lane number, so guests on different boxes cannot see each other
#        LANE="5 6" RADIO=radio1 CABLE=0 sh setup-guest-box.sh   on the Archer: the lanes of the others, and the switch port of the laptop
set -e
uci set network.rk_lane=device; uci set network.rk_lane.name=br-guest; uci set network.rk_lane.type=bridge; uci set network.rk_lane.ipv6=0; uci -q delete network.rk_lane.ports || true
for n in $LANE; do
	uci add_list network.rk_lane.ports=br-lan.$n
	[ -z "$CABLE" ] || { uci set network.rk_lane$n=device; uci set network.rk_lane$n.name=br-lan.$n; uci set network.rk_lane$n.isolate=1; }   # lanes reach only the laptop, not each other
done
if [ -n "$CABLE" ]; then
	uci add_list network.rk_lane.ports=eth0.4
	uci set network.rk_lane_cable=switch_vlan; uci set network.rk_lane_cable.device=switch1; uci set network.rk_lane_cable.vlan=4; uci set network.rk_lane_cable.ports="${CABLE}t 7t"
	# br-lan would also send the laptop's guest broadcasts out on the home cable. The switch then thinks the laptop is on the Archer's side, and home loses it for a second.
	# Not in the firewall files: the whole firewall would fail while eth0.1 is not there yet.
	mkdir -p /etc/hotplug.d/iface; cat > /etc/hotplug.d/iface/60-rk-lane <<H
[ "\$ACTION" = ifup ] && [ "\$INTERFACE" = lan ] && nft -f - <<'N'
table netdev rk_lane
delete table netdev rk_lane
table netdev rk_lane {
	chain out {
		type filter hook egress device "eth0.1" priority 0; policy accept;
		vlan id { $(echo $LANE | tr ' ' ,) } counter drop
	}
}
N
H
	grep -qs 60-rk-lane /etc/sysupgrade.conf || echo /etc/hotplug.d/iface/60-rk-lane >> /etc/sysupgrade.conf
fi
uci set network.rkguest=interface; uci set network.rkguest.proto=none; uci set network.rkguest.device=br-guest   # this box has no address there
# and answers nothing there
uci set firewall.rkguest=zone; uci set firewall.rkguest.name=rkguest; uci -q delete firewall.rkguest.network || true; uci add_list firewall.rkguest.network=rkguest
for w in input output forward; do uci set firewall.rkguest.$w=DROP; done
if [ -n "$RADIO" ]; then
	W=wireless.rk_guest; uci set $W=wifi-iface; uci set $W.device=$RADIO; uci set $W.mode=ap; uci set $W.network=rkguest; uci set $W.ssid=Guest-WiFi; uci set $W.encryption=none; uci set $W.isolate=1; uci set $W.bridge_isolate=1
fi
