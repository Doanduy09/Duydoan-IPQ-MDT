#!/usr/bin/env bash
# [VERIFIED-GOLDEN: ci-prepare-v5-26groups-initramfs-guard | 2026-12-19 | DO NOT MODIFY UNLESS TARGETED]
# Unified Pre-Build Preparation, 5G Package Embedding & NAND Partition Gate (Duydoan-IPQ-MDT)
set -euo pipefail

echo "=========================================================="
echo ">> [1/4] Embedding DoanDuy Modem Suite & atinout..."
echo "=========================================================="
# 1. Embed DoanDuy Modem, Auto-Mesh & SmartHome Suite directly into package/
DEFAULT_MODEM_SHA="cc7190dec55162babbcfb004c458bebe1929f257"
DEFAULT_MODEM_VERSION="2.9.0-r265"
modem_sha="${DOANDUY_MODEM_REVISION:-}"
target_modem_version=""
if [[ -z "$modem_sha" && "${DOANDUY_MODEM_PIN_ONLY:-0}" != "1" ]]; then
    if live_meta=$(python3 - << 'PYMODEM' 2>/dev/null
import json, re, urllib.request
url = "https://github.com/Doanduy09/luci-app-doanduy-modem/releases/download/app-manifest/latest.json"
data = json.loads(urllib.request.urlopen(url, timeout=15).read().decode("utf-8"))
sha = str(data.get("source_sha") or "").strip().lower()
ver = str(data.get("version") or "").strip().lstrip("v")
if re.fullmatch(r"[0-9a-f]{40}", sha) and re.fullmatch(r"\d+(?:\.\d+)+-r\d+", ver):
    print(f"{sha} {ver}")
PYMODEM
    ) && [[ -n "$live_meta" ]]; then
        read -r modem_sha target_modem_version <<< "$live_meta"
        echo ">> Auto-synced verified OTA modem manifest: v${target_modem_version} (${modem_sha:0:8})"
    else
        echo ">> [WARN] Could not fetch app-manifest/latest.json; falling back to pinned v${DEFAULT_MODEM_VERSION}"
    fi
fi
if [[ -z "$modem_sha" ]]; then
    modem_sha="$DEFAULT_MODEM_SHA"
    target_modem_version="$DEFAULT_MODEM_VERSION"
fi
if [[ ! "$modem_sha" =~ ^[0-9a-f]{40}$ ]]; then
    echo "::error::DoanDuy modem revision must be a full lowercase Git SHA" >&2
    exit 1
fi
modem_tmp="$(mktemp -d)"
trap 'rm -rf "$modem_tmp"' EXIT
rm -rf package/luci-app-doanduy-modem
git init -q "$modem_tmp"
git -C "$modem_tmp" fetch -q --depth 1 https://github.com/Doanduy09/luci-app-doanduy-modem.git "$modem_sha"
git -C "$modem_tmp" checkout -q --detach FETCH_HEAD
echo ">> DoanDuy modem source: $modem_sha"
cp -r "$modem_tmp/luci-app-doanduy-modem" package/
modem_makefile=package/luci-app-doanduy-modem/Makefile
modem_version=$(sed -n 's/^PKG_VERSION[[:space:]]*:=[[:space:]]*//p' "$modem_makefile")
modem_release=$(sed -n 's/^PKG_RELEASE[[:space:]]*:=[[:space:]]*//p' "$modem_makefile")
if [[ ! "$modem_version" =~ ^[0-9]+(\.[0-9]+)+$ || ! "$modem_release" =~ ^[0-9]+$ ]]; then
    echo "::error::Could not read version and release for the embedded modem package" >&2
    exit 1
fi
actual_modem_version="${modem_version}-r${modem_release}"
if [[ -n "$target_modem_version" && "$actual_modem_version" != "$target_modem_version" ]]; then
    target_ver_base="${target_modem_version%-r*}"
    target_rel="${target_modem_version##*-r}"
    if [[ "$modem_version" == "$target_ver_base" && "$target_rel" =~ ^[0-9]+$ && "$target_rel" -gt "$modem_release" ]]; then
        sed -i "s/^PKG_RELEASE[[:space:]]*:=.*/PKG_RELEASE:=${target_rel}/" "$modem_makefile"
        actual_modem_version="${modem_version}-r${target_rel}"
        echo ">> Aligned embedded Makefile PKG_RELEASE: r${modem_release} -> r${target_rel} (matching OTA ${target_modem_version})"
    else
        echo "::error::Modem SHA $modem_sha expected version $target_modem_version, got $actual_modem_version" >&2
        exit 1
    fi
fi
if [[ -n "${GITHUB_ENV:-}" ]]; then
    {
        printf 'EMBEDDED_MODEM_SHA=%s\n' "$modem_sha"
        printf 'EXPECTED_MODEM_VERSION=%s\n' "$actual_modem_version"
    } >> "$GITHUB_ENV"
fi
if [ -f "$modem_tmp/atinout/Makefile" ]; then
    mkdir -p package/utils/atinout
    cp -f "$modem_tmp/atinout/Makefile" package/utils/atinout/Makefile
fi
rm -rf "$modem_tmp"

# 2. Ensure atinout exists in package/utils/atinout across all branches (master & 25.12)
if [ ! -f package/utils/atinout/Makefile ]; then
  mkdir -p package/utils/atinout
  cat << 'AT_EOF' > package/utils/atinout/Makefile
include $(TOPDIR)/rules.mk

PKG_NAME:=atinout
PKG_VERSION:=0.9.1
PKG_RELEASE:=1

PKG_MAINTAINER:=Konstantine Shevlakov <shevlakov@132lan.ru>
PKG_LICENSE:=GPL-2.0-or-later
PKG_LICENSE_FILES:=LICENSE

