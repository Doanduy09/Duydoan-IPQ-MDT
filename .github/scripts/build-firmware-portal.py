#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# [VERIFIED-GOLDEN: firmware-finder-portal-builder-v3-26groups | 2026-12-19 | DO NOT MODIFY UNLESS TARGETED]
"""
Build the Duydoan Firmware Finder static portal dataset (devices.json) from live
GitHub Releases across all 26 firmware groups, and optionally synchronize clean
Release titles, idempotent Rollback prefixes, and the ota-manifest 26-group directory.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

DEFAULT_REPO = "Doanduy09/Duydoan-IPQ-MDT"
PORTAL_URL = "https://doanduy09.github.io/Duydoan-IPQ-MDT/"
ROLLBACK_PREFIX = "⏪ [Rollback] "
TAG_RE = re.compile(r"^(.+?)-(\d{4}\.\d{2}\.\d{2}-\d{4})(?:-r(\d+)(?:-a(\d+))?)?$")
CHECKSUM_RE = re.compile(r"^([0-9a-fA-F]{64})\s+\*?(.+)$")

# Canonical metadata for all 26 release groups (order = visual hierarchy)
GROUP_SPECS: dict[str, dict] = {
    "Duydoan-WiFi7-QualcommBE-IPQ95xx": {
        "order": 1,
        "family": "wifi7",
        "family_label": "Qualcomm Wi-Fi 7 (K6.18 PPE)",
        "short_label": "Wi-Fi 7 · IPQ95xx",
        "branch": "qualcommbe-wifi7",
        "kernel": "6.18",
        "accel": "Qualcomm PPE + ath12k Wi-Fi 7",
        "passwall": False,
        "title_base": "[Wi-Fi 7 · IPQ95xx] BE7000/BE7000 Pro/BE10000/BE10000 Pro/LN6001 · K6.18 PPE · Thuần",
    },
    "Duydoan-WiFi7-QualcommBE-IPQ95xx-Passwall": {
        "order": 2,
        "family": "wifi7",
        "family_label": "Qualcomm Wi-Fi 7 (K6.18 PPE)",
        "short_label": "Wi-Fi 7 · IPQ95xx",
        "branch": "qualcommbe-wifi7",
        "kernel": "6.18",
        "accel": "Qualcomm PPE + ath12k Wi-Fi 7",
        "passwall": True,
        "title_base": "[Wi-Fi 7 · IPQ95xx] BE10000/BE10000 Pro/SBE1V1K/LN6001/Kiwi · K6.18 PPE · PassWall2",
    },
    "Duydoan-WiFi7-QualcommBE-IPQ53xx": {
        "order": 3,
        "family": "wifi7",
        "family_label": "Qualcomm Wi-Fi 7 (K6.18 PPE)",
        "short_label": "Wi-Fi 7 · IPQ53xx",
        "branch": "qualcommbe-wifi7",
        "kernel": "6.18",
        "accel": "Qualcomm PPE + ath12k Wi-Fi 7",
        "passwall": False,
        "title_base": "[Wi-Fi 7 · IPQ53xx] Flint 3 / GL-BE6500 / Xiaomi BE6500 / JDCloud BE6500 & ER2 · K6.18 PPE · Thuần",
    },
    "Duydoan-WiFi7-QualcommBE-IPQ53xx-Passwall": {
        "order": 4,
        "family": "wifi7",
        "family_label": "Qualcomm Wi-Fi 7 (K6.18 PPE)",
        "short_label": "Wi-Fi 7 · IPQ53xx",
        "branch": "qualcommbe-wifi7",
        "kernel": "6.18",
        "accel": "Qualcomm PPE + ath12k Wi-Fi 7",
        "passwall": True,
        "title_base": "[Wi-Fi 7 · IPQ53xx] Flint 3 / GL-BE6500 / JDCloud BE6500 & ER2 · K6.18 PPE · PassWall2",
    },
    "Duydoan-6.12-Filogic-MT7981-HNAT-WED": {
        "order": 5,
        "family": "filogic-wed",
        "family_label": "MediaTek Filogic 25.12 (K6.12 mt_wifi HNAT/WED)",
        "short_label": "25.12 · MT7981 HNAT/WED",
        "branch": "filogic-wed-25.12",
        "kernel": "6.12",
        "accel": "mt_wifi + HNAT/WED",
        "passwall": False,
        "title_base": "[25.12 · MT7981] Filogic AX3000 · K6.12 mt_wifi HNAT/WED · Thuần",
    },
    "Duydoan-6.12-Filogic-MT7981-HNAT-WED-Passwall": {
        "order": 6,
        "family": "filogic-wed",
        "family_label": "MediaTek Filogic 25.12 (K6.12 mt_wifi HNAT/WED)",
        "short_label": "25.12 · MT7981 HNAT/WED",
        "branch": "filogic-wed-25.12",
        "kernel": "6.12",
        "accel": "mt_wifi + HNAT/WED",
        "passwall": True,
        "title_base": "[25.12 · MT7981] Filogic AX3000 · K6.12 mt_wifi HNAT/WED · PassWall2",
    },
    "Duydoan-6.12-Filogic-MT7986-HNAT-WED": {
        "order": 7,
        "family": "filogic-wed",
        "family_label": "MediaTek Filogic 25.12 (K6.12 mt_wifi HNAT/WED)",
        "short_label": "25.12 · MT7986 HNAT/WED",
        "branch": "filogic-wed-25.12",
        "kernel": "6.12",
        "accel": "mt_wifi + HNAT/WED",
        "passwall": False,
        "title_base": "[25.12 · MT7986] Filogic AX4200/AX6000 · K6.12 mt_wifi HNAT/WED · Thuần",
    },
    "Duydoan-6.12-Filogic-MT7986-HNAT-WED-Passwall": {
        "order": 8,
        "family": "filogic-wed",
        "family_label": "MediaTek Filogic 25.12 (K6.12 mt_wifi HNAT/WED)",
        "short_label": "25.12 · MT7986 HNAT/WED",
        "branch": "filogic-wed-25.12",
        "kernel": "6.12",
        "accel": "mt_wifi + HNAT/WED",
        "passwall": True,
        "title_base": "[25.12 · MT7986] Filogic AX4200/AX6000 · K6.12 mt_wifi HNAT/WED · PassWall2",
    },
    "Duydoan-6.12-FullNSS-IPQ60xx": {
        "order": 9,
        "family": "qualcomm-nss",
        "family_label": "Qualcomm IPQ Full-NSS 25.12 (K6.12)",
        "short_label": "25.12 · IPQ60xx Full-NSS",
        "branch": "qualcomm-nss-25.12",
        "kernel": "6.12",
        "accel": "Full-NSS 12.5",
        "passwall": False,
        "title_base": "[25.12 · IPQ60xx] Qualcomm Full-NSS 12.5 · K6.12 · Thuần",
    },
    "Duydoan-6.12-FullNSS-IPQ60xx-Passwall": {
        "order": 10,
        "family": "qualcomm-nss",
        "family_label": "Qualcomm IPQ Full-NSS 25.12 (K6.12)",
        "short_label": "25.12 · IPQ60xx Full-NSS",
        "branch": "qualcomm-nss-25.12",
        "kernel": "6.12",
        "accel": "Full-NSS 12.5",
        "passwall": True,
        "title_base": "[25.12 · IPQ60xx] Qualcomm Full-NSS 12.5 · K6.12 · PassWall2",
    },
    "Duydoan-6.12-FullNSS-IPQ807x": {
        "order": 11,
        "family": "qualcomm-nss",
        "family_label": "Qualcomm IPQ Full-NSS 25.12 (K6.12)",
        "short_label": "25.12 · IPQ807x Full-NSS",
        "branch": "qualcomm-nss-25.12",
        "kernel": "6.12",
        "accel": "Full-NSS 12.5",
        "passwall": False,
        "title_base": "[25.12 · IPQ807x] Qualcomm Full-NSS 12.5 · K6.12 · Thuần",
    },
    "Duydoan-6.12-FullNSS-IPQ807x-Passwall": {
        "order": 12,
        "family": "qualcomm-nss",
        "family_label": "Qualcomm IPQ Full-NSS 25.12 (K6.12)",
        "short_label": "25.12 · IPQ807x Full-NSS",
        "branch": "qualcomm-nss-25.12",
        "kernel": "6.12",
        "accel": "Full-NSS 12.5",
        "passwall": True,
        "title_base": "[25.12 · IPQ807x] Qualcomm Full-NSS 12.5 · K6.12 · PassWall2",
    },
    "Duydoan-Master-Qualcommax-IPQ50xx": {
        "order": 13,
        "family": "qualcomm-k618",
        "family_label": "Qualcomm IPQ50xx SNAPSHOT (K6.18 ath11k + Bridger)",
        "short_label": "K6.18 · IPQ50xx",
        "branch": "master",
        "kernel": "6.18",
        "accel": "NFTables Flow Offload + Bridger + BBR",
        "passwall": False,
        "title_base": "[K6.18 · IPQ50xx] Linksys MX/MR + GL-B3000/X2000 + Xiaomi AX6000/AX5400 · Thuần",
    },
    "Duydoan-Master-Passwall-Qualcommax-IPQ50xx": {
        "order": 14,
        "family": "qualcomm-k618",
        "family_label": "Qualcomm IPQ50xx SNAPSHOT (K6.18 ath11k + Bridger)",
        "short_label": "K6.18 · IPQ50xx",
        "branch": "master-passwall",
        "kernel": "6.18",
        "accel": "NFTables Flow Offload + Bridger + BBR",
        "passwall": True,
        "title_base": "[K6.18 · IPQ50xx] Linksys MX/MR + GL-B3000/X2000 + Xiaomi AX6000/AX5400 · PassWall2",
    },
    "Duydoan-Master-MediaTek-Filogic-All": {
        "order": 15,
        "family": "filogic-k618",
        "family_label": "MediaTek Filogic & MT7622 SNAPSHOT (K6.18 mt76 + PPE)",
        "short_label": "K6.18 · Filogic mt76",
        "branch": "master",
        "kernel": "6.18",
        "accel": "mt76 + PPE HNAT/WED",
        "passwall": False,
        "title_base": "[K6.18 · Filogic] MediaTek All-Devices (mt76 PPE) · Thuần",
    },
    "Duydoan-Master-Passwall-MediaTek-Filogic-All": {
        "order": 16,
        "family": "filogic-k618",
        "family_label": "MediaTek Filogic & MT7622 SNAPSHOT (K6.18 mt76 + PPE)",
        "short_label": "K6.18 · Filogic mt76",
        "branch": "master-passwall",
        "kernel": "6.18",
        "accel": "mt76 + PPE HNAT/WED",
        "passwall": True,
        "title_base": "[K6.18 · Filogic] MediaTek All-Devices (mt76 PPE) · PassWall2",
    },
    "Duydoan-Master-MediaTek-MT7622": {
        "order": 17,
        "family": "filogic-k618",
        "family_label": "MediaTek Filogic & MT7622 SNAPSHOT (K6.18 mt76 + PPE)",
        "short_label": "K6.18 · MT7622 mt76",
        "branch": "master",
        "kernel": "6.18",
        "accel": "mt76 + PPE HNAT/WED",
        "passwall": False,
        "title_base": "[K6.18 · MT7622] Linksys E8450 (RT3200) / Redmi AX6S / BPi-R64 / U6-LR · Thuần",
    },
    "Duydoan-Master-Passwall-MediaTek-MT7622": {
        "order": 18,
        "family": "filogic-k618",
        "family_label": "MediaTek Filogic & MT7622 SNAPSHOT (K6.18 mt76 + PPE)",
        "short_label": "K6.18 · MT7622 mt76",
        "branch": "master-passwall",
        "kernel": "6.18",
        "accel": "mt76 + PPE HNAT/WED",
        "passwall": True,
        "title_base": "[K6.18 · MT7622] Linksys E8450-UBI / Redmi AX6S / BPi-R64 · PassWall2",
    },
    "Duydoan-Master-Rockchip-ARMv8-All": {
        "order": 19,
        "family": "rockchip",
        "family_label": "Rockchip ARMv8 (K6.18 · 71 Boards)",
        "short_label": "K6.18 · Rockchip ARMv8",
        "branch": "rockchip",
        "kernel": "6.18",
        "accel": "NFTables Flow Offload + BBR",
        "passwall": False,
        "title_base": "[K6.18 · Rockchip] ARMv8 71 Boards (R2S..R6S/R28S/R76S, OPi5+, Radxa) · Thuần",
    },
    "Duydoan-Master-Passwall-Rockchip-ARMv8-All": {
        "order": 20,
        "family": "rockchip",
        "family_label": "Rockchip ARMv8 (K6.18 · 71 Boards)",
        "short_label": "K6.18 · Rockchip ARMv8",
        "branch": "rockchip",
        "kernel": "6.18",
        "accel": "NFTables Flow Offload + BBR",
        "passwall": True,
        "title_base": "[K6.18 · Rockchip] ARMv8 71 Boards (R2S..R6S/R28S/R76S, OPi5+, Radxa) · PassWall2",
    },
    "Duydoan-Master-Ramips-MT7621": {
        "order": 21,
        "family": "legacy-x86",
        "family_label": "MT7621 / IPQ40xx / x86-64 (K6.18)",
        "short_label": "K6.18 · MT7621",
        "branch": "master",
        "kernel": "6.18",
        "accel": "NFTables Flow Offload + Bridger + BBR",
        "passwall": False,
        "title_base": "[K6.18 · MT7621] ZBT-WG3526 (16M/32M) + Linksys EA/E + Xiaomi 3G/3 Pro/AC2100 + Zyxel NR7101 + vAP-120WD · Thuần",
    },
    "Duydoan-Master-Passwall-Ramips-MT7621": {
        "order": 22,
        "family": "legacy-x86",
        "family_label": "MT7621 / IPQ40xx / x86-64 (K6.18)",
        "short_label": "K6.18 · MT7621",
        "branch": "master-passwall",
        "kernel": "6.18",
        "accel": "NFTables Flow Offload + Bridger + BBR",
        "passwall": True,
        "title_base": "[K6.18 · MT7621] Xiaomi 3G/3 Pro/CR660x + EdgeRouter X + ER605 v2 · PassWall2",
    },
    "Duydoan-Master-IPQ40xx": {
        "order": 23,
        "family": "legacy-x86",
        "family_label": "MT7621 / IPQ40xx / x86-64 (K6.18)",
        "short_label": "K6.18 · IPQ40xx",
        "branch": "master",
        "kernel": "6.18",
        "accel": "NFTables Flow Offload + Bridger + BBR",
        "passwall": False,
        "title_base": "[K6.18 · IPQ40xx] Linksys WHW/MR/EA + ZTE MF28x + GL.iNet + R619AC (G-Dock) · Thuần",
    },
    "Duydoan-Master-Passwall-IPQ40xx": {
        "order": 24,
        "family": "legacy-x86",
        "family_label": "MT7621 / IPQ40xx / x86-64 (K6.18)",
        "short_label": "K6.18 · IPQ40xx",
        "branch": "master-passwall",
        "kernel": "6.18",
        "accel": "NFTables Flow Offload + Bridger + BBR",
        "passwall": True,
        "title_base": "[K6.18 · IPQ40xx] Linksys WHW/MR/EA8300 + GL-A1300/B2200 + R619AC 128M · PassWall2",
    },
    "Duydoan-Master-x86-64": {
        "order": 25,
        "family": "legacy-x86",
        "family_label": "MT7621 / IPQ40xx / x86-64 (K6.18)",
        "short_label": "K6.18 · x86-64",
        "branch": "master",
        "kernel": "6.18",
        "accel": "Multi-Core Soft-Router + BBR",
        "passwall": False,
        "title_base": "[K6.18 · x86-64] Soft-Router & VM (UEFI+BIOS) · Thuần",
    },
    "Duydoan-Master-Passwall-x86-64": {
        "order": 26,
        "family": "legacy-x86",
        "family_label": "MT7621 / IPQ40xx / x86-64 (K6.18)",
        "short_label": "K6.18 · x86-64",
        "branch": "master-passwall",
        "kernel": "6.18",
        "accel": "Multi-Core Soft-Router + BBR",
        "passwall": True,
        "title_base": "[K6.18 · x86-64] Soft-Router & VM (UEFI+BIOS) · PassWall2",
    },
}

# Friendly search aliases for popular devices (matched case-insensitively)
DEVICE_ALIASES: dict[str, list[str]] = {
    "wirelesstag_zx7981pd": ["ZX7981PD", "7981PD", "CPE 5G ZX7981PD", "WT-ZX7981PD"],
    "wirelesstag_zx7981pd-ubootmod": ["ZX7981PD U-BootMod", "7981PD OpenWrt Layout"],
    "wirelesstag_zx7981pd-stock": ["ZX7981PD Stock", "7981PD Stock U-Boot"],
    "openfi_6c": ["OpenFi 6C", "OpenFi6C", "CPE 5G OpenFi"],
    "xunlong_orangepi-5": ["OPi5", "OPi 5", "Orange Pi 5"],
    "xunlong_orangepi-5-plus": ["OPi5+", "OPi 5+", "OPi 5 Plus", "Orange Pi 5+"],
    "xunlong_orangepi-r1-plus": ["OPi R1+", "OPi R1 Plus"],
    "xunlong_orangepi-r1-plus-lts": ["OPi R1+ LTS", "OPi R1 Plus LTS"],
    "friendlyarm_nanopi-r2s": ["R2S", "NanoPi R2S"],
    "friendlyarm_nanopi-r3s": ["R3S", "NanoPi R3S"],
    "friendlyarm_nanopi-r4s": ["R4S", "NanoPi R4S"],
    "friendlyarm_nanopi-r4se": ["R4SE", "NanoPi R4SE"],
    "friendlyarm_nanopi-r5c": ["R5C", "NanoPi R5C"],
    "friendlyarm_nanopi-r5s": ["R5S", "NanoPi R5S"],
    "friendlyarm_nanopi-r6c": ["R6C", "NanoPi R6C"],
    "friendlyarm_nanopi-r6s": ["R6S", "NanoPi R6S"],
    "friendlyarm_nanopi-r28s": ["R28S", "NanoPi R28S", "RK3528"],
    "friendlyarm_nanopi-r76s": ["R76S", "NanoPi R76S"],
    "bananapi_bpi-r64": ["BPi-R64", "BPi R64", "Banana Pi R64"],
    "bananapi_bpi-r3": ["BPi-R3", "BPi R3", "Banana Pi R3"],
    "bananapi_bpi-r3-mini": ["BPi-R3 Mini", "BPi R3 Mini", "Banana Pi R3 Mini"],
    "bananapi_bpi-r4": ["BPi-R4", "BPi R4", "Banana Pi R4", "WiFi 7 BPi-R4"],
    "bananapi_bpi-r4-poe": ["BPi-R4 2.5GE", "BPi-R4 PoE", "Banana Pi R4"],
    "bananapi_bpi-r4-lite": ["BPi-R4 Lite", "Banana Pi R4 Lite"],
    "cudy_tr3000-v1": ["TR3000", "Cudy AX3000 Mini"],
    "cudy_tr3000-v1-ubootmod": ["TR3000 U-BootMod", "TR3000 OpenWrt Layout"],
    "cudy_wr3000h-v1": ["WR3000H", "WR3000", "Cudy WR3000"],
    "cudy_wr3000p-v1": ["WR3000P", "WR3000"],
    "cudy_wr3000s-v1": ["WR3000S", "WR3000"],
    "askey_sbe1v1k": ["SBE1V1K", "Askey WiFi 7", "10G WiFi 7"],
    "linksys_ln6001": ["LN6001", "Velop Micro 7", "Linksys WiFi 7"],
    "linksys_ln1301": ["LN1301", "MX4300", "Linksys MX4300", "Velop Pro 6E"],
    "linksys_e8450": ["E8450", "Belkin RT3200", "RT3200", "AX3200"],
    "linksys_e8450-ubi": ["E8450 UBI", "Belkin RT3200 UBI", "RT3200 UBI", "AX3200 UBI"],
    "linksys_mx2000": ["MX2000", "Atlas 6", "Velop AX3000"],
    "linksys_mx4200-v1": ["MX4200", "Velop AX4200 v1"],
    "linksys_mx4200-v2": ["MX4200 v2", "Velop AX4200 v2"],
    "linksys_mx5300": ["MX5300", "Velop AX5300"],
    "linksys_mx5500": ["MX5500", "Atlas Pro 6", "Velop AX5400"],
    "linksys_mx6200": ["MX6200", "Velop Pro 6E"],
    "linksys_mx8500": ["MX8500", "Atlas Max 6E"],
    "linksys_mr2000": ["MR2000", "Hydra 6"],
    "linksys_mr5500": ["MR5500", "Hydra Pro 6"],
    "linksys_mr6350": ["MR6350", "AC1300 Mesh"],
    "linksys_mr7350": ["MR7350", "MAX-STREAM AX1800"],
    "linksys_mr7500": ["MR7500", "Hydra Pro 6E"],
    "linksys_mr8300": ["MR8300", "MAX-STREAM AC2200"],
    "linksys_mr9000": ["MR9000", "MAX-STREAM AC3000"],
    "linksys_spnmx56": ["SPNMX56", "Velop AX5400 ISP"],
    "linksys_whw01": ["WHW01", "Velop AC1300"],
    "linksys_whw03": ["WHW03", "Velop AC2200 v1"],
    "linksys_whw03v2": ["WHW03 V2", "Velop AC2200 v2"],
    "link_nn6000-v1": ["LinkNN NN6000 v1", "NN6000 V1"],
    "link_nn6000-v2": ["LinkNN NN6000 v2", "NN6000 V2"],
    "8devices_kiwi-dvk": ["Kiwi", "Kiwi DVK", "IPQ9574"],
    "qihoo_360t7": ["360 T7", "360T7", "Qihoo T7"],
    "qihoo_360t7-ubi": ["360 T7 UBI", "360T7 UBI"],
    "sdmc_mt3053": ["Viettel NR3053 Stock", "NR3053 U-Boot gốc", "Home Wifi Viettel", "MT3053"],
    "viettel_nr3053": ["Viettel NR3053 U-BootMod", "SDMC MT3053", "Home Wifi Viettel"],
    "viettel_32x6": ["Viettel 32X6", "H32X6", "Home Wifi 32X6"],
    "viettel_vap-120wd": ["Viettel vAP-120WD", "vAP120WD", "MT7621 Viettel"],
    "glinet_gl-be6500": ["GL-BE6500", "GL.iNet BE6500", "WiFi 7 GL.iNet"],
    "glinet_gl-be9300": ["Flint 3", "GL.iNet Flint 3", "BE9300"],
    "glinet_gl-b3000": ["Marble", "GL.iNet Marble", "B3000"],
    "glinet_gl-x2000": ["Spitz Plus", "GL.iNet Spitz Plus", "X2000"],
    "glinet_gl-mt1300": ["Beryl", "GL.iNet Beryl", "MT1300"],
    "glinet_gl-a1300": ["Slate Plus", "GL.iNet Slate Plus", "A1300"],
    "glinet_gl-b1300": ["Convexa-B", "B1300"],
    "glinet_gl-s1300": ["Convexa-S", "S1300"],
    "glinet_gl-b2200": ["Velica", "B2200"],
    "glinet_gl-mt6000": ["Flint 2", "GL.iNet Flint 2", "MT6000"],
    "glinet_gl-mt3000": ["Beryl AX", "GL.iNet Beryl AX", "MT3000"],
    "glinet_gl-mt2500": ["Brume 2", "MT2500"],
    "glinet_gl-x3000": ["Spitz AX", "X3000"],
    "glinet_gl-xe3000": ["Puli AX", "XE3000"],
    "jdcloud_re-cs-02": ["JDCloud AX6600", "Athena", "JDC AX6600", "RE-CS-02"],
    "jdcloud_re-ss-01": ["JDCloud AX1800 Pro", "Arthur", "RE-SS-01"],
    "jdcloud_re-cs-07": ["JDCloud ER1", "RE-CS-07"],
    "jdcloud_re-cs-06": ["JDCloud BE6500", "RE-CS-06"],
    "jdcloud_re-cs-08": ["JDCloud ER2", "RE-CS-08"],
    "p2w_r619ac-128m": ["P&W R619AC 128M", "G-Dock", "GDock", "G-Dock 2.0", "R619AC 128MB", "IPQ4019"],
    "p2w_r619ac-64m": ["P&W R619AC 64M", "G-Dock", "GDock", "G-Dock 2.0", "R619AC 64MB", "IPQ4019"],
    "xiaomi_be6500": ["Xiaomi BE6500", "Mi BE6500", "IPQ5312"],
    "xiaomi_be7000": ["Xiaomi BE7000", "Mi BE7000", "IPQ9554"],
    "xiaomi_be7000-pro": ["Xiaomi BE7000 Pro", "Mi BE7000 Pro", "IPQ9574"],
    "xiaomi_be10000": ["Xiaomi BE10000", "Mi BE10000", "IPQ9574"],
    "xiaomi_be10000-pro": ["Xiaomi BE10000 Pro", "Mi BE10000 Pro", "IPQ9574"],
    "xiaomi_ax3600": ["Xiaomi AX3600", "Mi AIoT AX3600"],
    "xiaomi_ax6000": ["Xiaomi AX6000", "Mi AX6000", "IPQ5018"],
    "xiaomi_ax9000": ["Xiaomi AX9000", "Mi AX9000"],
    "xiaomi_redmi-ax5400": ["Redmi AX5400", "Xiaomi Redmi AX5400", "RA74"],
    "xiaomi_redmi-router-ax6s": ["Redmi AX6S", "Xiaomi AX3200", "RB01", "RB03"],
    "redmi_ax6": ["Redmi AX6", "Xiaomi AX6"],
    "netgear_rbr750": ["Orbi RBR750", "Orbi RBK750 Router", "Orbi AX4200"],
    "netgear_rbs750": ["Orbi RBS750", "Orbi RBK750 Satellite", "Orbi AX4200"],
    "netgear_rbr350": ["Orbi RBR350", "Orbi RBK350 Router", "Orbi AX1800"],
    "netgear_rbs350": ["Orbi RBS350", "Orbi RBK350 Satellite", "Orbi AX1800"],
    "zyxel_nr7101": ["Zyxel NR7101", "NR7101 5G Outdoor", "5G CPE NR7101"],
    "zbtlink_zbt-wg3526-16m": ["WG3526", "ZBT-WG3526", "ZBT WG3526", "WG3526 16M", "ZBT-WG3526 16M", "Router 4G/5G WG3526"],
    "zbtlink_zbt-wg3526-32m": ["WG3526", "ZBT-WG3526", "ZBT WG3526", "WG3526 32M", "ZBT-WG3526 32M", "AC1200Pro", "Router 4G/5G WG3526"],
    "huasifei_wh3000-emmc": ["Huasifei WH3000", "Fudy MT3000", "5G CPE WH3000"],
    "huasifei_wh3000-pro-emmc": ["Huasifei WH3000 Pro", "5G CPE WH3000 Pro"],
    "xiaomi_mi-router-ax3000t": ["Xiaomi AX3000T", "AX3000", "RD03", "RD23"],
    "xiaomi_mi-router-ax3000t-ubootmod": ["Xiaomi AX3000T U-BootMod", "AX3000", "RD03", "RD23"],
    "xiaomi_mi-router-ax3000t-mtkuboot": ["Xiaomi AX3000T MTK U-Boot", "AX3000", "RD03", "RD23"],
    "xiaomi_mi-router-ax3000t-an8855": ["Xiaomi AX3000T AN8855", "AX3000", "RD03 V2"],
    "xiaomi_mi-router-ax3000t-an8855-ubootmod": ["Xiaomi AX3000T AN8855 U-BootMod", "AX3000", "RD03 V2"],
    "xiaomi_redmi-router-ax6000-stock": ["Redmi AX6000 Stock", "AX6000", "RB06"],
    "xiaomi_redmi-router-ax6000-ubootmod": ["Redmi AX6000 U-BootMod", "AX6000", "RB06"],
    "xiaomi_mi-router-wr30u-stock": ["Xiaomi WR30U Stock", "WR30U"],
    "xiaomi_mi-router-wr30u-ubootmod": ["Xiaomi WR30U U-BootMod", "WR30U"],
    "xiaomi_mi-router-3g": ["Xiaomi Mi 3G", "Xiaomi 3G", "Mi Router 3G", "Mi3G", "R3G"],
    "xiaomi_mi-router-3-pro": ["Xiaomi Mi 3 Pro", "Xiaomi 3 Pro", "Xiaomi 3Pro", "3Pro", "Mi Router 3 Pro", "Mi3Pro", "R3P"],
    "asus_tuf-ax4200": ["ASUS TUF-AX4200", "TUF AX4200"],
    "asus_tuf-ax4200q": ["ASUS TUF-AX4200Q", "TUF AX4200Q"],
    "asus_tuf-ax6000": ["ASUS TUF-AX6000", "TUF AX6000"],
    "generic": ["x86-64", "x86_64", "PC", "Mini PC", "N100", "Proxmox", "ESXi", "VMware", "Soft-Router", "UEFI", "BIOS"],
}

MAX_RELEASE_BODY_CHARS = 115000
EDIT_BACKOFF_SECONDS = (15, 45, 90)
SHORT_DL_LABELS = {
    "sysupgrade": "Sysupgrade",
    "combined-efi": "UEFI",
    "combined": "BIOS",
    "factory": "Factory",
    "recovery": "Recovery",
    "initramfs": "Initramfs",
    "kernel": "Kernel",
    "fip": "FIP",
    "preloader": "Preloader",
    "uboot": "U-Boot",
    "rootfs": "RootFS",
    "other": "File",
}

FILE_TYPE_PRIORITY = {
    "sysupgrade": 0,
    "combined-efi": 1,
    "combined": 2,
    "factory": 3,
    "recovery": 4,
    "initramfs": 5,
    "kernel": 6,
    "uboot": 7,
    "fip": 8,
    "preloader": 9,
    "rootfs": 10,
    "other": 11,
}


def gh_json(args: list[str], timeout: int = 60):
    out = subprocess.check_output(["gh", *args], text=True, timeout=timeout)
    return json.loads(out) if out.strip() else []


def fetch_url_text(url: str, timeout: int = 25, retries: int = 2) -> str:
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "duydoan-firmware-portal/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"GET {url} failed: {last_exc}")


def release_rank(rel: dict) -> tuple[int, int, str, str]:
    tag = str(rel.get("tag_name") or "")
    m = TAG_RE.fullmatch(tag)
    if not m:
        return (0, 0, "", str(rel.get("published_at") or ""))
    return (
        int(m.group(3)) if m.group(3) else 0,
        int(m.group(4)) if m.group(4) else 0,
        m.group(2) or "",
        str(rel.get("published_at") or ""),
    )


def classify_file(name: str, img_type: str = "") -> str:
    low = name.lower()
    t = (img_type or "").lower()
    if t in ("sysupgrade", "factory", "combined-efi", "combined", "recovery", "initramfs", "kernel", "rootfs"):
        if "initramfs" in low and t == "kernel":
            return "initramfs"
        return t
    if "sysupgrade" in low:
        return "sysupgrade"
    if "combined-efi" in low:
        return "combined-efi"
    if "combined" in low:
        return "combined"
    if "factory" in low:
        return "factory"
    if "recovery" in low:
        return "recovery"
    if "initramfs" in low:
        return "initramfs"
    if "bl31-uboot" in low or low.endswith(".fip"):
        return "fip"
    if "preloader" in low:
        return "preloader"
    if "uboot" in low or "u-boot" in low:
        return "uboot"
    if "rootfs" in low or "rootfs0" in low:
        return "rootfs"
    if "kernel" in low or "kernel1" in low:
        return "kernel"
    return "other"


def format_title(entry: dict) -> str:
    if entry.get("title"):
        return str(entry["title"]).strip()
    parts = [
        str(entry.get("vendor") or "").strip(),
        str(entry.get("model") or "").strip(),
        str(entry.get("variant") or "").strip(),
    ]
    return " ".join(p for p in parts if p).strip()


VENDOR_CANONICAL: dict[str, str] = {
    "glinet": "GL.iNet",
    "gl.inet": "GL.iNet",
    "gl-inet": "GL.iNet",
    "jdcloud": "JDCloud",
    "xiaomi": "Xiaomi",
    "redmi": "Xiaomi",
    "xiaomi / redmi": "Xiaomi",
    "asus": "ASUS",
    "viettel": "Viettel",
    "sdmc": "Viettel",
    "viettel / sdmc": "Viettel",
    "friendlyarm": "FriendlyARM (NanoPi)",
    "friendlyelec": "FriendlyARM (NanoPi)",
    "xunlong": "Orange Pi",
    "orange pi": "Orange Pi",
    "orangepi": "Orange Pi",
    "radxa": "Radxa",
    "tplink": "TP-Link",
    "tp-link": "TP-Link",
    "dlink": "D-Link",
    "d-link": "D-Link",
    "p2w": "P&W",
    "p&w": "P&W",
    "linksys": "Linksys",
    "link": "LinkNN (领克)",
    "linknn": "LinkNN (领克)",
    "netgear": "Netgear",
    "zyxel": "Zyxel",
    "cudy": "Cudy",
    "mercusys": "Mercusys",
    "cmcc": "CMCC",
    "h3c": "H3C",
    "ruijie": "Ruijie / Reyee",
    "reyee": "Ruijie / Reyee",
    "qihoo": "Qihoo 360",
    "qihoo 360": "Qihoo 360",
    "nokia": "Nokia",
    "bananapi": "Banana Pi",
    "banana pi": "Banana Pi",
    "sinovoip": "Banana Pi",
    "hinlink": "HINLINK",
    "armsom": "ArmSoM",
    "huawei": "Huawei",
    "zte": "ZTE",
    "zbtlink": "Zbtlink (ZBT)",
    "zbt": "Zbtlink (ZBT)",
    "acer": "Acer",
    "asrock": "ASRock",
    "avm": "AVM (FRITZ!Box)",
    "asiarf": "AsiaRF",
    "belkin": "Belkin",
    "buffalo": "Buffalo",
    "elecom": "Elecom",
    "engenius": "EnGenius",
    "edgecore": "Edgecore",
    "huasifei": "Huasifei",
    "iodata": "I-O DATA",
    "i-o data": "I-O DATA",
    "keenetic": "Keenetic",
    "motorola": "Motorola",
    "nec": "NEC",
    "tcl": "TCL",
    "totolink": "TOTOLINK",
    "ubnt": "Ubiquiti",
    "ubiquiti": "Ubiquiti",
    "wavlink": "WAVLINK",
    "mediatek": "MediaTek",
    "qualcomm": "Qualcomm",
    "qualcomm technologies, inc.": "Qualcomm",
    "openwrt": "OpenWrt",
}

TITLE_BRAND_PREFIX_FIXES: tuple[tuple[re.Pattern, str], ...] = (
    (re.compile(r"^NETGEAR\b"), "Netgear"),
    (re.compile(r"^ZYXEL\b"), "Zyxel"),
    (re.compile(r"^MERCUSYS\b"), "Mercusys"),
    (re.compile(r"^ELECOM\b"), "Elecom"),
    (re.compile(r"^Bananapi\b", re.I), "Banana Pi"),
    (re.compile(r"^Link\s+NN6000\b", re.I), "LinkNN NN6000"),
    (re.compile(r"^reyee\b"), "Reyee"),
    (re.compile(r"^tplink\b", re.I), "TP-Link"),
    (re.compile(r"^Gl\.iNet\b"), "GL.iNet"),
)


def normalize_device_title(raw_title: str) -> str:
    t = " ".join(str(raw_title or "").strip().split())
    for pat, repl in TITLE_BRAND_PREFIX_FIXES:
        t = pat.sub(repl, t)
    return t


_NAT_SPLIT_RE = re.compile(r"(\d+)")


def natural_sort_key(text: str) -> list:
    parts = _NAT_SPLIT_RE.split(str(text or "").strip().lower())
    return [int(p) if p.isdigit() else p for p in parts]


def canonicalize_vendor(raw: str) -> str:
    clean = " ".join(str(raw or "").strip().split())
    if not clean:
        return ""
    low = clean.lower()
    if low in VENDOR_CANONICAL:
        return VENDOR_CANONICAL[low]
    compact = re.sub(r"[^a-z0-9]+", "", low)
    if compact in VENDOR_CANONICAL:
        return VENDOR_CANONICAL[compact]
    return clean


def infer_vendor(pid: str, titles: list[dict], group_key: str) -> str:
    if pid == "generic" and "x86-64" in group_key:
        return "x86-64 (PC / VM)"
    for t in titles:
        v = canonicalize_vendor(str(t.get("vendor") or ""))
        if v:
            return v
    head = pid.split("_", 1)[0].strip()
    mapped = canonicalize_vendor(head)
    if mapped != head:
        return mapped
    return head.upper() if len(head) <= 4 else head.capitalize()


def build_warnings(pid: str, families: set[str], dev_id: str = "") -> list[str]:
    w: list[str] = []
    if pid in ("sdmc_mt3053", "viettel_nr3053", "viettel_32x6"):
        w.append(
            "Viettel NR3053 (sdmc_mt3053 / viettel_nr3053) và Viettel 32X6 (viettel_32x6) KHÁC phần cứng & bảng phân vùng — TUYỆT ĐỐI KHÔNG flash chéo ảnh/FIP giữa 2 máy."
        )
    if pid in ("xiaomi_mi-router-3g", "xiaomi_mi-router-3g-v2"):
        w.append("Xiaomi Mi Router 3G v1 (NAND 128MB, có cổng USB 3.0) KHÁC hoàn toàn Mi Router 3G v2 (SPI NOR 16MB, không USB) — kiểm tra kỹ đáy máy trước khi nạp!")
    if pid in ("xiaomi_be7000", "xiaomi_be7000-pro"):
        w.append("Xiaomi BE7000 / BE7000 Pro chỉ có bản Thuần (No-PassWall) do giới hạn phân vùng SMEM 40 MiB.")
    if pid in ("linksys_e8450", "linksys_e8450-ubi"):
        w.append("Linksys E8450 / Belkin RT3200: bản UBI yêu cầu máy đã chạy UBI Installer >= v1.1.0; máy layout gốc dùng bản E8450 thường.")
    if pid == "p2w_r619ac-128m":
        w.append("Bản R619AC 128M yêu cầu máy đã mod bảng phân vùng MIBIB 128MiB.")
    if pid == "p2w_r619ac-64m":
        w.append("Bản R619AC 64M chỉ build bản Thuần (No-PassWall) để bảo toàn dung lượng overlay.")
    if pid == "viettel_vap-120wd":
        w.append("Viettel vAP-120WD (RAM 128MB) chỉ có bản Thuần (No-PassWall) để tránh tràn RAM/OOM.")
    if pid in ("zbtlink_zbt-wg3526-16m", "zbtlink_zbt-wg3526-32m"):
        w.append(
            "Zbtlink ZBT-WG3526 có 2 biến thể Flash SPI-NOR (16MB vs 32MB, khe Mini-PCIe USB + SIM 4G/5G cấp nguồn cứng 3.3V sẵn) — kiểm tra đúng dung lượng chip Flash 16M hay 32M trước khi nạp; chỉ build bản Thuần (No-PassWall) do giới hạn SPI-NOR 16MB/32MB."
        )
    if "filogic-wed" in families and "filogic-k618" in families:
        w.append("KHÔNG tích 'Keep settings' khi chuyển giữa bản 25.12 (mt_wifi + HNAT/WED, K6.12) và bản SNAPSHOT (mt76 + PPE, K6.18).")
    elif "qualcomm-nss" in families:
        w.append("KHÔNG tích 'Keep settings' khi chuyển từ bản thường (non-NSS) sang bản Full-NSS 12.5.")
    elif "wifi7" in families:
        w.append("KHÔNG tích 'Keep settings' khi chuyển từ firmware gốc sang bản QualcommBE Wi-Fi 7.")
    if "rockchip" in families:
        w.append("Rockchip: giải nén .img.gz ra .img để ghi thẻ TF/eMMC, hoặc nạp trực tiếp .img.gz trong LuCI khi nâng cấp.")
    pcie_families = {"wifi7", "filogic-wed", "qualcomm-nss", "qualcomm-k618", "filogic-k618", "rockchip"}
    if (families & pcie_families) or dev_id == "x86_64_generic":
        w.append(
            "Hỗ trợ Bus Modem: USB 4G/5G (QMI/MBIM/NCM/RNDIS/ECM, USB XMM L850/L860) + M.2 PCIe (Qualcomm MHI, MediaTek T7xx FM350 & Intel IOSM L860-GL)."
        )
    elif "legacy-x86" in families:
        w.append(
            "Hỗ trợ Bus Modem: USB 4G/5G + USB XMM L850/L860 (ramips/mt7621 & ipq40xx không tích hợp driver M.2 PCIe WWAN để bảo toàn Flash/RAM)."
        )
    return w


def canonical_group_spec(group_key: str) -> dict:
    if group_key in GROUP_SPECS:
        return GROUP_SPECS[group_key]
    low = group_key.lower()
    pw = "-passwall" in low
    return {
        "order": 99,
        "family": "other",
        "family_label": "Nhóm Khác",
        "short_label": group_key,
        "branch": "master-passwall" if pw else "master",
        "kernel": "6.12" if "6.12" in low else "6.18",
        "accel": "Hardware Offload",
        "passwall": pw,
        "title_base": group_key,
    }


def load_group_metadata(group_key: str, rel: dict, rollback_rel: dict | None) -> dict:
    assets_by_name = {a["name"]: a for a in (rel.get("assets") or [])}
    profiles_asset = assets_by_name.get("profiles.json")
    sha_asset = assets_by_name.get("sha256sums")
    modem_asset = assets_by_name.get("modem-source.json")

    profiles_data: dict = {}
    if profiles_asset and profiles_asset.get("browser_download_url"):
        profiles_data = json.loads(fetch_url_text(profiles_asset["browser_download_url"]))

    sha_map: dict[str, str] = {}
    if sha_asset and sha_asset.get("browser_download_url"):
        for ln in fetch_url_text(sha_asset["browser_download_url"]).splitlines():
            m = CHECKSUM_RE.match(ln.strip())
            if m:
                sha_map[m.group(2).strip()] = m.group(1).lower()

    modem_ver = ""
    if modem_asset and modem_asset.get("browser_download_url"):
        try:
            mdata = json.loads(fetch_url_text(modem_asset["browser_download_url"]))
            modem_ver = str(mdata.get("modem_version") or "").strip()
        except Exception:
            modem_ver = ""

    return {
        "group_key": group_key,
        "rel": rel,
        "rollback_rel": rollback_rel,
        "assets_by_name": assets_by_name,
        "profiles_data": profiles_data,
        "sha_map": sha_map,
        "modem_ver": modem_ver,
    }


def parse_releases_by_group(releases: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for rel in releases:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        tag = str(rel.get("tag_name") or "")
        if tag in ("ota-manifest", "app-manifest"):
            continue
        m = TAG_RE.fullmatch(tag)
        if not m:
            continue
        gkey = m.group(1)
        grouped.setdefault(gkey, []).append(rel)
    for gkey in grouped:
        grouped[gkey].sort(key=release_rank, reverse=True)
    return grouped


def build_portal_dataset(repo: str, grouped: dict[str, list[dict]]) -> tuple[dict, dict[str, dict]]:
    ordered_keys = sorted(grouped.keys(), key=lambda k: (canonical_group_spec(k)["order"], k))
    fetched: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {
            pool.submit(
                load_group_metadata,
                gkey,
                grouped[gkey][0],
                grouped[gkey][1] if len(grouped[gkey]) > 1 else None,
            ): gkey
            for gkey in ordered_keys
        }
        for fut in as_completed(futs):
            gkey = futs[fut]
            fetched[gkey] = fut.result()

    groups_out: list[dict] = []
    devices_map: dict[str, dict] = {}
    total_files = 0

    for g_idx, gkey in enumerate(ordered_keys):
        info = fetched[gkey]
        rel = info["rel"]
        rb = info["rollback_rel"]
        spec = canonical_group_spec(gkey)
        tag = str(rel.get("tag_name") or "")
        tm = TAG_RE.fullmatch(tag)
        build_date = tm.group(2) if tm else ""
        assets_by_name = info["assets_by_name"]
        sha_map = info["sha_map"]
        pdata = info["profiles_data"]
        profiles = pdata.get("profiles") or {}

        group_fw_files: set[str] = set()
        groups_out.append({
            "key": gkey,
            "order": spec["order"],
            "family": spec["family"],
            "family_label": spec["family_label"],
            "short_label": spec["short_label"],
            "branch": spec["branch"],
            "kernel": spec["kernel"],
            "accel": spec["accel"],
            "passwall": bool(spec["passwall"]),
            "tag": tag,
            "title": f"{spec['title_base']} ({build_date})" if build_date else spec["title_base"],
            "build_date": build_date,
            "published_at": str(rel.get("published_at") or ""),
            "modem_version": info["modem_ver"],
            "device_count": len(profiles),
            "asset_count": len(assets_by_name),
            "firmware_count": 0,
            "release_url": f"https://github.com/{repo}/releases/tag/{tag}",
            "dl_base": f"https://github.com/{repo}/releases/download/{tag}/",
            "sha256_url": (
                f"https://github.com/{repo}/releases/download/{tag}/sha256sums"
                if "sha256sums" in assets_by_name
                else ""
            ),
            "rollback_tag": str(rb.get("tag_name") or "") if rb else "",
            "rollback_url": f"https://github.com/{repo}/releases/tag/{rb['tag_name']}" if rb else "",
            "rollback_date": (TAG_RE.fullmatch(str(rb.get("tag_name") or "")).group(2) if (rb and TAG_RE.fullmatch(str(rb.get("tag_name") or ""))) else ""),
        })

        all_prefixes = {
            str(p.get("image_prefix") or "").strip()
            for p in profiles.values()
            if isinstance(p, dict) and str(p.get("image_prefix") or "").strip()
        }

        for pid, pinfo in sorted(profiles.items()):
            if not isinstance(pinfo, dict):
                continue
            # Distinguish x86-64 generic profile from any other generic
            dev_key = f"x86_64_generic" if (pid == "generic" and "x86-64" in gkey) else pid
            titles_raw = pinfo.get("titles") or []
            title_strs = [normalize_device_title(t) for t in (format_title(x) for x in titles_raw) if t]
            if not title_strs:
                title_strs = ["x86/64 Generic (PC / Mini PC / VM)" if dev_key == "x86_64_generic" else pid.replace("_", " ")]
            vendor = infer_vendor(pid, titles_raw, gkey)
            supported = [str(s) for s in (pinfo.get("supported_devices") or [pid.replace("_", ",")]) if s]

            # Gather all files listed in profiles.json + any extra matching assets (preloader/fip)
            files_list: list[list] = []
            seen_names: set[str] = set()
            for im in (pinfo.get("images") or []):
                if not isinstance(im, dict):
                    continue
                fname = str(im.get("name") or "").strip()
                if (
                    not fname
                    or fname.lower().endswith((".manifest", ".buildinfo", ".json"))
                    or fname not in assets_by_name
                    or fname in seen_names
                ):
                    continue
                seen_names.add(fname)
                ftype = classify_file(fname, str(im.get("type") or ""))
                fsize = int(assets_by_name[fname].get("size") or 0)
                fsha = sha_map.get(fname) or str(im.get("sha256") or "").lower()
                files_list.append([fname, ftype, fsize, fsha])

            img_prefix = str(pinfo.get("image_prefix") or "").strip()
            if img_prefix:
                match_prefix = img_prefix + "-"
                for aname, aobj in sorted(assets_by_name.items()):
                    if (
                        aname in seen_names
                        or aname.lower().endswith((".manifest", ".buildinfo", ".json"))
                        or not aname.startswith(match_prefix)
                        or any(
                            len(op) > len(img_prefix) and (aname.startswith(op + "-") or aname.startswith(op + "."))
                            for op in all_prefixes
                        )
                    ):
                        continue
                    seen_names.add(aname)
                    ftype = classify_file(aname)
                    fsize = int(aobj.get("size") or 0)
                    fsha = sha_map.get(aname, "")
                    files_list.append([aname, ftype, fsize, fsha])

            if not files_list:
                continue

            files_list.sort(key=lambda f: (FILE_TYPE_PRIORITY.get(f[1], 99), f[0]))
            total_files += len(files_list)
            for f_item in files_list:
                group_fw_files.add(f_item[0])

            if dev_key not in devices_map:
                devices_map[dev_key] = {
                    "id": dev_key,
                    "pid": pid,
                    "name": title_strs[0],
                    "titles": list(dict.fromkeys(title_strs)),
                    "vendor": vendor,
                    "supported": list(dict.fromkeys(supported)),
                    "aliases": _extra_aliases_for_pid(pid, " / ".join(title_strs)),
                    "families": set(),
                    "builds": [],
                }
            else:
                d_entry = devices_map[dev_key]
                for ts in title_strs:
                    if ts not in d_entry["titles"]:
                        d_entry["titles"].append(ts)
                for sp in supported:
                    if sp not in d_entry["supported"]:
                        d_entry["supported"].append(sp)

            devices_map[dev_key]["families"].add(spec["family"])
            devices_map[dev_key]["builds"].append({
                "g": g_idx,
                "f": files_list,
            })

        groups_out[-1]["firmware_count"] = len(group_fw_files)

    # Final case-insensitive vendor label consolidation so no duplicate brand casing ever leaks into dropdown
    vendor_canonical_seen: dict[str, str] = {}
    for d in devices_map.values():
        v = str(d.get("vendor") or "").strip()
        kl = v.lower()
        if kl not in vendor_canonical_seen:
            vendor_canonical_seen[kl] = v
        else:
            prev = vendor_canonical_seen[kl]
            # Prefer uppercase acronym or Title Case over all-lowercase
            if prev.islower() and not v.islower():
                vendor_canonical_seen[kl] = v
    for d in devices_map.values():
        kl = str(d.get("vendor") or "").strip().lower()
        if kl in vendor_canonical_seen:
            d["vendor"] = vendor_canonical_seen[kl]

    devices_out: list[dict] = []
    for dev_key in sorted(
        devices_map.keys(),
        key=lambda k: (natural_sort_key(devices_map[k]["name"]), natural_sort_key(devices_map[k]["id"])),
    ):
        d = devices_map[dev_key]
        fams = sorted(d["families"])
        d["builds"].sort(key=lambda b: b["g"])
        devices_out.append({
            "id": d["id"],
            "pid": d["pid"],
            "name": d["name"],
            "titles": d["titles"],
            "vendor": d["vendor"],
            "supported": d["supported"],
            "aliases": d["aliases"],
            "families": fams,
            "warnings": build_warnings(d["pid"], d["families"], d["id"]),
            "builds": d["builds"],
        })

    return {
        "v": 2,
        "repo": repo,
        "portal_url": PORTAL_URL,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "expected_groups": len(GROUP_SPECS),
        "rebuilding": len(groups_out) < len(GROUP_SPECS),
        "stats": {
            "devices": len(devices_out),
            "groups": len(groups_out),
            "variants": sum(len(d["builds"]) for d in devices_out),
            "files": total_files,
        },
        "groups": groups_out,
        "devices": devices_out,
    }, fetched


def render_ota_directory_markdown(repo: str, dataset: dict) -> str:
    groups = dataset["groups"]
    stats = dataset["stats"]
    gen = dataset["generated_at"]

    lines = [
        f"## 🔎 Mục Lục Tổng Hợp ({stats['devices']} Thiết Bị · {stats['groups']} Nhóm Firmware · {stats['files']} Tệp)",
        "",
        f"> 👉 **[MỞ CÔNG CỤ TÌM KIẾM THIẾT BỊ TRỰC TUYẾN (TẤT CẢ PHIÊN BẢN & MÃ SHA-256)]({PORTAL_URL})**",
        ">",
        "> Hoặc gõ trực tiếp tên router vào ô **`Find a release`** ở góc trên trang Releases để lọc đúng bản phát hành chứa máy đó kèm link tải trực tiếp 1-click.",
        "",
        f"### 📦 Bảng {len(groups)} Nhóm Mới Nhất (Cập nhật `{gen}`)",
        "",
    ]

    by_family: dict[str, list[dict]] = {}
    family_order: list[str] = []
    for g in groups:
        fl = g["family_label"]
        if fl not in by_family:
            by_family[fl] = []
            family_order.append(fl)
        by_family[fl].append(g)

    for fl in family_order:
        lines.append(f"#### {fl}")
        lines.append("| Nhóm Firmware | Biến Thể | Số Máy | Bản Mới Nhất | Bản Dự Phòng (Rollback) |")
        lines.append("| :--- | :-: | :-: | :--- | :--- |")
        for g in by_family[fl]:
            pw_lbl = "🛡️ PassWall 2" if g["passwall"] else "⚡ Thuần"
            latest_link = f"[`{g['build_date']}`]({g['release_url']})"
            rb_link = f"[⏪ `{g['rollback_date']}`]({g['rollback_url']})" if g["rollback_url"] else "—"
            lines.append(f"| **{g['short_label']}** (`{g['branch']}`) | {pw_lbl} | {g['device_count']} | {latest_link} | {rb_link} |")
        lines.append("")

    lines.extend([
        "---",
        "### 📡 Dữ Liệu OTA Tự Động (`ota-manifest` Assets)",
        "- Các tệp `Duydoan-*.json`, `catalog.json` và chữ ký Ed25519 `.sig` đính kèm bên dưới phục vụ cập nhật OTA trực tiếp trên router `luci-app-doanduy-modem`.",
        f"- Kho mã nguồn & lịch sử Actions: [GitHub Actions](https://github.com/{repo}/actions) · [Tất cả Releases](https://github.com/{repo}/releases)",
    ])
    return "\n".join(lines) + "\n"


def _extra_aliases_for_pid(pid: str, title_text: str) -> list[str]:
    out = list(DEVICE_ALIASES.get(pid, []))
    low_pid = pid.lower()
    low_t = title_text.lower()
    if "orangepi" in low_pid and "orange pi" not in low_t:
        out.append("Orange Pi")
    if "nanopi" in low_pid and "nanopi" not in low_t:
        out.append("NanoPi")
    if "bananapi" in low_pid and "banana pi" not in low_t:
        out.append("Banana Pi")
    if low_pid.startswith("radxa_") and "radxa" not in low_t:
        out.append("Radxa")
    # Remove aliases already completely contained in title_text (case-insensitive)
    seen = set()
    uniq = []
    for a in out:
        al = a.lower().strip()
        if not al or al in seen or al in low_t:
            continue
        seen.add(al)
        uniq.append(a.strip())
    return uniq


def _md_escape_cell(text: str) -> str:
    return str(text or "").replace("|", "/").replace("\r", " ").replace("\n", " ").strip()


def render_release_body_for_search(
    repo: str,
    gkey: str,
    rel: dict,
    profiles_data: dict,
    modem_ver: str,
    is_rollback: bool,
) -> str:
    """Build a search-optimized GitHub Release body for native 'Find a release' (?q=...).
    - Contains ONLY devices physically present in this release's assets (zero cross-group false hits).
    - Never mentions 'PassWall' on clean (Thuần) builds so searching '<device> PassWall' stays exact.
    - Embeds 1-click direct download links verified against actual release assets (zero 404).
    """
    spec = canonical_group_spec(gkey)
    tag = str(rel.get("tag_name") or "")
    tm = TAG_RE.fullmatch(tag)
    bdate = tm.group(2) if tm else ""
    assets_by_name = {a["name"]: a for a in (rel.get("assets") or [])}
    profiles = profiles_data.get("profiles") or {}

    status_banner = (
        f"> ⏪ **BẢN DỰ PHÒNG (ROLLBACK)** · 🔎 **[Mở Công Cụ Tìm Kiếm Tổng Hợp (Web)]({PORTAL_URL})**"
        if is_rollback
        else f"> ✅ **BẢN MỚI NHẤT** · 🔎 **[Mở Công Cụ Tìm Kiếm Tổng Hợp (Web)]({PORTAL_URL})**"
    )
    variant_text = (
        "🛡️ **Có PassWall 2** (`sing-box`, `nftables`, `chinadns-ng`, `geoview`, Tiếng Việt)"
        if spec["passwall"]
        else "⚡ **Bản Thuần (Tối Giản)**"
    )

    sha_asset = assets_by_name.get("sha256sums")
    sha_part = f" · **[sha256sums]({sha_asset['browser_download_url']})**" if sha_asset else ""
    modem_part = f" (`v{modem_ver}`)" if modem_ver else ""

    all_prefixes = {
        str(p.get("image_prefix") or "").strip()
        for p in profiles.values()
        if isinstance(p, dict) and str(p.get("image_prefix") or "").strip()
    }
    rows: list[tuple[str, str, list[tuple[str, str, str]]]] = []
    present_pids: set[str] = set()
    for pid, pinfo in sorted(profiles.items()):
        if not isinstance(pinfo, dict):
            continue
        titles_raw = pinfo.get("titles") or []
        title_strs = [t for t in (format_title(x) for x in titles_raw) if t]
        if not title_strs:
            title_strs = ["Generic x86/64 (PC / Mini PC / VM)" if (pid == "generic" and "x86-64" in gkey) else pid.replace("_", " ")]
        primary_title = " / ".join(dict.fromkeys(title_strs))
        aliases = _extra_aliases_for_pid(pid, primary_title)
        display_col = f"**{_md_escape_cell(primary_title)}**"
        if aliases:
            display_col += f" ({_md_escape_cell(', '.join(aliases))})"

        seen_f: set[str] = set()
        dl_items: list[tuple[str, str, str]] = []
        for im in (pinfo.get("images") or []):
            if not isinstance(im, dict):
                continue
            fname = str(im.get("name") or "").strip()
            if (
                not fname
                or fname.lower().endswith((".manifest", ".buildinfo", ".json"))
                or fname not in assets_by_name
                or fname in seen_f
            ):
                continue
            seen_f.add(fname)
            ftype = classify_file(fname, str(im.get("type") or ""))
            url = str(assets_by_name[fname].get("browser_download_url") or "")
            if url:
                dl_items.append((ftype, fname, url))

        img_prefix = str(pinfo.get("image_prefix") or "").strip()
        if img_prefix:
            mp = img_prefix + "-"
            for aname, aobj in sorted(assets_by_name.items()):
                if (
                    aname in seen_f
                    or aname.lower().endswith((".manifest", ".buildinfo", ".json"))
                    or not aname.startswith(mp)
                    or any(
                        len(op) > len(img_prefix) and (aname.startswith(op + "-") or aname.startswith(op + "."))
                        for op in all_prefixes
                    )
                ):
                    continue
                seen_f.add(aname)
                ftype = classify_file(aname)
                url = str(aobj.get("browser_download_url") or "")
                if url:
                    dl_items.append((ftype, aname, url))

        if not dl_items:
            continue
        present_pids.add(pid)
        dl_items.sort(key=lambda x: (FILE_TYPE_PRIORITY.get(x[0], 99), x[1]))
        rows.append((display_col, pid, dl_items))

    # Build device-specific safety notes ONLY for devices actually inside this release
    notes: list[str] = []
    if {"sdmc_mt3053", "viettel_nr3053", "viettel_32x6"} & present_pids:
        notes.append("U-Boot gốc NR3053 dùng `sdmc_mt3053`, U-BootMod NR3053 dùng `viettel_nr3053`, Viettel 32X6 dùng `viettel_32x6` — **KHÔNG flash chéo ảnh/FIP giữa NR3053 và 32X6**.")
    if "p2w_r619ac-128m" in present_pids:
        notes.append("`p2w_r619ac-128m` yêu cầu máy đã mod phân vùng MIBIB 128MiB.")
    if spec["family"] in ("filogic-wed", "filogic-k618"):
        notes.append("**Không tích `Keep settings`** khi chuyển giữa `mt_wifi` (25.12 K6.12) và `mt76` (SNAPSHOT K6.18).")
    elif spec["family"] == "qualcomm-nss":
        notes.append("**Không tích `Keep settings`** khi chuyển từ bản thường sang **Full-NSS 12.5**.")
    elif spec["family"] == "wifi7":
        notes.append("**Không tích `Keep settings`** khi chuyển từ firmware gốc sang bản Wi-Fi 7.")
    elif spec["family"] == "rockchip":
        notes.append("Giải nén `.img.gz` ra `.img` để ghi thẻ TF/eMMC hoặc nạp trực tiếp `.img.gz` trong LuCI khi nâng cấp.")
    notes.append("Đối chiếu mã kiểm tra trong tệp `sha256sums` trước khi nạp firmware.")

    def _assemble(include_secondary_links: bool) -> str:
        header = [
            status_banner,
            "",
            f"### {spec['title_base']} ({bdate})" if bdate else f"### {spec['title_base']}",
            "",
            f"- **Nhánh:** `{spec['branch']}` · **Kernel:** `{spec['kernel']}` · **Tăng tốc:** {spec['accel']}",
            f"- **Biến thể:** {variant_text}",
            f"- **Modem 5G & SmartHome:** `luci-app-doanduy-modem`{modem_part} + `uqmi` + `umbim` + `atinout`{sha_part}",
            f"- **Thiết bị có sẵn ({len(rows)} máy):** Tìm trực tiếp bằng ô `Find a release` hoặc `Ctrl+F` bên dưới.",
            "",
            "| Thiết Bị (Model & Từ Khóa) | Profile ID | Tải Trực Tiếp (1-Click) |",
            "| :--- | :--- | :--- |",
        ]
        body_rows: list[str] = []
        primary_types = {"sysupgrade", "factory", "combined-efi", "combined"}
        for disp, pid, dl_items in rows:
            picked = dl_items if include_secondary_links else [x for x in dl_items if x[0] in primary_types] or dl_items[:2]
            # Label duplicates cleanly (e.g. .bin vs .itb / ext4 vs squashfs)
            type_counts: dict[str, int] = {}
            for ft, _, _ in picked:
                type_counts[ft] = type_counts.get(ft, 0) + 1
            links: list[str] = []
            for ft, fn, url in picked:
                lbl = SHORT_DL_LABELS.get(ft, ft)
                if type_counts.get(ft, 0) > 1:
                    ext = ".img.gz" if fn.endswith(".img.gz") else Path(fn).suffix
                    fs_tag = "ext4" if "ext4" in fn.lower() else ("squashfs" if "squashfs" in fn.lower() else "")
                    suffix = " ".join(p for p in (fs_tag, ext.lstrip(".")) if p)
                    if suffix:
                        lbl = f"{lbl} ({suffix})"
                links.append(f"[{lbl}]({url})")
            body_rows.append(f"| {disp} | `{pid}` | {' · '.join(links)} |")

        footer = ["", "#### ⚠️ Lưu Ý Nạp An Toàn", *(f"- {n}" for n in notes), ""]
        return "\n".join(header + body_rows + footer)

    text = _assemble(include_secondary_links=True)
    if len(text) > MAX_RELEASE_BODY_CHARS:
        text = _assemble(include_secondary_links=False)
    if len(text) > MAX_RELEASE_BODY_CHARS:
        text = text[: MAX_RELEASE_BODY_CHARS - 80] + "\n\n*(Danh sách rút gọn — xem đầy đủ trên Web Finder)*\n"
    return text


def _gh_edit_release_paced(repo: str, tag: str, title: str, body: str | None = None) -> bool:
    cmd = ["gh", "release", "edit", tag, "--repo", repo, "--title", title]
    if body is not None:
        cmd.extend(["--notes-file", "-"])
    for attempt in range(len(EDIT_BACKOFF_SECONDS) + 1):
        res = subprocess.run(cmd, input=body, capture_output=True, text=True, timeout=60)
        if res.returncode == 0:
            time.sleep(1.2)
            return True
        err = (res.stderr or "").strip()
        retryable = any(k in err.lower() for k in ("403", "429", "500", "502", "503", "rate limit", "timeout"))
        if retryable and attempt < len(EDIT_BACKOFF_SECONDS):
            wait_s = EDIT_BACKOFF_SECONDS[attempt]
            print(f"  [RETRY] gh release edit {tag} hit transient error ({err[:120]}); sleeping {wait_s}s...", flush=True)
            time.sleep(wait_s)
            continue
        print(f"  [WARN] Could not edit release {tag}: {err}", flush=True)
        return False
    return False


def _load_single_release_profiles(rel: dict) -> tuple[dict, str]:
    assets_by_name = {a["name"]: a for a in (rel.get("assets") or [])}
    pdata: dict = {}
    pa = assets_by_name.get("profiles.json")
    if pa and pa.get("browser_download_url"):
        pdata = json.loads(fetch_url_text(pa["browser_download_url"]))
    mver = ""
    ma = assets_by_name.get("modem-source.json")
    if ma and ma.get("browser_download_url"):
        try:
            mver = str(json.loads(fetch_url_text(ma["browser_download_url"])).get("modem_version") or "").strip()
        except Exception:
            mver = ""
    return pdata, mver


def sync_releases_clean(
    repo: str,
    grouped: dict[str, list[dict]],
    dataset: dict,
    latest_meta: dict[str, dict] | None = None,
) -> None:
    # Pre-fetch rollback profiles.json in parallel (0 REST API quota)
    rb_tasks: dict[str, dict] = {}
    for gkey, rels in grouped.items():
        if len(rels) > 1:
            rb_tasks[str(rels[1].get("tag_name") or "")] = rels[1]
    rb_loaded: dict[str, tuple[dict, str]] = {}
    if rb_tasks:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = {pool.submit(_load_single_release_profiles, r): tag for tag, r in rb_tasks.items()}
            for fut in as_completed(futs):
                tag = futs[fut]
                try:
                    rb_loaded[tag] = fut.result()
                except Exception as exc:
                    print(f"  [WARN] Could not fetch rollback metadata for {tag}: {exc}", flush=True)

    updated = 0
    for gkey, rels in sorted(grouped.items()):
        spec = canonical_group_spec(gkey)
        for idx, rel in enumerate(rels[:2]):
            tag = str(rel.get("tag_name") or "")
            cur_title = str(rel.get("name") or "")
            cur_body = str(rel.get("body") or "")
            tm = TAG_RE.fullmatch(tag)
            bdate = tm.group(2) if tm else ""
            base_title = f"{spec['title_base']} ({bdate})" if bdate else spec["title_base"]
            target_title = f"{ROLLBACK_PREFIX}{base_title}" if idx == 1 else base_title

            target_body: str | None = None
            if idx == 0 and latest_meta and gkey in latest_meta:
                lm = latest_meta[gkey]
                if lm.get("profiles_data"):
                    target_body = render_release_body_for_search(
                        repo, gkey, rel, lm["profiles_data"], lm.get("modem_ver", ""), is_rollback=False
                    )
            elif idx == 1 and tag in rb_loaded:
                rb_pdata, rb_mver = rb_loaded[tag]
                if rb_pdata:
                    target_body = render_release_body_for_search(
                        repo, gkey, rel, rb_pdata, rb_mver, is_rollback=True
                    )

            title_same = (cur_title == target_title)
            body_same = (target_body is None) or (cur_body.strip() == target_body.strip())
            if title_same and body_same:
                continue

            if _gh_edit_release_paced(repo, tag, target_title, target_body):
                updated += 1
                kind = "title+body" if (not title_same and not body_same) else ("body" if not body_same else "title")
                print(f"  [SYNC {kind}] {tag} -> {target_title}", flush=True)

    # Update ota-manifest release title + clean directory body (NEVER touches its 54 JSON/sig assets)
    chk_ota = subprocess.run(
        ["gh", "release", "view", "ota-manifest", "--repo", repo],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=30,
    )
    if chk_ota.returncode != 0:
        print(f">> Synced {updated} release(s); ota-manifest does not exist yet (skipped directory update).", flush=True)
        return
    ota_title = "📌 [Mục Lục 26 Nhóm ROM & OTA] Tìm Kiếm Thiết Bị + Bảng Tải Nhanh"
    ota_body = render_ota_directory_markdown(repo, dataset)
    if _gh_edit_release_paced(repo, "ota-manifest", ota_title, ota_body):
        print(f">> Synced {updated} release(s) and updated ota-manifest directory.", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Duydoan Firmware Finder Portal & sync release catalog")
    parser.add_argument("--repo", default=os.environ.get("GH_REPO") or os.environ.get("GITHUB_REPOSITORY") or DEFAULT_REPO)
    parser.add_argument("--portal-src", default=".github/assets/portal")
    parser.add_argument("--out-dir", default="portal-dist")
    parser.add_argument("--sync-releases", action="store_true", help="Idempotently clean release titles, tag rollbacks, and update ota-manifest directory")
    args = parser.parse_args()

    print(f">> Fetching published releases from {args.repo}...", flush=True)
    raw_out = subprocess.check_output(
        ["gh", "api", "--paginate", f"repos/{args.repo}/releases?per_page=100"],
        text=True,
        timeout=90,
    )
    decoder = json.JSONDecoder()
    idx = 0
    releases: list[dict] = []
    s = raw_out.strip()
    while idx < len(s):
        obj, idx = decoder.raw_decode(s, idx)
        if isinstance(obj, list):
            releases.extend(obj)
        while idx < len(s) and s[idx].isspace():
            idx += 1

    grouped = parse_releases_by_group(releases)
    if not grouped:
        print(">> [REBUILDING] 0 published firmware release groups found; generating graceful rebuild portal state.", flush=True)
        dataset, fetched_meta = build_portal_dataset(args.repo, {})
    else:
        print(f">> Found {len(grouped)} release group(s); downloading profiles.json & sha256sums...", flush=True)
        dataset, fetched_meta = build_portal_dataset(args.repo, grouped)

    out_dir = Path(args.out_dir)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    portal_src = Path(args.portal_src)
    if portal_src.is_dir():
        for item in portal_src.iterdir():
            dst = out_dir / item.name
            if item.is_dir():
                shutil.copytree(item, dst)
            else:
                shutil.copy2(item, dst)

    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    # Stamp content-hash cache-busters (?v=<sha10>) onto styles.css & app.js so returning visitors never hit 10m CDN cache skew
    idx_html = out_dir / "index.html"
    if idx_html.is_file():
        html_txt = idx_html.read_text(encoding="utf-8")
        css_f = out_dir / "styles.css"
        js_f = out_dir / "app.js"
        if css_f.is_file():
            ch = hashlib.sha256(css_f.read_bytes()).hexdigest()[:10]
            html_txt = html_txt.replace('href="styles.css"', f'href="styles.css?v={ch}"')
        if js_f.is_file():
            jh = hashlib.sha256(js_f.read_bytes()).hexdigest()[:10]
            html_txt = html_txt.replace('src="app.js"', f'src="app.js?v={jh}"')
        idx_html.write_text(html_txt, encoding="utf-8")
    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    data_path = data_dir / "devices.json"
    data_text = json.dumps(dataset, separators=(",", ":"), ensure_ascii=False)
    data_path.write_text(data_text + "\n", encoding="utf-8")

    st = dataset["stats"]
    print(
        f">> Built {data_path} ({len(data_text) // 1024} KB): "
        f"{st['devices']} devices, {st['groups']} groups, {st['variants']} variants, {st['files']} files.",
        flush=True,
    )

    if args.sync_releases and grouped:
        sync_releases_clean(args.repo, grouped, dataset, latest_meta=fetched_meta)
    elif args.sync_releases:
        print(">> Skipped --sync-releases because 0 firmware release groups are published yet (ota-manifest preserved).", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
# [/VERIFIED-GOLDEN]