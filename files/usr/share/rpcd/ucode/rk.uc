// RK-Router: shows who is on the router's own Wi-Fi, and lets the owner allow, kick or block them.
'use strict';

import { chmod, open, popen, readfile, rename as move, stat, unlink, writefile } from 'fs';
import { cursor } from 'uci';
import { connect } from 'ubus';
import * as nl from 'nl80211';
import * as uloop from 'uloop';

const KICK_SECONDS = 300, GUESTS = '/tmp/rk-guests';
// The networks. Each has its own list of approved devices, so an ID copied on the open one is useless on the others.
const TEST = { net: 'test', id: 'default_radio0', list: 'rk_allowed', ip: '192.168.50.' };
// These two come in from the other boxes of the house, so a block there cuts the internet, not the Wi-Fi.
const OPEN = { net: 'guest', id: 'rk_guest', list: 'rk_guest', ip: '192.168.60.', dev: 'br-guest', mark: 'guest_blocked', open: true };
const HOUSE = { net: 'home', list: 'rk_home', ip: '192.168.3.', dev: 'br-lan', mark: 'home_blocked' };
// The Wi-Fi boxes by the last number of their address, and where each gets the network from.
const BOXES = { '5': { name: 'Archer', from: 'laptop' }, '2': { name: 'Extender', from: 'Archer' }, '4': { name: 'Jio box', from: 'Extender' } };
const ORDER = [ '5', '2', '4' ];   // the one next to the laptop first
const LINES = { 'eth0.2': 'Airtel', 'eth0.3': 'ACT' };
const KICK = { list: 'rk_kicked' };   // devices without internet for a few minutes, on any network
const bus = connect();

function dump(cmd, args) {
	return nl.request(cmd, nl.const.NLM_F_DUMP, args) ?? [];
}

let names = {};    // what the Archer said a device is called
let may_ask;       // only one question to the Archer each time, so the page never has to wait long

// The networks that have been set up. Test-WiFi is the laptop's own Wi-Fi, so it only counts while that is on.
function nets() {
	const uci = cursor();
	return [
		...filter([ HOUSE ], n => uci.get('firewall', n.list)),
		...filter([ TEST ], n => uci.get('wireless', n.id) && uci.get('wireless', 'radio0', 'disabled') != '1'),
		...filter([ OPEN ], n => uci.get('network', 'rk_lane'))
	];
}

function own_wifi(n) {
	const ssid = cursor().get('wireless', n.id, 'ssid');
	for (let i in dump(nl.const.NL80211_CMD_GET_INTERFACE, {}))
		if (i.iftype == 3 && i.ssid == ssid)   // 3 = a Wi-Fi network this router makes
			return i.ifname;
}

function mac_of(section) {
	return join(':', map(match(substr(section, 1), /../g), m => m[0]));
}

// Each network has its own blocks.
function blocked(n) {
	if (n.mark) {
		let list = [];
		cursor().foreach('rk', 'device', d => { if (d[n.mark] == '1') push(list, mac_of(d['.name'])); });
		return list;
	}
	return map(cursor().get('wireless', TEST.id, 'maclist') ?? [], m => lc(m));
}

// Saved, so a block is still there after a restart.
function save_blocked(list) {
	const uci = cursor();
	if (length(list)) {
		uci.set('wireless', TEST.id, 'macfilter', 'deny');
		uci.set('wireless', TEST.id, 'maclist', list);
	} else {
		uci.delete('wireless', TEST.id, 'maclist');
		uci.delete('wireless', TEST.id, 'macfilter');
	}
	uci.commit('wireless');
}

// Devices the owner has allowed for good. The firewall gives internet only to these and to guests.
function allowed(n) {
	return map(cursor().get('firewall', n.list, 'entry') ?? [], m => lc(m));
}

// Counted from when the laptop started, so a clock change can't make a guest's time longer or shorter.
function uptime() {
	return int(split(readfile('/proc/uptime'), '.')[0]);
}

// Guests, or kicked devices, and how many seconds each has left. The firewall itself ends their time.
function guests(n) {
	let left = {};
	for (let line in split(readfile(GUESTS) ?? '', '\n')) {
		let f = split(line, ' ');
		if (f[0] == n.list && int(f[2]) > uptime())
			left[f[1]] = int(f[2]) - uptime();
	}
	return left;
}

function save_guest(n, mac, seconds) {
	let text = '';
	for (let w in [ TEST, OPEN, HOUSE, KICK ]) {
		let left = guests(w);
		if (w == n) {
			delete left[mac];
			if (seconds)
				left[mac] = seconds;
		}
		for (let m in keys(left))
			text += `${w.list} ${m} ${uptime() + left[m]}\n`;
	}
	writefile(GUESTS, text);
}

function leases(n) {
	let found = {};
	for (let line in split(readfile('/tmp/dhcp.leases') ?? '', '\n')) {
		let f = split(line, ' ');
		if (length(f) >= 4 && index(f[2], n.ip) == 0)
			found[lc(f[1])] = { ip: f[2], name: f[3] == '*' ? null : f[3] };
	}
	return found;
}

function id(mac) {
	return 'd' + replace(mac, /:/g, '');
}

function valid(mac) {
	mac = lc(mac ?? '');
	return match(mac, /^([0-9a-f][0-9a-f]:){5}[0-9a-f][0-9a-f]$/) ? mac : null;
}

// Changes the block list of the running Wi-Fi without restarting it, so nobody else is dropped.
// mac has passed valid(), so it is safe on a command line.
function live_block(wifi, change, mac) {
	let p = popen(`hostapd_cli -i ${wifi} deny_acl ${change} ${mac}`);
	let answer = trim(p?.read('all') ?? '');
	p?.close();
	return answer == 'OK';
}

