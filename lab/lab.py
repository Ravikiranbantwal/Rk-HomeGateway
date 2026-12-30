# A pretend house on the PC: two emulated boxes with the real settings (laptop and Archer), two providers and some phones.
# Run as root in WSL:  python3 lab.py prep        once, after a change
#                      python3 lab.py takeover|cable|providers|restarts|crashes|rules      these can run at the same time
import glob, os, re, shutil, signal, socket, struct, subprocess, sys, tarfile, threading, time
RK = os.environ.get('RK') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVED = os.environ['RK_BACKUPS']; BACK = SAVED + '/before-admin-2026-12-25'   # settings of the real boxes. They are private, so they are not in this repository
IMG = '/home/build/rk-img/rk-router-snapshot-r0-5706a14-x86-64-generic-'   # kernel.bin and rootfs.tar.gz of the newest build
W = os.environ.get('RK_LAB', '/home/build/rk-lab'); R = W + '/laptop'
def sh(c, ok=True):
    r = subprocess.run(['sh', '-c', c], capture_output=True, text=True)
    if ok and r.returncode: raise SystemExit(f'{c}\n{r.stdout}{r.stderr}')
    return r.stdout.strip()

NORULE = '''sed -i "s/nft -f - <</cat > \\/tmp\\/lane-rule <</" /etc/hotplug.d/iface/60-rk-lane
'''   # the kernel of the pretend Archer cannot do this rule, the real one can: here it is only written to a file
def prep():
    shutil.rmtree(W, ignore_errors=True); os.makedirs(W)
    for box, back in (('laptop', '192.168.3.210.tar.gz'), ('archer', '192.168.3.1-before-provider-lock.tar.gz')):
        d = f'{W}/{box}'; os.makedirs(d); sh(f'tar xzf {IMG}rootfs.tar.gz -C {d}')
        t = tarfile.open(f'{BACK}/{back}')
        for f in ('network', 'dhcp', 'firewall'): open(f'{d}/etc/config/{f}', 'wb').write(t.extractfile('etc/config/' + f).read())
        os.remove(d + '/etc/uci-defaults/99-rk-router')
    text = lambda f: open(f, encoding='utf-8').read().replace('\r', '')
    ids = re.findall(r"!([0-9A-Fa-f:]{17})", open(W + '/archer/etc/config/firewall').read())[:2]
    open(W + '/ids', 'w').write('\n'.join(ids))
    ld = f'{R}/lib/ld-musl-x86_64.so.1 --argv0 dropbearkey --library-path {R}/lib:{R}/usr/lib {R}/usr/sbin/dropbear -t ed25519 -f '
    pub = lambda key: re.search(r'ssh-ed25519 \S+', sh(f'mkdir -p {os.path.dirname(key)}; rm -f {key}; {ld}{key}'))[0]
    mine, host = pub(f'{W}/laptop/etc/dropbear/rk_sync'), pub(f'{W}/archer/etc/dropbear/dropbear_ed25519_host_key')
    devices = "cat > /tmp/home-devices <<'L'\n" + ''.join(f'{m} {n}\n' for m, n in ((ids[0], 'PC'), (ids[1], 'Phone1'), ('02:00:00:00:00:31', 'iPhone'), ('02:00:00:00:01:01', 'RK-Router hide'), ('02:00:00:00:02:01', 'Archer hide'))) + 'L\n'
    def put(box, name, body, mode=0o755): p = f'{W}/{box}/{name}'; os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w').write(body); os.chmod(p, mode)
    for box in ('laptop', 'archer'):
        for f in ('usr/sbin/rk-gate', 'etc/init.d/rk-gate', 'usr/sbin/wan-failover', 'etc/init.d/wan-failover'): put(box, f, text(f'{RK}/files/{f}'))
        for s, l in (('rk-gate', 'S96rk-gate'), ('wan-failover', 'S95wan-failover')): sh(f'ln -sfn ../init.d/{s} {W}/{box}/etc/rc.d/{l}')
    put('laptop', 'usr/sbin/rk-sync', text(f'{RK}/files/usr/sbin/rk-sync')); put('archer', 'usr/sbin/rk-list', text(f'{RK}/files/usr/sbin/rk-list'))
    put('laptop', 'root/.ssh/known_hosts', f'192.168.3.5 {host}\n', 0o600)
    put('archer', 'etc/dropbear/authorized_keys', f'command="/usr/sbin/rk-list",no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty {mine} rk-sync\n', 0o600)
    for f in ('cut.nft', 'cut-guest.nft', 'guest-speed.nft', 'guests.sh'): put('laptop', 'usr/share/rk/' + f, text(f'{RK}/files/usr/share/rk/{f}'), 0o644)
    for f in ('usr/share/rpcd/ucode/rk.uc', 'usr/share/rpcd/acl.d/rk.json', 'www/rk/index.html', 'etc/config/rk'): put('laptop', f, text(f'{RK}/files/{f}'), 0o644)
    args = 'set -- ' + ' '.join(ids) + '\n'
    lock = args + text(RK + '/setup/admin-only.sh') + text(RK + '/setup/admin-only-provider.sh')
    # the emulator has cable cards in place of the two Wi-Fi networks
    put('laptop', 'etc/uci-defaults/50-lab', lock + devices + 'uci set network.rktest.device=eth1\n(\n' + text(RK + '/setup/setup-main.sh') + text(RK + '/setup/setup-guest-lane.sh') + 'uci add_list network.rk_lane.ports=eth2\n) > /tmp/setup.log 2>&1; echo "setup $?" >> /tmp/setup.log\nuci commit\nexit 0\n')
    put('archer', 'etc/uci-defaults/50-lab', lock + devices + '(\n' + text(RK + '/setup/setup-backup.sh') + 'LANE="5 6"; CABLE=0; RADIO=\n' + text(RK + '/setup/setup-guest-box.sh') + NORULE + 'uci add_list network.@device[0].ports=eth1; uci add_list network.rk_lane.ports=eth2; uci set network.labg=device; uci set network.labg.name=eth2; uci set network.labg.isolate=1\n) > /tmp/setup.log 2>&1; echo "setup $?" >> /tmp/setup.log\nuci commit\nexit 0\n')
    for box in ('laptop', 'archer'): p = f'{W}/{box}/etc/shadow'; t = re.sub(r'^root:[^:]*:', 'root:*:', open(p).read(), flags=re.M); open(p, 'w').write(t)   # without this anybody may log in, unlike at home
    put('archer', 'etc/dnsmasq.conf', 'dhcp-broadcast\n', 0o644)
    # what the home install uses, with the files as they are at home before it
    HI = RK + '/home-install'; S = RK + '/lab/old/before-home'
    for box, back, setup in (('laptop', '192.168.3.210.tar.gz', 'setup-main.sh'), ('archer', '192.168.3.1-before-provider-lock.tar.gz', 'setup-backup.sh')):
        t = tarfile.open(f'{BACK}/{back}'); z = 'root/trial/'
        for f in ('install', 'undo'): put(box, f'{z}{f}.sh', text(f'{HI}/{box}-{f}.sh'))
        for f in ('network', 'dhcp', 'firewall'): put(box, f'{z}old/{f}', t.extractfile('etc/config/' + f).read().decode(), 0o600)
        put(box, z + 'old/sysupgrade.conf', '# mine\n', 0o644); put(box, z + setup, text(f'{RK}/setup/{setup}')); put(box, z + 'admin-only-provider.sh', text(RK + '/setup/admin-only-provider.sh'))
        put(box, z + 'home-devices', devices.split("'L'\n")[1][:-2], 0o644); put(box, z + 'admins', ' '.join(ids), 0o600)
        # the emulator has cable cards in place of the Wi-Fi networks
        if box == 'laptop': p = f'{W}/laptop/{z}undo.sh'; q = open(p).read(); assert q.count('/etc/init.d/network reload') == 1; open(p, 'w').write(q.replace('/etc/init.d/network reload', 'uci set network.rktest.device=eth1; uci set network.rkguest.device=eth2; uci commit network; /etc/init.d/network reload'))
        os.makedirs(f'{W}/{box}/root/trial/new/etc/init.d', exist_ok=True); os.makedirs(f'{W}/{box}/root/trial/new/usr/sbin', exist_ok=True)
        for f in ('usr/sbin/rk-gate', 'etc/init.d/rk-gate') + (('usr/sbin/rk-sync', 'usr/sbin/wan-failover', 'etc/init.d/wan-failover') if box == 'laptop' else ('usr/sbin/rk-list',)): put(box, f'{z}new/{f}', text(f'{RK}/files/{f}'))
    put('archer', 'root/trial/old/authorized_keys', 'ssh-ed25519 AAAA pc\n', 0o600); put('archer', 'root/trial/rk_sync.pub', mine); put('laptop', 'root/trial/archer-key', host)
    put('laptop', 'root/trial/old/rk', text(f'{S}/etc/config/rk'), 0o600)
    for f, p in (('rk.uc', 'usr/share/rpcd/ucode/rk.uc'), ('cut.nft', 'usr/share/rk/cut.nft'), ('index.html', 'www/rk/index.html')): put('laptop', 'root/trial/old/' + f, text(f'{S}/{p}'), 0o644); put('laptop', 'root/trial/new/' + p, text(f'{RK}/files/{p}'), 0o644)
    for box, x in (('laptop', 'setup-guest-lane.sh'), ('archer', 'setup-guest-box.sh')):
        for f in ('guest-install.sh', 'guest-undo.sh'): put(box, 'root/guest/' + f, text(f'{HI}/{f}'))
        put(box, 'root/guest/setup.sh', text(f'{RK}/setup/{x}') + ('uci add_list network.rk_lane.ports=eth2\n' if box == 'laptop' else 'uci add_list network.rk_lane.ports=eth2; uci set network.labg=device; uci set network.labg.name=eth2; uci set network.labg.isolate=1\n' + NORULE))
    for f in ('usr/share/rpcd/ucode/rk.uc', 'www/rk/index.html'): put('laptop', 'root/guest/new/' + f, text(f'{RK}/files/{f}'), 0o644); put('laptop', 'root/guest-page-before/' + f, text(f'{RK}/lab/old/before-lane/{f}'), 0o644)
    shutil.copy(f'{W}/laptop/etc/dropbear/rk_sync', f'{W}/laptop/root/trial/new-key')
    put('laptop', 'usr/sbin/rk-signal', text(f'{RK}/files/usr/sbin/rk-signal'))
    for f in ('usr/sbin/rk-lines', 'etc/init.d/rk-lines', 'usr/share/rk/use.nft'): put('laptop', f, text(f'{RK}/files/{f}'), 0o644 if f.endswith('nft') else 0o755)
    sh(f'ln -sfn ../init.d/rk-lines {W}/laptop/etc/rc.d/S95rk-lines')
    for f in ('usr/sbin/rk-lines', 'etc/init.d/rk-lines', 'usr/share/rk/use.nft', 'usr/share/rpcd/ucode/rk.uc', 'usr/share/rpcd/acl.d/rk.json', 'www/rk/index.html'): put('laptop', 'root/use/new/' + f, text(f'{RK}/files/{f}'), 0o644)
    for f in ('usr/share/rpcd/ucode/rk.uc', 'usr/share/rpcd/acl.d/rk.json', 'www/rk/index.html'): put('laptop', 'root/use/before/' + f, text(f'{RK}/lab/old/before-use/{f}'), 0o644)
    put('laptop', 'root/use/signal-install.sh', text(f'{HI}/signal-install.sh'))
    NEW = ['etc/init.d/rk-limits', 'usr/sbin/rk-limits-google'] + ['usr/share/rk/limits/' + x for x in ('always', 'youtube', 'games')]
    for f in NEW: put('laptop', f, text(f'{RK}/files/{f}'), 0o644 if 'share' in f else 0o755)
    sh(f'ln -sfn ../init.d/rk-limits {W}/laptop/etc/rc.d/S96rk-limits')
    OLD = ['usr/share/rpcd/ucode/rk.uc', 'usr/share/rpcd/acl.d/rk.json', 'www/rk/index.html']
    for f in NEW + OLD: put('laptop', 'root/limits/new/' + f, text(f'{RK}/files/{f}'), 0o644)
    for f in OLD: put('laptop', 'root/limits/before/' + f, text(f'{RK}/lab/old/before-limits/{f}'), 0o644)
    put('laptop', 'root/limits/signal-install.sh', text(f'{HI}/signal-install.sh'))
    put('laptop', 'etc/init.d/rk-hours', text(f'{RK}/files/etc/init.d/rk-hours')); sh(f'ln -sfn ../init.d/rk-hours {W}/laptop/etc/rc.d/S96rk-hours')
    for f in ['etc/init.d/rk-hours'] + OLD: put('laptop', 'root/hours/new/' + f, text(f'{RK}/files/{f}'), 0o644)
    for f in OLD: put('laptop', 'root/hours/before/' + f, text(f'{RK}/lab/old/before-hours/{f}'), 0o644)
    put('laptop', 'root/hours/signal-install.sh', text(f'{HI}/signal-install.sh'))
    for f in ['etc/init.d/rk-hours'] + OLD: put('laptop', 'root/time/new/' + f, text(f'{RK}/files/{f}'), 0o644); put('laptop', 'root/time/before/' + f, text(f'{RK}/lab/old/before-time/{f}'), 0o755 if 'init.d' in f else 0o644)
    put('laptop', 'root/time/signal-install.sh', text(f'{HI}/signal-install.sh'))
    for f in ['etc/init.d/rk-lines', 'usr/sbin/rk-lines', 'usr/share/rk/use.nft'] + OLD:
        for d, x in (('new', 'files'), ('before', 'lab/old/before-history')): put('laptop', f'root/past/{d}/{f}', text(f'{RK}/{x}/{f}'), 0o755 if 'rk-lines' in f else 0o644)
    put('laptop', 'root/past/signal-install.sh', text(f'{HI}/signal-install.sh'))
    days = {time.strftime('%Y-%m-%d', time.localtime(time.time() - 86400 * i)): {ids[0].lower(): [i * 1000000, 5, 60], **{f'02:00:00:00:09:{n}': [123456789, 1234567, 3600] for n in range(10, 30)}} for i in range(1, 36)}
    put('laptop', 'root/past/days', __import__('json').dumps(days), 0o644)   # made-up days before today, for the history
    for box, new in (('laptop', ('usr/sbin/rk-signal', 'usr/share/rpcd/ucode/rk.uc', 'www/rk/index.html')), ('archer', ('usr/sbin/rk-hear',))):
        put(box, 'root/signal/signal-install.sh', text(f'{HI}/signal-install.sh'))
        for f in new: put(box, 'root/signal/new/' + f, text(f'{RK}/files/{f}'), 0o644); put(box, 'root/before-boxes/new/' + f, text(f'{RK}/lab/old/before-boxes/{f}'), 0o644)
    put('archer', 'root/wifi/fake', text(f'{RK}/lab/fake-box.sh'), 0o755)
    put('laptop', 'root/wifi/quick.sh', text(f'{RK}/lab/quick.sh'), 0o755)
    for box, new, old in (('archer', ['usr/sbin/rk-hear', 'usr/sbin/rk-box'], ['usr/sbin/rk-hear']), ('laptop', ['usr/sbin/rk-password'] + OLD, OLD)):
        for f in new: put(box, 'root/wifi/new/' + f, text(f'{RK}/files/{f}'), 0o644)
        for f in old: put(box, 'root/wifi/before/' + f, text(f'{RK}/lab/old/before-wifi/{f}'), 0o755 if 'sbin' in f else 0o644)
    for box, new, old in (('archer', ['usr/sbin/rk-hear', 'usr/sbin/rk-box', 'etc/init.d/rk-watch'], ['usr/sbin/rk-hear', 'usr/sbin/rk-box']), ('laptop', ['usr/sbin/rk-channels'] + OLD, OLD)):
        for f in new: put(box, 'root/four/new/' + f, text(f'{RK}/files/{f}'), 0o644)
        for f in old: put(box, 'root/four/before/' + f, text(f'{RK}/lab/old/before-four/{f}'), 0o755 if 'sbin' in f else 0o644)
    put('laptop', 'usr/sbin/rk-channels', text(f'{RK}/files/usr/sbin/rk-channels')); put('laptop', 'usr/sbin/rk-password', text(f'{RK}/files/usr/sbin/rk-password'))
    v, i = ids[1].lower(), '02:00:00:00:00:31'; put('archer', 'root/signal/made-up', f'''#!/bin/sh
m='"memory":[16000,55000]'; case "${{SSH_CONNECTION% 22}}" in *.5) d='{{"on":9000,'$m',"heat":null,"link":null,"heard":[{{"mac":"{v}","signal":-47,"band":"5 GHz","ago":900}},{{"mac":"{i}","signal":-81,"band":"2.4 GHz","ago":90000}}]}}';; *.2) d='{{"on":147000,'$m',"heat":69,"link":{{"signal":-52,"speed":585}},"heard":[]}}';; *) d='{{"on":95000,'$m',"heat":46,"link":{{"signal":-58,"speed":780}},"heard":[{{"mac":"{i}","signal":-64,"band":"5 GHz","ago":300}},{{"mac":"rubbish"}}]}}';; esac
n=0; while [ $n -lt 20 ]; do echo "$d"; sleep 3; n=$((n+1)); done
''')
    for f in ('usr/share/rpcd/ucode/rk.uc', 'www/rk/index.html'): put('laptop', 'root/signal-before/' + f, text(f'{RK}/lab/old/before-signal/{f}'), 0o644)
    for box in ('laptop', 'archer'): sh(f'mkfs.ext4 -q -d {W}/{box} {W}/{box}.ext4 400M')
    # a new pendrive: the image as it is, plus the newest settings backup of the laptop, not restored yet
    sh(f'mkdir {W}/fresh; tar xzf {IMG}rootfs.tar.gz -C {W}/fresh'); new = max(glob.glob(SAVED + '/after-*/laptop.tar.gz'), key=os.path.getmtime); shutil.copy(new, f'{W}/fresh/root/settings.tar.gz')
    sh(f'mkfs.ext4 -q -d {W}/fresh {W}/fresh.ext4 400M'); print('settings for the new pendrive:', new.split('/')[-2])
    print('ready', ids and 'with the two admin IDs')

if sys.argv[1] == 'prep': prep(); sys.exit()
PART = sys.argv[1]; L = 'lab' + PART[:3]; LD = f'{R}/lib/ld-musl-x86_64.so.1 --library-path {R}/lib:{R}/usr/lib'
T = f'{W}/{PART}'; shutil.rmtree(T, ignore_errors=True); os.makedirs(T); IDS = open(W + '/ids').read().split()
procs = []; fails = []
def ns(n, c, ok=True): return sh(f'ip netns exec {L}{n} {c}', ok)
def bg(n, c):
    p = subprocess.Popen(f'exec ip netns exec {L}{n} {c}', shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); procs.append(p); return p
def check(name, ok, info=''):
    print(('PASS  ' if ok else 'FAIL  ') + name + (f'   {info}' if info != '' else ''), flush=True)
    if not ok: fails.append(name)
PHONES = {'pc': IDS[0], 'phone1': IDS[1], 'iphone': '02:00:00:00:00:31', 'new': '02:00:00:00:00:32', 'stranger': '02:00:00:00:00:33'}

