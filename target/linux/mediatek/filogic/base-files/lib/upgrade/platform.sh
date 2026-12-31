REQUIRE_IMAGE_METADATA=1
RAMFS_COPY_BIN='fitblk fit_check_sign tr mktemp wc fwtool'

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
		prov_lebs=0
		if [ "${UPGRADE_OPT_ADD_PROVISIONING:-0}" -gt 0 ] && [ -z "$(nand_find_volume "$ubidev" provisioning)" ]; then
			prov_lebs=$(( (131072 + leb_sz - 1) / leb_sz ))
		fi
		need_lebs=$(( (klen + leb_sz - 1) / leb_sz + (rlen + leb_sz - 1) / leb_sz + prov_lebs + 14 ))
		if [ "$need_lebs" -gt $((avail + reclaim)) ]; then
			echo "Image needs ${need_lebs} UBI LEBs (kernel=${klen}B root=${rlen}B prov=${prov_lebs} +14 overlay), but ${ubidev} only has $((avail + reclaim)) LEBs." >&2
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

jdcloud_recp03_preflight() {
	local file="$1"
	local devname part_sectors rcf1 rcf2 img_bytes wrc rc1 rc2 img_blocks bk_bytes tail_blocks

	fit_check_image "$file" || return $?
	export_fitblk_bootdev
	if [ "$CI_METHOD" != "emmc" ] || [ -z "$EMMC_KERN_DEV" ] || [ ! -b "$EMMC_KERN_DEV" ]; then
		echo "Cannot resolve eMMC FIT target block device (CI_METHOD=${CI_METHOD:-none} dev=${EMMC_KERN_DEV:-none})." >&2
		return 74
	fi
	devname="${EMMC_KERN_DEV##*/}"
	part_sectors="$(cat "/sys/class/block/${devname}/size" 2>/dev/null)"
	case "$part_sectors" in ''|*[!0-9]*|0) echo "Unreadable block sector count for $EMMC_KERN_DEV" >&2; return 74 ;; esac

	rcf1="$(mktemp)" || return 74
	rcf2="$(mktemp)" || { rm -f "$rcf1"; return 74; }
	img_bytes="$( (get_image "$file"; echo $? > "$rcf1") | (fwtool -i /dev/null -T -; echo $? > "$rcf2") | wc -c )"
	wrc=$?; rc1="$(cat "$rcf1" 2>/dev/null)"; rc2="$(cat "$rcf2" 2>/dev/null)"
	rm -f "$rcf1" "$rcf2"
	if [ "$wrc" -ne 0 ] || [ "$rc1" != "0" ] || [ "$rc2" != "0" ]; then
		echo "Failed measuring fwtool-stripped FIT size (get=$rc1 fwtool=$rc2 wc=$wrc)." >&2
		return 74
	fi
	case "$img_bytes" in ''|*[!0-9]*|0) echo "Invalid stripped FIT byte size: $img_bytes" >&2; return 74 ;; esac

	img_blocks=$(( (img_bytes + 511) / 512 ))
	if [ -n "$UPGRADE_BACKUP" ] && [ -r "$UPGRADE_BACKUP" ]; then
		bk_bytes="$(wc -c < "$UPGRADE_BACKUP" 2>/dev/null)"
		case "$bk_bytes" in ''|*[!0-9]*) echo "Invalid backup size" >&2; return 74 ;; esac
		tail_blocks=$(( (bk_bytes + 511) / 512 ))
		[ "$tail_blocks" -lt 8 ] && tail_blocks=8
	else
		tail_blocks=8
	fi
	if [ $((img_blocks + tail_blocks)) -gt "$part_sectors" ]; then
		echo "FIT image ($img_blocks sectors + $tail_blocks tail) exceeds $EMMC_KERN_DEV ($part_sectors sectors)." >&2
		return 74
	fi
	return 0
}

asus_initial_setup()
{
	# initialize UBI if it's running on initramfs
	[ "$(rootfs_type)" = "tmpfs" ] || return 0

	ubirmvol /dev/ubi0 -N rootfs
	ubirmvol /dev/ubi0 -N rootfs_data
	ubirmvol /dev/ubi0 -N jffs2
	ubimkvol /dev/ubi0 -N jffs2 -s 0x3e000
}