PKG_SOURCE_VERSION:=4013e8db4cd140c1df24bb90f929efeb9b61b238
PKG_SOURCE:=$(PKG_NAME)-$(PKG_VERSION)-$(PKG_SOURCE_VERSION).tar.gz
PKG_SOURCE_URL:=https://codeload.github.com/beralt/atinout/tar.gz/$(PKG_SOURCE_VERSION)?
PKG_HASH:=0cf45c3f92aff0928a46909ab41f223356e744d4d1bbbe54ebca5dd1fabb021e
PKG_BUILD_DIR:=$(BUILD_DIR)/atinout-$(PKG_SOURCE_VERSION)

include $(INCLUDE_DIR)/package.mk

define Package/$(PKG_NAME)
	SECTION:=net
	CATEGORY:=Network
	SUBMENU:=Telephony
	TITLE:=Send AT commands to a modem
	URL:=http://atinout.sourceforge.net/
endef

define Package/$(PKG_NAME)/description
	Atinout is a program that will execute AT commands in sequence and
	capture the response from the modem.
endef

define Build/Compile
	$(MAKE) -C $(PKG_BUILD_DIR) \
		CC="$(TARGET_CC)" \
		CFLAGS="$(TARGET_CFLAGS) -Wall -DVERSION=\\\"$(PKG_VERSION)\\\" $(EXTRA_CFLAGS)" \
		LDFLAGS="$(TARGET_LDFLAGS)" \
		all
endef

define Package/$(PKG_NAME)/install
	$(INSTALL_DIR) $(1)/usr/bin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/$(PKG_NAME) $(1)/usr/bin/$(PKG_NAME)
endef

$(eval $(call BuildPackage,$(PKG_NAME)))
AT_EOF
fi

# 3. Idempotent KernelPackage/iosm guard (restores Intel XMM7560 L860-GL PCIe WWAN kmod if upstream sync overwrites netdevices.mk)
NETDEV_MK="package/kernel/linux/modules/netdevices.mk"
if [ -f "$NETDEV_MK" ] && ! grep -q '^define KernelPackage/iosm$' "$NETDEV_MK"; then
  cat << 'IOSM_EOF' >> "$NETDEV_MK"

define KernelPackage/iosm
  SUBMENU:=$(NETWORK_DEVICES_MENU)
  TITLE:=Intel XMM7560 IOSM PCIe WWAN driver (Fibocom L860-GL)
  DEPENDS:=@PCI_SUPPORT @(x86_64||aarch64) +kmod-wwan
  KCONFIG:=CONFIG_IOSM
  FILES:=$(LINUX_DIR)/drivers/net/wwan/iosm/iosm.ko
  AUTOLOAD:=$(call AutoProbe,iosm)
endef

define KernelPackage/iosm/description
  Enables Intel XMM7360/XMM7560 IOSM M.2 PCIe WWAN modem (Fibocom L860-GL).
  Adapts WWAN framework and provides network and MBIM/AT control interfaces.
endef

$(eval $(call KernelPackage,iosm))
IOSM_EOF
  echo "  [FIXED] Restored missing KernelPackage/iosm definition in $NETDEV_MK."
fi

# Purge any legacy /etc/init.d/all or all.enc (replaced 100% by duydoan5g dialer + auto_mesh)
rm -f package/base-files/files/etc/init.d/all package/base-files/files/etc/init.d/all.enc \
      files/etc/init.d/all files/etc/init.d/all.enc \
      package/base-files/files/etc/uci-defaults/99-qmodem-pcie files/etc/uci-defaults/99-qmodem-pcie 2>/dev/null || true

# 4. Universal 6-Branch Anti-ENOSPC Disk-Reclaim & Branding Guard (include/image.mk, include/kernel-defaults.mk, include/target.mk)
python3 - << 'PYINC'
import os, re

# 4a. include/target.mk: replace default-settings-chn with clean default-settings if upstream merge restored it
tmk = "include/target.mk"
if os.path.isfile(tmk):
    with open(tmk, "r", encoding="utf-8") as f:
        ts = f.read()
    ts_new = re.sub(r"(^[ \t]*)default-settings-chn(?=[ \t\\]*$)", r"\1default-settings", ts, flags=re.M)
    if ts_new != ts:
        with open(tmk, "w", encoding="utf-8", newline="\n") as f:
            f.write(ts_new)
        print("  [FIXED] Replaced default-settings-chn with default-settings in include/target.mk.")

# 4b. include/image.mk: prune host/hostpkg/toolchain build_dir before multi-profile image assembly when DOANDUY_CI_PRUNE_HOST_BUILD=1
imk = "include/image.mk"
if os.path.isfile(imk):
    with open(imk, "r", encoding="utf-8") as f:
        ims = f.read()
    if "DOANDUY_CI_PRUNE_HOST_BUILD" not in ims:
        ims_new = re.sub(
            r"(image_prepare:\s*compile\s+compile-dtb\n[ \t]*mkdir -p \$\(BIN_DIR\) \$\(KDIR\)/tmp\n)([ \t]*)rm -rf \$\(BUILD_DIR\)/json_info_files(?: \$\(KDIR\)/\.initramfs_done\*)?\n",
            r"\1\2rm -rf $(BUILD_DIR)/json_info_files $(KDIR)/.initramfs_done*\n"
            r'\2$(if $(DOANDUY_CI_PRUNE_HOST_BUILD),rm -rf $(BUILD_DIR_BASE)/host $(BUILD_DIR_BASE)/hostpkg $(BUILD_DIR_TOOLCHAIN) "$$HOME/.cache/go-build"; find $(BUILD_DIR) -maxdepth 1 -mindepth 1 -type d ! -name "linux-*" ! -name "root*" ! -name "packages" ! -name "*imagebuilder*" ! -name "stamp" -exec rm -rf {} +; df -h /)\n',
            ims,
            count=1,
        )
        if ims_new != ims:
            with open(imk, "w", encoding="utf-8", newline="\n") as f:
                f.write(ims_new)
            print("  [FIXED] Injected DOANDUY_CI_PRUNE_HOST_BUILD disk-reclaim hook in include/image.mk.")

