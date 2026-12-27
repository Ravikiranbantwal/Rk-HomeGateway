# The normal way: new password, both work, old one off, and on again
. /lab/phones.sh; house; phone p1 6 50 old-password-1 $A;
check "phone with the old password is in" "$(on p1)" yes; watch p1; sleep 1; password new new-password-2
check "said done" "$(said)" "done  "; check "the old phone was never dropped" "$(grep -c CTRL-EVENT-DISCONNECTED /tmp/p1.wpa)" 0; count p1
phone p2 7 51 new-password-2 $J 2412; check "all boxes answer" "$(all_up)" 524; check "the new password works, on the last box" "$(on p2 40)" yes
check "the links use the new one" "$(for b in ext jio; do at $b 'uci get wireless.link5.key'; done | sort -u)" new-password-2; check "the password is not left behind" "$(ls /tmp/rk-password.key /tmp/rk-password.now 2>/dev/null)" ""
password only; check "said done" "$(said)" "done  "; check "all boxes answer" "$(all_up)" 524; check "the new phone is in" "$(on p2 40)" yes; check "the old phone is out" "$(on p1 8)" no
check "only one password is left" "$(for b in archer ext jio; do at $b 'uci show wireless' ; done | grep -c 'old-password\|wifi-station')" 0
