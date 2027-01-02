#!/bin/sh
# [VERIFIED-GOLDEN: unified-ipq-mtk-kmod-master-v26g | 2026-12-19 | SINGLE SOURCE OF TRUTH ACROSS ALL 6 BRANCHES]
# Unified Master Kmod, Firmware & Userspace Standard for ALL Qualcomm IPQ/QualcommBE, MediaTek, Rockchip & x86 Routers
# Audited across all 6 branches (master, master-passwall, filogic-wed-25.12, qualcomm-nss-25.12, rockchip, qualcommbe-wifi7)
set -e

CFG="${1:-.config}"
MODE=""
STACK=""
SKIP_FG=0
EXCL_OUT=""
STRIP_WWAN=0
ALLOW_ALT_MODEM=0
LEAN_16M="${DOANDUY_LEAN_16M:-${LEAN_16M:-0}}"
shift 1 2>/dev/null || true
while [ $# -gt 0 ]; do
    case "$1" in
        --check) MODE="check" ;;
        --stack)
            shift 1
            STACK="${1:-}"
            [ "$STACK" = "lean_16m" ] && LEAN_16M=1
            ;;
        --lean-16m) LEAN_16M=1 ;;
        --skip-flash-guard) SKIP_FG=1 ;;
        --flash-guard-only) MODE="flash-guard-only" ;;
        --strip-wwan) STRIP_WWAN=1 ;;
        --allow-alt-modem) ALLOW_ALT_MODEM=1 ;;
        --exclusions-out)
            shift 1
            EXCL_OUT="${1:-}"
            ;;
        *)
            echo "Unknown option: $1" >&2
            exit 1
            ;;
    esac
    shift 1 2>/dev/null || break
done

# Auto-detect lean_16m mode when all enabled device profiles in $CFG are 16MB NOR (<16384 KiB)
if [ "$LEAN_16M" != "1" ] && [ -f "$CFG" ] && ! grep -Fxq 'CONFIG_TARGET_ALL_PROFILES=y' "$CFG"; then
    if python3 - "$CFG" << 'PY16M'
import os, re, sys
cfg = open(sys.argv[1], "r", encoding="utf-8", errors="replace").read()
devs = re.findall(r"^CONFIG_TARGET_DEVICE_[^=]+_DEVICE_([^=]+)=y$", cfg, re.M)
if not devs and not re.search(r"^CONFIG_TARGET_MULTI_PROFILE=y$", cfg, re.M):
    m_s = re.search(r'^CONFIG_TARGET_PROFILE="DEVICE_([^"]+)"$', cfg, re.M)
    if m_s:
        devs = [m_s.group(1)]
if not devs:
    sys.exit(1)
if all(d.endswith("-16m") for d in devs):
    sys.exit(0)
m_b = re.search(r'^CONFIG_TARGET_BOARD="([^"]+)"$', cfg, re.M)
board = m_b.group(1) if m_b else ""
if not board:
    for bm in re.finditer(r"^CONFIG_TARGET_([a-z0-9_-]+)=y$", cfg, re.M):
        if os.path.isdir(f"target/linux/{bm.group(1)}/image"):
            board = bm.group(1)
            break
idir = f"target/linux/{board}/image" if board else ""
if not idir or not os.path.isdir(idir):
    sys.exit(1)
blocks = {}
for fn in sorted(os.listdir(idir)):
    if fn == "Makefile" or fn.endswith(".mk"):
        txt = open(os.path.join(idir, fn), "r", encoding="utf-8", errors="replace").read()
        for m in re.finditer(r"define Device/([^\s\n]+)\n(.*?)\nendef", txt, re.S):
            blocks[m.group(1)] = m.group(2)
pre = re.compile(r"\$\((?:call\s+)?Device/([^),\s]+)")
def res(n, seen=frozenset()):
    if n in seen or n not in blocks: return ""
    b = blocks[n]
    ps = (["Default"] if n != "Default" and "Default" in blocks else []) + pre.findall(b)
    return "\n".join([res(p, seen | {n}) for p in ps] + [b])
for d in devs:
    msz = re.findall(r"^\s*IMAGE_SIZE\s*:=\s*(\d+)\s*([km]?)\s*$", res(d), re.M | re.I)
    if not msz:
        sys.exit(1)
    v, u = int(msz[-1][0]), msz[-1][1].lower()
    kb = v * 1024 if u == "m" else (v if u == "k" else v // 1024)
    if kb >= 16384:
        sys.exit(1)
sys.exit(0)
PY16M
    then
        LEAN_16M=1
    fi
fi

# Drop legacy modem selections and enforce explicit-stack mandatory kmods.
if [ "$MODE" = "check" ]; then
    [ -f "$CFG" ] || { echo "Missing config file for --check: $CFG" >&2; exit 1; }
    if [ -z "$STACK" ]; then
        echo "::error::--check requires explicit --stack <filogic|airoha_ppe|legacy_sw|lean|lean_16m|x86|rockchip|zte_npu|wed|mtk_hnat|nss|ppe>" >&2
        exit 1
    fi
    rc=0
    grep -iE '^CONFIG_PACKAGE_(qmodem([-_].*)?|luci-(app|i18n)-qmodem([-_].*)?|quectel[-_]cm([-_].*)?|modem[-_]scand|ubus[-_]at[-_]daemon|tom[-_]modem)=[ym]$' "$CFG" || rc=$?
    if [ "$rc" -eq 0 ]; then
        echo 'Legacy modem packages must be excluded from this build' >&2
        exit 1
    elif [ "$rc" -gt 1 ]; then
        echo "grep failed while checking $CFG (exit $rc)" >&2
        exit 1
    fi

    if grep -Eq '^CONFIG_PACKAGE_luci-(app|i18n)-turboacc(-vi)?=[ym]$' "$CFG"; then
        echo "::error::Generic luci-app-turboacc is forbidden; use hardware NSS/PPE/mtk_hnat drivers only" >&2
        exit 1
    fi

    if [ "$ALLOW_ALT_MODEM" != "1" ]; then
        if grep -Eq '^CONFIG_PACKAGE_(modemmanager|luci-proto-modemmanager|xmm-modem|luci-proto-xmm)=y$' "$CFG"; then
            echo "::error::Alternative modem manager packages must not be built-in (=y) without --allow-alt-modem" >&2
            exit 1
        fi
    fi

    if [ "$STRIP_WWAN" = "1" ]; then
        if grep -Eq '^CONFIG_PACKAGE_(luci-app-doanduy-modem|uqmi|umbim|atinout|sms-tool|picocom|comgt|comgt-ncm|comgt-directip|chat|wwan|usb-modeswitch|adb|adb-enablemodem|modemmanager|xmm-modem|luci-proto-(qmi|mbim|ncm|3g|modemmanager|xmm))=[ym]$' "$CFG"; then
            echo "::error::WWAN/dialer package(s) must be excluded under --strip-wwan" >&2
            exit 1
        fi
        req="kmod-usb-net kmod-nft-offload kmod-nf-flow"
    elif [ "$ALLOW_ALT_MODEM" = "1" ]; then
        req="kmod-usb-net kmod-usb-serial-option kmod-nft-offload kmod-nf-flow usb-modeswitch atinout sms-tool"
    else
        req="kmod-usb-net kmod-usb-net-qmi-wwan kmod-usb-net-cdc-mbim kmod-usb-net-cdc-ncm kmod-usb-net-huawei-cdc-ncm kmod-usb-serial-option kmod-nft-offload kmod-nf-flow usb-modeswitch uqmi umbim atinout"
    fi
    if [ "$LEAN_16M" != "1" ] && [ "$STACK" != "lean" ] && [ "$STACK" != "lean_16m" ] && [ "$STACK" != "airoha_ppe" ] && [ "$STACK" != "legacy_sw" ]; then
        req="$req usbutils"
    fi
    if [ "$STACK" != "ppe" ]; then
        req="$req bcp38 luci-app-bcp38"
    fi
    _wwan_pcie=""
    if [ "$STRIP_WWAN" != "1" ] && [ "$ALLOW_ALT_MODEM" != "1" ]; then
        _wwan_pcie="kmod-wwan kmod-mhi-bus kmod-mhi-pci-generic kmod-mhi-net kmod-mhi-wwan-ctrl kmod-mhi-wwan-mbim kmod-mtk-t7xx kmod-iosm kmod-usb-net-sierrawireless kmod-usb-serial-sierrawireless kmod-usb-serial-xr"
    fi
    case "$STACK" in
        lean|lean_16m|airoha_ppe|legacy_sw)
            req="$req bridger"
            ;;
        filogic)
            req="$req $_wwan_pcie bridger"
            ;;
        wed)
            req="$req $_wwan_pcie kmod-conninfra kmod-mt_wifi kmod-warp kmod-mediatek_hnat hnat-detect mtk-smp luci-app-turboacc-mtk mtwifi-cfg-ucode luci-app-mtwifi-cfg"
            ;;
        mtk_hnat)
            grep -Fxq 'CONFIG_PACKAGE_MEDIATEK_HNAT_NETSYS_V3=y' "$CFG" || { echo "::error::CONFIG_PACKAGE_MEDIATEK_HNAT_NETSYS_V3=y missing in mtk_hnat stack" >&2; exit 1; }
            req="$req $_wwan_pcie kmod-mediatek_hnat hnat-detect mtkhnat_util mtk-smp luci-app-turboacc-mtk kmod-mt7996e kmod-mt7990-firmware"
            ;;
        nss)
            grep -Fxq 'CONFIG_ATH11K_NSS_SUPPORT=y' "$CFG" || { echo "::error::CONFIG_ATH11K_NSS_SUPPORT=y missing in nss stack" >&2; exit 1; }
            grep -Eq '^CONFIG_PACKAGE_nss-firmware-ipq(50xx|60xx|807x)=y$' "$CFG" || { echo "::error::nss-firmware-ipq(50xx|60xx|807x)=y missing in nss stack" >&2; exit 1; }
            if ! grep -Fxq 'CONFIG_ATH11K_NSS_MESH_SUPPORT=y' "$CFG" && grep -Fxq 'CONFIG_PACKAGE_kmod-qca-nss-drv-wifi-meshmgr=y' "$CFG"; then
                echo "::error::kmod-qca-nss-drv-wifi-meshmgr=y enabled while ATH11K_NSS_MESH_SUPPORT is disabled" >&2
                exit 1
            fi
            req="$req $_wwan_pcie kmod-qca-nss-dp kmod-qca-nss-drv kmod-qca-nss-ecm kmod-qca-nss-crypto kmod-nss-ifb sqm-scripts-nss"
            ;;
        ppe)
            req="$req $_wwan_pcie kmod-qcom-ppe wpad-mbedtls"
            ;;
        x86)
            req="$req $_wwan_pcie irqbalance"
            ;;
        rockchip)
            req="$req $_wwan_pcie"
            ;;
        zte_npu)
            if [ -d package/kernel/nnp ]; then
                npu_req="kmod-nnp nnp-firmware"
            else
                npu_req="kmod-zte-npu kmod-zte-fnoffload"
            fi
            req="$req firewall4 $_wwan_pcie $npu_req zte-core"
            if grep -Fxq 'CONFIG_PACKAGE_firewall=y' "$CFG"; then
                echo "::error::Legacy firewall (fw3) conflicts with firewall4 on stack=$STACK!" >&2
                exit 1
            fi
            ;;
        *)
            echo "::error::Unknown --stack value: $STACK" >&2
            exit 1
            ;;
    esac

    missing=""
    for pkg in $req; do
        if ! grep -Fxq "CONFIG_PACKAGE_${pkg}=y" "$CFG"; then
            missing="$missing $pkg"
        fi
    done
    if [ -n "$missing" ]; then
        echo "::error::Required package(s) missing after make defconfig (stack=$STACK):$missing" >&2
        exit 1
    fi
    if [ "$STRIP_WWAN" != "1" ] && [ "$ALLOW_ALT_MODEM" != "1" ]; then
        missing_m=""
        for mp in xmm-modem luci-proto-xmm luci-proto-3g comgt-directip modemmanager luci-proto-modemmanager; do
            grep -Eq "^CONFIG_PACKAGE_${mp}=[ym]$" "$CFG" || missing_m="$missing_m $mp"
        done
        if [ -n "$missing_m" ]; then
            echo "::error::WWAN ImageBuilder =m pool package(s) missing after make defconfig (stack=$STACK):$missing_m" >&2
            exit 1
        fi
    fi
    exit 0
