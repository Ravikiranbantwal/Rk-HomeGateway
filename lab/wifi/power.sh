# The Extender loses its power while it moves its link, and then the whole house does
. /lab/phones.sh; house
(until grep -q '"step": "link", "box": "2"' /tmp/rk-password.json 2>/dev/null; do sleep .1; done; sleep 3; kill -9 $(pid ext); echo "      power cut on the Extender"; sleep 3; box ext 2 3) &
password new new-password-2; echo "      all boxes: $(all_up)"; wait_ping 192.168.3.2 60; wait_ping 192.168.3.4 60; check "all boxes answer" "$(all_up)" 524; for b in archer ext jio; do echo "      $b: $(at $b '/usr/sbin/rk-box state')"; done
password cancel; check "cancel works afterwards" "$(said)" "done  "; check "settings are exactly as before" "$(same)" "archer ext jio "; check "all boxes answer" "$(all_up)" 524
