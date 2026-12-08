#!/bin/sh

# Idempotent NSS network defaults: apply ONLY if not already initialized and preserve explicit user settings
[ "$(uci -q get network.globals.duydoan_nss_init)" = "1" ] && exit 0

ula_prefix=$(uci -q get network.globals.ula_prefix)
if [ -n "$ula_prefix" ]; then
	[ -n "$(uci -q get dhcp.wan6)" ] || {
		uci set dhcp.wan6=dhcp
		uci set dhcp.wan6.interface='wan6'
	}
	[ -n "$(uci -q get dhcp.wan6.ignore)" ] || uci set dhcp.wan6.ignore='1'

	[ -n "$(uci -q get dhcp.lan.force)" ] || uci set dhcp.lan.force='1'
	[ -n "$(uci -q get dhcp.lan.ra)" ] || uci set dhcp.lan.ra='server'
	[ -n "$(uci -q get dhcp.lan.ra_default)" ] || uci set dhcp.lan.ra_default='2'
	[ -n "$(uci -q get dhcp.lan.max_preferred_lifetime)" ] || uci set dhcp.lan.max_preferred_lifetime='1800'
	[ -n "$(uci -q get dhcp.lan.max_valid_lifetime)" ] || uci set dhcp.lan.max_valid_lifetime='3600'
	[ -n "$(uci -q get dhcp.lan.dhcpv6)" ] || uci set dhcp.lan.dhcpv6='server'
	[ -n "$(uci -q get dhcp.lan.ra_flags)" ] || {
		uci -q del dhcp.lan.ra_slaac
		uci add_list dhcp.lan.ra_flags='none'
	}
	uci commit dhcp

	[ -n "$(uci -q get network.wan6.reqaddress)" ] || uci set network.wan6.reqaddress='try'
	[ -n "$(uci -q get network.wan6.reqprefix)" ] || uci set network.wan6.reqprefix='auto'
	[ -n "$(uci -q get network.lan.ip6assign)" ] || uci set network.lan.ip6assign='64'
	[ -n "$(uci -q get network.lan.ip6ifaceid)" ] || uci set network.lan.ip6ifaceid='eui64'
	[ -n "$(uci -q get network.globals.packet_steering)" ] || uci set network.globals.packet_steering='0'
fi

uci set network.globals.duydoan_nss_init='1'
uci commit network

exit 0