# 4c. include/kernel-defaults.mk: skip per-ROOTFS_ID 500MB vmlinux.debug copies, deduplicate Initramfs per ROOTFS_ID & free initrd.cpio
kmk = "include/kernel-defaults.mk"
if os.path.isfile(kmk):
    with open(kmk, "r", encoding="utf-8") as f:
        kms = f.read()
    kms_orig = kms
    # Skip per-ROOTFS_ID vmlinux-initramfs.debug.<hash> copy when $(2) is non-empty
    if "$(LINUX_DIR)$(2)/vmlinux" in kms and "$(if $(2),,$(CP) $(LINUX_DIR)$(2)/vmlinux" not in kms:
        kms = re.sub(
            r"(define Kernel/CopyImage\n[ \t]*cmp -s \$\(LINUX_DIR\)\$\(2\)/vmlinux \$\(KERNEL_BUILD_DIR\)/vmlinux\$\(1\)\.debug\$\(2\) \|\| \{ \\\n)(?:[ \t]*set -e; \\\n)?",
            r"\1\t\tset -e; \\\n",
            kms,
            count=1,
        )
        kms = kms.replace(
            "\t\t$(CP) $(LINUX_DIR)$(2)/vmlinux $(KERNEL_BUILD_DIR)/vmlinux$(1).debug$(2); \\\n",
            "\t\t$(if $(2),,$(CP) $(LINUX_DIR)$(2)/vmlinux $(KERNEL_BUILD_DIR)/vmlinux$(1).debug$(2);) \\\n",
            1,
        )
    # Deduplicate Kernel/CompileImage/Initramfs per ROOTFS_ID & free uncompressed initrd$(2).cpio post-compression
    if "gen-initramfs$(2)" in kms and ".initramfs_done$(2)" not in kms:
        kms = re.sub(
            r"(define Kernel/CompileImage/Initramfs\n[ \t]*\$\(call locked,\{ \\\n)(?:[ \t]*set -e; \\\n)?",
            r'\1\t\tset -e; \\\n\t\tif [ -n "$(2)" ] && [ -f "$(KERNEL_BUILD_DIR)/.initramfs_done$(2)" ]; then exit 0; fi; \\\n',
            kms,
            count=1,
        )
        kms = re.sub(
            r"(\$\(if \$\(CONFIG_TARGET_ROOTFS_INITRAMFS_SEPARATE\), \\\n[ \t]*\$\(call locked,\{ \\\n)(?:[ \t]*set -e; \\\n)?",
            r"\1\t\t\t\tset -e; \\\n",
            kms,
            count=1,
        )
        kms = re.sub(
            r"(\n)([ \t]*\}, gen-cpio\$\(2\)\);)",
            r"\n\t\t\t\t$(if $(2),rm -rf $(if $(CONFIG_TARGET_INITRAMFS_COMPRESSION_NONE),,$(KERNEL_BUILD_DIR)/initrd$(2).cpio) $(KERNEL_BUILD_DIR)/initrd-init$(2) $(KERNEL_BUILD_DIR)/cache/initrd$(2).cpio.*;) \\\1\2",
            kms,
            count=1,
        )
        kms = re.sub(
            r"(\$\(if \$\(2\),rm -rf \$\(LINUX_DIR\)\$\(2\);\) \\\n)([ \t]*\}, gen-initramfs\$\(2\)\);)",
            r"\1\t\t$(if $(2),touch $(KERNEL_BUILD_DIR)/.initramfs_done$(2);) \\\n\2",
            kms,
            count=1,
        )
    if kms != kms_orig:
        with open(kmk, "w", encoding="utf-8", newline="\n") as f:
            f.write(kms)
        print("  [FIXED] Injected per-ROOTFS_ID Initramfs dedup & debug-copy disk guard in include/kernel-defaults.mk.")
PYINC

echo "=========================================================="
echo ">> [2/4] Enforcing MediaTek sdmc_mt3053 NAND Partition, factory.ubi & FIT Image Guard..."
echo "=========================================================="
python3 - << 'PYEOF'
import os, re, sys

