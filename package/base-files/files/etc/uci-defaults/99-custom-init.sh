#!/bin/sh
# [VERIFIED-GOLDEN: safe-firstboot-custom-init | 2026-12-05 | DO NOT MODIFY UNLESS TARGETED]
# Custom system initialization and tuning script (duydoan5g dialer authoritative — zero destructive auto-format)

# 1. Timezone migration is handled exclusively by zzz-doanduy-branding.sh (checks both zonename and POSIX timezone)

# [VERIFIED-GOLDEN: offload-soc-isolation | 2026-11-26 | DO NOT MODIFY UNLESS TARGETED]
# 2. Enable Hardware Flow Offloading only when 99-performance-defaults is absent (SSOT)
if [ ! -f /etc/uci-defaults/99-performance-defaults ]; then
    if [ -d /sys/module/qca_nss_drv ] || ls /etc/modules.d/*qca-nss* >/dev/null 2>&1; then
        uci -q set firewall.@defaults[0].flow_offloading='0'
        uci -q set firewall.@defaults[0].flow_offloading_hw='0'
    elif [ -d /sys/module/mt_wifi ] || ls /etc/modules.d/*mt_wifi* >/dev/null 2>&1 || ls /etc/modules.d/*hnat* >/dev/null 2>&1; then
        uci -q set firewall.@defaults[0].flow_offloading='0'
        uci -q set firewall.@defaults[0].flow_offloading_hw='0'
    else
        uci -q set firewall.@defaults[0].flow_offloading='1'
        if tr '\0' '\n' < /sys/firmware/devicetree/base/compatible 2>/dev/null | grep -qiE "mediatek,mt(7621|7622|798[1678])|mt7621-soc|airoha,(en7523|an758[139])|filogic" || [ -d /sys/module/qcom_ppe ] || ls /etc/modules.d/*qcom-ppe* >/dev/null 2>&1; then
            uci -q set firewall.@defaults[0].flow_offloading_hw='1'
        else
            uci -q set firewall.@defaults[0].flow_offloading_hw='0'
        fi
    fi
    uci commit firewall 2>/dev/null
fi
# [/VERIFIED-GOLDEN]

# 3a. Cross-stack Wi-Fi driver-mismatch guard (runs BEFORE doanduy_wifi_init check so first Keep-settings flash from OpenWrt/ImmortalWrt/Hanwckf/Doanduy mt_wifi <-> mac80211 always heals!)
if [ -s /etc/config/wireless ] && [ -x /sbin/wifi ]; then
    _kver="$(uname -r 2>/dev/null)"
    _has_phy0=0
    [ -d /sys/class/ieee80211/phy0 ] && _has_phy0=1
    _has_mt_mod=0
    if [ -d /sys/module/mt_wifi ] || [ -f "/lib/modules/${_kver}/mt_wifi.ko" ] || ls /etc/modules.d/*mt_wifi* >/dev/null 2>&1; then
        _has_mt_mod=1
    fi
    _cfg_has_mtwifi=0
    _cfg_has_mac80211=0
    for _r in $(uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-device$/\1/p'); do
        case "$(uci -q get "wireless.${_r}.type" 2>/dev/null)" in
            mtwifi) _cfg_has_mtwifi=1 ;;
            mac80211) _cfg_has_mac80211=1 ;;
        esac
    done
    _cross_mismatch=0
    if [ "$_cfg_has_mtwifi" -eq 1 ] && [ "$_has_phy0" -eq 1 ] && [ "$_has_mt_mod" -eq 0 ]; then
        _cross_mismatch=1
    elif [ "$_cfg_has_mac80211" -eq 1 ] && [ "$_has_phy0" -eq 0 ] && [ "$_has_mt_mod" -eq 1 ]; then
        _cross_mismatch=1
    fi
    if [ "$_cross_mismatch" -eq 1 ]; then
        _saved_cc=""
        _b2_ssid=""; _b2_key=""; _b2_enc=""
        _b5_ssid=""; _b5_key=""; _b5_enc=""
        _b6_ssid=""; _b6_key=""; _b6_enc=""
        for _r in $(uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-device$/\1/p'); do
            _cc="$(uci -q get "wireless.${_r}.country" 2>/dev/null)"
            [ -n "$_cc" ] && [ -z "$_saved_cc" ] && _saved_cc="$_cc"
        done
        for _ifc in $(uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-iface$/\1/p'); do
            _m="$(uci -q get "wireless.${_ifc}.mode" 2>/dev/null)"
            [ -z "$_m" ] && _m="ap"
            [ "$_m" = "ap" ] || continue
            _d="$(uci -q get "wireless.${_ifc}.device" 2>/dev/null)"
            _b="$(uci -q get "wireless.${_d}.band" 2>/dev/null)"
            if [ -z "$_b" ]; then
                _hw="$(uci -q get "wireless.${_d}.hwmode" 2>/dev/null)"
                _ch="$(uci -q get "wireless.${_d}.channel" 2>/dev/null)"
                case "$_hw" in
                    *a*) _b="5g" ;;
                    *b*|*g*) _b="2g" ;;
                    *)
                        case "$_ch" in
                            ''|auto|*[!0-9]*) _b="2g" ;;
                            *) [ "$_ch" -gt 14 ] && _b="5g" || _b="2g" ;;
                        esac
                        ;;
                esac
            fi
            _ss="$(uci -q get "wireless.${_ifc}.ssid" 2>/dev/null)"
            _ky="$(uci -q get "wireless.${_ifc}.key" 2>/dev/null)"
            _en="$(uci -q get "wireless.${_ifc}.encryption" 2>/dev/null)"
            case "$_b" in
                2g|2G|2.4g|2.4G) [ -z "$_b2_ssid" ] && { _b2_ssid="$_ss"; _b2_key="$_ky"; _b2_enc="$_en"; } ;;
                5g|5G) [ -z "$_b5_ssid" ] && { _b5_ssid="$_ss"; _b5_key="$_ky"; _b5_enc="$_en"; } ;;
                6g|6G) [ -z "$_b6_ssid" ] && { _b6_ssid="$_ss"; _b6_key="$_ky"; _b6_enc="$_en"; } ;;
            esac
        done
        cp -f /etc/config/wireless /etc/config/wireless.pre_cross_stack.bak 2>/dev/null || true
        rm -f /etc/config/doanduy_mesh_orig_wifi.json /etc/config/wireless
        /sbin/wifi config >/dev/null 2>&1 || true
        if [ -s /etc/config/wireless ]; then
            for _r in $(uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-device$/\1/p'); do
                [ -n "$_saved_cc" ] && uci -q set "wireless.${_r}.country=${_saved_cc}"
                if [ "$(uci -q get "wireless.${_r}.type" 2>/dev/null)" = "mtwifi" ]; then
                    uci -q set "wireless.${_r}.whnat=1"
                    uci -q set "wireless.${_r}.noscan=1"
                fi
            done
            for _ifc in $(uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-iface$/\1/p'); do
                _m="$(uci -q get "wireless.${_ifc}.mode" 2>/dev/null)"
                [ -z "$_m" ] && _m="ap"
                [ "$_m" = "ap" ] || continue
                _d="$(uci -q get "wireless.${_ifc}.device" 2>/dev/null)"
                _b="$(uci -q get "wireless.${_d}.band" 2>/dev/null)"
                if [ -z "$_b" ]; then
                    _hw="$(uci -q get "wireless.${_d}.hwmode" 2>/dev/null)"
                    _ch="$(uci -q get "wireless.${_d}.channel" 2>/dev/null)"
                    case "$_hw" in
                        *a*) _b="5g" ;;
                        *b*|*g*) _b="2g" ;;
                        *)
                            case "$_ch" in
                                ''|auto|*[!0-9]*) _b="2g" ;;
                                *) [ "$_ch" -gt 14 ] && _b="5g" || _b="2g" ;;
                            esac
                            ;;
                    esac
                fi
                _ss=""; _ky=""; _en=""
                case "$_b" in
                    2g|2G|2.4g|2.4G) _ss="$_b2_ssid"; _ky="$_b2_key"; _en="$_b2_enc" ;;
                    5g|5G) _ss="$_b5_ssid"; _ky="$_b5_key"; _en="$_b5_enc" ;;
                    6g|6G) _ss="$_b6_ssid"; _ky="$_b6_key"; _en="$_b6_enc" ;;
                esac
                [ -n "$_ss" ] && uci -q set "wireless.${_ifc}.ssid=${_ss}"
                [ -n "$_en" ] && uci -q set "wireless.${_ifc}.encryption=${_en}"
                [ -n "$_ky" ] && uci -q set "wireless.${_ifc}.key=${_ky}"
            done
            uci -q commit wireless
        else
            cp -f /etc/config/wireless.pre_cross_stack.bak /etc/config/wireless 2>/dev/null || true
        fi
    fi
fi

# 3b. Wi-Fi First-Boot RF Tuning (NEVER overwrite user radio/country/disabled/SSID on sysupgrade keep settings)
if [ "$(uci -q get system.@system[0].doanduy_wifi_init 2>/dev/null)" != "1" ]; then
    [ -x /sbin/wifi ] && [ ! -s /etc/config/wireless ] && /sbin/wifi config >/dev/null 2>&1 || true
    _radios="$(uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-device$/\1/p')"
    if [ -n "$_radios" ]; then
        _wifi_preconfigured=0
        for rad in $_radios; do
            [ -n "$(uci -q get "wireless.${rad}.country" 2>/dev/null)" ] && { _wifi_preconfigured=1; break; }
        done
        if [ "$_wifi_preconfigured" -eq 0 ]; then
            for ifc in $(uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-iface$/\1/p'); do
                _cur_ssid="$(uci -q get "wireless.${ifc}.ssid" 2>/dev/null)"
                case "$_cur_ssid" in
                    ''|OpenWrt|OpenWrt*|ImmortalWrt|ImmortalWrt*|LibWrt|LibWrt*|LEDE|LEDE-2.4G|LEDE-5G|LEDE-6G|LEDE_2.4G|LEDE_5G|LEDE_6G|DOANDUY|DOANDUY_*) ;;
                    *) _wifi_preconfigured=1; break ;;
                esac
            done
        fi
        if [ "$_wifi_preconfigured" -eq 0 ]; then
            for rad in $_radios; do
                _wtype="$(uci -q get "wireless.${rad}.type" 2>/dev/null)"
                if [ "$_wtype" = "mtwifi" ]; then
                    uci -q set "wireless.${rad}.whnat=1"
                    uci -q set "wireless.${rad}.noscan=1"
                fi
                uci -q set "wireless.${rad}.he_su_beamformer=1"
                uci -q set "wireless.${rad}.he_su_beamformee=1"
                uci -q set "wireless.${rad}.he_mu_beamformer=1"
                uci -q set "wireless.${rad}.mu_beamformer=1"
                uci -q set "wireless.${rad}.log_level=3"
                uci -q set "wireless.${rad}.log_80211=0"
            done
            uci commit wireless 2>/dev/null
        fi
        uci -q set system.@system[0].doanduy_wifi_init='1'
        uci commit system 2>/dev/null
    fi
fi

# 4. Set WWAN0 delay 5s for stable MBIM initialization
if uci -q get network.wwan0 >/dev/null 2>&1; then
    uci -q set network.wwan0.delay='5'
    uci commit network 2>/dev/null
fi

# 5. Configure TurboACC MediaTek HNAT ONLY when proprietary mtkhnat.ko actually exists
if [ -e "/lib/modules/$(uname -r)/mtkhnat.ko" ]; then
	uci -q batch <<-EOF
		set turboacc.config=turboacc
		set turboacc.config.fastpath=mediatek_hnat
		set turboacc.config.fastpath_mh_bind_rate=5
		set turboacc.config.fastpath_mh_update_nfct=0
		set turboacc.config.tcpcca=bbr
		commit turboacc
	EOF
fi

# 6. Configure status LED strictly for JDCloud AX6600 (RE-CS-02)
case "$(cat /tmp/sysinfo/board_name 2>/dev/null)" in
    *re-cs-02*)
        if [ -d /sys/class/leds/blue:status ] && ! uci -q get system.led_blue >/dev/null 2>&1; then
            blue_trig='netdev'
            [ -x /usr/sbin/athena-led ] && blue_trig='none'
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
        ;;
esac

# 7. Clean up conflicting legacy menu entries & services (disable/stop BEFORE deleting scripts)
for _legacy_svc in easymesh usteer; do
    if [ -f "/etc/init.d/${_legacy_svc}" ]; then
        "/etc/init.d/${_legacy_svc}" disable 2>/dev/null || true
        "/etc/init.d/${_legacy_svc}" stop 2>/dev/null || true
    fi
    rm -f "/etc/rc.d/"*"${_legacy_svc}" 2>/dev/null || true
done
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
if [ -f /etc/init.d/irqbalance ] && [ "$(uname -m 2>/dev/null)" != "x86_64" ]; then
    /etc/init.d/irqbalance disable 2>/dev/null || true
    /etc/init.d/irqbalance stop 2>/dev/null || true
fi
if [ -x /usr/bin/device_opt.sh ] && [ -x /etc/init.d/mtk_smp ]; then
    /etc/init.d/mtk_smp disable 2>/dev/null || true
    /etc/init.d/mtk_smp stop 2>/dev/null || true
fi

# 8. Safe read-only auto-mount for ALREADY-formatted internal eMMC data partitions (>= 4 GiB, NO auto-format/resize)
if [ "$(uname -m 2>/dev/null)" != "x86_64" ] && ! { cat /proc/device-tree/compatible /sys/firmware/devicetree/base/compatible 2>/dev/null | tr '\0' '\n' | grep -qi rockchip; }; then
for blk in /sys/class/block/mmcblk*p*; do
    [ -d "$blk" ] || continue
    part="${blk##*/}"
    disk="${part%p*}"
    [ "$(cat "/sys/block/${disk}/removable" 2>/dev/null || echo 1)" = "0" ] || continue
    dev="/dev/$part"
    [ -b "$dev" ] || continue

    sectors=$(cat "$blk/size" 2>/dev/null || echo 0)
    case "$sectors" in ''|*[!0-9]*) continue ;; esac
    [ "$sectors" -ge 8388608 ] || continue

    pname=$(sed -n 's/^PARTNAME=//p' "$blk/uevent" 2>/dev/null)
    case "$pname" in
        ''|0:*|rootfs*|*boot*|kernel*|art*|cdt*|log|swap|plugin|recovery*|misc*|persist*) continue ;;
    esac
    grep -qE "^${dev}[[:space:]]+(/|/rom|/overlay|/boot)[[:space:]]" /proc/mounts 2>/dev/null && continue
    losetup -a 2>/dev/null | grep -qE "(^|[[:space:]]|/)${part}([[:space:])]|$)" && continue

    command -v block >/dev/null 2>&1 || continue
    binfo=$(block info "$dev" 2>/dev/null) || continue
    fstype=$(printf '%s' "$binfo" | sed -n 's/.*TYPE="\([^"]*\)".*/\1/p')
    [ -n "$fstype" ] || continue

    _mnt_opts="ro"
    [ "$fstype" = "ext4" ] && _mnt_opts="ro,noload"
    mkdir -p "/mnt/$part"
    _mounted=0
    if awk -v d="$dev" -v t="/mnt/$part" '$1 == d && $2 == t && $4 ~ /(^|,)ro(,|$)/ { found=1 } END { exit !found }' /proc/mounts 2>/dev/null; then
        _mounted=1
    elif ! grep -q "^${dev}[[:space:]]" /proc/mounts 2>/dev/null; then
        if mount -o "$_mnt_opts" "$dev" "/mnt/$part" >/dev/null 2>&1; then
            _mounted=1
        fi
    fi
    uuid=$(printf '%s' "$binfo" | sed -n 's/.*UUID="\([^"]*\)".*/\1/p')
    if [ -n "$uuid" ]; then
        _existing_sec="$(uci -q show fstab | sed -n "s/^fstab\.\([^.=]*\)\.uuid='${uuid}'$/\1/p" | head -n 1)"
        if [ -n "$_existing_sec" ]; then
            if [ "$(uci -q get "fstab.${_existing_sec}.target" 2>/dev/null)" = "/mnt/$part" ] && [ -z "$(uci -q get "fstab.${_existing_sec}.options" 2>/dev/null)" ]; then
                uci -q set "fstab.${_existing_sec}.options=$_mnt_opts"
                uci -q commit fstab 2>/dev/null || true
            fi
        elif [ "$_mounted" -eq 1 ]; then
            sec=$(uci add fstab mount)
            uci -q set "fstab.${sec}.uuid=$uuid"
            uci -q set "fstab.${sec}.target=/mnt/$part"
            uci -q set "fstab.${sec}.options=$_mnt_opts"
            uci -q set "fstab.${sec}.enabled=1"
            uci -q commit fstab 2>/dev/null || true
        fi
    fi
done
fi

exit 0
# [/VERIFIED-GOLDEN]
