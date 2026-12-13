# Copyright (C) 2021 OpenWrt.org
#

. /lib/functions.sh

_emmc_dev_bytes() {
	local _d="$1" _b="${1##*/}" _secs=""
	if command -v blockdev >/dev/null 2>&1; then
		blockdev --getsize64 "$_d" 2>/dev/null && return 0
	fi
	if [ -r "/sys/class/block/${_b}/size" ]; then
		_secs=$(cat "/sys/class/block/${_b}/size" 2>/dev/null)
		case "$_secs" in ''|*[!0-9]*) ;; *) echo $((_secs * 512)); return 0 ;; esac
	fi
	return 1
}

_emmc_tar_member_bytes() {
	local _tf="$1" _gz="$2" _mem="$3"
	tar t${_gz}vf "$_tf" "$_mem" 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i~/^[0-9]+$/ && $(i+1)~/^[0-9]{4}-/){print $i; exit}}'
}

_emmc_checked_tar_dd() {
	local _tf="$1" _gz="$2" _mem="$3" _dev="$4"
	local _trc_f="/tmp/.emmc_trc.$$" _ddlog="/tmp/.emmc_dd.$$" _drc=1 _trc=1 _blks=""
	rm -f "$_trc_f" "$_ddlog"
	{
		tar x${_gz}f "$_tf" "$_mem" -O
		echo $? > "$_trc_f"
	} | dd of="$_dev" bs=512 >"$_ddlog" 2>&1
	_drc=$?
	cat "$_ddlog" >&2 2>/dev/null || true
	_blks=$(awk '/records out/{split($1,a,"+"); print (a[1]+0)+((a[2]+0>0)?1:0); exit}' "$_ddlog" 2>/dev/null)
	_trc=$(cat "$_trc_f" 2>/dev/null)
	rm -f "$_trc_f" "$_ddlog"
	[ "$_drc" -eq 0 ] && [ "${_trc:-1}" -eq 0 ] && case "$_blks" in ''|*[!0-9]*|0) return 1 ;; esac || return 1
	printf '%s' "$_blks"
}