filogic_mk = "target/linux/mediatek/image/filogic.mk"
filogic_ext_mk = "target/linux/mediatek/image/filogic-ext.mk"
has_sdmc_mt3053 = False
if os.path.isfile(filogic_mk):
    with open(filogic_mk, "r", encoding="utf-8") as f:
        mk_txt = f.read()
    has_sdmc_mt3053 = bool(re.search(r"^define Device/sdmc_mt3053\b", mk_txt, re.M))

    # B1. Enforce guarded factory.ubi on Device/sdmc_mt3053 in filogic.mk (only on MediaTek branches where sdmc_mt3053 exists)
    m_dev = re.search(r"(define Device/sdmc_mt3053\b.*?\nendef)", mk_txt, re.S)
    orig_mk = mk_txt
    if m_dev:
        blk = m_dev.group(1)
        new_blk = blk
        ubi_snippet = (
            "ifneq ($(CONFIG_TARGET_ROOTFS_INITRAMFS),)\n"
            "  ARTIFACTS := factory.ubi\n"
            "  ARTIFACT/factory.ubi := append-image-stage initramfs-kernel.bin | ubinize-kernel\n"
            "endif\n"
        )
        if "ARTIFACT/factory.ubi" not in blk:
            new_blk = blk.replace("endef", ubi_snippet + "endef")
        elif "CONFIG_TARGET_ROOTFS_INITRAMFS" not in blk:
            new_blk = re.sub(
                r"[ \t]*ARTIFACTS\s*:=\s*factory\.ubi\s*\n[ \t]*ARTIFACT/factory\.ubi\s*:=\s*[^\n]+\n",
                ubi_snippet,
                blk,
            )
        if new_blk != blk:
            mk_txt = mk_txt[:m_dev.start()] + new_blk + mk_txt[m_dev.end():]
            print("  [FIXED] Enforced guarded factory.ubi recipe in Device/sdmc_mt3053.")
        print("  [PASS] Device/sdmc_mt3053 factory.ubi recipe verified.")

    # B2. If filogic-ext.mk already defines Device/viettel_nr3053, remove duplicate Device/viettel_nr3053 from filogic.mk
    ext_has_nr3053 = False
    if os.path.isfile(filogic_ext_mk):
        with open(filogic_ext_mk, "r", encoding="utf-8") as ef:
            ext_has_nr3053 = bool(re.search(r"^define Device/viettel_nr3053\b", ef.read(), re.M))
    if ext_has_nr3053:
        mk_txt2 = re.sub(
            r"\n*define Device/viettel_nr3053\b.*?\nendef\s*\nTARGET_DEVICES \+= viettel_nr3053\s*\n",
            "\n",
            mk_txt,
            flags=re.S,
        )
        if mk_txt2 != mk_txt:
            mk_txt = mk_txt2
            print("  [FIXED] Removed duplicate Device/viettel_nr3053 from filogic.mk (canonical in filogic-ext.mk).")

    # B3. Ensure ubootmod FIT devices (viettel_nr3053 & wirelesstag_zx7981pd-ubootmod) do NOT emit sysupgrade-tar sysupgrade.bin
    for fit_dev in ("viettel_nr3053", "wirelesstag_zx7981pd-ubootmod"):
        m_fit = re.search(rf"(define Device/{re.escape(fit_dev)}\b.*?\nendef)", mk_txt, re.S)
        if m_fit:
            fblk = m_fit.group(1)
            fblk_new = re.sub(r"IMAGES\s*:=\s*sysupgrade\.itb\s+sysupgrade\.bin", "IMAGES := sysupgrade.itb", fblk)
            fblk_new = re.sub(r"[ \t]*IMAGE/sysupgrade\.bin\s*:=\s*sysupgrade-tar[^\n]*\n", "", fblk_new)
            if fblk_new != fblk:
                mk_txt = mk_txt[:m_fit.start()] + fblk_new + mk_txt[m_fit.end():]
                print(f"  [FIXED] Cleaned FIT-only IMAGES := sysupgrade.itb on Device/{fit_dev}.")

    # B4. Guard upstream unguarded initramfs ARTIFACTS (asus_rt-ax52, asus_rt-ax57m, openwrt_one) when CONFIG_TARGET_ROOTFS_INITRAMFS is disabled (PassWall builds)
    for ax_dev in ("asus_rt-ax52", "asus_rt-ax57m"):
        m_ax = re.search(rf"(define Device/{re.escape(ax_dev)}\b.*?\nendef)", mk_txt, re.S)
        if m_ax and "CONFIG_TARGET_ROOTFS_INITRAMFS" not in m_ax.group(1):
            ablk = m_ax.group(1)
            ablk_new = re.sub(
                r"(ifeq \(\$\(IB\),\)\n)([ \t]*ARTIFACTS\s*:=\s*initramfs\.trx\n.*?\n)(endif)",
                r"\1ifneq ($(CONFIG_TARGET_ROOTFS_INITRAMFS),)\n\2endif\n\3",
                ablk,
                flags=re.S,
            )
            if ablk_new != ablk:
                mk_txt = mk_txt[:m_ax.start()] + ablk_new + mk_txt[m_ax.end():]
                print(f"  [FIXED] Guarded ARTIFACTS := initramfs.trx with CONFIG_TARGET_ROOTFS_INITRAMFS on Device/{ax_dev}.")

    m_ow1 = re.search(r"(define Device/openwrt_one\b.*?\nendef)", mk_txt, re.S)
    if m_ow1 and "CONFIG_TARGET_ROOTFS_INITRAMFS" not in m_ow1.group(1):
        oblk = m_ow1.group(1)
        oblk_new = re.sub(
            r"([ \t]*ARTIFACTS\s*:=\s*\\\n(?:[ \t]*[^\n]+\\\n)*[ \t]*factory\.ubi[^\n]*\n)",
            r"ifneq ($(CONFIG_TARGET_ROOTFS_INITRAMFS),)\n\1endif\n",
            oblk,
        )
        if oblk_new != oblk:
            mk_txt = mk_txt[:m_ow1.start()] + oblk_new + mk_txt[m_ow1.end():]
            print("  [FIXED] Guarded initramfs-dependent ARTIFACTS with CONFIG_TARGET_ROOTFS_INITRAMFS on Device/openwrt_one.")

    # Guard unguarded initramfs-kernel.bin in IMAGES := (e.g. wavlink_wl-wn586x3b) when CONFIG_TARGET_ROOTFS_INITRAMFS is disabled
    mk_txt_wl = re.sub(
        r"(IMAGES\s*:=\s*(?!.*CONFIG_TARGET_ROOTFS_INITRAMFS)[^\n]*?)\binitramfs-kernel\.bin\b",
        r"\1$(if $(CONFIG_TARGET_ROOTFS_INITRAMFS),initramfs-kernel.bin)",
        mk_txt,
    )
    if mk_txt_wl != mk_txt:
        mk_txt = mk_txt_wl
        print("  [FIXED] Guarded initramfs-kernel.bin in IMAGES with CONFIG_TARGET_ROOTFS_INITRAMFS in filogic.mk.")

    # Guard IMAGE/factory.bin blocks that pack $(KERNEL_INITRAMFS_IMAGE) (e.g. tplink_tl-7dr7230-v1) so disabled initramfs never emits 10KB empty factory.bin
    def _guard_initramfs_factory(m_blk):
        blk = m_blk.group(0)
        if "KERNEL_INITRAMFS_IMAGE" in blk and "IMAGE/factory.bin" in blk and "CONFIG_TARGET_ROOTFS_INITRAMFS" not in blk:
            blk_new = re.sub(
                r"([ \t]*IMAGES\s*\+=\s*factory\.bin\s*\n[ \t]*IMAGE/factory\.bin\s*:=\s*(?:[^\n]*\\\n)*[^\n]*\n)",
                r"ifneq ($(CONFIG_TARGET_ROOTFS_INITRAMFS),)\n\1endif\n",
                blk,
            )
            if blk_new != blk:
                print("  [FIXED] Guarded KERNEL_INITRAMFS_IMAGE factory.bin with CONFIG_TARGET_ROOTFS_INITRAMFS.")
                return blk_new
        return blk
    mk_txt = re.sub(r"define Device/[^\n]+\n.*?\nendef", _guard_initramfs_factory, mk_txt, flags=re.S)

    # B5. Move vendor post-packers (iptime-crc32, zyimage, zyxel-nwa-fit-filogic, netgear-encrypted-factory) BEFORE check-size
    # so Build/check-size's 'rm -f $@' on oversized images never crashes a downstream packer with 'No such file or directory'
    mk_fixed_pipe = re.sub(
        r"\|\s*(check-size(?:\s+\$\$+\(IMAGE_SIZE\))?)\s*\|\s*((?:iptime-crc32|zyimage|zyxel-nwa-fit-filogic|netgear-encrypted-factory)[^\n|\\]*)",
        lambda m: f"| {m.group(2).strip()} | {m.group(1).strip()}",
        mk_txt,
    )
    if mk_fixed_pipe != mk_txt:
        mk_txt = mk_fixed_pipe
        print("  [FIXED] Reordered vendor post-packers (iptime-crc32/zyimage/zyxel/netgear) before check-size in filogic.mk.")

    if mk_txt != orig_mk:
        with open(filogic_mk, "w", encoding="utf-8", newline="\n") as f:
            f.write(mk_txt)