def net():
    open(T + '/web.py', 'w').write('import http.server,sys,time\nclass H(http.server.BaseHTTPRequestHandler):\n    def log_message(s,*a): pass\n    def do_GET(s):\n        if s.path=="/big":\n            b=b"x"*9000000; s.send_response(200); s.send_header("Content-Length",str(len(b))); s.end_headers(); s.wfile.write(b); return\n        if s.path=="/slow":\n            s.send_response(200); s.end_headers()\n            for i in range(300): s.wfile.write(b"x"*99); s.wfile.flush(); time.sleep(.2)\n            return\n        b=s.client_address[0].encode(); s.send_response(200); s.send_header("Content-Length",str(len(b))); s.end_headers(); s.wfile.write(b)\nhttp.server.ThreadingHTTPServer((sys.argv[1],int(sys.argv[2])),H).serve_forever()\n')
    for n in ['sw', 'air', 'act', 'net', 'rkt', 'rkg', *PHONES]: sh(f'ip netns del {L}{n}', False); sh(f'ip netns add {L}{n}'); ns(n, 'ip link set lo up')
    ns('sw', 'ip link add sw type bridge vlan_filtering 1 vlan_default_pvid 0'); ns('sw', 'ip link set sw up')
    def port(name, vlans):
        ns('sw', f'ip link set {name} master sw'); ns('sw', f'ip link set {name} up')
        for v in vlans.split(','): ns('sw', f'bridge vlan add dev {name} vid ' + v)
    for t in ('archer', 'laptop', 'lapt1', 'lapt2', 'arch1', 'arch2'): ns('sw', f'ip tuntap add {t} mode tap')
    port('archer', '1,2,3,4'); port('laptop', '1 pvid untagged,2,3,4')
    def cable(n, vid):
        sh(f'ip link add p{n} netns {L}sw type veth peer name c0 netns {L}{n}'); port('p' + n, f'{vid} pvid untagged'); ns(n, 'ip link set c0 up')
    cable('air', 2); cable('act', 3)
    for p, m in PHONES.items(): cable(p, 1); ns(p, f'ip link set c0 address {m}')
    for i, n, m in ((1, 'rkt', '02:00:00:00:00:41'), (2, 'rkg', '02:00:00:00:00:42')):
        ns('sw', f'ip link add b{i} type bridge'); sh(f'ip link add p{n} netns {L}sw type veth peer name c0 netns {L}{n}')
        for d in (f'lapt{i}', 'p' + n): ns('sw', f'ip link set {d} master b{i} up')
        ns('sw', f'ip link set b{i} up'); ns(n, f'ip link set c0 address {m} up')
    for a in ('1.1.1.1', '8.8.8.8', '203.0.113.10', '1.1.1.3', '1.0.0.3', '93.184.216.34', '216.239.38.120'): ns('net', f'ip addr add {a}/32 dev lo')
    for i, n in ((1, 'air'), (2, 'act')):   # the providers: both use 192.168.1.1, like yours
        sh(f'ip link add i{n} netns {L}net type veth peer name u0 netns {L}{n}'); ns('net', f'ip addr add 10.9.{i}.1/30 dev i{n}'); ns('net', f'ip link set i{n} up')
        ns(n, f'ip addr add 10.9.{i}.2/30 dev u0'); ns(n, 'ip link set u0 up'); ns(n, 'ip addr add 192.168.1.1/24 dev c0'); ns(n, f'ip route add default via 10.9.{i}.1')
        ns(n, 'sysctl -qw net.ipv4.ip_forward=1'); ns(n, "nft 'add table ip n; add chain ip n p { type nat hook postrouting priority 100; }; add rule ip n p oifname u0 masquerade'")
        bg(n, f'{LD} {R}/usr/sbin/dnsmasq -k -C /dev/null --user=root --port=0 --pid-file= --dhcp-leasefile={T}/{n}.leases --dhcp-range=192.168.1.2,192.168.1.50,1h --dhcp-authoritative')
        bg(n, f'python3 {T}/web.py 192.168.1.1 80')
    for ips, more in (('1.1.1.1,8.8.8.8,203.0.113.10', ''), ('1.1.1.3,1.0.0.3', ' --address=/bad.example/0.0.0.0')): bg('net', f'{LD} {R}/usr/sbin/dnsmasq -k -C /dev/null --user=root --no-resolv --pid-file= --bind-interfaces --listen-address={ips} --address=/#/93.184.216.34{more}')   # the second one is the family filter
    bg('net', f'python3 {T}/web.py 1.1.1.1 443'); bg('net', f'python3 {T}/web.py 216.239.38.120 443'); bg('net', f'python3 {T}/web.py 203.0.113.10 80')
    open(T + '/got.sh', 'w').write(f'#!/bin/sh\n[ "$1" = bound ] || [ "$1" = renew ] || exit 0\nip addr flush dev $interface; ip addr add $ip/24 dev $interface; ip route replace default via $router\necho "$ip $router $dns $serverid" > {T}/$OUT\n'); os.chmod(T + '/got.sh', 0o755)

GUESTS = {'gext': '02:00:00:00:00:51', 'gjio': '02:00:00:00:00:52', 'garc': '02:00:00:00:00:53'}   # guests on the Wi-Fi of the extender, the Jio box and the Archer
def house():   # the other boxes: the extender hangs on the Archer, the Jio box on the extender, each with home and guest Wi-Fi
    for n in ('ext', 'jio', 'exth', *GUESTS): sh(f'ip netns del {L}{n}', False); sh(f'ip netns add {L}{n}'); ns(n, 'ip link set lo up')
    def wire(a, x, b, y): sh(f'ip link add {x} netns {L}{a} type veth peer name {y} netns {L}{b}'); ns(a, f'ip link set {x} up'); ns(b, f'ip link set {y} up')
    def join(n, br, *ports): ns(n, f'ip link show {br} >/dev/null 2>&1 || ip netns exec {L}{n} ip link add {br} type bridge'); [ns(n, f'ip link set {x} master {br}') for x in ports]; ns(n, f'ip link set {br} up')
    ns('sw', 'ip link add ba type bridge'); wire('sw', 'pext', 'ext', 'up0'); join('sw', 'ba', 'arch1', 'pext'); ns('sw', 'ip link set arch1 up')
    ns('sw', 'ip link add bg type bridge'); wire('sw', 'pgarc', 'garc', 'c0'); join('sw', 'bg', 'arch2', 'pgarc'); ns('sw', 'ip link set arch2 up')
    wire('ext', 'home0', 'exth', 'c0'); wire('ext', 'guest0', 'gext', 'c0'); wire('ext', 'down0', 'jio', 'up0'); wire('jio', 'guest0', 'gjio', 'c0')
    for n, v, ports in (('ext', 5, ('up0', 'home0', 'down0')), ('jio', 6, ('up0',))):
        join(n, 'br-lan', *ports); ns(n, f'ip link add link br-lan name lane type vlan id {v}'); ns(n, 'ip link set lane up'); join(n, 'br-guest', 'lane', 'guest0')
        ns(n, f'ip addr add 192.168.3.{2 if n == "ext" else 4}/24 dev br-lan')
    for p, m in {**GUESTS, 'exth': '02:00:00:00:00:54'}.items(): ns(p, f'ip link set c0 address {m}')

def lease(p, old=None):   # joins like a phone does (asks for its old address if it had one), returns ip, gateway, DNS, who gave it
    ns(p, 'ip addr flush dev c0')
    f = f'{T}/{p}.ip'
    if os.path.exists(f): os.remove(f)
    sh(f'OUT={p}.ip ip netns exec {L}{p} {LD} {R}/bin/busybox udhcpc -i c0 -x hostname:{p}-phone -n -q -f -t 5 -T 2 {'-r ' + old if old else ''} -s {T}/got.sh', False)
    return open(f).read().split() if os.path.exists(f) else None

class VM:
    def __init__(s, box, disk=None): s.box, s.disk, s.sock = box, disk or box, f'{T}/{box}.ser'; s.start()
    def start(s):
        if os.path.exists(s.sock): os.remove(s.sock)
        mac = '02:00:00:00:01:01' if s.box == 'laptop' else '02:00:00:00:02:01'
        n = f'-netdev tap,id=n0,ifname={s.box},script=no,downscript=no -device virtio-net-pci,netdev=n0,mac={mac}'
        n += ''.join(f' -netdev tap,id=n{i},ifname={s.box[:4]}{i},script=no,downscript=no -device virtio-net-pci,netdev=n{i},mac=02:00:00:00:0{1 if s.box == "laptop" else 2}:1{i}' for i in (1, 2))
        s.q = bg('sw', f'qemu-system-x86_64 -machine q35,accel=kvm -cpu host -m 256 -smp 1 -kernel {IMG}kernel.bin -append "root=/dev/vda rootwait console=ttyS0" -drive file={W}/{s.disk}.ext4,format=raw,if=virtio,snapshot=on {n} -display none -serial unix:{s.sock},server,nowait')
        for _ in range(300):
            time.sleep(.1)
            try: s.c = socket.socket(socket.AF_UNIX); s.c.connect(s.sock); break
            except OSError: pass
        s.buf = ''; s.n = 0; s.on = False; threading.Thread(target=s.drain, args=(s.c,), daemon=True).start()
    def drain(s, c):   # always read the screen, or the emulator waits for us
        try:
            while (d := c.recv(65536)):
                if c is s.c: s.dec = getattr(s, 'dec', None) or __import__('codecs').getincrementaldecoder('utf-8')('replace'); s.buf = (s.buf + s.dec.decode(d))[-200000:]
        except OSError: pass
    def read(s, pat, t):
        end = time.time() + t
        while time.time() < end:
            m = re.search(pat, s.buf)
            if m: return m
            time.sleep(.05)
    def login(s):
        if s.on: return
        if not s.read('Please press Enter to activate', 60): print(s.buf[-1500:]); raise SystemExit(s.box + ' did not start')
        time.sleep(1); s.c.sendall(b'\n'); s.read(r'root@[\w()-]*:.*# ', 10); s.on = True; s.run('dmesg -n 1'); s.disk == 'fresh' or s.run('i=0; while [ $i -lt 60 ] && ! pgrep rk-gate >/dev/null; do sleep 1; i=$((i+1)); done', 70)
    def run(s, cmd, t=15):
        s.login(); s.n += 1; s.buf = ''; s.c.sendall(f'echo BEG""IN{s.n}; {cmd}; echo EN""D{s.n}=$?\n'.encode())
        if not s.read(rf'END{s.n}=\d+', t): return 'NO ANSWER'
        return s.buf.replace('\r', '').split(f'BEGIN{s.n}\n', 1)[-1].split(f'END{s.n}=')[0].strip()
    def cut(s): os.killpg(s.q.pid, signal.SIGKILL); s.q.wait(); s.on = False   # pulls the power

WHO = {'02:00:00:00:01:01': 'laptop', '02:00:00:00:02:01': 'archer'}
class Watch:   # a phone that asks "who has the gateway" and opens a new website connection all the time
    def __init__(s, p='iphone'):
        s.p, s.log, s.arp = p, f'{T}/{p}.log', f'{T}/{p}.arp'
        open(T + '/watch.py', 'w').write('''import socket,sys,time,threading,struct
me=open('/sys/class/net/c0/address').read().strip() if 0 else sys.argv[3]
m=bytes.fromhex(me.replace(':','')); ip=socket.inet_aton(sys.argv[4]); gw=socket.inet_aton('192.168.3.1')
def web():
    f=open(sys.argv[1],'w',buffering=1)
    while 1:
        t=time.time(); r='-'
        try:
            c=socket.create_connection(('203.0.113.10',80),timeout=.8); c.sendall(b'GET / HTTP/1.0\\r\\n\\r\\n'); c.settimeout(.8); d=b''
            while (x:=c.recv(999)): d+=x
            r=d.split(b'\\r\\n\\r\\n')[1].decode()
        except (OSError,IndexError): pass
        f.write(f'{t:.2f} {r}\\n'); time.sleep(max(0,.4-(time.time()-t)))
threading.Thread(target=web,daemon=True).start()
s=socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(0x0806)); s.bind(('c0',0)); f=open(sys.argv[2],'w',buffering=1)
while 1:
    s.send(b'\\xff'*6+m+b'\\x08\\x06'+struct.pack('!HHBBH',1,0x800,6,4,1)+m+ip+b'\\0'*6+gw); t=time.time(); got=set()
    while (left:=t+.5-time.time())>0:
        s.settimeout(left)
        try: d=s.recv(99)
        except OSError: break
        if d[20:22]==b'\\0\\2' and d[28:32]==gw: got.add(d[22:28].hex(':'))
    f.write(f"{t:.2f} {','.join(sorted(got)) or '-'}\\n")
''')
        a = lease(p); s.ip = a[0]; s.pr = bg(p, f'python3 {T}/watch.py {s.log} {s.arp} {PHONES[p]} {s.ip}')
    def rows(s, f, since): return [] if not os.path.exists(f) else [(float(a), b) for a, b in (l.split() for l in open(f).read().splitlines() if l.count(' ') == 1) if float(a) >= since]
    def outage(s, since):   # longest time without a working website
        r = s.rows(s.log, since); last, worst = since, 0
        for t, v in r:
            if v != '-': worst = max(worst, t - last); last = t
        return max(worst, time.time() - last if r and r[-1][1] == '-' else 0)
    def via(s): return {'10.9.1.2': 'Airtel', '10.9.2.2': 'ACT'}.get((s.rows(s.log, 0) or [(0, '-')])[-1][1], 'nothing')
    def owner(s): r = s.rows(s.arp, time.time() - 1.6); return '+'.join(sorted({WHO.get(m, m) for _, v in r for m in v.split(',') if m != '-'})) or 'nobody'
    def double(s, since): return sum(.5 for _, v in s.rows(s.arp, since) if ',' in v)
    def wait(s, who, t):
        a = time.time()
        while time.time() - a < t:
            r = s.rows(s.log, time.time() - 2.2)
            if s.owner() == who and len(r) > 2 and all(v != '-' for _, v in r[-3:]): return time.time() - a
            time.sleep(.3)
def web(p, url='http://203.0.113.10/', t=3): return ns(p, f"curl -s -m {t} -o /dev/null -w '%{{http_code}}' {url}", False)

def takeover():
    archer = VM('archer'); check('Archer starts', 'setup 0' in archer.run('cat /tmp/setup.log'), archer.run('cat /tmp/setup.log')); time.sleep(6)
    w = Watch(); check('Archer alone: phone has internet', w.wait('archer', 30) is not None, f'{w.via()}, address {w.ip}')
    lease('pc'); v = lease('phone1')
    t = time.time(); laptop = VM('laptop'); print('      laptop setup:', laptop.run('cat /tmp/setup.log'))
    s = w.wait('laptop', 90); check('laptop takes over by itself', s is not None, f'{time.time()-t:.0f} s after power on, internet away {w.outage(t):.1f} s, two gateways at once {w.double(t)} s')
    if s is None:
        for v in (laptop, archer): print(v.box, v.run('ip -4 addr | grep inet; ip route; logread | grep -E "rk-gate|failover" | tail; pgrep -fl rk-gate; ping -c1 -W2 -I eth0.2 1.1.1.1 | tail -2'))
    a = lease('new'); check('new phone gets its address from the laptop', bool(a) and a[1:] == ['192.168.3.1', '192.168.3.1', '192.168.3.210'], a)
    b = lease('phone1', v[0]); check('phone that comes back keeps its address', bool(b) and b[0] == v[0], b); b = lease('phone1'); check('also if it forgot its old one', bool(b) and b[0] == v[0], b)
    f = archer.run("grep -c 'src=192.168.3.*dst=203.0.113.10' /proc/net/nf_conntrack"); g = laptop.run("grep -c 'src=192.168.3.*dst=203.0.113.10' /proc/net/nf_conntrack")
    q = lambda m: __import__('json').loads(laptop.run('ubus call rk ' + m)); a = q('devices')['line']; pid = laptop.run('pgrep rpcd'); web('iphone', 'http://203.0.113.10/big', 20); time.sleep(2); v = q('speed')['speeds']
    gaps = [y[0] - x[0] for x, y in zip(v, v[1:])]; mb = sum(y[1] * (y[0] - x[0]) for x, y in zip(v, v[1:])) / 8e9; check('the page gets the line, and the traffic of every second', {k: a[k] for k in a if k != 'both'} == {'main': True, 'works': True, 'name': 'Airtel'} and [b['name'] for b in a['both']] == ['Airtel', 'ACT'] and 9 < mb < 10 and max(gaps) < 1300 and min(gaps) > 700, f'{len(v)} values, {min(gaps)} to {max(gaps)} ms apart, {mb:.2f} MB counted of 9'); laptop.run('ip link del eth0.3; sleep 3', 12); check('it goes on when a line disappears', laptop.run('pgrep rpcd') == pid and len(q('speed')['speeds']) > len(v)); laptop.run('ubus call network reload; sleep 4', 12)
    time.sleep(1); check('internet runs through the laptop', int(g or 0) > 0, f'open lines: laptop {g}, archer {f}'); check('Archer still answers on its own address', web('pc', 'http://192.168.3.5/') == '200')
    t = time.time(); laptop.cut(); s = w.wait('archer', 60); check('laptop power pulled: Archer takes over', s is not None, f'internet away {w.outage(t):.1f} s')
    a = lease('new'); check('new phone gets its address from the Archer', bool(a) and a[1] == '192.168.3.1' and a[3].startswith('192.168.3.'), a)
    t = time.time(); laptop.start(); s = w.wait('laptop', 90); check('laptop comes back and takes over again', s is not None, f'internet away {w.outage(t):.1f} s, two gateways {w.double(t)} s')

def cable():
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); time.sleep(5); w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None)
    t = time.time(); ns('sw', 'ip link set laptop down'); s = w.wait('archer', 60); check('laptop cable pulled: Archer takes over', s is not None, f'internet away {w.outage(t):.1f} s')
    time.sleep(12); t = time.time(); ns('sw', 'ip link set laptop up'); s = w.wait('laptop', 90); check('cable back: laptop takes over again', s is not None, f'internet away {w.outage(t):.1f} s, two gateways {w.double(t)} s')
    t = time.time(); laptop.run('poweroff'); s = w.wait('archer', 60); check('laptop switched off normally', s is not None, f'internet away {w.outage(t):.1f} s')

def providers():
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); time.sleep(5); w = Watch(); s = w.wait('laptop', 90); check('laptop is the main router', s is not None, w.via())
    t = time.time(); ns('air', 'ip link set u0 down'); time.sleep(3)
    while w.via() != 'ACT' and time.time() - t < 60: time.sleep(.5)
    check('Airtel internet dies: goes to ACT', w.via() == 'ACT' and w.owner() == 'laptop', f'{w.via()} by {w.owner()}, away {w.outage(t):.1f} s')
    ns('air', 'ip link set u0 up'); ns('air', 'ip route add default via 10.9.1.1'); t = time.time()
    while w.via() != 'Airtel' and time.time() - t < 70: time.sleep(.5)
    check('Airtel is back: returns to Airtel', w.via() == 'Airtel', f'after {time.time()-t:.0f} s, away {w.outage(t):.1f} s')
    for n in ('air', 'act'): ns(n, 'ip link set u0 down')
    time.sleep(40); print('      both providers dead: gateway is', w.owner())
    check('home still has one gateway', w.owner() in ('laptop', 'archer')); check('new phone still gets an address', bool(lease('new')))
    for i, n in ((1, 'air'), (2, 'act')): ns(n, 'ip link set u0 up'); ns(n, f'ip route add default via 10.9.{i}.1')
    t = time.time(); s = w.wait('laptop', 90); check('both back: laptop is the main router again', s is not None, f'after {time.time()-t:.0f} s, longest gap {w.outage(t):.1f} s, two gateways {w.double(t)} s')

def restarts():
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); time.sleep(5); w = Watch(); check('both start together after a power cut', w.wait('laptop', 90) is not None, f'two gateways {w.double(0)} s')
    t = time.time(); archer.cut(); time.sleep(3); archer.start(); archer.login(); time.sleep(3); s = w.wait('laptop', 60)
    check('Archer restarts, laptop stays the main router', s is not None, f'internet away {w.outage(t):.1f} s, two gateways {w.double(t)} s'); time.sleep(8); check('and it is stable', w.owner() == 'laptop' and w.via() == 'Airtel')
    t = time.time(); laptop.c.sendall(b'echo c > /proc/sysrq-trigger\n'); laptop.on = False; s = w.wait('archer', 40); check('laptop system freezes: Archer takes over', s is not None, f'internet away {w.outage(t):.1f} s')
    laptop.cut(); archer.cut(); time.sleep(2); t = time.time(); archer.start(); archer.login(); s = w.wait('archer', 60); check('power cut, laptop stays off: Archer runs the house', s is not None, f'{time.time()-t:.0f} s after start'); time.sleep(10); check('and it is stable', w.owner() == 'archer' and w.via() == 'Airtel')

def crashes():
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); time.sleep(5); w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None)
    def seen(t):   # who had the gateway, in order
        o = []
        for _, v in w.rows(w.arp, t):
            n = '+'.join(WHO.get(m, m) for m in v.split(','))
            if not o or o[-1] != n: o.append(n)
        return ' > '.join(o)
    t = time.time(); laptop.run('for p in $(pidof dnsmasq); do kill -9 $p; done'); time.sleep(20); a = lease('new'); check('address service crashes: starts again, laptop stays', w.owner() == 'laptop' and bool(a), f'{seen(t)}, away {w.outage(t):.1f} s')
    t = time.time(); laptop.run('kill -9 $(pgrep -f "rk-gate main")'); time.sleep(14); check('takeover script crashes: starts again, laptop stays', w.owner() == 'laptop' and laptop.run('pgrep -f "rk-gate main" | grep -c .') not in ('0', ''), f'{seen(t)}, away {w.outage(t):.1f} s')
    t = time.time(); laptop.run('/etc/init.d/dnsmasq stop'); time.sleep(35); check('address service stopped: the laptop starts it again by itself', w.owner() == 'laptop' and bool(lease('new')), f'{seen(t)}, away {w.outage(t):.1f} s')
    t = time.time(); laptop.run('mv /usr/sbin/dnsmasq /root/d; for p in $(pidof dnsmasq); do kill -9 $p; done'); s = w.wait('archer', 60); time.sleep(15); a = lease('new'); check('address service really broken: Archer takes over and keeps it', w.owner() == 'archer' and bool(a), f'{seen(t)}, away {w.outage(t):.1f} s')
    t = time.time(); laptop.run('mv /root/d /usr/sbin/dnsmasq; /etc/init.d/dnsmasq restart'); s = w.wait('laptop', 60); check('repaired: back to the laptop', s is not None, f'{seen(t)}, away {w.outage(t):.1f} s')
    t = time.time(); archer.run('kill -9 $(pgrep -f "rk-gate backup")'); time.sleep(10); laptop.cut(); s = w.wait('archer', 60); check('Archer script crashed before: still takes over', s is not None, f'{seen(t)}, away {w.outage(t):.1f} s')

