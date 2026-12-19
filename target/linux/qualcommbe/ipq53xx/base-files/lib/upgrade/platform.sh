REQUIRE_IMAGE_METADATA=1
RAMFS_COPY_BIN='dumpimage tr mktemp wc fwtool'

nand_tar_capacity_preflight() {
	local board="$1"
	local file="$2"
	local ubipart="${3:-ubi}"
	local kernpart="${CI_KERNPART:-kernel}"
	local rootpart="${CI_ROOTPART:-rootfs}"
	local gz listf rcf expected_dir_a expected_dir_b board_dir
	local dir_cnt ctrl_cnt kern_cnt root_cnt extra_cnt entry
	local klen rlen wrc trc
	local mtdnum ubidev leb_sz avail vdir vname vebs reclaim
	local need_lebs mtdsz erasesz writesz total_pebs bb_res usable_pebs

	gz="$(identify_if_gzip "$file")"
	if [ -n "$gz" ]; then
		gzip -t "$file" >/dev/null 2>&1 || {
			echo "Corrupt gzip sysupgrade archive." >&2
			return 74
		}
	fi

	listf="$(mktemp)" || return 74
	if ! tar t${gz}f "$file" > "$listf" 2>/dev/null; then
		rm -f "$listf"
		echo "Not a valid sysupgrade tar archive (raw FIT/UBI rejected on tar-only board)." >&2
		return 74
	fi

	expected_dir_a="sysupgrade-$(printf '%s' "$board" | tr ',' '_')"
	expected_dir_b="sysupgrade-$(printf '%s' "$board" | tr '_' ',')"
	dir_cnt=0; ctrl_cnt=0; kern_cnt=0; root_cnt=0; extra_cnt=0; board_dir=""
	while IFS= read -r entry; do
		case "$entry" in
			"${expected_dir_a}/"|"${expected_dir_b}/")
				dir_cnt=$((dir_cnt + 1))
				board_dir="${entry%/}"
				;;
			"${expected_dir_a}/CONTROL"|"${expected_dir_b}/CONTROL")
				ctrl_cnt=$((ctrl_cnt + 1))
				;;
			"${expected_dir_a}/kernel"|"${expected_dir_b}/kernel")
				kern_cnt=$((kern_cnt + 1))
				;;
			"${expected_dir_a}/root"|"${expected_dir_b}/root")
				root_cnt=$((root_cnt + 1))
				;;
			*)
				extra_cnt=$((extra_cnt + 1))
				;;
		esac
	done < "$listf"
	rm -f "$listf"

	if [ "$dir_cnt" -ne 1 ] || [ "$ctrl_cnt" -ne 1 ] || [ "$kern_cnt" -ne 1 ] || [ "$root_cnt" -ne 1 ] || [ "$extra_cnt" -ne 0 ] || [ -z "$board_dir" ]; then
		echo "Invalid tar layout for ${board} (dir=$dir_cnt ctrl=$ctrl_cnt kern=$kern_cnt root=$root_cnt extra=$extra_cnt)." >&2
		return 74
	fi

	rcf="$(mktemp)" || return 74
	klen="$( (tar xO${gz}f "$file" "${board_dir}/kernel"; echo $? > "$rcf") | wc -c )"
	wrc=$?; trc="$(cat "$rcf" 2>/dev/null)"
	if [ "$wrc" -ne 0 ] || [ "$trc" != "0" ]; then
		rm -f "$rcf"
		echo "Failed reading kernel member from sysupgrade archive." >&2
		return 74
	fi
	rlen="$( (tar xO${gz}f "$file" "${board_dir}/root"; echo $? > "$rcf") | wc -c )"
	wrc=$?; trc="$(cat "$rcf" 2>/dev/null)"
	rm -f "$rcf"
	if [ "$wrc" -ne 0 ] || [ "$trc" != "0" ]; then
		echo "Failed reading root member from sysupgrade archive." >&2
		return 74
	fi
	case "$klen" in ''|*[!0-9]*|0) echo "Invalid kernel size: $klen" >&2; return 74 ;; esac
	case "$rlen" in ''|*[!0-9]*|0) echo "Invalid rootfs size: $rlen" >&2; return 74 ;; esac

	mtdnum="$(find_mtd_index "$ubipart")"
	case "$mtdnum" in ''|*[!0-9]*) echo "Cannot locate MTD partition $ubipart" >&2; return 74 ;; esac

	ubidev="$(nand_find_ubi "$ubipart")"
	if [ -n "$ubidev" ] && [ -r "/sys/class/ubi/${ubidev}/usable_eb_size" ] && [ -r "/sys/class/ubi/${ubidev}/avail_eraseblocks" ]; then
		leb_sz="$(cat "/sys/class/ubi/${ubidev}/usable_eb_size" 2>/dev/null)"
		avail="$(cat "/sys/class/ubi/${ubidev}/avail_eraseblocks" 2>/dev/null)"
		case "$leb_sz" in ''|*[!0-9]*|0) echo "Invalid UBI usable_eb_size" >&2; return 74 ;; esac
		case "$avail" in ''|*[!0-9]*) echo "Invalid UBI avail_eraseblocks" >&2; return 74 ;; esac
		reclaim=0
		for vdir in /sys/class/ubi/${ubidev}_*; do
			[ -d "$vdir" ] || continue
			vname="$(cat "$vdir/name" 2>/dev/null)" || return 74
			if [ "$vname" = "$kernpart" ] || [ "$vname" = "$rootpart" ] || [ "$vname" = "rootfs_data" ]; then
				vebs="$(cat "$vdir/reserved_ebs" 2>/dev/null)"
				case "$vebs" in ''|*[!0-9]*) echo "Invalid reserved_ebs for $vname" >&2; return 74 ;; esac
				reclaim=$((reclaim + vebs))
			fi
		done
		need_lebs=$(( (klen + leb_sz - 1) / leb_sz + (rlen + leb_sz - 1) / leb_sz + 14 ))
		if [ "$need_lebs" -gt $((avail + reclaim)) ]; then
			echo "Image needs ${need_lebs} UBI LEBs (kernel=${klen}B root=${rlen}B +14 overlay), but ${ubidev} only has $((avail + reclaim)) LEBs." >&2
			return 74
		fi
	else
		mtdsz="$(cat "/sys/class/mtd/mtd${mtdnum}/size" 2>/dev/null)"
		erasesz="$(cat "/sys/class/mtd/mtd${mtdnum}/erasesize" 2>/dev/null)"
		writesz="$(cat "/sys/class/mtd/mtd${mtdnum}/writesize" 2>/dev/null)"
		case "$mtdsz" in ''|*[!0-9]*|0) echo "Unreadable MTD size for $ubipart" >&2; return 74 ;; esac
		case "$erasesz" in ''|*[!0-9]*|0) echo "Unreadable MTD erasesize for $ubipart" >&2; return 74 ;; esac
		case "$writesz" in ''|*[!0-9]*|0) echo "Unreadable MTD writesize for $ubipart" >&2; return 74 ;; esac
		[ "$erasesz" -gt $((2 * writesz)) ] || return 74
		leb_sz=$((erasesz - 2 * writesz))
		total_pebs=$((mtdsz / erasesz))
		bb_res=$(( (total_pebs * 20 + 1023) / 1024 ))
		[ "$bb_res" -lt 2 ] && bb_res=2
		usable_pebs=$((total_pebs - bb_res - 4))
		need_lebs=$(( (klen + leb_sz - 1) / leb_sz + (rlen + leb_sz - 1) / leb_sz + 14 ))
		if [ "$usable_pebs" -le 0 ] || [ "$need_lebs" -gt "$usable_pebs" ]; then
			echo "Image needs ${need_lebs} LEBs, exceeding unattached ${ubipart} budget (${usable_pebs} usable PEBs)." >&2
			return 74
		fi
	fi
	return 0
}