# A. Enforce sdmc,mt3053 in NAND upgrade hooks (WITHOUT Xiaomi 128MB fw_setenv mtdparts) ONLY when Device/sdmc_mt3053 is part of this branch
plat_sh = "target/linux/mediatek/filogic/base-files/lib/upgrade/platform.sh"
if has_sdmc_mt3053 and os.path.isfile(plat_sh):
    with open(plat_sh, "r", encoding="utf-8") as f:
        s = f.read()
    orig = s
    # Hook 1 (REMOVED): Never attach sdmc,mt3053 to Xiaomi 128MB nmbm0 fw_setenv mtdparts!
    s = re.sub(
        r"[ \t]*sdmc,mt3053\|\\\n(?=[ \t]*xiaomi,mi-router-ax3000t\|\\\n(?:.*\n){0,4}?[ \t]*fw_setenv mtdparts)",
        "",
        s,
    )
    # Hook 2: platform_do_upgrade CI_KERN_UBIPART
    m_upg = re.search(r"([ \t]*xiaomi,mi-router-ax3000t\|\\\n(?:.*\n){0,4}?[ \t]*CI_KERN_UBIPART=)", s)
    if m_upg:
        window_start = max(0, m_upg.start() - 120)
        if "sdmc,mt3053" not in s[window_start:m_upg.end()]:
            s = s[:m_upg.start()] + "\tsdmc,mt3053|\\\n" + s[m_upg.start():]
            print("  [FIXED] Restored sdmc,mt3053 -> CI_KERN_UBIPART=ubi_kernel in platform.sh")
    # Hook 3: platform_pre_upgrade xiaomi_initial_setup
    m_pre = re.search(r"([ \t]*xiaomi,mi-router-ax3000t\|\\\n(?:.*\n){0,4}?[ \t]*xiaomi_initial_setup)", s)
    if m_pre:
        window_start = max(0, m_pre.start() - 120)
        if "sdmc,mt3053" not in s[window_start:m_pre.end()]:
            s = s[:m_pre.start()] + "\tsdmc,mt3053|\\\n" + s[m_pre.start():]
            print("  [FIXED] Restored sdmc,mt3053 -> xiaomi_initial_setup in platform.sh")
    if s != orig:
        with open(plat_sh, "w", encoding="utf-8", newline="\n") as f:
            f.write(s)
    if s.count("sdmc,mt3053") < 2:
        print(f"[FATAL] sdmc,mt3053 appears only {s.count('sdmc,mt3053')} time(s) in {plat_sh} (expected >= 2)!", file=sys.stderr)
        sys.exit(1)
    print(f"  [PASS] {plat_sh}: sdmc,mt3053 verified in safe NAND upgrade hooks (Xiaomi 128MB mtdparts detached).")
else:
    print("  [SKIP] Target branch does not build MediaTek sdmc_mt3053 (Qualcomm-only branch).")
PYEOF

echo "=========================================================="
echo ">> [3/4] Updating & Installing OpenWrt Feeds..."
echo "=========================================================="
# Upstream syncs can restore the legacy modem feed. Keep it out before indexing.
for feeds_file in feeds.conf feeds.conf.default; do
  if [ -f "$feeds_file" ]; then
    sed -i -E '/^[[:space:]]*src-[^[:space:]]+[[:space:]]+(qmodem[[:space:]]|[^[:space:]]+[[:space:]]+[^[:space:]]*\/QModem([.;/[:space:]]|$))/Id' "$feeds_file"
  fi
done
if [ -f feeds.lock ]; then
  echo ">> [FEEDS LOCK] Enforcing locked feed commits from feeds.lock..."
  python3 - << 'PYLOCK'
import os, re, shutil, subprocess, sys

locks = {}
with open("feeds.lock", "r", encoding="utf-8") as f:
    for raw in f:
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split()
        if len(parts) >= 2 and re.fullmatch(r"[0-9a-f]{40}", parts[1]):
            locks[parts[0]] = parts[1]