fi
[ -f "$CFG" ] || { echo "Missing config file: $CFG" >&2; exit 1; }
if [ "$MODE" != "flash-guard-only" ]; then
sed -i -E '/^(# )?CONFIG_PACKAGE_(qmodem([-_].*)?|luci-(app|i18n)-qmodem([-_].*)?|quectel[-_]cm([-_].*)?|modem[-_]scand|ubus[-_]at[-_]daemon|tom[-_]modem|luci-app-turboacc|luci-i18n-turboacc-vi)(=| is not set)/Id' "$CFG"

if grep -q '^CONFIG_TARGET_ramips_mt7621=y$' "$CFG"; then
  cat << 'EOF' >> "$CFG"
# ==============================================================================
# [A-MT7621] LEAN RAMIPS MT7621 HARDWARE, PPE OFFLOAD & USB 4G/5G MODEM STANDARD
# (Omits PCIe MHI/T7xx/QRTR/NTFS3/batman-adv/vxlan/adb bloat to protect 128-512MB RAM & 4MB Kernel)
# ==============================================================================
CONFIG_PACKAGE_kmod-usb2=y
CONFIG_PACKAGE_kmod-usb3=y
CONFIG_PACKAGE_kmod-usb-hid=y
CONFIG_PACKAGE_kmod-usb-ledtrig-usbport=y
CONFIG_PACKAGE_usb-modeswitch=y
CONFIG_PACKAGE_kmod-usb-net=y
CONFIG_PACKAGE_kmod-usb-net-qmi-wwan=y
CONFIG_PACKAGE_kmod-usb-net-cdc-mbim=y
CONFIG_PACKAGE_kmod-usb-net-cdc-ncm=y
CONFIG_PACKAGE_kmod-usb-net-huawei-cdc-ncm=y
CONFIG_PACKAGE_kmod-usb-net-cdc-ether=y
CONFIG_PACKAGE_kmod-usb-net-rndis=y
CONFIG_PACKAGE_kmod-usb-net-ipheth=y
CONFIG_PACKAGE_usbmuxd=y
CONFIG_PACKAGE_kmod-usb-net-rtl8152=y
CONFIG_PACKAGE_kmod-usb-serial-option=y
CONFIG_PACKAGE_kmod-usb-serial-wwan=y
CONFIG_PACKAGE_kmod-usb-serial-cp210x=y
CONFIG_PACKAGE_kmod-usb-serial-ch341=y
CONFIG_PACKAGE_kmod-usb-serial-ftdi=y
CONFIG_PACKAGE_kmod-usb-serial-pl2303=y
CONFIG_PACKAGE_kmod-usb-acm=y
CONFIG_PACKAGE_kmod-usb-wdm=y
CONFIG_PACKAGE_kmod-usb-storage=y
CONFIG_PACKAGE_kmod-usb-storage-uas=y
CONFIG_PACKAGE_kmod-fs-ext4=y
CONFIG_PACKAGE_kmod-fs-exfat=y
CONFIG_PACKAGE_kmod-fs-vfat=y
CONFIG_PACKAGE_kmod-fs-f2fs=y
CONFIG_PACKAGE_kmod-zram=y
CONFIG_PACKAGE_zram-swap=y
CONFIG_PACKAGE_block-mount=y
CONFIG_PACKAGE_e2fsprogs=y
CONFIG_PACKAGE_mkf2fs=y
CONFIG_PACKAGE_f2fsck=y
CONFIG_PACKAGE_kmod-gpio-button-hotplug=y
CONFIG_PACKAGE_kmod-input-core=y
CONFIG_PACKAGE_kmod-input-evdev=y
CONFIG_PACKAGE_kmod-leds-gpio=y
CONFIG_PACKAGE_kmod-crypto-hw-eip93=y
CONFIG_PACKAGE_kmod-nft-offload=y
CONFIG_PACKAGE_kmod-nf-flow=y
CONFIG_PACKAGE_kmod-nft-compat=y
CONFIG_PACKAGE_kmod-nft-fullcone=y
CONFIG_PACKAGE_kmod-nft-socket=y
CONFIG_PACKAGE_kmod-nft-tproxy=y
CONFIG_PACKAGE_kmod-tcp-bbr=y
CONFIG_PACKAGE_kmod-ifb=y
CONFIG_PACKAGE_kmod-sched-cake=y
CONFIG_PACKAGE_kmod-ppp=y
CONFIG_PACKAGE_kmod-pppoe=y
CONFIG_PACKAGE_kmod-wireguard=y
CONFIG_PACKAGE_kmod-tun=y
CONFIG_PACKAGE_iwinfo=y
CONFIG_PACKAGE_bridger=y
# CONFIG_PACKAGE_luci-app-turboacc is not set
# CONFIG_PACKAGE_luci-i18n-turboacc-vi is not set
CONFIG_PACKAGE_atinout=y
CONFIG_PACKAGE_bcp38=y
CONFIG_PACKAGE_luci-app-bcp38=y
CONFIG_PACKAGE_umbim=y
CONFIG_PACKAGE_uqmi=y
CONFIG_PACKAGE_sms-tool=y
CONFIG_PACKAGE_picocom=y
CONFIG_PACKAGE_comgt=y
CONFIG_PACKAGE_comgt-ncm=y
CONFIG_PACKAGE_chat=y
CONFIG_PACKAGE_wwan=y
CONFIG_PACKAGE_luci-proto-qmi=y
CONFIG_PACKAGE_luci-proto-mbim=y
CONFIG_PACKAGE_luci-proto-ncm=y
CONFIG_PACKAGE_luci-proto-wireguard=y
CONFIG_PACKAGE_wireguard-tools=y
CONFIG_PACKAGE_iw=y
CONFIG_PACKAGE_wireless-regdb=y
CONFIG_PACKAGE_coreutils-timeout=y
CONFIG_PACKAGE_coreutils-base64=y
CONFIG_PACKAGE_coreutils-nohup=y
CONFIG_PACKAGE_coreutils-sort=y
CONFIG_PACKAGE_coreutils-stat=y
CONFIG_PACKAGE_flock=y
CONFIG_PACKAGE_conntrack=y
CONFIG_PACKAGE_curl=y
CONFIG_PACKAGE_wget-ssl=y
CONFIG_PACKAGE_jq=y
CONFIG_PACKAGE_xxd=y
CONFIG_PACKAGE_socat=y
# CONFIG_PACKAGE_etherwake is not set
# CONFIG_PACKAGE_luci-app-wol is not set
# CONFIG_PACKAGE_luci-i18n-wol-vi is not set
CONFIG_PACKAGE_zoneinfo-core=y
CONFIG_PACKAGE_zoneinfo-asia=y
# CONFIG_PACKAGE_autocore is not set
CONFIG_PACKAGE_ttyd=y
CONFIG_PACKAGE_luci-app-ttyd=y
CONFIG_PACKAGE_luci-compat=y
CONFIG_PACKAGE_luci-lua-runtime=y
CONFIG_PACKAGE_ucode-mod-lua=y
# CONFIG_LUCI_LANG_zh_Hans is not set
# CONFIG_LUCI_LANG_zh_Hant is not set
# CONFIG_PACKAGE_default-settings-chn is not set
CONFIG_PACKAGE_default-settings=y
CONFIG_LUCI_LANG_vi=y
CONFIG_PACKAGE_luci-i18n-base-vi=y
CONFIG_PACKAGE_luci-i18n-firewall-vi=y
CONFIG_PACKAGE_luci-i18n-package-manager-vi=y
CONFIG_PACKAGE_luci-i18n-argon-config-vi=y
CONFIG_PACKAGE_luci-i18n-ttyd-vi=y
CONFIG_PACKAGE_htop=y
CONFIG_PACKAGE_iperf3=y
CONFIG_PACKAGE_ethtool=y
CONFIG_PACKAGE_nano=y
CONFIG_VERSIONOPT=y
CONFIG_PACKAGE_kmod-gre=y
CONFIG_PACKAGE_kmod-gre6=y
CONFIG_PACKAGE_kmod-vxlan=y
CONFIG_PACKAGE_kmod-nft-bridge=y
CONFIG_PACKAGE_kmod-br-netfilter=y
CONFIG_PACKAGE_tc-tiny=y
CONFIG_PACKAGE_ip-bridge=y
CONFIG_PACKAGE_iputils-arping=y
CONFIG_PACKAGE_coreutils-stty=y
CONFIG_PACKAGE_usign=y
CONFIG_VERSION_DIST="Doanduy"
EOF
elif grep -q '^CONFIG_TARGET_ipq40xx=y$' "$CFG"; then
  sed -i '/^CONFIG_KERNEL_XZ=/d; /^CONFIG_KERNEL_GZIP=/d; /^CONFIG_KERNEL_KALLSYMS=/d; /^CONFIG_KERNEL_DEBUG_INFO/d' "$CFG"
  cat << 'EOF' >> "$CFG"
