#
# Copyright (C) 2024 OpenWrt.org
#

PART_NAME=firmware
RAMFS_COPY_BIN='fitblk fit_check_sign'

REQUIRE_IMAGE_METADATA=1

platform_check_image() {
	local board=$(board_name)

	[ "$#" -gt 1 ] && return 1

	case "$board" in
	airoha,en7523-ax3000-router)
		local magic="$(get_magic_long "$1")"
		if [ "$magic" != "d00dfeed" ]; then
			echo "Invalid image type (expected FIT magic d00dfeed, got $magic)."
			return 1
		fi
		if [ -e /sys/firmware/devicetree/base/chosen/rootdisk ]; then
			fit_check_image "$1"
			return $?
		fi
		return 0
		;;
	esac

	echo "Unsupported board: $board"
	return 1
}

platform_do_upgrade() {
	local board=$(board_name)

	case "$board" in
	airoha,en7523-ax3000-router)
		if [ -e /sys/firmware/devicetree/base/chosen/rootdisk ]; then
			fit_do_upgrade "$1"
		else
			PART_NAME=firmware
			default_do_upgrade "$1"
		fi
		;;
	*)
		default_do_upgrade "$1"
		;;
	esac
}

platform_pre_upgrade() {
	sync
}
