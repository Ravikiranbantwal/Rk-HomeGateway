# Rk-HomeGateway

My home router, made from an old laptop. It decides who gets internet at home, for how long, and what is blocked. Everything is controlled from one web page. On the page and in the code it is called RK-Router.

It has run my house since December 2026: two internet lines, three Wi-Fi boxes, one laptop that starts from a USB stick.

![The page on a PC](docs/page.png)

*All devices in the pictures are invented.*

## Try the page in one minute

No router is needed, only Python 3.8 or newer. The demo shows the real page with an invented house.

```
python demo/demo.py
```

Open http://127.0.0.1:8080 and log in with any password. All buttons work.

## What it does

- **Nobody gets internet without my yes.** A new device waits on the page until I tap Allow, Block, or a visit of an hour, a day or a week.
- **Guest Wi-Fi in the whole house** without a password. Guests get 30 minutes or an hour, and 30 minutes more with one tap. Each guest gets 10 Mbps and can't reach anything at home.
- **Limits for each device:** internet time for each day, hours without internet, Pause, and blocking of adult sites, YouTube, games or any website.
- **Two internet lines.** When one stops, the other takes over after about 25 seconds.
- **A backup router.** When the laptop is off, the old router takes over by itself after about 10 seconds, with the same list of allowed devices.
- **The whole Wi-Fi on one page:** signal, router and band of each device, health of each box, speed of the last minute, use of the last 30 days.
- **Care for the Wi-Fi boxes:** change the Wi-Fi password on all boxes in two steps, find a better channel, restart a box. Each box also checks itself every 5 minutes.

<p>
  <img src="docs/phone.png" alt="The page on a phone" width="270">
  <img src="docs/limits.png" alt="Name and limits of a device" width="270">
</p>

## The network

![Two internet lines, the laptop as main router, and three Wi-Fi boxes](docs/network.svg)

The Archer is a TP-Link Archer C5 v4. The Extender and the Jio box came from internet providers and run my own builds of OpenWrt. Those builds are not in this repository.

[How it works](docs/how-it-works.md) explains the main parts, and three faults that were hard to find.

## How it is made

| Part | Made with |
|---|---|
| System | [OpenWrt](https://openwrt.org), a Linux for routers |
| Page | One HTML file, plain JavaScript, no libraries: [`index.html`](files/www/rk/index.html) |
| Behind the page | ucode, the script language of OpenWrt: [`rk.uc`](files/usr/share/rpcd/ucode/rk.uc) |
| Services | Small shell scripts: [`files/usr/sbin`](files/usr/sbin) |
| Rules | nftables firewall and dnsmasq |
| Tests | Python, with emulated routers and emulated Wi-Fi: [`lab`](lab) |

| Folder | What is in it |
|---|---|
| `files` | Everything that is added to OpenWrt, in the place where it goes |
| `setup` | Settings for the main router, the backup router and the guest Wi-Fi |
| `home-install` | Installers. They put everything back after 10 minutes, unless I say that it works |
| `lab` | A pretend house: both routers, two internet lines and some phones, all in emulators |
| `demo` | The page with an invented house |
| `build.sh` | Builds the system for the USB stick from the OpenWrt source |

**AI help:** I built this together with Claude, an AI assistant. I decided what it should do and how it should behave, set up the hardware, tried the features at home and reported what was wrong. Claude wrote most of the code.

## What to know before using it

- **It is made for my house.** The addresses, the names of the boxes and of the internet lines are in the code. For another house they must be changed. The page and `rk.uc` are the best parts to start from.
- **The lab doesn't run from this repository alone.** It starts from saved settings of my real routers, and those are private.
- **The Wi-Fi card files** of the laptop (firmware for the QCA6174) are not included.
- **Devices are known by their MAC address.** Somebody with enough knowledge can copy one. This keeps a house in order, but it is not strong security.
- **Limits can't stop everything.** They work with names of websites and close the usual ways around that, but a new VPN app can still get through.

## Licence

[MIT No Attribution (MIT-0)](LICENSE). Use it, change it, share it or sell it. You don't have to ask me or name me. There is no guarantee: if something breaks, it is your own risk.

This is for the files in this repository. OpenWrt and the other programs it works with have their own licences.