# ==============================================================================
# [A-IPQ40XX] LEAN QUALCOMM IPQ40xx (P&W R619AC) USB 4G/5G MODEM & LUCI VI STANDARD
# (Omits PCIe MHI/T7xx/QRTR/NTFS3/batman-adv/vxlan/adb bloat to preserve flash & RAM headroom)
# ==============================================================================
CONFIG_KERNEL_XZ=y
# CONFIG_KERNEL_GZIP is not set
# CONFIG_KERNEL_KALLSYMS is not set
# CONFIG_KERNEL_DEBUG_INFO is not set
# CONFIG_KERNEL_DEBUG_INFO_BTF is not set
# CONFIG_KERNEL_DEBUG_INFO_REDUCED is not set
CONFIG_PACKAGE_kmod-usb2=y
CONFIG_PACKAGE_kmod-usb3=y
CONFIG_PACKAGE_kmod-usb-dwc3=y
CONFIG_PACKAGE_kmod-usb-dwc3-qcom=y
CONFIG_PACKAGE_kmod-usb-hid=y
CONFIG_PACKAGE_kmod-usb-ledtrig-usbport=y
CONFIG_PACKAGE_usb-modeswitch=y
CONFIG_PACKAGE_kmod-usb-net=y
CONFIG_PACKAGE_kmod-usb-net-qmi-wwan=y
CONFIG_PACKAGE_kmod-usb-net-cdc-mbim=y
CONFIG_PACKAGE_kmod-usb-net-cdc-ncm=y
CONFIG_PACKAGE_kmod-usb-net-huawei-cdc-ncm=y
CONFIG_PACKAGE_kmod-usb-net-cdc-ether=y
CONFIG_PACKAGE_kmod-usb-net-rndis=y
CONFIG_PACKAGE_kmod-usb-net-ipheth=y
CONFIG_PACKAGE_kmod-usb-net-rtl8152=y
CONFIG_PACKAGE_kmod-usb-serial-option=y
CONFIG_PACKAGE_kmod-usb-serial-wwan=y
CONFIG_PACKAGE_kmod-usb-serial-qualcomm=y
CONFIG_PACKAGE_kmod-usb-serial-cp210x=y
CONFIG_PACKAGE_kmod-usb-serial-ch341=y
CONFIG_PACKAGE_kmod-usb-serial-ftdi=y
CONFIG_PACKAGE_kmod-usb-serial-pl2303=y
CONFIG_PACKAGE_kmod-usb-acm=y
CONFIG_PACKAGE_kmod-usb-wdm=y
CONFIG_PACKAGE_kmod-usb-storage=y
CONFIG_PACKAGE_kmod-usb-storage-uas=y
CONFIG_PACKAGE_kmod-fs-ext4=y
CONFIG_PACKAGE_kmod-fs-exfat=y
CONFIG_PACKAGE_kmod-fs-vfat=y
CONFIG_PACKAGE_kmod-fs-f2fs=y
CONFIG_PACKAGE_kmod-zram=y
CONFIG_PACKAGE_zram-swap=y
CONFIG_PACKAGE_block-mount=y
CONFIG_PACKAGE_e2fsprogs=y
CONFIG_PACKAGE_mkf2fs=y
CONFIG_PACKAGE_f2fsck=y
CONFIG_PACKAGE_kmod-gpio-button-hotplug=y
CONFIG_PACKAGE_kmod-input-core=y
CONFIG_PACKAGE_kmod-input-evdev=y
CONFIG_PACKAGE_kmod-leds-gpio=y
CONFIG_PACKAGE_kmod-nft-offload=y
CONFIG_PACKAGE_kmod-nf-flow=y
CONFIG_PACKAGE_kmod-nft-compat=y
CONFIG_PACKAGE_kmod-nft-fullcone=y
CONFIG_PACKAGE_kmod-nft-socket=y
CONFIG_PACKAGE_kmod-nft-tproxy=y
CONFIG_PACKAGE_kmod-tcp-bbr=y
CONFIG_PACKAGE_kmod-ifb=y
CONFIG_PACKAGE_kmod-sched-cake=y
CONFIG_PACKAGE_kmod-ppp=y
CONFIG_PACKAGE_kmod-pppoe=y
CONFIG_PACKAGE_kmod-wireguard=y
CONFIG_PACKAGE_kmod-tun=y
CONFIG_PACKAGE_iwinfo=y
CONFIG_PACKAGE_bridger=y
# CONFIG_PACKAGE_luci-app-turboacc is not set
# CONFIG_PACKAGE_luci-i18n-turboacc-vi is not set
CONFIG_PACKAGE_atinout=y
CONFIG_PACKAGE_bcp38=y
CONFIG_PACKAGE_luci-app-bcp38=y
CONFIG_PACKAGE_umbim=y
CONFIG_PACKAGE_uqmi=y
CONFIG_PACKAGE_sms-tool=y
CONFIG_PACKAGE_picocom=y
CONFIG_PACKAGE_comgt=y
CONFIG_PACKAGE_comgt-ncm=y
CONFIG_PACKAGE_chat=y
CONFIG_PACKAGE_wwan=y
CONFIG_PACKAGE_luci-proto-qmi=y
CONFIG_PACKAGE_luci-proto-mbim=y
CONFIG_PACKAGE_luci-proto-ncm=y
CONFIG_PACKAGE_luci-proto-wireguard=y
CONFIG_PACKAGE_wireguard-tools=y
CONFIG_PACKAGE_iw=y
CONFIG_PACKAGE_wireless-regdb=y
CONFIG_PACKAGE_coreutils-timeout=y
CONFIG_PACKAGE_coreutils-base64=y
CONFIG_PACKAGE_coreutils-nohup=y
CONFIG_PACKAGE_coreutils-sort=y
CONFIG_PACKAGE_coreutils-stat=y
CONFIG_PACKAGE_flock=y
CONFIG_PACKAGE_conntrack=y
CONFIG_PACKAGE_curl=y
CONFIG_PACKAGE_wget-ssl=y
CONFIG_PACKAGE_jq=y
CONFIG_PACKAGE_xxd=y
CONFIG_PACKAGE_socat=y
# CONFIG_PACKAGE_etherwake is not set
# CONFIG_PACKAGE_luci-app-wol is not set
# CONFIG_PACKAGE_luci-i18n-wol-vi is not set
CONFIG_PACKAGE_zoneinfo-core=y
CONFIG_PACKAGE_zoneinfo-asia=y
CONFIG_PACKAGE_autocore=y
CONFIG_PACKAGE_ttyd=y
CONFIG_PACKAGE_luci-app-ttyd=y
CONFIG_PACKAGE_luci-compat=y
CONFIG_PACKAGE_luci-lua-runtime=y
CONFIG_PACKAGE_ucode-mod-lua=y
# CONFIG_LUCI_LANG_zh_Hans is not set
# CONFIG_LUCI_LANG_zh_Hant is not set
# CONFIG_PACKAGE_default-settings-chn is not set
CONFIG_PACKAGE_default-settings=y
CONFIG_LUCI_LANG_vi=y
CONFIG_PACKAGE_luci-i18n-base-vi=y
CONFIG_PACKAGE_luci-i18n-firewall-vi=y
CONFIG_PACKAGE_luci-i18n-package-manager-vi=y
CONFIG_PACKAGE_luci-i18n-argon-config-vi=y
CONFIG_PACKAGE_luci-i18n-ttyd-vi=y
CONFIG_PACKAGE_htop=y
CONFIG_PACKAGE_iperf3=y
CONFIG_PACKAGE_ethtool=y
CONFIG_PACKAGE_nano=y
CONFIG_VERSIONOPT=y
CONFIG_PACKAGE_kmod-gre=y
CONFIG_PACKAGE_kmod-gre6=y
CONFIG_PACKAGE_kmod-vxlan=y
CONFIG_PACKAGE_kmod-nft-bridge=y
CONFIG_PACKAGE_kmod-br-netfilter=y
CONFIG_PACKAGE_tc-tiny=y
CONFIG_PACKAGE_ip-bridge=y
CONFIG_PACKAGE_iputils-arping=y
CONFIG_PACKAGE_coreutils-stty=y
CONFIG_PACKAGE_usign=y
CONFIG_VERSION_DIST="Doanduy"
EOF
else
cat << 'EOF' >> "$CFG"
# ==============================================================================
# [A] COMMON MANDATORY KMODS & TOOLS (SHARED 1:1 ACROSS ALL IPQ & MTK ROUTERS)
# ==============================================================================

# --- 1. USB Host Controllers, Hub, HID & Modeswitch ---
CONFIG_PACKAGE_kmod-usb2=y
CONFIG_PACKAGE_kmod-usb3=y
CONFIG_PACKAGE_kmod-usb-ehci=y
CONFIG_PACKAGE_kmod-usb-ohci=y
CONFIG_PACKAGE_kmod-usb-uhci=y
CONFIG_PACKAGE_kmod-usb-dwc2=y
CONFIG_PACKAGE_kmod-usb-dwc3=y
CONFIG_PACKAGE_kmod-usb-roles=y
CONFIG_PACKAGE_kmod-usb-hid=y
CONFIG_PACKAGE_kmod-usb-ledtrig-usbport=y
CONFIG_PACKAGE_usb-modeswitch=y

# --- 2. PCIe 5G Modem (MHI Bus/Net/AT-QMI-Ctrl/MBIM, MediaTek T7xx, QRTR & RMNET) ---
CONFIG_PACKAGE_kmod-wwan=y
CONFIG_PACKAGE_kmod-mhi-bus=y
CONFIG_PACKAGE_kmod-mhi-pci-generic=y
CONFIG_PACKAGE_kmod-mhi-net=y
CONFIG_PACKAGE_kmod-mhi-wwan-ctrl=y
CONFIG_PACKAGE_kmod-mhi-wwan-mbim=y
CONFIG_PACKAGE_kmod-mtk-t7xx=y
CONFIG_PACKAGE_kmod-qrtr=y
CONFIG_PACKAGE_kmod-qrtr-mhi=y
CONFIG_PACKAGE_kmod-qrtr-tun=y
CONFIG_PACKAGE_kmod-rmnet=y
CONFIG_PACKAGE_pciutils=y