out_lines = []
with open("feeds.conf.default", "r", encoding="utf-8") as f:
    for raw in f:
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split()
        if len(parts) < 3 or not parts[0].startswith("src-git"):
            out_lines.append(raw)
            continue
        ftype, fname, spec = parts[0], parts[1], parts[2]
        if fname not in locks:
            print(f"[FATAL] Feed '{fname}' missing 40-hex SHA in feeds.lock!", file=sys.stderr)
            sys.exit(1)
        url = spec.split(";", 1)[0].split("^", 1)[0]
        sha = locks[fname]
        # Strip ;branch before appending ^sha40 (scripts/feeds splits ';' before '^')
        out_lines.append(f"src-git {fname} {url}^{sha}\n")
        feed_dir = os.path.join("feeds", fname)
        if os.path.isdir(feed_dir):
            cur = subprocess.run(["git", "-C", feed_dir, "rev-parse", "HEAD"], capture_output=True, text=True)
            if cur.returncode != 0 or cur.stdout.strip().lower() != sha:
                shutil.rmtree(feed_dir, ignore_errors=True)

with open("feeds.conf", "w", encoding="utf-8", newline="\n") as f:
    f.writelines(out_lines)
PYLOCK
fi
./scripts/feeds update -a || ./scripts/feeds update -f -a
if [ -f feeds.lock ]; then
  python3 - << 'PYVERIFY'
import re, subprocess, sys
with open("feeds.lock", "r", encoding="utf-8") as f:
    for raw in f:
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split()
        if len(parts) >= 2 and re.fullmatch(r"[0-9a-f]{40}", parts[1]):
            fname, sha = parts[0], parts[1]
            cur = subprocess.run(["git", "-C", f"feeds/{fname}", "rev-parse", "HEAD"], capture_output=True, text=True)
            if cur.returncode != 0 or cur.stdout.strip().lower() != sha:
                print(f"[FATAL] Feed '{fname}' HEAD={cur.stdout.strip()} != locked {sha}!", file=sys.stderr)
                sys.exit(1)
print("  [PASS] All feeds verified against feeds.lock SHAs.")
PYVERIFY
fi
ACTIVE_FEEDS_CONF="feeds.conf.default"
[ -f feeds.conf ] && ACTIVE_FEEDS_CONF="feeds.conf"
while read -r ftype fname _rest; do
  case "$ftype" in src-*) ;; *) continue ;; esac
  [ -n "$fname" ] || continue
  if [ ! -s "feeds/${fname}.index" ]; then
    echo "[FATAL] Feed '${fname}' failed to update (missing/empty feeds/${fname}.index)!" >&2
    exit 1
  fi
done < "$ACTIVE_FEEDS_CONF"

# Optimize mtwifi.uc wireless defaults (US, noscan=1, whnat=1)
MTWIFI_UC="package/mtk/applications/mtwifi-cfg-ucode/files/lib/wifi/mtwifi.uc"
if [ -f "$MTWIFI_UC" ]; then
  sed -i 's/"country": "CN",/"country": "US",/g' "$MTWIFI_UC"
  if ! grep -q '"whnat": 1' "$MTWIFI_UC"; then
    sed -i 's/"noscan": defs\.htbsscoex,/"noscan": 1,\n        "whnat": 1,/g' "$MTWIFI_UC"
  fi
fi

# Keep all configured interfaces (including down/unaddressed duydoan5g modems) visible in LuCI Network->Interfaces management grid

if [ -f feeds/packages/net/haproxy/Makefile ]; then
  sed -i '/USE_QUIC=1/d; /USE_QUIC_OPENSSL_COMPAT=1/d' feeds/packages/net/haproxy/Makefile
fi

# Upstream immortalwrt/packages switched shadowsocks-rust 1.24.0 to cargo-vendor-github without publishing
# shadowsocks-rust-1.24.0-vendor.tar.zst on mirrors, and zstd 1.6.0 + cargo 1.99.1 deterministically produces
# 542396b6... instead of the stale 27ab5b2a... hash (PKG_VENDOR_HASH still verifies upstream GitHub source).
if [ -f feeds/packages/net/shadowsocks-rust/Makefile ] \
   && grep -qx 'PKG_VERSION:=1\.24\.0' feeds/packages/net/shadowsocks-rust/Makefile \
   && grep -qx 'PKG_SOURCE_PROTO:=cargo-vendor-github' feeds/packages/net/shadowsocks-rust/Makefile \
   && grep -qx 'PKG_HASH:=27ab5b2afac5dbd037e08767efada6ca38a6a64e72ce05358f7ca7fe9e4ca895' feeds/packages/net/shadowsocks-rust/Makefile; then
  sed -i 's/^PKG_HASH:=27ab5b2afac5dbd037e08767efada6ca38a6a64e72ce05358f7ca7fe9e4ca895$/PKG_HASH:=542396b6facd6af130920fe792a57df2c6d8be08e5eadcf5e87806ee4d6c30f9/' feeds/packages/net/shadowsocks-rust/Makefile
  echo "  [FIXED] Updated stale shadowsocks-rust 1.24.0 cargo-vendor PKG_HASH for zstd 1.6.0 / cargo 1.99.1."
fi

# Configure PassWall 2 (Lean Single-Core Sing-Box + Pure Nftables + 100% Vietnamese UI) before feed indexing
if [ -d feeds/passwall2/luci-app-passwall2 ]; then
  echo ">> [PassWall 2] Injecting 100% Vietnamese translation (luci-i18n-passwall2-vi) & Sing-Box lean defaults..."
  if [ -f .github/assets/passwall2.vi.po ]; then
    mkdir -p feeds/passwall2/luci-app-passwall2/po/vi
    cp -f .github/assets/passwall2.vi.po feeds/passwall2/luci-app-passwall2/po/vi/passwall2.po
  fi
  python3 - << 'PW2_EOF'