def rules():
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); time.sleep(5); w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None)
    for p in ('pc', 'phone1', 'rkt', 'rkg'): lease(p)
    pages = {'laptop .1': '192.168.3.1', 'laptop .210': '192.168.3.210', 'Archer .5': '192.168.3.5', 'provider': '192.168.1.1'}
    see = lambda p: [n for n, a in pages.items() if web(p, f'http://{a}/') in ('200', '302', '307')]
    for p in ('pc', 'phone1'): r = see(p); check(p + ' opens all router pages', len(r) == 4, r)
    r = see('iphone'); check('iphone opens none', r == [], r); check('iphone has internet', web('iphone') == '200')
    for p, l, m in (('rkt', 'rk_allowed', '02:00:00:00:00:41'), ('rkg', 'rk_guest', '02:00:00:00:00:42')):
        check(p + ' waiting: no internet', web(p) == '000'); laptop.run(f"nft 'add element inet fw4 {l} {{ {m} timeout 10m }}'")
        r = see(p); check(p + ' with time: internet, no router page', web(p) == '200' and r == [], r)
    k = PHONES['iphone']; o = laptop.run(f"ubus call rk kick '{{\"mac\":\"{k}\"}}'"); check('Kick a phone on Home-WiFi', '"ok": true' in o and web('iphone') == '000' and web('phone1') == '200'); check('kicked phone is still on the home network', ns('iphone', 'ping -c1 -W2 192.168.3.5 >/dev/null && echo ok', False) == 'ok')
    laptop.run(f"ubus call rk let_in '{{\"mac\":\"{k}\",\"net\":\"home\"}}'"); check('Turn back on', web('iphone') == '200')
    print('      errors in the laptop log:', laptop.run("logread | grep -iE 'fw4|nft|rk-gate|rpcd' | grep -iE 'err|fail|not' | tail -5") or 'none')

def guest_tools(laptop):
    do = lambda a, m, x='': '"ok": true' in laptop.run(f"ubus call rk {a} '{{\"mac\":\"{m}\",\"net\":\"guest\"{x}}}'")
    see = lambda net, m: ' '.join(re.findall(r'"(?:state|name|left)": ("[^"]*"|[^,}\s]+)', laptop.run(f"ubus call rk devices | jsonfilter -e '@.boards[@.net=\"{net}\"].devices[@.mac=\"{m}\"]'")))
    H = ',\\"minutes\\":60'.replace('\\', '')
    ping = lambda p, x, o='': ns(p, f'ping -c1 -W1 {o} {x} >/dev/null 2>&1 && echo yes', False) == 'yes'
    return do, see, ping, H

def guests():
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); house(); time.sleep(4); w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None)
    do, see, ping, H = guest_tools(laptop)
    a = {p: lease(p) for p in GUESTS}; check('guests on all three boxes get a guest address', all(x and x[0].startswith('192.168.60.') and x[1] == '192.168.60.1' for x in a.values()), [x and x[0] for x in a.values()])
    h = lease('exth'); lease('pc'); check('a home phone on the extender still gets a home address', h and h[0].startswith('192.168.3.'), h and h[0]); laptop.run("ubus call rk allow '{\"mac\":\"02:00:00:00:00:54\",\"net\":\"home\"}'"); time.sleep(4); check('and has internet after Allow', web('exth') == '200')
    [web(p) for p in GUESTS]; time.sleep(1); check('waiting: no internet, on the guest board with a name', all(web(p) == '000' and 'waiting' in see('guest', m) and p + '-phone' in see('guest', m) for p, m in GUESTS.items()), see('guest', GUESTS['gjio']))
    check('not on the home board', all(see('home', m) == '' for m in GUESTS.values()))
    check('1 hour', all(do('guest', m, H) for m in GUESTS.values()) and [web(p) for p in GUESTS] == ['200'] * 3, see('guest', GUESTS['gext']))
    t = {p: float(ns(p, "curl -s -m 30 -o /dev/null -w '%{time_total}' http://203.0.113.10/big", False)) for p in ('gjio', 'garc')}; v = {p: (9 - .92) * 8 / x for p, x in t.items()}; check('10 Mbps for each guest, after the first 0.9 MB', all(9 < x < 11.2 for x in v.values()), {p: f'{x:.1f} Mbps' for p, x in v.items()})
    d = ns('gjio', 'ping -c 10 -i .2 192.168.60.1', False); q = ns('gjio', 'ping -c 5 -i .2 1.1.1.1', False); check('every packet arrives once', 'DUP' not in q and ' 0% packet loss' in q, re.findall(r'\d+ received.*loss', q))
    pages = ['192.168.60.1', '192.168.3.1', '192.168.3.210', '192.168.3.5', '192.168.1.1', '192.168.3.2']
    check('guest with time opens no router page', all(web(p, f'http://{x}/') not in ('200', '302', '307') for p in GUESTS for x in pages))
    own = ns('pc', "ip -4 -o addr show c0", False).split()[3].split('/')[0]; homes = [own, h[0], '192.168.3.2', '192.168.3.4', '192.168.3.5', '192.168.3.1', '192.168.3.210']
    check('home devices reach each other (so this test works)', ping('exth', own) and ping('pc', h[0]) and ping('pc', '192.168.3.2'))
    check('guest reaches nobody at home', not any(ping(p, x) for p in GUESTS for x in homes))
    for p in GUESTS: ns(p, 'ip addr add 192.168.3.77/24 dev c0')
    check('also not with a made-up home address', not any(ping(p, x, '-I 192.168.3.77') for p in GUESTS for x in homes))
    for p in GUESTS: ns(p, 'ip addr del 192.168.3.77/24 dev c0')
    for v in (1, 4, 5, 6): ns('gext', f'ip link add link c0 name t{v} type vlan id {v}'); ns('gext', f'ip link set t{v} up'); ns('gext', f'ip addr add 192.168.3.7{v}/24 dev t{v}')
    check('also not with its own lane numbers', not any(ping('gext', x, f'-I t{v}') for v in (1, 4, 5, 6) for x in (own, h[0], '192.168.3.1', '192.168.3.5', '192.168.3.2'))); [ns('gext', f'ip link del t{v}') for v in (1, 4, 5, 6)]
    six = {p: set(re.findall(r'from (fe80[0-9a-f:]+)', ns(p, 'ping -6 -c2 -W1 ff02::1%c0', False))) - set(re.findall(r'fe80[0-9a-f:]+', ns(p, 'ip -6 addr show c0', False))) for p in GUESTS}; check('IPv6: nobody answers a guest', not any(six.values()), six if any(six.values()) else '')
    ip = {p: ns(p, 'ip -4 -o addr show c0', False).split()[3].split('/')[0] for p in GUESTS}; check('guests on different boxes cannot see each other', not any(ping(p, ip[o]) for p in GUESTS for o in GUESTS if o != p))

def control():   # the buttons, and what happens to guests when the laptop is off
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); house(); time.sleep(4); w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None)
    do, see, ping, H = guest_tools(laptop); [lease(p) for p in (*GUESTS, 'exth', 'pc')]; own = ns('pc', "ip -4 -o addr show c0", False).split()[3].split('/')[0]; [web(p) for p in GUESTS]; time.sleep(1); laptop.run("ubus call rk allow '{\"mac\":\"02:00:00:00:00:54\",\"net\":\"home\"}'"); check('1 hour for all', all(do('guest', m, H) for m in GUESTS.values()))
    check('Kick', do('kick', GUESTS['gext']) and web('gext') == '000' and web('gjio') == '200', see('guest', GUESTS['gext'])); check('Turn back on', do('let_in', GUESTS['gext']) and web('gext') == '200')
    M = ',"minutes":30'; fire = lambda m: laptop.run(f"nft list set inet fw4 rk_guest | grep -o '{m} timeout [^,}}]*'")
    x = laptop.run(f"ubus call rk devices | jsonfilter -e '@.boards[@.net=\"guest\"].devices[@.mac=\"{GUESTS['garc']}\"].left'"); r = do('guest', GUESTS['garc'], M); y = laptop.run(f"ubus call rk devices | jsonfilter -e '@.boards[@.net=\"guest\"].devices[@.mac=\"{GUESTS['garc']}\"].left'"); check('+30 min goes on top of the time left', r and 1780 < int(y) - int(x) <= 1800 and '1h2' in fire(GUESTS['garc']) and web('garc') == '200', (x, y, fire(GUESTS['garc'])))
    laptop.run('fw4 -q reload; sleep 2'); check('and stays after a restart of the firewall', '1h2' in fire(GUESTS['garc']) and web('garc') == '200', fire(GUESTS['garc'])); check('others keep their time', '1h2' not in fire(GUESTS['gjio']), fire(GUESTS['gjio']))
    check('End now', do('forget', GUESTS['gext']) and web('gext') == '000'); r = do('guest', GUESTS['gext'], M); check('after the end it starts at 30 minutes', r and '1h' not in fire(GUESTS['gext']) and web('gext') == '200', fire(GUESTS['gext'])); do('forget', GUESTS['gext']); m = GUESTS['gjio']; check('Block', do('block', m) and web('gjio') == '000' and 'blocked' in see('guest', m) and not do('guest', m, H), see('guest', m)); check('Unblock', do('let_in', m) and 'waiting' in see('guest', m), see('guest', m))
    check('Allow for good is refused for guests', not do('allow', m)); n0 = [int(x) for x in laptop.run('cat /sys/class/net/eth0/statistics/rx_packets; sleep 5; cat /sys/class/net/eth0/statistics/rx_packets', 20).split()]; check('no packets running in circles', n0[1] - n0[0] < 400, f'{(n0[1]-n0[0])/5:.0f} packets a second')
    laptop.cut(); t = time.time(); o = w.wait('archer', 60)
    while web('exth') != '200' and time.time() - t < 40: pass
    check('laptop off: home has internet from the Archer, also behind the extender', o is not None and web('exth') == '200', f'{time.time() - t:.0f} s after the power was cut'); check('guests have nothing then, and still reach nobody', all(web(p) == '000' for p in GUESTS) and not any(ping(p, x) for p in GUESTS for x in ('192.168.3.1', '192.168.3.5', own)))
    laptop.start(); laptop.login(); w.wait('laptop', 90); lease('garc'); web('garc'); time.sleep(1); check('laptop back: guest can ask again', 'waiting' in see('guest', GUESTS['garc']), see('guest', GUESTS['garc']))
    print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode' | grep -iE 'err|fail' | tail -5") or 'none')

def lane():   # adds Guest-WiFi to running boxes with the real installer, then lets the timer undo it
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); house(); w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None); lease('pc')
    # first back to how home is now: no guest lane, the page of before
    gone = 'for x in rk_lane rk_lane5 rk_lane6 rk_lane_cable labg; do uci -q delete network.$x; done; '
    archer.run('sh -c "nft delete table netdev rk_lane; rm /etc/hotplug.d/iface/60-rk-lane; sed -i /60-rk-lane/d /etc/sysupgrade.conf"; ' + gone + 'uci -q delete network.rkguest; uci -q delete firewall.rkguest; uci commit; ubus call network reload; sleep 3; fw4 -q reload; cp -r /root/guest /tmp/guest', 30)
    laptop.run(gone + 'uci -q delete network.rkguest.device; uci commit; ubus call network reload; sleep 3; fw4 -q reload; cp -r /root/guest-page-before/* /; /etc/init.d/rpcd restart; cp -r /root/guest /tmp/guest', 30)
    state = lambda: [b.run('cat /etc/config/network /etc/config/firewall | md5sum; ls /sys/class/net | grep -cE "br-guest|br-lan[.]|eth0[.]4"; nft list ruleset | grep -v counter | grep -cE "rkguest|rk_lane"; md5sum < /etc/sysupgrade.conf; ls /etc/hotplug.d/iface; [ ! -f /www/rk/index.html ] || cat /www/rk/index.html /usr/share/rpcd/ucode/rk.uc | md5sum') for b in (archer, laptop)]
    before = state(); check('start: no guest lane', all(x.split('\n')[1] == '0' for x in before) and lease('gjio') is None and web('pc') == '200'); t = time.time()
    x = laptop.run('sh /tmp/guest/guest-install.sh 2>&1 | tail -2', 60); check('install on the running laptop', x.endswith('installed'), x)
    x = archer.run('LANE="5 6" CABLE=0 sh /tmp/guest/guest-install.sh 2>&1 | tail -2', 60); check('install on the running Archer', x.endswith('installed'), x)
    check('home did not notice', w.owner() == 'laptop' and web('pc') == '200' and w.outage(t) < 1.5, f'internet away {w.outage(t):.1f} s'); check('Archer did not take the house address back', '192.168.3.1/' not in archer.run('ip -4 addr show dev br-lan'))
    a = [lease(p) for p in GUESTS]; check('guests on all boxes get an address', all(x and x[0].startswith('192.168.60.') for x in a), [x and x[0] for x in a]); m = GUESTS['gjio']
    y = laptop.run(f"ubus call rk guest '{{\"mac\":\"{m}\",\"net\":\"guest\",\"minutes\":30}}'"); check('30 minutes', web('gjio') == '200' and web('gext') == '000', y); check('the file with the rule for the home cable ran', '{ 5,6 }' in archer.run('cat /tmp/lane-rule')); check('lanes are kept apart', archer.run('cat /sys/class/net/br-lan.5/brport/isolated /sys/class/net/br-lan.6/brport/isolated /sys/class/net/eth0.4/brport/isolated').split() == ['1', '1', '0'])
    t = time.time(); [b.run('cut -d. -f1 /proc/uptime > /tmp/guest/until') for b in (archer, laptop)]; [b.run('i=0; while [ ! -f /tmp/guest/undone ] && [ $i -lt 40 ]; do sleep 1; i=$((i+1)); done', 50) for b in (archer, laptop)]
    after = state(); check('undo by the timer: both boxes exactly as before', after == before, '' if after == before else (before, after)); check('undo: home did not notice', w.owner() == 'laptop' and web('pc') == '200' and w.outage(t) < 1.5, f'internet away {w.outage(t):.1f} s'); check('undo: no guest gets in', lease('gjio') is None)

def restore():   # a new pendrive in the laptop, first without and then with the saved settings
    archer = VM('archer'); laptop = VM('laptop', 'fresh'); archer.login(); laptop.login(); house(); w = Watch('phone1');   # the real list does not know the pretend iPhone
    check('house runs on the Archer', w.wait('archer', 60) is not None)
    lease('pc'); time.sleep(15); x = laptop.run('uci get rk.gate.role; pgrep -f /usr/sbin/rk-gate; ip -4 addr | grep -c "192.168.3[.]"; netstat -lnu | grep -c ":67 "'); check('new pendrive stays quiet: no house address, gives out no addresses', x.split() == ['off', '0', '0'] and w.owner() == 'archer' and web('pc') == '200', x)
    x = laptop.run('sysupgrade -r /root/settings.tar.gz && echo done; sync; (sleep 2; reboot) >/dev/null 2>&1 &  true', 30); check('settings put back', 'done' in x, x[-80:]); laptop.on = False; laptop.buf = ''; laptop.disk = 'laptop'; t = time.time(); laptop.login()
    check('laptop is the main router again', w.wait('laptop', 90) is not None, f'{time.time() - t:.0f} s after the restart, internet away {w.outage(t):.1f} s'); lease('pc')
    check('allowed devices have internet', web('pc') == '200' and web('phone1') == '200'); lease('stranger'); check('a device that is not on the list has none', web('stranger') == '000')
    a = [lease(p) for p in GUESTS]; check('guests on all boxes get an address and wait', all(x and x[0].startswith('192.168.60.') for x in a) and all(web(p) == '000' for p in GUESTS), [x and x[0] for x in a])
    do, see, ping, H = guest_tools(laptop); check('30 min or 1 hour works', do('guest', GUESTS['gjio'], H) and web('gjio') == '200')
    check('the RK page opens for the PC, not for others', web('pc', 'http://192.168.3.210/rk/') == '200' and web('stranger', 'http://192.168.3.210/rk/') != '200'); x = laptop.run("ubus call rk devices | jsonfilter -e '@.boards[*].net'; uci show firewall.rk_home.entry | tr ' ' '\\n' | grep -c :; ls /etc/rc.d | grep -cE 'S9[56](rk-gate|wan-failover)'; grep -c '^root:[$]' /etc/shadow; uci changes | wc -l").split()
    check('the page is the newest one', laptop.run('md5sum < /www/rk/index.html; md5sum < /usr/share/rpcd/ucode/rk.uc').split()[::2] == [sh(f'tr -d "\\r" < {RK}/files/{p} | md5sum').split()[0] for p in ('www/rk/index.html', 'usr/share/rpcd/ucode/rk.uc')] and '"speed"' in laptop.run('cat /usr/share/rpcd/acl.d/rk.json'))
    y = laptop.run('ps w | grep -c "[s]bin/rk-lines"; ubus call rk devices > /dev/null; sleep 3; ubus call rk devices > /dev/null; nft list table inet rk_use | grep -c update; ls /tmp/rk-lines | wc -l').split(); check('use of each device and both lines work by themselves after a restore', y == ['2', '2', '2'], y)
    m = PHONES['phone1'].lower(); y = laptop.run('ls /etc/rc.d | grep -c rk-limits; ubus call rk limit \'{"mac":"%s","games":true}\' | grep -c true; nft list map inet rk_limits servers | grep -c 5301; ubus call rk limit \'{"mac":"%s"}\' | grep -c true' % (m, m)).split(); check('limits work after a restore', y == ['1'] * 4, y)
    y = laptop.run('ls /etc/rc.d | grep -c rk-hours; ubus call rk hours \'{"mac":"%s","off":"22:00-06:00"}\' | grep -c true; nft list table inet rk_hours | grep -c %s; ubus call rk hours \'{"mac":"%s"}\' | grep -c true' % (m, m, m)).split(); check('hours work after a restore', y == ['1', '1', '2', '1'], y)
    check('both boards, all allowed devices, services, your password', x[:2] == ['home', 'guest'] and int(x[2]) >= 13 and x[3:] == ['2', '1', '0'], x)

