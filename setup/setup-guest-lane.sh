# On the laptop. Guest-WiFi comes from the other boxes now: guests travel to the laptop in their own lane (network 4 on its cable), never through home.
# Needs setup-rk-guest.sh first, which makes the rules, the addresses and the 10 Mbps limit.
set -e
uci set network.rk_lane=device; uci set network.rk_lane.name=br-guest; uci set network.rk_lane.type=bridge; uci -q delete network.rk_lane.ports || true; uci add_list network.rk_lane.ports=eth0.4
uci set network.rkguest.device=br-guest
