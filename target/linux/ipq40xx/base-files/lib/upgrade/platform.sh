PART_NAME=firmware
REQUIRE_IMAGE_METADATA=1

RAMFS_COPY_BIN='fw_printenv fw_setenv tr mktemp wc fwtool head sed dd hexdump'
RAMFS_COPY_DATA='/etc/fw_env.config /var/lock/fw_printenv.lock'

nand_tar_capacity_preflight() {
	local board="$1"
	local file="$2"
	local ubipart="${3:-ubi}"
	local kernpart="${CI_KERNPART:-kernel}"
	local rootpart="${CI_ROOTPART:-rootfs}"
	local gz listf rcf expected_dir_a expected_dir_b board_dir
	local dir_cnt ctrl_cnt kern_cnt root_cnt extra_cnt
	local klen rlen wrc trc
	local mtdnum ubidev leb_sz avail vdir vname vebs reclaim
	local prov_lebs need_lebs mtdsz erasesz writesz total_pebs bb_res usable_pebs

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
		echo "Not a valid sysupgrade tar archive." >&2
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
		prov_lebs=0
		if [ "${UPGRADE_OPT_ADD_PROVISIONING:-0}" -gt 0 ] && [ -z "$(nand_find_volume "$ubidev" provisioning)" ]; then
			prov_lebs=$(( (131072 + leb_sz - 1) / leb_sz ))
		fi
		need_lebs=$(( (klen + leb_sz - 1) / leb_sz + (rlen + leb_sz - 1) / leb_sz + prov_lebs + 14 ))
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
		prov_lebs=0
		[ "${UPGRADE_OPT_ADD_PROVISIONING:-0}" -gt 0 ] && prov_lebs=$(( (131072 + leb_sz - 1) / leb_sz ))
		need_lebs=$(( (klen + leb_sz - 1) / leb_sz + (rlen + leb_sz - 1) / leb_sz + prov_lebs + 14 ))
		if [ "$usable_pebs" -le 0 ] || [ "$need_lebs" -gt "$usable_pebs" ]; then
			echo "Image needs ${need_lebs} LEBs, exceeding unattached ${ubipart} budget (${usable_pebs} usable PEBs)." >&2
			return 74
		fi
	fi
	return 0
}