def home():
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); laptop.run("printf \"config wifi-device 'radio0'\\n\\toption disabled '1'\\n\\nconfig wifi-iface 'default_radio0'\\n\\toption ssid 'Test-WiFi'\\n\\nconfig wifi-iface 'rk_guest'\\n\\toption ssid 'Guest-WiFi'\\n\" > /etc/config/wireless"); check('Wi-Fi of the laptop is off: home and guest board', laptop.run("uci get wireless.radio0.disabled; ubus call rk devices | jsonfilter -e '@.boards[*].net'").split() == ['1', 'home', 'guest']); time.sleep(5); w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None)
    N, S, V = PHONES['new'], PHONES['stranger'], PHONES['phone1'].lower()
    do = lambda a, m, x='': '"ok": true' in laptop.run(f"ubus call rk {a} '{{\"mac\":\"{m}\",\"net\":\"home\"{x}}}'")
    look = lambda m: ' '.join(re.findall(r'"(?:state|name|allowed|left)": ("[^"]*"|[^,}\s]+)', laptop.run(f"ubus call rk devices | jsonfilter -e '@.boards[@.net=\"home\"].devices[@.mac=\"{m}\"]'")))
    there = lambda m: archer.run(f"uci get firewall.rk_home.entry | grep -c {m}; nft list set inet fw4 rk_home | grep -c {m}").split() == ['1', '1']
    for p in ('pc', 'phone1', 'new', 'stranger'): lease(p)
    check('known phones have internet', web('pc') == '200' and web('phone1') == '200'); web('new'); time.sleep(1)
    check('new device: address but no internet, shown as waiting', web('new') == '000' and 'waiting' in look(N), look(N))
    ns('stranger', 'ip addr add 10.5.5.5/32 dev c0'); check('a made-up address does not get around it', web('stranger') == '000' and ns('stranger', "curl -s -m 3 --interface 10.5.5.5 -o /dev/null -w '%{http_code}' http://203.0.113.10/", False) == '000')
    check('1 hour', do('guest', N, ',\"minutes\":60') and web('new') == '200', look(N)); check('End now', do('forget', N) and web('new') == '000'); check('a guest is not sent to the Archer', not there(N))
    check('Allow', do('allow', N) and web('new') == '200', look(N)); time.sleep(4); check('Archer got the new list', there(N))
    print('      laptop board:', re.findall(r'"name": "([^"]*)"', laptop.run("ubus call rk devices | jsonfilter -e '@.boards[@.net=\"home\"]'")))
    check('saved name comes before the one the device gives', '"Phone1"' in look(V) and 'phone' not in look(V), look(V))
    c = subprocess.Popen(f'exec ip netns exec {L}phone1 curl -s -m 25 -o /dev/null http://203.0.113.10/slow', shell=True); time.sleep(3); t = time.time(); check('Block', do('block', V) and web('phone1') == '000', look(V))
    try: c.wait(6); check('an open download stops at once', True, f'after {time.time()-t:.1f} s')
    except subprocess.TimeoutExpired: check('an open download stops at once', False); c.kill()
    time.sleep(3); check('Archer took it off its list', not there(V))
    k = "ssh -T -i /etc/dropbear/rk_sync root@192.168.3.5"; n0 = archer.run('uci get firewall.rk_home.entry')
    r = [laptop.run(f"echo 'x; reboot' | {k}"), laptop.run(f"{k} < /dev/null"), laptop.run(f"echo {N}x | {k} 'cat /etc/shadow'")]; check('the key can do nothing else, bad or empty lists are refused', all('refused' in x and 'root:' not in x for x in r) and archer.run('uci get firewall.rk_home.entry') == n0, r)
    archer.cut(); check('Unblock, then Allow, while the Archer is off', do('let_in', V) and do('allow', V) and web('phone1') == '200'); time.sleep(2); archer.start(); archer.login(); archer.run(f"uci del_list firewall.rk_home.entry={V}; uci del_list firewall.rk_home.entry={V.upper()}; uci commit firewall; fw4 -q reload")
    laptop.run('touch /tmp/rk-unsent'); t = time.time()
    while not there(V) and time.time() - t < 70: time.sleep(2)
    check('the Archer gets the missed change later', there(V), f'after {time.time()-t:.0f} s'); check('Block another one', do('block', S), look(S)); w.wait('laptop', 40)
    laptop.cut(); check('laptop off: Archer runs the house', w.wait('archer', 60) is not None)
    check('allowed devices have internet', [web(p) for p in ('pc', 'phone1', 'new')] == ['200'] * 3); lease('stranger'); check('blocked device has none', web('stranger') == '000')
    ns('stranger', 'ip link set c0 address 02:00:00:00:00:34'); a = lease('stranger'); check('blocked device with a changed ID: joins, but no internet', bool(a) and web('stranger') == '000', a)
    check('it opens no router page', all(web('stranger', f'http://{x}/') == '000' for x in ('192.168.3.1', '192.168.3.5', '192.168.1.1')))
    laptop.start(); laptop.login(); w.wait('laptop', 90); web('stranger'); t = time.time(); x = ''
    while 'stranger-phone' not in x and time.time() - t < 25: x = look('02:00:00:00:00:34'); time.sleep(3)   # the page asks every 5 seconds
    check('laptop back: the new one waits for you, with its name', 'waiting' in x and 'stranger-phone' in x, f'{x} after {time.time()-t:.0f} s')
    if 'waiting' not in x: print(w.owner(), laptop.run('ip -4 neigh; time ubus call rk devices | head -c 1500', 40))
    print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode' | grep -iE 'err|fail' | tail -5") or 'none')

def install():   # the home install and its undo, on running boxes: everything back to before, then in again, then back with the timer
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); w = Watch(); check('start: laptop is the main router', w.wait('laptop', 90) is not None)
    for b in (archer, laptop): b.run('mkdir -p /tmp/trial; cp -r /root/trial/* /tmp/trial/')
    lease('pc'); lease('stranger'); t = time.time()
    archer.run('(sh /tmp/trial/undo.sh >/tmp/undo.log 2>&1 </dev/null &)'); time.sleep(4); laptop.run('sh /tmp/trial/undo.sh >/tmp/undo.log 2>&1', 60)   # the harder order: the laptop is still giving out addresses
    archer.run('i=0; while [ ! -f /tmp/trial/undone ] && [ $i -lt 60 ]; do sleep 1; i=$((i+1)); done; rm -f /tmp/trial/undone', 70); print('      address service on the Archer:', archer.run('logread | grep -iE "already running|refus" | tail -2') or 'never refused')
    def plain(step):
        a = archer.run('for f in network firewall dhcp; do cmp /etc/config/$f /tmp/trial/old/$f; done; ls /etc/config/rk /usr/sbin/rk-gate /etc/init.d/rk-gate /etc/rc.d/*rk-gate 2>/dev/null; pgrep rk-gate; ip -4 addr show dev br-lan | grep -o "inet [0-9.]*"; nft list ruleset | grep -c rk_home; cat /etc/dropbear/authorized_keys')
        laptop.run('for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do ip -4 addr show dev br-lan | grep -q 192.168.3 && break; sleep 1; done', 25)   # its address comes from the Archer again
        l = laptop.run('ip -4 addr | grep -oE "192.168.(1|3)[.][0-9.]+/" | sed "s/3[.][0-9]*/3.x/"; pgrep rk-gate; pgrep wan-failover; nft list ruleset | grep -c rk_home; cmp /usr/share/rk/cut.nft /tmp/trial/old/cut.nft; ls /etc/rc.d | grep -cE "rk-gate|wan-failover"; cat /etc/config/rk | grep -c gate')
        check(step + ': the Archer is exactly as before', a.split('\n') == ['inet 192.168.3.1', '0', 'ssh-ed25519 AAAA pc'], a); check(step + ': the laptop is as before', l.split('\n') == ['192.168.3.x/', '0', '0', '0'], l)
        check(step + ': house runs on the Archer, everyone has internet', w.owner() == 'archer' and web('pc') == '200' and web('stranger') == '200', f'internet away {w.outage(t):.1f} s'); check(step + ': new address from the Archer', '192.168.3.1' in str(lease('new')))
    plain('undo'); t = time.time()
    archer.run('cp -r /tmp/trial/new/* /; echo $(( $(cut -d. -f1 /proc/uptime) + 900 )) > /tmp/trial/until; (sh /tmp/trial/undo.sh wait >/tmp/undo.log 2>&1 </dev/null &)')
    x = archer.run('sh /tmp/trial/install.sh 2>&1 | tail -3', 60); check('install on the running Archer', x.endswith('installed'), x); time.sleep(5)
    check('Archer: list works, house still up', w.owner() == 'archer' and web('pc') == '200' and web('stranger') == '000', f'internet away {w.outage(t):.1f} s'); check('Archer answers on .5', '192.168.3.5' in archer.run('ip -4 addr show dev br-lan') and web('pc', 'http://192.168.3.5/') != '000')
    t = time.time(); laptop.run('cp -r /tmp/trial/new/* /; mkdir -p /etc/dropbear; cp /tmp/trial/new-key /etc/dropbear/rk_sync; chmod 600 /etc/dropbear/rk_sync; echo $(( $(cut -d. -f1 /proc/uptime) + 900 )) > /tmp/trial/until; (sh /tmp/trial/undo.sh wait >/tmp/undo.log 2>&1 </dev/null &)')
    x = laptop.run('sh /tmp/trial/install.sh 2>&1 | tail -3', 60); check('install on the running laptop', x.endswith('installed'), x)
    check('laptop takes over', w.wait('laptop', 60) is not None, f'internet away {w.outage(t):.1f} s, two gateways {w.double(t)} s'); time.sleep(3); check('rules on the laptop', web('pc') == '200' and web('stranger') == '000')
    m = PHONES['stranger']; y = laptop.run(f"ubus call rk allow '{{\"mac\":\"{m}\",\"net\":\"home\"}}'"); time.sleep(4); check('Allow works and reaches the Archer', web('stranger') == '200' and m in archer.run('uci get firewall.rk_home.entry'), y)
    t = time.time(); [b.run('cut -d. -f1 /proc/uptime > /tmp/trial/until') for b in (archer, laptop)]; time.sleep(25); plain('undo by the timer')

def signals():   # the Wi-Fi signal on the page, with the real installer. The pretend Archer also plays the extender and the Jio box, and makes up its devices
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None); I = 'sh /tmp/signal/signal-install.sh '; J = __import__('json')
    archer.run("cp -r /root/signal /tmp/; for x in 2 4; do ip addr add 192.168.3.$x/24 dev br-lan; done; uci del_list firewall.rk_pages.src_mac='!02:00:00:00:01:01'; uci commit firewall; fw4 -q reload; sleep 2", 20); laptop.run('cp -r /root/signal /tmp/; cp -r /root/signal-before/* /; rm /usr/sbin/rk-signal; uci -q delete firewall.rk_through; uci commit firewall; fw4 -q reload; /etc/init.d/rpcd restart; sleep 2', 20)
    F = 'for f in /etc/dropbear/authorized_keys /etc/sysupgrade.conf /etc/config/firewall /root/.ssh/known_hosts /usr/sbin/rk-hear /usr/sbin/rk-signal /usr/share/rpcd/ucode/rk.uc /www/rk/index.html; do md5sum $f 2>&1; done'; before = [b.run(F) for b in (archer, laptop)]
    page = lambda: {d['mac']: d for b in J.loads(laptop.run('ubus call rk devices'))['boards'] for d in b['devices']}; V, PC, IP = PHONES['phone1'].lower(), PHONES['pc'].lower(), '02:00:00:00:00:31'
    for p in ('pc', 'phone1', 'stranger'): lease(p)
    # a phone that is no admin sends only the first packet through the laptop, the rest directly
    web('iphone'); ns('iphone', "nft 'table ip m { chain o { type route hook output priority -150; tcp flags & (syn | ack) == syn meta mark set 1; }; }'"); ns('iphone', 'ip rule add fwmark 1 table 9'); ns('iphone', 'ip route add default via 192.168.3.210 table 9'); trick = lambda: web('iphone', 'http://192.168.3.5/')
    archer.run("uci add_list firewall.rk_pages.src_mac='!02:00:00:00:01:01'; fw4 -q reload; sleep 1"); print('      the trick before the new rule:', trick()); archer.run('uci revert firewall; fw4 -q reload; sleep 1')
    key = laptop.run(I + 'key').splitlines()[-1]; host = re.search(r'ssh-ed25519 \S+', archer.run('dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key'))[0]
    a = archer.run(f"echo '{key}' > /tmp/signal/rk_signal.pub; KEEP_SECONDS=130 {I}box 02:00:00:00:01:01", 30); b = laptop.run('for x in 5 2 4; do echo "192.168.3.$x ' + host + f'"; done > /tmp/signal/hosts; KEEP_SECONDS=130 {I}laptop; sleep 2', 30); t0 = time.time(); check('installed on a box and on the laptop', a.endswith('installed') and b.endswith('installed'), (a[-60:], b[-60:]) if not (a.endswith('installed') and b.endswith('installed')) else '')
    pid = laptop.run('pgrep rpcd'); check('nobody looks: the box has no work', archer.run('ps w | grep [r]k-hear') == '')
    page(); time.sleep(5); d = page(); check('the real reader runs on a box without Wi-Fi devices', 'rk-hear' in archer.run('ps w | grep [r]k-hear') and not any(x.get('heard') for x in d.values()))
    archer.run('cat /root/signal/made-up > /usr/sbin/rk-hear; kill $(pgrep -f sbin/rk-hear)'); check('made-up devices are in place', archer.run('pgrep -f sbin/rk-hear') == ''); time.sleep(20); page(); time.sleep(5); d = page(); h = lambda m: d.get(m, {}).get('heard')
    check('the phone at the Archer', h(V) == {'box': 'Archer', 'signal': -47, 'band': '5 GHz', 'ago': 900}, h(V)); check('a phone that moved on counts at the new box', h(IP) == {'box': 'Jio box', 'signal': -64, 'band': '5 GHz', 'ago': 300}, h(IP)); check('the PC on the cable has no signal', PC in d and h(PC) is None)
    k = 'timeout 5 ssh -T -i /etc/dropbear/rk_signal root@192.168.3.5'; x = laptop.run(f'HOME=/root {k} "uci show network" </dev/null 2>&1; HOME=/root {k} -L 8099:127.0.0.1:80 </dev/null >/dev/null 2>&1 & sleep 2; uclient-fetch -T 2 -O - http://127.0.0.1:8099/ 2>&1 | tail -1', 20); check('the key can do nothing else', 'network.' not in x and '<html' not in x.lower() and '"signal":-47' in x)
    check('nobody else gets to the page of a box: directly', web('stranger', 'http://192.168.3.5/') == '000' and web('iphone', 'http://192.168.3.4/') == '000'); check('or with the trick', trick() == '000'); check('and the PC does', web('pc', 'http://192.168.3.5/') == '200', web('pc', 'http://192.168.3.5/'))
    archer.run("/etc/init.d/dropbear stop; kill $(pgrep -f sbin/rk-hear) $(pgrep dropbear)"); time.sleep(17); d = page(); check('boxes silent: no old numbers on the page', len(d) > 2 and not any(x.get('heard') for x in d.values())); archer.run('/etc/init.d/dropbear start')
    s = [x[0] for x in J.loads(laptop.run('ubus call rk speed'))['speeds']]; check('the page program never stopped, and measured every second', laptop.run('pgrep -o rpcd') == pid.split()[0] and max(y - x for x, y in zip(s, s[1:])) < 1500, max(y - x for x, y in zip(s, s[1:])))
    check('and everybody still has internet', web('pc') == '200' and web('phone1') == '200' and web('stranger') == '000')
    time.sleep(max(0, 142 - (time.time() - t0))); after = [b.run(F) for b in (archer, laptop)]; check('without a yes it goes back by itself', after == before, '' if after == before else (before, after)); check('nothing runs on the box a minute later', 'rk-hear' not in archer.run('ps w | grep [r]k-hear')); page(); check('and the old page works', len(page()) > 2 and web('pc') == '200')
    print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode' | grep -iE 'err|fail' | tail -5") or 'none')

def boxes():   # the details of the three routers: put on top of the installed signal display with "update", then a router that is off
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None); I = 'sh /tmp/signal/signal-install.sh '; J = __import__('json'); [lease(p) for p in ('pc', 'phone1')]
    for b in (archer, laptop): b.run('cp -r /root/signal /tmp/; rm -r /tmp/signal/new; cp -r /root/before-boxes/new /tmp/signal/')
    archer.run('for x in 2 4; do ip addr add 192.168.3.$x/24 dev br-lan; done'); key = laptop.run(I + 'key').splitlines()[-1]; host = re.search(r'ssh-ed25519 \S+', archer.run('dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key'))[0]
    archer.run(f"echo '{key}' > /tmp/signal/rk_signal.pub; {I}box 02:00:00:00:01:01; touch /tmp/signal/keep", 30); laptop.run('for x in 5 2 4; do echo "192.168.3.$x ' + host + f'"; done > /tmp/signal/hosts; {I}laptop; touch /tmp/signal/keep; sleep 2', 30)
    F = 'md5sum /etc/dropbear/authorized_keys /etc/sysupgrade.conf /etc/config/firewall /usr/sbin/rk-* /usr/share/rpcd/ucode/rk.uc /www/rk/index.html 2>/dev/null'; before = [b.run(F) for b in (archer, laptop)]
    a = [b.run('rm -rf /tmp/signal/new; cp -r /root/signal/new /tmp/signal/; ' + I + 'update; sleep 1', 30)[-9:] for b in (archer, laptop)]; after = [b.run(F) for b in (archer, laptop)]; check('update on a box and on the laptop', a == ['installed'] * 2 and all(x != y for x, y in zip(before, after)), a)
    look = lambda: J.loads(laptop.run('ubus call rk devices')); st = lambda r: {b['name']: b['state'] for b in r['boxes']}; r = look(); check('first look: asking', set(st(r).values()) == {'asking'}, st(r)); time.sleep(6); r = look(); a = r['boxes'][0]
    check('the real reader tells how a box is', set(st(r).values()) == {'ok'} and 30 < a['on'] < 400 and 100e3 < a['memory'][1] < 262144 and 0 < a['memory'][0] < a['memory'][1] and a['heat'] is None and a['devices'] == [0, 0], a)
    archer.run('cat /root/signal/made-up > /usr/sbin/rk-hear; kill $(pgrep -f sbin/rk-hear)'); [(look(), time.sleep(3)) for _ in range(9)]; r = look(); b = {x['name']: x for x in r['boxes']}
    check('Archer: 1 device', b['Archer']['devices'] == [1, 0] and b['Archer']['link'] is None, b['Archer']); check('Extender: nobody, its link', b['Extender']['devices'] == [0, 0] and b['Extender']['link'] == {'signal': -52, 'speed': 585} and b['Extender']['heat'] == 69, b['Extender']); check('Jio box: 1 device, its link', b['Jio box']['devices'] == [1, 0] and b['Jio box']['link']['speed'] == 780)
    archer.run("ip addr del 192.168.3.4/24 dev br-lan"); t = time.time(); seen = []
    while time.time() - t < 100: seen.append((round(time.time() - t), st(look()))); time.sleep(3)
    off = next((s for s, x in seen if x['Jio box'] == 'silent'), None); check('a router that is off: No answer', off is not None and off < 25 and seen[-1][1]['Jio box'] == 'silent', f'after {off} s'); check('and the other two stay all the time', all(x['Archer'] == x['Extender'] == 'ok' for _, x in seen), f'{len(seen)} looks in 100 s')
    archer.run("ip addr add 192.168.3.4/24 dev br-lan"); t = time.time()
    while st(look())['Jio box'] != 'ok' and time.time() - t < 60: time.sleep(2)
    check('on again: it comes back', st(look())['Jio box'] == 'ok', f'after {time.time() - t:.0f} s'); [b.run(I + 'undo; sleep 2', 20) for b in (archer, laptop)]; check('undo: as before the update', [b.run(F) for b in (archer, laptop)] == before); look(); check('internet is fine', web('pc') == '200' and web('phone1') == '200')
    print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode' | grep -iE 'err|fail' | tail -5") or 'none')

def uses():   # internet use of each device, and names
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); house(); time.sleep(4); w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None); J = __import__('json'); do, see, ping, H = guest_tools(laptop)
    [lease(p) for p in ('pc', 'phone1', 'stranger', 'garc')]; PC, V, S, G = PHONES['pc'].lower(), PHONES['phone1'].lower(), PHONES['stranger'].lower(), GUESTS['garc']
    def look(): time.sleep(2.2); return {d['mac']: d for b in J.loads(laptop.run('ubus call rk devices'))['boards'] for d in b['devices'] if d['state'] != 'out' or d.get('used', {}).get('today')}
    mb = lambda r, m, way=0: ((r.get(m, {}).get('used') or {}).get('today') or [0, 0])[way] / 1e6; big = 'http://203.0.113.10/big'
    every = lambda: {d['mac']: d['state'] for b in J.loads(laptop.run('ubus call rk devices'))['boards'] for d in b['devices']}; print('      Phone1 before it sends anything:', every().get(V), '|', laptop.run(f"ip -4 neigh show dev br-lan | grep -i {V}") or 'laptop has not heard it'); web('phone1'); time.sleep(1); check('Phone1 is in as soon as it uses the network', every().get(V) == 'in', every().get(V))
    web('pc'); web('stranger'); look(); a = mb(look(), PC); web('pc', big, 20); r = look(); check('PC loads 9 MB: counted for the PC', 9 < mb(r, PC) - a < 9.8 and mb(r, V) < .5, f'{mb(r, PC) - a:.2f} MB, Phone1 {mb(r, V):.2f} MB'); check('and its speed at that time', r[PC]['used']['now'][0] > 5e6, r[PC]['used']['now']); time.sleep(3); look(); r = look(); check('quiet again after it', not r[PC]['used'].get('now') or r[PC]['used']['now'][0] < 1e5, r[PC]['used'].get('now'))
    u = mb(r, PC, 1); ns('pc', '''python3 -c "import socket,time; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); [(s.sendto(b'x'*1000,('203.0.113.10',9)), time.sleep(.0005)) for _ in range(2000)]"'''); r = look(); check('upload of 2 MB is counted as upload', 2 < mb(r, PC, 1) - u < 2.2, f'{mb(r, PC, 1) - u:.2f} MB')
    a = mb(r, PC); [web('pc', 'http://192.168.3.210/rk/') for _ in range(40)]; check('the page itself is not internet use', mb(look(), PC) - a < .01); web('stranger', big, 3); check('a device without internet uses none', mb(look(), S) == 0)
    do('guest', G, H); web('garc', big, 5); r = look(); check('a guest is counted too', mb(r, G) > 1.5, f'{mb(r, G):.2f} MB')
    a = mb(r, PC); laptop.run('/etc/init.d/rpcd restart; sleep 3; fw4 -q reload; sleep 1', 20); r = look(); check('nothing lost or doubled after a restart of the page program and the firewall', abs(mb(r, PC) - a) < .05, f'{a:.2f} and {mb(r, PC):.2f} MB'); web('pc', big, 20); check('and it goes on counting', 9 < mb(look(), PC) - a < 9.8); laptop.run('for i in 1 2 3; do nft -f /usr/share/rk/use.nft; done; sleep 1'); b = mb(look(), PC); web('pc', big, 20); c = mb(look(), PC); check('loading the counter again and again never counts double', 9 < c - b < 9.8 and b - a < 9.8 and laptop.run('nft list table inet rk_use | grep -c update') == '2', f'{b - a:.2f} before it, then {c - b:.2f} MB')
    name = lambda m, n: '"ok": true' in laptop.run("ubus call rk rename '{\"mac\":\"%s\",\"name\":\"%s\"}'" % (m, n)); odd = 'O\\u0027Neil \\"x\\" <b> \\u0c05\\u0c2e\\u0c4d\\u0c2e'; want = 'O\u0027Neil "x" <b> \u0c05\u0c2e\u0c4d\u0c2e'
    first = look()[V]['name']; check('a name with quotes and Telugu letters', name(V, odd) and look()[V]['name'] == want, look()[V]['name']); check('a guest with a name', name(G, 'Cousin') and look()[G]['name'] == 'Cousin'); check('empty name: back to its own', name(V, '') and look()[V]['name'] == first, first)
    check('too long, or with a line break: refused', not name(V, 'x' * 121) and not name(V, 'a\\nb') and look()[V]['name'] == first); check('a name gives no internet', name(S, 'Friend') and web('stranger') == '000' and look()[S]['name'] == 'Friend' and look()[S]['state'] == 'waiting')
    x = ns('pc', '''curl -s -m 4 -d '{"jsonrpc":"2.0","id":1,"method":"call","params":["00000000000000000000000000000000","rk","rename",{"mac":"02:00:00:00:00:31","name":"x"}]}' http://192.168.3.210/ubus''', False); check('nobody can rename without the password', '-32002' in x, x[:120])
    laptop.run("printf 'lab-pass\\nlab-pass\\n' | passwd root; uci show rpcd | grep -c login"); post = lambda sid, o, m, x: ns('pc', "curl -s -m 6 -d '%s' http://192.168.3.210/ubus" % J.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'call', 'params': [sid, o, m, x]}), False)
    sid = (J.loads(post('0' * 32, 'session', 'login', {'username': 'root', 'password': 'lab-pass'}) or '{}').get('result') or [0, {}])[-1]; sid = sid.get('ubus_rpc_session', '') if isinstance(sid, dict) else ''
    x = post(sid, 'rk', 'rename', {'mac': V, 'name': 'Dad phone'}); check('logged in on the page: a new name is saved', '"ok":true' in x.replace(' ', '') and look()[V]['name'] == 'Dad phone', x[:160])
    do('forget', G); check('the guest keeps the name after its time', look()[G]['name'] == 'Cousin' and look()[G]['state'] == 'waiting')
    b = mb(look(), PC); laptop.run('cp /tmp/rk-use.json /etc/rk-use.json; sync; reboot', 5); laptop.on = False; laptop.buf = ''; laptop.login(); w.wait('laptop', 90); lease('pc'); web('pc'); r = look(); check('after a restart today goes on', b <= mb(r, PC) < b + .2, f'{b:.2f} and {mb(r, PC):.2f} MB'); check('and the names are kept', r[S]['name'] == 'Friend' if S in r else 'Friend' in laptop.run('uci show rk'))
    laptop.run('date -s "@$(( $(date +%s) + 86400 ))"'); r = look(); check('a new day starts at zero', mb(r, PC) < .05, f'{mb(r, PC):.3f} MB'); web('pc', big, 20); check('and counts', 9 < mb(look(), PC) < 9.9)
    print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode' | grep -iE 'err|fail' | tail -5") or 'none')

