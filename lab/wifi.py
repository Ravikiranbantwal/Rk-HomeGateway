# Three pretend Wi-Fi boxes with real Wi-Fi software, in one emulator: Archer - Extender - Jio box, linked by Wi-Fi as at home, and a phone.
# The Wi-Fi cards are pretend ones (mac80211_hwsim). Everything here has made-up passwords. Run as root in WSL:
#   python3 wifi.py prep        once, after a change
#   python3 wifi.py PART        runs lab/wifi/PART.sh in it. Parts can run at the same time
# /home/build/rk-wifi/host is the official OpenWrt 25.12.7 (the version of the Archer) with kmod-mac80211-hwsim, kmod-veth, wpad-basic-mbedtls, iw-full
import os, re, shutil, subprocess, sys
RK = os.environ.get('RK') or os.path.dirname(os.path.dirname(os.path.abspath(__file__))); W = '/home/build/rk-wifi'; NEW = '/home/build/rk-img/rk-router-snapshot-r0-5706a14-x86-64-generic-rootfs.tar.gz'
def sh(c):
    r = subprocess.run(['sh', '-c', c], capture_output=True, text=True)
    if r.returncode: raise SystemExit(f'{c}\n{r.stdout}{r.stderr}')
    return r.stdout.strip()
text = lambda f: open(f, encoding='utf-8').read().replace('\r', '')
def iface(name, radio, **o): return f"config wifi-iface '{name}'\n\toption device '{radio}'\n" + ''.join(f"\toption {k} '{v}'\n" for k, v in o.items())
def radio(name, phy, band): return f"config wifi-device '{name}'\n\toption type 'mac80211'\n\toption phy 'phy{phy}'\n\toption band '{band}'\n\toption channel '{36 if band == '5g' else 1}'\n\toption htmode '{'VHT80' if band == '5g' else 'HT20'}'\n\toption country 'IN'\n"
HOME = dict(network='lan', mode='ap', ssid='Home-WiFi', encryption='psk2', key='old-password-1'); LINK = {**HOME, 'mode': 'sta', 'wds': '1'}
GUEST = dict(network='rkguest', mode='ap', ssid='Guest-WiFi', encryption='none')
BOXES = {   # the same names as at home
    'archer': (5, radio('radio0', 0, '5g') + iface('default_radio0', 'radio0', **HOME, wds='1') + radio('radio1', 1, '2g') + iface('default_radio1', 'radio1', **HOME) + iface('rk_guest', 'radio1', **GUEST)),
    'ext': (2, radio('radio0', 2, '2g') + radio('radio1', 3, '5g') + iface('link5', 'radio1', **LINK, macaddr='42:00:00:00:03:00') + iface('home5', 'radio1', **HOME, macaddr='02:00:00:00:03:00') + iface('home2', 'radio0', **HOME) + iface('rk_guest', 'radio0', **GUEST)),
    'jio': (4, radio('radio0', 4, '2g') + iface('default_radio0', 'radio0', **HOME) + radio('radio1', 5, '5g') + iface('default_radio1', 'radio1', **HOME) + iface('link5', 'radio1', **LINK, bssid='02:00:00:00:03:00', macaddr='42:00:00:00:05:00') + iface('rk_guest', 'radio0', **GUEST))}   # the Jio box joins the Extender