import os, re

base = "feeds/passwall2/luci-app-passwall2"

# 1. Lock Kconfig defaults to Sing-Box only & disable redundant cores/plugins by default
mk = os.path.join(base, "Makefile")
if os.path.isfile(mk):
    with open(mk, "r", encoding="utf-8") as f:
        s = f.read()
    s = re.sub(r"default PACKAGE_\$\(PKG_NAME\)_Basic_Core_All[^\n]*", "default PACKAGE_$(PKG_NAME)_Basic_Core_SingBox", s)
    s = s.replace("default PACKAGE_$(PKG_NAME)_Basic_Core_Xray", "default PACKAGE_$(PKG_NAME)_Basic_Core_SingBox")
    for opt in ("INCLUDE_Haproxy", "INCLUDE_Shadowsocks_Rust_Client", "INCLUDE_ShadowsocksR_Libev_Client", "INCLUDE_Simple_Obfs", "INCLUDE_V2ray_Plugin"):
        s = re.sub(rf"(config PACKAGE_\$\(PKG_NAME\)_{opt}\n(?:[^\n]+\n)*?\t)default y[^\n]*", r"\1default n", s)
    with open(mk, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)

# 2. Switch default examplenode & rulenode from 'Xray' to 'sing-box' so Sing-Box-only builds work out of the box
def_cfg = os.path.join(base, "root/usr/share/passwall2/0_default_config")
if os.path.isfile(def_cfg):
    with open(def_cfg, "r", encoding="utf-8") as f:
        s = f.read()
    s = s.replace("\toption type 'Xray'", "\toption type 'sing-box'")
    s = s.replace("\toption transport 'raw'", "\toption transport 'tcp'")
    with open(def_cfg, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)

# 3. Use global Cloudflare DoH (1.1.1.1) instead of China AliDNS (223.5.5.5) for Sing-Box ECH lookups
sb_lua = os.path.join(base, "luasrc/passwall2/util_sing-box.lua")
if os.path.isfile(sb_lua):
    with open(sb_lua, "r", encoding="utf-8") as f:
        s = f.read()
    s = s.replace('server = "223.5.5.5"', 'server = "1.1.1.1"')
    with open(sb_lua, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)

# 4. Fix APK 0-byte .list false warning for built-in/kmod nftables dependencies on ImmortalWrt 25.12 & SNAPSHOT
app_sh = os.path.join(base, "root/usr/share/passwall2/app.sh")
if os.path.isfile(app_sh):
    with open(app_sh, "r", encoding="utf-8") as f:
        s = f.read()
    s = s.replace(
        'if [ ! -s "${file_path}/${pkg}${file_ext}" ]; then',
        'if [ ! -e "${file_path}/${pkg}${file_ext}" ] && ! grep -qx "P:${pkg}" /lib/apk/db/installed 2>/dev/null; then',
    )
    with open(app_sh, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)
PW2_EOF
  if [ -d feeds/luci/applications/luci-app-passwall2 ]; then
    rm -rf feeds/luci/applications/luci-app-passwall2
    ./scripts/feeds update -i luci
  fi
  ./scripts/feeds update -i passwall2
fi