r619ac_verify_128m_mibib() {
	local mibib_mtd="$1"
	local erasesz="$2"
	local mibib_dev mf magic numparts i eo name_hex off_hex len_hex
	local b0 b1 b2 b3 len_blks req_blks sys_ok usr_magic usr_num usr_ok usr_kib

	if [ -n "${R619AC_MIBIB_DEV:-}" ]; then
		mibib_dev="$R619AC_MIBIB_DEV"
	elif [ -r "/dev/mtd${mibib_mtd}ro" ]; then
		mibib_dev="/dev/mtd${mibib_mtd}ro"
	elif [ -r "/dev/mtd${mibib_mtd}" ]; then
		mibib_dev="/dev/mtd${mibib_mtd}"
	else
		echo "R619AC 128M MIBIB device /dev/mtd${mibib_mtd} is unreadable." >&2
		return 74
	fi

	case "$erasesz" in ''|*[!0-9]*|0) echo "Invalid ubi erasesize for MIBIB check: $erasesz" >&2; return 74 ;; esac
	req_blks=$(( (134217728 + erasesz - 1) / erasesz ))

	mf="$(mktemp)" || return 74
	if ! dd if="$mibib_dev" of="$mf" bs=256 count=16 2>/dev/null; then
		rm -f "$mf"
		echo "Failed reading SPI-NOR MIBIB partition ($mibib_dev)." >&2
		return 74
	fi

	# 1) Sys Partition Table at offset 0x100 (256): magic aa73ee55dbbd5ee3, ver (u32le), numparts (u32le), entries (28B each)
	magic="$(dd if="$mf" bs=1 skip=256 count=8 2>/dev/null | hexdump -v -e '1/1 "%02x"')"
	if [ "$magic" != "aa73ee55dbbd5ee3" ]; then
		rm -f "$mf"
		echo "R619AC 128M MIBIB Sys table magic mismatch (got ${magic:-empty})." >&2
		return 74
	fi
	set -- $(dd if="$mf" bs=1 skip=268 count=4 2>/dev/null | hexdump -v -e '1/1 "%u "')
	if [ $# -ne 4 ] || [ "$3" -ne 0 ] || [ "$4" -ne 0 ]; then
		rm -f "$mf"
		echo "Invalid MIBIB Sys numparts header." >&2
		return 74
	fi
	numparts=$(( $1 + $2 * 256 ))
	if [ "$numparts" -lt 1 ] || [ "$numparts" -gt 32 ]; then
		rm -f "$mf"
		echo "Out-of-range MIBIB Sys numparts: $numparts." >&2
		return 74
	fi

	sys_ok=0
	i=0
	while [ "$i" -lt "$numparts" ]; do
		eo=$((272 + i * 28))
		name_hex="$(dd if="$mf" bs=1 skip="$eo" count=16 2>/dev/null | hexdump -v -e '1/1 "%02x"')"
		if [ "$name_hex" = "726f6f74667300000000000000000000" ] || [ "$name_hex" = "303a726f6f7466730000000000000000" ]; then
			off_hex="$(dd if="$mf" bs=1 skip=$((eo + 16)) count=4 2>/dev/null | hexdump -v -e '1/1 "%02x"')"
			len_hex="$(dd if="$mf" bs=1 skip=$((eo + 20)) count=4 2>/dev/null | hexdump -v -e '1/1 "%02x"')"
			if [ "$off_hex" != "00000000" ]; then
				rm -f "$mf"
				echo "R619AC 128M MIBIB Sys rootfs offset is non-zero ($off_hex)." >&2
				return 74
			fi
			set -- $(dd if="$mf" bs=1 skip=$((eo + 20)) count=4 2>/dev/null | hexdump -v -e '1/1 "%u "')
			if [ $# -ne 4 ] || [ "$4" -ge 128 ]; then
				rm -f "$mf"
				echo "Unparseable or unbounded MIBIB Sys rootfs length ($len_hex)." >&2
				return 74
			fi
			len_blks=$(( $1 + $2 * 256 + $3 * 65536 + $4 * 16777216 ))
			if [ "$len_blks" -lt "$req_blks" ]; then
				rm -f "$mf"
				echo "R619AC 128M blocked: SPI-NOR MIBIB still has 64M/small rootfs map (${len_blks} blocks < ${req_blks} required for 128 MiB)." >&2
				return 74
			fi
			sys_ok=1
			break
		fi
		i=$((i + 1))
	done
	if [ "$sys_ok" -ne 1 ]; then
		rm -f "$mf"
		echo "R619AC 128M MIBIB Sys table missing rootfs partition entry." >&2
		return 74
	fi

	# 2) Usr Partition Table at offset 0x500 (1280): REQUIRED, verify explicit rootfs size >= 131072 KiB (128 MiB)
	usr_magic="$(dd if="$mf" bs=1 skip=1280 count=8 2>/dev/null | hexdump -v -e '1/1 "%02x"')"
	if [ "$usr_magic" != "9a1b7daabc487d1f" ]; then
		rm -f "$mf"
		echo "R619AC 128M MIBIB Usr table magic mismatch (got ${usr_magic:-empty})." >&2
		return 74
	fi
	set -- $(dd if="$mf" bs=1 skip=1292 count=4 2>/dev/null | hexdump -v -e '1/1 "%u "')
	if [ $# -ne 4 ] || [ "$3" -ne 0 ] || [ "$4" -ne 0 ]; then
		rm -f "$mf"
		echo "Invalid MIBIB Usr numparts header." >&2
		return 74
	fi
	usr_num=$(( $1 + $2 * 256 ))
	if [ "$usr_num" -lt 1 ] || [ "$usr_num" -gt 32 ]; then
		rm -f "$mf"
		echo "Out-of-range MIBIB Usr numparts: $usr_num." >&2
		return 74
	fi
	usr_ok=0
	i=0
	while [ "$i" -lt "$usr_num" ]; do
		eo=$((1296 + i * 28))
		name_hex="$(dd if="$mf" bs=1 skip="$eo" count=16 2>/dev/null | hexdump -v -e '1/1 "%02x"')"
		if [ "$name_hex" = "726f6f74667300000000000000000000" ] || [ "$name_hex" = "303a726f6f7466730000000000000000" ]; then
			len_hex="$(dd if="$mf" bs=1 skip=$((eo + 16)) count=4 2>/dev/null | hexdump -v -e '1/1 "%02x"')"
			set -- $(dd if="$mf" bs=1 skip=$((eo + 16)) count=4 2>/dev/null | hexdump -v -e '1/1 "%u "')
			if [ $# -ne 4 ] || [ "$4" -ge 128 ]; then
				rm -f "$mf"
				echo "Unparseable or unbounded MIBIB Usr rootfs size ($len_hex)." >&2
				return 74
			fi
			usr_kib=$(( $1 + $2 * 256 + $3 * 65536 + $4 * 16777216 ))
			if [ "$usr_kib" -lt 131072 ]; then
				rm -f "$mf"
				echo "R619AC 128M blocked: MIBIB Usr rootfs size (${usr_kib} KiB) < 131072 KiB (128 MiB)." >&2
				return 74
			fi
			usr_ok=1
			break
		fi
		i=$((i + 1))
	done
	if [ "$usr_ok" -ne 1 ]; then
		rm -f "$mf"
		echo "R619AC 128M MIBIB Usr table missing rootfs entry." >&2
		return 74
	fi

	rm -f "$mf"
	return 0
}

r619ac_preflight() {
	local board="$1"
	local file="$2"
	local gz bdir ctrlf board_cnt tar_board running_norm tar_norm ubi_mtd ubi_sz ubi_erasesz mibib_mtd

	gz="$(identify_if_gzip "$file")"
	if [ -n "$gz" ]; then
		gzip -t "$file" >/dev/null 2>&1 || { echo "Corrupt gzip archive." >&2; return 74; }
	fi
	bdir="$(tar t${gz}f "$file" 2>/dev/null | sed -n 's|^\(sysupgrade-[^/]*\)/CONTROL$|\1|p' | sed -n '1p')"
	[ -n "$bdir" ] || { echo "Missing sysupgrade CONTROL file." >&2; return 74; }
	ctrlf="$(mktemp)" || return 74
	if ! tar xO${gz}f "$file" "${bdir}/CONTROL" > "$ctrlf" 2>/dev/null; then
		rm -f "$ctrlf"
		echo "Failed reading CONTROL member." >&2
		return 74
	fi
	board_cnt="$(grep -c '^BOARD=' "$ctrlf" 2>/dev/null || echo 0)"
	tar_board="$(sed -n 's/^BOARD=//p' "$ctrlf" | sed -n '1p' | tr -d '\r')"
	rm -f "$ctrlf"
	if [ "$board_cnt" -ne 1 ] || [ -z "$tar_board" ]; then
		echo "Invalid CONTROL BOARD entry (count=$board_cnt)." >&2
		return 74
	fi
	running_norm="$(printf '%s' "$board" | tr ',' '_')"
	tar_norm="$(printf '%s' "$tar_board" | tr ',' '_')"
	if [ "$tar_norm" != "$running_norm" ]; then
		echo "Cross-variant R619AC sysupgrade blocked (image BOARD=${tar_board}, running=${board})." >&2
		return 74
	fi
	if [ "$board" = "p2w,r619ac-128m" ]; then
		ubi_mtd="$(find_mtd_index ubi)"
		mibib_mtd="$(find_mtd_index MIBIB)"
		case "$ubi_mtd" in ''|*[!0-9]*) echo "Cannot locate ubi MTD on R619AC 128M." >&2; return 74 ;; esac
		case "$mibib_mtd" in ''|*[!0-9]*) echo "Cannot locate SPI-NOR MIBIB partition on R619AC 128M." >&2; return 74 ;; esac
		ubi_sz="$(cat "/sys/class/mtd/mtd${ubi_mtd}/size" 2>/dev/null)"
		ubi_erasesz="$(cat "/sys/class/mtd/mtd${ubi_mtd}/erasesize" 2>/dev/null)"
		case "$ubi_sz" in ''|*[!0-9]*) echo "Unreadable ubi MTD size." >&2; return 74 ;; esac
		if [ "$ubi_sz" -lt 134217728 ]; then
			echo "R619AC 128M image rejected: live ubi MTD size (${ubi_sz}B) < 128 MiB." >&2
			return 74
		fi
		r619ac_verify_128m_mibib "$mibib_mtd" "$ubi_erasesz" || return 74
	fi
	nand_tar_capacity_preflight "$board" "$file" "ubi" || return 74
	return 0
}

