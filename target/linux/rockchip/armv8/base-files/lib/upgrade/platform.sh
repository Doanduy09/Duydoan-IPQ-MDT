REQUIRE_IMAGE_METADATA=1

rockchip_require_bootdisk() {
	local diskdev
	export_bootdevice && export_partdevice diskdev 0 || {
		echo "Unable to determine Rockchip upgrade boot disk." >&2
		return 74
	}
	[ -b "/dev/$diskdev" ] || {
		echo "Resolved upgrade disk /dev/$diskdev is not a block device." >&2
		return 74
	}
	return 0
}

platform_check_image() {
	rockchip_require_bootdisk || return $?
	legacy_sdcard_check_image "$1"
}

platform_copy_config() {
	local partdev rc=0

	export_partdevice partdev 1 || {
		echo "Unable to determine boot partition for config backup." >&2
		return 1
	}
	[ -b "/dev/$partdev" ] || {
		echo "Boot partition /dev/$partdev is not a block device." >&2
		return 1
	}
	mount -o rw,noatime "/dev/$partdev" /mnt || return 1
	if ! cp -af "$UPGRADE_BACKUP" "/mnt/$BACKUP_FILE" || ! sync; then
		rc=1
	fi
	if ! umount /mnt; then
		rc=1
	fi
	return "$rc"
}

platform_do_upgrade() {
	rockchip_require_bootdisk || return $?
	legacy_sdcard_do_upgrade "$1"
}
