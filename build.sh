# Builds RK-Router for the Lenovo Z51-70 from official OpenWrt source. Run only when no other build is running.
set -e
export PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
S=$(cd "$(dirname "$0")" && pwd)
cd "${OPENWRT:-/home/build/openwrt}"   # the OpenWrt source
rm -rf files; cp -r $S/files files
chmod -R u=rwX,go=rX files; chmod 755 files/etc/uci-defaults/99-rk-router files/usr/bin/rk
./scripts/feeds install luci htop nano-full pciutils usbutils lm-sensors > /tmp/rk-feeds.log 2>&1
cat > .config <<C
CONFIG_TARGET_x86=y
CONFIG_TARGET_x86_64=y
CONFIG_TARGET_x86_64_DEVICE_generic=y
CONFIG_TARGET_ROOTFS_SQUASHFS=y
# CONFIG_TARGET_ROOTFS_EXT4FS is not set
CONFIG_TARGET_ROOTFS_PARTSIZE=1024
CONFIG_VERSION_DIST="RK-Router"
CONFIG_IMAGEOPT=y
CONFIG_VERSIONOPT=y
CONFIG_PACKAGE_luci=y
CONFIG_PACKAGE_intel-microcode=y
CONFIG_PACKAGE_r8169-firmware=y
CONFIG_PACKAGE_r8152-firmware=y
CONFIG_PACKAGE_kmod-usb-net-rtl8152=y
CONFIG_PACKAGE_kmod-usb-net-asix-ax88179=y
CONFIG_PACKAGE_kmod-usb-net-cdc-ncm=y
CONFIG_PACKAGE_kmod-iwlwifi=y
CONFIG_PACKAGE_iwlwifi-firmware-iwl3160=y
CONFIG_PACKAGE_kmod-rtl8821ae=y
CONFIG_PACKAGE_kmod-ath10k=y
CONFIG_PACKAGE_ath10k-firmware-qca9377=y
CONFIG_PACKAGE_ath10k-firmware-qca6174=y
CONFIG_PACKAGE_wpad-basic-mbedtls=y
CONFIG_PACKAGE_iw=y
CONFIG_PACKAGE_hostapd-utils=y
CONFIG_PACKAGE_pciutils=y
CONFIG_PACKAGE_usbutils=y
CONFIG_PACKAGE_ethtool=y
CONFIG_PACKAGE_htop=y
CONFIG_PACKAGE_nano-full=y
CONFIG_PACKAGE_kmod-hwmon-coretemp=y
C
cp .config /tmp/rk-wanted
make defconfig > /tmp/rk-defconfig.log 2>&1
grep -E '^CONFIG' /tmp/rk-wanted | while read -r l; do grep -qxF -- "$l" .config || echo "NOT TAKEN: $l"; done
[ "$1" = check ] && exit 0
T=$(date +%s); set +e
make -j6 download > /tmp/rk-download.log 2>&1
nice make -j6 > /tmp/rk-build.log 2>&1; R=$?
if [ $R != 0 ]; then echo "parallel build stopped, retrying one part at a time"; grep 'failed to build' /tmp/rk-build.log | tail -3; nice make -j1 V=s > /tmp/rk-build1.log 2>&1; R=$?; fi
echo "build exit $R after $(( $(date +%s)-T ))s"; ls -l bin/targets/x86/64 | awk '{print $5,$9}'
exit $R