def prep():
    r = W + '/root'; shutil.rmtree(r, ignore_errors=True); sh(f'cp -a {W}/host {r}; mkdir -p {r}/boxes {r}/lab; rm -f {r}/etc/resolv.conf')
    for box, (ip, wifi) in BOXES.items():
        d = f'{r}/boxes/{box}'; sh(f'cp -a {W}/host {d}; rm -rf {d}/lib/modules/*' if box == 'archer' else f'mkdir {d}; tar xzf {NEW} -C {d}; rm -rf {d}/lib/modules/* {d}/lib/firmware/*; rm -f {d}/etc/uci-defaults/99-rk-router {d}/etc/rc.d/S*rk-* {d}/etc/rc.d/S*wan-failover')
        put = lambda f, body, mode=0o600: (os.makedirs(os.path.dirname(f'{d}/{f}'), exist_ok=True), open(f'{d}/{f}', 'w').write(body), os.chmod(f'{d}/{f}', mode))
        put('etc/config/wireless', wifi); sh(f'rm -f {d}/etc/rc.d/S*firewall {d}/etc/rc.d/S*dnsmasq {d}/etc/rc.d/S*odhcpd {d}/etc/rc.d/S*sysntpd {d}/etc/rc.d/S*uhttpd')
        ports = "\tlist ports 'eth0'\n" if box == 'archer' else ''
        put('etc/config/network', f"config interface 'loopback'\n\toption device 'lo'\n\toption proto 'static'\n\toption ipaddr '127.0.0.1/8'\nconfig device\n\toption name 'br-lan'\n\toption type 'bridge'\n{ports}config interface 'lan'\n\toption device 'br-lan'\n\toption proto 'static'\n\toption ipaddr '192.168.3.{ip}/24'\n\toption gateway '192.168.3.1'\nconfig device\n\toption name 'br-guest'\n\toption type 'bridge'\nconfig interface 'rkguest'\n\toption device 'br-guest'\n\toption proto 'none'\n")
        for f in ('rk-hear', 'rk-box'):
            if os.path.exists(f'{RK}/files/usr/sbin/{f}'): put('usr/sbin/' + f, text(f'{RK}/files/usr/sbin/{f}'), 0o755)
        if box == 'ext':   # the helper that makes the link of the Jio box at home
            t = text(f'{RK}/setup/jio-wds.sh'); t = re.sub(r"(?m)^GX='[^']*'.*", "GX='42:00:00:00:05:00'", t).replace('phy1-ap0', 'phy3-ap0').replace('/tmp/sysinfo/board_name', '/etc/lab-board'); put('etc/lab-board', 'dasan,h660gm-a'); put('usr/sbin/jio-wds', t, 0o755)
            put('etc/init.d/jio-wds', t.split("<<'W'\n")[1].split('\nW\n')[0] + '\n', 0o755); os.symlink('../init.d/jio-wds', f'{d}/etc/rc.d/S96jio-wds')
        put('usr/sbin/rk-password.lab', text(f'{RK}/files/usr/sbin/rk-password'), 0o755)
        put('usr/sbin/rk-channels.lab', text(f'{RK}/files/usr/sbin/rk-channels'), 0o755)
        p = f'{d}/etc/shadow'; t = re.sub(r'^root:[^:]*:', 'root:*:', open(p).read(), flags=re.M); open(p, 'w').write(t)
    # tools of this Linux for the emulator: bash, namespaces
    for tool in ('bash', 'unshare', 'nsenter', 'ip', 'timeout', 'python3', 'sleep'):
        t = os.path.realpath(sh(f'which {tool}')); os.makedirs(r + '/deb/bin', exist_ok=True); shutil.copy(t, f'{r}/deb/bin/{tool}')
        for lib in re.findall(r'(/\S+)', sh(f'ldd {t}')): os.makedirs(r + os.path.dirname(lib), exist_ok=True); shutil.copy(lib, r + lib)
    for f in os.listdir(RK + '/lab/wifi'): p = f'{r}/lab/{f}'; open(p, 'w').write(text(f'{RK}/lab/wifi/{f}')); os.chmod(p, 0o755)
    g = f'{r}/boxes/ext/lab/signal'; os.makedirs(g + '/new/usr/sbin')   # the installer, as it goes to the Extender
    for f in ('signal-install.sh', 'keep-address.sh'): open(f'{g}/{f}', 'w').write(text(f'{RK}/home-install/{f}'))
    for f in ('rk-hear', 'rk-box'): open(f'{g}/new/usr/sbin/{f}', 'w').write(text(f'{RK}/files/usr/sbin/{f}'))
    os.makedirs(g + '/new/etc/init.d'); open(g + '/new/etc/init.d/rk-watch', 'w').write(text(f'{RK}/files/etc/init.d/rk-watch'))
    sh(f'mkfs.ext4 -q -F -d {r} {W}/root.ext4 600M'); print('ready')
if sys.argv[1] == 'prep': prep(); sys.exit()
q = f'timeout {(sys.argv + ["75"])[2]} qemu-system-x86_64 -machine q35,accel=kvm -cpu host -m 700 -smp 2 -nographic -nic none -no-reboot -kernel {W}/dl/openwrt-25.12.7-x86-64-generic-kernel.bin -append "root=/dev/vda rw rootwait console=ttyS0 loglevel=4 panic=1 init=/lab/init.sh part={sys.argv[1]}" -drive file={W}/root.ext4,format=raw,if=virtio,snapshot=on'
out = subprocess.run(['sh', '-c', q], stdin=subprocess.DEVNULL, capture_output=True).stdout.decode('utf-8', 'replace').replace('\r', '')
print(out[out.find('LAB:'):] if 'LAB:' in out else out[-3000:]); 'LAB: end' in out or print('IT DID NOT FINISH')