emmc_upgrade_tar() {
	local tar_file="$1"
	[ "$CI_KERNPART" -a -z "$EMMC_KERN_DEV" ] && export EMMC_KERN_DEV="$(find_mmc_part $CI_KERNPART $CI_ROOTDEV)"
	[ "$CI_ROOTPART" -a -z "$EMMC_ROOT_DEV" ] && export EMMC_ROOT_DEV="$(find_mmc_part $CI_ROOTPART $CI_ROOTDEV)"
	[ "$CI_DATAPART" -a -z "$EMMC_DATA_DEV" ] && export EMMC_DATA_DEV="$(find_mmc_part $CI_DATAPART $CI_ROOTDEV)"
	[ "$CI_DTBPART" -a -z "$EMMC_DTB_DEV" ]   && export EMMC_DTB_DEV="$(find_mmc_part $CI_DTBPART $CI_ROOTDEV)"
	local has_kernel has_rootfs has_dtb gz="" board_dir
	local k_bytes=0 r_bytes=0 d_bytes=0 dev_bytes=0 _blks=""
	[ "$(identify_magic_long $(get_magic_long "$tar_file" cat))" = "gzip" ] && \
		gz="z"
	board_dir=$(tar t${gz}f "$tar_file" 2>/dev/null | grep -m 1 '^sysupgrade-.*/$')
	board_dir=${board_dir%/}
	[ -n "$board_dir" ] || { v "Missing sysupgrade board dir in $tar_file"; return 1; }

	tar t${gz}f "$tar_file" ${board_dir}/kernel 1>/dev/null 2>/dev/null && has_kernel=1
	tar t${gz}f "$tar_file" ${board_dir}/root 1>/dev/null 2>/dev/null && has_rootfs=1
	tar t${gz}f "$tar_file" ${board_dir}/dtb 1>/dev/null 2>/dev/null && has_dtb=1

	# Pre-flight validation BEFORE invalidating kernel: check archive members, destination capacity & extract streams!
	if [ "$has_rootfs" = 1 ]; then
		[ -n "$EMMC_ROOT_DEV" ] && [ -b "$EMMC_ROOT_DEV" ] || { v "Missing eMMC root device"; return 1; }
		r_bytes=$(_emmc_tar_member_bytes "$tar_file" "$gz" "${board_dir}/root")
		dev_bytes=$(_emmc_dev_bytes "$EMMC_ROOT_DEV" || echo 0)
		if [ -n "$r_bytes" ] && [ "$dev_bytes" -gt 0 ] && [ "$r_bytes" -gt "$dev_bytes" ]; then
			v "Rootfs (${r_bytes}B) exceeds $EMMC_ROOT_DEV capacity (${dev_bytes}B)"
			return 1
		fi
		tar x${gz}f "$tar_file" "${board_dir}/root" -O >/dev/null || { v "Corrupt rootfs member in $tar_file"; return 1; }
	fi
	if [ "$has_kernel" = 1 ] && [ -n "$EMMC_KERN_DEV" ]; then
		[ -b "$EMMC_KERN_DEV" ] || { v "Invalid eMMC kernel device $EMMC_KERN_DEV"; return 1; }
		k_bytes=$(_emmc_tar_member_bytes "$tar_file" "$gz" "${board_dir}/kernel")
		dev_bytes=$(_emmc_dev_bytes "$EMMC_KERN_DEV" || echo 0)
		if [ -n "$k_bytes" ] && [ "$dev_bytes" -gt 0 ] && [ "$k_bytes" -gt "$dev_bytes" ]; then
			v "Kernel (${k_bytes}B) exceeds $EMMC_KERN_DEV capacity (${dev_bytes}B)"
			return 1
		fi
		tar x${gz}f "$tar_file" "${board_dir}/kernel" -O >/dev/null || { v "Corrupt kernel member in $tar_file"; return 1; }
	fi
	if [ "$has_dtb" = 1 ] && [ -n "$EMMC_DTB_DEV" ]; then
		[ -b "$EMMC_DTB_DEV" ] || { v "Invalid eMMC DTB device $EMMC_DTB_DEV"; return 1; }
		d_bytes=$(_emmc_tar_member_bytes "$tar_file" "$gz" "${board_dir}/dtb")
		dev_bytes=$(_emmc_dev_bytes "$EMMC_DTB_DEV" || echo 0)
		if [ -n "$d_bytes" ] && [ "$dev_bytes" -gt 0 ] && [ "$d_bytes" -gt "$dev_bytes" ]; then
			v "DTB (${d_bytes}B) exceeds $EMMC_DTB_DEV capacity (${dev_bytes}B)"
			return 1
		fi
		tar x${gz}f "$tar_file" "${board_dir}/dtb" -O >/dev/null || { v "Corrupt DTB member in $tar_file"; return 1; }
	fi

	[ "$has_rootfs" = 1 -a "$EMMC_ROOT_DEV" ] && {
		# Invalidate kernel image only after archive integrity & target capacities are verified
		[ "$has_kernel" = 1 -a "$EMMC_KERN_DEV" ] && {
			dd if=/dev/zero of="$EMMC_KERN_DEV" bs=512 count=8 || return 1
			sync
		}

		_blks=$(_emmc_checked_tar_dd "$tar_file" "$gz" "${board_dir}/root" "$EMMC_ROOT_DEV") || {
			v "Failed writing rootfs to $EMMC_ROOT_DEV"
			return 1
		}
		# Account for 64KiB ROOTDEV_OVERLAY_ALIGN in libfstools only after completed write
		export EMMC_ROOTFS_BLOCKS=$(((_blks + 127) & ~127))
		sync
	}
	[ "$has_dtb" = 1 -a "$EMMC_DTB_DEV" ] && {
		_blks=$(_emmc_checked_tar_dd "$tar_file" "$gz" "${board_dir}/dtb" "$EMMC_DTB_DEV") || return 1
		export EMMC_DTB_BLOCKS="$_blks"
	}

	[ "$has_kernel" = 1 -a "$EMMC_KERN_DEV" ] && {
		_blks=$(_emmc_checked_tar_dd "$tar_file" "$gz" "${board_dir}/kernel" "$EMMC_KERN_DEV") || return 1
		export EMMC_KERNEL_BLOCKS="$_blks"
	}

	if [ -z "$UPGRADE_BACKUP" ]; then
		if [ "$EMMC_DATA_DEV" ]; then
			dd if=/dev/zero of="$EMMC_DATA_DEV" bs=512 count=8 || return 1
		elif [ "$EMMC_ROOTFS_BLOCKS" ]; then
			dd if=/dev/zero of="$EMMC_ROOT_DEV" bs=512 seek=$EMMC_ROOTFS_BLOCKS count=8 || return 1
		elif [ "$EMMC_KERNEL_BLOCKS" ]; then
			dd if=/dev/zero of="$EMMC_KERN_DEV" bs=512 seek=$EMMC_KERNEL_BLOCKS count=8 || return 1
		fi
	fi
	return 0
}