buffalo_initial_setup()
{
	local mtdnum="$( find_mtd_index ubi )"
	if [ ! "$mtdnum" ]; then
		echo "unable to find mtd partition ubi"
		return 1
	fi

	ubidetach -m "$mtdnum"
	ubiformat /dev/mtd$mtdnum -y
}

jiorouter_initial_setup()
{
	[ "$(rootfs_type)" = "tmpfs" ] || return 0

	local mtdnum="$( find_mtd_index ubi )"
	if [ ! "$mtdnum" ]; then
		echo "unable to find mtd partition ubi"
		return 1
	fi

	ubidetach -m "$mtdnum" 2>/dev/null
	ubiformat /dev/mtd$mtdnum -y || exit 1
	ubiattach -m "$mtdnum" || exit 1

	local ubidev="$(nand_find_ubi ubi)"
	[ -n "$ubidev" ] || { echo "cannot attach ubi"; exit 1; }

	if ! ubimkvol /dev/$ubidev -n 0 -N u-boot-env -s 0x80000; then
		echo "failed to create u-boot-env volume - aborting"
		exit 1
	fi

	local envdev="$(nand_find_volume "$ubidev" u-boot-env)"
	[ -n "$envdev" ] || { echo "cannot find u-boot-env volume - aborting"; exit 1; }
	echo "/dev/$envdev 0x0 0x80000 0x1f000 5" > /etc/fw_env.config

	# Set boot arguments in freshly created U-Boot environment
	fw_setenv bootcmd 'ubi read 46000000 kernel;fdt addr $(fdtcontroladdr);fdt rm /signature;bootm 0x46000000'
	fw_setenv bootdelay 0
	fw_setenv ipaddr ''
}

xiaomi_initial_setup()
{
	# initialize UBI and setup uboot-env if it's running on initramfs
	[ "$(rootfs_type)" = "tmpfs" ] || return 0

	local mtdnum="$( find_mtd_index ubi )"
	if [ ! "$mtdnum" ]; then
		echo "unable to find mtd partition ubi"
		return 1
	fi

	local kern_mtdnum="$( find_mtd_index ubi_kernel )"
	if [ ! "$kern_mtdnum" ]; then
		echo "unable to find mtd partition ubi_kernel"
		return 1
	fi

	ubidetach -m "$mtdnum"
	ubiformat /dev/mtd$mtdnum -y

	ubidetach -m "$kern_mtdnum"
	ubiformat /dev/mtd$kern_mtdnum -y

	if ! fw_printenv -n flag_try_sys2_failed &>/dev/null; then
		echo "failed to access u-boot-env. skip env setup."
		return 0
	fi

	fw_setenv -s - <<-EOF
		boot_wait on
		uart_en 1
		flag_boot_rootfs 0
		flag_last_success 1
		flag_boot_success 1
		flag_try_sys1_failed 8
		flag_try_sys2_failed 8
	EOF

	local board=$(board_name)
	case "$board" in
	xiaomi,mi-router-ax3000t|\
	xiaomi,mi-router-wr30u-stock)
		fw_setenv mtdparts "nmbm0:1024k(bl2),256k(Nvram),256k(Bdata),2048k(factory),2048k(fip),256k(crash),256k(crash_log),34816k(ubi),34816k(ubi1),32768k(overlay),12288k(data),256k(KF)"
		;;
	xiaomi,redmi-router-ax6000-stock)
		fw_setenv mtdparts "nmbm0:1024k(bl2),256k(Nvram),256k(Bdata),2048k(factory),2048k(fip),256k(crash),256k(crash_log),30720k(ubi),30720k(ubi1),51200k(overlay)"
		;;
	esac
}

