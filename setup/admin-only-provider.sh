# Run on the Archer. Only the given devices can open the page of the Airtel or ACT box (both use 192.168.1.1).
# Usage: sh admin-only-provider.sh ID ID ...      Then: fw4 check, uci commit firewall, fw4 reload
# To undo: uci delete firewall.rk_provider, uci commit firewall, fw4 reload
uci set firewall.rk_provider=rule
uci set firewall.rk_provider.name=Provider-page-admin-only
uci set firewall.rk_provider.src=lan
uci set firewall.rk_provider.dest=wan
uci set firewall.rk_provider.dest_ip=192.168.1.1
uci set firewall.rk_provider.proto=tcp
uci set firewall.rk_provider.target=REJECT
uci -q delete firewall.rk_provider.src_mac
for id in "$@"; do uci add_list firewall.rk_provider.src_mac="!$id"; done
