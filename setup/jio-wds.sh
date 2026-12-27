#!/bin/sh
# Runs on the Airtel extender (192.168.3.2), OpenWrt.
#   sh jio-wds.sh test   set the Jio box's link type now. No Wi-Fi restart. A reboot undoes it.
#   sh jio-wds.sh keep   same, and keep doing it after restarts. Run only after "test" worked.
#   sh jio-wds.sh undo   remove everything this script added.
#   sh jio-wds.sh show   only look.
GX='02:00:00:00:00:04'   # the 5 GHz address of the Jio box
AP='phy1-ap0'
L='phy1-ap0.jio'
BR='br-lan'
NET=${NET:-/sys/class/net}
R=${R:-}
case "$(cat ${BOARD:-/tmp/sysinfo/board_name} 2>/dev/null)" in
	dasan,h660gm-a*) ;;
	*) echo "STOPPED: this is not the extender. Nothing was changed."; exit 1 ;;
esac
on() { iw dev "$1" station dump 2>/dev/null | grep -qi "$GX"; }
show() {
	if on $L; then echo "Jio box: on its own WDS link ($L)"
	elif on $AP; then echo "Jio box: connected the old way ($AP). Its phones get no internet."
	else echo "Jio box: not connected to the extender."; fi
	for d in $L $AP; do iw dev $d station dump 2>/dev/null | grep -i -A20 "$GX" | grep -E 'signal:|tx bitrate|rx bitrate'; done
	[ -e $NET/$BR/brif/$L ] && echo "The link is joined to the network."
	[ -e $R/etc/init.d/jio-wds ] && echo "Set to work after restarts: yes" || echo "Set to work after restarts: no"
}
drop() { ip link set $L down 2>/dev/null; iw dev $L del 2>/dev/null; }
link() {
	drop
	iw dev $AP interface add $L type __ap_vlan addr "$(cat $NET/$AP/address)" 4addr on || return 1
	ip link set $L up || { drop; return 2; }
	iw dev $AP station set $GX vlan "$(cat $NET/$L/ifindex)" || { drop; return 3; }
	ip link set $L master $BR 2>/dev/null || brctl addif $BR $L || { drop; return 4; }
	on $L || { drop; return 5; }
	return 0
}
case "${1:-test}" in
show) show ;;
watch)
	while sleep 5; do
		# A link partner that lost power jams the 5 GHz radio until it is removed (5 minutes by default).
		i=$(iw dev $L station dump 2>/dev/null | awk '/inactive time/{print $3; exit}')
		if [ "${i:-0}" -gt 30000 ]; then
			ubus call hostapd.$AP del_client "{'addr':'$GX','reason':4,'deauth':true,'ban_time':0}" >/dev/null 2>&1
			logger -t jio-wds "Jio box silent for 30 seconds, removed"
			continue
		fi
		on $AP || continue
		sleep 3
		on $AP || continue
		if link; then logger -t jio-wds "Jio box moved to its WDS link"
		else logger -t jio-wds "could not move the Jio box, step $?"; sleep 30; fi
	done ;;
test|keep)
	n=0
	while ! on $AP && ! on $L && [ $n -lt 30 ]; do n=$((n+1)); sleep 2; done
	if ! on $L; then
		on $AP || { echo "STOPPED: the Jio box is not connected to the extender. Nothing was changed."; exit 1; }
		link; e=$?
		[ $e = 0 ] || { echo "NO: the extender refused at step $e. Nothing was kept."; exit 1; }
	fi
	show
	n=0; ok=
	while [ $n -lt 20 ]; do n=$((n+1)); ping -q -c1 -W2 192.168.3.4 >/dev/null 2>&1 && { ok=1; break; }; done
	[ -n "$ok" ] && echo "Jio box (192.168.3.4) answers." || echo "Jio box (192.168.3.4) does not answer yet."
	if [ "$1" = keep ]; then
		[ "$0" -ef $R/usr/sbin/jio-wds ] || cp "$0" $R/usr/sbin/jio-wds
		cat > $R/etc/init.d/jio-wds <<'W'
#!/bin/sh /etc/rc.common
START=96
USE_PROCD=1
start_service() {
	procd_open_instance
	procd_set_param command /bin/sh /usr/sbin/jio-wds watch
	procd_set_param respawn 3600 5 0
	procd_close_instance
}
W
		chmod 755 $R/usr/sbin/jio-wds $R/etc/init.d/jio-wds
		for f in /usr/sbin/jio-wds /etc/init.d/jio-wds; do
			grep -qx "$f" $R/etc/sysupgrade.conf 2>/dev/null || echo "$f" >> $R/etc/sysupgrade.conf
		done
		$R/etc/init.d/jio-wds enable; $R/etc/init.d/jio-wds restart
		echo "KEPT: it will also work after restarts."
	else
		echo "TEST ONLY: now try a phone on the Jio box. A reboot of the extender undoes this."
	fi ;;
undo)
	[ -e $R/etc/init.d/jio-wds ] && { $R/etc/init.d/jio-wds stop; $R/etc/init.d/jio-wds disable; }
	ubus call hostapd.$AP del_client "{'addr':'$GX','reason':5,'deauth':true,'ban_time':0}" >/dev/null 2>&1
	drop
	[ -e $R/etc/sysupgrade.conf ] && sed -i '/jio-wds$/d' $R/etc/sysupgrade.conf
	rm -f $R/etc/init.d/jio-wds $R/usr/sbin/jio-wds
	echo "UNDONE" ;;
*) echo "Use: test, keep, undo or show" ;;
esac

