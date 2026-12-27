# Starts the RK-Router image in an emulator from a pretend USB pendrive and checks it. Works on a copy of the image.
import glob, gzip, os, re, shutil, socket, subprocess, sys, time
PART = sys.argv[1]   # basic or power: run both at the same time
W = '/home/build/rk-test-' + PART; os.makedirs(W, exist_ok=True)
gz = [f for f in glob.glob('/home/build/openwrt/bin/targets/x86/64/*squashfs-combined.img.gz')][0]
img = W + '/pendrive.img'
p = subprocess.run(['sh', '-c', f'gzip -dc "{gz}" > {img}']); size = os.path.getsize(img)
os.truncate(img, 57 * 2**30)  # same size as the real pendrive, sparse
print('image', os.path.basename(gz), size // 2**20, 'MB unpacked')
fails = []
def check(name, ok, info=''):
    print(('PASS  ' if ok else 'FAIL  ') + name + (('   ' + info) if info else ''))
    if not ok: fails.append(name)
class VM:
    def __init__(s, shot=None):
        for f in ('ser', 'mon'):
            if os.path.exists(f'{W}/{f}'): os.remove(f'{W}/{f}')
        s.t = time.time()
        s.q = subprocess.Popen(['qemu-system-x86_64', '-machine', 'q35,accel=kvm:tcg', '-cpu', 'max', '-m', '2048', '-smp', '2',
            '-device', 'qemu-xhci', '-drive', f'if=none,id=d,file={img},format=raw,cache=writethrough', '-device', 'usb-storage,drive=d,removable=on',
            '-nic', 'user,model=e1000e,restrict=on', '-display', 'none', '-vga', 'std',
            '-serial', f'unix:{W}/ser,server,nowait', '-monitor', f'unix:{W}/mon,server,nowait'])
        time.sleep(1); s.c = socket.socket(socket.AF_UNIX); s.c.connect(W + '/ser'); s.c.settimeout(0.5); s.buf = ''
    def read(s, pat, t):
        end = time.time() + t
        while time.time() < end:
            m = re.search(pat, s.buf)
            if m: return m
            try: s.buf += s.c.recv(65536).decode('utf-8', 'replace')
            except socket.timeout: pass
        return None
    def login(s):
        ok = s.read(r'Please press Enter to activate', 90); sec = time.time() - s.t
        time.sleep(6); s.c.sendall(b'\n'); s.read(r'root@[\w()-]*:.*# ', 10); return bool(ok), sec
    def run(s, cmd, t=15):
        s.n = getattr(s, 'n', 0) + 1; s.buf = ''
        s.c.sendall(f'echo BEG""IN{s.n}; {cmd}; echo EN""D{s.n}=$?\n'.encode())
        if not s.read(rf'END{s.n}=\d+', t): return 'NO ANSWER'
        return s.buf.replace('\r', '').split(f'BEGIN{s.n}\n', 1)[-1].split(f'END{s.n}=')[0].strip()
    def mon(s, cmd):
        m = socket.socket(socket.AF_UNIX); m.connect(W + '/mon'); time.sleep(.2); m.sendall(cmd.encode() + b'\n'); time.sleep(1); m.close()
v = VM(); ok, sec = v.login(); check('starts from the USB drive in old BIOS mode', ok, f'{sec:.0f} seconds')
if not ok: print(v.buf[-3000:]); v.q.kill(); sys.exit(1)
v.run('dmesg -n 1'); time.sleep(8)
if PART == 'basic':
    print(v.run('cat /etc/banner; rk'))
    check('name', v.run('uci get system.@system[0].hostname') == 'RK-Router')
    check('own address range', '192.168.50.1/24' in v.run('ip -4 addr show br-lan'))
    check('gives out no addresses', v.run("netstat -lnu | grep -cE ':(67|547) '") == '0')
    check('sends no IPv6 router messages', v.run('uci -q get dhcp.lan.ra; uci -q get dhcp.lan.dhcpv6') == '')
    check('does not act as the main router before its settings are back', v.run('pgrep -f rk-gate; ip -4 addr | grep -c "192.168.3[.]"') == '0')
    check('no login key from the Jio build', v.run('ls /etc/dropbear/authorized_keys /etc/jio-ok /etc/init.d/jio-safety 2>/dev/null | wc -l') == '0')
    check('control page answers', 'cgi-bin/luci' in v.run('uclient-fetch -qO- http://127.0.0.1/'))
    for m in ('r8169', 'r8152', 'ax88179_178a', 'iwlmvm', 'rtl8821ae', 'ath10k_pci', 'i915'):
        check('driver ' + m, v.run(f'ls /lib/modules/*/{m}.ko 2>/dev/null | wc -l') == '1')
    print('Wi-Fi chip files:', v.run('ls /lib/firmware | grep -c 3160; ls -d /lib/firmware/ath10k/QCA9377 /lib/firmware/rtlwifi/rtl8821aefw.bin /lib/firmware/rtl_nic 2>&1 | tr "\\n" " "'))
    check('no Wi-Fi switched on', v.run('iw dev 2>/dev/null | grep -c Interface') == '0')
    print('errors in log:', v.run("logread | grep -iE ' err |crash|panic|segfault' | cut -c1-160 | tail -8") or 'none')
    v.mon(f'screendump {W}/screen.ppm')
else:
    v.run('echo kept > /etc/rk-test; sync; sleep 1')
    for i in (1, 2, 3):   # power cuts, the last ones while it is writing
        if i > 1: v.c.sendall(b'while :; do dd if=/dev/urandom of=/root/junk bs=64k count=20 2>/dev/null; done\n'); time.sleep(4)
        v.q.kill(); v.q.wait(); v = VM(); ok, sec = v.login()
        check(f'starts after power cut {i} and keeps settings', ok and v.run('cat /etc/rk-test') == 'kept', f'{sec:.0f} seconds')
v.c.sendall(b'poweroff\n')
try: v.q.wait(25); check('switches off by command', True)
except subprocess.TimeoutExpired: v.q.kill(); check('switches off by command', False)
print('RESULT:', 'ALL PASSED' if not fails else 'FAILED: ' + ', '.join(fails)); sys.exit(bool(fails))