def lines():   # both internet lines on the page, and the installer with its undo
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); J = __import__('json'); I = 'sh /tmp/signal/signal-install.sh '; F = 'ls /etc/init.d/rk-lines /etc/rc.d/S95rk-lines /usr/sbin/rk-lines /usr/share/rk/use.nft 2>/dev/null; md5sum /etc/sysupgrade.conf /usr/share/rpcd/ucode/rk.uc /usr/share/rpcd/acl.d/rk.json /www/rk/index.html; pgrep -f sbin/rk-line[s]; nft list tables | grep rk_use'
    laptop.run('/etc/init.d/rk-lines stop; /etc/init.d/rk-lines disable; rm -rf /etc/init.d/rk-lines /usr/sbin/rk-lines /usr/share/rk/use.nft /etc/rk-lines /tmp/rk-lines; cp -r /root/use/before/* /; /etc/init.d/rpcd restart; sleep 2; nft delete table inet rk_use; rm -f /tmp/rk-use.json /etc/rk-use.json; mkdir /tmp/signal; cp -r /root/use/* /tmp/signal/', 25); before = laptop.run(F)
    w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None); lease('pc'); a = laptop.run('KEEP_SECONDS=300 ' + I + 'update; sleep 9', 30); st = lambda: {b['name']: b for b in J.loads(laptop.run('ubus call rk devices'))['line']['both']}
    r = st(); check('installed, both lines are watched', 'installed' in a and all(b['watched'] and b['ms'] and not b['since'] for b in r.values()) and r['Airtel']['used'] and not r['ACT']['used'], r); check('two checkers run, and start by themselves', laptop.run('pgrep -f sbin/rk-line[s] | wc -l; ls /etc/rc.d | grep -c rk-lines').split() == ['2', '1'], laptop.run('ps w | grep rk-line[s]'))
    def until(f, t): e = time.time(); [time.sleep(1) for _ in iter(lambda: not f(st()) and time.time() - e < t, False)]; return time.time() - e
    t = time.time(); ns('act', 'ip link set u0 down'); s = until(lambda r: r['ACT']['since'], 60); r = st(); check('ACT dies while Airtel is used: the page says so', r['ACT']['since'] and not r['Airtel']['since'] and r['Airtel']['used'], f'after {s:.0f} s'); check('and the internet never stopped', w.via() == 'Airtel' and w.outage(t) < 2, f'{w.outage(t):.1f} s')
    ns('act', 'ip link set u0 up'); ns('act', 'ip route add default via 10.9.2.1'); s = until(lambda r: not r['ACT']['since'], 40); r = st()['ACT']; check('ACT is back: when and how long is kept', r['last'] and 20 < r['long'] < 90 and laptop.run('cat /etc/rk-lines/eth0.3').split()[0] == str(r['last']), (r['long'], f'after {s:.0f} s'))
    ns('air', 'ip link set u0 down'); s = until(lambda r: r['ACT']['used'] and r['Airtel']['since'], 60); r = st(); check('Airtel dies: ACT is in use on the page and in the house', r['ACT']['used'] and r['Airtel']['since'] and w.via() == 'ACT', f'after {s:.0f} s')
    ns('air', 'ip link set u0 up'); ns('air', 'ip route add default via 10.9.1.1'); s = until(lambda r: r['Airtel']['used'] and not r['Airtel']['since'], 80); r = st(); check('Airtel is back in use', r['Airtel']['used'] and r['Airtel']['last'], f'after {s:.0f} s')
    laptop.run('/etc/init.d/rk-lines restart; sleep 8', 20); check('a restart of the checkers keeps the last time', st()['ACT']['last'] and laptop.run('pgrep -f sbin/rk-line[s] | wc -l') == '2')
    laptop.run(I + 'undo; sleep 3', 25); after = laptop.run(F); check('undo: everything as before', after == before, '' if after == before else (before, after)); check('and the internet works', lease('pc') and web('pc') == '200')
    print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode' | grep -iE 'err|fail' | tail -5") or 'none')

def limits():   # parental control
    open(T + '/dns.py', 'w').write('''import socket,struct,sys
n,srv,t=sys.argv[1:4]; q=struct.pack('!6H',7,256,1,0,0,0)+b''.join(bytes([len(p)])+p.encode() for p in n.split('.'))+b'\\0'+struct.pack('!2H',int(t),1)
try:
    if len(sys.argv)>4: s=socket.create_connection((srv,53),3); s.sendall(struct.pack('!H',len(q))+q); d=s.recv(4096)[2:]
    else: s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.settimeout(3); s.sendto(q,(srv,53)); d=s.recv(4096)
    a=struct.unpack('!H',d[6:8])[0]; print('gone' if d[3]&15==3 else socket.inet_ntoa(d[-4:]) if a and t=='1' else 'something' if a else 'nothing')
except OSError as e: print('no answer')
''')
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); house(); J = __import__('json'); I = 'sh /tmp/signal/signal-install.sh '; do, see, ping, H = guest_tools(laptop)
    F = 'ls /etc/init.d/rk-limits /etc/rc.d/S96rk-limits /usr/share/rk/limits 2>/dev/null; md5sum /etc/sysupgrade.conf /etc/config/firewall /etc/config/dhcp /usr/share/rpcd/ucode/rk.uc /usr/share/rpcd/acl.d/rk.json /www/rk/index.html; ls /usr/sbin/rk-limits-google 2>/dev/null; pgrep -f rk-limit[s]; nft list tables | grep rk_limits'
    laptop.run('/etc/init.d/rk-limits stop; /etc/init.d/rk-limits disable; rm -rf /etc/init.d/rk-limits /usr/sbin/rk-limits-google /usr/share/rk/limits; cp -r /root/limits/before/* /; /etc/init.d/rpcd restart; sleep 2; mkdir /tmp/signal; cp -r /root/limits/* /tmp/signal/', 25); before = laptop.run(F)
    w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None); t = time.time(); a = laptop.run('KEEP_SECONDS=900 ' + I + 'update; sleep 2', 30); check('installed, and nobody is limited yet', 'installed' in a and 'rk_limits' not in laptop.run('nft list tables') and laptop.run('pgrep -f rk-limit[s] | wc -l') == '0', a[-200:])
    laptop.run(I + 'undo; sleep 3', 25); after = laptop.run(F); check('undo: everything as before', after == before, '' if after == before else (before, after)); laptop.run('KEEP_SECONDS=900 ' + I + 'update; sleep 2', 30); check('internet never stopped meanwhile', w.outage(t) < 2, f'{w.outage(t):.1f} s')
    [lease(p) for p in ('pc', 'phone1', 'stranger', 'garc', 'iphone')]; PC, V, S, G = PHONES['pc'].lower(), PHONES['phone1'].lower(), PHONES['stranger'].lower(), GUESTS['garc']; OK = '93.184.216.34'
    q = lambda p, n, srv='192.168.3.210', t=1, tcp='': ns(p, f'python3 {T}/dns.py {n} {srv} {t} {tcp}', False)
    def lim(m, sites='', **k): return J.loads(laptop.run("ubus call rk limit '%s'" % J.dumps({'mac': m, 'sites': sites, **k}).replace("'", "'\\''"), 20))
    row = lambda m: next(d for b in J.loads(laptop.run('ubus call rk devices'))['boards'] for d in b['devices'] if d['mac'] == m)
    check('before: Phone1 opens everything', q('phone1', 'www.youtube.com') == q('phone1', 'roblox.com') == q('phone1', 'bad.example') == OK)
    open(T + '/steady.py', 'w').write('''import socket,time,sys
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,40000); s.settimeout(4); s.connect(('203.0.113.10',80)); s.sendall(b'GET /big HTTP/1.0\\r\\n\\r\\n'); n=0
try:
    while (d:=s.recv(20000)): n+=len(d); time.sleep(.04)
except OSError as e: print(n,'bytes, then',e); sys.exit(1)
print(n,'bytes, all of it')
''')   # small buffer and about 0.5 MB every second, so it sends all the time, like a video
    steady = lambda p: subprocess.Popen(f"exec ip netns exec {L}{p} python3 {T}/steady.py", shell=True, stdout=subprocess.PIPE, text=True)
    open(T + '/idle.py', 'w').write('''import socket,time,sys
s=socket.socket(); s.settimeout(4); s.connect(('203.0.113.10',80)); time.sleep(float(sys.argv[1]))   # quiet for a while, like an app in the background
try: s.sendall(b'GET / HTTP/1.0\\r\\n\\r\\n'); print('goes on' if s.recv(99) else 'ended')
except OSError as e: print('ended')
''')
    idle = lambda p, sec: subprocess.Popen(f"exec ip netns exec {L}{p} python3 {T}/idle.py {sec}", shell=True, stdout=subprocess.PIPE, text=True)
    web('iphone'); lim(PHONES['iphone'], games=True); time.sleep(5); remembered, control = idle('iphone', 80), idle('pc', 80)   # opened after the limit, with an address from before
    quiet, quiet_pc = idle('phone1', 12), idle('pc', 12); x, y = steady('phone1'), steady('pc'); time.sleep(3); t = time.time(); r = lim(V, 'https://www.Insta.example/reels?x=1, foo.example\n*.bar.example', adult=True, games=True); took = time.time() - t
    try: x.wait(8); cut = time.time() - t
    except subprocess.TimeoutExpired: cut = None; x.kill()
    check('limits set', r == {'ok': True}, (r, f'{took:.1f} s')); check('a running download is cut', cut is not None and x.returncode != 0, (cut and f'after {cut:.1f} s', x.stdout.read().strip())); check('a download on the PC goes on', y.wait(60) == 0, y.stdout.read().strip()); time.sleep(5); check('the internet itself works', web('phone1') == '200'); a = [z.communicate(timeout=20)[0].strip() for z in (quiet, quiet_pc)]; check('a quiet connection from before is ended too, not on the PC', a == ['ended', 'goes on'], a)
    a = [web(p, f'http://{OK}:443/') for p in ('phone1', 'pc')]; check('a remembered Google address leads to the restricted one, not on the PC', a == ['200', '000'], (a, laptop.run('nft list set inet rk_limits google | grep -c expires')))
    d = row(V); check('the page shows them', d['limits'] == ['adult', 'games'] and d['sites'] == ['insta.example', 'foo.example', 'bar.example'], (d['limits'], d['sites']))
    g = {n: q('phone1', n) for n in ('roblox.com', 'www.roblox.com', 'clash.supercell.com', 'insta.example', 'www.insta.example', 'a.b.foo.example', 'bar.example', 'mask.icloud.com', 'use-application-dns.net', 'nordvpn.com')}; check('games, own websites and ways around are gone', set(g.values()) == {'gone'}, g)
    g = [q('phone1', n) for n in ('bad.example', 'www.youtube.com', 'youtubei.googleapis.com', 'youtube.com', 'myroblox.com', 'example.org')]; check('adult site has no address, YouTube goes to its restricted address, the rest is normal', g[0] in ('nothing', '0.0.0.0', 'gone') and g[1:] == ['216.239.38.120', '216.239.38.120', OK, OK, OK], g)
    check('no other address for YouTube', q('phone1', 'www.youtube.com', t=28) != 'something' and q('phone1', 'www.youtube.com', t=65) != 'something'); check('names of the house still work', q('phone1', 'pc-phone.lan').startswith('192.168.3.'), q('phone1', 'pc-phone.lan'))
    g = [q('phone1', 'roblox.com', s, 1, c) for s in ('192.168.3.210', '192.168.3.1', '8.8.8.8', '1.1.1.1') for c in ('', 'tcp')]; check('the same with another name server set by hand', set(g) == {'gone'}, g)
    check('encrypted name servers are closed for Phone1, not for the PC', web('phone1', 'http://1.1.1.1:443/') == '000' and web('pc', 'http://1.1.1.1:443/') == '200')
    g = [q('pc', n) for n in ('roblox.com', 'insta.example', 'bad.example', 'www.youtube.com', 'mask.icloud.com')]; check('the PC notices nothing', set(g) == {OK} and q('pc', 'roblox.com', '8.8.8.8') == OK, g)
    r = [lim(V, x, adult=True) for x in ('youtube', 'a.com foo_bar.com', 'x.com/#', "x.com';reboot", 'local=/a.com/', '192.168.3.1')]; check('nonsense is refused by name, and nothing changes', [y.get('bad') for y in r] == ['youtube', 'foo_bar.com', None, "x.com'", 'local=/a.com/', '192.168.3.1'] and r[2] == {'ok': True}, r); check('only the good one was saved', row(V)['sites'] == ['x.com'] and row(V)['limits'] == ['adult'])
    lim(V, youtube=True); time.sleep(5); g = [q('phone1', n) for n in ('www.youtube.com', 'youtu.be', 'r1---sn.googlevideo.com', 'i.ytimg.com', 'youtubei.googleapis.com', 'www.googleapis.com', 'roblox.com', 'bad.example')]; check('only YouTube', g == ['gone'] * 5 + [OK] * 3, g)
    check('a remembered YouTube address is closed', web('phone1', f'http://{OK}:443/') == '000'); lim(V, youtube=True, adult=True); time.sleep(3); check('also with both limits', web('phone1', f'http://{OK}:443/') == '000' and web('phone1') == '200'); lim(V, youtube=True)
    a = [z.communicate(timeout=90)[0].strip() for z in (remembered, control)]; check('ended once more after a minute, not on the PC', a == ['ended', 'goes on'], a); lim(PHONES['iphone'])
    web('stranger'); r = lim(S, games=True); check('limits before Allow: still waiting, no internet', r['ok'] and row(S)['state'] == 'waiting' and web('stranger') == '000')
    do('guest', G, H); lim(G, games=True); time.sleep(5); g = [q('garc', n, '192.168.60.1') for n in ('roblox.com', 'example.org')]; check('a guest with limits', g == ['gone', OK] and web('garc') == '200', g); check('two others are untouched by it', q('phone1', 'youtu.be') == 'gone' and q('phone1', 'roblox.com') == OK and q('pc', 'roblox.com') == OK)
    laptop.run('fw4 -q reload; /etc/init.d/dnsmasq restart; sleep 3', 20); check('after a restart of firewall and names', q('phone1', 'youtu.be') == 'gone' and q('phone1', 'example.org') == OK and q('garc', 'roblox.com', '192.168.60.1') == 'gone'); laptop.run('kill $(pgrep -f rk-limits/5301); sleep 7', 15); check('a stopped name server starts again', len({q('phone1', 'youtu.be'), q('garc', 'roblox.com', '192.168.60.1')}) == 1 and q('phone1', 'example.org') == OK)
    print('      memory of the name servers:', laptop.run("for p in $(pgrep -f rk-limits/53); do grep VmRSS /proc/$p/status; done | tr -s '\\n\\t ' ' '"))
    laptop.run('sync; reboot', 5); laptop.on = False; laptop.buf = ''; laptop.login(); w.wait('laptop', 90); lease('phone1'); time.sleep(3); web('stranger'); check('after a restart of the laptop', q('phone1', 'youtu.be') == 'gone' and web('phone1') == '200' and row(S)['limits'] == ['games'])
    r = [lim(m) for m in (V, S, G)]; g = laptop.run('pgrep -f rk-limits/53 | wc -l; nft list tables | grep -c rk_limits').split(); check('all limits off: everything is normal again', all(x['ok'] for x in r) and g == ['0', '0'] and q('phone1', 'youtu.be') == OK and web('phone1') == '200', (r, g)); check('and nothing is left in the settings', laptop.run("uci show rk | grep -cE '[.](limit|site)='") == '0')
    print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode|dnsmasq' | grep -iE 'err|fail|bad' | tail -5") or 'none')