// Changes the running firewall without restarting it. The saved list is changed separately.
// The first two steps clear any old entry, so an allowed guest does not keep the old end time.
function live_allow(n, yes, mac, seconds) {
	const list = `element inet fw4 ${n.list}`;
	let steps = `add ${list} { ${mac} }; delete ${list} { ${mac} }`;
	if (yes)
		steps += `; add ${list} { ${mac}${seconds ? ` timeout ${seconds}s` : ''} }`;
	let p = popen(`nft '${steps}' 2>&1`);
	p?.read('all');
	return p?.close() == 0;
}

function save_allowed(n, list) {
	const uci = cursor();
	if (length(list))
		uci.set('firewall', n.list, 'entry', list);
	else
		uci.delete('firewall', n.list, 'entry');
	uci.commit('firewall');
	if (n == HOUSE)
		system('/usr/sbin/rk-sync >/dev/null 2>&1 &');
}

function save_name(mac, name, mark) {
	const uci = cursor();
	uci.set('rk', id(mac), 'device');
	if (name)
		uci.set('rk', id(mac), 'name', name);
	if (mark)
		uci.set('rk', id(mac), mark, '1');
	uci.commit('rk');
}

// Only when no other network needs it: a computer has the same ID everywhere.
function drop_name(mac, mark) {
	const uci = cursor();
	if (mark)
		uci.delete('rk', id(mac), mark);
	const d = uci.get_all('rk', id(mac));
	if (!length(filter(keys(d ?? {}), k => k != 'name' && substr(k, 0, 1) != '.')) && !(mac in allowed(HOUSE)) && !(mac in allowed(TEST)))
		uci.delete('rk', id(mac));
	uci.commit('rk');
}

// Who is on the laptop's own Wi-Fi.
function stations(wifi) {
	const clients = bus.call(`hostapd.${wifi}`, 'get_clients')?.clients ?? {};
	return map(filter(dump(nl.const.NL80211_CMD_GET_STATION, { dev: wifi }),
		s => clients[lc(s.mac)]?.authorized),   // knows the Wi-Fi password
		s => ({
			mac: lc(s.mac), signal: s.sta_info.signal_avg ?? s.sta_info.signal, seconds: s.sta_info.connected_time,
			bytes: (s.sta_info.rx_bytes64 ?? 0) + (s.sta_info.tx_bytes64 ?? 0)
		}));
}

function load(file) {
	try { return json(readfile(file)); } catch (e) {}
}

function read_from(command) {
	let p = popen(command), text = p?.read('all') ?? '';
	p?.close();
	return text;
}

// Who is on the home or guest network. Quiet devices are asked if they are still there, so the next look is right.
function neighbours(n) {
	let list = [], quiet = [];
	for (let line in split(read_from(`ip -4 neigh show dev ${n.dev}`), '\n')) {
		let f = match(line, /^(192\.168\.[0-9.]+) .*lladdr ([0-9a-f:]{17}).* ([A-Z]+) *$/);
		if (!f || f[3] == 'FAILED' || index(f[1], n.ip) != 0)
			continue;
		push(list, { ip: f[1], mac: f[2] });
		if (f[3] == 'STALE')
			push(quiet, f[1]);
	}
	if (length(quiet))
		system(`for i in ${join(' ', quiet)}; do ping -q -c1 -W1 $i & done >/dev/null 2>&1`);
	return list;
}

// The Archer knows the names of devices that joined while the laptop was off.
function ask_name(mac, ip) {
	if (!ip || !match(ip, /^[0-9.]+$/))
		return null;
	if (may_ask && (names[mac]?.until ?? 0) < uptime()) {
		may_ask = false;
		names[mac] = { until: uptime() + 120, name: match(read_from(`timeout 2 nslookup ${ip} 192.168.3.5 2>/dev/null`), /name = ([^ \n]+)\.lan/)?.[1] };
	}
	return names[mac]?.name;
}

// Asks the Wi-Fi boxes how they are and how strongly they hear each device. They only have to work for this while somebody looks at the page.
let asking = {}, looks_since, last_look = -60, restarted = {};
function ask_box(b) {   // each on its own, so one that is off doesn't hold up the others
	asking[b] ??= uloop.process('/usr/sbin/rk-signal', [ b ], {}, () => { delete asking[b]; });
}

function ask_boxes() {
	if (uptime() - last_look > 30)
		looks_since = uptime();
	last_look = uptime();
	let found = {}, boxes = [];
	for (let b, box in BOXES) {
		const file = `/tmp/rk-signal/${b}`;
		let r;
		ask_box(b);
		if (time() - (stat(file)?.mtime ?? 0) <= 15)
			try { r = json(readfile(file)); } catch (e) {}
		// A box remembers a phone for some minutes after it has moved on, so the one that heard it last counts.
		for (let d in r?.heard ?? [])
			if (d.signal && d.ago < (found[lc(d.mac)]?.ago ?? 1000000000))
				found[lc(d.mac)] = { box: box.name, signal: d.signal, band: d.band, ago: d.ago };
		// The owner restarted it, or the box it gets the network from, which can take some minutes.
		const mine = uptime() - (restarted[b] ?? -240), before = uptime() - (restarted[filter(keys(BOXES), k => BOXES[k].name == box.from)[0]] ?? -240);
		const state = mine < 240 && !(r && r.on < mine) ? 'restarting' : r ? 'ok' : before < 240 ? 'waits' : uptime() - looks_since > 15 ? 'silent' : 'asking';
		push(boxes, {
			...box, id: b, state, second: r?.second, kept: r?.kept, trouble: r?.trouble, did: r?.did, on: r?.on, memory: r?.memory, heat: r?.heat, link: r?.link,
			cable: b == '5' ? +(readfile('/sys/class/net/eth0/speed') ?? 0) : null
		});
	}
	for (let box in boxes)
		box.devices = map([ '5 GHz', '2.4 GHz' ], band => length(filter(values(found), d => d.box == box.name && d.band == band)));
	return { found, boxes };
}

