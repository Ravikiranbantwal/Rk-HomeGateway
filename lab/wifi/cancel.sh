# Changed my mind, with a strange password
. /lab/phones.sh; house; S=$(cat /lab/strange); phone p1 6 50 old-password-1 $X; check "old phone in" "$(on p1)" yes
password new "$S"; phone p2 7 51 "$S" $A; check "said done" "$(said)" "done  "; check "it is saved as typed" "$(at jio 'uci get wireless.link5.key')" "$S"; check "a phone joins with it" "$(on p2 40)" yes
password cancel; check "said done" "$(said)" "done  "; check "settings are exactly as before" "$(same)" "archer ext jio "; check "the phone on the Extender: dropped once for each move of the link" "$(grep -c CTRL-EVENT-DISCONNECTED /tmp/p1.wpa)" 2; check "and it is back" "$(on p1 40)" yes; check "the strange one is out" "$(on p2 6)" no; check "all boxes answer" "$(all_up)" 524
