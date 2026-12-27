# The Archer loses the new password in the middle, so the link of the Extender can't come up with it
. /lab/phones.sh; house; phone p1 6 50 old-password-1 $A; check "old phone in" "$(on p1)" yes
(until grep -q '"step": "link", "box": "2"' /tmp/rk-password.json 2>/dev/null; do sleep .1; done; at archer 'for s in $(uci show wireless | sed -n "s/^wireless\.\([^.=]*\)=wifi-station$/\1/p"); do uci delete wireless.$s; done; uci commit wireless; wifi reload'; echo "      the new password is gone on the Archer") &
password new new-password-2; check "it says which box" "$(said)" "stopped 2 failed"; check "all boxes answer" "$(all_up)" 524; check "settings are exactly as before" "$(same)" "archer ext jio "; check "the old phone was never dropped" "$(grep -c CTRL-EVENT-DISCONNECTED /tmp/p1.wpa)" 0