def hours():   # no internet at set hours
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); house(); J = __import__('json'); I = 'sh /tmp/signal/signal-install.sh '; do, see, ping, H = guest_tools(laptop)
    F = 'ls /etc/init.d/rk-hours /etc/rc.d/S96rk-hours 2>/dev/null; md5sum /etc/sysupgrade.conf /usr/share/rpcd/ucode/rk.uc /usr/share/rpcd/acl.d/rk.json /www/rk/index.html; nft list tables | grep rk_hours'
    laptop.run('/etc/init.d/rk-hours stop; /etc/init.d/rk-hours disable; rm -f /etc/init.d/rk-hours; cp -r /root/hours/before/* /; /etc/init.d/rpcd restart; sleep 2; mkdir /tmp/signal; cp -r /root/hours/* /tmp/signal/', 25); before = laptop.run(F)
    w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None); t = time.time(); a = laptop.run('KEEP_SECONDS=900 ' + I + 'update; sleep 2', 30); check('installed, and no device has hours yet', 'installed' in a and 'rk_hours' not in laptop.run('nft list tables') and 'S96rk-hours' in laptop.run(F), a[-200:])
    laptop.run(I + 'undo; sleep 3', 25); after = laptop.run(F); check('undo: everything as before', after == before, '' if after == before else (before, after)); laptop.run('KEEP_SECONDS=900 ' + I + 'update; sleep 2', 30); check('internet never stopped meanwhile', w.outage(t) < 2, f'{w.outage(t):.1f} s')
    a = laptop.run(F); laptop.run('KEEP_SECONDS=900 ' + I + 'update; sleep 1; ' + I + 'undo; sleep 3', 40); check('undo of a later update keeps the first one', laptop.run(F) == a and 'S96rk-hours' in a)
    [lease(p) for p in ('pc', 'phone1', 'stranger', 'garc', 'iphone')]; PC, V, S, G, P = PHONES['pc'].lower(), PHONES['phone1'].lower(), PHONES['stranger'].lower(), GUESTS['garc'], PHONES['iphone'].lower()
    def off(m, x=''): return J.loads(laptop.run("ubus call rk hours '%s'" % J.dumps({'mac': m, 'off': x}).replace("'", "'\\''"), 20))
    row = lambda m: next(d for b in J.loads(laptop.run('ubus call rk devices'))['boards'] for d in b['devices'] if d['mac'] == m)
    now = lambda: [int(x) for x in laptop.run('date "+%H %M %S"').split()]; hm = lambda x: '%02d:%02d' % (x // 60 % 24, x % 60)
    h, m, _ = now(); x = h * 60 + m; closed, open_ = f'{hm(x - 60)}-{hm(x + 60)}', f'{hm(x + 60)}-{hm(x - 60)}'
    open(T + '/steady2.py', 'w').write('''import socket,time,sys
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,40000); s.settimeout(4); s.connect(('203.0.113.10',80)); s.sendall(b'GET /big HTTP/1.0\\r\\n\\r\\n'); n=0
try:
    while (d:=s.recv(20000)): n+=len(d); time.sleep(.04)
except OSError as e: print(n,'bytes, then',e); sys.exit(1)
print(n,'bytes, all of it')
''')
    steady = lambda p: subprocess.Popen(f"exec ip netns exec {L}{p} python3 {T}/steady2.py", shell=True, stdout=subprocess.PIPE, text=True)
    a, b = steady('phone1'), steady('pc'); time.sleep(3); t = time.time(); r = off(V, closed)
    try: a.wait(8); cut = time.time() - t
    except subprocess.TimeoutExpired: cut = None; a.kill()
    check('closed now: a running download stops', r == {'ok': True} and cut is not None and a.returncode != 0, (closed, r, cut and f'after {cut:.1f} s', a.stdout.read().strip())); check('no new page opens', web('phone1') == '000'); check('the PC goes on', b.wait(60) == 0 and web('pc') == '200', b.stdout.read().strip())
    d = row(V); check('the page shows it', d['off'] == closed and d['closed'] == closed[6:] and d['state'] == 'in' and not row(PC).get('off') and row(PC)['closed'] is False, d)
    check('house devices can still be reached', ns('phone1', 'ping -c1 -W2 192.168.3.139 >/dev/null 2>&1 && echo yes', False) == 'yes' and ns('phone1', 'ping -c1 -W2 192.168.3.210 >/dev/null 2>&1 && echo yes', False) == 'yes')
    r = [off(V, x) for x in ('25:00-06:00', '22:00', '22:00-22:00', '22:00-06:0', "22:00-06:00';reboot", '22:00-06:00 07:00', '22:00-06:00 ', ' '.join(['01:00-02:00'] * 9))]; check('nonsense is refused, and nothing changes', all(x == {'ok': False} for x in r) and row(V)['off'] == closed, r)
    off(V, open_); check('open now', web('phone1') == '200' and row(V)['closed'] is False, open_)
    y = J.loads(laptop.run('ubus call rk limit \'{"mac":"%s","games":true}\'' % V, 20)); d = row(V); check('together with a limit', y['ok'] and d['limits'] == ['games'] and d['off'] == open_); laptop.run('ubus call rk limit \'{"mac":"%s"}\'' % V, 20); check('taking the limit away leaves the hours', row(V)['off'] == open_ and row(V)['limits'] == [])
    while now()[2] > 40: time.sleep(2)
    h, m, _ = now(); x = h * 60 + m + 1; off(V, f'{hm(x)}-{hm(x + 60)}'); off(P, f'{hm(x - 60)}-{hm(x)}'); a = web('phone1'), web('iphone')
    while now()[2] < 53: time.sleep(1)
    c = steady('phone1')   # takes about 18 seconds
    while now()[:2] != [x // 60 % 24, x % 60]: time.sleep(1)
    time.sleep(2); b = web('phone1'), web('iphone'); check('it closes and opens by itself at the minute', a == ('200', '000') and b == ('000', '200'), (hm(x), a, b)); c.wait(8); check('and a download running at that minute stops', c.returncode != 0, c.stdout.read().strip()); off(P)
    web('stranger'); r = off(S, open_); check('hours before Allow: still waiting', r['ok'] and row(S)['state'] == 'waiting' and web('stranger') == '000'); do('guest', G, H); a = web('garc'); off(G, closed); check('a guest', a == '200' and web('garc') == '000' and web('pc') == '200')
    off(V, closed); laptop.run('fw4 -q reload; sleep 2', 20); check('after a restart of the firewall', web('phone1') == '000' and web('pc') == '200')
    laptop.run('sync; reboot', 5); laptop.on = False; laptop.buf = ''; laptop.login(); w.wait('laptop', 90); lease('phone1'); lease('pc'); check('after a restart of the laptop', web('phone1') == '000' and web('pc') == '200' and row(V)['closed'] == closed[6:])
    off(V, '14:00-16:00 22:00-03:00 03:00-06:00'); off(P, '05:30-14:15'); g = {}; until = {}; real = laptop.run('date -u "+%Y-%m-%d %H:%M:%S"'); t = time.time()
    for c in ('00:00:01', '05:29:50', '05:30:01', '05:59:50', '06:00:01', '13:59:50', '14:00:01', '14:14:50', '14:15:01', '15:59:50', '16:00:01', '21:59:50', '22:00:01', '23:59:40'): laptop.run(f'date -s "2026-12-27 {c}"'); g[c] = web('phone1') == '000', web('iphone') == '000', bool(row(V)['closed']), bool(row(P)['closed']); until[c] = row(V)['closed']
    laptop.run(f"date -u -s \"$(date -u -d '{real}' '+%Y-%m-%d %H:%M:%S')\"")
    want = {c: (c < '06' or c >= '22' or '14' <= c < '16', '05:30' <= c < '14:15') for c in g}; check('it says when it opens, also when one follows another', {until[c] for c in g if c < '06' or c >= '22'} == {'06:00'} and {until[c] for c in g if '14' <= c < '16'} == {'16:00'}, until); check('every hour of the day, three times on one device, and the page says the same', all(g[c] == want[c] * 2 for c in g), g if any(g[c] != want[c] * 2 for c in g) else '')
    r = [off(x) for x in (V, S, G, P)]; check('all hours off: everything is normal again', all(x['ok'] for x in r) and web('phone1') == '200' and 'rk_hours' not in laptop.run('nft list tables') and laptop.run("uci show rk | grep -c '[.]off='") == '0', r)
    print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode' | grep -iE 'err|fail|bad' | tail -5") or 'none')

def time_tools(laptop):
    J = __import__('json'); call = lambda m, **k: J.loads(laptop.run("ubus call rk %s '%s'" % (m, J.dumps(k).replace("'", "'\\''")), 20) or '{}')
    row = lambda m: next(d for b in J.loads(laptop.run('ubus call rk devices'))['boards'] for d in b['devices'] if d['mac'] == m)
    open(T + '/steady2.py', 'w').write('''import socket,time,sys
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,40000); s.settimeout(4); s.connect(('203.0.113.10',80)); s.sendall(b'GET /big HTTP/1.0\\r\\n\\r\\n'); n=0
try:
    while (d:=s.recv(20000)): n+=len(d); time.sleep(.04)
except OSError as e: print(n,'bytes, then',e); sys.exit(1)
print(n,'bytes, all of it')
''')
    return call, row, lambda p: subprocess.Popen(f"exec ip netns exec {L}{p} python3 {T}/steady2.py", shell=True, stdout=subprocess.PIPE, text=True), lambda: int(laptop.run('date +%s')), lambda t: laptop.run(f"date '+%H:%M' -d @{t}")

def pause():   # pause for a device and for the whole house, and extra time on top of set hours
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); house(); I = 'sh /tmp/signal/signal-install.sh '; do, see, ping, H = guest_tools(laptop); call, row, steady, now, hm = time_tools(laptop)
    PC, V, S, G, P = PHONES['pc'].lower(), PHONES['phone1'].lower(), PHONES['stranger'].lower(), GUESTS['garc'], PHONES['iphone'].lower(); OK = {'ok': True}
    F = 'md5sum /etc/sysupgrade.conf /etc/config/rk /etc/init.d/rk-hours /usr/share/rpcd/ucode/rk.uc /usr/share/rpcd/acl.d/rk.json /www/rk/index.html; nft list table inet rk_hours'
    laptop.run('cp -r /root/time/before/* /; /etc/init.d/rpcd restart; sleep 2; mkdir /tmp/signal; cp -r /root/time/* /tmp/signal/', 25); h = int(laptop.run('date +%H').split()[-1]); call('hours', mac=P, off='%02d:00-%02d:00' % ((h + 3) % 24, (h + 6) % 24)); before = laptop.run(F)
    w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None); t = time.time(); a = laptop.run('KEEP_SECONDS=900 ' + I + 'update; sleep 2', 30); check('installed, and the hours set before are still there', 'installed' in a and before.split('table')[1] == laptop.run(F).split('table')[1], a[-200:])
    laptop.run(I + 'undo; sleep 3', 25); after = laptop.run(F); check('undo: everything as before', after == before, '' if after == before else (before, after)); laptop.run('KEEP_SECONDS=900 ' + I + 'update; sleep 2', 30); check('internet never stopped meanwhile', w.outage(t) < 2, f'{w.outage(t):.1f} s')
    got = {p: lease(p) for p in ('pc', 'phone1', 'stranger', 'garc', 'iphone')}; check('everybody gets an address, the guest too', all(got.values()), got); call('hours', mac=P)
    a, b = steady('phone1'), steady('pc'); time.sleep(3); t = time.time(); r = call('pause', mac=V, on=True)
    try: a.wait(8); cut = time.time() - t
    except subprocess.TimeoutExpired: cut = None; a.kill()
    check('pause: a running download stops', r == OK and cut is not None and a.returncode != 0, (r, cut and f'after {cut:.1f} s')); check('no new page opens, and the PC goes on', web('phone1') == '000' and b.wait(60) == 0 and web('pc') == '200')
    check('house devices can still be reached', ns('phone1', 'ping -c1 -W2 192.168.3.139 >/dev/null 2>&1 && echo yes', False) == 'yes'); d = row(V); check('the page shows it', d['paused'] == 'device' and d['state'] == 'in' and row(PC)['paused'] is None, d)
    r = call('pause', mac=V, on=False); check('on again', r == OK and web('phone1') == '200' and row(V)['paused'] is None and 'rk_hours' not in laptop.run('nft list tables'))
    call('kick', mac=V, net='home'); r = call('pause', mac=V, on=True); d = row(V); check('pausing a kicked device: the pause counts', r == OK and d['paused'] == 'device' and d['state'] == 'in' and web('phone1') == '000', d); call('pause', mac=V, on=False); check('and then it is on at once', web('phone1') == '200')
    call('pause', mac=V, on=True); call('block', mac=V, net='home'); call('let_in', mac=V, net='home'); call('allow', mac=V, net='home'); check('block, unblock, allow: not paused anymore', web('phone1') == '200' and row(V)['paused'] is None)
    x = do('guest', G, H); a = web('garc'); x = '' if x and a == '200' else (x, a, web('garc'), laptop.run('nft list ruleset | grep -A9 -iE "set rk_(guest|open)"; cat /tmp/rk-guests* 2>/dev/null; ip neigh show dev br-guest')); call('hours', mac=PC, keep=True); r = call('pause', house=True, on=True); g = {p: web(p) for p in ('pc', 'phone1', 'iphone', 'garc', 'stranger')}; check('pause all: only the PC goes on', r == OK and a == '200' and g == {'pc': '200', 'phone1': '000', 'iphone': '000', 'garc': '000', 'stranger': '000'}, x or g)
    J = __import__('json'); d = J.loads(laptop.run('ubus call rk devices')); check('the page shows it', d['paused'] is True and row(V)['paused'] == 'house' and row(PC)['paused'] is None and row(PC)['keep'] is True and row(G)['paused'] == 'house')
    x = call('pause', mac=V, on=True); laptop.run('fw4 -q reload; sleep 2', 20); check('after a restart of the firewall', web('phone1') == '000' and web('pc') == '200')
    laptop.run('sync; reboot', 5); laptop.on = False; laptop.buf = ''; laptop.login(); w.wait('laptop', 90); [lease(p) for p in ('phone1', 'pc', 'iphone')]; check('after a restart of the laptop', web('phone1') == '000' and web('iphone') == '000' and web('pc') == '200')
    call('hours', mac=PC); check('nobody stays on: all are paused', web('pc') == '000'); r = call('pause', house=True, on=False); check('all on again, except the one paused by itself', r == OK and (web('pc'), web('iphone'), web('phone1')) == ('200', '200', '000')); call('pause', mac=V, on=False)
    n = now(); closed = f'{hm(n - 3600)}-{hm(n + 5400)}'; call('hours', mac=V, off=closed); a = web('phone1'); r = call('extra', mac=V, minutes=30); d = row(V); check('extra time in closed hours', a == '000' and r == OK and web('phone1') == '200' and abs(d['extra']['until'] - n - 1800) < 30 and d['closed'] is False, (closed, d['extra']))
    r = call('extra', mac=V, minutes=30); d = row(V); check('two times: one hour', abs(d['extra']['until'] - n - 3600) < 30, d['extra']['until'] - n); call('hours', mac=P, off=closed); check('a change for another device leaves it', web('phone1') == '200' and web('iphone') == '000')
    laptop.run(f'date -s @{n + 3630}'); check('when it is over, the hours count again', web('phone1') == '000' and row(V)['closed'] == closed[6:]); laptop.run(f'date -s @{n + 60}'); check('still going', web('phone1') == '200')
    r = call('extra', mac=V, minutes=0); d = row(V); check('taken back', r == OK and web('phone1') == '000' and d['extra'] == {'until': 0, 'minutes': 0} and d['closed'] == closed[6:])
    n = now() // 60 * 60; call('hours', mac=V, off=f'{hm(n + 1200)}-{hm(n + 9000)} {hm(n + 18000)}-{hm(n + 21600)}'); call('extra', mac=V, minutes=30); e = row(V)['extra']['until'] - n; check('extra time before the hours: they start 30 minutes later', e == 3000 and web('phone1') == '200', e)
    g = []
    for x in (1500, 2940, 3010, 8900, 9010, 18010): laptop.run(f'date -s @{n + x}'); g.append(web('phone1'))
    laptop.run(f'date -s @{n + 60}'); check('at each moment', g == ['200', '200', '000', '000', '200', '000'], g)
    r = [call('extra', mac=V, minutes=45), call('extra', mac=PC, minutes=30), call('extra', mac='nonsense', minutes=30), call('pause', mac='nonsense', on=True), call('hours', mac=V, daily=-5), call('hours', mac=V, daily=2000)]; check('nonsense is refused, and nothing changes', all(x == {'ok': False} for x in r) and row(V)['extra']['until'] - n == 3000, r)
    [call('hours', mac=m) for m in (V, P)]; a = laptop.run("uci show rk | grep -E 'off=|extra=|paused=|daily=|keep='; nft list tables | grep rk_hours"); check('all off: nothing is left', a == '' and web('phone1') == '200', a)
    print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode' | grep -iE 'err|fail|bad' | tail -5") or 'none')

def daily():   # a time limit for each day
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); w = Watch(); w.wait('laptop', 90); call, row, steady, now, hm = time_tools(laptop); V, P, PC = PHONES['phone1'].lower(), PHONES['iphone'].lower(), PHONES['pc'].lower(); OK = {'ok': True}
    [lease(p) for p in ('pc', 'phone1', 'iphone')]; web('phone1'); time.sleep(3); r = [call('hours', mac=m, daily=2) for m in (V, P)]; d = row(V); check('a limit of 2 minutes', r == [OK, OK] and d['daily'] == 2 and d['rest'] == 120 and web('phone1') == '200' and row(PC)['rest'] is None, d)
    t = time.time(); small = 0; log = []
    while time.time() - t < 215:   # one uses it a lot, the other opens a small page now and then
        a = steady('phone1'); small += web('iphone') == '200'; a.wait(40); log.append((int(time.time() - t), row(V)['rest']))
        if a.returncode: break
    e = time.time() - t; check('a device in use: the time runs out, and a running download stops', a.returncode != 0 and 60 < e < 200 and web('phone1') == '000', (f'{e:.0f} s', log)); d = row(P); check('small background traffic does not count', d['rest'] == 120 and web('iphone') == '200' and small > 2, (d['rest'], small)); check('others go on', web('pc') == '200'); d = row(V); check('the page shows it', d['rest'] == 0 and d['state'] == 'in', d)
    r = call('extra', mac=V, minutes=30); d = row(V); check('30 minutes more', r == OK and web('phone1') == '200' and 1795 <= d['rest'] <= 1801 and d['extra'] == {'until': 0, 'minutes': 30}, d['rest']); r = call('extra', mac=V, minutes=0); check('taken back', r == OK and web('phone1') == '000' and row(V)['rest'] == 0)
    call('hours', mac=V, daily=1); r = call('extra', mac=V, minutes=30); d = row(V); check('a limit below what was used already: still 30 minutes more', r == OK and 1795 <= d['rest'] <= 1860 and d['extra']['minutes'] > 30 and web('phone1') == '200', (d['rest'], d['extra'])); r = call('extra', mac=V, minutes=30); d = row(V); check('and 30 more', r == OK and 3595 <= d['rest'] <= 3660, d['rest']); call('extra', mac=V, minutes=0)
    n = now(); off = f'{hm(n + 14400)}-{hm(n + 18000)}'; call('hours', mac=V, daily=2, off=off); call('extra', mac=V, minutes=30); d = row(V); check('with hours much later: these stay as they are', d['extra']['until'] == 0 and 1795 <= d['rest'] <= 1801 and web('phone1') == '200', d['extra']); call('extra', mac=V, minutes=0)
    call('hours', mac=V, daily=2, off=f'{hm(n - 3600)}-{hm(n + 18000)}'); call('extra', mac=V, minutes=30); d = row(V); check('both used up: 30 minutes for both', abs(d['extra']['until'] - n - 1800) < 60 and 1795 <= d['rest'] <= 1801 and web('phone1') == '200', d['extra']); call('extra', mac=V, minutes=0); call('hours', mac=V, daily=2)
    laptop.run('sync; reboot', 5); laptop.on = False; laptop.buf = ''; laptop.login(); w.wait('laptop', 90); lease('phone1'); lease('pc'); check('after a restart of the laptop: still used up', web('phone1') == '000' and web('pc') == '200' and row(V)['rest'] == 0, row(V)['rest'])
    real = laptop.run('date -u "+%Y-%m-%d %H:%M:%S"'); t = time.time(); laptop.run('date -s "$(date -d @$(( $(date +%s) + 86400 )) +%F) 00:00:02"')
    while web('phone1') != '200' and time.time() - t < 75: time.sleep(2)
    e = time.time() - t; check('the next day it starts again', e < 70 and row(V)['rest'] == 120, f'after {e:.0f} s')
    r = [call('hours', mac=m) for m in (V, P)]; a = laptop.run("uci show rk | grep -E 'off=|extra=|paused=|daily=|keep='; nft list tables | grep rk_hours; cat /tmp/rk-over"); check('limits off: nothing is left', r == [OK, OK] and a == '' and web('phone1') == '200', a)
    print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode' | grep -iE 'err|fail|bad' | tail -5") or 'none')

def counted():   # which use counts for the time of a day
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); w = Watch(); w.wait('laptop', 90); call, row, steady, now, hm = time_tools(laptop); M = {p: PHONES[p].lower() for p in ('pc', 'phone1', 'iphone')}
    [lease(p) for p in M]; [web(p) for p in M]; time.sleep(3); r = [call('hours', mac=m, daily=10) for m in M.values()]; big = 'http://203.0.113.10/big'; a = web('iphone', big, 9)
    t = time.time(); log = []; seen = []; id_ = M['pc']
    def note():   # only reads the file, so it doesn't start a count
        u = J.loads(laptop.run('cat /tmp/rk-use.json 2>/dev/null || echo {}')); x = u.get('time', {}).get(id_, 0), u.get('hot', {}).get(id_)
        if not seen or seen[-1][1] != x: seen.append((int(time.time() - t), x))
        return u
    J = __import__('json')
    for x in (0, 100, 200):   # the PC loads a piece now and then, like a video; the iPhone had one short burst; the other phone only opens small pages
        while time.time() - t < x: web('phone1'); note(); time.sleep(5)
        log.append((web('pc', big, 9), int(time.time() - t)))
    while time.time() - t < 280: web('phone1'); note(); time.sleep(5)   # the last piece can be up to 60 seconds in its minute
    d = {p: 600 - row(m)['rest'] for p, m in M.items()}; check('pieces of a video count, with the time between them', [a for a, _ in log] == ['200'] * 3 and 230 <= d['pc'] <= 310, (d['pc'], log)); print('      seconds since the start, counted so far, last busy minute:', seen); u = note(); check('one short burst is seen, but does not count', a == '200' and M['iphone'] in u['hot'] and d['iphone'] == 0, (d['iphone'], u['hot'].get(M['iphone']))); check('small pages do not count', d['phone1'] == 0, d['phone1'])