// Changes the Wi-Fi password on all boxes, see rk-password. act: new, only (the new one), again (the old one too), cancel.
const CHANGE = '/tmp/rk-password';
function change() {   // how far it is. No step takes 5 minutes, so then it was cut off
	const c = load(`${CHANGE}.json`), age = time() - (stat(`${CHANGE}.json`)?.mtime ?? 0);
	if (c?.act == 'only' && c.step == 'done' && age < 20)   // give the devices time to come back
		c.step = 'look';
	return c && { ...c, box: BOXES[c.box]?.name, busy: !(c.step in [ 'done', 'stopped' ]) && age < 300, age };
}

// Finds the best 2.4 GHz channels, see rk-channels. act: look, change.
const AIR = '/tmp/rk-channels.json';
function air() {   // looking takes 40 seconds, and each change less than 2 minutes
	const c = load(AIR), age = time() - (stat(AIR)?.mtime ?? 0);
	return c && { ...c, busy: !(c.step in [ 'done', 'stopped' ]) && age < 200, age };
}

// One thing at a time.
function busy() {
	return change()?.busy || air()?.busy;
}

function channels(req) {
	const act = req.args.act, c = air(), away = filter(ask_boxes().boxes, b => b.state in [ 'restarting', 'waits' ])[0];
	if (!(act in [ 'look', 'change' ]) || busy() || (act == 'change' && (c?.step != 'done' || c.age > 3600)))
		return { ok: false };
	if (away)
		return { ok: false, away: away.name };
	writefile(AIR, `${{ ...(act == 'change' ? c : {}), act, step: 'look' }}`);
	uloop.process('/usr/bin/flock', [ '-n', `${CHANGE}.lock`, '/usr/sbin/rk-channels', act, ...ORDER ], {}, () => 0);
	return { ok: true };
}

function password(req) {
	const act = req.args.act, key = req.args.key, now = ask_boxes(), away = filter(now.boxes, b => b.state != 'ok')[0];
	if (!(act in [ 'new', 'only', 'again', 'cancel' ]) || busy())
		return { ok: false };
	if (away)
		return { ok: false, away: away.name };
	if (act == 'new') {
		// The link between the boxes doesn't understand a " with a # after it.
		if (!match(key, /^[!-~][ -~]*[!-~]$/) || index(key, '"') >= 0 || length(key) < 8 || length(key) > 63)
			return { ok: false, bad: true };
		unlink(`${CHANGE}.key`);
		let f = open(`${CHANGE}.key`, 'wx', 0600);
		f.write(`${key}\n`);
		f.close();
	}
	if (act == 'only')   // who is on the Wi-Fi now, to see who doesn't come back
	{
		const guests = map(neighbours(OPEN), d => d.mac);
		writefile(`${CHANGE}.who`, `${filter(allowed(HOUSE), mac => now.found[mac] && !(mac in guests))}`);
	}
	writefile(`${CHANGE}.json`, `${{ act, step: 'ask', box: '5' }}`);
	uloop.process('/usr/sbin/rk-password', [ act, ...ORDER ], {}, () => 0);
	return { ok: true };
}

function restart(req) {
	const b = req.args.box;
	if (!BOXES[b] || busy() || trim(read_from(`HOME=/root timeout 9 ssh -T -i /etc/dropbear/rk_signal root@192.168.3.${b} restart </dev/null 2>/dev/null`)) != 'ok')
		return { ok: false };
	restarted[b] = uptime();
	return { ok: true };
}

// How much internet each device uses. The firewall counts for each address (use.nft). Here it becomes each device: now, and today.
const USE = '/tmp/rk-use.json', USE_KEPT = '/etc/rk-use.json';   // the second one is for after a restart, written every 15 minutes
const OVER = '/tmp/rk-over', BUSY = 100000;   // bytes that a device in use moves in a minute, at least
let use, owners = {}, kept_at = 0, use_timer;

function save(file, data) {   // in one step, so a power cut never leaves half a file
	writefile(`${file}.new`, `${data}`);
	move(`${file}.new`, file);
}

function today(date) {
	return sprintf('%04d-%02d-%02d', date.year, date.mon, date.mday);
}

// Extra time from the owner: until when the hours don't count, and minutes on top of today's limit.
function extras(mac) {
	const f = split(cursor().get('rk', id(mac), 'extra') ?? '', ' ');
	return { until: +f[0] > time() ? +f[0] : 0, minutes: f[1] == today(localtime()) ? +f[2] : 0 };
}

// Seconds left of today's time, or null without a limit.
function left_today(mac) {
	const daily = cursor().get('rk', id(mac), 'daily');
	return daily ? max(0, (+daily + extras(mac).minutes) * 60 - (use?.time?.[mac] ?? 0)) : null;
}

// Tells the service rk-hours whose time is used up.
function check_time() {
	if (!use)
		return;
	let over = '';
	cursor().foreach('rk', 'device', d => {
		const mac = mac_of(d['.name']);
		if (left_today(mac) === 0)
			over += `${mac}\n`;
	});
	if (over == (readfile(OVER) ?? ''))
		return;
	writefile(OVER, over);
	save(USE_KEPT, { day: use.day, today: use.today, time: use.time });
	system('/etc/init.d/rk-hours start >/dev/null 2>&1');
}