update_oem_ubi_volume() {
	local oem_volume_name="$1"
	local oem_volume_part="${2:-$CI_UBIPART}"
	local oem_volume_size="$3"
	local oem_volume_data="$4"
	local oem_ubivol
	local mtdnum
	local ubidev

	mtdnum=$(find_mtd_index "$oem_volume_part")
	if [ ! "$mtdnum" ]; then
		return
	fi

	ubidev=$(nand_find_ubi "$oem_volume_part")
	if [ ! "$ubidev" ]; then
		ubiattach --mtdn="$mtdnum"
		ubidev=$(nand_find_ubi "$oem_volume_part")
	fi
	[ "$ubidev" ] || return

	oem_ubivol=$(nand_find_volume "$ubidev" "$oem_volume_name")
	[ "$oem_ubivol" ] || return

	ubirmvol "/dev/$ubidev" -N "$oem_volume_name"

	# return if no new size specified
	[ "$oem_volume_size" ] || return
	ubimkvol "/dev/$ubidev" -N "$oem_volume_name" -s "$oem_volume_size"

	# return if no new data specified
	[ "$oem_volume_data" ] || return
	ubiupdatevol "/dev/$ubidev" -s "$oem_volume_size" "$oem_volume_data"
}

# Write both volume sets used by the MediaTek SDK bootloader, so that
# whichever of the two it ends up selecting carries the new firmware.
mtk_dual_boot_flash_both_slots() {
	echo "UPGRADING SECOND SLOT"
	CI_KERNPART="kernel2"
	CI_ROOTPART="rootfs2"
	nand_do_flash_file "$1" || nand_do_upgrade_failed

	echo "UPGRADING PRIMARY SLOT"
	CI_KERNPART="kernel"
	CI_ROOTPART="rootfs"
	nand_do_flash_file "$1" || nand_do_upgrade_failed
}

