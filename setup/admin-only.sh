# Only the given devices can open this box's web page and SSH. Everyone else at home still gets internet.
# Usage: sh admin-only.sh ID ID ...      Then: fw4 check, uci commit firewall, fw4 reload
# To undo: uci delete firewall.rk_pages, uci commit firewall, fw4 reload
uci set firewall.rk_pages=rule
uci set firewall.rk_pages.name=Router-pages-admin-only
uci set firewall.rk_pages.src=lan
uci set firewall.rk_pages.proto=tcp
uci set firewall.rk_pages.dest_port='22 80 443'
uci set firewall.rk_pages.target=REJECT
uci -q delete firewall.rk_pages.src_mac
for id in "$@"; do uci add_list firewall.rk_pages.src_mac="!$id"; done
