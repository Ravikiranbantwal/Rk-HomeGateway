# A box that is off, wrong passwords, and a power cut in the middle
. /lab/phones.sh; house; bad=0; QUIET=1
for p in short "$(printf '%064d' 1)" old-password-1; do password new "$p" >/dev/null; echo "      ${#p} letters: $(said)"; done; check "wrong ones change nothing" "$(same)" "archer ext jio "
kill -9 $(pid jio); sleep 2; password new new-password-2; check "a box that is off: nothing begins" "$(said)" "stopped 4 silent"; check "nothing was changed" "$(for b in archer ext; do at $b 'uci show wireless'; done | grep -c new-password)" 0
box jio 4 5; wait_ping 192.168.3.4 40