platform_check_image() {
	case "$(board_name)" in
	asus,map-ac1300|\
	asus,rt-ac42u|\
	asus,rt-ac58u)
		local ubidev=$(nand_find_ubi $CI_UBIPART)
		local asus_root=$(nand_find_volume $ubidev jffs2)

		[ -n "$asus_root" ] || return 0

		cat << EOF
jffs2 partition is still present.
There's probably no space left
to install the filesystem.

You need to delete the jffs2 partition first:
# ubirmvol /dev/ubi0 --name=jffs2

Once this is done. Retry.
EOF
		return 1
		;;
	zte,mf18a|\
	zte,mf282plus|\
	zte,mf286d|\
	zte,mf287|\
	zte,mf287plus|\
	zte,mf287pro|\
	zte,mf289f)
		CI_UBIPART="rootfs"
		local mtdnum="$( find_mtd_index $CI_UBIPART )"
		[ ! "$mtdnum" ] && return 1
		ubiattach -m "$mtdnum" || true
		local ubidev="$( nand_find_ubi $CI_UBIPART )"
		local ubi_rootfs=$(nand_find_volume $ubidev ubi_rootfs)
		local ubi_rootfs_data=$(nand_find_volume $ubidev ubi_rootfs_data)

		[ -n "$ubi_rootfs" ] || [ -n "$ubi_rootfs_data" ] || return 0

		cat << EOF