platform_do_upgrade() {
	local board=$(board_name)

	case "$board" in
	abt,asr3000|\
	acer,predator-w6x-ubootmod|\
	asus,rt-ax59u-ubi|\
	asus,zenwifi-bt8-ubootmod|\
	bananapi,bpi-r3|\
	bananapi,bpi-r3-mini|\
	bananapi,bpi-r4|\
	bananapi,bpi-r4-2g5|\
	bananapi,bpi-r4-poe|\
	bananapi,bpi-r4-lite|\
	bananapi,bpi-r4-pro-4e|\
	bananapi,bpi-r4-pro-8x|\
	bazis,ax3000wm|\
	cetron,ct3003-ubootmod|\
	cmcc,a10-ubootmod|\
	cmcc,rax3000m|\
	cmcc,rax3000me|\
	comfast,cf-wa933-ubi|\
	comfast,cf-wr632ax-ubi|\
	comfast,cf-wr632ax-ubootmod|\
	creatlentem,clt-r30b1-ubi|\
	cudy,m3000-v1-ubootmod|\
	cudy,m3000-v2-yt8821-ubootmod|\
	cudy,tr3000-v1-ubootmod|\
	cudy,wbr3000uax-v1-ubootmod|\
	cudy,wr3000e-v1-ubootmod|\
	cudy,wr3000s-v1-ubootmod|\
	cudy,wr3000h-v1-ubootmod|\
	cudy,wr3000p-v1-ubootmod|\
	gatonetworks,gdsp|\
	glinet,gl-be10000-ubootmod|\
	globitel,bt-r320|\
	h3c,magic-nx30-pro|\
	imou,hx21|\
	jcg,q30-pro|\
	konka,komi-a31|\
	livinet,zr-3020-ubootmod|\
	mediatek,mt7981-rfb|\
	mediatek,mt7988a-rfb|\
	mercusys,h90x-v1-ubi|\
	mercusys,mr85x-ubi|\
	mercusys,mr90x-v1-ubi|\
	netis,eap930-v1|\
	netis,n6-v2|\
	netis,nx30v2|\
	netis,nx31|\
	netis,nx32u|\
	nokia,ea0326gmp|\
	openwrt,one|\
	oray,pgy-x1pro|\
	netcore,n60|\
	netcore,n60-pro|\
	qihoo,360t7|\
	qihoo,360t7-ubi|\
	routerich,ax3000-ubootmod|\
	routerich,be7200|\
	snr,snr-cpe-ax2|\
	teralink,tl3020-256mb|\
	tplink,be450-ubi|\
	tplink,tl-7dr7230-v1|\
	tplink,tl-7dr7230-v2|\
	tplink,tl-7dr7250-v1|\
	tplink,tl-7dr7299-v1|\
	tplink,tl-xdr4288|\
	tplink,tl-xdr6086|\
	tplink,tl-xdr6088|\
	tplink,tl-xtr8488|\
	wavlink,wl-wnt100x3-ubootmod|\
	viettel,32x6|\
	viettel,nr3053|\
	wirelesstag,zx7981pd-ubootmod|\
	xiaomi,mi-router-ax3000t-ubootmod|\
	xiaomi,redmi-router-ax6000-ubootmod|\
	xiaomi,mi-router-wr30u-ubootmod|\
	zyxel,ex5601-t0-ubootmod|\
	zyxel,wx5600-t0-ubootmod)
		fit_do_upgrade "$1"
		;;
	acer,predator-w6|\
	acer,predator-w6d|\
	acer,vero-w6m|\
	airpi,ap3000m|\
	arcadyan,mozart|\
	benton,sn-r1|\
	glinet,gl-be14000|\
	glinet,gl-mt2500|\
	glinet,gl-mt2500-airoha|\
	glinet,gl-mt6000|\
	glinet,gl-x3000|\
	glinet,gl-xe3000|\
	cmcc,xr30-emmc|\
	hiveton,h5000m|\
	huasifei,wh3000-emmc|\
	huasifei,wh3000-pro-emmc|\
	smartrg,sdg-8612|\
	smartrg,sdg-8614|\
	smartrg,sdg-8622|\
	smartrg,sdg-8632|\
	smartrg,sdg-8712|\
	smartrg,sdg-8732|\
	smartrg,sdg-8733|\
	smartrg,sdg-8733a|\
	smartrg,sdg-8734|\
	supergateway,s20l|\
	supergateway,s20m|\
	supergateway,s20p|\
	smartrg,sdg-9000|\
	zbtlink,zbt-z8102ax-v2-emmc)
		CI_KERNPART="kernel"
		CI_ROOTPART="rootfs"
		emmc_do_upgrade "$1"
		;;
	airtel,aap4221zy)
		# ZyXEL zloader requires a "zyfwinfo" UBI volume with valid
		# metadata (magic + checksum) to select the boot partition.
		# Without it, zloader refuses to boot the firmware. It has to be
		# written before nand_do_upgrade(), which sizes rootfs_data to
		# fill the remaining space.
		local ubidev="$(nand_attach_ubi "${CI_UBIPART:-ubi}")"
		[ "$ubidev" ] || nand_do_upgrade_failed
		local vol="$(nand_find_volume "$ubidev" zyfwinfo)"
		if [ ! "$vol" ]; then
			# rootfs_data may occupy all LEBs, nand_do_upgrade() recreates it
			[ "$(nand_find_volume "$ubidev" rootfs_data)" ] && \
				ubirmvol /dev/$ubidev -N rootfs_data
			if ! ubimkvol /dev/$ubidev -N zyfwinfo -s 256 -t dynamic; then
				echo "cannot create zyfwinfo volume"
				nand_do_upgrade_failed
			fi
			vol="$(nand_find_volume "$ubidev" zyfwinfo)"
		fi
		local tmpfile="/tmp/zyfwinfo.bin"
		echo -n -e '\x45\x58\x59\x5A\x02\x00\xB3\x15\x00\x01\x00\x00' > "$tmpfile"
		dd if=/dev/zero bs=1 count=242 >> "$tmpfile" 2>/dev/null
		echo -n -e '\x1B\x02' >> "$tmpfile"
		ubiupdatevol /dev/$vol -s 256 "$tmpfile"
		rm -f "$tmpfile"
		nand_do_upgrade "$1"
		;;
	asus,rt-ax52|\
	asus,rt-ax57m|\
	asus,rt-ax59u|\
	asus,tuf-ax4200|\
	asus,tuf-ax4200q|\
	asus,tuf-ax6000|\
	asus,zenwifi-bt8)
		CI_UBIPART="UBI_DEV"
		CI_KERNPART="linux"
		nand_do_upgrade "$1"
		;;
	buffalo,wsr-3000ax4p|\
	sdmc,mt3053|\
	xiaomi,mi-router-ax3000t|\
	xiaomi,mi-router-wr30u-stock|\
	xiaomi,redmi-router-ax6000-stock)
		CI_KERN_UBIPART="ubi_kernel"
		CI_ROOT_UBIPART="ubi"
		CI_DATA_UBIPART="ubi"
		nand_do_upgrade "$1"
		;;
	buffalo,wsr-6000ax8|\
	cudy,wr3000h-v1|\
	cudy,wr3000p-v1|\
	huasifei,wh3000-pro-nand|\
	huasifei,wh3000r-nand|\
	jiorouter,ax6000-jidu6101|\
	jiorouter,ax6000-jidu6j01)
		CI_UBIPART="ubi"
		nand_do_upgrade "$1"
		;;
	cudy,re3000-v1|\
	cudy,wr3000-v1|\
	kebidumei,ax3000-u22|\
	totolink,x6000r|\
	wavlink,wl-wn573hx3|\
	widelantech,wap430x|\
	yuncore,ax835)
		default_do_upgrade "$1"
		;;
	dlink,aquila-pro-ai-e30-a1|\
	dlink,aquila-pro-ai-m30-a1|\
	dlink,aquila-pro-ai-m60-a1)
		fw_setenv sw_tryactive 0
		nand_do_upgrade "$1"
		;;
	elecom,wrc-x3000gs3|\
	elecom,wrc-x6000gsd|\
	elecom,wrc-x6000qs)
		local bootnum="$(mstc_rw_bootnum)"
		case "$bootnum" in
		1|2)
			CI_UBIPART="ubi$bootnum"
			[ -z "$(find_mtd_index $CI_UBIPART)" ] &&
				CI_UBIPART="ubi"
			;;
		*)
			v "invalid bootnum found ($bootnum), rebooting..."
			nand_do_upgrade_failed
			;;
		esac
		nand_do_upgrade "$1"
		;;
	mercusys,h90x-v1|\
	mercusys,mr80x-v3|\
	mercusys,mr85x|\
	mercusys,mr90x-v1|\
	tplink,archer-ax80-v1|\
	tplink,archer-ax80-v1-eu|\
	tplink,be450|\
	tplink,ex820v|\
	tplink,re6000xd)
		CI_UBIPART="ubi0"
		nand_do_upgrade "$1"
		;;
	ltc,vl7m19k)
		mtk_dual_boot_flash_both_slots "$1"
		# clear any marker the bootloader set after failing to verify
		fw_setenv dual_boot.slot_0_invalid 0
		fw_setenv dual_boot.slot_1_invalid 0
		nand_do_upgrade_success
		;;
	netgear,eax17)
		mtk_dual_boot_flash_both_slots "$1"
		nand_do_upgrade_success
		;;
	tplink,fr365-v1|\
	zbtlink,zbt-z8803be)
		CI_UBIPART="ubi"
		CI_KERNPART="kernel"
		CI_ROOTPART="rootfs"
		nand_do_upgrade "$1"
		;;
	teltonika,rutc50)
		CI_UBIPART="$(cmdline_get_var ubi.mtd)"
		nand_do_upgrade "$1"
		;;
	nradio,c8-668gl)
		CI_DATAPART="rootfs_data"
		CI_KERNPART="kernel_2nd"
		CI_ROOTPART="rootfs_2nd"
		emmc_do_upgrade "$1"
		;;
	ubnt,unifi-6-plus)
		CI_KERNPART="kernel0"
		EMMC_ROOT_DEV="$(cmdline_get_var root)"
		emmc_do_upgrade "$1"
		;;
	unielec,u7981-01*)
		local rootdev="$(cmdline_get_var root)"
		rootdev="${rootdev##*/}"
		rootdev="${rootdev%p[0-9]*}"
		case "$rootdev" in
		mmc*)
			CI_ROOTDEV="$rootdev"
			CI_KERNPART="kernel"
			CI_ROOTPART="rootfs"
			emmc_do_upgrade "$1"
			;;
		*)
			CI_KERNPART="fit"
			nand_do_upgrade "$1"
			;;
		esac
		;;
	jdcloud,re-cp-03)
		jdcloud_recp03_preflight "$1" || return 74
		fit_do_upgrade "$1"
		;;
	wirelesstag,zx7981pd-stock|\
	wirelesstag,zx7981pg)
		nand_tar_capacity_preflight "$board" "$1" "${CI_UBIPART:-ubi}" || return 74
		nand_do_upgrade "$1"
		;;
	*)
		nand_do_upgrade "$1"
		;;
	esac
}