def ways():   # ACT first for some devices, with the installer and its undo
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); house(); I = 'sh /tmp/signal/signal-install.sh '; do, see, ping, H = guest_tools(laptop); call, row, steady, now, hm = time_tools(laptop); J = __import__('json')
    PC, V, P, G = PHONES['pc'].lower(), PHONES['phone1'].lower(), PHONES['iphone'].lower(), GUESTS['garc']; OK = {'ok': True}
    F = 'md5sum /etc/sysupgrade.conf /etc/config/rk /etc/init.d/rk-lines /usr/sbin/rk-lines /usr/share/rk/use.nft /usr/share/rpcd/ucode/rk.uc /usr/share/rpcd/acl.d/rk.json /www/rk/index.html; pgrep -f sbin/rk-line[s] | wc -l; ip rule; ip route show table 103; nft list tables | grep rk_lines'
    laptop.run('/etc/init.d/rk-lines stop; cp -r /root/past/before/* /; /etc/init.d/rk-lines start; /etc/init.d/rpcd restart; sleep 2; mkdir /tmp/signal; cp -r /root/past/* /tmp/signal/; sleep 8', 40); before = laptop.run(F); t = time.time()
    while not lease('iphone') and time.time() - t < 40: print('      no address yet, asking again', f'{time.time() - t:.0f} s')
    w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None); [lease(p) for p in ('pc', 'phone1', 'iphone', 'garc')]; via = lambda p: {'10.9.1.2': 'Airtel', '10.9.2.2': 'ACT'}.get(ns(p, 'curl -s -m 3 http://203.0.113.10/', False), 'nothing')
    st = lambda: {b['name']: b for b in J.loads(laptop.run('ubus call rk devices'))['line']['both']}
    def until(f, t): e = time.time(); [time.sleep(.5) for _ in iter(lambda: not f() and time.time() - e < t, False)]; return time.time() - e
    t = time.time(); a = laptop.run('KEEP_SECONDS=900 ' + I + 'update; sleep 4', 30); check('installed, everybody still on Airtel', 'installed' in a and [via(p) for p in ('pc', 'phone1')] == ['Airtel'] * 2, a[-200:])
    laptop.run(I + 'undo; sleep 4', 25); after = laptop.run(F); check('undo: everything as before', after == before, '' if after == before else (before, after)); laptop.run('KEEP_SECONDS=900 ' + I + 'update; sleep 8', 30); check('internet never stopped meanwhile', w.outage(t) < 2, f'{w.outage(t):.1f} s')
    a, b = steady('phone1'), steady('pc'); time.sleep(3); t = time.time(); r = call('way', mac=V, act=True)
    try: a.wait(10); cut = time.time() - t
    except subprocess.TimeoutExpired: cut = None; a.kill()
    check('ACT for one phone: it uses ACT, the PC and the iPhone Airtel', r == OK and (via('phone1'), via('pc'), via('iphone')) == ('ACT', 'Airtel', 'Airtel'), r); check('its running download ends quickly, so the app starts again', cut is not None and cut < 5, cut and f'{cut:.1f} s'); check('the download of the PC goes on', b.wait(60) == 0); check('the page shows it', row(V)['line'] == 'ACT' and row(PC)['line'] is None and row(V)['state'] == 'in')
    u = lambda: row(V)['used']['today'][0]; time.sleep(2.2); a = u(); c = steady('phone1'); c.wait(60); time.sleep(2.2); check('a whole download through ACT, counted for the phone', c.returncode == 0 and 9e6 < u() - a < 9.8e6, u() - a); check('house devices can still be reached', ns('phone1', 'ping -c1 -W2 192.168.3.139 >/dev/null 2>&1 && echo yes', False) == 'yes' and web('phone1', 'http://192.168.3.5/') == '200')
    a = lease('phone1'); check('it gets its address as before', bool(a) and a[1:] == ['192.168.3.1', '192.168.3.1', '192.168.3.210'], a); call('pause', mac=V, on=True); a = web('phone1'); call('pause', mac=V, on=False); check('pause works on ACT too', a == '000' and via('phone1') == 'ACT', a)
    laptop.run('fw4 -q reload; sleep 2', 20); check('after a restart of the firewall', (via('phone1'), via('pc')) == ('ACT', 'Airtel'))
    t = time.time(); ns('act', 'ip link set u0 down'); s = until(lambda: via('phone1') == 'Airtel', 60); check('ACT dies: the phone goes to Airtel', via('phone1') == 'Airtel' and s < 40, f'after {s:.0f} s'); check('the others notice nothing, and the page knows it', w.outage(t) < 2 and st()['ACT']['since'], f'{w.outage(t):.1f} s')
    ns('act', 'ip link set u0 up'); ns('act', 'ip route add default via 10.9.2.1'); s = until(lambda: via('phone1') == 'ACT', 40); check('ACT is back: the phone returns to it', via('phone1') == 'ACT', f'after {s:.0f} s')
    ns('air', 'ip link set u0 down'); a = until(lambda: via('pc') == 'ACT', 60); b = via('phone1'); check('Airtel dies: all use ACT', (via('pc'), b) == ('ACT', 'ACT'), f'PC after {a:.0f} s'); ns('air', 'ip link set u0 up'); ns('air', 'ip route add default via 10.9.1.1'); a = until(lambda: via('pc') == 'Airtel', 80); check('Airtel is back: the PC on Airtel, the phone on ACT', (via('pc'), via('phone1')) == ('Airtel', 'ACT'), f'after {a:.0f} s')
    do('guest', G, H); a = via('garc'); r = call('way', mac=G, act=True); check('a guest on ACT', a == 'Airtel' and r == OK and via('garc') == 'ACT' and via('phone1') == 'ACT', a)
    laptop.run('sync; reboot', 5); laptop.on = False; laptop.buf = ''; laptop.login(); w.wait('laptop', 90); [lease(p) for p in ('phone1', 'pc')]; s = until(lambda: via('phone1') == 'ACT', 40); check('after a restart of the laptop', (via('phone1'), via('pc')) == ('ACT', 'Airtel'), f'{s:.0f} s')
    check('nonsense is refused', call('way', mac='nonsense', act=True) == {'ok': False}); r = [call('way', mac=m, act=False) for m in (V, G)]; a = laptop.run("uci show rk | grep line=; nft list tables | grep rk_lines"); check('back to Airtel: nothing is left', r == [OK, OK] and a == '' and via('phone1') == 'Airtel', a)
    print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode' | grep -iE 'err|fail|bad' | tail -5") or 'none', '| counter loaded:', laptop.run("logread | grep 'rk-use' | tail -5"))

def history():   # the last 30 days
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); house(); w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None); J = __import__('json'); do, see, ping, H = guest_tools(laptop); call, row, steady, now, hm = time_tools(laptop); big = 'http://203.0.113.10/big'
    PC, V, G = PHONES['pc'].lower(), PHONES['phone1'].lower(), GUESTS['garc']; [lease(p) for p in ('pc', 'phone1', 'garc')]; laptop.run("printf 'lab-pass\\nlab-pass\\n' | passwd root"); size = []
    def past():   # as the page does, with a login
        time.sleep(2.2); post = lambda sid, o, m, x: J.loads(ns('pc', "curl -s -m 9 -w ' %%{time_total}' -d '%s' http://192.168.3.210/ubus" % J.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'call', 'params': [sid, o, m, x]}), False).rsplit(' ', 1)[0])['result']
        sid = post('0' * 32, 'session', 'login', {'username': 'root', 'password': 'lab-pass'})[1]['ubus_rpc_session']; t = time.time(); x = post(sid, 'rk', 'history', {})[1]; size[:] = len(J.dumps(x)), round(time.time() - t, 2); return x
    r = past(); D = r['today']; check('the first day', list(r['days']) == [D] == [laptop.run('date +%F')] and r['lines'] == {'Airtel': [], 'ACT': []}, r)
    do('guest', G, H); web('pc'); web('phone1'); web('garc'); past(); web('pc', big, 20); web('garc', big, 5); r = past(); d = r['days'][D]; check('today: the PC and the guest', 9e6 < d[PC][0] < 9.9e6 and d[V][0] < 5e5 and d['others'][0] > 1.5e6 and G not in d and r['names'][PC] == 'PC' and r['names']['others'] == 'Guests and others', (d, r['names']))
    laptop.run("for i in $(seq 250); do echo 1700000000 60; done > /etc/rk-lines/eth0.3.log"); ns('act', 'ip link set u0 down'); time.sleep(32); ns('act', 'ip link set u0 up'); ns('act', 'ip route add default via 10.9.2.1'); time.sleep(12); r = past()['lines']; k = laptop.run('cat /etc/rk-lines/eth0.3').split(); check('ACT was down: when and how long', len(r['ACT']) == 200 and r['ACT'][-1] == [int(k[0]), int(k[1])] and 20 < r['ACT'][-1][1] < 60 and r['Airtel'] == [], (len(r['ACT']), r['ACT'][-2:]))
    old = laptop.run('grep -o 20..-..-.. /root/past/days').split(); laptop.run('cp /root/past/days /etc/rk-history.json')
    r = past(); check('older days are there', len(r['days']) == 36 and r['days'][min(old)][PC] == [35000000, 5, 60], len(r['days'])); check('and it is quick enough', size[1] < 1.5, f'36 days with 21 devices: {size[0]} letters in {size[1]} s')
    call('hours', mac=V, daily=30); e = r['days'][D][PC]; n = laptop.run('date -s "@$(( $(date +%s) + 86400 ))" +%F'); r = past(); d = r['days']; check('the next day: yesterday is kept, today starts at zero', r['today'] == n and d[D][PC][0] >= e[0] and d[D][PC][0] < e[0] + 1e5 and d[n].get(PC, [0])[0] < 1e5, (d.get(D, {}).get(PC), d[n])); check('only 30 days are kept, and today', len(d) == 31 and min(old) not in d, len(d))
    a = J.loads(laptop.run('cat /etc/rk-use.json'))['day']; check('the new day is on the disk at once', a == n, a); laptop.run('sync; reboot', 5); laptop.on = False; laptop.buf = ''; laptop.login(); w.wait('laptop', 90); lease('pc'); r = past(); check('after a restart of the laptop', D in r['days'] and r['days'][D][PC][0] >= e[0] and len(r['lines']['ACT']) == 200, list(r['days'])[-2:])
    laptop.run('echo broken > /etc/rk-history.json'); r = past(); check('a broken file: the page still works', len(r['days']) == 1, len(r['days']))
    x = ns('pc', """curl -s -m 4 -d '{"jsonrpc":"2.0","id":1,"method":"call","params":["00000000000000000000000000000000","rk","history",{}]}' http://192.168.3.210/ubus""", False); check('nobody can read it without the password', '-32002' in x, x[:120])
    print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode' | grep -iE 'err|fail|bad' | tail -5") or 'none', '| counter loaded:', laptop.run("logread | grep 'rk-use' | tail -5"))

def passwd():   # a new Wi-Fi password on all boxes, and the restart button. fake-box.sh plays the boxes (the real rk-box is tested in wifi.py)
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None); I = 'sh /tmp/signal/signal-install.sh '; J = __import__('json'); [lease(p) for p in ('pc', 'phone1')]; PC, V = PHONES['pc'].lower(), PHONES['phone1'].lower()
    for b in (archer, laptop): b.run('cp -r /root/signal /tmp/')
    laptop.run('cp -r /root/wifi/before/* /'); archer.run('cp -r /root/wifi/before/* /; for x in 2 4; do ip addr add 192.168.3.$x/24 dev br-lan; done'); key = laptop.run(I + 'key').splitlines()[-1]; host = re.search(r'ssh-ed25519 \S+', archer.run('dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key'))[0]
    archer.run(f"echo '{key}' > /tmp/signal/rk_signal.pub; {I}box 02:00:00:00:01:01; touch /tmp/signal/keep", 30); laptop.run('for x in 5 2 4; do echo "192.168.3.$x ' + host + f'"; done > /tmp/signal/hosts; {I}laptop; touch /tmp/signal/keep; cp -r /root/wifi/before/* /; sleep 2', 30)
    F = 'md5sum /etc/sysupgrade.conf /usr/sbin/rk-* /usr/share/rpcd/ucode/rk.uc /usr/share/rpcd/acl.d/rk.json /www/rk/index.html 2>/dev/null'; before = [b.run(F) for b in (archer, laptop)]
    for b in (archer, laptop): b.run('rm -rf /tmp/signal/new; cp -r /root/wifi/new /tmp/signal/')
    a = [b.run(I + 'update; sleep 1', 30)[-9:] for b in (archer, laptop)]; x = [b.run('ls -l /usr/sbin/rk-box /usr/sbin/rk-password 2>/dev/null | cut -c1-10') for b in (archer, laptop)]; b = [b.run(I + 'undo; sleep 1; ' + F, 30) for b in (archer, laptop)]
    check('installed on a box and the laptop, and undone', a == ['installed'] * 2 and x == ['-rwxr-xr-x'] * 2 and b == before, (a, x)); [b.run(I + 'update; touch /tmp/signal/keep; sleep 1', 30) for b in (archer, laptop)]
    real = laptop.run("HOME=/root ssh -T -i /etc/dropbear/rk_signal root@192.168.3.5 'state; id' </dev/null; HOME=/root ssh -T -i /etc/dropbear/rk_signal root@192.168.3.5 state </dev/null"); check('the real one answers, and does nothing else', real.split()[0] in ('no', 'busy') and 'ok' in real.split() and 'uid' not in real, real)
    archer.run('cp /usr/sbin/rk-hear /root/real-hear; cat /root/wifi/fake > /usr/sbin/rk-hear; kill $(pgrep -f sbin/rk-hear)')
    look = lambda: J.loads(laptop.run('ubus call rk devices')); st = lambda r: ' '.join(b['state'] for b in r['boxes']); call = lambda m, **x: J.loads(laptop.run("ubus call rk %s '%s'" % (m, J.dumps(x).replace("'", "'\\''"))) or '{}')
    def until(f, t=60, p=1):
        e = time.time(); r = look()
        while not f(r) and time.time() - e < t: time.sleep(p); r = look()
        return r
    ok = lambda r: st(r) == 'ok ok ok'; over = lambda r: r['password'].get('step') in ('done', 'stopped'); end = lambda r: (r['password']['act'], r['password']['step'], r['password'].get('box'), r['password'].get('why'))
    hear = lambda b, *m: archer.run("mkdir -p /tmp/fake/%s; echo '%s' > /tmp/fake/%s/heard" % (b, ', '.join('{ "mac": "%s", "signal": -50, "band": "5 GHz", "ago": 10 }' % x for x in m), b)); hear(4, V); hear(5, PC)
    r = until(ok, 40); check('all three answer', ok(r) and [b['id'] for b in r['boxes']] == ['5', '2', '4'] or st(r), st(r)); r = [call('password', act='new', key=k) for k in ('short', 'x' * 64, ' begins-with', 'ends-with ', 'caf\u00e9-12345', 'line\nbreak-1', 'dou"ble-quote', '')] + [call('password', act='new'), call('password', act='nonsense', key='good-password')]
    check('wrong passwords are refused', all(x['ok'] is False for x in r) and laptop.run('ls /tmp/rk-password*') == '' or r, r)
    K = 'a\'b $c$d\\\\e #x=%s |&;<>`{}[]~'; r = call('password', act='new', key=K); a = laptop.run('ls -l /tmp/rk-password.key /tmp/rk-password.now 2>/dev/null | cut -c1-10; ps w | grep -c "[|]&;<>"'); check('begun, the password is only in a file for root', r == {'ok': True} and a.split() == ['-rw-------', '0'], (r, a)); check('a second one at the same time is refused, and so is a restart', call('password', act='new', key='other-password') == {'ok': False} and call('restart', box='2') == {'ok': False})
    seen = []; t = time.time()
    while time.time() - t < 60: r = look(); p = r['password']; seen.append((p.get('step'), p.get('box'))); time.sleep(.7); \
        seen = seen if len(seen) < 2 or seen[-1] != seen[-2] else seen[:-1]; t = t if not over(r) else 0
    r = until(lambda r: all(b['second'] == 'new' for b in r['boxes']), 20); check('new password: done, the page saw the steps', end(r)[:2] == ('new', 'done') and {'add', 'link'} <= {x for x, _ in seen}, seen); check('every box says that both work', [b['second'] for b in r['boxes']] == ['new'] * 3); check('it arrived as typed', [archer.run(f'cat /tmp/fake/{b}/second; echo') for b in (5, 2, 4)] == [K] * 3, archer.run('cat /tmp/fake/5/second; echo')); check('and it is nowhere on the laptop any more', laptop.run("ls /tmp/rk-password.key /tmp/rk-password.now 2>/dev/null; logread | grep -cF '|&;<>'; grep -rlF '|&;<>' /tmp /etc 2>/dev/null") == '0')
    check('one more while both work: refused by the laptop', call('password', act='new', key='third-password') == {'ok': True} and end(until(over)) == ('new', 'stopped', 'Archer', 'two')); r = call('password', act='only'); hear(4); hear(5, PC); r = until(lambda r: over(r) and not any(b['second'] for b in r['boxes']), 60); check('old one off, last box first', end(r)[:2] == ('only', 'done') and archer.run("grep only /tmp/fake/orders | tr '\\n' ' '").split() == '4 only 2 only 5 only'.split(), end(r)); check('Phone1 is missing, the PC is not', r['password']['missing'] == [V] and all(b['kept'] for b in r['boxes']), r['password'])
    hear(4, V); r = until(lambda r: not r['password']['missing'], 20); hear(4); time.sleep(8); check('back once: not missing any more, also when it leaves later', look()['password']['missing'] == []); call('password', act='again'); r = until(lambda r: over(r) and all(b['second'] == 'old' for b in r['boxes']), 60); check('the old one works again', end(r)[:2] == ('again', 'done'), end(r)); call('password', act='only'); r = until(lambda r: over(r) and not any(b['second'] for b in r['boxes']), 60); check('and off again', end(r)[:2] == ('only', 'done') and archer.run('cat /tmp/fake/5/main; echo') == K, end(r))
    archer.run('echo link > /tmp/fake/4/broken'); call('password', act='new', key='next-password'); r = until(over, 90); r = until(lambda r: not any(b['second'] for b in r['boxes']), 20); check('the Jio box can not do it: all go back, and it says why', end(r) == ('new', 'stopped', 'Jio box', 'failed') and archer.run('ls /tmp/fake/*/second /tmp/fake/*/link 2>/dev/null | grep -v 2/link') == '', end(r)); archer.run('rm /tmp/fake/4/broken')
    laptop.run("printf 'lab-pass\\nlab-pass\\n' | passwd root"); post = lambda sid, m, x, o='rk': ns('pc', "curl -s -m 9 -d '%s' http://192.168.3.210/ubus" % J.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'call', 'params': [sid, o, m, x]}), False).replace(' ', ''); sid = J.loads(post('0' * 32, 'login', {'username': 'root', 'password': 'lab-pass'}, 'session'))['result'][1]['ubus_rpc_session']
    check('without the login of the page nothing works', all('-32002' in post('0' * 32, m, x) for m, x in (('restart', {'box': '4'}), ('password', {'act': 'only'})))); check('nonsense boxes are refused', [call('restart', box=b) for b in ('9', '4; reboot', '')] == [{'ok': False}] * 3)
    x = post(sid, 'restart', {'box': '2'}); t = time.time(); r = look(); seen = [st(r)]
    while time.time() - t < 90 and (seen[-1] != 'ok ok ok'): time.sleep(1); r = look(); seen += [st(r)] if st(r) != seen[-1] else []
    check('restart the Extender from the page: the Jio box waits for it, then both are back', '"ok":true' in x and seen[0].split()[1] == 'restarting' and any(s.split()[2] == 'waits' for s in seen) and seen[-1] == 'ok ok ok' and not any('silent' in s for s in seen), (seen, f'{time.time() - t:.0f} s'))
    archer.run("ip addr del 192.168.3.4/24 dev br-lan"); r = until(lambda r: st(r) == 'ok ok silent', 60, 2); check('a box that is off: a new password is refused, with its name', call('password', act='new', key='next-password') == {'ok': False, 'away': 'Jio box'}, st(r)); archer.run('cat /root/real-hear > /usr/sbin/rk-hear; kill $(pgrep -f sbin/rk-hear)'); time.sleep(4); t = time.time(); r = call('restart', box='5'); archer.on = False; archer.buf = ''; archer.login()
    r2 = until(lambda r: st(r).split()[0] == 'ok', 120, 2); a = time.time() - t; w.wait('laptop', 90); print('      internet was away for', f'{w.outage(t):.0f} s'); check('the real restart of the Archer: it is back and the page knows', r == {'ok': True} and st(r2).split()[0] == 'ok' and r2['boxes'][0]['on'] < a, f'after {a:.0f} s'); check('internet works', web('pc') == '200')
    print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode' | grep -iE 'err|fail' | tail -5") or 'none')

