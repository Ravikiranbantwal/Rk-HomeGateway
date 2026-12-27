# The channels: every box listens, then the Archer moves with a phone on it. The links between the boxes must not notice
. /lab/phones.sh; house; export HOME=/root
phone p1 6 50 old-password-1 "" "2412 2437 2462"; phone p2 7 51 old-password-1 02:00:00:00:03:00; check "both phones are in" "$(on p1 40)$(on p2 40)" yesyes; at archer iw dev phy1-ap0 station dump | grep -c ^Station
chan() { for b in archer ext jio; do at $b 'for i in $(ls /sys/class/net | grep ap0$); do iw dev $i info; done' | awk '/channel/{printf $2 " "}'; done; }
# until it is as expected, at most 20 s. When it takes longer than a moment, it shows what the boxes say meanwhile
states() { for b in archer ext jio; do at $b 'for o in $(ubus list hostapd.\*); do ubus call $o get_status; done' | awk -F'"' '/"status"/ { printf "%s ", $4 }'; done; }
chan_is() {
	local t=$(now) c=$(chan)
	[ "$c" = "$1" ] || echo "      first: $c / $(states)" >&2
	while [ "$c" != "$1" ] && [ $(since $t) -lt 20000 ]; do sleep 1; c=$(chan); done
	echo "      after $(since $t) ms" >&2; echo "$c"
}
check "channels at the start" "$(chan_is "36 1 1 36 1 36 ")" "36 1 1 36 1 36 "
t=$(now); L=$(ssh -T -i /etc/dropbear/rk_signal root@192.168.3.5 look </dev/null 2>/dev/null); echo "      $L in $(since $t) ms"; echo "$L" > /tmp/l.json; check "the answer of a box" "$(jsonfilter -i /tmp/l.json -e '@.now') $(jsonfilter -i /tmp/l.json -e '@.busy' | tr -cd ':' ) $(jsonfilter -i /tmp/l.json -e '@.others')" '1 ::: { "1": 0, "6": 0, "11": 0 }'
# Real radios count in two ways: the Archer's adds up, those of the Extender and the Jio box start again with every scan. And one scan is refused
at archer 'mkdir -p /tmp/fake; cat > /tmp/fake/iw; chmod 755 /tmp/fake/iw' <<'F'
#!/bin/sh
n=$(cat /tmp/fake/n)
case "$*" in *scan*) n=$((n + 1)); echo $n > /tmp/fake/n; [ $n != 3 ];;
*survey*) for f in 2412 2437 2462; do
	if [ $f = 2412 ] || [ -f /tmp/fake/adds ]; then a=$((900000 + n * 100)) b=$((5000 + n * 70)); else a=$((290 + n % 3 * 10)); b=$((a / 5)); fi
	printf 'Survey data from x\n\tfrequency:\t\t\t%s MHz\n\tchannel active time:\t\t%s ms\n\tchannel busy time:\t\t%s ms\n' $f $a $b; done;; esac
F
check "a radio that adds up" "$(at archer 'echo 0 > /tmp/fake/n; touch /tmp/fake/adds; PATH=/tmp/fake:$PATH sh /usr/sbin/rk-box look')" '{ "now": "1", "busy": { "1": 70, "6": 70, "11": 70 }, "others": { "1": 0, "6": 0, "11": 0 } }'
check "a radio that starts again" "$(at archer 'echo 0 > /tmp/fake/n; rm /tmp/fake/adds; PATH=/tmp/fake:$PATH sh /usr/sbin/rk-box look; rm -r /tmp/fake')" '{ "now": "1", "busy": { "1": 70, "6": 20, "11": 20 }, "others": { "1": 0, "6": 0, "11": 0 } }'
check "the phones stayed while it listened" "$(on p1 6)$(on p2 6) $(cat /tmp/p?.wpa | grep -c CTRL-EVENT-DISCONNECTED)" "yesyes 0"
cp /boxes/archer/usr/sbin/rk-channels.lab /tmp/rk-channels; t=$(now); ucode /tmp/rk-channels look 5 2 4; echo "      $(cat /tmp/rk-channels.json) in $(since $t) ms"
check "all three on one channel: it wants three different ones" "$(for b in 5 2 4; do jsonfilter -i /tmp/rk-channels.json -e "@.boxes['$b'].best"; done | sort -n | tr '\n' ' ')" "1 6 11 "
ucode -e 'import { readfile, writefile } from "fs"; let f = "/tmp/rk-channels.json", r = json(readfile(f)); r.boxes["5"].best = 11; r.boxes["2"].best = 1; r.boxes["4"].best = 6; writefile(f, `${r}`)'
for b in 2 4; do (l=$(now); m=0; while :; do ping -q -c1 -W1 192.168.3.$b >/dev/null 2>&1 && { g=$(since $l); [ $g -le $m ] || { m=$g; echo $m > /tmp/gap$b; }; l=$(now); }; sleep .2; done) & p="$p $!"; done; watch p1; watch p2; sleep 1; count p1; count p2
t=$(now); ucode /tmp/rk-channels change 5 2 4; echo "      $(cat /tmp/rk-channels.json) in $(since $t) ms"; check "moved" "$(chan_is "36 11 1 36 6 36 ")" "36 11 1 36 6 36 "; check "the phone on 2.4 GHz comes back" "$(on p1 40)" yes; count p1; r=$(count p2); echo "      $r"; kill $p
check "5 GHz and the links did not notice" "$(echo "$r" | grep -c ' 0 lost, dropped 0') $([ $(cat /tmp/gap2) -lt 1500 ] && echo ok) $([ $(cat /tmp/gap4) -lt 1500 ] && echo ok)" "1 ok ok"
at archer 'reload_config; cat /etc/config/wireless | grep channel' | tr -d '\t\n'; echo; check "nothing wrong is accepted" "$(for o in 'channel 13' 'channel 1; id' 'channel' 'channel 36'; do ssh -T -i /etc/dropbear/rk_signal root@192.168.3.5 "$o" </dev/null 2>/dev/null; done | tr '\n' ' ')" "no no no no "
check "and all boxes answer" "$(all_up)" 524