ubi_rootfs partition is still present.

You need to delete the stock partition first:
# ubirmvol /dev/ubi0 -N ubi_rootfs
Please also delete ubi_rootfs_data, if exist:
# ubirmvol /dev/ubi0 -N ubi_rootfs_data

Once this is done. Retry.
EOF
		return 1
		;;
	p2w,r619ac-64m|\
	p2w,r619ac-128m)
		r619ac_preflight "$(board_name)" "$1" || return 74
		return 0
		;;
	esac
	return 0;
}

askey_do_upgrade() {
	local tar_file="$1"

	local board_dir=$(tar tf $tar_file | grep -m 1 '^sysupgrade-.*/$')
	board_dir=${board_dir%/}

	tar Oxf $tar_file ${board_dir}/root | mtd write - rootfs

	nand_do_upgrade "$1"
}

zyxel_do_upgrade() {
	local tar_file="$1"

	local board_dir=$(tar tf $tar_file | grep -m 1 '^sysupgrade-.*/$')
	board_dir=${board_dir%/}

	tar Oxf $tar_file ${board_dir}/kernel | mtd write - kernel

	if [ -n "$UPGRADE_BACKUP" ]; then
		tar Oxf $tar_file ${board_dir}/root | mtd -j "$UPGRADE_BACKUP" write - rootfs
	else
		tar Oxf $tar_file ${board_dir}/root | mtd write - rootfs
	fi
}

platform_do_upgrade_mikrotik_nand() {
	local fw_mtd=$(find_mtd_part kernel)
	fw_mtd="${fw_mtd/block/}"
	[ -n "$fw_mtd" ] || return

	local board_dir=$(tar tf "$1" | grep -m 1 '^sysupgrade-.*/$')
	board_dir=${board_dir%/}
	[ -n "$board_dir" ] || return

	local kernel_len=$(tar xf "$1" ${board_dir}/kernel -O | wc -c)
	[ -n "$kernel_len" ] || return

	tar xf "$1" ${board_dir}/kernel -O | ubiformat "$fw_mtd" -y -S $kernel_len -f -

	CI_KERNPART="none"
	nand_do_upgrade "$1"
}

