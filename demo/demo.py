# The RK-Router page with an invented house, so it can be tried without any router.
#
#   python demo/demo.py        then open http://127.0.0.1:8080 and log in with any password
#
# Only this computer can open it. Nothing is saved: start it again and everything is as before.
# The page is the real one, files/www/rk/index.html. This file only answers its questions, like rk.uc does on the router.
import json, math, random, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / 'files/www/rk/index.html'
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
SESSION = 'd' * 32
START = time.time()
DOWN = {   # when each internet line was down, and for how long
    'Airtel': [(int(START) - 86400 * days - 4000, seconds) for days, seconds in ((20, 660), (6, 140), (1, 252))],
    'ACT': [(int(START) - 260000, 1300)]}
MB, GB = 10**6, 10**9


def mac(n):
    return f'02:00:00:00:00:{n:02d}'


def device(n, name, ip, state='in', heard=None, now=(0, 0), today=0, **more):
    """now: Mbps down and up. today: bytes. heard: signal, router and band."""
    return {
        'mac': mac(n), 'name': name, 'ip': ip, 'state': state, 'allowed': state != 'waiting',
        'heard': heard and dict(zip(('signal', 'box', 'band'), heard), ago=500),
        'speed': now, 'today': today,
        'limits': [], 'sites': [], 'off': None, 'daily': 0, 'spent': 0, 'keep': False, 'own': False,
        'extra': {'until': 0, 'minutes': 0}, 'line': None, 'until': 0, 'address': None, **more}


HOME = [
    device(10, 'New phone', '192.168.3.125', 'waiting', (-58, 'Extender', '5 GHz')),
    device(11, 'Work PC', '192.168.3.121', now=(4.2, .6), today=1.8 * GB, keep=True, line='ACT', address='work-pc.lan'),
    device(12, 'Mum phone', '192.168.3.122', heard=(-52, 'Archer', '5 GHz'), now=(12.3, .4), today=2.1 * GB, address='mum-phone.lan'),
    device(13, 'Living room TV', '192.168.3.123', heard=(-67, 'Extender', '5 GHz'), now=(18, .3), today=6.4 * GB,
           limits=['adult'], address='living-room-tv.lan'),
    device(14, 'Kids tablet', '192.168.3.124', heard=(-71, 'Jio box', '2.4 GHz'), now=(2.1, .1), today=740 * MB,
           limits=['adult', 'games'], sites=['instagram.com'], off='21:30-06:30', daily=120, spent=4500, address='kids-tablet.lan'),
    device(15, 'Home server', '192.168.3.20', now=(0, .1), today=60 * MB, keep=True, address='home-server.lan'),
]
GUESTS = [
    device(20, 'Friend phone', '192.168.60.120', 'waiting', (-74, 'Jio box', '2.4 GHz')),
    device(21, 'Cousin phone', '192.168.60.121', heard=(-61, 'Extender', '2.4 GHz'), now=(1.6, .2), today=95 * MB, end=START + 1500),
]
BOXES = {'5': 'Archer', '2': 'Extender', '4': 'Jio box'}
house_paused = False
restarted = {}                       # box: when
change = {'act': None, 'at': 0}      # the Wi-Fi password
second = None                        # which second password works: new, old or none
channels = {'act': None, 'at': 0}
air = {
    '5': {'now': '1', 'busy': {'1': 65, '6': 71, '11': 65}, 'others': {'1': 31, '6': 17, '11': 18}, 'best': 1},
    '2': {'now': '11', 'busy': {'1': 9, '6': 17, '11': 6}, 'others': {'1': 5, '6': 8, '11': 4}, 'best': 11},
    '4': {'now': '6', 'busy': {'1': 15, '6': 41, '11': 25}, 'others': {'1': 6, '6': 15, '11': 9}, 'best': 1}}


def find(address):
    return next(d for d in HOME + GUESTS if d['mac'] == address)


def closed(d):
    """The end of the set hours, when the device is in them now."""
    clock = time.strftime('%H:%M')
    for hours in (d['off'] or '').split():
        a, b = hours.split('-')
        if (a <= clock < b) if a < b else (clock >= a or clock < b):
            return b
    return False


