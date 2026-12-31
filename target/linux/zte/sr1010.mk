# SPDX-License-Identifier: GPL-2.0-only
# External bootloader and header templates supplied by the user from device backup.
# Leave unset to build initramfs.itb only (graceful degradation).
SR1010_UBOOT_BIN ?=
SR1010_HEADER_BIN ?=
SR1010_OPENSSL := $(if $(wildcard $(STAGING_DIR_HOST)/bin/openssl),$(STAGING_DIR_HOST)/bin/openssl,openssl)
