# The link has a wrong password for 40 seconds. How long does each way back take?
boxes; wait_ping 192.168.3.2 40 >/dev/null; for h in 'wifi reload' 'wifi down; wifi up' 'wifi down; sleep 3; wifi up' 'wifi reload'; do
	at ext 'uci set wireless.link5.key=wrong-password; uci commit wireless; wifi reload'; sleep 40; at ext "uci set wireless.link5.key=old-password-1; uci commit wireless; $h"; echo "$h: $(wait_ping 192.168.3.2 40)"
done