PART_NAME=firmware

platform_check_image() {
	local board=$(board_name)

	[ "$#" -gt 1 ] && return 1

	case "$board" in
	abt,asr3000|\
	acer,predator-w6x-ubootmod|\
	asus,rt-ax59u-ubi|\
	asus,zenwifi-bt8-ubootmod|\
	bananapi,bpi-r3|\
	bananapi,bpi-r3-mini|\
	bananapi,bpi-r4|\
	bananapi,bpi-r4-2g5|\
	bananapi,bpi-r4-poe|\
	bananapi,bpi-r4-lite|\
	bananapi,bpi-r4-pro-4e|\
	bananapi,bpi-r4-pro-8x|\
	bazis,ax3000wm|\
	cetron,ct3003-ubootmod|\
	cmcc,a10-ubootmod|\
	cmcc,rax3000m|\
	cmcc,rax3000me|\
	comfast,cf-wa933-ubi|\
	comfast,cf-wr632ax-ubi|\
	comfast,cf-wr632ax-ubootmod|\
	creatlentem,clt-r30b1-ubi|\
	cudy,m3000-v1-ubootmod|\
	cudy,m3000-v2-yt8821-ubootmod|\
	cudy,tr3000-v1-ubootmod|\
	cudy,wbr3000uax-v1-ubootmod|\
	cudy,wr3000e-v1-ubootmod|\
	cudy,wr3000s-v1-ubootmod|\
	cudy,wr3000h-v1-ubootmod|\
	cudy,wr3000p-v1-ubootmod|\
	gatonetworks,gdsp|\
	glinet,gl-be10000-ubootmod|\
	globitel,bt-r320|\
	h3c,magic-nx30-pro|\
	imou,hx21|\
	imou,lc-hx3001|\
	jcg,q30-pro|\
	konka,komi-a31|\
	livinet,zr-3020-ubootmod|\
	mediatek,mt7981-rfb|\
	mediatek,mt7988a-rfb|\
	mercusys,h90x-v1-ubi|\
	mercusys,mr85x-ubi|\
	mercusys,mr90x-v1-ubi|\
	nokia,ea0326gmp|\
	netis,eap930-v1|\
	netis,n6-v2|\
	netis,nx32u|\
	openwrt,one|\
	oray,pgy-x1pro|\
	netcore,n60|\
	netcore,n60-pro|\
	qihoo,360t7|\
	qihoo,360t7-ubi|\
	routerich,ax3000-ubootmod|\
	teralink,tl3020-256mb|\
	tplink,be450-ubi|\
	tplink,tl-7dr7230-v1|\
	tplink,tl-7dr7230-v2|\
	tplink,tl-7dr7250-v1|\
	tplink,tl-xdr4288|\
	tplink,tl-xdr6086|\
	tplink,tl-xdr6088|\
	tplink,tl-xtr8488|\
	wavlink,wl-wnt100x3-ubootmod|\
	viettel,32x6|\
	viettel,nr3053|\
	wirelesstag,zx7981pd-ubootmod|\
	xiaomi,mi-router-ax3000t-ubootmod|\
	xiaomi,redmi-router-ax6000-ubootmod|\
	xiaomi,mi-router-wr30u-ubootmod|\
	zyxel,ex5601-t0-ubootmod)
		fit_check_image "$1"
		return $?
		;;
	benton,sn-r1|\
	creatlentem,clt-r30b1|\
	creatlentem,clt-r30b1-112m|\
	hiveton,h5000m|\
	nradio,c8-668gl)
		# tar magic `ustar`
		magic="$(dd if="$1" bs=1 skip=257 count=5 2>/dev/null)"

		[ "$magic" != "ustar" ] && {
			echo "Invalid image type."
			return 1
		}

		return 0
		;;
	jdcloud,re-cp-03)
		jdcloud_recp03_preflight "$1"
		return $?
		;;
	wirelesstag,zx7981pd-stock|\
	wirelesstag,zx7981pg)
		nand_do_platform_check "$board" "$1" || return 74
		nand_tar_capacity_preflight "$board" "$1" "${CI_UBIPART:-ubi}" || return 74
		return 0
		;;
	*)
		nand_do_platform_check "$board" "$1"
		return $?
		;;
	esac

	return 0
}