remove_oem_ubi_rootfs() {
	local mtdnum
	local ubidev
	local ubivol

	mtdnum=$(find_mtd_index "$CI_UBIPART")
	if [ -z "$mtdnum" ]; then
		echo "Unable to find UBI MTD partition $CI_UBIPART"
		return 1
	fi

	ubidev=$(nand_find_ubi "$CI_UBIPART")
	if [ -z "$ubidev" ]; then
		ubiattach --mtdn="$mtdnum" || return 1
		ubidev=$(nand_find_ubi "$CI_UBIPART")
	fi

	[ -n "$ubidev" ] || return 1

	ubivol=$(nand_find_volume "$ubidev" ubi_rootfs)
	[ -z "$ubivol" ] || {
		echo "Removing legacy ubi_rootfs volume"
		ubirmvol "/dev/$ubidev" --name=ubi_rootfs || return 1
	}
}

platform_do_upgrade() {
	case "$(board_name)" in
	gl.inet,gl-be6500)
		CI_UBIPART="rootfs"
		remove_oem_ubi_rootfs || return 1
		nand_do_upgrade "$1"
		;;
	xiaomi,be6500)
		nand_tar_capacity_preflight "$(board_name)" "$1" "${CI_UBIPART:-ubi}" || return 74
		nand_do_upgrade "$1"
		;;
	jdcloud,re-cs-06|\
	jdcloud,re-cs-08)
		CI_KERNPART="0:HLOS"
		CI_ROOTPART="rootfs"
		emmc_do_upgrade "$1"
		;;
	gl.inet,gl-be9300)
		CI_KERNPART="0:HLOS"
		CI_ROOTPART="rootfs"
		glinet_emmc_do_upgrade "$1" || return 1
		;;
	*)
		echo "Sysupgrade is not supported on your board yet."
		return 1
		;;
	esac
}

platform_check_image() {
	[ "$#" -gt 1 ] && return 1

	case "$(board_name)" in
	gl.inet,gl-be6500|\
	jdcloud,re-cs-06|\
	jdcloud,re-cs-08)
		return 0
		;;
	xiaomi,be6500)
		nand_do_platform_check "$(board_name)" "$1" || return 74
		nand_tar_capacity_preflight "$(board_name)" "$1" "${CI_UBIPART:-ubi}" || return 74
		return 0
		;;
	gl.inet,gl-be9300)
		glinet_emmc_check_image "$1"
		;;
	*)
		echo "Sysupgrade is not supported on your board yet."
		return 1
		;;
	esac
}

platform_copy_config() {
	case "$(board_name)" in
	gl.inet,gl-be9300|\
	jdcloud,re-cs-06|\
	jdcloud,re-cs-08)
		emmc_copy_config
		;;
	esac
}
