# Made-up phones: phone NAME CARD ADDRESS PASSWORD [box card address to stay on]. Each has its own network, joins Home-WiFi and pings the laptop all the time.
phone() {
	ip netns add $1; iw phy phy$2 set netns name $1; ip netns exec $1 iw phy phy$2 interface add w0 type managed 2>/dev/null; local w=$(ip netns exec $1 iw dev | awk '/Interface/{print $2; exit}')
	ip netns exec $1 ip link set $w down; [ $w = w0 ] || ip netns exec $1 ip link set $w name w0; ip netns exec $1 ip link set lo up; ip netns exec $1 ip addr add 192.168.3.$3/24 dev w0
	printf 'network={\n ssid="Home-WiFi"\n psk="%s"\n scan_freq=%s\n %s\n}\n' "$4" "${6:-5180}" "${5:+bssid=$5}" > /tmp/$1.conf
	ip netns exec $1 wpa_supplicant -i w0 -c /tmp/$1.conf > /tmp/$1.wpa 2>&1 &
}
on() { local n=0; until ip netns exec $1 iw dev w0 link | grep -q ^Connected && ip netns exec $1 ping -q -c1 -W1 192.168.3.1 >/dev/null 2>&1; do n=$((n+1)); [ $n -lt ${2:-20} ] || { echo no; return 1; }; sleep .5; done; echo yes; }
watch() { : > /tmp/$1.lost; (while :; do ip netns exec $1 ping -q -c1 -W1 192.168.3.1 >/dev/null 2>&1 && echo ok || echo lost; sleep .2; done > /tmp/$1.lost) & }
count() { echo "$1: $(grep -c ok /tmp/$1.lost) answers, $(grep -c lost /tmp/$1.lost) lost, dropped $(grep -c CTRL-EVENT-DISCONNECTED /tmp/$1.wpa) times"; : > /tmp/$1.lost; }
check() { [ "$2" = "$3" ] && echo "PASS  $1" || { echo "FAIL  $1   got: $2"; bad=$((bad + 1)); }; }
# The laptop: its key opens only rk-hear on the boxes, as at home.
laptop() {
	mkdir -p /root/.ssh; dropbearkey -t ed25519 -f /etc/dropbear/rk_signal >/dev/null 2>&1; local k=$(dropbearkey -y -f /etc/dropbear/rk_signal | grep ^ssh- | cut -d' ' -f1,2)
	for b in archer ext jio; do
		at $b "umask 077; echo 'command=\"/usr/sbin/rk-hear\",no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty $k rk-signal' > /etc/dropbear/authorized_keys"
		echo "192.168.3.$(num $b) $(at $b 'i=0; until [ -s /etc/dropbear/dropbear_ed25519_host_key ] || [ $i = 20 ]; do sleep 1; i=$((i+1)); done; dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key' | grep ^ssh- | cut -d' ' -f1,2)"
	done > /root/.ssh/known_hosts
	cp /boxes/archer/usr/sbin/rk-password.lab /tmp/rk-password.sh
}
num() { case $1 in archer) echo 5;; ext) echo 2;; jio) echo 4;; esac; }
password() {
	local t=$(now) b p= g; [ -z "$2" ] || printf '%s\n' "$2" > /tmp/rk-password.key
	for b in 2 4; do (l=$(now); m=0; echo 0 > /tmp/gap$b; while :; do if ping -q -c1 -W1 192.168.3.$b >/dev/null 2>&1; then g=$(since $l); [ $g -le $m ] || { m=$g; echo $m > /tmp/gap$b; }; l=$(now); else echo $(since $l) > /tmp/now$b; fi; sleep .3; done) & p="$p $!"; done
	bash -c 'exec sh /tmp/rk-password.sh "$@"' x $1 5 2 4; kill $p; echo "      $1: $(cat /tmp/rk-password.json) in $(($(since $t) / 1000)) s. Longest break: Extender $(($(cat /tmp/gap2) / 1000)) s, Jio box $(($(cat /tmp/gap4) / 1000)) s"
	if [ $(cat /tmp/gap4) -gt 25000 ] && [ -z "$QUIET" ]; then echo "--- the Extender ($(at ext date))"; at ext 'logread | grep -E "jio-wds|:05:00|sta0: CTRL|phy3-ap0: (AP-|inter)|rk-box" | grep -v "Unknown" | cut -c12-19,28-150 | tail -34'; echo "--- the Jio box"; at jio 'logread | grep -E "sta0: |rk-box" | grep -v "Unknown\|SUBNET" | cut -c12-19,28-170 | tail -30'; fi
}
said() { sed -n 's/.*"step": "\([^"]*\)", "box": "\([^"]*\)", "why": "\([^"]*\)".*/\1 \2 \3/p' /tmp/rk-password.json; }
house() { boxes; wait_ping 192.168.3.5 30; wait_ping 192.168.3.2 30; wait_ping 192.168.3.4 15 || { echo "      stuck at the start, Wi-Fi off and on"; at jio 'wifi down; wifi up'; wait_ping 192.168.3.4 30; }; laptop; for b in archer ext jio; do at $b 'cp /etc/config/wireless /root/wireless.first'; done; A=$(at archer 'cat /sys/class/net/phy0-ap0/address'); X=$(at ext 'cat /sys/class/net/phy3-ap0/address'); J=$(at jio 'cat /sys/class/net/phy4-ap0/address'); }
all_up() { local r=; for i in 5 2 4; do ping -q -c2 -W2 192.168.3.$i >/dev/null 2>&1 && r="$r$i"; done; echo "$r"; }
same() { local r=; for b in archer ext jio; do at $b 'uci show wireless > /tmp/a; cp /etc/config/wireless /tmp/w; mkdir -p /tmp/c; cp /root/wireless.first /tmp/c/wireless; uci -c /tmp/c show wireless | cmp -s - /tmp/a' && r="$r$b "; done; echo "$r"; }
