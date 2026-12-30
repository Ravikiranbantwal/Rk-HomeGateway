#!/bin/sh
# In the lab: the pretend Archer plays all three Wi-Fi boxes. This is rk-hear and rk-box of each, by the address that was called.
b=$(echo "$SSH_CONNECTION" | awk '{ print $3 }'); b=${b##*.}; D=/tmp/fake/$b; mkdir -p $D; umask 077; up() { cut -d. -f1 /proc/uptime; }
get() { cat $D/$1 2>/dev/null || echo "$2"; }
gone() { [ $(up) -lt "$(get down 0)" ] || { [ $b = 4 ] && [ $(up) -lt "$(cat /tmp/fake/2/down 2>/dev/null || echo 0)" ]; }; }   # the Jio box hangs on the extender
gone && exit 0
main=$(get main lab-old-key); second=$(get second); kind=$(get kind -); mark() { [ -z "$1" ] && echo - || printf %s "$1" | sha256sum | cut -c1-8; }
case $SSH_ORIGINAL_COMMAND in
'') i=0; while [ $i -lt 20 ] && ! gone; do i=$((i + 1)); kind=$(get kind -); [ "$kind" = - ] && k=null || k="\"$kind\""
	echo "{ \"on\": $(($(up) - $(get boot 0))), \"memory\": [ 1000, 2000 ], \"heat\": null, \"link\": null, \"heard\": [ $(get heard) ], \"second\": $k, \"kept\": $([ -f $D/old ] && echo true || echo false), \"trouble\": $(get trouble null), \"did\": $(get did null) }"; sleep 3; done;;
state) echo "$(get state 'ok -') $kind $(mark "$main") $(mark "$second")";;
look) sleep 3; [ -f $D/deaf ] && echo no || { [ -f $D/off ] && echo off || cat $D/look; };;
'channel '*) echo "$b $SSH_ORIGINAL_COMMAND" >> /tmp/fake/orders; r=ok; [ "$(get broken)" != channel ] || r=failed; echo 'busy channel' > $D/state; echo ok; (sleep 3; echo "$r channel" > $D/state) >/dev/null 2>&1 </dev/null &;;
restart) echo ok; echo $(($(up) + 25)) > $D/down; echo $(($(up) + 15)) > $D/boot;;
*) a=$SSH_ORIGINAL_COMMAND; echo "$b $a" >> /tmp/fake/orders; r=ok; [ "$(get broken)" != $a ] || r=failed
	[ $r = failed ] || case $a in
	add) IFS= read -r key; printf '%s' "$key" > $D/second; echo new > $D/kind;;
	link) printf '%s' "$second" > $D/link;; back) rm -f $D/link;; drop) [ $kind != new ] || rm -f $D/second $D/kind;;
	only) [ $kind != new ] || { printf '%s' "$main" > $D/old; printf '%s' "$second" > $D/main; }; rm -f $D/second $D/kind;;
	again) cp $D/old $D/second; echo old > $D/kind;; *) echo no; exit;; esac
	echo "busy $a" > $D/state; echo ok; (sleep 1; echo "$r $a" > $D/state) >/dev/null 2>&1 </dev/null &;;
esac
