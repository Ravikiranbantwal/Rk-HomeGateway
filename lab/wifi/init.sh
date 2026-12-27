#!/deb/bin/bash
# First program in the emulator: makes the Wi-Fi cards, starts the three boxes as containers, and then runs the part.
export PATH=/deb/bin:/usr/sbin:/usr/bin:/sbin:/bin
mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t devtmpfs dev /dev 2>/dev/null; mkdir -p /dev/pts /dev/shm; mount -t devpts pts /dev/pts; mount -t tmpfs tmp /tmp; mkdir -p /tmp/netns /run 2>/dev/null; mount -t tmpfs run /run 2>/dev/null; mkdir -p /run/netns /var/run; ln -s /run/netns /var/run/netns
echo "LAB: started"
modprobe veth; modprobe mac80211; insmod /lib/modules/*/mac80211_hwsim.ko radios=8; for i in 1 2 3 4 5 6 7 8 9; do [ -e /sys/class/ieee80211/phy7 ] && break; sleep .3; done
ls /sys/class/ieee80211 | tr '\n' ' '; echo
ip link set lo up; ip link add cable type veth peer name plug
box() {   # name, its Wi-Fi cards
	local b=$1 d=/boxes/$1; shift
	bad=${bad:-0}; ip netns add $b 2>/dev/null; for p in "$@"; do [ ! -e /sys/class/ieee80211/phy$p ] || iw phy phy$p set netns name $b; done
	for i in $(ip netns exec $b iw dev | awk '/Interface/{print $2}'); do ip netns exec $b iw dev $i del; done   # after a power cut
	[ $b != archer ] || { ip link set plug netns $b; ip netns exec $b ip link set plug name eth0; }
	mkdir -p $d/proc $d/sys $d/dev $d/tmp
	# no /proc/kmsg: the boxes share one kernel here, and three log services reading it block each other
	ip netns exec $b unshare -m -p -u -i --fork bash -c "mount -t proc proc $d/proc; mount -t sysfs sys $d/sys; mount -t tmpfs dev $d/dev; for n in null zero random urandom tty console kmsg; do touch $d/dev/\$n; mount --bind /dev/\$n $d/dev/\$n; done; mount --bind /dev/null $d/dev/console; mount --bind /dev/null $d/proc/kmsg; mkdir $d/dev/pts $d/dev/shm; mount -t devpts pts $d/dev/pts; mount -t tmpfs tmp $d/tmp; hostname $b; exec env -i container=lxc PATH=/usr/sbin:/usr/bin:/sbin:/bin chroot $d /sbin/init" > /tmp/$b.log 2>&1 < /dev/null &
}
pid() { local i; for i in /proc/[0-9]*; do [ "$(readlink $i/root 2>/dev/null)" = /boxes/$1 ] && [ "$(awk '/^NSpid/{print $NF}' $i/status 2>/dev/null)" = 1 ] && echo ${i#/proc/}; done | head -1; }
at() { local p=$(pid $1); [ -n "$p" ] || { echo "no $1"; return 1; }; shift; nsenter -t $p -m -n -p -u -i -r -w /bin/sh -c "$*"; }
boxes() { box archer 0 1; box ext 2 3; box jio 4 5; ip addr add 192.168.3.1/24 dev cable; ip addr add 192.168.3.210/24 dev cable; ip link set cable up; }
now() { local t=$EPOCHREALTIME; echo $(( ${t/./} / 1000 )); }
since() { echo $(( $(now) - $1 )); }
wait_ping() { local t=$(now); while ! ping -q -c1 -W1 $1 >/dev/null 2>&1; do [ $(since $t) -lt ${2:-60}000 ] || { echo "no answer from $1 in ${2:-60} s"; return 1; }; done; echo "$1 answers after $(since $t) ms"; }
part=$(sed 's/.*part=\([a-z0-9]*\).*/\1/' /proc/cmdline)
. /lab/$part.sh
echo "RESULT $part: $([ "$bad" = 0 ] && echo ALL PASSED || echo "$bad FAILED")"; echo "LAB: end"; sync; echo o > /proc/sysrq-trigger; sleep 5