# Prevent MULTI_PROFILE MediaTek image assembly failures by filtering only preloader/fip ARTIFACTS while preserving factory.ubi & other factory images
python3 - << 'PYEOF'
import os, re
drop_art_re = re.compile(r"(?:^|[-_])(?:preloader(?:[-_]8g)?\.bin|bl31-uboot\.fip|sdcard(?:[-_]8g)?\.img\.gz)$")
for mk in ("target/linux/mediatek/image/filogic.mk", "target/linux/mediatek/image/filogic-ext.mk", "target/linux/mediatek/image/mt7622.mk"):
    if not os.path.isfile(mk):
        continue
    with open(mk, "r", encoding="utf-8") as f:
        mk_raw = f.read()
    mk_raw = re.sub(
        r"\|\s*(check-size(?:\s+\$\$+\(IMAGE_SIZE\))?)\s*\|\s*((?:iptime-crc32|zyimage|zyxel-nwa-fit-filogic|netgear-encrypted-factory)[^\n|\\]*)",
        lambda m: f"| {m.group(2).strip()} | {m.group(1).strip()}",
        mk_raw,
    )
    lines = mk_raw.splitlines(keepends=True)
    out = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        m_list = re.match(r"^(\s*ARTIFACTS\s*[+:]=\s*)(.*)$", ln)
        if m_list:
            buf = [ln]
            while buf[-1].rstrip("\r\n").endswith("\\") and i + 1 < len(lines):
                i += 1
                buf.append(lines[i])
            raw_rhs = " ".join(x.rstrip("\r\n").rstrip("\\") for x in [m_list.group(2)] + buf[1:])
            toks = [t for t in raw_rhs.split() if t and not drop_art_re.search(t)]
            if toks:
                out.append(f"{m_list.group(1)}{' '.join(toks)}\n")
            i += 1
            continue
        if re.match(r"^\s*ARTIFACT/(?:[^\s:+]+[-_])?(?:preloader(?:[-_]8g)?\.bin|bl31-uboot\.fip|sdcard(?:[-_]8g)?\.img\.gz)\s*[+:]=.*", ln):
            while lines[i].rstrip("\r\n").endswith("\\") and i + 1 < len(lines):
                i += 1
            i += 1
            continue
        out.append(ln)
        i += 1
    with open(mk, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(out)

# Guard initramfs-dependent recovery.bin (ipq40xx ZTE MF28x) & initramfs-factory.bin (ramips mt7621) when CONFIG_TARGET_ROOTFS_INITRAMFS is disabled
ipq40_mk = "target/linux/ipq40xx/image/generic.mk"
if os.path.isfile(ipq40_mk):
    with open(ipq40_mk, "r", encoding="utf-8") as f:
        s40 = f.read()
    s40_new = re.sub(
        r"(IMAGES\s*\+=\s*factory\.bin)\s+recovery\.bin\b",
        r"\1 $(if $(CONFIG_TARGET_ROOTFS_INITRAMFS),recovery.bin)",
        s40,
    )
    if s40_new != s40:
        with open(ipq40_mk, "w", encoding="utf-8", newline="\n") as f:
            f.write(s40_new)
        print("  [FIXED] Guarded ZTE MF28x recovery.bin with CONFIG_TARGET_ROOTFS_INITRAMFS in ipq40xx/image/generic.mk.")

mt7621_mk = "target/linux/ramips/image/mt7621.mk"
if os.path.isfile(mt7621_mk):
    with open(mt7621_mk, "r", encoding="utf-8") as f:
        s21 = f.read()
    s21_new = re.sub(
        r"(ifeq \(\$\(IB\),\)\n)([ \t]*ARTIFACTS\s*:=\s*initramfs-factory\.bin\n(?:[ \t]*[^\n]+\n)+?)(endif)",
        r"\1ifneq ($(CONFIG_TARGET_ROOTFS_INITRAMFS),)\n\2endif\n\3",
        s21,
    )
    if s21_new != s21:
        with open(mt7621_mk, "w", encoding="utf-8", newline="\n") as f:
            f.write(s21_new)
        print("  [FIXED] Guarded ARTIFACTS := initramfs-factory.bin with CONFIG_TARGET_ROOTFS_INITRAMFS in ramips/image/mt7621.mk.")

for qmk in ("target/linux/qualcommax/image/ipq50xx.mk", "target/linux/qualcommax/image/ipq807x.mk"):
    if os.path.isfile(qmk):
        with open(qmk, "r", encoding="utf-8") as f:
            sq = f.read()
        sq_new = re.sub(
            r"\|\s*(check-size(?:\s+\$\$+\(IMAGE_SIZE\))?)\s*\|\s*((?:mercusys-fwup|zyxel-nwax10ax-fit)[^\n|\\]*)",
            lambda m: f"| {m.group(2).strip()} | {m.group(1).strip()}",
            sq,
        )
        if sq_new != sq:
            with open(qmk, "w", encoding="utf-8", newline="\n") as f:
                f.write(sq_new)
            print(f"  [FIXED] Reordered vendor post-packers before check-size in {qmk}.")
PYEOF

./scripts/feeds install -a
rm -f feeds.conf

for f in \
  feeds/nss_packages/qca-nss-ecm/Makefile \
  package/feeds/nss_packages/qca-nss-ecm/Makefile; do
  if [ -f "$f" ]; then
    sed -i 's/ECM_INTERFACE_RAWIP_ENABLE=y/ECM_INTERFACE_RAWIP_ENABLE=n/g' "$f"
  fi
done

for f in \
  feeds/nss_packages/qca-nss-crypto/Makefile \
  package/feeds/nss_packages/qca-nss-crypto/Makefile; do
  if [ -f "$f" ] && ! grep -q 'Wno-error=missing-prototypes' "$f"; then
    sed -i 's/-DCONFIG_NSS_DEBUG_LEVEL=4/-DCONFIG_NSS_DEBUG_LEVEL=4 -Wno-error=missing-prototypes/g' "$f"
    grep -q 'Wno-error=missing-prototypes' "$f" || { echo "::error::Failed to add -Wno-error=missing-prototypes to $f" >&2; exit 1; }
  fi
done

echo "=========================================================="
echo ">> [4/4] Pre-flight Shell Syntax Gate (Fail-Fast Recursive)..."
echo "=========================================================="
for xd in files/etc/init.d files/etc/uci-defaults files/usr/bin files/etc/hotplug.d \
          package/base-files/files/etc/uci-defaults package/base-files/files/usr/bin; do
  [ -d "$xd" ] && find "$xd" -type f -exec chmod +x {} + 2>/dev/null || true
done
for d in files/etc files/usr package/base-files/files/etc/uci-defaults package/base-files/files/usr/bin \
         package/luci-app-doanduy-modem/root target/linux/mediatek/filogic/base-files/lib/upgrade \
         target/linux/mediatek/filogic/base-files/etc target/linux/mediatek/mt7622/base-files \
         target/linux/ipq40xx/base-files/lib/upgrade target/linux/qualcommax/ipq50xx/base-files \
         target/linux/ramips/mt7621/base-files/lib/upgrade target/linux/qualcommax/base-files \
         target/linux/rockchip/armv8/base-files/etc/init.d target/linux/rockchip/armv8/base-files/etc/hotplug.d \
         target/linux/rockchip/armv8/base-files/etc/uci-defaults \
         target/linux/qualcommbe/base-files/etc/uci-defaults \
         target/linux/qualcommbe/ipq95xx/base-files/lib/upgrade target/linux/qualcommbe/ipq53xx/base-files/lib/upgrade \
         target/linux/qualcommbe/ipq95xx/base-files/etc/uci-defaults target/linux/qualcommbe/ipq53xx/base-files/etc/uci-defaults; do
  [ -d "$d" ] || continue
  while IFS= read -r sf; do
    [ -f "$sf" ] || continue
    case "$sf" in *.enc|*.json|*.conf|*.lua|*.js|*.css|*.htm*|*.dat|*.svg|*.png) continue ;; esac
    if head -n 1 "$sf" | grep -qE '^#!/(usr/)?bin/(ba)?sh'; then
      sh -n "$sf"
    elif echo "$sf" | grep -qE '/(uci-defaults|init\.d|hotplug\.d)/|platform\.sh$'; then
      sh -n "$sf"
    fi
  done << EOF_SF
$(find "$d" -type f | sort)
EOF_SF
done
echo "   [PASS] All uci-defaults, hotplug, embedded modem scripts & platform.sh passed recursive sh -n gate"
# [/VERIFIED-GOLDEN]
