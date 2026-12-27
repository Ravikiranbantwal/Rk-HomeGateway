#!/bin/sh
# On the pretend laptop: asks for the next change of the password right when the one before ends, 7 times
go() { ubus call rk password '{"act":"again"}' | grep -q true || echo refused; }
st() { sed 's/.*"step": "\([a-z]*\)".*/\1/' /tmp/rk-password.json; }
i=0; while ubus call rk devices | grep -qE '"(asking|silent)"' && [ $i -lt 20 ]; do i=$((i+1)); sleep 1; done; rm -f /tmp/rk-password.json; go; for n in 1 2 3 4 5 6 7; do
	i=0; until [ "$(st)" = done ] || [ $i = 3000 ]; do ubus call rk devices > /dev/null; i=$((i+1)); done; [ $i -lt 3000 ] || break
	go; sleep 1; echo "$n: after $i looks, then 1 s later: $(st) $(pgrep -f sbin/rk-password | wc -l) running"
done
cat /tmp/rk-password.json; ls /tmp/rk-password*; logread | grep -iE 'rpcd|ucode|password' | tail -5