def quick():   # the next change of the password right when the one before ends
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); w = Watch(); w.wait('laptop', 90); I = 'sh /tmp/signal/signal-install.sh '
    for b in (archer, laptop): b.run('cp -r /root/signal /tmp/')
    archer.run('for x in 2 4; do ip addr add 192.168.3.$x/24 dev br-lan; done'); key = laptop.run(I + 'key').splitlines()[-1]; host = re.search(r'ssh-ed25519 \S+', archer.run('dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key'))[0]
    archer.run(f"echo '{key}' > /tmp/signal/rk_signal.pub; {I}box 02:00:00:00:01:01; touch /tmp/signal/keep; cat /root/wifi/fake > /usr/sbin/rk-hear", 30); laptop.run('for x in 5 2 4; do echo "192.168.3.$x ' + host + f'"; done > /tmp/signal/hosts; {I}laptop; sleep 1; rm -rf /tmp/signal/new; cp -r /root/wifi/new /tmp/signal/; {I}update; touch /tmp/signal/keep; sleep 2; for i in 1 2 3 4 5; do ubus call rk devices >/dev/null; sleep 2; done', 50)
    laptop.run('true'); archer.run('for b in 5 2 4; do mkdir -p /tmp/fake/$b; echo lab-old-key-0 > /tmp/fake/$b/old; done')
    laptop.run('(sh /root/wifi/quick.sh > /tmp/q.out 2>&1 </dev/null &)'); time.sleep(85); r = laptop.run('cat /tmp/q.out'); check('every next change begins', r.count('later: ') == 7 and 'refused' not in r and ' 0 running' not in r, r[:400])   # without the waiting for the lock it was stuck at once

def visits():   # allowed for a day or a week: with the clock, over restarts, and also while the Archer is in charge
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); house(); do, see, ping, H = guest_tools(laptop); call, row, steady, now, hm = time_tools(laptop); OK = {'ok': True}
    PC, S, N, G = PHONES['pc'].lower(), PHONES['stranger'].lower(), PHONES['new'].lower(), GUESTS['garc']; w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None); [lease(p) for p in ('pc', 'stranger', 'new', 'garc')]; [web(p) for p in ('pc', 'stranger', 'new', 'garc')]
    there = lambda m: m in archer.run('nft list set inet fw4 rk_home').lower(); saved = lambda b, m: m in b.run('uci -q get firewall.rk_home.entry').lower(); sect = lambda m: laptop.run(f"uci -q show rk.d{m.replace(':', '')}")
    def until(f, t=20):
        e = time.time()
        while not f() and time.time() - e < t: time.sleep(.5)
        return f()
    n = now(); r = call('guest', mac=S, net='home', minutes=1440); d = row(S); check('a day: internet at once', r == OK and web('stranger') == '200' and d['state'] == 'in' and d['allowed'] and abs(d['until'] - n - 86400) < 20 and d.get('left') is None, d); check('the Archer has it too', until(lambda: there(S)) and saved(archer, S))
    r = call('guest', mac=N, net='home', minutes=10080); check('a week', r == OK and web('new') == '200' and abs(row(N)['until'] - n - 604800) < 20)
    bad = [call('guest', mac=S, net='home', minutes=1440), call('guest', mac=PC, net='home', minutes=1440), call('guest', mac=G, net='guest', minutes=1440), call('guest', mac=G, net='guest', minutes=10080), call('guest', mac=G, net='guest', minutes=600), call('guest', mac='nonsense', net='home', minutes=1440)]
    check('not for a device that is allowed already, not on Guest-WiFi, no other times', bad == [{'ok': False}] * 6 and row(PC)['until'] == 0 and web('garc') == '000', bad); call('hours', mac=S, daily=60); check('limits work for a visitor', row(S)['daily'] == 60); call('hours', mac=S)
    laptop.run('sync; reboot', 5); laptop.on = False; laptop.buf = ''; t = time.time(); check('laptop off: the visitors have internet through the Archer', until(lambda: web('stranger', t=1) == '200' and web('new', t=1) == '200', 40), f'{time.time() - t:.0f} s'); laptop.login(); w.wait('laptop', 90); [lease(p) for p in ('stranger', 'new')]
    n = now(); check('after the restart: still in, with the same end', web('stranger') == '200' and 80000 < row(S)['until'] - n < 86400, row(S)['until'] - n)
    b = steady('new'); a = steady('stranger'); time.sleep(2); laptop.run(f'date -s @{n + 86400 + 60}'); t = time.time()
    while a.wait() == 0 and time.time() - t < 75: a = steady('stranger')   # one download after the other, until one is cut off
    check('a day later: it ends by itself, a running download too', a.returncode != 0, f'after {time.time() - t:.0f} s'); d = row(S); check('the device is waiting again', web('stranger') == '000' and d['state'] == 'waiting' and d['until'] == 0 and not d['allowed'] and sect(S) == '', (d, sect(S))); check('on the Archer too', until(lambda: not there(S)) and not saved(archer, S)); check('the week goes on', web('new') == '200' and row(N)['state'] == 'in' and b.poll() != 1); b.kill()
    call('rename', mac=S, name='Uncle'); call('guest', mac=S, net='home', minutes=1440); r = call('allow', mac=S, net='home'); check('from a visit to always', r == OK and row(S)['until'] == 0 and row(S)['allowed'] and web('stranger') == '200')
    r = call('forget', mac=N, net='home'); check('End now', r == OK and web('new') == '000' and row(N)['state'] == 'waiting' and sect(N) == '', sect(N)); call('guest', mac=N, net='home', minutes=1440); call('block', mac=N, net='home'); call('let_in', mac=N, net='home'); check('a blocked visitor is no visitor any more', web('new') == '000' and row(N)['until'] == 0 and row(N)['state'] == 'waiting', sect(N))
    r = call('guest', mac=N, net='home', minutes=60); check('1 hour works as before', r == OK and web('new') == '200' and row(N)['left'] > 3500 and row(N)['until'] == 0); laptop.run(f'date -s @{now() + 20 * 86400}; sleep 1'); time.sleep(65); check('20 days later: Always stays', web('stranger') == '200' and web('pc') == '200'); print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode' | grep -iE 'err|fail' | tail -5") or 'none')

def names():   # easy names for the home devices
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); house(); call, row, steady, now, hm = time_tools(laptop); w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None); [lease(p) for p in ('pc', 'phone1', 'iphone', 'stranger')]; [web(p) for p in ('pc', 'phone1', 'iphone', 'stranger')]
    PC, V, P, S = PHONES['pc'].lower(), PHONES['phone1'].lower(), PHONES['iphone'].lower(), PHONES['stranger'].lower(); ip = lambda p: re.search(r'192\.168\.3\.\d+', ns(p, 'ip -4 addr show dev c0'))[0]; print('      addresses:', ip('pc'), ip('phone1'))
    open(T + '/dns.py', 'w').write(r'''import socket,struct,sys
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.settimeout(3); n=sys.argv[2]
s.sendto(struct.pack('>6H',7,0x100,1,0,0,0)+b''.join(bytes([len(x)])+x.encode() for x in n.split('.'))+b'\0'+struct.pack('>2H',1,1),(sys.argv[1],53)); d=s.recv(2000); k=struct.unpack('>6H',d[:12])[3]; i=12
while d[i]: i+=d[i]+1
i+=5
for _ in range(k):
    i+=2; t,c,l,z=struct.unpack('>2HIH',d[i:i+10]); i+=10
    if t==1: print('answer='+'.'.join(map(str,d[i:i+4])))
    i+=z
''')
    def ask(p, name, server='192.168.3.1'): return ' '.join(sorted(set(re.findall(r'answer=(\S+)', ns(p, f'python3 {T}/dns.py {server} {name}', False)))))
    for m, n in ((PC, 'PC'), (V, 'Phone1')): laptop.run(f"i=rk.d{m.replace(':', '')}; uci set $i=device; uci set $i.name={n}; uci commit rk")   # at home every device has a saved name
    pid = laptop.run('pgrep dnsmasq | tr "\\n" " "'); t = time.time()
    while time.time() - t < 70 and ask('iphone', 'pc.lan') == '': time.sleep(2)
    check('the page has a name', ask('iphone', 'rk.lan') == '192.168.3.210' and ns('pc', "curl -s -L -m 5 -o /dev/null -w '%{http_code}' --resolve rk.lan:80:192.168.3.210 http://rk.lan/rk", False) == '200', f'after {time.time() - t:.0f} s'); check('names from the page', ask('iphone', 'pc.lan') == ip('pc') and ask('iphone', 'phone1.lan') == ip('phone1'), (ask('iphone', 'pc.lan'), ask('iphone', 'phone1.lan'))); check('the name server did not restart for it', laptop.run('pgrep dnsmasq | tr "\\n" " "') == pid, pid)
    [lease(p) for p in ('pc', 'phone1')]; check('the page keeps the capital letters when a device renews its address', (row(PC)['name'], row(V)['name']) == ('PC', 'Phone1'), (row(PC)['name'], row(V)['name'], laptop.run('cut -d" " -f3,4 /tmp/dhcp.leases')))
    call('rename', mac=PC, name="Sam's Server (No. 1)!"); time.sleep(1); check('another name counts at once', ask('iphone', 'sam-s-server-no-1.lan') == ip('pc') and row(PC)['address'] == 'sam-s-server-no-1.lan', row(PC)['address']); check('and the old one is gone', ask('iphone', 'pc.lan') == '', ask('iphone', 'pc.lan'))
    call('rename', mac=V, name="Sam's server no 1"); time.sleep(1); a = {row(PC)['address'], row(V)['address']}; check('two with the same name', a == {'sam-s-server-no-1.lan', 'sam-s-server-no-1-2.lan'} and {ask('iphone', x) for x in a} == {ip('pc'), ip('phone1')}, a)
    for bad in ('rk', 'localhost', 'wpad'): call('rename', mac=V, name=bad); check(f'nobody can take the name {bad}', row(V)['address'] == f'{bad}-2.lan', row(V)['address'])
    check('rk.lan is still the page', ask('iphone', 'rk.lan') == '192.168.3.210'); K = '\u0c95\u0ca8\u0ccd\u0ca8\u0ca1'; call('rename', mac=V, name=K); check('a name in Kannada: no easy name', row(V)['address'] is None and row(V)['name'] == K, row(V)); call('rename', mac=V, name='x; touch /tmp/hacked # $(id)'); check('nothing can sneak in', row(V)['address'] == 'x-touch-tmp-hacked-id.lan' and 'No such' in laptop.run('ls /tmp/hacked 2>&1'), row(V)['address'])
    call('rename', mac=S, name='Stranger'); check('a waiting device gets none', ask('iphone', 'stranger.lan') == '' and row(S)['address'] is None); call('allow', mac=S, net='home'); t = time.time()
    while time.time() - t < 65 and ask('iphone', 'stranger.lan') == '': time.sleep(2)
    check('an allowed one does', ask('iphone', 'stranger.lan') == ip('stranger'), f'after {time.time() - t:.0f} s'); W = 'cat /etc/rk-names; ls -l /etc/rk-names; date -r /etc/rk-names +%s'; f = laptop.run(W); time.sleep(62); check('the file is written only when something changes', laptop.run(W) == f, f)
    call('limit', mac=P, adult=True, youtube=False, games=True, sites=''); time.sleep(3); check('a device with limits can use the names too', ask('iphone', 'rk.lan') == '192.168.3.210' and ask('iphone', 'stranger.lan') == ip('stranger')); lease('pc'); call('rename', mac=PC, name=''); time.sleep(1); check('without an own name: back to the one from before', row(PC)['name'] == 'PC' and ask('iphone', 'pc.lan') == ip('pc'), row(PC)['name'])
    laptop.run('sync; reboot', 5); laptop.on = False; laptop.buf = ''; laptop.login(); w.wait('laptop', 90); lease('iphone'); t = time.time()
    got = []
    while time.time() - t < 20: got.append((f'{time.time() - t:.0f} s', ask('iphone', 'pc.lan'), ask('iphone', 'stranger.lan'))); time.sleep(.5)
    t2 = time.time(); g = lease('garc') or lease('garc'); check('a guest gets an address after the restart', bool(g), (g, f'{time.time() - t2:.0f} s')); check('after a restart of the laptop, before the devices say anything', all(x[1:] == (ip('pc'), ip('stranger')) for x in got[-10:]), [x for x in got if x[1:] != (ip('pc'), ip('stranger'))] or 'always answered'); print('      errors in the laptop log:', laptop.run("logread | grep -iE 'dnsmasq|rk-|rpcd|ucode' | grep -iE 'err|fail|bad' | tail -5") or 'none')

def air():   # the channels and what the boxes repaired, on the page's side, with the installer. fake-box.sh plays the boxes
    archer = VM('archer'); laptop = VM('laptop'); archer.login(); laptop.login(); w = Watch(); check('laptop is the main router', w.wait('laptop', 90) is not None); I = 'sh /tmp/signal/signal-install.sh '; J = __import__('json'); [lease(p) for p in ('pc', 'phone1')]
    for b in (archer, laptop): b.run('cp -r /root/signal /tmp/')
    laptop.run('cp -r /root/four/before/* /; rm -f /usr/sbin/rk-channels'); archer.run('cp -r /root/four/before/* /; for x in 2 4; do ip addr add 192.168.3.$x/24 dev br-lan; done'); key = laptop.run(I + 'key').splitlines()[-1]; host = re.search(r'ssh-ed25519 \S+', archer.run('dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key'))[0]
    archer.run(f"echo '{key}' > /tmp/signal/rk_signal.pub; {I}box 02:00:00:00:01:01; touch /tmp/signal/keep; cp -r /root/four/before/* /", 30); laptop.run('for x in 5 2 4; do echo "192.168.3.$x ' + host + f'"; done > /tmp/signal/hosts; {I}laptop; touch /tmp/signal/keep; cp -r /root/four/before/* /; sleep 2', 30)
    F = 'md5sum /etc/sysupgrade.conf /usr/sbin/rk-* /etc/init.d/rk-* /usr/share/rpcd/ucode/rk.uc /usr/share/rpcd/acl.d/rk.json /www/rk/index.html 2>/dev/null; ls /etc/rc.d; pgrep -f "rk-box watch"'; before = [b.run(F) for b in (archer, laptop)]
    for b in (archer, laptop): b.run('rm -rf /tmp/signal/new; cp -r /root/four/new /tmp/signal/')
    a = [b.run(I + 'update; sleep 1', 30)[-9:] for b in (archer, laptop)]; x = [archer.run('ls -l /usr/sbin/rk-box /etc/init.d/rk-watch | cut -c1-10; pgrep -f "rk-box watch" | wc -l; ls /etc/rc.d | grep -c rk-watch'), laptop.run('ls -l /usr/sbin/rk-channels | cut -c1-10')]; b = [b.run(I + 'undo; sleep 1; ' + F, 30) for b in (archer, laptop)]
    check('installed on a box and the laptop', a == ['installed'] * 2 and x == ['-rwxr-xr-x\n-rwxr-xr-x\n1\n1', '-rwxr-xr-x'], (a, x)); check('and undone', b == before, '' if b == before else (before, b)); [b.run(I + 'update; touch /tmp/signal/keep; sleep 1', 30) for b in (archer, laptop)]
    archer.run('/etc/init.d/rk-watch stop; cat /root/wifi/fake > /usr/sbin/rk-hear; kill $(pgrep -f sbin/rk-hear)'); look = lambda: J.loads(laptop.run('ubus call rk devices')); st = lambda r: ' '.join(b['state'] for b in r['boxes']); call = lambda m, **x: J.loads(laptop.run("ubus call rk %s '%s'" % (m, J.dumps(x))) or '{}')
    def until(f, t=60):
        e = time.time(); r = look()
        while not f(r) and time.time() - e < t: time.sleep(.7); r = look()
        return r
    def says(b, now, busy): archer.run("mkdir -p /tmp/fake/%s; echo '%s' > /tmp/fake/%s/look" % (b, J.dumps({'now': now, 'busy': dict(zip(('1', '6', '11'), busy)), 'others': {'1': 3, '6': 2, '11': 0}}), b))
    did = lambda act: lambda r: r['air'].get('step') in ('done', 'stopped') and r['air']['act'] == act; best = lambda r: {b: (int(x['now']), x['best']) for b, x in sorted(r['air']['boxes'].items())}; ALL = lambda r: st(r) == 'ok ok ok'; OK, NO = {'ok': True}, {'ok': False}
    says(5, 1, (68, 75, 63)); says(2, 11, (5, 4, 11)); says(4, 6, (17, 21, 25)); r = until(ALL, 40); check('all three answer, nothing known yet', ALL(r) and r['air'] == {} and call('channels', act='change') == NO and call('channels', act='nonsense') == NO, (st(r), r['air']))
    q = call('channels', act='look'); r = look(); check('looking: busy, and nothing else may start', q == OK and r['air']['busy'] and [call('channels', act='look'), call('restart', box='4'), call('password', act='new', key='another-password')] == [NO] * 3, r['air']); r = until(did('look'), 40); check('at home it stays: Archer 1, Extender 11, Jio box 6', best(r) == {'5': (1, 1), '2': (11, 11), '4': (6, 6)} and not r['air']['busy'], r['air']); check('the change does nothing then', call('channels', act='change') == OK and until(did('change'), 20)['air']['step'] == 'done' and 'No such' in archer.run('cat /tmp/fake/orders 2>&1'))
    says(5, 1, (90, 75, 20)); call('channels', act='look'); r = until(did('look'), 40); check('one channel much better, and the other box moves out of the way', best(r)['5'] == (1, 11) and best(r)['2'][1] != 11, best(r)); seen = set(); q = call('channels', act='change')
    for _ in range(60):
        r = look(); seen.add((r['air']['step'], r['air'].get('box')))
        if did('change')(r): break
        time.sleep(.5)
    o = archer.run('cat /tmp/fake/orders').split('\n'); check('changed, only where it helps', q == OK and r['air']['step'] == 'done' and '5 channel 11' in o and len(o) == 2 and all(a == b for a, b in best(r).values()), (o, best(r))); check('the page saw which box', ('change', '5') in seen, seen)
    archer.run('rm /tmp/fake/orders; echo channel > /tmp/fake/5/broken'); call('channels', act='look'); until(did('look'), 40); call('channels', act='change'); r = until(did('change'), 60); check('a box that can not: the page says so', (r['air']['step'], r['air']['box'], r['air']['why']) == ('stopped', '5', 'failed'), r['air']); archer.run('rm /tmp/fake/5/broken')
    archer.run('touch /tmp/fake/4/deaf'); call('channels', act='look'); r = until(did('look'), 40); check('a box that can not listen is left out', r['air']['silent'] == ['4'] and set(r['air']['boxes']) == {'5', '2'}, r['air']); archer.run('rm /tmp/fake/4/deaf; touch /tmp/fake/4/off /tmp/fake/2/off'); call('channels', act='look'); r = until(did('look'), 40); check('boxes without 2.4 GHz are not called silent', r['air']['silent'] == [] and set(r['air']['boxes']) == {'5'}, r['air']); archer.run('rm /tmp/fake/4/off /tmp/fake/2/off')
    n = int(time.time()); archer.run(f"echo '\"memory\"' > /tmp/fake/5/trouble; echo '[ \"{n}\", \"restart\", \"link\", \"yes\" ]' > /tmp/fake/4/did"); r = until(lambda r: r['boxes'][0].get('trouble') and r['boxes'][2].get('did'), 20); check('troubles and repairs reach the page', r['boxes'][0]['trouble'] == 'memory' and r['boxes'][2]['did'] == [str(n), 'restart', 'link', 'yes'], r['boxes'])
    call('restart', box='2'); r = call('channels', act='look'); check('not while a box restarts', r == {'ok': False, 'away': 'Extender'}, r); q = '{"jsonrpc":"2.0","id":1,"method":"call","params":["00000000000000000000000000000000","rk","channels",{"act":"look"}]}'; r = ns('pc', f"curl -s -m 5 -H 'Content-Type: application/json' -d '{q}' http://192.168.3.210/ubus", False); check('nothing without login', '-32002' in r, r); check('internet works', web('pc') == '200'); print('      errors in the laptop log:', laptop.run("logread | grep -iE 'nft|rk-|rpcd|ucode' | grep -iE 'err|fail' | tail -5") or 'none')

def look():   # for finding a fault: python3 lab.py look 'laptop: command' 'archer: command' ...
    v = {'archer': VM('archer'), 'laptop': VM('laptop')}; [x.login() for x in v.values()]; time.sleep(4)
    for c in sys.argv[2:]: box, cmd = c.split(': ', 1); print(f'--- {box}: {cmd}\n{v[box].run(cmd, 40)}', flush=True)

t0 = time.time(); signal.signal(signal.SIGTERM, lambda *_: sys.exit('stopped, took too long'))
try: net(); globals()[PART]()
finally:
    for p in procs:
        try: os.killpg(p.pid, signal.SIGKILL)
        except OSError: pass
    for n in ['sw', 'air', 'act', 'net', 'rkt', 'rkg', *PHONES]: sh(f'ip netns del {L}{n}', False)
print(f'RESULT {PART}:', 'ALL PASSED' if not fails else 'FAILED: ' + ', '.join(fails), f'({time.time()-t0:.0f} s)')
