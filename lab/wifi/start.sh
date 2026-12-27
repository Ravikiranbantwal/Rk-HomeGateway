# Only the start: does the Jio box join the Extender, and if not, why
boxes; wait_ping 192.168.3.2 30; if wait_ping 192.168.3.4 14; then echo "good start"; return; fi; echo "STUCK START"
at jio 'ls /var/run/wpa_supplicant /var/run/hostapd; ps w | grep -E "wpad|supplicant|hostapd" | grep -v grep | cut -c1-120; iw dev | grep -E "Interface|type|chan|ssid"; for i in 1 2; do iw dev phy5-sta0 scan 2>&1 | grep -E "SSID|fail|busy" | head -5; done; cat /var/run/wpa_supplicant-phy5-sta0.conf | grep -v psk; ubus -v list wpa_supplicant | cut -c1-200; ubus call network.wireless status | grep -E "up\"|pending|retry|code"; logread | grep -E "supplicant|phy5|radio1" | cut -c12-150 | tail -30; ubus call network.interface.lan status | grep -A6 l3; brctl show br-lan'
wait_ping 192.168.3.4 20
