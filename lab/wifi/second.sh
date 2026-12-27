. /lab/phones.sh; boxes; wait_ping 192.168.3.4 30; wait_ping 192.168.3.2 30
A=$(at archer 'cat /sys/class/net/phy0-ap0/address'); X=$(at ext 'cat /sys/class/net/phy3-ap0/address')
phone p1 6 50 old-password-1 $A; echo "phone with the old password: $(on p1)"
phone p2 7 51 new-password-2 $X; sleep 3; echo "phone with the new password, before: $(on p2 3)"
watch p1; sleep 2; count p1
marks() { for b in archer ext jio; do at $b "echo $b: \$(logread | grep -c AP-STA-DISCONNECTED) phones dropped, link lost \$(logread | grep -c 'CTRL-EVENT-DISCONNECTED') times, \$(logread | grep -c 'Reload WPA PSK\|Update config data') key lists read again, \$(logread | grep -c 'AP-ENABLED') networks started"; done; }
marks; echo "--- 1. the new password is added everywhere"; t=$(now)
for b in archer ext jio; do at $b 'for s in $(uci show wireless | sed -n "s/^wireless\.\([a-z0-9_]*\)\.key=.*/\1/p"); do [ "$(uci get wireless.$s.mode)" = ap ] || continue; uci set wireless.new_$s=wifi-station; uci add_list wireless.new_$s.iface=$s; uci add_list wireless.new_$s.mac=00:00:00:00:00:00; uci set wireless.new_$s.key=new-password-2; done; uci commit wireless; wifi reload'; done
echo "said to all in $(since $t) ms"; sleep 8; count p1; marks; at archer 'wc -l /var/run/hostapd-*.psk; logread | tail -6 | cut -c1-140'
echo "phone with the new password, now: $(on p2 30) after $(since $t) ms"
echo "--- 2. the links"; for b in ext jio; do t=$(now); at $b 'uci set wireless.link5.key=new-password-2; uci commit wireless; wifi reload'; sleep 1; wait_ping 192.168.3.$([ $b = ext ] && echo 2 || echo 4) 40; echo "$b done after $(since $t) ms"; done; marks; count p1
echo "--- 3. the old one off"; t=$(now)
for b in jio ext archer; do at $b 'for s in $(uci show wireless | sed -n "s/^wireless\.\([a-z0-9_]*\)=wifi-iface/\1/p"); do [ "$(uci -q get wireless.$s.mode)" = ap ] && uci -q get wireless.$s.key >/dev/null || continue; uci set wireless.$s.key=new-password-2; uci -q delete wireless.new_$s; done; uci commit wireless; wifi reload'; done
sleep 3; wait_ping 192.168.3.2 40; wait_ping 192.168.3.4 40; echo "all back after $(since $t) ms"; count p1; marks; echo "old phone still in: $(on p1 6), new phone: $(on p2 20)"
