#!/bin/sh
# [VERIFIED-GOLDEN: part2-wt-led-sync-mhi | 2026-11-26 | DO NOT MODIFY UNLESS TARGETED]
# ==============================================================================
# Wireless-Tag ZX7981PD (5G CPE) Smart LED Manager
# ==============================================================================

case "$(cat /tmp/sysinfo/board_name 2>/dev/null)" in
    wirelesstag,zx7981pd|wirelesstag,zx7981pd-stock|wirelesstag,zx7981pd-ubootmod|wirelesstag,zx7981pg) ;;
    *) exit 0 ;;
esac

LED_4G_B="/sys/class/leds/wt:4g:blue"
LED_4G_Y="/sys/class/leds/wt:4g:yellow"
LED_5G_B="/sys/class/leds/wt:5g:blue"
LED_5G_Y="/sys/class/leds/wt:5g:yellow"

[ -d "$LED_4G_B" ] || exit 0

update_leds() {
    (
    flock -n 9 || exit 0
    local cell_if=""
    for iface in mhi_hwip0 wwan0 rmnet_mhi0.1 rmnet_mhi0 usb0 eth2; do
        if [ -d "/sys/class/net/$iface" ]; then
            cell_if="$iface"
            break
        fi
    done

    local rf_json="/tmp/duydoan5g_signal_cache_json"
    [ -f "$rf_json" ] || ubus -t 8 call modem_ctrl cell_info >/dev/null 2>&1 || true
    [ -f "$rf_json" ] || rf_json="/tmp/rf_signal_stats.json"
    local has_5g=0
    local has_4g=0
    local grade_5g="good"
    local grade_4g="good"

    if [ -f "$rf_json" ]; then
        local status=$(jsonfilter -i "$rf_json" -e '$.status' 2>/dev/null)
        local rat=$(jsonfilter -i "$rf_json" -e '$.rat' 2>/dev/null)
        local band=$(jsonfilter -i "$rf_json" -e '$.band' 2>/dev/null)
        local nr_band=$(jsonfilter -i "$rf_json" -e '$.nr5g.band' 2>/dev/null)
        local lte_band=$(jsonfilter -i "$rf_json" -e '$.lte.band' 2>/dev/null)
        local score=$(jsonfilter -i "$rf_json" -e '$.score' 2>/dev/null || echo 100)

        if [ "$status" = "ok" ]; then
            case "$rat|$band|$nr_band" in
                *5G*|*NR*|*n[0-9]*) has_5g=1 ;;
            esac
            [ -n "$nr_band" ] && [ "$nr_band" != "--" ] && [ "$nr_band" != "Không có thiết bị" ] && has_5g=1
            case "$rat|$band|$lte_band" in
                *4G*|*LTE*|*NSA*|*B[0-9]*) has_4g=1 ;;
            esac
            [ -n "$lte_band" ] && [ "$lte_band" != "--" ] && [ "$lte_band" != "Không có thiết bị" ] && has_4g=1
            case "$score" in ''|*[!0-9]*) score=100 ;; esac
            if [ "$score" -lt 40 ]; then
                grade_5g="weak"
                grade_4g="weak"
            fi
        fi
    else
        for cf in /tmp/duydoan5g_signal_cache_*; do
            [ -f "$cf" ] || continue
            case "$cf" in *.tmp|*_json) continue ;; esac
            local C_RAT="" C_BAND="" C_PCT="" k="" v=""
            while IFS='=' read -r k v; do
                v="${v%\"}"
                v="${v#\"}"
                v="${v%\'}"
                v="${v#\'}"
                case "$k" in
                    C_RAT) C_RAT="$v" ;;
                    C_BAND) C_BAND="$v" ;;
                    C_PCT) C_PCT="$v" ;;
                esac
            done < "$cf"
            case "$C_RAT|$C_BAND" in
                *5G*|*NR*|*n[0-9]*) has_5g=1 ;;
            esac
            case "$C_RAT|$C_BAND" in
                *4G*|*LTE*|*NSA*|*B[0-9]*) has_4g=1 ;;
            esac
            case "$C_PCT" in ''|*[!0-9]*) C_PCT=100 ;; esac
            if [ "$C_PCT" -lt 40 ]; then
                grade_5g="weak"
                grade_4g="weak"
            fi
            break
        done
    fi

    # 1. Dieu khien LED 5G
    if [ $has_5g -eq 1 ]; then
        if [ "$grade_5g" = "weak" ]; then
            echo none > "$LED_5G_B/trigger" 2>/dev/null
            echo 0 > "$LED_5G_B/brightness" 2>/dev/null
            echo 1 > "$LED_5G_Y/brightness" 2>/dev/null
        else
            echo 0 > "$LED_5G_Y/brightness" 2>/dev/null
            if [ -n "$cell_if" ]; then
                local cur_trig=$(cat "$LED_5G_B/trigger" 2>/dev/null)
                local cur_dev=$(cat "$LED_5G_B/device_name" 2>/dev/null)
                case "$cur_trig" in
                    *"[netdev]"*)
                        if [ "$cur_dev" != "$cell_if" ]; then
                            echo "$cell_if" > "$LED_5G_B/device_name" 2>/dev/null
                        fi
                        ;;
                    *)
                        echo netdev > "$LED_5G_B/trigger" 2>/dev/null
                        echo "$cell_if" > "$LED_5G_B/device_name" 2>/dev/null
                        echo 1 > "$LED_5G_B/link" 2>/dev/null
                        echo 1 > "$LED_5G_B/rx" 2>/dev/null
                        echo 1 > "$LED_5G_B/tx" 2>/dev/null
                        ;;
                esac
            else
                echo none > "$LED_5G_B/trigger" 2>/dev/null
                echo 1 > "$LED_5G_B/brightness" 2>/dev/null
            fi
        fi
    else
        echo none > "$LED_5G_B/trigger" 2>/dev/null
        echo 0 > "$LED_5G_B/brightness" 2>/dev/null
        echo 0 > "$LED_5G_Y/brightness" 2>/dev/null
    fi

    # 2. Dieu khien LED 4G
    if [ $has_4g -eq 1 ]; then
        if [ "$grade_4g" = "weak" ]; then
            echo none > "$LED_4G_B/trigger" 2>/dev/null
            echo 0 > "$LED_4G_B/brightness" 2>/dev/null
            echo 1 > "$LED_4G_Y/brightness" 2>/dev/null
        else
            echo 0 > "$LED_4G_Y/brightness" 2>/dev/null
            if [ -n "$cell_if" ]; then
                local cur_trig=$(cat "$LED_4G_B/trigger" 2>/dev/null)
                local cur_dev=$(cat "$LED_4G_B/device_name" 2>/dev/null)
                case "$cur_trig" in
                    *"[netdev]"*)
                        if [ "$cur_dev" != "$cell_if" ]; then
                            echo "$cell_if" > "$LED_4G_B/device_name" 2>/dev/null
                        fi
                        ;;
                    *)
                        echo netdev > "$LED_4G_B/trigger" 2>/dev/null
                        echo "$cell_if" > "$LED_4G_B/device_name" 2>/dev/null
                        echo 1 > "$LED_4G_B/link" 2>/dev/null
                        echo 1 > "$LED_4G_B/rx" 2>/dev/null
                        echo 1 > "$LED_4G_B/tx" 2>/dev/null
                        ;;
                esac
            else
                echo none > "$LED_4G_B/trigger" 2>/dev/null
                echo 1 > "$LED_4G_B/brightness" 2>/dev/null
            fi
        fi
    else
        echo none > "$LED_4G_B/trigger" 2>/dev/null
        echo 0 > "$LED_4G_B/brightness" 2>/dev/null
        echo 0 > "$LED_4G_Y/brightness" 2>/dev/null
    fi
    ) 9>/var/lock/wt_led.lock
}

if [ "$1" = "daemon" ]; then
    while true; do
        update_leds
        sleep 10
    done
else
    update_leds
fi
# [/VERIFIED-GOLDEN]