// A sleeping phone or TV has a busy minute now and then too. So a busy minute counts only with another one close to it,
// and then the time between them as well, because a video comes in pieces.
function in_use(mac, ms, seconds) {
	const [ before, waiting ] = use.hot[mac] ?? [ 0, 0 ], since = int((ms - before) / 1000), goes_on = before && since < 150;
	if (goes_on)
		use.time[mac] = (use.time[mac] ?? 0) + since + waiting;
	use.hot[mac] = [ ms, goes_on ? 0 : seconds ];
}

// A day for the history: bytes down, bytes up and seconds in use of each device. Those the owner never named or allowed are "others".
const HISTORY = '/etc/rk-history.json';
function whole_day() {
	const uci = cursor();
	let day = {};
	for (let mac, bytes in use.today) {
		const who = uci.get('rk', id(mac)) && !uci.get('rk', id(mac), 'hide') ? mac : 'others', d = (day[who] ??= [ 0, 0, 0 ]);
		d[0] += bytes[0];
		d[1] += bytes[1];
		d[2] += use.time[mac] ?? 0;
	}
	return day;
}

function keep_day() {
	let days = load(HISTORY) ?? {};
	days[use.day] = whole_day();
	const all = sort(keys(days));
	for (let i = 0; i < length(all) - 30; i++)
		delete days[all[i]];
	save(HISTORY, days);
}