emmc_upgrade_fit() {
	local fit_file="$1" _irc_f="/tmp/.emmc_firc.$$" _ddlog="/tmp/.emmc_fdd.$$" _drc=1 _irc=1 _blks=""
	[ "$CI_KERNPART" -a -z "$EMMC_KERN_DEV" ] && export EMMC_KERN_DEV="$(find_mmc_part $CI_KERNPART $CI_ROOTDEV)"

	if [ "$EMMC_KERN_DEV" ]; then
		rm -f "$_irc_f" "$_ddlog"
		{ get_image "$fit_file" | fwtool -i /dev/null -T -; echo $? > "$_irc_f"; } | dd of="$EMMC_KERN_DEV" bs=512 >"$_ddlog" 2>&1
		_drc=$?
		cat "$_ddlog" >&2 2>/dev/null || true
		_blks=$(awk '/records out/{split($1,a,"+"); print (a[1]+0)+((a[2]+0>0)?1:0); exit}' "$_ddlog" 2>/dev/null)
		_irc=$(cat "$_irc_f" 2>/dev/null)
		rm -f "$_irc_f" "$_ddlog"
		[ "$_drc" -eq 0 ] && [ "${_irc:-1}" -eq 0 ] && case "$_blks" in ''|*[!0-9]*|0) return 1 ;; esac || return 1
		export EMMC_KERNEL_BLOCKS="$_blks"

		[ -z "$UPGRADE_BACKUP" ] && { dd if=/dev/zero of="$EMMC_KERN_DEV" bs=512 seek=$EMMC_KERNEL_BLOCKS count=8 || return 1; }
	fi
	return 0
}

emmc_copy_config() {
	if [ "$EMMC_DATA_DEV" ]; then
		dd if="$UPGRADE_BACKUP" of="$EMMC_DATA_DEV" bs=512 || return 1
	elif [ "$EMMC_ROOTFS_BLOCKS" ]; then
		dd if="$UPGRADE_BACKUP" of="$EMMC_ROOT_DEV" bs=512 seek=$EMMC_ROOTFS_BLOCKS || return 1
	elif [ "$EMMC_KERNEL_BLOCKS" ]; then
		dd if="$UPGRADE_BACKUP" of="$EMMC_KERN_DEV" bs=512 seek=$EMMC_KERNEL_BLOCKS || return 1
	fi
	return 0
}

emmc_do_upgrade() {
	local file_type=$(identify_magic_long "$(get_magic_long "$1")")

	case "$file_type" in
		"fit")  emmc_upgrade_fit $1;;
		*)      emmc_upgrade_tar $1;;
	esac
}
