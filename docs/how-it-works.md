# How it works

## A phone joins

1. The phone connects to one of the three Wi-Fi boxes with the Wi-Fi password.
2. It asks for an address (DHCP). The main router answers with three things: an address like `192.168.3.120`, the way out (gateway `192.168.3.1`) and the name server (DNS, also `192.168.3.1`).
3. The phone wants to open a website. The firewall looks for the phone's MAC address in the list of allowed devices.
4. It is not in the list, so its traffic is refused. The page shows the phone under "Waiting for you".
5. The owner taps Allow. The MAC address goes into the list, and the internet works at once.

The rule is one line in [`cut.nft`](../files/usr/share/rk/cut.nft). It stands before the rule that lets open connections continue, so a video also stops when a device is blocked.

## The laptop goes off

Every device uses `192.168.3.1` as its way out. This address can move between the laptop and the old router ([`rk-gate`](../files/usr/sbin/rk-gate)):

- While its internet works, the laptop also answers on a second address, "ready" (`192.168.3.6`).
- The old router asks "ready" every 2 seconds. After 3 times without an answer it takes `192.168.3.1` and starts to give out addresses.
- It then tells all devices that `192.168.3.1` is now here. Phones and PCs keep their address and notice only a short break.
- When the laptop is back and its internet is good, the old router gives the address back.

Both have the same list of allowed devices. The laptop sends every change over SSH, with a key that can do only this one thing.

## One internet line stops

[`wan-failover`](../files/usr/sbin/wan-failover) asks two well-known servers through the first line every 5 seconds. After 3 times without any answer, the second line becomes the way out. The first line has to answer 6 times in a row before it is used again, so the house doesn't jump back and forth.

## Guests stay apart

Guest-WiFi has no password, so it must not touch the home network. Its traffic travels in its own lane (VLAN) from each box to the laptop. Only the laptop has an address there. Its firewall refuses everything from guests to home addresses, and each guest gets at most 10 Mbps. Each box has a different lane, so guests on different boxes can't see each other.

## A change goes wrong

A mistake on a router can cut off the person who has to repair it. So [the installer](../home-install/signal-install.sh) first saves the old files and starts a clock. If nobody says "keep" within 10 minutes, it puts everything back by itself.

New versions first run in the [lab](../lab/lab.py): both routers in emulators, with pretend internet lines and phones. It pulls cables, cuts the power and stops programs, and then looks whether the house still has internet.

# Three faults that were hard to find

## Easy names didn't open on my PC

The laptop gives devices easy names like `home-server.lan`. The laptop knew them, but on my PC they didn't open.

**Cause:** the old router still offered itself as a second name server, over IPv6. The PC asked that one, and it doesn't know the names. It also doesn't know the limits, so a blocked site could have opened that way.

**Fix:** switch off the IPv6 offers of the old router (`ra` and `dhcpv6`). The lesson: a device may ask every name server that anybody in the network offers, not only the right one.

## A channel was 0% and 100% busy at the same time

"Check channels" measured one channel several times on the same box and got 0%, 100% and 40%.

**Cause:** Wi-Fi cards count the busy time in two ways. One kind adds up for ever, the other kind starts again with each scan. The code expected only the first kind. The emulated cards in the lab are all of the first kind, so the tests had passed.

**Fix:** [`rk-box`](../files/usr/sbin/rk-box) now notices which kind it has. The lab now has both kinds, and a card that refuses a scan.

## Phones on the last box had Wi-Fi, but no internet

The Jio box is linked to the Extender by Wi-Fi. The link was strong, but nothing came back to the phones behind it.

**Cause:** a normal Wi-Fi frame has three addresses. To carry the traffic of other devices, a link between boxes needs four (WDS). The chip of the Extender converts these frames itself, so the Wi-Fi program never notices that such a link is needed, and the answers are lost.

**Fix:** a small service makes the four-address link itself and moves the Jio box onto it, also after a restart: [`jio-wds.sh`](../setup/jio-wds.sh).