// Easy names for the home devices, from the names on the page: Proxmox is proxmox.lan. The page itself is rk.lan.
const EASY = '/etc/rk-names', EASY_NOW = '/tmp/hosts/rk-names';   // the name server reads the second one, the first is for after a restart
let easy = {};   // the address and the name of each device
function easy_names() {
	const uci = cursor(), yes = allowed(HOUSE), lease = leases(HOUSE);
	let at = {}, taken = { rk: true, 'rk-router': true, localhost: true, wpad: true }, text = '192.168.3.210 rk\n';
	for (let l in split(readfile(EASY) ?? '', '\n')) {
		const f = match(l, /^([0-9.]+) [^ ]+ # ([0-9a-f:]{17})$/);
		if (f)
			at[f[2]] = [ f[1] ];
	}
	let seen = {};
	for (let l in split(readfile('/proc/net/arp') ?? '', '\n')) {
		const f = match(l, /^(192\.168\.3\.[0-9]+) +0x1 +0x[26] +([0-9a-f:]{17}) .* br-lan$/);
		if (f && !(f[1] in [ '192.168.3.1', '192.168.3.6' ]))   // these two move between the laptop and the Archer
			push(seen[f[2]] ??= [], f[1]);
	}
	easy = {};
	uci.foreach('rk', 'device', d => {
		const mac = mac_of(d['.name']), before = at[mac]?.[0], ip = lease[mac]?.ip ?? (seen[mac] && !(before in seen[mac]) ? seen[mac][0] : before);
		const base = trim(substr(replace(lc(d.title ?? d.name ?? ''), /[^a-z0-9]+/g, '-'), 0, 40), '-');
		if (!ip || base == '' || !(mac in yes || d.hide))
			return;
		let name = base;
		for (let i = 2; taken[name]; i++)
			name = `${base}-${i}`;
		taken[name] = true;
		easy[mac] = { ip, name: `${name}.lan` };
		text += `${ip} ${name} # ${mac}\n`;
	});
	if (text == readfile(EASY_NOW))
		return;
	if (text != readfile(EASY)) {
		writefile(`${EASY}.new`, text);
		move(`${EASY}.new`, EASY);
	}
	writefile('/tmp/rk-names.new', text);
	chmod('/tmp/rk-names.new', 0644);   // the name server is not root
	move('/tmp/rk-names.new', EASY_NOW);   // it notices that by itself. A signal to "dnsmasq" would also hit its start script, and the guests get no addresses then
}

function count_use() {
	const now = clock(true), ms = now[0] * 1000 + int(now[1] / 1000000), day = today(localtime());
	use ??= { day: null, today: {}, time: {}, hot: {}, part: {}, from: 0, ...(load(USE) ?? { ...(load(USE_KEPT) ?? {}), at: 0, last: {}, now: {} }) };
	if (ms - use.at < 2000 && ms >= use.at)   // two open pages
		return use;
	if (use.day != day) {
		if (use.day && length(use.today))
			keep_day();
		use.day = day;
		use.today = {};
		use.time = {};
		use.hot = {};
		kept_at = -900;   // so a power cut now does not bring the old day back
	}
	const text = read_from('nft -j list table inet rk_use 2>/tmp/rk-use.err');
	let table = null;
	try { table = json(text).nftables; } catch (e) {}
	if (!table) {   // after a restart of the laptop. The counters go on when they are still there, so use.last stays too
		system(`logger -t rk-use 'loading the counter, because: ${replace(substr(`${length(text)} letters, ${readfile('/tmp/rk-use.err')}`, 0, 160), /[^A-Za-z0-9 :.,_-]/g, ' ')}'`);
		use.from ||= ms;   // the first minute counts too
		system('nft -f /usr/share/rk/use.nft 2>/dev/null');
		check_time();   // after a restart of the laptop
		return use;
	}
	for (let l in split(readfile('/proc/net/arp') ?? '', '\n')) {
		const f = match(l, /^([0-9.]+) +0x1 +0x[26] +([0-9a-f:]{17}) /);
		if (f)
			owners[f[1]] = f[2];
	}
	const factor = 8000.0 / max(ms - use.at, 1);
	use.now = {};
	for (let part in table) {
		const way = part.set?.name == 'up' ? 1 : 0;
		for (let e in part.set?.elem ?? []) {
			const ip = e.elem.val, mac = owners[ip], bytes = e.elem.counter.bytes;
			if (!mac)   // its bytes wait until the device is known
				continue;
			use.last[ip] ??= [ 0, 0 ];
			const more = bytes >= use.last[ip][way] ? bytes - use.last[ip][way] : bytes;
			use.last[ip][way] = bytes;
			if (!more)
				continue;
			use.today[mac] ??= [ 0, 0 ];
			use.today[mac][way] += more;
			use.part[mac] = (use.part[mac] ?? 0) + more;
			use.now[mac] ??= [ 0, 0 ];
			use.now[mac][way] += use.at ? int(more * factor) : 0;
		}
	}
	use.at = ms;
	const seconds = min(int((ms - use.from) / 1000), 120);
	if (seconds > 58 || seconds < 0) {
		if (use.from)
			for (let mac, bytes in use.part)
				if (bytes >= BUSY * seconds / 60)
					in_use(mac, ms, seconds);
		use.from = ms;
		use.part = {};
		check_time();
	}
	save(USE, use);
	if (uptime() - kept_at > 900) {
		kept_at = uptime();
		save(USE_KEPT, { day: use.day, today: use.today, time: use.time });
	}
	return use;
}
function inside(hours, time) {
	const from = substr(hours, 0, 5), to = substr(hours, 6);
	return from < to ? time >= from && time < to : time >= from || time < to;
}

// Hours without internet, like 14:00-16:00 22:00-06:00: false when it is open now, or the time when it opens, or true when it never does.
function closed(off) {
	if (!off)
		return false;
	const t = localtime(), now = sprintf('%02d:%02d', t.hour, t.min), all = split(off, ' ');
	let end = now;
	for (let i in all)   // some may go on where others end
		for (let h in all)
			if (inside(h, end))
				end = substr(h, 6);
	return length(filter(all, h => inside(h, end))) ? true : end == now ? false : end;
}

function board(n, signals, used) {
	const uci = cursor(), house = n == HOUSE, wifi = n == TEST ? own_wifi(n) : null;
	// at home: while the laptop is the main router
	const on = n == TEST ? !!wifi : index(read_from(`ip -4 addr show dev ${n.dev}`), `inet ${n.ip}1/`) >= 0;
	const everyone = uci.get('rk', 'gate', 'paused') == '1';
	const known = leases(n), left = guests(n), yes = [ ...allowed(n), ...keys(left) ], off = guests(KICK), stop = blocked(n);
	let list = { waiting: [], in: [], kicked: [], blocked: [], out: [] }, seen = {};

	function add(mac, state, more) {
		if (seen[mac] || (house && uci.get('rk', id(mac), 'hide')))
			return;
		seen[mac] = true;
		const ip = known[mac]?.ip ?? more?.ip, hours = uci.get('rk', id(mac), 'off'), extra = extras(mac), keep = uci.get('rk', id(mac), 'keep') == '1';
		push(list[state], {
			mac, state, allowed: mac in yes, left: left[mac], kick: off[mac], heard: signals[mac], used: { now: used.now[mac], today: used.today[mac] },
			limits: uci.get('rk', id(mac), 'limit') ?? [], sites: uci.get('rk', id(mac), 'site') ?? [], ...(more ?? {}), ip,
			line: uci.get('rk', id(mac), 'line'), off: hours, closed: !extra.until && closed(hours), daily: +uci.get('rk', id(mac), 'daily') || 0, rest: left_today(mac), extra,
			until: +uci.get('rk', id(mac), 'until') || 0, address: easy[mac]?.ip == ip ? easy[mac]?.name : null,
			keep, paused: uci.get('rk', id(mac), 'paused') == '1' ? 'device' : everyone && !keep ? 'house' : null,
			name: uci.get('rk', id(mac), 'title') ?? (house ? uci.get('rk', id(mac), 'name') : null) ?? known[mac]?.name ?? uci.get('rk', id(mac), 'name') ?? (house && state != 'out' ? ask_name(mac, ip) : null)
		});
	}

	for (let d in !on ? [] : wifi ? stations(wifi) : neighbours(n))
		add(d.mac, off[d.mac] ? 'kicked' : d.mac in yes ? 'in' : d.mac in stop ? 'blocked' : 'waiting', d);
	for (let mac in stop)
		add(mac, 'blocked');
	for (let mac in keys(off))
		if (known[mac] || mac in yes)
			add(mac, 'kicked');
	for (let mac in n == TEST ? [ ...keys(known), ...yes ] : yes)   // passers-by on the other networks are not kept
		add(mac, 'out');

	return {
		wifi: house ? uci.get('rk', 'gate', 'wifi') : uci.get('wireless', n.id, 'ssid'), net: n.net, on,
		devices: [ ...list.waiting, ...sort(list.in, (a, b) => wifi ? a.seconds - b.seconds : (a.name ?? '~') < (b.name ?? '~') ? -1 : 1), ...list.kicked, ...list.blocked, ...list.out ]
	};
}

// The internet line in use, and how both are. rk-lines checks them all the time, also the one that is not in use.
function line() {
	const here = read_from('ip -4 addr show dev br-lan');
	let best;
	for (let l in split(read_from('ip -4 route show default'), '\n')) {
		const f = match(l, / dev ([^ ]+) .*metric ([0-9]+)/);
		if (f && LINES[f[1]] && (!best || +f[2] < best.metric))
			best = { dev: f[1], metric: +f[2] };
	}
	const both = map(keys(LINES), dev => {
		const file = `/tmp/rk-lines/${dev}`, f = time() - (stat(file)?.mtime ?? 0) < 30 ? split(trim(readfile(file) ?? ''), ' ') : [];
		return { name: LINES[dev], used: dev == best?.dev, ms: +f[0] || null, since: +f[1] || 0, last: +f[2] || 0, long: +f[3] || 0, watched: +f[4] || 0 };
	});
	return { main: index(here, 'inet 192.168.3.1/') >= 0, works: index(here, 'inet 192.168.3.6/') >= 0, name: LINES[best?.dev], both };
}

// The last 30 days: how much each device used, and when each line was down, [ since, seconds ].
function history() {
	const used = count_use(), uci = cursor(), known = { ...leases(HOUSE), ...leases(OPEN) }, days = { ...(load(HISTORY) ?? {}), [used.day ?? today(localtime())]: whole_day() };
	let names = {}, lines = {};
	for (let day, all in days)
		for (let mac in keys(all))
			names[mac] ??= mac == 'others' ? 'Guests and others' : uci.get('rk', id(mac), 'title') ?? uci.get('rk', id(mac), 'name') ?? known[mac]?.name ?? mac;
	for (let dev, name in LINES)
		lines[name] = map(filter(split(readfile(`/etc/rk-lines/${dev}.log`) ?? '', '\n'), l => l != ''), l => map(split(l, ' '), n => +n));
	return { today: today(localtime()), days, names, lines };
}

// Measures the traffic of both lines every second and remembers the last minute: [milliseconds, bits per second down, up].
let speeds = [], before, meter;
function measure() {
	const now = clock(true);
	let sum = [ now[0] * 1000 + int(now[1] / 1000000), 0, 0 ];
	for (let dev in keys(LINES)) {
		sum[1] += +(readfile(`/sys/class/net/${dev}/statistics/rx_bytes`) ?? 0);
		sum[2] += +(readfile(`/sys/class/net/${dev}/statistics/tx_bytes`) ?? 0);
	}
	if (before && sum[0] > before[0] && sum[1] >= before[1] && sum[2] >= before[2]) {
		const factor = 8000.0 / (sum[0] - before[0]);
		push(speeds, [ sum[0], int((sum[1] - before[1]) * factor), int((sum[2] - before[2]) * factor) ]);
		if (length(speeds) > 62)
			shift(speeds);
	}
	before = sum;
}
meter = uloop.timer(1000, () => {
	meter.set(1000);
	try { measure(); } catch (e) {}   // an error in a timer would end rpcd
});

// Who was on the Wi-Fi when the old password was turned off, and has not been back since.
function missing(c, found) {
	const who = load(`${CHANGE}.who`) ?? [], still = filter(who, mac => !found[mac]);
	if (c?.act != 'only' || c.busy)
		return [];
	if (length(still) < length(who))
		writefile(`${CHANGE}.who`, `${still}`);
	return still;
}

function devices() {
	const page = stat('/www/rk/index.html');
	const answer = ask_boxes(), c = change();
	let used = { now: {}, today: {} };
	try { used = count_use(); } catch (e) {}
	may_ask = true;
	return {
		page: `${page?.mtime}-${page?.size}`,   // an open page reloads itself when this changes
		line: line(),
		paused: cursor().get('rk', 'gate', 'paused') == '1',
		boxes: answer.boxes,
		password: { ...(c ?? {}), missing: missing(c, answer.found) },
		air: air() ?? {},
		boards: map(nets(), n => board(n, answer.found, used))
	};
}

// Visitors who stay for a day or a week are on the list of allowed devices, so the Archer lets them in too. This is when it ends.
function set_visit(mac, until) {
	const uci = cursor();
	if (until)
		uci.set('rk', id(mac), 'until', `${until}`);
	else
		uci.delete('rk', id(mac), 'until');
	uci.commit('rk');
}

function net(req) {
	return filter([ HOUSE, OPEN ], n => n.net == req.args.net)[0] ?? TEST;
}

// For good, so not on the network without a password.
function allow(req, until) {
	const mac = valid(req.args.mac), n = net(req), yes = allowed(n);
	if (!mac || n.open || mac in blocked(n))
		return { ok: false };

	if (!(mac in yes)) {
		const name = leases(n)[mac]?.name ?? names[mac]?.name;
		save_allowed(n, [ ...yes, mac ]);
		save_name(mac, name);
	}
	set_visit(mac, until);
	save_guest(n, mac, 0);
	return { ok: mac in allowed(n) && live_allow(n, true, mac) };
}

// Internet for 30 minutes or an hour, and on the home Wi-Fi also for a day or a week. After that the device is waiting again.
// A guest who still has time gets it on top.
function guest(req) {
	const mac = valid(req.args.mac), n = net(req), minutes = req.args.minutes;
	if (minutes in [ 1440, 10080 ] && n == HOUSE && !(mac in allowed(n)))
		return allow(req, time() + minutes * 60);
	const seconds = minutes * 60 + (guests(n)[mac] ?? 0);
	if (!mac || !(minutes in [ 30, 60 ]) || mac in blocked(n) || mac in allowed(n) || !live_allow(n, true, mac, seconds))
		return { ok: false };

	save_guest(n, mac, seconds);
	return { ok: !!guests(n)[mac] };
}

// No internet until the owner turns it on again, for a device or for the whole house. The service rk-hours does the work.
function set_pause(section, on) {
	const uci = cursor();
	if (on)
		uci.set('rk', section, 'paused', '1');
	else
		uci.delete('rk', section, 'paused');
	uci.commit('rk');
	return system('/etc/init.d/rk-hours start >/dev/null 2>&1') == 0;
}

// Takes the approval back. The device has to ask again next time.
function end(n, mac) {
	const yes = allowed(n);
	if (cursor().get('rk', id(mac), 'paused'))
		set_pause(id(mac), false);
	set_visit(mac);
	if (mac in yes) {
		save_allowed(n, filter(yes, m => m != mac));
		drop_name(mac);
	}
	save_guest(n, mac, 0);
	return live_allow(n, false, mac) && !(mac in allowed(n));
}

function end_visits() {
	let over = [];
	cursor().foreach('rk', 'device', d => { if (d.until && +d.until <= time()) push(over, mac_of(d['.name'])); });
	for (let mac in over)
		end(HOUSE, mac);
}

function forget(req) {
	const mac = valid(req.args.mac);
	return { ok: !!mac && end(net(req), mac) };
}

// No internet for 5 minutes. The device stays on the Wi-Fi, and the firewall ends the kick by itself.
function kick(req) {
	const mac = valid(req.args.mac);
	if (!mac || !live_allow(KICK, true, mac, KICK_SECONDS))
		return { ok: false };

	save_guest(KICK, mac, KICK_SECONDS);
	return { ok: !!guests(KICK)[mac] };
}

function end_kick(mac) {
	save_guest(KICK, mac, 0);
	return live_allow(KICK, false, mac);
}

function pause(req) {
	const mac = valid(req.args.mac), on = !!req.args.on;
	if (req.args.house)
		return { ok: set_pause('gate', on) };
	if (!mac)
		return { ok: false };

	const ok = end_kick(mac);   // the longer one counts
	if (on)
		save_name(mac);
	const done = set_pause(id(mac), on);
	drop_name(mac);
	return { ok: ok && done };
}

function block(req) {
	const mac = valid(req.args.mac), n = net(req);
	if (!mac)
		return { ok: false };

	const name = leases(n)[mac]?.name ?? cursor().get('rk', id(mac), 'name') ?? names[mac]?.name;
	let ok = end_kick(mac);
	ok = end(n, mac) && ok;   // a blocked device is no longer allowed
	if (n.mark) {
		save_name(mac, name, n.mark);
		return { ok: ok && mac in blocked(n) };
	}
	if (!(mac in blocked(n))) {
		save_blocked([ ...blocked(n), mac ]);
		save_name(mac, name);
	}
	const wifi = own_wifi(n);
	return { ok: ok && mac in blocked(n) && (!wifi || live_block(wifi, 'ADD_MAC', mac)) };
}

function let_in(req) {
	const mac = valid(req.args.mac), n = net(req), stop = blocked(n);
	if (!mac)
		return { ok: false };

	let ok = end_kick(mac);
	if (mac in stop && !n.mark) {
		const wifi = own_wifi(n);
		save_blocked(filter(stop, m => m != mac));
		ok = (!wifi || live_block(wifi, 'DEL_MAC', mac)) && ok;
	}
	if (mac in stop)
		drop_name(mac, n.mark);
	return { ok: ok && !(mac in blocked(n)) };
}

// The owner's own name for a device, on every network. Empty: back to the name the device gives itself.
function rename(req) {
	const mac = valid(req.args.mac), title = trim(req.args.name ?? '');
	if (!mac || length(title) > 120 || match(title, /[[:cntrl:]]/))
		return { ok: false };
	const uci = cursor();
	if (title) {
		uci.set('rk', id(mac), 'device');
		uci.set('rk', id(mac), 'title', title);
	} else {
		uci.delete('rk', id(mac), 'title');
	}
	uci.commit('rk');
	drop_name(mac);
	easy_names();
	return { ok: (cursor().get('rk', id(mac), 'title') ?? '') == title };
}

// Ends every open connection of a device, also the quiet ones. rk-limits refuses to let them go on.
function end_connections(mac) {
	for (let l in split(readfile('/proc/net/arp') ?? '', '\n')) {
		const f = match(l, /^([0-9.]+) +0x1 +0x[0-9a-f]+ +([0-9a-f:]{17}) /);
		if (f?.[2] == mac)
			writefile('/proc/net/nf_conntrack', `${f[1]}\n`);
	}
}
let later = {};

// Parental control: what a device may not open, on any network. The service rk-limits does the work.
const LIMITS = [ 'adult', 'youtube', 'games' ];
function limit(req) {
	const mac = valid(req.args.mac), limits = filter(LIMITS, l => req.args[l]);
	let sites = [];
	for (let word in split(req.args.sites ?? '', /[ ,;\r\n\t]+/)) {
		if (word == '')
			continue;
		let site = lc(word);
		for (let extra in [ /^[a-z]+:\/\//, /[\/?#:].*$/, /^\*\./, /^www\./ ])   // an address copied from the browser is fine too
			site = replace(site, extra, '');
		if (length(site) > 200 || !match(site, /^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]$/))
			return { ok: false, bad: substr(word, 0, 60) };
		if (!(site in sites))
			push(sites, site);
	}
	if (!mac || length(sites) > 200)
		return { ok: false };

	const uci = cursor(), any = length(limits) + length(sites) > 0;
	if (any)
		uci.set('rk', id(mac), 'device');
	for (let name, value in { limit: limits, site: sites })
		if (length(value))
			uci.set('rk', id(mac), name, value);
		else
			uci.delete('rk', id(mac), name);
	uci.commit('rk');
	drop_name(mac);
	system('/etc/init.d/rk-limits reload >/dev/null 2>&1');
	end_connections(mac);
	later[mac]?.cancel();   // once more when the device has forgotten the old addresses, after 60 seconds (max_ttl in /etc/config/dhcp)
	later[mac] = uloop.timer(70000, () => { try { end_connections(mac); } catch (e) {} });
	return { ok: (index(read_from('nft list map inet rk_limits servers 2>/dev/null'), mac) >= 0) == any };
}

// When a device has no internet, on any network. The service rk-hours does the work.
//   off     no internet at these hours, every day, like 14:00-16:00 22:00-06:00, or empty
//   daily   minutes of internet for each day, or 0 without a limit
//   keep    stays on when the owner pauses the whole house
function hours(req) {
	const mac = valid(req.args.mac), off = req.args.off ?? '', all = off == '' ? [] : split(off, ' '), daily = req.args.daily ?? 0, uci = cursor();
	if (!mac || length(all) > 8 || length(filter(all, h => !match(h, /^([01][0-9]|2[0-3]):[0-5][0-9]-([01][0-9]|2[0-3]):[0-5][0-9]$/) || substr(h, 0, 5) == substr(h, 6))) || daily < 0 || daily > 1440)
		return { ok: false };

	uci.set('rk', id(mac), 'device');
	for (let name, value in { off, daily: daily || '', keep: req.args.keep ? 1 : '', ...(off == '' && !daily ? { extra: '' } : {}) })
		if (value != '')
			uci.set('rk', id(mac), name, `${value}`);
		else
			uci.delete('rk', id(mac), name);
	uci.commit('rk');
	drop_name(mac);
	check_time();
	return { ok: system('/etc/init.d/rk-hours start >/dev/null 2>&1') == 0 && (cursor().get('rk', id(mac), 'off') ?? '') == off };
}

// Which internet line a device uses first. The other one is its backup. The service rk-lines does the work.
function way(req) {
	const mac = valid(req.args.mac), uci = cursor();
	if (!mac)
		return { ok: false };

	if (req.args.act) {
		uci.set('rk', id(mac), 'device');
		uci.set('rk', id(mac), 'line', 'ACT');
	} else {
		uci.delete('rk', id(mac), 'line');
	}
	uci.commit('rk');
	drop_name(mac);
	const ok = system('/etc/init.d/rk-lines choose >/dev/null 2>&1') == 0;
	end_connections(mac);
	return { ok };
}

// The time when the hours stop a device next, looking from a certain time.
function next_stop(off, from) {
	const t = localtime(from), now = t.hour * 60 + t.min;
	let wait = 1440;
	for (let h in split(off, ' ')) {
		if (inside(h, sprintf('%02d:%02d', t.hour, t.min)))
			return from;
		wait = min(wait, (+substr(h, 0, 2) * 60 + +substr(h, 3, 2) - now + 1440) % 1440);
	}
	return from - t.sec + wait * 60;
}

// Half an hour more than the device had, only today. Without minutes: takes the extra time back.
function extra(req) {
	const mac = valid(req.args.mac), minutes = req.args.minutes, uci = cursor(), off = uci.get('rk', id(mac ?? ''), 'off'), left = mac ? left_today(mac) : null, never = 1 << 40;
	if (!mac || !(minutes in [ 0, 30 ]) || (!off && left === null))
		return { ok: false };

	let had = extras(mac);
	const hours_end = off ? next_stop(off, max(time(), had.until)) : never, day_end = left === null ? never : time() + left;
	const until = min(hours_end, day_end) + minutes * 60;
	const over = left === 0 ? (use?.time?.[mac] ?? 0) - (+uci.get('rk', id(mac), 'daily') + had.minutes) * 60 : 0;   // a limit can be set after more than that was used
	if (!minutes)
		uci.delete('rk', id(mac), 'extra');
	else {
		if (hours_end < until)
			had.until = until;
		if (day_end < until)
			had.minutes += int((until - day_end + over + 59) / 60);
		uci.set('rk', id(mac), 'extra', `${had.until} ${today(localtime())} ${had.minutes}`);
	}
	uci.commit('rk');
	check_time();
	return { ok: system('/etc/init.d/rk-hours start >/dev/null 2>&1') == 0 };
}

use_timer = uloop.timer(1000, () => {
	use_timer.set(60000);
	for (let work in [ count_use, end_visits, easy_names ])
		try { work(); } catch (e) {}
});

const device = { mac: '00:00:00:00:00:00', net: 'test' };

return {
	rk: {
		devices: { call: devices },
		speed: { call: () => ({ speeds }) },
		history: { call: history },
		allow: { args: device, call: req => allow(req) },
		guest: { args: { ...device, minutes: 60 }, call: guest },
		forget: { args: device, call: forget },
		kick: { args: device, call: kick },
		block: { args: device, call: block },
		let_in: { args: device, call: let_in },
		rename: { args: { mac: device.mac, name: '' }, call: rename },
		limit: { args: { mac: device.mac, adult: false, youtube: false, games: false, sites: '' }, call: limit },
		hours: { args: { mac: device.mac, off: '', daily: 0, keep: false }, call: hours },
		extra: { args: { mac: device.mac, minutes: 30 }, call: extra },
		way: { args: { mac: device.mac, act: false }, call: way },
		pause: { args: { mac: device.mac, on: true, house: false }, call: pause },
		password: { args: { act: '', key: '' }, call: password },
		restart: { args: { box: '' }, call: restart },
		channels: { args: { act: '' }, call: channels }
	}
};