platform_do_upgrade() {
	case "$(board_name)" in
	8dev,jalapeno|\
	aruba,ap-303|\
	aruba,ap-303h|\
	aruba,ap-365|\
	avm,fritzbox-7530|\
	avm,fritzrepeater-1200|\
	avm,fritzrepeater-3000|\
	buffalo,wtr-m2133hp|\
	cilab,meshpoint-one|\
	compex,wpj419|\
	edgecore,ecw5211|\
	edgecore,oap100|\
	engenius,eap2200|\
	glinet,gl-a1300|\
	glinet,gl-ap1300|\
	luma,wrtq-329acn|\
	mobipromo,cm520-79f|\
	netgear,lbr20|\
	netgear,rbr20|\
	netgear,rbs20|\
	netgear,wac510|\
	qxwlan,e2600ac-c2|\
	wallys,dr40x9)
		nand_do_upgrade "$1"
		;;
	p2w,r619ac-64m|\
	p2w,r619ac-128m)
		r619ac_preflight "$(board_name)" "$1" || return 74
		nand_do_upgrade "$1"
		;;
	alfa-network,ap120c-ac)
		part="$(awk -F 'ubi.mtd=' '{printf $2}' /proc/cmdline | sed -e 's/ .*$//')"
		if [ "$part" = "rootfs1" ]; then
			fw_setenv active 2 || exit 1
			CI_UBIPART="rootfs2"
		else
			fw_setenv active 1 || exit 1
			CI_UBIPART="rootfs1"
		fi
		nand_do_upgrade "$1"
		;;
	asus,map-ac1300|\
	asus,map-ac2200|\
	asus,rt-ac42u|\
	asus,rt-ac58u)
		CI_KERNPART="linux"
		nand_do_upgrade "$1"
		;;
	cellc,rtl30vw)
		CI_UBIPART="ubifs"
		askey_do_upgrade "$1"
		;;
	glinet,gl-b2200)
		CI_KERNPART="0:HLOS"
		CI_ROOTPART="rootfs"
		CI_DATAPART="rootfs_data"
		emmc_do_upgrade "$1"
		;;
	google,wifi)
		export_bootdevice
		export_partdevice CI_ROOTDEV 0
		CI_KERNPART="kernel"
		CI_ROOTPART="rootfs"
		emmc_do_upgrade "$1"
		;;
	huawei,ap4050dn)
		# Store beginning address of the "uboot" partition
		# as KernelA address and KernelB address, each to ResultA & ResultB
		# This is the address from which the bootloader will try to load the u-boot that we use as loader.
		HUAWEI_AP4050DN_LOADADDR="\x00\x00\x70\x00\x00\x00\x70\x00"
		echo -n -e $HUAWEI_AP4050DN_LOADADDR | dd of=$(find_mtd_part ResultA) bs=1 seek=$((0x4264)) conv=notrunc
		echo -n -e $HUAWEI_AP4050DN_LOADADDR | dd of=$(find_mtd_part ResultA) bs=1 seek=$((0x40264)) conv=notrunc
		echo -n -e $HUAWEI_AP4050DN_LOADADDR | dd of=$(find_mtd_part ResultB) bs=1 seek=$((0x4264)) conv=notrunc
		default_do_upgrade "$1"
		;;
	linksys,ea6350v3|\
	linksys,ea8300|\
	linksys,mr6350|\
	linksys,mr8300|\
	linksys,mr9000|\
	linksys,whw01|\
	linksys,whw03v2)
		platform_do_upgrade_linksys "$1"
		;;
	linksys,whw03)
		platform_do_upgrade_linksys_emmc "$1"
		;;
	meraki,mr20|\
	meraki,mr70|\
	meraki,gx20|\
	meraki,z3|\
	meraki,z3c)
		# DO NOT set CI_KERNPART to part.safe,
		# that is used for chain-loading an unlocked u-boot
		# if part.safe is overwritten, then u-boot is lost!
		CI_KERNPART="part.old"
		nand_do_upgrade "$1"
		;;
	meraki,mr30h|\
	meraki,mr33|\
	meraki,mr74)
		CI_KERNPART="part.safe"
		nand_do_upgrade "$1"
		;;
	mikrotik,cap-ac|\
	mikrotik,hap-ac2|\
	mikrotik,hap-ac3-lte6-kit|\
	mikrotik,lhgg-60ad|\
	mikrotik,sxtsq-5-ac|\
	mikrotik,wap-ac|\
	mikrotik,wap-ac-lte|\
	mikrotik,wap-r-ac)
		[ "$(rootfs_type)" = "tmpfs" ] && mtd erase firmware
		default_do_upgrade "$1"
		;;
	mikrotik,hap-ac3)
		platform_do_upgrade_mikrotik_nand "$1"
		;;
	netgear,rbr40|\
	netgear,rbs40|\
	netgear,rbr50|\
	netgear,rbs50|\
	netgear,srr60|\
	netgear,srs60)
		platform_do_upgrade_netgear_orbi_upgrade "$1"
		;;
	openmesh,a42|\
	openmesh,a62|\
	plasmacloud,pa1200|\
	plasmacloud,pa2200)
		PART_NAME="inactive"
		platform_do_upgrade_dualboot_datachk "$1"
		;;
	sony,ncp-hg100-cellular)
		sony_emmc_do_upgrade "$1"
		;;
	sophos,apx120)
		CI_UBIPART="rootfs"
		# Strip fwtool trailer for eraseblock alignment before ubiformat.
		fwtool -q -t -i /dev/null "$1" || true
		nand_do_upgrade "$1"
		;;
	teltonika,rutx10|\
	teltonika,rutx50|\
	zte,mf18a|\
	zte,mf282plus|\
	zte,mf286d|\
	zte,mf287|\
	zte,mf287plus|\
	zte,mf287pro|\
	zte,mf289f)
		CI_UBIPART="rootfs"
		nand_do_upgrade "$1"
		;;
	ubnt,utr)
		CI_UBIPART="kernel1"
		CI_KERNPART="vol"
		nand_do_upgrade "$1"
		;;
	zyxel,nbg6617)
		zyxel_do_upgrade "$1"
		;;
	*)
		default_do_upgrade "$1"
		;;
	esac
}

platform_copy_config() {
	case "$(board_name)" in
	glinet,gl-b2200|\
	google,wifi|\
	linksys,whw03)
		emmc_copy_config
		;;
	esac
	return 0;
}
