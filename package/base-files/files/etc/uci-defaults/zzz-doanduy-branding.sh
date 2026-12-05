#!/bin/sh
# [VERIFIED-GOLDEN: upgrade-safe-doanduy-branding | 2026-12-05 | DO NOT MODIFY UNLESS TARGETED]
# Upgrade-safe branding enforcement (preserves custom user hostname, NTP, LuCI prefs, and Wi-Fi SSIDs on sysupgrade)

_first_boot=0
[ "$(uci -q get system.@system[0].doanduy_branding_init 2>/dev/null)" != "1" ] && _first_boot=1

# 1. Hostname, Timezone (GMT+7) & Global Fast NTP (preserves custom user values even on sysupgrade from pre-marker builds)
_cur_host="$(uci -q get system.@system[0].hostname 2>/dev/null)"
case "$_cur_host" in
    ''|OpenWrt|ImmortalWrt|LibWrt|LEDE)
        uci -q set system.@system[0].hostname='DOANDUY'
        ;;
esac
_cur_zone="$(uci -q get system.@system[0].zonename 2>/dev/null)"
_cur_tz="$(uci -q get system.@system[0].timezone 2>/dev/null)"
case "$_cur_zone" in
    ''|UTC|Asia/Shanghai)
        case "$_cur_tz" in
            ''|UTC|GMT0|CST-8)
                uci -q set system.@system[0].zonename='Asia/Ho_Chi_Minh'
                uci -q set system.@system[0].timezone='<+07>-7'
                ;;
        esac
        ;;
esac
_cur_ntp_norm="$(uci -q get system.ntp.server 2>/dev/null | tr '\n' ' ' | sed -e 's/[[:space:]]\+/ /g' -e 's/^ //' -e 's/ $//')"
case "$_cur_ntp_norm" in
    ''|\
    '0.openwrt.pool.ntp.org 1.openwrt.pool.ntp.org 2.openwrt.pool.ntp.org 3.openwrt.pool.ntp.org'|\
    'ntp.tencent.com ntp.aliyun.com ntp.ntsc.ac.cn cn.ntp.org.cn'|\
    'time.apple.com time.google.com time.windows.com time.cloudflare.com'|\
    'time.apple.com time1.google.com time.cloudflare.com pool.ntp.org')
        uci -q delete system.ntp.server
        uci -q add_list system.ntp.server='time.cloudflare.com'
        uci -q add_list system.ntp.server='time1.google.com'
        uci -q add_list system.ntp.server='vn.pool.ntp.org'
        uci -q add_list system.ntp.server='pool.ntp.org'
        ;;
esac

# 1a. Idempotent distfeeds cleanup (safe on every boot/upgrade)
if [ -f /etc/apk/repositories.d/distfeeds.list.bak ]; then
    mv -f /etc/apk/repositories.d/distfeeds.list.bak /etc/apk/repositories.d/distfeeds.list 2>/dev/null || true
fi
if [ -f /etc/apk/repositories.d/distfeeds.list ]; then
    sed -i -E '/(downloads\.immortalwrt\.org|mirrors\.vsean\.net).*\/(luci_app_modemdata|modemdata|passwall2?|passwall_packages|video|nss_packages|sqm_scripts_nss|qmodem)\/packages\.adb([[:space:]]|$)/d' /etc/apk/repositories.d/distfeeds.list 2>/dev/null || true
fi
if [ -f /etc/opkg/distfeeds.conf ]; then
    sed -i -E '/(downloads\.immortalwrt\.org|mirrors\.vsean\.net).*\/(luci_app_modemdata|modemdata|passwall2?|passwall_packages|video|nss_packages|sqm_scripts_nss|qmodem)([[:space:]]|$)/d' /etc/opkg/distfeeds.conf 2>/dev/null || true
fi

# 1b. Increase uHTTPd/RPCD timeouts so apk / LuCI RPC calls do not prematurely time out
uci -q set uhttpd.main.network_timeout='120'
uci -q set uhttpd.main.script_timeout='180'
uci -q commit uhttpd
if uci -q get rpcd.@rpcd[0] >/dev/null 2>&1; then
    uci -q set rpcd.@rpcd[0].timeout='120'
    uci -q commit rpcd
fi

# 2. LuCI Language (Vietnamese) & Argon Theme (preserve custom user preferences even when upgrading from pre-marker builds)
if [ "$_first_boot" -eq 1 ]; then
    uci -q delete luci.languages.zh_cn
    uci -q delete luci.languages.zh_tw
    uci -q delete luci.languages.zh_hant
    _cur_lang="$(uci -q get luci.main.lang 2>/dev/null)"
    case "$_cur_lang" in
        ''|auto|en|zh_cn|zh_tw|zh_hant)
            uci -q set luci.main.lang='vi'
            ;;
    esac
    uci -q set luci.languages.vi='Tiếng Việt (Vietnamese)'
    uci -q set luci.languages.en='English'
    if [ -d /www/luci-static/argon ]; then
        _cur_theme="$(uci -q get luci.main.mediaurlbase 2>/dev/null)"
        case "$_cur_theme" in
            ''|/luci-static/bootstrap|/luci-static/bootstrap-light|/luci-static/bootstrap-dark|/luci-static/design)
                uci -q set luci.main.mediaurlbase='/luci-static/argon'
                ;;
        esac
        uci -q set luci.themes.Argon='/luci-static/argon'
    fi
    uci -q commit luci
fi

# 3. Upgrade-safe Wi-Fi SSID Branding (ONLY default/unnamed APs on first boot; NEVER clobber custom SSIDs, STA/Mesh, or disabled VAPs)
if [ "$_first_boot" -eq 1 ]; then
    [ -x /sbin/wifi ] && [ ! -s /etc/config/wireless ] && /sbin/wifi config >/dev/null 2>&1 || true
    _wifi_touched=0
    for ifc in $(uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-iface$/\1/p'); do
        [ "$(uci -q get "wireless.${ifc}.disabled" 2>/dev/null)" = "1" ] && continue
        _mode="$(uci -q get "wireless.${ifc}.mode" 2>/dev/null)"
        [ -z "$_mode" ] && _mode="ap"
        [ "$_mode" = "ap" ] || continue
        _cur_ssid="$(uci -q get "wireless.${ifc}.ssid" 2>/dev/null)"
        case "$_cur_ssid" in
            ''|OpenWrt|OpenWrt-2.4G|OpenWrt-5G|OpenWrt-6G|ImmortalWrt|ImmortalWrt-2.4G|ImmortalWrt-5G|ImmortalWrt-6G|ImmortalWrt_2.4G|ImmortalWrt_5G|ImmortalWrt_6G|LibWrt|LibWrt-2.4G|LibWrt-5G|LibWrt-6G|LEDE|LEDE-2.4G|LEDE-5G|LEDE-6G) ;;
            *) continue ;;
        esac
        dev="$(uci -q get "wireless.${ifc}.device" 2>/dev/null)"
        band="$(uci -q get "wireless.${dev}.band" 2>/dev/null)"
        case "$band" in
            2g) ssid="DOANDUY_2.4G" ;;
            5g) ssid="DOANDUY_5G" ;;
            6g) ssid="DOANDUY_6G" ;;
            *)  ssid="DOANDUY" ;;
        esac
        uci -q set "wireless.${ifc}.ssid=${ssid}"
        _wifi_touched=1
    done
    [ "$_wifi_touched" -eq 1 ] && uci -q commit wireless
fi

uci -q set system.@system[0].doanduy_branding_init='1'
uci -q commit system

exit 0
# [/VERIFIED-GOLDEN]