# --- 3. USB 4G/5G Modem, USB-to-LAN & iPhone/Android Tethering ---
CONFIG_PACKAGE_kmod-usb-net=y
CONFIG_PACKAGE_kmod-usb-net-qmi-wwan=y
CONFIG_PACKAGE_kmod-usb-net-cdc-mbim=y
CONFIG_PACKAGE_kmod-usb-net-cdc-ncm=y
CONFIG_PACKAGE_kmod-usb-net-huawei-cdc-ncm=y
CONFIG_PACKAGE_kmod-usb-net-cdc-ether=y
CONFIG_PACKAGE_kmod-usb-net-cdc-eem=y
CONFIG_PACKAGE_kmod-usb-net-cdc-subset=y
CONFIG_PACKAGE_kmod-usb-net-rndis=y
CONFIG_PACKAGE_kmod-usb-net-sierrawireless=y
CONFIG_PACKAGE_kmod-usb-net-hso=y
CONFIG_PACKAGE_kmod-usb-net-kalmia=y
CONFIG_PACKAGE_kmod-usb-net-ipheth=y
CONFIG_PACKAGE_kmod-usb-net-rtl8152=y
CONFIG_PACKAGE_kmod-usb-net-rtl8150=y
CONFIG_PACKAGE_kmod-usb-net-asix=y
CONFIG_PACKAGE_kmod-usb-net-asix-ax88179=y
CONFIG_PACKAGE_kmod-usb-net-aqc111=y
CONFIG_PACKAGE_kmod-usb-net-lan78xx=y
CONFIG_PACKAGE_kmod-usb-net-smsc75xx=y
CONFIG_PACKAGE_kmod-usb-net-smsc95xx=y
CONFIG_PACKAGE_kmod-usb-net-dm9601-ether=y
CONFIG_PACKAGE_kmod-usb-net-sr9700=y
CONFIG_PACKAGE_kmod-usb-net-mcs7830=y
CONFIG_PACKAGE_kmod-usb-net-pegasus=y
CONFIG_PACKAGE_kmod-usb-net-kaweth=y
CONFIG_PACKAGE_kmod-usb-net-pl=y
CONFIG_PACKAGE_kmod-phy-aquantia=y

# --- 4. USB Serial / AT / UART Debug ---
CONFIG_PACKAGE_kmod-usb-serial-option=y
CONFIG_PACKAGE_kmod-usb-serial-wwan=y
CONFIG_PACKAGE_kmod-usb-serial-qualcomm=y
CONFIG_PACKAGE_kmod-usb-serial-sierrawireless=y
CONFIG_PACKAGE_kmod-usb-serial-simple=y
CONFIG_PACKAGE_kmod-usb-serial-ti-usb=y
CONFIG_PACKAGE_kmod-usb-serial-cp210x=y
CONFIG_PACKAGE_kmod-usb-serial-ch341=y
CONFIG_PACKAGE_kmod-usb-serial-ch348=y
CONFIG_PACKAGE_kmod-usb-serial-ftdi=y
CONFIG_PACKAGE_kmod-usb-serial-pl2303=y
CONFIG_PACKAGE_kmod-usb-acm=y
CONFIG_PACKAGE_kmod-usb-wdm=y

# --- 5. Storage, Filesystems (/overlay F2FS + USB/NVMe), ZRAM & Crash Recovery ---
CONFIG_PACKAGE_kmod-usb-storage=y
CONFIG_PACKAGE_kmod-usb-storage-uas=y
CONFIG_PACKAGE_kmod-usb-storage-extras=y
CONFIG_PACKAGE_kmod-fs-ext4=y
CONFIG_PACKAGE_kmod-fs-exfat=y
CONFIG_PACKAGE_kmod-fs-ntfs3=y
CONFIG_PACKAGE_kmod-fs-vfat=y
CONFIG_PACKAGE_kmod-fs-f2fs=y
CONFIG_PACKAGE_kmod-fs-autofs4=y
CONFIG_PACKAGE_kmod-zram=y
CONFIG_PACKAGE_zram-swap=y
CONFIG_PACKAGE_kmod-ramoops=y
CONFIG_PACKAGE_kmod-pstore=y
CONFIG_PACKAGE_block-mount=y
CONFIG_PACKAGE_e2fsprogs=y
CONFIG_PACKAGE_mkf2fs=y
CONFIG_PACKAGE_f2fsck=y
CONFIG_PACKAGE_losetup=y
CONFIG_PACKAGE_uboot-envtools=y

# --- 6. Router Buttons (Reset/WPS/Mesh), LEDs, Thermal, Fan & I2C Hardware ---
CONFIG_PACKAGE_kmod-gpio-button-hotplug=y
CONFIG_PACKAGE_kmod-input-core=y
CONFIG_PACKAGE_kmod-input-evdev=y
CONFIG_PACKAGE_kmod-leds-gpio=y
CONFIG_PACKAGE_kmod-leds-pwm=y
CONFIG_PACKAGE_kmod-thermal=y
CONFIG_PACKAGE_kmod-hwmon-core=y
CONFIG_PACKAGE_kmod-hwmon-pwmfan=y
CONFIG_PACKAGE_kmod-hwmon-gpiofan=y
CONFIG_PACKAGE_kmod-i2c-core=y
CONFIG_PACKAGE_kmod-i2c-gpio=y
CONFIG_PACKAGE_kmod-eeprom-at24=y

# --- 7. Crypto, Flow Offload, Netfilter, TTL/HL Anti-Throttling, QoS & VPN/WAN Tunnels ---
CONFIG_PACKAGE_kmod-crypto-aead=y
CONFIG_PACKAGE_kmod-crypto-arc4=y
CONFIG_PACKAGE_kmod-crypto-authenc=y
CONFIG_PACKAGE_kmod-crypto-ccm=y
CONFIG_PACKAGE_kmod-crypto-cmac=y
CONFIG_PACKAGE_kmod-crypto-crc32c=y
CONFIG_PACKAGE_kmod-crypto-ctr=y
CONFIG_PACKAGE_kmod-crypto-des=y
CONFIG_PACKAGE_kmod-crypto-ecb=y
CONFIG_PACKAGE_kmod-crypto-gcm=y
CONFIG_PACKAGE_kmod-crypto-gf128=y
CONFIG_PACKAGE_kmod-crypto-ghash=y
CONFIG_PACKAGE_kmod-crypto-hmac=y
CONFIG_PACKAGE_kmod-crypto-manager=y
CONFIG_PACKAGE_kmod-crypto-md4=y
CONFIG_PACKAGE_kmod-crypto-md5=y
CONFIG_PACKAGE_kmod-crypto-michael-mic=y
CONFIG_PACKAGE_kmod-crypto-null=y
CONFIG_PACKAGE_kmod-crypto-rng=y
CONFIG_PACKAGE_kmod-crypto-seqiv=y
CONFIG_PACKAGE_kmod-crypto-sha1=y
CONFIG_PACKAGE_kmod-crypto-sha256=y
CONFIG_PACKAGE_kmod-crypto-sha512=y
CONFIG_PACKAGE_kmod-crypto-user=y
CONFIG_PACKAGE_kmod-nft-offload=y
CONFIG_PACKAGE_kmod-nf-flow=y
CONFIG_PACKAGE_kmod-nft-compat=y
CONFIG_PACKAGE_kmod-nft-fullcone=y
CONFIG_PACKAGE_kmod-nft-socket=y
CONFIG_PACKAGE_kmod-nft-tproxy=y
CONFIG_PACKAGE_kmod-nft-connlimit=y
CONFIG_PACKAGE_kmod-nf-conntrack-netlink=y
CONFIG_PACKAGE_kmod-nf-conncount=y
CONFIG_PACKAGE_kmod-nf-nathelper=y
CONFIG_PACKAGE_kmod-nf-nathelper-extra=y
CONFIG_PACKAGE_kmod-inet-diag=y
CONFIG_PACKAGE_kmod-netlink-diag=y
CONFIG_PACKAGE_kmod-ipt-ipopt=y
CONFIG_PACKAGE_iptables-nft=y
CONFIG_PACKAGE_ip6tables-nft=y
CONFIG_PACKAGE_iptables-mod-ipopt=y
CONFIG_PACKAGE_kmod-tcp-bbr=y
CONFIG_PACKAGE_kmod-ifb=y
CONFIG_PACKAGE_kmod-sched-cake=y
CONFIG_PACKAGE_kmod-sched-flower=y
CONFIG_PACKAGE_kmod-sched-act-vlan=y
CONFIG_PACKAGE_kmod-sched-bpf=y
CONFIG_PACKAGE_kmod-crypto-blake2b=y
CONFIG_PACKAGE_kmod-crypto-xxhash=y
CONFIG_PACKAGE_kmod-lib-xxhash=y
CONFIG_PACKAGE_kmod-lib-zstd=y
CONFIG_PACKAGE_kmod-ppp=y
CONFIG_PACKAGE_kmod-pppoe=y
CONFIG_PACKAGE_kmod-pppol2tp=y
CONFIG_PACKAGE_kmod-l2tp=y
CONFIG_PACKAGE_kmod-pptp=y
CONFIG_PACKAGE_kmod-mppe=y
CONFIG_PACKAGE_kmod-gre=y
CONFIG_PACKAGE_kmod-gre6=y
CONFIG_PACKAGE_kmod-sit=y
CONFIG_PACKAGE_kmod-ip6-tunnel=y
CONFIG_PACKAGE_kmod-ipip=y
CONFIG_PACKAGE_kmod-nat46=y
CONFIG_PACKAGE_464xlat=y
CONFIG_PACKAGE_kmod-dummy=y
CONFIG_PACKAGE_kmod-wireguard=y
CONFIG_PACKAGE_kmod-tun=y
CONFIG_PACKAGE_kmod-veth=y
CONFIG_PACKAGE_kmod-vxlan=y
CONFIG_PACKAGE_kmod-bonding=y
CONFIG_PACKAGE_kmod-macvlan=y
CONFIG_PACKAGE_kmod-usb-serial-xr=y
CONFIG_PACKAGE_kmod-usb-printer=y
CONFIG_PACKAGE_kmod-usbmon=y

