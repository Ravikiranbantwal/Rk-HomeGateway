# The old one on again, and off again
. /lab/phones.sh; house; phone p1 6 50 old-password-1 $X
for b in archer ext jio; do at $b "sed -i 's/old-password-1/new-password-2/' /etc/config/wireless; (umask 077; echo old-password-1 > /etc/rk-wifi-old); wifi reload"; done; sleep 8; wait_ping 192.168.3.4 30; phone p2 7 51 new-password-2 $A; check "new phone in" "$(on p2 40)" yes; check "old phone out" "$(on p1 6)" no
password again; check "said done" "$(said)" "done  "; check "the old phone is in again" "$(on p1 40)" yes; check "the new phone was never dropped" "$(grep -c CTRL-EVENT-DISCONNECTED /tmp/p2.wpa)" 0; check "a second change is refused now" "$(password new third-password-3 >/dev/null; said)" "stopped 5 two"
password only; check "said done" "$(said)" "done  "; check "the old phone is out" "$(on p1 8)" no; check "the new phone is in" "$(on p2 40)" yes; check "all boxes answer" "$(all_up)" 524
