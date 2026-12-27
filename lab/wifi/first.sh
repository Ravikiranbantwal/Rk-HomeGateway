boxes
wait_ping 192.168.3.5 60; wait_ping 192.168.3.2 60; wait_ping 192.168.3.4 60
at archer 'ps w | grep -E "netifd|wpad|hostapd|dropbear" | grep -v grep | cut -c1-110; ip -br link; iw dev | grep -E "Interface|type|ssid|channel"; logread | grep -iE "wifi|hostapd|netifd" | tail -12 | cut -c1-160'
at ext 'iw dev | grep -E "Interface|type|ssid"; logread | tail -8 | cut -c1-160'
