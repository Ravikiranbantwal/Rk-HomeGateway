# Addresses written down: does it drop anybody, and do they stay after restarts?
. /lab/phones.sh; at ext true 2>/dev/null; boxes; wait_ping 192.168.3.2 40
at ext 'uci delete wireless.link5.macaddr; uci delete wireless.home5.macaddr; uci commit wireless; wifi reload'; sleep 6; wait_ping 192.168.3.2 20
a() { at ext 'for i in phy3-ap0 phy3-sta0; do cat /sys/class/net/$i/address; done' | tr '\n' ' '; }
first=$(a); echo "      before: $first"; phone p1 6 50 old-password-1 $(echo $first | cut -d' ' -f1); check "phone is in" "$(on p1)" yes
at ext "$(cat /lab/keep-address.sh)"; at ext 'wifi reload'; sleep 8; check "same addresses" "$(a)" "$first"; check "the phone was not dropped" "$(grep -c CTRL-EVENT-DISCONNECTED /tmp/p1.wpa)" 0; check "Extender answers" "$(ping -q -c2 -W2 192.168.3.2 >/dev/null && echo yes)" yes
for n in 1 2 3 4; do at ext '/etc/init.d/network restart' 2>/dev/null; sleep 6; wait_ping 192.168.3.2 20; check "same after restart $n" "$(a)" "$first"; done