# --- 8. DoanDuy 5G (uqmi + umbim + atinout), Auto-Mesh Tools & LuCI VI ---
CONFIG_PACKAGE_bcp38=y
CONFIG_PACKAGE_luci-app-bcp38=y
CONFIG_PACKAGE_luci-proto-wireguard=y
CONFIG_PACKAGE_wireguard-tools=y
CONFIG_PACKAGE_iw=y
CONFIG_PACKAGE_wireless-regdb=y
CONFIG_PACKAGE_coreutils-timeout=y
CONFIG_PACKAGE_coreutils-base64=y
CONFIG_PACKAGE_coreutils-nohup=y
CONFIG_PACKAGE_coreutils-sort=y
CONFIG_PACKAGE_coreutils-stat=y
CONFIG_PACKAGE_flock=y
CONFIG_PACKAGE_conntrack=y
CONFIG_PACKAGE_curl=y
CONFIG_PACKAGE_wget-ssl=y
CONFIG_PACKAGE_jq=y
CONFIG_PACKAGE_xxd=y
CONFIG_PACKAGE_socat=y
# CONFIG_PACKAGE_etherwake is not set
# CONFIG_PACKAGE_luci-app-wol is not set
# CONFIG_PACKAGE_luci-i18n-wol-vi is not set
CONFIG_PACKAGE_zoneinfo-core=y
CONFIG_PACKAGE_zoneinfo-asia=y
CONFIG_PACKAGE_autocore=y
CONFIG_PACKAGE_ttyd=y
CONFIG_PACKAGE_luci-app-ttyd=y
CONFIG_PACKAGE_luci-compat=y
CONFIG_PACKAGE_luci-lua-runtime=y
CONFIG_PACKAGE_ucode-mod-lua=y
# CONFIG_LUCI_LANG_zh_Hans is not set
# CONFIG_LUCI_LANG_zh_Hant is not set
# CONFIG_PACKAGE_default-settings-chn is not set
CONFIG_PACKAGE_default-settings=y
CONFIG_LUCI_LANG_vi=y
CONFIG_PACKAGE_luci-i18n-base-vi=y
CONFIG_PACKAGE_luci-i18n-firewall-vi=y
CONFIG_PACKAGE_luci-i18n-package-manager-vi=y
CONFIG_PACKAGE_luci-i18n-argon-config-vi=y
CONFIG_PACKAGE_luci-i18n-ttyd-vi=y
CONFIG_PACKAGE_htop=y
CONFIG_PACKAGE_iperf3=y
CONFIG_PACKAGE_ethtool=y
CONFIG_PACKAGE_nano=y
CONFIG_VERSIONOPT=y
CONFIG_PACKAGE_kmod-nft-bridge=y
CONFIG_PACKAGE_kmod-br-netfilter=y
CONFIG_PACKAGE_tc-tiny=y
CONFIG_PACKAGE_ip-bridge=y
CONFIG_PACKAGE_iputils-arping=y
CONFIG_PACKAGE_coreutils-stty=y
CONFIG_PACKAGE_usign=y
CONFIG_VERSION_DIST="Doanduy"
EOF
  if grep -qE '^CONFIG_TARGET_(x86_64|rockchip|mediatek_filogic|mediatek_mt7622|qualcommax|qualcommbe|zte)=y$' "$CFG"; then
    echo "CONFIG_PACKAGE_kmod-iosm=y" >> "$CFG"
  fi
  if grep -q '^define KernelPackage/nf-conntrack6$' package/kernel/linux/modules/netfilter.mk 2>/dev/null; then
    echo "CONFIG_PACKAGE_kmod-nf-conntrack6=y" >> "$CFG"
  fi
fi

# Enable usbutils (`lsusb` CLI) on modern >=32MB targets, keeping ramips/ipq40xx (which mix 16MB NOR wg3526-16m / 64M r619ac) lean
sed -i '/^CONFIG_PACKAGE_usbutils=/d; /^# CONFIG_PACKAGE_usbutils is not set$/d' "$CFG"
if [ "$LEAN_16M" = "1" ] || [ "$STACK" = "lean" ] || [ "$STACK" = "lean_16m" ] || grep -qE '^CONFIG_TARGET_(ramips|ipq40xx)=y$' "$CFG"; then
  echo "# CONFIG_PACKAGE_usbutils is not set" >> "$CFG"
else
  echo "CONFIG_PACKAGE_usbutils=y" >> "$CFG"
fi

# Enable SMP IRQ balancer on multi-core x86 soft-routers
if grep -q '^CONFIG_TARGET_x86=y$' "$CFG"; then
  echo "CONFIG_PACKAGE_irqbalance=y" >> "$CFG"
fi

# Ensure iproute2 (`ip rule` / `ip route table`) is present for Multi-WAN on all targets (avoid duplicating ip-full on PassWall builds)
if grep -qE '^CONFIG_PACKAGE_(ip-full|luci-app-passwall2?)=[ym]$' "$CFG"; then
  sed -i '/^CONFIG_PACKAGE_ip-tiny=/d' "$CFG"
  echo "CONFIG_PACKAGE_ip-full=y" >> "$CFG"
  echo "# CONFIG_PACKAGE_ip-tiny is not set" >> "$CFG"
else
  echo "CONFIG_PACKAGE_ip-tiny=y" >> "$CFG"
fi

# Enable lightweight SFTP server for WinSCP/MobaXterm file management on spacious-flash targets
if grep -qE '^CONFIG_TARGET_(qualcommax|qualcommbe|mediatek_mt7622|rockchip|x86|zte)=y$' "$CFG"; then
  echo "CONFIG_PACKAGE_openssh-sftp-server=y" >> "$CFG"
fi

# PassWall extra legacy iptables TProxy kmod if available
if grep -q '^CONFIG_PACKAGE_luci-app-passwall=y$' "$CFG"; then
  echo "CONFIG_PACKAGE_kmod-ipt-tproxy=y" >> "$CFG"
fi

# PassWall 2 pure Nftables transparent proxy kmods (fw4 native)
if grep -q '^CONFIG_PACKAGE_luci-app-passwall2=y$' "$CFG"; then
  cat << 'EOF' >> "$CFG"
CONFIG_PACKAGE_kmod-nft-nat=y
CONFIG_PACKAGE_kmod-nft-socket=y
CONFIG_PACKAGE_kmod-nft-tproxy=y
EOF
fi

# Strip legacy batman-adv & EasyMesh/prplMesh/DAWN bloat across all flash tiers & branches
# (Empirically breaks NSS/WED hardware offload; DOANDUY Auto-Mesh handles cross-chip 802.11k/v & TQ-255 natively;
# preserve prplmesh on ZTE ZWRT where Wi-Fi ONT profiles explicitly select ZTE_WIFI_MESH_PACKAGES)
if grep -q '^CONFIG_TARGET_zte=y$' "$CFG"; then
  sed -i '/^CONFIG_PACKAGE_kmod-batman-adv=/d; /^CONFIG_PACKAGE_batctl/d; /^CONFIG_PACKAGE_luci-proto-batman-adv=/d; /^CONFIG_PACKAGE_easymesh=/d; /^CONFIG_PACKAGE_luci-app-easymesh=/d; /^CONFIG_PACKAGE_dawn=/d; /^CONFIG_PACKAGE_luci-app-dawn=/d' "$CFG"
else
  sed -i '/^CONFIG_PACKAGE_kmod-batman-adv=/d; /^CONFIG_PACKAGE_batctl/d; /^CONFIG_PACKAGE_luci-proto-batman-adv=/d; /^CONFIG_PACKAGE_easymesh=/d; /^CONFIG_PACKAGE_luci-app-easymesh=/d; /^CONFIG_PACKAGE_prplmesh/d; /^CONFIG_PACKAGE_dawn=/d; /^CONFIG_PACKAGE_luci-app-dawn=/d' "$CFG"
  echo "# CONFIG_PACKAGE_prplmesh is not set" >> "$CFG"
fi
cat << 'EOF' >> "$CFG"
# CONFIG_PACKAGE_kmod-batman-adv is not set
# CONFIG_PACKAGE_batctl is not set
# CONFIG_PACKAGE_batctl-default is not set
# CONFIG_PACKAGE_batctl-full is not set
# CONFIG_PACKAGE_batctl-tiny is not set
# CONFIG_PACKAGE_luci-proto-batman-adv is not set
# CONFIG_PACKAGE_easymesh is not set
# CONFIG_PACKAGE_luci-app-easymesh is not set
# CONFIG_PACKAGE_dawn is not set
# CONFIG_PACKAGE_luci-app-dawn is not set
EOF

# ==============================================================================
# [B] QUALCOMM IPQ (IPQ60xx / IPQ807x) MANDATORY HARDWARE & NSS KMODS
# ==============================================================================
if grep -q '^CONFIG_TARGET_qualcommax=y$' "$CFG"; then
  cat << 'EOF' >> "$CFG"
CONFIG_PACKAGE_iwinfo=y
CONFIG_PACKAGE_kmod-dsa=y
CONFIG_PACKAGE_kmod-dsa-qca8k=y
CONFIG_PACKAGE_kmod-phy-qca83xx=y
CONFIG_PACKAGE_kmod-phy-realtek=y
CONFIG_PACKAGE_kmod-ath11k=y
CONFIG_PACKAGE_kmod-ath11k-ahb=y
CONFIG_PACKAGE_kmod-ath11k-pci=y
CONFIG_PACKAGE_kmod-spi-gpio=y
CONFIG_PACKAGE_kmod-spi-bitbang=y
CONFIG_PACKAGE_kmod-gpio-nxp-74hc164=y
CONFIG_PACKAGE_kmod-qrtr-smd=y
CONFIG_PACKAGE_kmod-usb-dwc3-qcom=y
CONFIG_PACKAGE_kmod-sfp=y
CONFIG_PACKAGE_cpufreq=y
CONFIG_PACKAGE_luci-app-cpufreq=y
EOF

  # Full-NSS 12.5 Hardware Offload Suite (qualcomm-nss-25.12) vs Upstream K6.18 Non-NSS (qualcommax/ipq50xx)
  if grep -q '^CONFIG_ATH11K_NSS_SUPPORT=y$' "$CFG"; then
    cat << 'EOF' >> "$CFG"
CONFIG_PACKAGE_kmod-qca-nss-dp=y
CONFIG_PACKAGE_kmod-qca-ssdk=y
CONFIG_PACKAGE_kmod-qca-nss-drv=y
CONFIG_PACKAGE_kmod-qca-nss-ecm=y
CONFIG_PACKAGE_kmod-qca-nss-crypto=y
CONFIG_PACKAGE_kmod-nss-ifb=y
CONFIG_PACKAGE_sqm-scripts-nss=y
CONFIG_PACKAGE_kmod-qca-nss-drv-pppoe=y
CONFIG_PACKAGE_kmod-qca-nss-drv-bridge-mgr=y
CONFIG_PACKAGE_kmod-qca-nss-drv-vlan-mgr=y
CONFIG_PACKAGE_kmod-qca-nss-drv-qdisc=y
CONFIG_PACKAGE_kmod-qca-nss-drv-igs=y
CONFIG_PACKAGE_kmod-qca-nss-drv-gre=y
CONFIG_PACKAGE_kmod-qca-nss-drv-eogremgr=y
CONFIG_PACKAGE_kmod-qca-nss-drv-vxlanmgr=y
CONFIG_PACKAGE_kmod-qca-nss-drv-l2tpv2=y
CONFIG_PACKAGE_kmod-qca-nss-drv-pptp=y
CONFIG_PACKAGE_kmod-qca-nss-drv-tun6rd=y
CONFIG_PACKAGE_kmod-qca-nss-drv-tunipip6=y
CONFIG_PACKAGE_kmod-qca-nss-drv-map-t=y
CONFIG_PACKAGE_kmod-qca-nss-drv-match=y
CONFIG_PACKAGE_kmod-qca-nss-drv-mirror=y
CONFIG_PACKAGE_kmod-qca-nss-drv-lag-mgr=y
CONFIG_PACKAGE_kmod-qca-nss-drv-netlink=y
EOF
  else
    cat << 'EOF' >> "$CFG"
