# A phone with a wrong password must not count as being on the Wi-Fi, and what a box says about its passwords
. /lab/phones.sh; house; phone p1 6 50 old-password-1 $A; phone p2 7 51 wrong-password $A; check "right one is in" "$(on p1 40)" yes
h() { timeout ${2:-6} ssh -T -i /etc/dropbear/rk_signal root@192.168.3.$(num $1) </dev/null 2>/dev/null > /tmp/h; tail -1 /tmp/h; }
export HOME=/root; mac1=$(ip netns exec p1 cat /sys/class/net/w0/address); mac2=$(ip netns exec p2 cat /sys/class/net/w0/address)
r=; for i in 1 2 3; do h archer 8 >/dev/null; r="$r$(cat /tmp/h)"; done
check "the right phone counts" "$(echo "$r" | grep -c "$mac1" | sed 's/[1-9][0-9]*/yes/')" yes; check "the wrong one never does" "$(echo "$r" | grep -c "$mac2")" 0; echo "      the wrong one tried $(grep -c 'Trying to associate' /tmp/p2.wpa) times"
f() { h $1 | sed 's/.*"second": \([^,]*\), "kept": \([a-z]*\).*/\1 \2/'; }
check "one password" "$(f jio)" "null false"; password new new-password-2 >/dev/null; check "two passwords" "$(f jio)" '"new" false'
check "an unknown order does nothing" "$(timeout 6 ssh -T -i /etc/dropbear/rk_signal root@192.168.3.4 'state; touch /root/hacked' </dev/null 2>/dev/null; at jio 'ls /root/hacked 2>/dev/null')" no
check "restart says ok" "$(timeout 6 ssh -T -i /etc/dropbear/rk_signal root@192.168.3.4 restart </dev/null 2>/dev/null)" ok; sleep 5; check "and it goes down" "$(ping -q -c2 -W1 192.168.3.4 >/dev/null 2>&1 && echo up || echo down)" down
