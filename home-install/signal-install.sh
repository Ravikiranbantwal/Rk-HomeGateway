#!/bin/sh
# Shows the Wi-Fi signal of every device on the RK page. /tmp/signal has this script and new/ (the new files), and also
# hosts (identities of the boxes) on the laptop, or rk_signal.pub (key of the laptop) on a box.
#   key      on the laptop, first: makes the key and shows its public half
#   box ID   on a Wi-Fi box. ID is the network card of the laptop, which the box has to let in
#   laptop   on the laptop, last: the page
#   update   on any of them, when it is installed already: only the files in new/
#   undo     everything back. Happens by itself after 10 minutes, unless /tmp/signal/keep exists by then
cd /tmp/signal || exit 1
KEYS=/etc/dropbear/authorized_keys
begin() {   # files that will change
	[ -z "$(uci changes)" ] || { echo "unsaved settings on this box"; exit 1; }
	rm -rf old keep undone; mkdir old; chmod 700 old; echo "$@" > changed
	for f in "$@"; do mkdir -p old/$(dirname $f); [ ! -f /$f ] || cp -p /$f old/$f; done
	echo $(( $(cut -d. -f1 /proc/uptime) + ${KEEP_SECONDS:-600} )) > until
	(sh /tmp/signal/signal-install.sh wait >/dev/null 2>&1 </dev/null &)
}
save() { for f in "$@"; do grep -qx "$f" /etc/sysupgrade.conf || echo "$f" >> /etc/sysupgrade.conf; done; }
set -e
case $1 in
key)
	[ -s /etc/dropbear/rk_signal ] || dropbearkey -t ed25519 -f /etc/dropbear/rk_signal >/dev/null 2>&1
	dropbearkey -y -f /etc/dropbear/rk_signal | grep '^ssh-' | cut -d' ' -f1,2;;
box)
	grep -q '^ssh-ed25519 ' rk_signal.pub; [ ${#2} = 17 ]
	fire=etc/config/firewall; uci get firewall.rk_pages.src_mac | grep -qi "$2" && fire=
	begin usr/sbin/rk-hear etc/dropbear/authorized_keys etc/sysupgrade.conf $fire
	cat new/usr/sbin/rk-hear > /usr/sbin/rk-hear; chmod 755 /usr/sbin/rk-hear
	[ -z "$(tail -c 1 $KEYS)" ] || echo >> $KEYS
	echo "command=\"/usr/sbin/rk-hear\",no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty $(cat rk_signal.pub) rk-signal" >> $KEYS
	save /usr/sbin/rk-hear
	[ -z "$fire" ] || { uci add_list firewall.rk_pages.src_mac="!$2"; uci commit firewall; fw4 check 2>&1 | tail -1; fw4 -q reload; }
	echo installed;;
laptop)
	[ "$(grep -c '^192.168.3.[245] ssh-ed25519 ' hosts)" = 3 ]; [ -s /etc/dropbear/rk_signal ]; ucode -c -o /dev/null new/usr/share/rpcd/ucode/rk.uc
	begin usr/sbin/rk-signal usr/share/rpcd/ucode/rk.uc www/rk/index.html root/.ssh/known_hosts etc/sysupgrade.conf etc/config/firewall
	for f in usr/sbin/rk-signal usr/share/rpcd/ucode/rk.uc www/rk/index.html; do cat new/$f > /$f; done; chmod 755 /usr/sbin/rk-signal
	cat hosts > /root/.ssh/known_hosts; save /usr/sbin/rk-signal /etc/dropbear/rk_signal
	# The boxes trust the laptop, so nobody may go through it to their pages.
	uci -q batch <<-U
		set firewall.rk_through=rule
		set firewall.rk_through.name='Router-pages-not-through-here'
		set firewall.rk_through.src='lan'
		set firewall.rk_through.dest='lan'
		set firewall.rk_through.proto='tcp'
		set firewall.rk_through.dest_ip='192.168.3.0/29'
		set firewall.rk_through.dest_port='22 80 443'
		set firewall.rk_through.target='REJECT'
		commit firewall
	U
	fw4 check 2>&1 | tail -1; fw4 -q reload; /etc/init.d/rpcd restart; echo installed;;
update)
	files=$(cd new; find . -type f | cut -c3-); fire=; [ ! -f new/etc/init.d/rk-limits ] || fire='etc/config/firewall etc/config/dhcp'
	air=; [ ! -f new/usr/sbin/rk-box ] || [ "$(uci -q get wireless.link5.mode) $(uci -q get wireless.home5.mode)" != 'sta ap' ] || [ -n "$(uci -q get wireless.home5.macaddr)" ] || air=etc/config/wireless   # the extender, once
	begin $files etc/sysupgrade.conf $fire $air
	for f in $files; do
		if [ ! -f /$f ]; then mkdir -p /$(dirname $f); : > /$f; case $f in usr/sbin/* | etc/init.d/*) chmod 755 /$f;; esac; fi
		cat new/$f > /$f; save /$f
	done
	[ ! -f new/usr/sbin/rk-lines ] || save /etc/rk-lines /etc/rk-history.json   # so the history is in the backups
	for s in $(ls new/etc/init.d 2>/dev/null); do /etc/init.d/$s enable; /etc/init.d/$s restart; save /etc/rc.d/S??$s; done
	[ -z "$fire" ] || { uci set firewall.rkguest_dns.dest_port='53 5301-5399'; uci commit firewall; fw4 check 2>&1 | tail -1; fw4 -q reload   # guests with limits
		uci set dhcp.@dnsmasq[0].max_ttl=60; uci commit dhcp; /etc/init.d/dnsmasq restart; }   # devices forget old addresses after a minute
	[ ! -f new/usr/share/rpcd/ucode/rk.uc ] || /etc/init.d/rpcd restart
	[ -z "$air" ] || sh keep-address.sh
	echo installed;;
wait)
	while [ "$(cut -d. -f1 /proc/uptime)" -lt "$(cat until)" ]; do sleep 3; done
	[ -f keep ] || [ -f undone ] || sh /tmp/signal/signal-install.sh undo;;
undo)
	logger -t rk-signal "putting everything back"; touch undone
	set +e   # go on with the rest, whatever happens
	new=; for s in $(ls new/etc/init.d 2>/dev/null); do [ -f old/etc/init.d/$s ] || new="$new $s"; done
	for s in $new; do /etc/init.d/$s stop; /etc/init.d/$s disable; done
	for s in $(ls old/etc/init.d 2>/dev/null); do /etc/init.d/$s stop; done   # the newer one takes its own things away
	for f in $(cat changed); do if [ -f old/$f ]; then cat old/$f > /$f; else rm -f /$f; fi; done
	rmdir /usr/share/rk/limits 2>/dev/null || true
	for s in $(ls old/etc/init.d 2>/dev/null); do /etc/init.d/$s restart; done
	[ ! -f old/etc/config/dhcp ] || /etc/init.d/dnsmasq restart
	[ ! -f old/etc/config/wireless ] || wifi reload
	[ ! -f old/etc/config/firewall ] || fw4 -q reload
	[ ! -f old/usr/share/rpcd/ucode/rk.uc ] || /etc/init.d/rpcd restart
	case $new in *rk-lines*) sleep 1; nft delete table inet rk_use; rm -rf /tmp/rk-use.json /tmp/rk-lines /etc/rk-use.json /etc/rk-lines;; esac;;
esac
