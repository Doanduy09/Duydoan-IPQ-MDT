#!/bin/sh
# Custom system initialization and tuning script (duydoan5g dialer authoritative — legacy /etc/init.d/all removed)

# 1. TCP BBR & Kernel Performance tuning
if [ -f /etc/sysctl.d/99-performance.conf ]; then
    sysctl -p /etc/sysctl.d/99-performance.conf 2>/dev/null
elif [ -f /etc/sysctl.d/99-custom-tuning.conf ]; then
    sysctl -p /etc/sysctl.d/99-custom-tuning.conf 2>/dev/null
fi

# 2. Timezone & NTP setup (Asia/Ho_Chi_Minh - UTC+7)
uci -q set system.@system[0].zonename='Asia/Ho_Chi_Minh'
uci -q set system.@system[0].timezone='<+07>-7'
uci commit system 2>/dev/null

# [VERIFIED-GOLDEN: offload-soc-isolation | 2026-11-26 | DO NOT MODIFY UNLESS TARGETED]
# 3. Enable Hardware Flow Offloading only when 99-performance-defaults is absent (SSOT)
if [ ! -f /etc/uci-defaults/99-performance-defaults ]; then
    if [ -d /sys/module/qca_nss_drv ] || ls /etc/modules.d/*qca-nss* >/dev/null 2>&1; then
        uci -q set firewall.@defaults[0].flow_offloading='0'
        uci -q set firewall.@defaults[0].flow_offloading_hw='0'
    elif [ -d /sys/module/mt_wifi ] || ls /etc/modules.d/*mt_wifi* /etc/modules.d/*hnat* >/dev/null 2>&1; then
        uci -q set firewall.@defaults[0].flow_offloading='0'
        uci -q set firewall.@defaults[0].flow_offloading_hw='0'
    else
        uci -q set firewall.@defaults[0].flow_offloading='1'
        if grep -qiE "mediatek|mt798" /proc/cpuinfo /sys/firmware/devicetree/base/compatible 2>/dev/null; then
            uci -q set firewall.@defaults[0].flow_offloading_hw='1'
        else
            uci -q set firewall.@defaults[0].flow_offloading_hw='0'
        fi
    fi
    uci commit firewall 2>/dev/null
fi
# [/VERIFIED-GOLDEN]

# 4. Wi-Fi Max Safe Power (first-boot only: NEVER overwrite user radio disable / country / txpower on sysupgrade keep settings)
if [ "$(uci -q get system.@system[0].doanduy_wifi_init 2>/dev/null)" != "1" ]; then
    _wifi_preconfigured=0
    for rad in $(uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-device$/\1/p'); do
        [ -n "$(uci -q get "wireless.${rad}.country" 2>/dev/null)" ] && { _wifi_preconfigured=1; break; }
    done
    if [ "$_wifi_preconfigured" -eq 0 ]; then
        for ifc in $(uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-iface$/\1/p'); do
            _cur_ssid="$(uci -q get "wireless.${ifc}.ssid" 2>/dev/null)"
            case "$_cur_ssid" in
                ''|'OpenWrt'|'ImmortalWrt') ;;
                *) _wifi_preconfigured=1; break ;;
            esac
        done
    fi
    if [ "$_wifi_preconfigured" -eq 0 ]; then
        for rad in $(uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-device$/\1/p'); do
            uci -q set "wireless.${rad}.disabled=0"
            uci -q set "wireless.${rad}.country=US"
            _wtype="$(uci -q get "wireless.${rad}.type" 2>/dev/null)"
            if [ "$_wtype" = "mtwifi" ]; then
                uci -q set "wireless.${rad}.txpower=100"
                uci -q set "wireless.${rad}.whnat=1"
                uci -q set "wireless.${rad}.noscan=1"
            else
                uci -q delete "wireless.${rad}.txpower"
            fi
            uci -q set "wireless.${rad}.he_su_beamformer=1"
            uci -q set "wireless.${rad}.he_su_beamformee=1"
            uci -q set "wireless.${rad}.he_mu_beamformer=1"
            uci -q set "wireless.${rad}.mu_beamformer=1"
            uci -q set "wireless.${rad}.log_level=3"
            uci -q set "wireless.${rad}.log_80211=0"
        done
        for ifc in $(uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-iface$/\1/p'); do
            uci -q set "wireless.${ifc}.disabled=0"
        done
        uci commit wireless 2>/dev/null
    fi
    uci -q set system.@system[0].doanduy_wifi_init='1'
    uci commit system 2>/dev/null
fi

# 5. Set WWAN0 delay 5s for stable MBIM initialization
if uci -q get network.wwan0 >/dev/null 2>&1; then
    uci -q set network.wwan0.delay='5'
    uci commit network 2>/dev/null
fi

# 6. Set default LuCI Theme to Argon & default language to Vietnamese for ALL routers
uci -q batch <<-EOF
	delete luci.languages.zh_cn
	delete luci.languages.zh_tw
	delete luci.languages.zh_hant
	set luci.main.mediaurlbase=/luci-static/argon
	set luci.themes.Argon=/luci-static/argon
	set luci.main.lang=vi
	set luci.languages.vi='Tiếng Việt (Vietnamese)'
	set luci.languages.en='English'
	commit luci
EOF
if uci -q get turboacc.config >/dev/null 2>&1 || [ -e "/lib/modules/$(uname -r)/mtkhnat.ko" ]; then
	uci -q batch <<-EOF
		set turboacc.config=turboacc
		set turboacc.config.fastpath=mediatek_hnat
		set turboacc.config.fastpath_mh_bind_rate=5
		set turboacc.config.fastpath_mh_update_nfct=0
		set turboacc.config.tcpcca=bbr
		commit turboacc
	EOF
fi

# 6b. Configure status LED for JDC AX6600 (RE-CS-02) if blue:status exists and no LED rule is set
if [ -d /sys/class/leds/blue:status ] && ! uci -q get system.led_blue >/dev/null 2>&1; then
	blue_trig='netdev'
	case "$(cat /tmp/sysinfo/board_name 2>/dev/null)" in
		*re-cs-02*) [ -x /usr/sbin/athena-led ] && blue_trig='none' ;;
	esac
	uci -q batch <<-EOF
		set system.led_blue=led
		set system.led_blue.name='Blue Status'
		set system.led_blue.sysfs='blue:status'
		set system.led_blue.trigger='${blue_trig}'
		set system.led_green=led
		set system.led_green.name='Green Off'
		set system.led_green.sysfs='green:status'
		set system.led_green.trigger='none'
		set system.led_green.default='0'
		commit system
	EOF
	if [ "$blue_trig" = "netdev" ]; then
		uci -q set system.led_blue.dev='br-lan'
		uci -q set system.led_blue.mode='link tx rx'
	else
		uci -q set system.led_blue.default='0'
	fi
	uci -q commit system
	/etc/init.d/led restart 2>/dev/null || true
fi

# 7. Clean up conflicting legacy menu entries & services (including any leftover /etc/init.d/all)
rm -f /etc/init.d/all \
      /usr/share/luci/menu.d/luci-app-atcommands.json \
      /usr/share/luci/menu.d/luci-app-sms-tool-js.json \
      /usr/share/luci/menu.d/luci-app-usteer.json \
      /usr/share/luci/menu.d/luci-app-easymesh.json \
      /usr/share/luci/menu.d/luci-app-3ginfo-lite.json \
      /etc/uci-defaults/setup_sms_tool_js.sh \
      /etc/uci-defaults/set_3ginfo_port.sh \
      /etc/init.d/my_new_sms \
      /etc/init.d/easymesh \
      /etc/init.d/usteer 2>/dev/null
if [ -f /etc/init.d/easymesh ]; then
    /etc/init.d/easymesh disable 2>/dev/null
    /etc/init.d/easymesh stop 2>/dev/null
fi
if [ -f /etc/init.d/usteer ]; then
    /etc/init.d/usteer disable 2>/dev/null
    /etc/init.d/usteer stop 2>/dev/null
fi
if [ -f /etc/init.d/irqbalance ]; then
    /etc/init.d/irqbalance disable 2>/dev/null
    /etc/init.d/irqbalance stop 2>/dev/null
fi

# 8. Auto-scan, open/format (when raw) & mount large internal flash/eMMC partitions (>= 4 GiB, e.g. JDC AX6600 mmcblk0p27)
uci -q set fstab.@global[0].anon_mount='1'
uci -q set fstab.@global[0].auto_mount='1'
uci -q commit fstab 2>/dev/null || true

if [ "$(uname -m 2>/dev/null)" != "x86_64" ] && ! grep -qi rockchip /proc/device-tree/compatible /sys/firmware/devicetree/base/compatible 2>/dev/null; then
for blk in /sys/class/block/mmcblk*p* /sys/class/block/nvme*p*; do
    [ -d "$blk" ] || continue
    part="${blk##*/}"
    dev="/dev/$part"
    [ -b "$dev" ] || continue

    # >= 4 GiB (8388608 sectors * 512 bytes)
    sectors=$(cat "$blk/size" 2>/dev/null || echo 0)
    case "$sectors" in ''|*[!0-9]*) continue ;; esac
    [ "$sectors" -ge 8388608 ] || continue

    # Never touch bootloader/firmware/rootfs/reserved partitions
    pname=$(sed -n 's/^PARTNAME=//p' "$blk/uevent" 2>/dev/null)
    case "$pname" in
        0:*|rootfs*|*boot*|kernel*|art*|cdt*|log|swap|plugin|recovery*|misc*|persist*) continue ;;
    esac
    grep -qE "^${dev}[[:space:]]+(/|/rom|/overlay|/boot)[[:space:]]" /proc/mounts 2>/dev/null && continue
    losetup -a 2>/dev/null | grep -qE "(^|[[:space:]]|/)${part}([[:space:])]|$)" && continue

    command -v block >/dev/null 2>&1 || continue
    binfo=$(block info "$dev" 2>/dev/null) || { logger -t custom-init "Skip $dev: block info failed"; continue; }
    fstype=$(printf '%s' "$binfo" | sed -n 's/.*TYPE="\([^"]*\)".*/\1/p')
    if [ -z "$fstype" ] && command -v mkfs.ext4 >/dev/null 2>&1; then
        if command -v blkid >/dev/null 2>&1 && [ -n "$(blkid "$dev" 2>/dev/null || true)" ]; then
            logger -t custom-init "Skip auto-format $dev: blkid detected existing signature"
            continue
        fi
        rm -f /tmp/.emmc_probe /tmp/.emmc_probe2
        if dd if="$dev" bs=4096 count=16 of=/tmp/.emmc_probe 2>/dev/null && \
           dd if="$dev" bs=4096 skip=256 count=16 of=/tmp/.emmc_probe2 2>/dev/null && \
           [ -s /tmp/.emmc_probe ] && [ -s /tmp/.emmc_probe2 ] && \
           [ -z "$(tr -d '\0' < /tmp/.emmc_probe 2>/dev/null)" ] && \
           [ -z "$(tr -d '\0' < /tmp/.emmc_probe2 2>/dev/null)" ]; then
            rm -f /tmp/.emmc_probe /tmp/.emmc_probe2
            mkfs.ext4 -F -q -L DoanDuyStorage "$dev" >/dev/null 2>&1 || continue
            binfo=$(block info "$dev" 2>/dev/null || true)
            fstype=$(printf '%s' "$binfo" | sed -n 's/.*TYPE="\([^"]*\)".*/\1/p')
        else
            rm -f /tmp/.emmc_probe /tmp/.emmc_probe2
            logger -t custom-init "Skip auto-format $dev: non-zero data or read error"
            continue
        fi
    elif [ "$fstype" = "ext4" ] && command -v resize2fs >/dev/null 2>&1; then
        _fsck_ok=1
        if ! grep -q "^${dev}[[:space:]]" /proc/mounts 2>/dev/null && command -v e2fsck >/dev/null 2>&1; then
            e2fsck -p "$dev" >/dev/null 2>&1
            _fsck_rc=$?
            [ "$_fsck_rc" -le 1 ] || { _fsck_ok=0; logger -t custom-init "Skip resize2fs on $dev: e2fsck rc=$_fsck_rc"; }
        fi
        [ "$_fsck_ok" -eq 1 ] && resize2fs "$dev" >/dev/null 2>&1 || true
    fi

    [ -n "$fstype" ] || continue
    mkdir -p "/mnt/$part"
    if ! grep -q "^${dev}[[:space:]]" /proc/mounts 2>/dev/null; then
        mount "$dev" "/mnt/$part" >/dev/null 2>&1 || true
    fi
    uuid=$(printf '%s' "$binfo" | sed -n 's/.*UUID="\([^"]*\)".*/\1/p')
    if [ -n "$uuid" ] && ! uci -q show fstab | grep -q "uuid='$uuid'"; then
        sec=$(uci add fstab mount)
        uci -q set "fstab.${sec}.uuid=$uuid"
        uci -q set "fstab.${sec}.target=/mnt/$part"
        uci -q set "fstab.${sec}.enabled=1"
        uci -q commit fstab 2>/dev/null || true
    fi
done
fi
command -v block >/dev/null 2>&1 && block mount >/dev/null 2>&1 || true

exit 0