CONFIG_PACKAGE_bridger=y
# CONFIG_PACKAGE_luci-app-turboacc is not set
# CONFIG_PACKAGE_luci-i18n-turboacc-vi is not set
EOF
  fi
fi

# ==============================================================================
# [B2] QUALCOMMBE (IPQ95xx / IPQ53xx) WI-FI 7 & PPE HARDWARE KMODS (qualcommbe-wifi7)
# ==============================================================================
if grep -q '^CONFIG_TARGET_qualcommbe=y$' "$CFG"; then
  # On LEDE-derived qualcommbe-wifi7, package/lean/default-settings is Chinese-only, firewall4 is pure nftables
  # (coolsnowwolf bcp38 r6 depends on legacy +ipset/fw3), and IPQ53xx 0:HLOS eMMC partition is 7 MiB (7168k).
  sed -i '/^CONFIG_PACKAGE_default-settings=/d; /^CONFIG_PACKAGE_bcp38=/d; /^CONFIG_PACKAGE_luci-app-bcp38=/d; /^CONFIG_PACKAGE_iptables-nft=/d; /^CONFIG_PACKAGE_ip6tables-nft=/d; /^CONFIG_PACKAGE_iptables-mod-ipopt=/d; /^CONFIG_PACKAGE_kmod-ipt-ipopt=/d; /^CONFIG_KERNEL_DEBUG_INFO/d; /^CONFIG_KERNEL_BPF_EVENTS=/d; /^CONFIG_KERNEL_KPROBES=/d; /^CONFIG_KERNEL_BPF_STREAM_PARSER=/d; /^CONFIG_COLLECT_KERNEL_DEBUG=/d' "$CFG"
  cat << 'EOF' >> "$CFG"
# CONFIG_PACKAGE_default-settings is not set
# CONFIG_PACKAGE_bcp38 is not set
# CONFIG_PACKAGE_luci-app-bcp38 is not set
# CONFIG_PACKAGE_iptables-nft is not set
# CONFIG_PACKAGE_ip6tables-nft is not set
# CONFIG_PACKAGE_iptables-mod-ipopt is not set
# CONFIG_COLLECT_KERNEL_DEBUG is not set
# CONFIG_KERNEL_DEBUG_INFO is not set
# CONFIG_KERNEL_DEBUG_INFO_BTF is not set
# CONFIG_KERNEL_DEBUG_INFO_BTF_MODULES is not set
# CONFIG_KERNEL_BPF_EVENTS is not set
# CONFIG_KERNEL_KPROBES is not set
# CONFIG_KERNEL_BPF_STREAM_PARSER is not set
CONFIG_PACKAGE_wpad-mbedtls=y
CONFIG_PACKAGE_iwinfo=y
CONFIG_PACKAGE_kmod-qcom-ppe=y
CONFIG_PACKAGE_kmod-qrtr-smd=y
CONFIG_PACKAGE_kmod-usb-dwc3-qcom=y
CONFIG_PACKAGE_kmod-phy-realtek=y
CONFIG_PACKAGE_kmod-phy-aquantia=y
CONFIG_PACKAGE_kmod-sfp=y
CONFIG_PACKAGE_cpufreq=y
CONFIG_PACKAGE_luci-app-cpufreq=y
CONFIG_PACKAGE_dumpimage=m
CONFIG_PACKAGE_bluetooth-uart=m
EOF
fi

# Shrink qualcommax FIT kernel image (~300 KiB extra headroom inside 6144k partition for jdcloud_re-cs-02 & linksys_mx*)
if grep -q '^CONFIG_TARGET_qualcommax=y' "$CFG"; then
  sed -i '/^CONFIG_KERNEL_KALLSYMS=/d; /^CONFIG_KERNEL_DEBUG_INFO/d' "$CFG"
  cat << 'EOF' >> "$CFG"
# CONFIG_KERNEL_KALLSYMS is not set
# CONFIG_KERNEL_DEBUG_INFO is not set
# CONFIG_KERNEL_DEBUG_INFO_BTF is not set
# CONFIG_KERNEL_DEBUG_INFO_REDUCED is not set
EOF
fi

# ==============================================================================
# [B3] ROCKCHIP ARMv8 (RK33xx / RK35xx) CPUFREQ LUCI UI
# ==============================================================================
if grep -q '^CONFIG_TARGET_rockchip=y$' "$CFG"; then
  cat << 'EOF' >> "$CFG"
CONFIG_PACKAGE_cpufreq=y
CONFIG_PACKAGE_luci-app-cpufreq=y
CONFIG_PACKAGE_kmod-r8126=y
CONFIG_PACKAGE_kmod-igc=y
EOF
  [ -d package/kernel/r8127 ] && echo "CONFIG_PACKAGE_kmod-r8127=m" >> "$CFG"
fi

# ==============================================================================
# [B4] ZTE ZX279133 / ZX279132 (ZWRT K7.3 NPU / PON / SQM)
# ==============================================================================
if grep -q '^CONFIG_TARGET_zte=y$' "$CFG"; then
  sed -i '/^CONFIG_PACKAGE_bridger=/d; /^CONFIG_PACKAGE_firewall=/d; /^# CONFIG_PACKAGE_firewall is not set$/d; /^CONFIG_PACKAGE_firewall4=/d; /^# CONFIG_PACKAGE_firewall4 is not set$/d' "$CFG"
  cat << 'EOF' >> "$CFG"
# CONFIG_PACKAGE_bridger is not set
# CONFIG_PACKAGE_firewall is not set
CONFIG_PACKAGE_firewall4=y
CONFIG_PACKAGE_zte-core=y
CONFIG_PACKAGE_cpufreq=y
CONFIG_PACKAGE_luci-app-cpufreq=y
EOF
  if [ -d package/kernel/nnp ]; then
    cat << 'EOF' >> "$CFG"
CONFIG_PACKAGE_kmod-nnp=y
CONFIG_PACKAGE_nnp-firmware=y
EOF
  else
    cat << 'EOF' >> "$CFG"
CONFIG_PACKAGE_kmod-zte-npu=y
CONFIG_PACKAGE_kmod-zte-fnoffload=y
EOF
  fi
fi

# ==============================================================================
# [C] MEDIATEK FILOGIC (MT7981 / MT7986 / MT7987 / MT7988) MANDATORY KMODS
# ==============================================================================
if grep -q '^CONFIG_TARGET_mediatek_filogic=y$' "$CFG"; then
  cat << 'EOF' >> "$CFG"
CONFIG_PACKAGE_fitblk=y
CONFIG_PACKAGE_eip197-mini-firmware=y
CONFIG_PACKAGE_kmod-crypto-hw-safexcel=y
CONFIG_PACKAGE_kmod-usb-xhci-hcd=y
CONFIG_PACKAGE_kmod-usb-xhci-mtk=y
CONFIG_PACKAGE_kmod-phy-realtek=y
CONFIG_PACKAGE_kmod-phy-motorcomm=y
CONFIG_PACKAGE_kmod-sfp=y
CONFIG_PACKAGE_kmod-leds-ws2812b=y
EOF

  if grep -q '^CONFIG_PACKAGE_kmod-mt_wifi=y$' "$CFG"; then
    # Proprietary mt_wifi + HNAT/WARP (filogic-wed-25.12): mtwifi-cfg-ucode requires !PACKAGE_iwinfo
    sed -i '/^CONFIG_PACKAGE_iwinfo=/d; /^CONFIG_PACKAGE_bridger=/d; /^CONFIG_PACKAGE_luci-app-turboacc=/d; /^CONFIG_PACKAGE_luci-i18n-turboacc-vi=/d; /^CONFIG_PACKAGE_luci-app-eqos=/d; /^CONFIG_PACKAGE_luci-app-eqos-mtk=/d' "$CFG"
    cat << 'EOF' >> "$CFG"
CONFIG_PACKAGE_kmod-conninfra=y
CONFIG_PACKAGE_kmod-mt_wifi=y
CONFIG_PACKAGE_kmod-warp=y
CONFIG_PACKAGE_kmod-mediatek_hnat=y
CONFIG_PACKAGE_hnat-detect=y
CONFIG_PACKAGE_mtk-smp=y
# CONFIG_PACKAGE_luci-app-eqos-mtk is not set
# CONFIG_PACKAGE_luci-app-eqos is not set
# CONFIG_PACKAGE_bridger is not set
# CONFIG_PACKAGE_luci-app-turboacc is not set
# CONFIG_PACKAGE_iwinfo is not set
CONFIG_PACKAGE_iwinfo-ucode=y
CONFIG_PACKAGE_mtwifi-cfg-ucode=y
CONFIG_PACKAGE_luci-app-mtwifi-cfg=y
CONFIG_PACKAGE_luci-app-turboacc-mtk=y
CONFIG_PACKAGE_luci-i18n-turboacc-mtk-vi=y
EOF
  elif grep -q '^CONFIG_PACKAGE_kmod-mediatek_hnat=y$' "$CFG"; then
    # Standalone MediaTek HNAT v5 (NETSYS V3, MT7987/MT7988 + mt76 Wi-Fi 7): never inject bridger or generic luci-app-turboacc
    sed -i '/^CONFIG_PACKAGE_bridger=/d; /^CONFIG_PACKAGE_luci-app-turboacc=/d; /^CONFIG_PACKAGE_luci-i18n-turboacc-vi=/d; /^CONFIG_PACKAGE_mtkhqos_util=/d; /^CONFIG_PACKAGE_luci-app-eqos=/d; /^CONFIG_PACKAGE_luci-app-eqos-mtk=/d' "$CFG"
    cat << 'EOF' >> "$CFG"
CONFIG_PACKAGE_iwinfo=y
CONFIG_PACKAGE_kmod-mediatek_hnat=y
CONFIG_PACKAGE_MEDIATEK_HNAT_NETSYS_V3=y
CONFIG_PACKAGE_hnat-detect=y
CONFIG_PACKAGE_mtkhnat_util=y
# CONFIG_PACKAGE_mtkhqos_util is not set
CONFIG_PACKAGE_mtk-smp=y
# CONFIG_PACKAGE_luci-app-eqos-mtk is not set
# CONFIG_PACKAGE_luci-app-eqos is not set
CONFIG_PACKAGE_luci-app-turboacc-mtk=y
CONFIG_PACKAGE_luci-i18n-turboacc-mtk-vi=y
# CONFIG_PACKAGE_bridger is not set
# CONFIG_PACKAGE_luci-app-turboacc is not set
EOF
  else
    # Mainline mt76 + PPE/WED + Bridger (master & master-passwall)
    cat << 'EOF' >> "$CFG"