platform_copy_config() {
	case "$(board_name)" in
	acer,predator-w6|\
	acer,predator-w6d|\
	acer,vero-w6m|\
	airpi,ap3000m|\
	arcadyan,mozart|\
	benton,sn-r1|\
	glinet,gl-be14000|\
	glinet,gl-mt2500|\
	glinet,gl-mt2500-airoha|\
	glinet,gl-mt6000|\
	glinet,gl-x3000|\
	glinet,gl-xe3000|\
	globitel,bt-r320|\
	cmcc,xr30-emmc|\
	hiveton,h5000m|\
	huasifei,wh3000-emmc|\
	huasifei,wh3000-pro-emmc|\
	jdcloud,re-cp-03|\
	nradio,c8-668gl|\
	smartrg,sdg-8612|\
	smartrg,sdg-8614|\
	smartrg,sdg-8622|\
	smartrg,sdg-8632|\
	smartrg,sdg-8712|\
	smartrg,sdg-8732|\
	smartrg,sdg-8733|\
	smartrg,sdg-8733a|\
	smartrg,sdg-8734|\
	supergateway,s20l|\
	supergateway,s20m|\
	supergateway,s20p|\
	smartrg,sdg-9000|\
	ubnt,unifi-6-plus|\
	zbtlink,zbt-z8102ax-v2-emmc)
		emmc_copy_config
		;;
	bananapi,bpi-r3|\
	bananapi,bpi-r3-mini|\
	bananapi,bpi-r4|\
	bananapi,bpi-r4-2g5|\
	bananapi,bpi-r4-poe|\
	bananapi,bpi-r4-lite|\
	bananapi,bpi-r4-pro-4e|\
	bananapi,bpi-r4-pro-8x|\
	cmcc,rax3000m|\
	cmcc,rax3000me|\
	gatonetworks,gdsp|\
	mediatek,mt7988a-rfb)
		if [ "$CI_METHOD" = "emmc" ]; then
			emmc_copy_config
		fi
		;;
	esac
}