def shown(d):
    """A device the way the page wants it."""
    if d['state'] == 'kicked' and d['kicked'] < time.time():
        d['state'] = 'in'
    d = dict(d)
    if d['state'] == 'kicked':
        d['kick'] = int(d['kicked'] - time.time())
    if d.get('end'):
        d['left'] = max(0, int(d['end'] - time.time()))
    d['rest'] = max(0, (d['daily'] + d['extra']['minutes']) * 60 - d['spent']) if d['daily'] else None
    d['paused'] = 'device' if d['own'] else 'house' if house_paused and not d['keep'] else None
    d['closed'] = False if d['extra']['until'] else closed(d)
    quiet = d['state'] != 'in' or d['paused'] or d['closed']
    down, up = (0, 0) if quiet else d['speed']
    d['used'] = {'now': [int(down * MB * random.uniform(.8, 1.2)), int(up * MB)], 'today': [int(d['today'] * .93), int(d['today'] * .07)]}
    if d['heard']:
        d['heard'] = {**d['heard'], 'signal': d['heard']['signal'] + random.randint(-1, 1)}
    return d


def speed_at(t):
    """Download and upload of the whole house in bits per second. The same second always gives the same answer."""
    r = random.Random(t)
    down = 34 + 22 * math.sin(t / 9) + 9 * math.sin(t / 2.7) + r.uniform(0, 8)
    return int(max(1, down) * MB), int((3 + 2 * math.sin(t / 7) + r.random()) * MB)


def box(n):
    name, age = BOXES[n], time.time() - restarted.get(n, 0)
    before = {'5': 'laptop', '2': 'Archer', '4': 'Extender'}[n]
    upstream = {'5': [], '2': ['5'], '4': ['2', '5']}[n]
    state = 'restarting' if age < 12 else 'waits' if any(time.time() - restarted.get(u, 0) < 15 for u in upstream) else 'ok'
    count = [sum(1 for d in HOME + GUESTS if d['heard'] and d['heard']['box'] == name and d['heard']['band'] == band) for band in ('5 GHz', '2.4 GHz')]
    memory, heat, link, cable = {
        '5': ([17100, 55824], None, None, 1000),
        '2': ([138976, 247876], 69, {'signal': -52, 'speed': 585}, None),
        '4': ([332256, 442552], 46, {'signal': -58, 'speed': 780}, None)}[n]
    return {'id': n, 'name': name, 'from': before, 'state': state, 'on': int(time.time() - START) + 190000, 'memory': memory, 'heat': heat,
            'link': link, 'cable': cable, 'devices': count, 'second': second, 'kept': False, 'trouble': None, 'did': None}


STEPS = {   # changing the Wi-Fi password, box by box
    'new': [('ask', ''), ('add', 'Archer'), ('add', 'Extender'), ('add', 'Jio box'), ('link', 'Extender'), ('link', 'Jio box')],
    'only': [('only', 'Jio box'), ('only', 'Extender'), ('only', 'Archer')],
    'again': [('again', 'Archer'), ('again', 'Jio box')],
    'cancel': [('back', 'Jio box'), ('drop', 'Archer')]}