CONFIG_PACKAGE_iwinfo=y
CONFIG_PACKAGE_bridger=y
# CONFIG_PACKAGE_luci-app-turboacc is not set
# CONFIG_PACKAGE_luci-i18n-turboacc-vi is not set
CONFIG_PACKAGE_kmod-phy-mediatek-2p5g=y
CONFIG_PACKAGE_kmod-phy-mtk-tphy=y
EOF
  fi
  if [ -f package/luci-app-openfi/Makefile ] || [ -f package/mtk/applications/luci-app-openfi/Makefile ]; then
    echo "CONFIG_PACKAGE_luci-app-openfi=m" >> "$CFG"
  fi
fi

# ==============================================================================
# [C2] MEDIATEK MT7622 (E8450 / RT3200 / Redmi AX6S / BPi-R64) HNAT & WED KMODS
# ==============================================================================
if grep -q '^CONFIG_TARGET_mediatek_mt7622=y$' "$CFG"; then
  cat << 'EOF' >> "$CFG"
CONFIG_PACKAGE_fitblk=y
CONFIG_PACKAGE_kmod-crypto-hw-eip93=y
CONFIG_PACKAGE_kmod-usb-xhci-hcd=y
CONFIG_PACKAGE_kmod-usb-xhci-mtk=y
CONFIG_PACKAGE_kmod-phy-realtek=y
CONFIG_PACKAGE_iwinfo=y
CONFIG_PACKAGE_bridger=y
# CONFIG_PACKAGE_luci-app-turboacc is not set
# CONFIG_PACKAGE_luci-i18n-turboacc-vi is not set
EOF
fi

# --- Build-time Source Branding Guard (guarantees DOANDUY SSID/Hostname/Dist even after upstream sync) ---
python3 - << 'PYEOF'
import os, re

mac_uc = "package/network/config/wifi-scripts/files/lib/wifi/mac80211.uc"
if os.path.isfile(mac_uc):
    with open(mac_uc, "r", encoding="utf-8") as f:
        s = f.read()
    target_line = """set ${si}.ssid='${band_name == "2g" ? "DOANDUY_2.4G" : (band_name == "5g" ? "DOANDUY_5G" : (band_name == "6g" ? "DOANDUY_6G" : "DOANDUY"))}'"""
    s2 = re.sub(r"set \$\{si\}\.ssid='[^']*'", lambda _: target_line, s)
    if s2 != s:
        with open(mac_uc, "w", encoding="utf-8") as f:
            f.write(s2)

mac_sh = "package/kernel/mac80211/files/lib/wifi/mac80211.sh"
if os.path.isfile(mac_sh):
    with open(mac_sh, "r", encoding="utf-8") as f:
        s = f.read()
    brand_block = (
        '[ -n "$ssid" ] || case "$band" in '
        '2g) ssid="DOANDUY_2.4G" ;; '
        '5g) ssid="DOANDUY_5G" ;; '
        '6g) ssid="DOANDUY_6G" ;; '
        '*) ssid="DOANDUY" ;; esac'
    )
    s2 = s.replace('[ -n "$ssid" ] || ssid="LEDE"', brand_block).replace('[ -n "$ssid" ] || ssid="OpenWrt"', brand_block)
    if s2 != s:
        with open(mac_sh, "w", encoding="utf-8") as f:
            f.write(s2)

mt_uc = "package/mtk/applications/mtwifi-cfg-ucode/files/lib/wifi/mtwifi.uc"
if os.path.isfile(mt_uc):
    with open(mt_uc, "r", encoding="utf-8") as f:
        s = f.read()
    s2 = (
        s.replace('ssid: "ImmortalWrt-2.4G"', 'ssid: "DOANDUY_2.4G"')
         .replace('ssid: "ImmortalWrt-5G"', 'ssid: "DOANDUY_5G"')
         .replace('ssid: "ImmortalWrt-6G"', 'ssid: "DOANDUY_6G"')
    )
    if s2 != s:
        with open(mt_uc, "w", encoding="utf-8") as f:
            f.write(s2)

cg = "package/base-files/files/bin/config_generate"
if os.path.isfile(cg):
    with open(cg, "r", encoding="utf-8") as f:
        s = f.read()
    s2 = re.sub(r"set system\.@system\[-1\]\.hostname='[^']*'", "set system.@system[-1].hostname='DOANDUY'", s)
    s2 = re.sub(r"set system\.@system\[-1\]\.timezone='[^']*'", "set system.@system[-1].timezone='<+07>-7'", s2)
    s2 = re.sub(r"set system\.@system\[-1\]\.zonename='[^']*'", "set system.@system[-1].zonename='Asia/Ho_Chi_Minh'", s2)
    if s2 != s:
        with open(cg, "w", encoding="utf-8") as f:
            f.write(s2)

vmk = "include/version.mk"
if os.path.isfile(vmk):
    with open(vmk, "r", encoding="utf-8") as f:
        s = f.read()
    s2 = re.sub(
        r"VERSION_DIST:=\$\(if \$\(VERSION_DIST\),\$\(VERSION_DIST\),[^)]+\)",
        "VERSION_DIST:=$(if $(VERSION_DIST),$(VERSION_DIST),Doanduy)",
        s,
    )
    if s2 != s:
        with open(vmk, "w", encoding="utf-8") as f:
            f.write(s2)
PYEOF

# --- [W] ImageBuilder WWAN =m Module Pool (zero rootfs bloat) OR --strip-wwan ---
if [ "$STRIP_WWAN" = "1" ]; then
  WWAN_STRIP_LIST="luci-app-doanduy-modem luci-i18n-doanduy-modem-vi uqmi umbim atinout sms-tool picocom comgt comgt-ncm comgt-directip chat wwan usb-modeswitch adb adb-enablemodem modemmanager xmm-modem luci-proto-qmi luci-proto-mbim luci-proto-ncm luci-proto-3g luci-proto-modemmanager luci-proto-xmm kmod-wwan kmod-mhi-bus kmod-mhi-pci-generic kmod-mhi-net kmod-mhi-wwan-ctrl kmod-mhi-wwan-mbim kmod-mtk-t7xx kmod-iosm kmod-qrtr kmod-qrtr-mhi kmod-qrtr-tun kmod-qrtr-smd kmod-rmnet kmod-usb-net-qmi-wwan kmod-usb-net-cdc-mbim kmod-usb-net-huawei-cdc-ncm kmod-usb-net-sierrawireless kmod-usb-net-hso kmod-usb-net-kalmia kmod-usb-serial-option kmod-usb-serial-wwan kmod-usb-serial-qualcomm kmod-usb-serial-sierrawireless kmod-usb-net-cdc-ncm kmod-usb-acm kmod-usb-wdm"
  for _wp in $WWAN_STRIP_LIST; do
    sed -i "/^CONFIG_PACKAGE_${_wp}=/d; /^# CONFIG_PACKAGE_${_wp} is not set$/d" "$CFG"
    echo "# CONFIG_PACKAGE_${_wp} is not set" >> "$CFG"
  done
elif [ "$ALLOW_ALT_MODEM" = "1" ]; then
  # Non-dialer / alternative WWAN proto builds still keep SMS, ATI (AT), usb-modeswitch & AT serial kmods
  for _ap in atinout sms-tool usb-modeswitch kmod-usb-serial-option kmod-usb-serial-wwan kmod-usb-acm; do
    grep -qE "^CONFIG_PACKAGE_${_ap}=y$" "$CFG" || echo "CONFIG_PACKAGE_${_ap}=y" >> "$CFG"
  done
elif [ "$ALLOW_ALT_MODEM" != "1" ]; then
  # Default DoanDuy cellular dialers/frontends + ImageBuilder =m pool (no silent feed skips; lean_16m keeps =m pool too)
  for _dp in atinout umbim uqmi sms-tool picocom comgt comgt-ncm chat wwan luci-proto-qmi luci-proto-mbim luci-proto-ncm; do
    grep -qE "^CONFIG_PACKAGE_${_dp}=y$" "$CFG" || echo "CONFIG_PACKAGE_${_dp}=y" >> "$CFG"
  done
  if [ "$LEAN_16M" = "1" ] || grep -q '^CONFIG_TARGET_ramips_mt7621=y$' "$CFG"; then
    for _ap in adb adb-enablemodem; do
      sed -i "/^CONFIG_PACKAGE_${_ap}=/d; /^# CONFIG_PACKAGE_${_ap} is not set$/d" "$CFG"
      echo "# CONFIG_PACKAGE_${_ap} is not set" >> "$CFG"
    done
  else
    for _ap in adb adb-enablemodem; do
      grep -qE "^CONFIG_PACKAGE_${_ap}=y$" "$CFG" || echo "CONFIG_PACKAGE_${_ap}=y" >> "$CFG"
    done
  fi
  for _mp in xmm-modem luci-proto-xmm luci-proto-3g comgt-directip modemmanager luci-proto-modemmanager; do
    grep -qE "^CONFIG_PACKAGE_${_mp}=[ym]$" "$CFG" || echo "CONFIG_PACKAGE_${_mp}=m" >> "$CFG"
  done
fi
fi

# --- [D] Physical Flash Capacity Guard: Auto-skip tiny-flash profiles that cannot physically fit the selected ROM tier ---
if [ "$SKIP_FG" -ne 1 ]; then
python3 - "$CFG" "$EXCL_OUT" << 'PYEOF'
import glob, os, re, sys

