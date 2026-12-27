# The laptop is cut off in the middle, one time while the new password is added, one time while the old one is turned off
. /lab/phones.sh; house; n() { grep -c "$1" /tmp/rk-password.json; }
chop() { local i=0; until grep -q "\"step\": \"$1\", \"box\": \"$2\"" /tmp/rk-password.json 2>/dev/null; do sleep .2; done; sleep $3; kill -9 $(pgrep -f 'rk-password.sh') 2>/dev/null; echo "      cut off at $1 $2"; }
echo new-password-2 > /tmp/rk-password.key; sh /tmp/rk-password.sh new 5 2 4 & chop add 2 0; sleep 14
password only; check "turning off is refused" "$(said | cut -d' ' -f1,3)" "stopped mixed"; password cancel; check "taking back works" "$(said)" "done  "; check "exactly as before" "$(same)" "archer ext jio "; check "all boxes answer" "$(all_up)" 524
password new new-password-2; check "new one works" "$(said)" "done  "; sh /tmp/rk-password.sh only 5 2 4 & chop only 2 0; sleep 16
password cancel; check "taking back is refused" "$(said | cut -d' ' -f1,3)" "stopped mixed"; check "all boxes answer" "$(all_up)" 524
password only; check "turning off again works" "$(said)" "done  "; check "all boxes answer" "$(all_up)" 524; check "no old one is left" "$(for b in archer ext jio; do at $b 'uci show wireless' ; done | grep -c 'old-password\|wifi-station')" 0
