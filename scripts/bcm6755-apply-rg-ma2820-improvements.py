#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# [VERIFIED-GOLDEN: bcm6755-rg-ma2820-direct-rom-v1 | 2027-01-01 | DO NOT MODIFY UNLESS TARGETED]
"""Apply verified RG-MA2820(T) hardware and 263-LEB UBI improvements to upstream tree.

Derived from forensic analysis of real AP_RGOS 11.9(4)B1B01 stock and live
r33-wifi-fixed2 mtd0 dumps (both 38,797,312 B = 296 PEBs, 263 reserved LEBs).
Idempotent and strictly scoped to googlesky/RG-MA2820-OpenWrt-Community@eff922eb.
"""

from __future__ import annotations

import pathlib
import sys


def replace_exact(path: pathlib.Path, old: str, new: str, marker: str) -> None:
    text = path.read_text(encoding="utf-8")
    if marker in text:
        print(f"[SKIP] {path.name}: already patched ({marker})")
        return
    if old not in text:
        raise AssertionError(f"Expected anchor not found in {path}: {old[:100]!r}")
    count = text.count(old)
    if count != 1:
        raise AssertionError(f"Expected 1 occurrence in {path}, found {count}: {old[:80]!r}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"[OK]   {path.name}: applied {marker}")


def patch_rg_ab_ubi(root: pathlib.Path) -> None:
    p = root / "tools/rg-ab-ubi-image.py"
    replace_exact(
        p,
        """# Preserve the stock total of 725 reserved LEBs.  The kernel-facing recovery
# root keeps volume ID 0; application roots are independently replaceable.
RECOVERY_LEBS = 256
SYSTEM_LEBS = 128
OVERLAY_LEBS = 186
METADATA_LEBS = 1
BOOTSTATE_LEBS = 1
FILESTRUCT_LEBS = 24
TOTAL_VOLUME_LEBS = (
    RECOVERY_LEBS
    + 2 * SYSTEM_LEBS
    + OVERLAY_LEBS
    + 2 * METADATA_LEBS
    + BOOTSTATE_LEBS
    + FILESTRUCT_LEBS
)
LAYOUT_VOLUME_ID = 0x7FFFEFFF""",
        """# RG-MA2820-LAYOUTS: match real AP_RGOS 11.9(4) 37 MiB mtd0 (263 LEBs / 296 PEBs)
# by default while retaining optional 725-LEB layout for expanded MTD devices.
LAYOUTS: dict[int, dict[str, int]] = {
    263: {
        "recovery": 30,
        "system": 88,
        "overlay": 30,
        "metadata": 1,
        "bootstate": 1,
        "filestruct": 24,
        "pad_pebs": 296,
    },
    725: {
        "recovery": 256,
        "system": 128,
        "overlay": 186,
        "metadata": 1,
        "bootstate": 1,
        "filestruct": 24,
        "pad_pebs": 0,
    },
}
RECOVERY_LEBS = 30
SYSTEM_LEBS = 88
OVERLAY_LEBS = 30
METADATA_LEBS = 1
BOOTSTATE_LEBS = 1
FILESTRUCT_LEBS = 24
TOTAL_VOLUME_LEBS = 263
LAYOUT_VOLUME_ID = 0x7FFFEFFF""",
        "# RG-MA2820-LAYOUTS",
    )

    replace_exact(
        p,
        """def ubi_crc(data: bytes) -> int:
    return zlib.crc32(data) ^ 0xFFFFFFFF


def verify_output(args: argparse.Namespace, expected_state: bytes) -> None:""",
        """def ubi_crc(data: bytes) -> int:
    return zlib.crc32(data) ^ 0xFFFFFFFF


def empty_ec_peb(erase_counter: int = 0) -> bytes:
    header = struct.pack(
        ">4sB3sQIII32s",
        b"UBI#",
        1,
        b"\\x00\\x00\\x00",
        erase_counter,
        MIN_IO_SIZE,
        2 * MIN_IO_SIZE,
        IMAGE_SEQUENCE,
        b"\\x00" * 32,
    )
    return header + struct.pack(">I", ubi_crc(header)) + b"\\xff" * (PEB_SIZE - 64)


def write_padded_mtd0(src_ubi: pathlib.Path, dst_path: pathlib.Path, pad_pebs: int) -> None:
    blob = src_ubi.read_bytes()
    if len(blob) % PEB_SIZE:
        raise ValueError("source UBI is not aligned to PEB_SIZE")
    cur_pebs = len(blob) // PEB_SIZE
    if cur_pebs > pad_pebs:
        raise ValueError(f"UBI has {cur_pebs} PEBs, exceeds pad target {pad_pebs}")
    if dst_path.exists():
        raise FileExistsError(f"refusing to overwrite {dst_path}")
    filler = empty_ec_peb(0)
    padded = blob + filler * (pad_pebs - cur_pebs)
    if len(padded) != pad_pebs * PEB_SIZE:
        raise AssertionError("padded mtd0 size mismatch")
    for peb_idx in range(pad_pebs):
        off = peb_idx * PEB_SIZE
        ec = padded[off : off + 64]
        if ec[:4] != b"UBI#" or struct.unpack_from(">I", ec, 60)[0] != ubi_crc(ec[:60]):
            raise ValueError(f"padded PEB {peb_idx} has invalid EC header/CRC")
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    dst_path.write_bytes(padded)
    print(f"wrote padded mtd0 {dst_path} ({len(padded)} bytes, {pad_pebs} PEBs, EC CRCs: PASS)")


def select_layout(layout_id: int) -> dict[str, int]:
    spec = LAYOUTS[layout_id]
    total = (
        spec["recovery"]
        + 2 * spec["system"]
        + spec["overlay"]
        + 2 * spec["metadata"]
        + spec["bootstate"]
        + spec["filestruct"]
    )
    if total != layout_id:
        raise AssertionError(f"layout {layout_id} sums to {total}")
    return spec


def verify_output(args: argparse.Namespace, expected_state: bytes, spec: dict[str, int]) -> None:""",
        "def write_padded_mtd0(",
    )

    replace_exact(
        p,
        """    expected_table = {
        0: (RECOVERY_LEBS, 1, "rootfs_ubifs"),
        1: (METADATA_LEBS, 1, "METADATA"),
        2: (METADATA_LEBS, 1, "METADATACOPY"),
        3: (OVERLAY_LEBS, 1, "rootfs_data"),
        4: (SYSTEM_LEBS, 1, "system_a"),
        5: (SYSTEM_LEBS, 1, "system_b"),
        6: (BOOTSTATE_LEBS, 1, "bootstate"),
        10: (FILESTRUCT_LEBS, 2, "filestruct_full.bin"),
    }""",
        """    expected_table = {
        0: (spec["recovery"], 1, "rootfs_ubifs"),
        1: (spec["metadata"], 1, "METADATA"),
        2: (spec["metadata"], 1, "METADATACOPY"),
        3: (spec["overlay"], 1, "rootfs_data"),
        4: (spec["system"], 1, "system_a"),
        5: (spec["system"], 1, "system_b"),
        6: (spec["bootstate"], 1, "bootstate"),
        10: (spec["filestruct"], 2, "filestruct_full.bin"),
    }""",
        'spec["recovery"], 1, "rootfs_ubifs"',
    )

    replace_exact(
        p,
        """def command_build(args: argparse.Namespace) -> int:
    if TOTAL_VOLUME_LEBS != 725:
        raise AssertionError("volume allocation no longer matches stock")
    require_image(args.recovery, RECOVERY_LEBS * LEB_SIZE, "recovery")
    require_image(args.system_a, SYSTEM_LEBS * LEB_SIZE, "system A")
    if args.system_b is not None:
        require_image(args.system_b, SYSTEM_LEBS * LEB_SIZE, "system B")
    if args.active == "b" and args.system_b is None:
        raise ValueError("active slot B requires --system-b")
    require_image(args.metadata, LEB_SIZE, "METADATA")
    require_image(args.metadata_copy, LEB_SIZE, "METADATACOPY")
    require_image(args.filestruct, FILESTRUCT_LEBS * LEB_SIZE, "filestruct")""",
        """def command_build(args: argparse.Namespace) -> int:
    spec = select_layout(args.layout)
    rec_lebs = spec["recovery"]
    sys_lebs = spec["system"]
    ovl_lebs = spec["overlay"]
    meta_lebs = spec["metadata"]
    bs_lebs = spec["bootstate"]
    fs_lebs = spec["filestruct"]
    require_image(args.recovery, rec_lebs * LEB_SIZE, "recovery")
    require_image(args.system_a, sys_lebs * LEB_SIZE, "system A")
    if args.system_b is not None:
        require_image(args.system_b, sys_lebs * LEB_SIZE, "system B")
    if args.active == "b" and args.system_b is None:
        raise ValueError("active slot B requires --system-b")
    require_image(args.metadata, meta_lebs * LEB_SIZE, "METADATA")
    require_image(args.metadata_copy, meta_lebs * LEB_SIZE, "METADATACOPY")
    require_image(args.filestruct, fs_lebs * LEB_SIZE, "filestruct")""",
        "spec = select_layout(args.layout)",
    )

    replace_exact(
        p,
        """                    RECOVERY_LEBS,
                    args.recovery.resolve(),
                ),
                section(
                    "metadata",
                    1,
                    "METADATA",
                    "dynamic",
                    METADATA_LEBS,
                    args.metadata.resolve(),
                ),
                section(
                    "metadata_copy",
                    2,
                    "METADATACOPY",
                    "dynamic",
                    METADATA_LEBS,
                    args.metadata_copy.resolve(),
                ),
                section("overlay", 3, "rootfs_data", "dynamic", OVERLAY_LEBS),
                section(
                    "system_a",
                    4,
                    "system_a",
                    "dynamic",
                    SYSTEM_LEBS,
                    args.system_a.resolve(),
                ),
                section(
                    "system_b",
                    5,
                    "system_b",
                    "dynamic",
                    SYSTEM_LEBS,
                    args.system_b.resolve() if args.system_b else None,
                ),
                section(
                    "bootstate",
                    6,
                    "bootstate",
                    "dynamic",
                    BOOTSTATE_LEBS,
                    state_path,
                ),
                section(
                    "filestruct",
                    10,
                    "filestruct_full.bin",
                    "static",
                    FILESTRUCT_LEBS,""",
        """                    rec_lebs,
                    args.recovery.resolve(),
                ),
                section(
                    "metadata",
                    1,
                    "METADATA",
                    "dynamic",
                    meta_lebs,
                    args.metadata.resolve(),
                ),
                section(
                    "metadata_copy",
                    2,
                    "METADATACOPY",
                    "dynamic",
                    meta_lebs,
                    args.metadata_copy.resolve(),
                ),
                section("overlay", 3, "rootfs_data", "dynamic", ovl_lebs),
                section(
                    "system_a",
                    4,
                    "system_a",
                    "dynamic",
                    sys_lebs,
                    args.system_a.resolve(),
                ),
                section(
                    "system_b",
                    5,
                    "system_b",
                    "dynamic",
                    sys_lebs,
                    args.system_b.resolve() if args.system_b else None,
                ),
                section(
                    "bootstate",
                    6,
                    "bootstate",
                    "dynamic",
                    bs_lebs,
                    state_path,
                ),
                section(
                    "filestruct",
                    10,
                    "filestruct_full.bin",
                    "static",
                    fs_lebs,""",
        'section("overlay", 3, "rootfs_data", "dynamic", ovl_lebs),',
    )

    replace_exact(
        p,
        """    verify_output(args, initial_state)
    print(f"wrote {args.output} ({len(blob)} bytes, {len(blob) // PEB_SIZE} PEBs)")
    print(
        "volume allocation: "
        f"recovery={RECOVERY_LEBS}, system_a={SYSTEM_LEBS}, "
        f"system_b={SYSTEM_LEBS}, overlay={OVERLAY_LEBS}, metadata=2, "
        f"bootstate={BOOTSTATE_LEBS}, filestruct={FILESTRUCT_LEBS}, "
        f"total={TOTAL_VOLUME_LEBS} LEBs"
    )
    return 0""",
        """    verify_output(args, initial_state, spec)
    print(f"wrote {args.output} ({len(blob)} bytes, {len(blob) // PEB_SIZE} PEBs)")
    print(
        "volume allocation: "
        f"recovery={rec_lebs}, system_a={sys_lebs}, "
        f"system_b={sys_lebs}, overlay={ovl_lebs}, metadata={2 * meta_lebs}, "
        f"bootstate={bs_lebs}, filestruct={fs_lebs}, "
        f"total={args.layout} LEBs"
    )
    if args.pad_mtd0_output is not None:
        pad_pebs = args.pad_pebs if args.pad_pebs is not None else spec["pad_pebs"]
        if not pad_pebs:
            raise ValueError("--pad-mtd0-output requires --pad-pebs for this layout")
        write_padded_mtd0(args.output, args.pad_mtd0_output, pad_pebs)
    return 0""",
        "verify_output(args, initial_state, spec)",
    )

    replace_exact(
        p,
        """    top.add_argument(
        "--ubinize",
        type=pathlib.Path,
        default=pathlib.Path("openwrt/staging_dir/host/bin/ubinize"),
    )""",
        """    top.add_argument(
        "--ubinize",
        type=pathlib.Path,
        default=pathlib.Path("openwrt/staging_dir/host/bin/ubinize"),
    )
    top.add_argument("--layout", type=int, choices=sorted(LAYOUTS), default=263)
    top.add_argument("--pad-mtd0-output", type=pathlib.Path)
    top.add_argument("--pad-pebs", type=int)""",
        '"--pad-mtd0-output"',
    )


def patch_build_scripts(root: pathlib.Path) -> None:
    from_stock = root / "tools/build-community-from-stock.sh"
    replace_exact(
        from_stock,
        """UBINIZE=${UBINIZE:-$project_dir/openwrt/staging_dir/host/bin/ubinize} \\
\t"$project_dir/tools/build-community-release.sh" \\
\t"$version" "$output_dir" "$runtime_root" \\
\t"$temporary/vendor-root" "$volume_dir\"""",
        """# RG-MA2820-AUTO-LAYOUT: detect stock donor reserved LEB total (263 vs 725).
if [ -z "${RG_UBI_LAYOUT:-}" ]; then
\tRG_UBI_LAYOUT=$(python3 - "$stock_ubi" <<'PY'
import struct, sys
data = open(sys.argv[1], "rb").read()
total = 0
for off in range(0, len(data), 131072):
    blk = data[off:off+131072]
    if blk[:4] != b"UBI#":
        continue
    vid_off, data_off = struct.unpack_from(">II", blk, 16)
    vid = blk[vid_off:vid_off+64]
    if vid[:4] != b"UBI!":
        continue
    vol_id, lnum = struct.unpack_from(">II", vid, 8)
    if vol_id == 0x7fffefff and lnum == 0:
        pay = blk[data_off:]
        for idx in range(128):
            r_pebs = struct.unpack_from(">I", pay, idx * 172)[0]
            total += r_pebs
        break
print(263 if total <= 263 else 725)
PY
)
fi
RG_UBI_LAYOUT="$RG_UBI_LAYOUT" \\
UBINIZE=${UBINIZE:-$project_dir/openwrt/staging_dir/host/bin/ubinize} \\
\t"$project_dir/tools/build-community-release.sh" \\
\t"$version" "$output_dir" "$runtime_root" \\
\t"$temporary/vendor-root" "$volume_dir\"""",
        "# RG-MA2820-AUTO-LAYOUT",
    )

    rel_sh = root / "tools/build-community-release.sh"
    replace_exact(
        rel_sh,
        """ubi_image=$output_dir/rg-ma2820t-community-$version.ubi
web_image=$output_dir/RG-MA2820T-OpenWrt-Community-$version-web.bin""",
        """# RG-MA2820-RELEASE-LAYOUT
ubi_layout=${RG_UBI_LAYOUT:-263}
case "$ubi_layout" in 263|725) ;; *) echo "invalid RG_UBI_LAYOUT: $ubi_layout" >&2; exit 2 ;; esac
ubi_image=$output_dir/rg-ma2820t-community-$version.ubi
mtd0_image=$output_dir/rg-ma2820t-community-$version-mtd0-rootfs.bin
web_image=$output_dir/RG-MA2820T-OpenWrt-Community-$version-web.bin""",
        "# RG-MA2820-RELEASE-LAYOUT",
    )

    replace_exact(
        rel_sh,
        """python3 "$project_dir/tools/rg-ab-ubi-image.py" \\
\t--recovery "$recovery_image" \\
\t--system-a "$system_image" \\
\t--active a --metadata "$metadata" --metadata-copy "$metadata_copy" \\
\t--filestruct "$filestruct" --output "$ubi_image" --ubinize "$ubinize\"""",
        """ubi_extra_args=(--layout "$ubi_layout")
if [ "$ubi_layout" = 263 ]; then
\tubi_extra_args+=(--pad-mtd0-output "$mtd0_image" --pad-pebs 296)
fi
python3 "$project_dir/tools/rg-ab-ubi-image.py" \\
\t--recovery "$recovery_image" \\
\t--system-a "$system_image" \\
\t--active a --metadata "$metadata" --metadata-copy "$metadata_copy" \\
\t--filestruct "$filestruct" --output "$ubi_image" --ubinize "$ubinize" \\
\t"${ubi_extra_args[@]}\"""",
        'ubi_extra_args=(--layout "$ubi_layout")',
    )


def patch_runtime_fixes(root: pathlib.Path) -> None:
    # (a) write_factory_config return 0 + (b) disable broken FT-SAE on Broadcom BCA 17.10
    wifi = root / "hybrid-overlay/etc/init.d/rg-ma2820-wifi"
    replace_exact(
        wifi,
        '\t\t\t[ "$fast_transition" = 0 ] || key_mgmt="$key_mgmt FT-SAE"',
        '\t\t\t# RG_FT_SAE_DISABLED: Broadcom BCA 17.10 drops FT-SAE; keep WPA3 SAE.\n\t\t\t:',
        "# RG_FT_SAE_DISABLED",
    )
    replace_exact(
        wifi,
        '\t\t\t[ "$fast_transition" = 0 ] || key_mgmt="$key_mgmt FT-PSK FT-SAE"',
        '\t\t\t# RG_FT_SAE_MIXED_DISABLED: keep FT-PSK only in mixed mode.\n\t\t\t[ "$fast_transition" = 0 ] || key_mgmt="$key_mgmt FT-PSK"',
        "# RG_FT_SAE_MIXED_DISABLED",
    )
    replace_exact(
        wifi,
        '\t\t[ "$ROAMING" = 1 ] && emit_roaming\n\t} > "$config"\n}',
        '\t\t[ "$ROAMING" = 1 ] && emit_roaming\n\t} > "$config"\n\treturn 0 # RG_WIFI_RC0\n}',
        "# RG_WIFI_RC0",
    )

    test_wifi = root / "tests/test-wifi-profile.sh"
    replace_exact(
        test_wifi,
        "grep -qx 'wpa_key_mgmt=SAE FT-SAE' \"$config_5g\"",
        "grep -qx 'wpa_key_mgmt=SAE' \"$config_5g\"\n! grep -q 'FT-SAE' \"$config_5g\"",
        "! grep -q 'FT-SAE'",
    )

    # (c) uhttpd strips custom HTTP_X_RG_* CGI headers: dual-send & dual-read
    cluster_cli = root / "community-overlay/usr/sbin/rg-ma2820-cluster"
    replace_exact(
        cluster_cli,
        """\tlet args = [ FETCH, '-4', '-q', '-T', timeout, '-O', output,
\t\t`--header=X-RG-Cluster: ${config.CLUSTER_ID}`,
\t\t`--header=X-RG-Nonce: ${nonce}`,
\t\t`--header=X-RG-Signature: ${signature}` ];""",
        """\t/* RG_UHTTPD_HDR_COMPAT: send standard + uhttpd-safe headers. */
\tlet args = [ FETCH, '-4', '-q', '-T', timeout, '-O', output,
\t\t`--header=X-RG-Cluster: ${config.CLUSTER_ID}`,
\t\t`--header=X-RG-Nonce: ${nonce}`,
\t\t`--header=X-RG-Signature: ${signature}`,
\t\t`--header=Origin: ${config.CLUSTER_ID}`,
\t\t`--header=Referer: ${nonce}`,
\t\t`--header=User-Agent: ${signature}` ];""",
        "RG_UHTTPD_HDR_COMPAT",
    )

    cluster_cgi = root / "community-overlay/www/cgi-bin/rg-ma2820-cluster"
    replace_exact(
        cluster_cgi,
        """let nonce = lc(getenv('HTTP_X_RG_NONCE') || '');
let signature = lc(getenv('HTTP_X_RG_SIGNATURE') || '');
let cluster = lc(getenv('HTTP_X_RG_CLUSTER') || '');
let length_value = +(getenv('CONTENT_LENGTH') || 0);

if (!match(nonce, /^[0-9a-f]{32}$/) || !match(signature, /^[0-9a-f]{64}$/) ||
    cluster != config.CLUSTER_ID)
\treply(401, { error: 'invalid_authentication' });
if (length_value < 0 || length_value > MAX_BODY)
\treply(400, { error: 'invalid_body_size' });
let body = length_value ? stdin.read(length_value) : '';
if (length(body) != length_value)
\treply(400, { error: 'incomplete_body' });""",
        """/* RG_UHTTPD_CGI_COMPAT: accept X-RG-* or uhttpd-preserved headers. */
let nonce = lc(getenv('HTTP_X_RG_NONCE') || getenv('HTTP_REFERER') || '');
let signature = lc(getenv('HTTP_X_RG_SIGNATURE') || getenv('HTTP_USER_AGENT') || '');
let cluster = lc(getenv('HTTP_X_RG_CLUSTER') || getenv('HTTP_ORIGIN') || '');
let length_header = getenv('CONTENT_LENGTH');
let length_value = length_header != null && length_header != '' ? +length_header : -1;

if (!match(nonce, /^[0-9a-f]{32}$/) || !match(signature, /^[0-9a-f]{64}$/) ||
    cluster != config.CLUSTER_ID)
\treply(401, { error: 'invalid_authentication' });
if (length_value > MAX_BODY)
\treply(400, { error: 'invalid_body_size' });
let body = length_value >= 0 ? (length_value ? stdin.read(length_value) : '') : stdin.read('all');
if (length_value >= 0 && length(body) != length_value)
\treply(400, { error: 'incomplete_body' });""",
        "RG_UHTTPD_CGI_COMPAT",
    )

    # (d) ARP-first client IP lookup + keyword-based lladdr fallback
    wifi_status = root / "persistent-overlay/usr/sbin/rg-ma2820-wifi-status"
    replace_exact(
        wifi_status,
        """station_ip()
{
\tip -4 neigh show dev br-lan 2>/dev/null |
\t\tawk -v wanted="$1" 'tolower($5) == wanted { print $1; exit }'
}""",
        """station_ip()
{
\t# RG_ARP_IP_FIX_V1: query /proc/net/arp first, fallback to lladdr scan.
\tlocal wanted ipaddr
\twanted="$(printf '%s' "$1" | tr 'A-F' 'a-f')"
\tipaddr="$(awk -v wanted="$wanted" '
\t\tNR > 1 && tolower($4) == wanted && $6 == "br-lan" && $3 == "0x2" {
\t\t\tprint $1
\t\t\texit
\t\t}' /proc/net/arp 2>/dev/null)"
\tif [ -n "$ipaddr" ]; then
\t\tprintf '%s\\n' "$ipaddr"
\t\treturn 0
\tfi
\tip -4 neigh show dev br-lan 2>/dev/null |
\t\tawk -v wanted="$wanted" '{
\t\t\tmac = ""
\t\t\tfor (i = 1; i <= NF; i++) {
\t\t\t\tif ($i == "lladdr" && i < NF) {
\t\t\t\t\tmac = tolower($(i + 1))
\t\t\t\t\tbreak
\t\t\t\t}
\t\t\t}
\t\t\tif (mac == wanted) {
\t\t\t\tprint $1
\t\t\t\texit
\t\t\t}
\t\t}'
}""",
        "# RG_ARP_IP_FIX_V1",
    )

    # (e) neighbor-sync remove_neighbor with ssid=$ssid
    neighbor_sync = root / "persistent-overlay/usr/libexec/rg-ma2820/neighbor-sync"
    replace_exact(
        neighbor_sync,
        """\t$HOSTAPD_CLI -p /var/run/hostapd -i "$interface" \\
\t\tremove_neighbor "$bssid" >/dev/null 2>&1 || true""",
        """\t# RG_REMOVE_NEIGHBOR_SSID: hostapd matches both bssid and ssid.
\t$HOSTAPD_CLI -p /var/run/hostapd -i "$interface" \\
\t\tremove_neighbor "$bssid" "ssid=$ssid" >/dev/null 2>&1 || \\
\t\t$HOSTAPD_CLI -p /var/run/hostapd -i "$interface" \\
\t\tremove_neighbor "$bssid" >/dev/null 2>&1 || true""",
        "# RG_REMOVE_NEIGHBOR_SSID",
    )

    # Guard /sbin/sysupgrade against accidental execution on hybrid A/B UBI
    # and strip unused Broadcom factory manufacturing test modules (8.73 MB).
    pkg = root / "tools/package-persistent-rootfs.sh"
    replace_exact(
        pkg,
        """rsync -a "$vendor_rootfs/lib/modules/4.1.52" \\
\t"$system_root/lib/modules/\"""",
        """# RG_STRIP_MFGTEST_KO: drop unused 8.7 MB Broadcom factory test modules so system fits 88-LEB slot.
rsync -a --exclude='*_mfgtest.ko' "$vendor_rootfs/lib/modules/4.1.52" \\
\t"$system_root/lib/modules/\"""",
        "# RG_STRIP_MFGTEST_KO",
    )
    replace_exact(
        pkg,
        """if [ ! -e "$system_root/init" ] && [ ! -L "$system_root/init" ]; then
\tln -s sbin/init "$system_root/init"
fi""",
        """if [ ! -e "$system_root/init" ] && [ ! -L "$system_root/init" ]; then
\tln -s sbin/init "$system_root/init"
fi

# RG_SYSUPGRADE_GUARD: prevent standard sysupgrade from corrupting UBI A/B layout.
if [ -f "$system_root/sbin/sysupgrade" ] && [ ! -e "$system_root/sbin/sysupgrade.openwrt-disabled" ]; then
\tmv "$system_root/sbin/sysupgrade" "$system_root/sbin/sysupgrade.openwrt-disabled"
\tchmod 0644 "$system_root/sbin/sysupgrade.openwrt-disabled"
\tcat > "$system_root/sbin/sysupgrade" <<'GUARD_EOF'
#!/bin/sh
echo "ERROR: Standard OpenWrt sysupgrade is disabled on RG-MA2820(T) hybrid A/B UBI." >&2
echo "Use: rg-ma2820-system-upgrade /tmp/<image>-system.squashfs" >&2
exit 1
GUARD_EOF
\tchmod 0755 "$system_root/sbin/sysupgrade"
fi""",
        "# RG_SYSUPGRADE_GUARD",
    )


def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {sys.argv[0]} <rg-ma2820-community-dir>", file=sys.stderr)
        return 2
    root = pathlib.Path(sys.argv[1]).resolve()
    if not (root / "tools/rg-ab-ubi-image.py").is_file():
        print(f"invalid RG-MA2820 source directory: {root}", file=sys.stderr)
        return 2
    patch_rg_ab_ubi(root)
    patch_build_scripts(root)
    patch_runtime_fixes(root)
    print(">> All RG-MA2820(T) 263-LEB UBI and hardware runtime improvements applied.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
# [/VERIFIED-GOLDEN]
