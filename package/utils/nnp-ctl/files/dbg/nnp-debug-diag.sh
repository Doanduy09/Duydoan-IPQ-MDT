#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# nnp-debug-diag.sh — ZWRT NNP / V1 / Legacy One-Click Board Diagnostic Collector
#
# Safely snapshots live NPU debugfs telemetry (`FG-V2-W2-004` / `FG-142` locked,
# zero raw `devmem`), `pon_status`, `ethtool -k/-S`, `br-lan` bridge topology,
# `nft` flowtable rules, `lsmod`, and `dmesg` into a single `.tar.gz` archive.

set -eu

ROOT_PREFIX=""
OUT_TAR=""
DRY_SIM_DIR=""

usage() {
	cat <<'EOF'
Usage:
  sh nnp-debug-diag.sh [options]
Options:
  --out-tar <path.tar.gz>      Output diagnostic archive path
  --root-prefix <dir>          Root prefix for offline dry-run simulation
  --dry-run-sim <workdir>      Run offline simulation self-test
EOF
}

while [ $# -gt 0 ]; do
	case "$1" in
		--out-tar) OUT_TAR="$2"; shift 2 ;;
		--root-prefix) ROOT_PREFIX="$2"; shift 2 ;;
		--dry-run-sim) DRY_SIM_DIR="$2"; shift 2 ;;
		-h|--help) usage; exit 0 ;;
		*) echo "[FAIL] Unknown option: $1" >&2; usage >&2; exit 2 ;;
	esac
done

run_dry_sim() {
	sim="$DRY_SIM_DIR"
	rm -rf "$sim"
	mkdir -p "$sim/proc/device-tree" "$sim/sys/kernel/debug/nnp" \
		"$sim/sys/devices/platform/17000000.pon" "$sim/tmp"
	printf 'zte,zx279133\n' > "$sim/proc/device-tree/compatible"
	printf 'fw_loaded=1 hw_ready=1 iram_rt=0\n' > "$sim/sys/kernel/debug/nnp/status"
	printf 'manifest_loaded=1 adapter_pc=12128 tables=15\n' > "$sim/sys/kernel/debug/nnp/tables"
	printf 'chip=zx279133 bmu_free=8160 pon_runt_tx_140=0\n' > "$sim/sys/kernel/debug/nnp/hw_snapshot"
	printf '{"schema":"znpb-v2-me-stats-v1"}\n' > "$sim/sys/kernel/debug/nnp/me_stats"
	printf 'enabled=1 active_v4=4\n' > "$sim/sys/kernel/debug/nnp/ft_stats"
	printf 'bucket_ways_installed=20 saturation_enospc_ok=1\n' > "$sim/sys/kernel/debug/nnp/probe_hw_diag"
	printf 'onu_state: O5\n' > "$sim/sys/devices/platform/17000000.pon/pon_status"

	tar_out="$sim/tmp/nnp-debug-bundle.tar.gz"
	sh "$0" --root-prefix "$sim" --out-tar "$tar_out"
	[ -s "$tar_out" ]
	tar -tzf "$tar_out" | grep -q "v2_status.txt"
	tar -tzf "$tar_out" | grep -q "v2_probe_hw_diag.txt"
	tar -tzf "$tar_out" | grep -q "pon_status.txt"
	echo "[PASS] nnp-debug-diag.sh dry-run simulation (all locked V2 + PON diagnostic snapshots archived)"
}

if [ -n "$DRY_SIM_DIR" ]; then
	run_dry_sim
	exit 0
fi

if [ -r "${ROOT_PREFIX}/proc/device-tree/compatible" ] && \
   tr '\0' '\n' < "${ROOT_PREFIX}/proc/device-tree/compatible" | grep -q "zx279132"; then
	CHIP="zx279132"
else
	CHIP="zx279133"
fi

TS="$(date -u +%Y%m%dT%H%M%SZ)"
[ -n "$OUT_TAR" ] || OUT_TAR="${ROOT_PREFIX}/tmp/nnp-debug-diag-${CHIP}-${TS}.tar.gz"
STAGE="${ROOT_PREFIX}/tmp/nnp-debug-stage-${TS}"
mkdir -p "$STAGE"

V2_DBG="${ROOT_PREFIX}/sys/kernel/debug/nnp"
V1_DBG="${ROOT_PREFIX}/sys/kernel/debug/nnp"

for leaf in status tables hw_snapshot me_stats ft_stats probe_hw_diag probe_results.json; do
	if [ -r "$V2_DBG/$leaf" ]; then
		cp -pf "$V2_DBG/$leaf" "$STAGE/v2_${leaf}.txt" 2>/dev/null || true
	fi
done

for leaf in hw-dump nnp_slots nnp_caps sdt_dump me_stats ft_stats tm_ctl acl_ctl sqm_ctl woe_ctl; do
	if [ -r "$V1_DBG/$leaf" ]; then
		cp -pf "$V1_DBG/$leaf" "$STAGE/v1_${leaf}.txt" 2>/dev/null || true
	fi
done

for pst in "${ROOT_PREFIX}"/sys/devices/platform/*pon*/pon_status; do
	if [ -r "$pst" ]; then
		cp -pf "$pst" "$STAGE/pon_status.txt" 2>/dev/null || true
	fi
done

if [ -z "$ROOT_PREFIX" ]; then
	uname -a > "$STAGE/uname.txt" 2>&1 || true
	lsmod > "$STAGE/lsmod.txt" 2>&1 || true
	dmesg | tail -n 500 > "$STAGE/dmesg_tail500.txt" 2>&1 || true
	ip -d -s link show > "$STAGE/ip_link_stats.txt" 2>&1 || true
	ip addr show > "$STAGE/ip_addr.txt" 2>&1 || true
	cat /proc/interrupts > "$STAGE/interrupts.txt" 2>&1 || true
	if command -v bridge >/dev/null 2>&1; then
		bridge link show > "$STAGE/bridge_link.txt" 2>&1 || true
	fi
	if command -v nft >/dev/null 2>&1; then
		nft list ruleset > "$STAGE/nft_ruleset.txt" 2>&1 || true
	fi
	if command -v ethtool >/dev/null 2>&1; then
		for dev in lan1 lan2 lan3 lan4 pon nnp-tap0; do
			if [ -d "/sys/class/net/$dev" ]; then
				{
					echo "=== ethtool -i $dev ==="
					ethtool -i "$dev" 2>&1 || true
					echo "=== ethtool -k $dev ==="
					ethtool -k "$dev" 2>&1 || true
					echo "=== ethtool -S $dev ==="
					ethtool -S "$dev" 2>&1 || true
				} > "$STAGE/ethtool_${dev}.txt"
			fi
		done
	fi
fi

(cd "$STAGE" && tar -czf "$OUT_TAR" .)
rm -rf "$STAGE"
echo "[PASS] Exported NPU debug diagnostic archive: $OUT_TAR"