def password_state():
    global second
    act, age = change['act'], int(time.time() - change['at'])
    if not act:
        return {'missing': []}
    if age // 3 < len(STEPS[act]):
        step, where = STEPS[act][age // 3]
        return {'act': act, 'step': step, 'box': where or None, 'why': '', 'busy': True, 'age': 1, 'missing': []}
    second = {'new': 'new', 'only': None, 'again': 'old', 'cancel': None}[act]
    return {'act': act, 'step': 'done', 'box': None, 'why': '', 'busy': False, 'age': age, 'missing': []}


def channel_state():
    act, age = channels['act'], int(time.time() - channels['at'])
    if not act:
        return {}
    if act == 'look':
        return {'act': act, 'step': 'look' if age < 6 else 'done', 'boxes': {} if age < 6 else air, 'silent': [], 'busy': age < 6, 'age': age}
    if age < 6:
        return {'act': act, 'step': 'change', 'box': '4', 'boxes': air, 'busy': True, 'age': 1}
    for b in air.values():
        b['now'] = str(b['best'])
    return {'act': act, 'step': 'done', 'boxes': air, 'busy': False, 'age': age}


def devices(_):
    return {
        'air': channel_state(), 'password': password_state(), 'paused': house_paused, 'boxes': [box(n) for n in BOXES], 'page': 'demo',
        'line': {'main': True, 'works': True, 'name': 'Airtel', 'both': [
            {'name': name, 'used': name == 'Airtel', 'ms': ms, 'since': 0, 'last': DOWN[name][-1][0], 'long': DOWN[name][-1][1], 'watched': int(START) - 2600000}
            for name, ms in (('Airtel', 4.1), ('ACT', 3.2))]},
        'boards': [{'wifi': 'Home-WiFi', 'net': 'home', 'on': True, 'devices': [shown(d) for d in HOME]},
                   {'wifi': 'Guest-WiFi', 'net': 'guest', 'on': True, 'devices': [shown(d) for d in GUESTS]}]}


def speed(_):
    now = int(time.time())
    return {'speeds': [[t * 1000, *speed_at(t)] for t in range(now - 61, now + 1)]}


def history(_):
    r, now = random.Random(5), int(time.time())
    usual = {mac(11): (7 * GB, 30000), mac(12): (4 * GB, 16000), mac(13): (12 * GB, 19000), mac(14): (2 * GB, 6500), mac(15): (GB / 3, 2000), 'others': (GB / 2, 4000)}
    days = {time.strftime('%Y-%m-%d', time.localtime(now - 86400 * k)): {
        who: [int(size * r.uniform(.2, 1.5)), int(size * .08 * r.random()), int(busy * r.uniform(.3, 1.4))] for who, (size, busy) in usual.items()} for k in range(30)}
    return {'today': time.strftime('%Y-%m-%d'), 'days': days, 'names': {**{d['mac']: d['name'] for d in HOME}, 'others': 'Guests and others'},
            'lines': DOWN}


def door(act, a):
    """The buttons that let a device in or keep it out."""
    d = find(a['mac'])
    was_kicked = d['state'] == 'kicked'
    d['allowed'] = act in ('allow', 'guest', 'kick') or act == 'let_in' and was_kicked
    d['state'] = {'allow': 'in', 'guest': 'in', 'kick': 'kicked', 'block': 'blocked', 'let_in': 'in' if was_kicked else 'waiting', 'forget': 'waiting'}[act]
    d['kicked'] = time.time() + 300
    had = max(0, (d.get('end') or 0) - time.time())   # a guest who still has time gets it on top
    d['until'], d['end'] = 0, None
    if act == 'guest':
        if a['minutes'] > 60:
            d['until'] = int(time.time()) + 60 * a['minutes']
        else:
            d['end'] = time.time() + had + 60 * a['minutes']


def limit(a):
    sites = a['sites'].split()
    for s in sites:
        if '.' not in s:
            return {'ok': False, 'bad': s}
    find(a['mac']).update(limits=[x for x in ('adult', 'youtube', 'games') if a[x]], sites=sites)


def hours(a):
    find(a['mac']).update(off=a['off'] or None, daily=a['daily'], keep=a['keep'])


def extra(a):
    d = find(a['mac'])
    e = d['extra'] if a['minutes'] else {'until': 0, 'minutes': 0}
    if a['minutes']:
        e = {'until': max(e['until'], int(time.time())) + 1800 if d['off'] else 0, 'minutes': e['minutes'] + 30 if d['daily'] else 0}
    d['extra'] = e


def pause(a):
    global house_paused
    if a.get('house'):
        house_paused = a['on']
    else:
        find(a['mac'])['own'] = a['on']


ANSWERS = {
    'devices': devices, 'speed': speed, 'history': history, 'limit': limit, 'hours': hours, 'extra': extra, 'pause': pause,
    'rename': lambda a: find(a['mac']).update(name=a['name'] or 'Phone'),
    'way': lambda a: find(a['mac']).update(line='ACT' if a['act'] else None),
    'password': lambda a: change.update(act=a['act'], at=time.time()),
    'channels': lambda a: channels.update(act=a['act'], at=time.time()),
    'restart': lambda a: restarted.update({a['box']: time.time()}),
    **{act: lambda a, act=act: door(act, a) for act in ('allow', 'guest', 'forget', 'kick', 'block', 'let_in')}}


class Demo(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, body, kind):
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.send(PAGE.read_bytes(), 'text/html; charset=utf-8')

    def do_POST(self):   # the same way of asking as on the router: ubus over JSON-RPC
        session, _, method, args = json.loads(self.rfile.read(int(self.headers['Content-Length'])))['params']
        if method == 'login':
            result = [0, {'ubus_rpc_session': SESSION}]
        elif session != SESSION:
            return self.send(json.dumps({'jsonrpc': '2.0', 'id': 1, 'error': {'code': -32002, 'message': 'Access denied'}}).encode(), 'application/json')
        elif method == 'destroy':
            result = [0]
        else:
            result = [0, ANSWERS[method](args) or {'ok': True}]
        self.send(json.dumps({'jsonrpc': '2.0', 'id': 1, 'result': result}).encode(), 'application/json')


if __name__ == '__main__':
    print(f'RK-Router demo: http://127.0.0.1:{PORT}   (any password, Ctrl+C stops it)')
    try:
        ThreadingHTTPServer(('127.0.0.1', PORT), Demo).serve_forever()
    except KeyboardInterrupt:
        pass