cfg_path = sys.argv[1]
excl_path = sys.argv[2] if len(sys.argv) > 2 else ""
if os.path.isfile(cfg_path):
    with open(cfg_path, "r", encoding="utf-8", errors="replace") as f:
        cfg_txt = f.read()
    has_pw1 = bool(re.search(r"^CONFIG_PACKAGE_luci-app-passwall=y$", cfg_txt, re.M))
    has_pw2 = bool(re.search(r"^CONFIG_PACKAGE_luci-app-passwall2=y$", cfg_txt, re.M))
    if has_pw1:
        min_kb, min_ubi_nand_kb, tier = 60416, 62464, "PassWall1 (>=59MB / UBI-NAND >=61MB)"
    elif has_pw2:
        min_kb, min_ubi_nand_kb, tier = 47104, 53248, "PassWall2-SingBox (>=46MB / UBI-NAND >=52MB)"
    else:
        min_kb, min_ubi_nand_kb, tier = 16384, 28672, "NoPassWall (>=16MB / UBI-NAND >=28MB)"

    m_part = re.search(r"^CONFIG_TARGET_ROOTFS_PARTSIZE=(\d+)$", cfg_txt, re.M)
    rootfs_part_mb = int(m_part.group(1)) if m_part else 160

    def parse_kb(raw: str):
        s = raw.strip()
        if "CONFIG_TARGET_ROOTFS_PARTSIZE" in s:
            s = re.sub(r"\$+\(CONFIG_TARGET_ROOTFS_PARTSIZE\)", str(rootfs_part_mb), s)
            s = re.sub(
                r"\$+\(shell\s+expr\s+(\d+)\s*\+\s*(\d+)\s*\)",
                lambda m_ex: str(int(m_ex.group(1)) + int(m_ex.group(2))),
                s,
            )
        s = s.strip().lower()
        m = re.match(r"^(\d+)\s*([km]?)$", s)
        if not m:
            return None
        v, u = int(m.group(1)), m.group(2)
        return v * 1024 if u == "m" else (v if u == "k" else v // 1024)

    m_board = re.search(r'^CONFIG_TARGET_BOARD="([^"]+)"$', cfg_txt, re.M)
    board_name = m_board.group(1) if m_board else ""
    if not board_name:
        for bm in re.finditer(r"^CONFIG_TARGET_([a-z0-9_-]+)=y$", cfg_txt, re.M):
            cand = bm.group(1)
            if os.path.isdir(f"target/linux/{cand}/image"):
                board_name = cand
                break
    img_dir = f"target/linux/{board_name}/image" if board_name else ""
    if not img_dir or not os.path.isdir(img_dir):
        raise SystemExit(f"[FLASH GUARD] Cannot resolve target board image directory from {cfg_path}")

    m_sub = re.search(r'^CONFIG_TARGET_SUBTARGET="([^"]+)"$', cfg_txt, re.M)
    subtarget = m_sub.group(1) if m_sub else ""
    if not subtarget:
        m_sub2 = re.search(rf"^CONFIG_TARGET_{re.escape(board_name)}_([a-z0-9_-]+)=y$", cfg_txt, re.M)
        if m_sub2:
            subtarget = m_sub2.group(1)

    mk_queue = []
    for base_mk in ("Makefile", f"{subtarget}.mk" if subtarget else ""):
        cand = os.path.join(img_dir, base_mk) if base_mk else ""
        if cand and os.path.isfile(cand):
            mk_queue.append(cand)
    if not mk_queue:
        raise SystemExit(f"[FLASH GUARD] No image Makefile found under {img_dir} for subtarget={subtarget!r}")

    visited_mk = set()
    mk_files = []
    while mk_queue:
        cur = mk_queue.pop(0)
        if cur in visited_mk:
            continue
        visited_mk.add(cur)
        mk_files.append(cur)
        with open(cur, "r", encoding="utf-8", errors="replace") as mf:
            txt = mf.read()
        for inc in re.findall(r"^\s*-?include\s+([^\s]+\.mk)\s*$", txt, re.M):
            inc_resolved = inc.replace("$(SUBTARGET)", subtarget) if subtarget else inc
            cand = os.path.join(img_dir, inc_resolved)
            if os.path.isfile(cand) and cand not in visited_mk:
                mk_queue.append(cand)

    blocks = {}
    file_default_blk_kb = 128
    for mk in mk_files:
        with open(mk, "r", encoding="utf-8", errors="replace") as mf:
            txt = mf.read()
        stripped_outside = re.sub(r"define Device/[^\s\n]+\n.*?\nendef", "", txt, flags=re.S)
        for mb_top in re.findall(r"^\s*BLOCKSIZE\s*:=\s*([^\n]*)", stripped_outside, re.M):
            if mb_top.strip():
                parsed_top = parse_kb(mb_top)
                if parsed_top:
                    file_default_blk_kb = parsed_top
        for m in re.finditer(r"define Device/([^\s\n]+)\n(.*?)\nendef", txt, re.S):
            blocks[m.group(1)] = m.group(2)

    parent_re = re.compile(r"\$\((?:call\s+)?Device/([^),\s]+)")

    def resolve_block(dev_name: str, seen=None) -> str:
        seen = frozenset() if seen is None else seen
        if dev_name in seen or dev_name not in blocks:
            return ""
        next_seen = seen | {dev_name}
        blk = blocks[dev_name]
        p_names = (["Default"] if dev_name != "Default" and "Default" in blocks else []) + parent_re.findall(blk)
        parents = "\n".join(resolve_block(p, next_seen) for p in p_names)
        return f"{parents}\n{blk}" if parents else blk

    def _has_ubi_checked_recipe(merged: str) -> bool:
        unfolded = re.sub(r"\\\r?\n", " ", merged)
        recipes = {}
        images = {"sysupgrade.bin"}
        for raw_ln in unfolded.splitlines():
            m_img = re.match(r"^\s*IMAGES\s*(:=|\+=|=)\s*(.*)$", raw_ln)
            if m_img:
                toks = m_img.group(2).strip().split()
                if m_img.group(1) == "+=":
                    images.update(toks)
                else:
                    images = set(toks)
            m_rec = re.match(r"^\s*IMAGE/([^\s:=+]+)\s*(:=|\+=|=)\s*(.*)$", raw_ln)
            if m_rec:
                k, op, val = m_rec.group(1), m_rec.group(2), m_rec.group(3).strip()
                recipes[k] = f"{recipes[k]} {val}" if (op == "+=" and k in recipes) else val
        for img_name, rec in recipes.items():
            base_img = img_name.split("/", 1)[0]
            if images and base_img not in images and img_name not in images:
                continue
            if re.search(r"\b(?:append-ubi|ubinize-image)\b", rec) and re.search(r"\bcheck-size\b(?!\s+\d)", rec):
                return True
        return False

    def effective_limit_kb(merged: str):
        msz = re.findall(r"^\s*IMAGE_SIZE\s*:=\s*([^\n]*)", merged, re.M)
        if not msz or not msz[-1].strip():
            return None, False
        kb = parse_kb(msz[-1])
        if kb is None:
            return None, False
        mnd = re.findall(r"^\s*NAND_SIZE\s*:=\s*([^\n]*)", merged, re.M)
        is_ubi_nand = False
        if mnd and mnd[-1].strip():
            nand_kb = parse_kb(mnd[-1])
            if nand_kb:
                mblk = re.findall(r"^\s*BLOCKSIZE\s*:=\s*([^\n]*)", merged, re.M)
                blk_kb = (parse_kb(mblk[-1]) if (mblk and mblk[-1].strip()) else None) or file_default_blk_kb
                kb -= (nand_kb * 20) // 1024 + 4 * blk_kb
                is_ubi_nand = True
        elif _has_ubi_checked_recipe(merged):
            is_ubi_nand = True
        return kb, is_ubi_nand

    # [VERIFIED-GOLDEN: wg3526-16m-flash-guard-allow | 2026-12-19 | DO NOT MODIFY UNLESS TARGETED]
    lean_16m_allow = {"zbtlink_zbt-wg3526-16m"} if (not has_pw1 and not has_pw2) else set()
    too_small = set()
    dev_sizes = {}
    dev_req_kb = {}
    for dev in blocks:
        if dev == "Default":
            continue
        merged = resolve_block(dev)
        kb, is_ubi_nand = effective_limit_kb(merged)
        if kb is not None:
            dev_sizes[dev] = kb
            req_kb = min_ubi_nand_kb if is_ubi_nand else min_kb
            dev_req_kb[dev] = req_kb
            if kb < req_kb and not (dev in lean_16m_allow and kb >= 15360):
                too_small.add(dev)
    # [/VERIFIED-GOLDEN]

    # Ensure FIP dependency builds whenever glinet_gl-be10000-ubootmod is enabled so factory.ubi has its u-boot.fip input
    if re.search(r"^(?:CONFIG_TARGET_DEVICE_[^=]+_DEVICE_glinet_gl-be10000-ubootmod=y|CONFIG_TARGET_PROFILE=\"DEVICE_glinet_gl-be10000-ubootmod\")$", cfg_txt, re.M):
        if not re.search(r"^CONFIG_PACKAGE_u-boot-mt7987_glinet_gl-be10000=y$", cfg_txt, re.M):
            cfg_txt = cfg_txt.rstrip("\n") + "\nCONFIG_PACKAGE_u-boot-mt7987_glinet_gl-be10000=y\n"
            with open(cfg_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(cfg_txt)
    if re.search(r"^(?:CONFIG_TARGET_DEVICE_[^=]+_DEVICE_xiaomi_redmi-router-ax6s=y|CONFIG_TARGET_PROFILE=\"DEVICE_xiaomi_redmi-router-ax6s\")$", cfg_txt, re.M):
        if not re.search(r"^CONFIG_PACKAGE_u-boot-mt7622_xiaomi_redmi-router-ax6s-ubi-loader=y$", cfg_txt, re.M):
            cfg_txt = cfg_txt.rstrip("\n") + "\nCONFIG_PACKAGE_u-boot-mt7622_xiaomi_redmi-router-ax6s-ubi-loader=y\n"
            with open(cfg_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(cfg_txt)

    dropped = []
    if too_small:
        has_multi = bool(re.search(r"^CONFIG_TARGET_MULTI_PROFILE=y$", cfg_txt, re.M))
        m_single = re.search(r'^CONFIG_TARGET_PROFILE="DEVICE_([^"]+)"$', cfg_txt, re.M)
        if not has_multi and m_single and m_single.group(1) in too_small:
            sdev = m_single.group(1)
            raise SystemExit(
                f"[FLASH GUARD] Single-profile device '{sdev}' (IMAGE_SIZE={dev_sizes.get(sdev, '?')} KiB) is below tier '{tier}' minimum {dev_req_kb.get(sdev, min_kb)} KiB!"
            )
        out_lines = []
        for ln in cfg_txt.splitlines():
            m = re.match(r"^(CONFIG_TARGET_DEVICE_[^=]+_DEVICE_([^=]+))=y$", ln)
            if m and m.group(2) in too_small:
                dropped.append(m.group(2))
                out_lines.append(f"# {m.group(1)} is not set")
                continue
            out_lines.append(ln)
        if dropped:
            # Clear CONFIG_TARGET_ALL_PROFILES=y when Multi-Profile is active so Pass-2 make defconfig NEVER resurrects dropped profiles!
            if has_multi:
                out_lines = [
                    "# CONFIG_TARGET_ALL_PROFILES is not set" if ln == "CONFIG_TARGET_ALL_PROFILES=y" else ln
                    for ln in out_lines
                ]
            with open(cfg_path, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(out_lines) + "\n")
            print(f">> [FLASH GUARD] Auto-skipped {len(dropped)} small-flash profile(s) for {tier}: {', '.join(sorted(set(dropped)))}")
    if excl_path:
        with open(excl_path, "w", encoding="utf-8", newline="\n") as ef:
            if dropped:
                ef.write("\n".join(sorted(set(dropped))) + "\n")
PYEOF
fi
