#!/bin/sh
# Final branding enforcement (runs after 99-default-settings* & 999_* so LibWrt/ImmortalWrt defaults never override DOANDUY)

# 1. Hostname, Timezone (GMT+7) & Global Fast NTP (revert any CN mirror/NTP override)
uci -q set system.@system[0].hostname='DOANDUY'
uci -q set system.@system[0].zonename='Asia/Ho_Chi_Minh'
uci -q set system.@system[0].timezone='<+07>-7'
uci -q delete system.ntp.server
uci -q add_list system.ntp.server='time.cloudflare.com'
uci -q add_list system.ntp.server='time1.google.com'
uci -q add_list system.ntp.server='vn.pool.ntp.org'
uci -q add_list system.ntp.server='pool.ntp.org'
uci -q commit system

if [ -f /etc/apk/repositories.d/distfeeds.list.bak ]; then
    mv -f /etc/apk/repositories.d/distfeeds.list.bak /etc/apk/repositories.d/distfeeds.list 2>/dev/null || true
fi
if [ -f /etc/apk/repositories.d/distfeeds.list ]; then
    sed -i -E '/(downloads\.immortalwrt\.org|mirrors\.vsean\.net).*\/(luci_app_modemdata|modemdata|passwall2?|passwall_packages|video|nss_packages|sqm_scripts_nss|qmodem)\/packages\.adb([[:space:]]|$)/d' /etc/apk/repositories.d/distfeeds.list 2>/dev/null || true
fi
if [ -f /etc/opkg/distfeeds.conf ]; then
    sed -i -E '/(downloads\.immortalwrt\.org|mirrors\.vsean\.net).*\/(luci_app_modemdata|modemdata|passwall2?|passwall_packages|video|nss_packages|sqm_scripts_nss|qmodem)([[:space:]]|$)/d' /etc/opkg/distfeeds.conf 2>/dev/null || true
fi

# 1b. Tang timeout uHTTPd/RPCD de apk update / package-manager-call qua cgi-exec khong bi ngat (Unexpected end of JSON input)
uci -q set uhttpd.main.network_timeout='120'
uci -q set uhttpd.main.script_timeout='180'
uci -q commit uhttpd
uci -q set rpcd.@rpcd[0].timeout='120'
uci -q commit rpcd

# 2. LuCI Language (Vietnamese) & Argon Theme
uci -q delete luci.languages.zh_cn
uci -q delete luci.languages.zh_tw
uci -q delete luci.languages.zh_hant
uci -q set luci.main.lang='vi'
uci -q set luci.languages.vi='Tiếng Việt (Vietnamese)'
uci -q set luci.languages.en='English'
uci -q set luci.main.mediaurlbase='/luci-static/argon'
uci -q set luci.themes.Argon='/luci-static/argon'
uci -q commit luci

# 3. Unified Wi-Fi SSID Branding (DOANDUY_2.4G / DOANDUY_5G / DOANDUY_6G)
[ -x /sbin/wifi ] && /sbin/wifi config >/dev/null 2>&1 || true
for ifc in $(uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-iface$/\1/p'); do
    dev=$(uci -q get "wireless.${ifc}.device")
    band=$(uci -q get "wireless.${dev}.band")
    case "$band" in
        2g) ssid="DOANDUY_2.4G" ;;
        5g) ssid="DOANDUY_5G" ;;
        6g) ssid="DOANDUY_6G" ;;
        *)  ssid="DOANDUY" ;;
    esac
    uci -q set "wireless.${ifc}.ssid=${ssid}"
    uci -q set "wireless.${ifc}.disabled=0"
done
uci -q commit wireless

exit 0