platform_pre_upgrade() {
	local board=$(board_name)

	case "$board" in
	asus,rt-ax52|\
	asus,rt-ax57m|\
	asus,rt-ax59u|\
	asus,tuf-ax4200|\
	asus,tuf-ax4200q|\
	asus,tuf-ax6000|\
	asus,zenwifi-bt8)
		asus_initial_setup
		;;
	buffalo,wsr-3000ax4p)
		update_oem_ubi_volume "rootfs"      "ubi_kernel" "4"
		update_oem_ubi_volume "rootfs_data" "ubi_kernel"
		update_oem_ubi_volume "dpi"         "ubi"
		;;
	buffalo,wsr-6000ax8)
		buffalo_initial_setup
		;;
	elecom,wrc-x6000gsd|\
	elecom,wrc-x6000qs)
		local delay=$(fw_printenv -n bootmenu_delay)

		[ -z "$delay" ] || [ "$delay" -eq "0" ] && \
			fw_setenv bootmenu_delay 3
		;;
	jiorouter,ax6000-jidu6101|\
	jiorouter,ax6000-jidu6j01)
		jiorouter_initial_setup
		;;
	sdmc,mt3053|\
	xiaomi,mi-router-ax3000t|\
	xiaomi,mi-router-wr30u-stock|\
	xiaomi,redmi-router-ax6000-stock)
		xiaomi_initial_setup
		;;
	esac
}
