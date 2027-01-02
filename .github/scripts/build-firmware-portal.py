#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# [VERIFIED-GOLDEN: firmware-finder-portal-builder-v3-26groups | 2026-12-31 | DO NOT MODIFY UNLESS TARGETED]
"""
Build the Duydoan Firmware Finder static portal dataset (devices.json) from live
GitHub Releases across all 26 firmware groups, and optionally synchronize clean
Release titles, idempotent Rollback prefixes, and the ota-manifest 26-group directory.
"""
from __future__ import annotations

import argparse
from collections import Counter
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
import tempfile
import time
import urllib.error
import urllib.request

DEFAULT_REPO = "Doanduy09/Duydoan-IPQ-MDT"
CUSTOM_ROMS_REPO = "Doanduy09/Duydoan-LuCI-Catalog"
RELAY_STATS_URL = "https://debian.tail4005ab.ts.net:10000/stats"
REAL_DL_LEDGER_NAME = "portal-dl-ledger.json"
PORTAL_URL = "https://doanduy09.github.io/Duydoan-IPQ-MDT/"
ROLLBACK_PREFIX = "⏪ [Rollback] "
TAG_RE = re.compile(r"^(.+?)-(\d{4}\.\d{2}\.\d{2}-\d{4})(?:-r(\d+)(?:-a(\d+))?)?$")
CHECKSUM_RE = re.compile(r"^([0-9a-fA-F]{64})\s+\*?(.+)$")
ORPHAN_RAM_BL2_RE = re.compile(r"(?:^|[-_])ram-[a-z0-9_-]*-bl2\.bin$", re.I)
CI_PRIMARY_IMAGE_TYPES = frozenset({"sysupgrade", "combined-efi", "combined"})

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
    "Duydoan-6.12-Filogic-MT7987-HNAT": {
        "order": 8.2,
        "family": "filogic-wed",
        "family_label": "MediaTek Filogic 25.12 (K6.12 HNAT v5 / WED)",
        "short_label": "25.12 · MT7987/7988 HNAT v5",
        "branch": "filogic-wed-25.12",
        "kernel": "6.12",
        "accel": "MediaTek HNAT v5 (NETSYS V3)",
        "passwall": False,
        "title_base": "[25.12 · MT7987/7988] Filogic Wi-Fi 7 · K6.12 MediaTek HNAT v5 · Thuần",
    },
    "Duydoan-6.12-Filogic-MT7987-HNAT-Passwall": {
        "order": 8.4,
        "family": "filogic-wed",
        "family_label": "MediaTek Filogic 25.12 (K6.12 HNAT v5 / WED)",
        "short_label": "25.12 · MT7987/7988 HNAT v5",
        "branch": "filogic-wed-25.12",
        "kernel": "6.12",
        "accel": "MediaTek HNAT v5 (NETSYS V3)",
        "passwall": True,
        "title_base": "[25.12 · MT7987/7988] Filogic Wi-Fi 7 · K6.12 MediaTek HNAT v5 · PassWall2",
    },
    "Duydoan-6.12-FullNSS-IPQ50xx": {
        "order": 8.6,
        "family": "qualcomm-nss",
        "family_label": "Qualcomm IPQ Full-NSS 25.12 (K6.12)",
        "short_label": "25.12 · IPQ50xx Full-NSS",
        "branch": "qualcomm-nss-25.12",
        "kernel": "6.12",
        "accel": "Full-NSS 12.5",
        "passwall": False,
        "title_base": "[25.12 · IPQ50xx] Qualcomm Full-NSS 12.5 · K6.12 · Thuần",
    },
    "Duydoan-6.12-FullNSS-IPQ50xx-Passwall": {
        "order": 8.8,
        "family": "qualcomm-nss",
        "family_label": "Qualcomm IPQ Full-NSS 25.12 (K6.12)",
        "short_label": "25.12 · IPQ50xx Full-NSS",
        "branch": "qualcomm-nss-25.12",
        "kernel": "6.12",
        "accel": "Full-NSS 12.5",
        "passwall": True,
        "title_base": "[25.12 · IPQ50xx] Qualcomm Full-NSS 12.5 · K6.12 · PassWall2",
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
        "accel": "NFTables Flow Offload + Bridger + BBR (Legacy)",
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
        "accel": "NFTables Flow Offload + Bridger + BBR (Legacy)",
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
        "accel": "MediaTek Frame-Engine PPE + Bridger + BBR",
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
        "accel": "MediaTek Frame-Engine PPE + Bridger + BBR",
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
        "accel": "NFTables Flow Offload + Bridger + BBR (Default No-NSS)",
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
        "accel": "NFTables Flow Offload + Bridger + BBR (Default No-NSS)",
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
    "Duydoan-Master-Airoha-EN7523": {
        "order": 27,
        "family": "airoha",
        "family_label": "Airoha EN7523 (K6.18)",
        "short_label": "K6.18 · EN7523",
        "branch": "master",
        "kernel": "6.18",
        "accel": "Airoha Hardware PPE/NPU + MT7916 WED + Bridger",
        "passwall": False,
        "title_base": "[K6.18 · EN7523] Airoha EN7523 / EN7529 AX3000 Router · Thuần",
    },
    "Duydoan-ZWRT-ZTE-ZX279133": {
        "order": 28,
        "family": "zte-zwrt",
        "family_label": "ZTE ONT & Router ZWRT (K7.3 NPU/PON)",
        "short_label": "K7.3 · ZTE ZX279133",
        "branch": "zte-zwrt",
        "kernel": "7.3",
        "accel": "ZTE NNP NPU Flow Offload + BTTL SEC + NPU Smart SQM + 10G PON",
        "passwall": False,
        "title_base": "[K7.3 · ZTE ZWRT] ZX279133 57 ONT & Router (F7005/F7015/F7615/G7615TV2/G7716V6/SR1010/SR7420) · Thuần",
    },
    "Duydoan-ZWRT-ZTE-ZX279133-Passwall": {
        "order": 29,
        "family": "zte-zwrt",
        "family_label": "ZTE ONT & Router ZWRT (K7.3 NPU/PON)",
        "short_label": "K7.3 · ZTE ZX279133",
        "branch": "zte-zwrt",
        "kernel": "7.3",
        "accel": "ZTE NNP NPU Flow Offload + BTTL SEC + NPU Smart SQM + 10G PON",
        "passwall": True,
        "title_base": "[K7.3 · ZTE ZWRT] ZX279133 57 ONT & Router (F7005/F7015/F7615/G7615TV2/G7716V6/SR1010/SR7420) · PassWall2",
    },
    "Duydoan-ZWRT-ZTE-ZX279132": {
        "order": 30,
        "family": "zte-zwrt",
        "family_label": "ZTE ONT & Router ZWRT (K7.3 NPU/PON)",
        "short_label": "K7.3 · ZTE ZX279132",
        "branch": "zte-zwrt",
        "kernel": "7.3",
        "accel": "ZTE NNP NPU Flow Offload + BTTL SEC + ZX279132 CPUFreq + 10G PON",
        "passwall": False,
        "title_base": "[K7.3 · ZTE ZWRT] ZX279132 11 ONT (G100/G301/G7615/G7615A/HX5-FM1Pro) · Thuần",
    },
    "Duydoan-ZWRT-ZTE-ZX279132-Passwall": {
        "order": 31,
        "family": "zte-zwrt",
        "family_label": "ZTE ONT & Router ZWRT (K7.3 NPU/PON)",
        "short_label": "K7.3 · ZTE ZX279132",
        "branch": "zte-zwrt",
        "kernel": "7.3",
        "accel": "ZTE NNP NPU Flow Offload + BTTL SEC + ZX279132 CPUFreq + 10G PON",
        "passwall": True,
        "title_base": "[K7.3 · ZTE ZWRT] ZX279132 11 ONT (G100/G301/G7615/G7615A/HX5-FM1Pro) · PassWall2",
    },
    "Duydoan-Broadcom-BCM6755": {
        "order": 32,
        "family": "broadcom-hybrid",
        "family_label": "Broadcom Wi-Fi 6 Hybrid (BCM6755)",
        "short_label": "Hybrid · BCM6755",
        "branch": "master",
        "kernel": "6.18 / 4.1.52",
        "accel": "Broadcom BCM6755 wl.ko Wi-Fi 6 + A/B Rollback + N-Node Wired Roaming",
        "passwall": False,
        "title_base": "[Hybrid · BCM6755] Ruijie RG-MA2820(T) Wi-Fi 6 (Direct ROM .bin + 263-LEB UBI + Kit)",
    },
    "Duydoan-OpenONU-Airoha-AN7581": {
        "order": 33,
        "family": "openonu-pon",
        "family_label": "OpenONU Quang 10G/2.5G (K7.4 Zero-Blob)",
        "short_label": "K7.4 · AN7581 PON",
        "branch": "master",
        "kernel": "7.4",
        "accel": "Airoha AN7581 NPU + L2B PPE + XGS-PON Zero-Blob",
        "passwall": False,
        "title_base": "[K7.4 · OpenONU] Airoha AN7581 10G XGS-PON (Nokia/FiberHome/Gemtek/H3C · 14 Profiles)",
    },
    "Duydoan-OpenONU-Airoha-AN7583": {
        "order": 34,
        "family": "openonu-pon",
        "family_label": "OpenONU Quang 10G/2.5G (K7.4 Zero-Blob)",
        "short_label": "K7.4 · AN7583 PON",
        "branch": "master",
        "kernel": "7.4",
        "accel": "Airoha AN7583 NPU + L2B PPE + XGS-PON Zero-Blob",
        "passwall": False,
        "title_base": "[K7.4 · OpenONU] Airoha AN7583 10G PON (Nokia MF / FiberHome / VSOL V2902A-S)",
    },
    "Duydoan-OpenONU-Realtek-RTL9617C": {
        "order": 35,
        "family": "openonu-pon",
        "family_label": "OpenONU Quang 10G/2.5G (K7.4 Zero-Blob)",
        "short_label": "K7.4 · RTL9617C PON",
        "branch": "master",
        "kernel": "7.4",
        "accel": "Realtek RTL9617C Taroko PE0/PE1 + Wi-Fi WFO + 10G PON",
        "passwall": False,
        "title_base": "[K7.4 · OpenONU] Realtek RTL9617C Taurus 10G PON (Youhua/Tianyi · 10 FIT .itb)",
    },
    "Duydoan-OpenONU-Broadcom-BCM685xx": {
        "order": 36,
        "family": "openonu-pon",
        "family_label": "OpenONU Quang 10G/2.5G (K7.4 Zero-Blob)",
        "short_label": "K7.4 · BCM685xx PON",
        "branch": "master",
        "kernel": "7.4",
        "accel": "Broadcom BCM68560 8-Core Runner GEN4 + 10G PON Zero-Blob",
        "passwall": False,
        "title_base": "[K7.4 · OpenONU] Broadcom BCM68560 Tianyi TEWA-1108V 2.5G + U-Boot 2026.07",
    },
    "Duydoan-ZWRT-ZTE-ZX279131": {
        "order": 37,
        "family": "zte-zwrt",
        "family_label": "ZTE ONT & Router ZWRT (K7.3 NPU/PON)",
        "short_label": "K7.3 · ZTE ZX279131",
        "branch": "zte-zwrt",
        "kernel": "7.3",
        "accel": "ZTE ZX279131 Direct-PP GPON/XG-PON (4 Boards)",
        "passwall": False,
        "title_base": "[K7.3 · ZTE ZWRT] ZX279131 4 ONTs (Ruijie T60G / F4610U / F7610M0 / F7610U)",
    },
    "Duydoan-ZWRT-ZTE-ZX279128": {
        "order": 38,
        "family": "zte-zwrt",
        "family_label": "ZTE ONT & Router ZWRT (K7.3 NPU/PON)",
        "short_label": "K7.3 · ZTE ZX279128",
        "branch": "zte-zwrt",
        "kernel": "7.3",
        "accel": "ZTE ZX279128S On-SoC PPE (ARMv7 Lean 8MiB)",
        "passwall": False,
        "title_base": "[K7.3 · ZTE ZWRT] ZX279128 ZXHN Z500 (ARMv7 Lean 8MiB)",
    },
    "Duydoan-Master-Broadcom-BCM4908": {
        "order": 39,
        "family": "master-extra",
        "family_label": "Master Extra (BCM4908 / SF21 / IPQ806x)",
        "short_label": "K6.18 · BCM4908",
        "branch": "master",
        "kernel": "6.18",
        "accel": "Broadcom BCM4908 ARM64 + Software Flow Offload",
        "passwall": False,
        "title_base": "[K6.18 · BCM4908] ASUS GT-AX6000 / GT-AC5300 / Netgear RAXE500 / R8000P / C2300",
    },
    "Duydoan-Master-Siflower-SF21": {
        "order": 40,
        "family": "master-extra",
        "family_label": "Master Extra (BCM4908 / SF21 / IPQ806x)",
        "short_label": "K6.18 · Siflower SF21",
        "branch": "master",
        "kernel": "6.18",
        "accel": "Siflower SF21 RISC-V + Software Flow Offload",
        "passwall": False,
        "title_base": "[K6.18 · Siflower SF21] Banana Pi BPI-RV2 (NAND + NOR)",
    },
    "Duydoan-Master-Qualcomm-IPQ806x": {
        "order": 41,
        "family": "master-extra",
        "family_label": "Master Extra (BCM4908 / SF21 / IPQ806x)",
        "short_label": "K6.18 · IPQ806x",
        "branch": "master",
        "kernel": "6.18",
        "accel": "Qualcomm IPQ806x Dual-Core (35 Wi-Fi 5 Classics, Lean)",
        "passwall": False,
        "title_base": "[K6.18 · IPQ806x] Qualcomm Wi-Fi 5 Classics (35 Boards, Lean No-PassWall)",
    },
    "Duydoan-5GCPE-ZLT-X28": {
        "order": 42,
        "family": "5g-cpe-hybrid",
        "family_label": "5G CPE Hybrid (MT6890)",
        "short_label": "5G CPE · ZLT X28",
        "branch": "master",
        "kernel": "4.19 / 23.05.5",
        "accel": "MediaTek MT6890 5G CPE + x28-telephony SMS/Band-Lock (QEMU PASS)",
        "passwall": True,
        "title_base": "[5G CPE · MT6890] ZLT X28 & X28 PRO (OpenWrt 23.05.5 Hybrid Kit)",
    },
    "Duydoan-MTWifi-Padavanonly-Extra": {
        "order": 43,
        "family": "filogic-2410",
        "family_label": "MediaTek Filogic 24.10 (K6.6 mt_wifi NMBM)",
        "short_label": "K6.6 · Padavanonly",
        "branch": "master",
        "kernel": "6.6",
        "accel": "MediaTek mt_wifi + HNAT/PPE + NMBM (15 Extra Retail Boards)",
        "passwall": False,
        "title_base": "[K6.6 · mt_wifi NMBM] Padavanonly Filogic Extra (15 Retail MT7981/86)",
    },
    "Duydoan-Airoha-EN7523-42X6": {
        "order": 44,
        "family": "airoha",
        "family_label": "Airoha EN7523 (K6.18)",
        "short_label": "K6.18 · EN7523 GPON",
        "branch": "master",
        "kernel": "6.18",
        "accel": "Airoha EN7523 2.5G GPON + EN7571 BOSA + MT7916 Wi-Fi 6",
        "passwall": False,
        "title_base": "[K6.18 · EN7523 GPON] Viettel vGP-42X6V1 (EcoNet 42X6) GPON + Wi-Fi 6 AX3000 · Thuần",
    },
}

# Friendly search aliases for popular devices (matched case-insensitively)
DEVICE_ALIASES: dict[str, list[str]] = {
    "airoha_en7523-ax3000-router": ["EN7523", "Airoha EN7523", "EN7529", "AX3000 EN7523"],
    "econet_vgp-42x6v1": ["42X6", "42x6", "vGP-42X6V1", "vGP42X6V1", "Viettel 42X6", "EcoNet 42X6", "EN7523 GPON", "EN7529CT", "EN7571"],
    "ruijie_rg-ma2820t": ["RG-MA2820", "RG-MA2820T", "MA2820", "MA2820T", "Ruijie MA2820", "BCM6755", "BCM47622"],
    "nokia_xg-040g-md-ubi": ["XG-040G-MD", "Nokia XG-040G", "AN7581", "XGS-PON", "OpenONU"],
    "gemtek_xg2010g": ["XG2010G", "Gemtek XG2010G", "AN7581", "10G PON", "OpenONU"],
    "vsol_v2902a-s": ["V2902A-S", "VSOL V2902A", "AN7583", "10G SFP+", "OpenONU"],
    "tianyi_tewa_1108v": ["TEWA-1108V", "BCM68560", "BCM685xx", "10G PON", "OpenONU"],
    "youhua_pt1570_h10_ct_2p5g": ["PT1570", "RTL9617C", "Taurus", "OpenONU"],
    "ruijie_t60g": ["Ruijie T60G", "T60G", "ZX279131", "ZWRT"],
    "zte_f4610u": ["F4610U", "ZXHN F4610U", "ZX279131", "ZWRT"],
    "zte_zxhn-z500": ["Z500", "ZXHN Z500", "ZX279128", "ZWRT"],
    "asus_gt-ax6000": ["GT-AX6000", "BCM4908", "ROG Rapture"],
    "netgear_r7800": ["R7800", "Nighthawk X4S", "IPQ8065", "IPQ806x"],
    "zlt_x28": ["ZLT X28", "ZLT X28 PRO", "Tozed X28", "MT6890", "5G CPE X28"],
    "ruijie_ew-6000gx-pro": ["EW-6000GX Pro", "EW6000GX", "Padavanonly"],
    "netcore_n30-pro": ["Netcore N30 Pro", "N30 Pro", "Padavanonly"],
    "zbtlink_zbt-z8102ax-v2-emmc": ["ZBT-Z8102AX V2 eMMC", "Z8102AX V2", "5G CPE Dual M.2"],
    "tplink_eap650-wall-v1": ["EAP650-Wall", "EAP650 Wall v1", "TP-Link Wall"],
    "zte_g7716v6": ["G7716V6", "ZXHN G7716V6", "Wi-Fi 7", "QCN9224", "FTTR", "ZWRT"],
    "zte_g100l-17n5": ["G100L-17N5", "MT7993", "Wi-Fi 7", "ZX279051", "ZWRT"],
    "zte_g7615tv2": ["G7615TV2", "ZXHN G7615TV2", "ZWRT"],
    "skyworth_sk-d849n-cm": ["SK-D849N", "D849N-CM", "Skyworth D849N", "ZWRT"],
    "zte_f7005mv3": ["F7005", "F7005MV3", "ZXHN F7005MV3", "ZTE ONT", "ZWRT"],
    "zte_f7005tv3": ["F7005", "F7005TV3", "ZXHN F7005TV3", "ZTE ONT", "ZWRT"],
    "zte_f7015mv3": ["F7015", "F7015MV3", "ZXHN F7015MV3", "ZTE ONT", "ZWRT"],
    "zte_f7015tv3": ["F7015", "F7015TV3", "ZXHN F7015TV3", "ZTE ONT", "ZWRT"],
    "zte_f7015uv3b": ["F7015", "F7015UV3", "F7015UV3B", "ZXHN F7015UV3B", "ZTE ONT", "ZWRT"],
    "zte_f7615mv3": ["F7615", "F7615MV3", "ZXHN F7615MV3", "ZTE ONT", "ZWRT"],
    "zte_f7615mv30": ["F7615", "F7615MV30", "ZXHN F7615MV30", "ZTE ONT", "ZWRT"],
    "zte_f7615tv3": ["F7615", "F7615TV3", "ZXHN F7615TV3", "ZTE ONT", "ZWRT"],
    "zte_f7615uv3b": ["F7615", "F7615UV3", "F7615UV3B", "ZXHN F7615UV3B", "ZTE ONT", "ZWRT"],
    "zte_g7615": ["G7615", "G7615 V1", "ZXHN G7615", "ZX279132", "ZWRT"],
    "zte_g7615a": ["G7615A", "ZXHN G7615A", "ZX279132", "ZWRT"],
    "zte_g7615av5": ["G7615AV5", "ZXHN G7615AV5", "FTTR G7615", "ZWRT"],
    "zte_g7615v2": ["G7615V2", "ZXHN G7615V2", "FTTR G7615", "ZWRT"],
    "zte_g7715v5": ["G7715", "G7715V5", "ZXHN G7715V5", "ZTE Wi-Fi 7 ONT", "ZWRT"],
    "zte_g100": ["G100", "ZXEN G100", "ZX279132", "ZWRT"],
    "zte_g301": ["G301", "ZXHN G301", "ZX279132", "ZWRT"],
    "zte_g100s-17n3": ["G100S", "G100S-17N3", "ZTE Wi-Fi 7 FTTR", "ZWRT"],
    "zte_g100p-17n3-256m": ["G100P", "G100P-17N3", "ZTE Wi-Fi 7 FTTR", "ZWRT"],
    "zte_hx5_fm1pro": ["HX5-FM1Pro", "HX5 FM1Pro", "ZX279132", "ZWRT"],
    "cmdc_hx5-fm1pro": ["CMDC HX5-FM1Pro", "HX5 FM1Pro", "Syzygy", "ZWRT"],
    "zte_zxslc-sr1010": ["SR1010", "ZXSLC SR1010", "ZTE Router", "ZWRT"],
    "zte_zxslc-sr1010-max": ["SR1010 Max", "ZXSLC SR1010 Max", "ZWRT"],
    "zte_zxslc-sr7420": ["SR7420", "BE7200 MAX", "ZTE BE7200", "ZWRT"],
    "star_sg350h": ["SG350H", "Star SG350H", "ZWRT"],
    "cmcc_fxm6000": ["FXM6000", "CMCC FXM6000", "FTTR FXM6000", "ZWRT"],
    "wirelesstag_zx7981pd": ["ZX7981PD", "7981PD", "CPE 5G ZX7981PD", "WT-ZX7981PD"],
    "wirelesstag_zx7981pd-ubootmod": ["ZX7981PD U-BootMod", "7981PD OpenWrt Layout"],
    "wirelesstag_zx7981pd-stock": ["ZX7981PD Stock", "7981PD Stock U-Boot"],
    "wirelesstag_zx7981pg": ["ZX7981PG", "7981PG", "Wireless-Tag ZX7981PG", "5G CPE ZX7981PG", "CPE 5G ZX7981PG", "WT-ZX7981PG"],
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
    "cudy_p5": ["Cudy P5", "P5 5G", "CPE 5G Cudy P5"],
    "cudy_p5-ubootmod": ["Cudy P5 U-BootMod", "Cudy P5", "P5 OpenWrt Layout"],
    "fzs_5gcpe-p3": ["FZS P3", "5GCPE-P3", "5G CPE P3"],
    "cmcc_xr30-emmc": ["CMCC XR30", "XR30 eMMC", "RAX3000Z eMMC", "RAX3000Z"],
    "cmcc_xr30-nand": ["CMCC XR30", "XR30 NAND", "RAX3000Z NAND", "RAX3000Z"],
    "mofinetwork_mofi5500-5gxelte": ["MOFI5500", "MOFI 5500 5G", "5GXeLTE"],
    "zbtlink_zbt-wg1602-v04-32m": ["WG1602", "ZBT-WG1602"],
    "zbtlink_zbt-wg1608-32m": ["WG1608", "ZBT-WG1608"],
    "asus_4g-ax56": ["4G-AX56", "ASUS 4G-AX56"],
    "tplink_eap620-hd-v2": ["EAP620 HD", "EAP620 HD v2"],
    "wallys_dr6018s": ["DR6018S", "Wallys DR6018S"],
    "totolink_x6000r": ["X6000R", "TOTOLINK X6000R", "AX6000 TOTOLINK"],
    "mikrotik_chateau-5g-r17-ax": ["Chateau 5G", "Chateau 5G ax", "Chateau 5G R17 ax", "MikroTik 5G"],
    "askey_sbe1v1k": ["SBE1V1K", "Askey WiFi 7", "10G WiFi 7"],
    "linksys_ln6001": ["LN6001", "Velop Micro 7", "Linksys WiFi 7"],
    "linksys_mx4300": ["LN1301", "MX4300", "Linksys LN1301", "Linksys MX4300", "Velop Pro 6E"],
    "linksys_e8450": ["E8450", "Belkin RT3200", "RT3200", "AX3200"],
    "linksys_e8450-ubi": ["E8450 UBI", "Belkin RT3200 UBI", "RT3200 UBI", "AX3200 UBI"],
    "linksys_mx2000": ["MX2000", "Atlas 6", "Velop AX3000"],
    "linksys_mx4200v1": ["MX4200", "MX4200 v1", "Velop AX4200 v1"],
    "linksys_mx4200v2": ["MX4200", "MX4200 v2", "Velop AX4200 v2"],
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
    "jdcloud_re-cp-03": ["JDC AX6000", "JDCloud AX6000", "Baili", "百里", "RE-CP-03"],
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
    "xiaomi_cr8806": ["CR8806", "CR8808", "CR8809", "Redmi AX3000", "Xiaomi CR8806", "M79", "M81", "RA80"],
    "xiaomi_cr880x": ["CR8806", "CR8808", "CR8809", "Redmi AX3000", "CR880x", "M79", "M81"],
    "xiaomi_ax3000": ["Xiaomi AX3000", "Redmi AX3000", "CR8806", "CR8808", "CR8809", "RA80"],
    "xiaomi_ax3000e": ["Xiaomi AX3000E", "AX3000E"],
    "xiaomi_redmi-ax3000": ["Redmi AX3000", "CR8806", "CR8808", "CR8809", "RA80"],
    "xiaomi_redmi-ax3000-ubootmod": ["Redmi AX3000 U-BootMod", "CR8806", "CR8808", "CR8809", "Redmi AX3000"],
    "xiaomi_redmi-ax5400": ["Redmi AX5400", "Xiaomi Redmi AX5400", "RA74"],
    "xiaomi_redmi-router-ax6s": ["Redmi AX6S", "Xiaomi AX3200", "RB01", "RB03"],
    "redmi_ax6": ["Redmi AX6", "Xiaomi AX6"],
    "netgear_rbr850": ["RBK850", "RBR850", "Orbi AX6000", "Orbi RBK850 Router"],
    "netgear_rbs850": ["RBK850", "RBS850", "Orbi AX6000", "Orbi RBK850 Satellite"],
    "netgear_rbr750": ["Orbi RBR750", "Orbi RBK750 Router", "Orbi AX4200"],
    "netgear_rbs750": ["Orbi RBS750", "Orbi RBK750 Satellite", "Orbi AX4200"],
    "netgear_rbr350": ["Orbi RBR350", "Orbi RBK350 Router", "Orbi AX1800"],
    "netgear_rbs350": ["Orbi RBS350", "Orbi RBK350 Satellite", "Orbi AX1800"],
    "zyxel_nr7101": ["Zyxel NR7101", "NR7101 5G Outdoor", "5G CPE NR7101"],
    "zbtlink_zbt-wg3526-16m": ["WG3526", "ZBT-WG3526", "ZBT WG3526", "WG3526 16M", "ZBT-WG3526 16M", "Router 4G/5G WG3526"],
    "zbtlink_zbt-wg3526-32m": ["WG3526", "ZBT-WG3526", "ZBT WG3526", "WG3526 32M", "ZBT-WG3526 32M", "AC1200Pro", "Router 4G/5G WG3526"],
    "huasifei_wh3000-emmc": ["Huasifei WH3000", "Fudy MT3000", "5G CPE WH3000"],
    "huasifei_wh3000-pro-emmc": ["Huasifei WH3000 Pro", "5G CPE WH3000 Pro"],
    "xiaomi_mi-router-ax3000t": ["Xiaomi AX3000T", "AX3000", "RD03", "RD03 V2", "RD23", "AN8855", "MT7531", "Xiaomi AX3000T AN8855"],
    "xiaomi_mi-router-ax3000t-ubootmod": ["Xiaomi AX3000T U-BootMod", "AX3000", "RD03", "RD03 V2", "RD23", "AN8855", "MT7531", "Xiaomi AX3000T AN8855 U-BootMod"],
    "xiaomi_mi-router-ax3000t-mtkuboot": ["Xiaomi AX3000T MTK U-Boot", "AX3000", "RD03", "RD03 V2", "RD23", "AN8855", "MT7531"],
    "xiaomi_mi-router-ax3000t-v2": ["AX3000T v2", "AX3000T v2 IPQ5018", "Xiaomi AX3000T v2", "RD03 IPQ5018"],
    "xiaomi_redmi-router-ax6000-stock": ["Redmi AX6000 Stock", "AX6000", "RB06"],
    "xiaomi_redmi-router-ax6000-ubootmod": ["Redmi AX6000 U-BootMod", "AX6000", "RB06"],
    "xiaomi_mi-router-wr30u-stock": ["Xiaomi WR30U Stock", "WR30U"],
    "xiaomi_mi-router-wr30u-ubootmod": ["Xiaomi WR30U U-BootMod", "WR30U"],
    "xiaomi_mi-router-3g": ["Xiaomi Mi 3G", "Xiaomi 3G", "Mi Router 3G", "Mi3G", "R3G"],
    "xiaomi_mi-router-3-pro": ["Xiaomi Mi 3 Pro", "Xiaomi 3 Pro", "Xiaomi 3Pro", "3Pro", "Mi Router 3 Pro", "Mi3Pro", "R3P"],
    "asus_tuf-ax4200": ["ASUS TUF-AX4200", "TUF AX4200"],
    "asus_tuf-ax4200q": ["ASUS TUF-AX4200Q", "TUF AX4200Q"],
    "asus_tuf-ax6000": ["ASUS TUF-AX6000", "TUF AX6000"],
    "asus_rt-ax89x-b1": ["RT-AX89X", "ASUS RT-AX89X", "AX89X", "RT-AX89X B1"],
    "asus_rt-ax89x-b2": ["RT-AX89X", "ASUS RT-AX89X", "AX89X", "RT-AX89X B2"],
    "ubnt_unifi-6-lr-v1": ["U6-LR", "UniFi U6-LR", "UniFi 6 LR"],
    "ubnt_unifi-6-lr-v1-ubootmod": ["U6-LR", "UniFi U6-LR", "U6-LR U-BootMod"],
    "ubnt_unifi-6-lr-v2": ["U6-LR", "UniFi U6-LR", "UniFi 6 LR"],
    "ubnt_unifi-6-lr-v2-ubootmod": ["U6-LR", "UniFi U6-LR", "U6-LR U-BootMod"],
    "ubnt_unifi-6-lr-v3": ["U6-LR", "UniFi U6-LR", "UniFi 6 LR"],
    "ubnt_unifi-6-lr-v3-ubootmod": ["U6-LR", "UniFi U6-LR", "U6-LR U-BootMod"],
    "ubnt_unifi-6-pro": ["U6-Pro", "UniFi U6-Pro", "UniFi 6 Pro"],
    "ubnt_unifi-6-lite": ["U6-Lite", "UniFi U6-Lite", "UniFi 6 Lite"],
    "ubnt_unifi-6-plus": ["U6+", "U6-Plus", "UniFi U6+", "UniFi 6 Plus"],
    "ubnt_unifi-6-iw": ["U6-IW", "UniFi U6-IW", "UniFi 6 In-Wall"],
    "ubnt_unifi-6-extender": ["U6-Extender", "UniFi U6-Extender", "UniFi 6 Extender"],
    "openwrt_one": ["OpenWrt 1", "Banana Pi OpenWrt One", "MT7981B OpenWrt One"],
    "generic": [
        "x86-64",
        "x86_64",
        "x86",
        "PC",
        "Mini PC",
        "PVE",
        "Proxmox",
        "ESXi",
        "J4125",
        "N5105",
        "N100",
        "N305",
        "Hyper-V",
        "VirtualBox",
        "VMware",
        "KVM",
        "QEMU",
        "Soft-Router",
        "UEFI",
        "BIOS",
    ],
}

MAX_RELEASE_BODY_CHARS = 115000
EDIT_BACKOFF_SECONDS = (15, 45, 90)
SHORT_DL_LABELS = {
    "sysupgrade": "Sysupgrade",
    "combined-efi": "UEFI",
    "combined": "BIOS",
    "factory": "Factory",
    "sdcard": "SD Card",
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
    "ubi": 3,
    "kit": 4,
    "sdcard": 4,
    "recovery": 5,
    "initramfs": 6,
    "kernel": 7,
    "uboot": 8,
    "fip": 9,
    "preloader": 10,
    "rootfs": 11,
    "other": 12,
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
    if "sdcard" in low:
        return "sdcard"
    if t == "firmware":
        return "initramfs" if "initramfs" in low else "factory"
    if t in ("sysupgrade", "factory", "kit", "ubi", "combined-efi", "combined", "recovery", "initramfs", "kernel", "rootfs"):
        if "initramfs" in low and t == "kernel":
            return "initramfs"
        return t
    if "hybrid-kit" in low or "docs-kit" in low or "test-kit" in low:
        return "kit"
    if "mtd0-rootfs" in low:
        return "ubi"
    if "sysupgrade" in low:
        return "sysupgrade"
    if "combined-efi" in low:
        return "combined-efi"
    if "combined" in low:
        return "combined"
    if "factory" in low or "-firmware." in low or "tclinux" in low or low.endswith((".chk", ".trx")):
        return "factory"
    if "recovery" in low:
        return "recovery"
    if "initramfs" in low:
        return "initramfs"
    if "bl31-uboot" in low or low.endswith(".fip"):
        return "fip"
    if "preloader" in low:
        return "preloader"
    if "uboot" in low or "u-boot" in low or "tcboot" in low:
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
    "netis": "Netis",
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
    "zn": "Zhaoneng (ZN)",
    "zhao": "Zhaoneng (ZN)",
    "zhaoneng": "Zhaoneng (ZN)",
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
    "fzs": "FZS",
    "mofinetwork": "MoFi Network",
    "d-team": "PandoraBox (D-Team)",
    "c-life": "C-Life",
    "z-router": "Z-Router",
}

TITLE_BRAND_PREFIX_FIXES: tuple[tuple[re.Pattern, str], ...] = (
    (re.compile(r"^NETGEAR\b"), "Netgear"),
    (re.compile(r"^netis\b", re.I), "Netis"),
    (re.compile(r"^ZYXEL\b"), "Zyxel"),
    (re.compile(r"^MERCUSYS\b"), "Mercusys"),
    (re.compile(r"^ELECOM\b"), "Elecom"),
    (re.compile(r"^Bananapi\b", re.I), "Banana Pi"),
    (re.compile(r"^Link\s+NN6000\b", re.I), "LinkNN NN6000"),
    (re.compile(r"^GatoNetworks\s+gdsp\b", re.I), "GatoNetworks GDSP"),
    (re.compile(r"^Inseego\s+Fg2000\b", re.I), "Inseego FG2000"),
    (re.compile(r"^reyee\b"), "Reyee"),
    (re.compile(r"^tplink\b", re.I), "TP-Link"),
    (re.compile(r"^Gl\.iNet\b"), "GL.iNet"),
    (re.compile(r"\b256mb\b", re.I), "256MB"),
)

SOC_CANON: dict[str, str] = {
    "mt7981": "MT7981B",
    "mt7981a": "MT7981A",
    "mt7981b": "MT7981B",
    "mt7986": "MT7986A",
    "mt7986a": "MT7986A",
    "mt7986b": "MT7986B",
    "mt7987": "MT7987A",
    "mt7987a": "MT7987A",
    "mt7988": "MT7988A",
    "mt7988a": "MT7988A",
    "mt7988d": "MT7988D",
    "mt7622": "MT7622BV",
    "mt7622b": "MT7622BV",
    "mt7622bv": "MT7622BV",
    "mt7621": "MT7621AT",
    "mt7621a": "MT7621AT",
    "mt7621at": "MT7621AT",
    "rk3308": "RK3308",
    "rk3328": "RK3328",
    "rk3399": "RK3399",
    "rk3528": "RK3528",
    "rk3566": "RK3566",
    "rk3568": "RK3568",
    "rk3576": "RK3576",
    "rk3582": "RK3582",
    "rk3588": "RK3588",
    "rk3588s": "RK3588S",
    "ipq9574": "IPQ9574",
    "ipq9554": "IPQ9554",
    "ipq5332": "IPQ5332",
    "ipq5322": "IPQ5322",
    "ipq8074": "IPQ8074",
    "ipq8072": "IPQ8072",
    "ipq8071": "IPQ8071",
    "ipq8070": "IPQ8070",
    "ipq8174": "IPQ8174",
    "ipq6018": "IPQ6018",
    "ipq6010": "IPQ6010",
    "ipq6000": "IPQ6000",
    "ipq5018": "IPQ5018",
    "ipq5000": "IPQ5000",
    "ipq4019": "IPQ4019",
    "ipq4018": "IPQ4018",
    "ipq4028": "IPQ4028",
    "ipq4029": "IPQ4029",
}

SOC_TOKEN_RE = re.compile(
    r"(?:^|[^a-z0-9])("
    r"mt7981[ab]?|mt7986[ab]?|mt7987a?|mt7988[ad]?|mt7622(?:bv?)?|mt7621(?:at?)?|"
    r"rk3308|rk3328|rk3399|rk3528|rk3566|rk3568|rk3576|rk3582|rk3588s?|"
    r"ipq9574|ipq9554|ipq5332|ipq5322|ipq807[0124]|ipq8174|ipq601[08]|ipq6000|ipq5018|ipq5000|ipq40[12][89]"
    r")(?:[^a-z0-9]|$)",
    re.I,
)

# Pre-harvested non-default SoCs across all 6 branches so sparse-checkout CI runs stay 100% exact
SOC_NON_DEFAULT_GROUPS: dict[str, tuple[str, ...]] = {
    "MT7981A": ("comfast_cf-wa933", "comfast_cf-wa933-ubootmod"),
    "MT7986A": (
        "acelink_ew-7886cax", "acer_predator-w6", "acer_predator-w6d", "acer_predator-w6x-stock",
        "acer_predator-w6x-ubootmod", "acer_vero-w6m", "asiarf_ap7986-003", "asus_rt-ax59u",
        "asus_rt-ax59u-ubi", "asus_tuf-ax4200", "asus_tuf-ax4200q", "asus_tuf-ax6000",
        "bananapi_bpi-r3", "bananapi_bpi-r3-mini", "clx_s20l", "clx_s20m",
        "clx_s20p", "dlink_aquila-pro-ai-m60-a1", "elecom_wrc-x6000gsd", "elecom_wrc-x6000qs",
        "glinet_gl-mt6000", "hf_m7986r1-emmc", "hf_m7986r1-nand", "iptime_ax7800m-6e",
        "jdcloud_re-cp-03", "jdcloud_re-cs-05", "jiorouter_ax6000-jidu6101", "jiorouter_ax6000-jidu6j01",
        "mediatek_mt7986a-rfb", "mediatek_mt7986a-rfb-nand", "mercusys_h90x-v1-ubi", "mercusys_mr90x-v1-ubi",
        "netcore_n60", "netcore_n60-pro", "netcore_n60-pro-mtkuboot",
        "ruijie_rg-x60", "ruijie_rg-x60-new-mtkuboot", "ruijie_rg-x60-new-ubi", "ruijie_rg-x60-pro",
        "smartrg_sdg-8612", "smartrg_sdg-8614", "smartrg_sdg-8622", "smartrg_sdg-8632",
        "totolink_x6000r", "tplink_archer-ax80-v1", "tplink_archer-ax80-v1-eu", "tplink_eap683-lr",
        "tplink_ex820v", "tplink_re6000xd", "tplink_tl-xdr4288", "tplink_tl-xdr6086",
        "tplink_tl-xdr6088", "tplink_tl-xtr8488", "wavlink_wl-wn536ax6-a",
        "xiaomi_redmi-router-ax6000", "xiaomi_redmi-router-ax6000-mtkuboot",
        "xiaomi_redmi-router-ax6000-stock", "xiaomi_redmi-router-ax6000-ubootmod",
        "zyxel_ex5601-t0-stock", "zyxel_ex5601-t0-ubootmod", "zyxel_ex5700-telenor", "zyxel_wx5600-t0-ubootmod",
    ),
    "MT7986B": ("buffalo_wsr-6000ax8", "mediatek_mt7986b-rfb", "mercusys_h90x-v1", "mercusys_mr90x-v1", "netgear_wax220"),
    "MT7987A": (
        "bananapi_bpi-r4-lite", "glinet_gl-be10000", "glinet_gl-be10000-ubootmod",
        "glinet_gl-mt3600be", "hiveton_h5000m", "mediatek_mt7987a-rfb",
        "routerich_be7200", "smartrg_sdg-8712", "smartrg_sdg-8732", "tenda_be12-pro",
    ),
    "MT7988A": (
        "arcadyan_mozart", "asus_zenwifi-bt8", "asus_zenwifi-bt8-ubootmod",
        "bananapi_bpi-r4", "bananapi_bpi-r4-poe", "bananapi_bpi-r4-pro-4e", "bananapi_bpi-r4-pro-8x",
        "glinet_gl-be14000", "ltc_vl7m19k", "mediatek_mt7988a-rfb",
        "smartrg_sdg-8733", "smartrg_sdg-8733a", "smartrg_sdg-8734", "smartrg_sdg-9000",
        "tplink_be450", "tplink_be450-ubi", "tplink_tl-7dr7230-v1", "tplink_tl-7dr7230-v2",
        "tplink_tl-7dr7250-v1", "tplink_tl-7dr7299-v1", "zbtlink_zbt-z8803be",
    ),
    "MT7988D": ("keenetic_kn-1812", "netcraze_nc-1812"),
    "RK3308": ("radxa_rock-pi-s",),
    "RK3328": (
        "firefly_roc-rk3328-cc", "friendlyarm_nanopi-neo3", "friendlyarm_nanopi-r2c",
        "friendlyarm_nanopi-r2c-plus", "friendlyarm_nanopi-r2s", "friendlyarm_nanopi-r2s-plus",
        "pine64_rock64", "radxa_rock-pi-e", "radxa_rock-pi-e-v3",
        "xunlong_orangepi-r1-plus", "xunlong_orangepi-r1-plus-lts",
    ),
    "RK3399": (
        "codinge_xiaobao-nas-v1", "dilusense_dlfr100", "friendlyarm_nanopc-t4",
        "friendlyarm_nanopi-r4s", "friendlyarm_nanopi-r4s-enterprise", "friendlyarm_nanopi-r4se",
        "huake_guangmiao-g4c", "pine64_rockpro64", "radxa_rock-4c-plus", "radxa_rock-4se",
        "radxa_rock-pi-4a", "rocktech_mpc1903", "rongpin_king3399", "rumu3f_fine-3399",
        "scensmart_sv901-eaio", "sharevdi_guangmiao-g4c", "sharevdi_h3399pc",
    ),
    "RK3528": (
        "armsom_sige1", "friendlyarm_nanopi-r28s", "friendlyarm_nanopi-zero2",
        "hinlink_h28k", "hinlink_opc-h28k", "hinlink_opc-h29k", "hinlink_opc-ht2",
        "radxa_e20c", "radxa_e24c", "radxa_rock-2a", "radxa_rock-2f",
        "widora_mangopi-m28", "widora_mangopi-m28c", "widora_mangopi-m28k", "widora_mangopi-m28k-pro",
    ),
    "RK3566": (
        "friendlyarm_nanopi-r3s", "panther_x2", "radxa_cm3-io",
        "radxa_rock-3c", "radxa_zero-3e", "radxa_zero-3w", "wxy_oec-turbo-4g",
    ),
    "RK3576": ("ariaboard_photonicat2", "armsom_sige5", "friendlyarm_nanopi-m5", "friendlyarm_nanopi-r76s", "radxa_rock-4d"),
    "RK3588": (
        "armsom_sige7", "armsom_w3", "bdy_g98", "cyber_cyber3588-aib", "friendlyarm_nanopc-t6",
        "radxa_e52c", "radxa_e54c", "radxa_rock-5-itx", "radxa_rock-5b", "radxa_rock-5b-plus",
        "radxa_rock-5t", "seewo_srcm3588-io", "seewo_srcm3588-sw",
        "xunlong_orangepi-5-max", "xunlong_orangepi-5-plus", "xunlong_orangepi-5-ultra",
    ),
    "RK3588S": ("friendlyarm_nanopi-r6c", "friendlyarm_nanopi-r6s", "radxa_rock-5a", "radxa_rock-5c", "xunlong_orangepi-5"),
    "IPQ9554": ("linksys_ln6001", "xiaomi_be7000"),
    "IPQ5322": ("jdcloud_re-cs-08",),
    "IPQ8174": ("linksys_homewrk", "linksys_mx4200v1", "linksys_mx4200v2", "linksys_mx4300"),
    "IPQ8072": (
        "arcadyan_aw1000", "compex_wpq873", "dynalink_dl-wrx36", "inseego_fg2000",
        "linksys_mx5300", "linksys_mx8500", "netgear_wax218", "netgear_wax620",
        "prpl_haze", "qnap_301w", "spectrum_sax1v1k", "tcl_linkhub-hh500v",
        "tplink_eap620hd-v1", "tplink_eap660hd-v1", "verizon_cr1000a",
        "xiaomi_ax9000", "xiaomi_ax9000-stock", "yuncore_ax880", "zbtlink_zbt-z800ax",
    ),
    "IPQ8071": (
        "aliyun_ap8220", "edgecore_eap102", "redmi_ax6", "redmi_ax6-stock",
        "xiaomi_ax3600", "xiaomi_ax3600-stock", "zte_mf269", "zte_mf269-stock", "zyxel_nwa210ax",
    ),
    "IPQ8070": ("cmcc_rm2-6", "edimax_cax1800", "zyxel_nwa110ax"),
    "IPQ6010": (
        "8devices_mango-dvk", "anysafe_e1", "cambiumnetworks_xe3-4", "jdcloud_re-cs-02",
        "mikrotik_chateau-5g-r17-ax", "netgear_wax214", "netgear_wax610", "netgear_wax610y",
        "philips_ly1800", "sy_y6010", "wallys_dr6018s",
    ),
    "IPQ6000": (
        "alfa-network_ap120c-ax", "cmiot_ax18", "dptech_ap3000-2c", "glinet_gl-ax1800",
        "glinet_gl-axt1800", "jdcloud_re-ss-01", "kt_ar06-012h", "lg_gapd-7500",
        "link_nn6000-v1", "link_nn6000-v2", "linksys_mr7350", "qihoo_360v6",
        "redmi_ax5", "redmi_ax5-jdcloud", "xiaomi_ax1800", "xiaomi_rm1800", "zn_m2",
    ),
    "IPQ4018": (
        "8dev_jalapeno", "alfa-network_ap120c-ac", "asus_map-ac1300", "asus_rt-ac58u",
        "avm_fritzbox-4040", "cilab_meshpoint-one", "devolo_magic-2-wifi-next", "dlink_dap-2610",
        "edgecore_ecw5211", "engenius_eap1300", "engenius_emd1", "engenius_emr3500",
        "engenius_ens620ext", "ezviz_cs-w3-wd1200g-eup", "glinet_gl-a1300", "glinet_gl-ap1300",
        "huawei_ap4050dn", "linksys_ea6350v3", "linksys_whw01", "luma_wrtq-329acn",
        "mikrotik_cap-ac", "mikrotik_hap-ac2", "mikrotik_sxtsq-5-ac", "mikrotik_wap-ac",
        "mikrotik_wap-ac-lte", "mikrotik_wap-r-ac", "netgear_ex6100v2", "netgear_ex6150v2",
        "netgear_wac510", "openmesh_a42", "pakedge_wr-1", "plasmacloud_pa1200",
        "teltonika_rutx10", "teltonika_rutx50", "ubnt_utr", "zte_mf287", "zte_mf287plus",
        "zte_mf287pro", "zyxel_nbg6617", "zyxel_wre6606",
    ),
    "IPQ4028": ("compex_wpj428",),
    "IPQ4029": (
        "aruba_ap-303", "aruba_ap-303h", "aruba_ap-365", "extreme-networks_ws-ap3915i",
        "glinet_gl-b1300", "glinet_gl-s1300", "meraki_gx20", "meraki_mr20", "meraki_mr30h",
        "meraki_mr33", "meraki_mr70", "meraki_mr74", "meraki_z3", "meraki_z3c",
    ),
}

SOC_KNOWN_MAP: dict[str, str] = {
    pid: soc_name
    for soc_name, pid_list in SOC_NON_DEFAULT_GROUPS.items()
    for pid in pid_list
}


def scan_local_target_socs(root_dir: str = ".") -> dict[str, str]:
    target_root = Path(root_dir) / "target" / "linux"
    if not target_root.is_dir():
        return {}
    out: dict[str, str] = {}
    parent_re = re.compile(r"\$\((?:call\s+)?Device/([^),\s]+)")
    for board_dir in sorted(target_root.iterdir()):
        img_dir = board_dir / "image"
        if not img_dir.is_dir():
            continue
        blocks: dict[str, str] = {}
        for mk_file in sorted(img_dir.iterdir()):
            if mk_file.is_file() and (mk_file.name == "Makefile" or mk_file.suffix == ".mk"):
                txt = mk_file.read_text(encoding="utf-8", errors="replace")
                for m in re.finditer(r"define Device/([^\s\n]+)\n(.*?)\nendef", txt, re.S):
                    blocks[m.group(1)] = m.group(2)

        def _res(name: str, seen: frozenset[str] = frozenset()) -> str:
            if name in seen or name not in blocks:
                return ""
            blk = blocks[name]
            parents = (["Default"] if name != "Default" and "Default" in blocks else []) + parent_re.findall(blk)
            return "\n".join([_res(p, seen | {name}) for p in parents] + [blk])

        for dev in blocks:
            if dev == "Default":
                continue
            matches = SOC_TOKEN_RE.findall(_res(dev))
            if matches:
                out[dev] = SOC_CANON[matches[-1].lower()]
    return out


def resolve_device_soc(
    pid: str,
    dev_id: str,
    targets: set[str],
    group_keys: set[str],
    supported: list[str],
    titles: list[str],
    local_soc_map: dict[str, str],
) -> str:
    if dev_id == "x86_64_generic" or "x86/64" in targets:
        return "x86_64"
    if pid in SOC_KNOWN_MAP:
        return SOC_KNOWN_MAP[pid]
    if pid in local_soc_map:
        return local_soc_map[pid]
    probe_text = " ".join([pid, *supported, *titles])
    matches = SOC_TOKEN_RE.findall(probe_text)
    if matches:
        return SOC_CANON[matches[-1].lower()]
    for gk in group_keys:
        if "MT7987-HNAT" in gk:
            return "MT7987"
        if "MT7986-HNAT-WED" in gk:
            return "MT7986A"
        if "MT7981-HNAT-WED" in gk:
            return "MT7981B"
        if "IPQ95xx" in gk:
            return "IPQ9574"
        if "IPQ53xx" in gk:
            return "IPQ5332"
        if "IPQ807x" in gk:
            return "IPQ8074"
        if "IPQ60xx" in gk:
            return "IPQ6018"
        if "EN7523" in gk:
            return "EN7523"
    for tgt in targets:
        tl = tgt.lower()
        if "ramips/mt7621" in tl:
            return "MT7621AT"
        if "mediatek/mt7622" in tl:
            return "MT7622BV"
        if "qualcommax/ipq50xx" in tl:
            return "IPQ5018"
        if "qualcommax/ipq60xx" in tl:
            return "IPQ6018"
        if "qualcommax/ipq807x" in tl:
            return "IPQ8074"
        if "qualcommbe/ipq95xx" in tl:
            return "IPQ9574"
        if "qualcommbe/ipq53xx" in tl:
            return "IPQ5332"
        if "ipq40xx" in tl:
            return "IPQ4019"
        if "airoha/en7523" in tl:
            return "EN7523"
        if "rockchip" in tl:
            return "RK3568"
        if "mediatek/filogic" in tl:
            return "MT7981B"
    return "ARM64"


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


FLASH_PROFILES: dict[str, dict[str, str]] = {
    "viettel_nr3053_stock": {
        "badge": "U-Boot Gốc NR3053 · Initramfs UBI → LuCI",
        "stock": "Dành cho Viettel NR3053 giữ U-Boot gốc: vào U-Boot Web Recovery (giữ Reset khi cắm nguồn 5–8 giây, đặt IP tĩnh máy tính 192.168.1.2 → mở http://192.168.1.1) hoặc SSH ubiformat nạp tệp tạm {stock_file} để khởi động OpenWrt trên RAM. Ngay khi vào được LuCI (192.168.1.1), BẮT BUỘC nạp tiếp tệp {upg_file} để lưu vĩnh viễn vào NAND!",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file}. Bắt buộc TẮT 'Giữ lại cấu hình (Keep settings)' khi chuyển giữa bản 25.12 (mt_wifi K6.12) và SNAPSHOT (mt76 K6.18).",
    },
    "viettel_nr3053_ubootmod": {
        "badge": "U-BootMod FIT (.itb)",
        "stock": "Chỉ dành cho máy Viettel NR3053 ĐÃ thay U-Boot mở (U-BootMod layout OpenWrt FIT): giữ Reset khi bật nguồn vào U-Boot Web Failsafe (http://192.168.1.1, IP tĩnh máy tính 192.168.1.2) và nạp trực tiếp tệp {upg_file}.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (bỏ tích Keep settings khi đổi nhánh 25.12 ↔ K6.18).",
    },
    "viettel_32x6": {
        "badge": "U-BootMod FIT (.itb) · Viettel H32X6",
        "stock": "Yêu cầu máy Viettel H32X6 ĐÃ nạp Preloader + U-Boot mở (bl31-uboot.fip đúng của 32X6): giữ Reset khi bật nguồn vào U-Boot Web Failsafe (http://192.168.1.1) rồi nạp trực tiếp tệp {upg_file}. Tuyệt đối không dùng FIP hay ROM của NR3053!",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (tắt Keep settings khi đổi nhánh 25.12 ↔ K6.18).",
    },
    "cpe_ubootmod": {
        "badge": "U-BootMod OpenWrt Layout (.itb)",
        "stock": "Chỉ dành cho máy ĐÃ nạp Preloader + U-BootMod (bl31-uboot.fip) mở rộng phân vùng OpenWrt: giữ Reset khi cấp nguồn để mở U-Boot Web (http://192.168.1.1) rồi nạp tệp {upg_file}.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (tắt Keep settings khi đổi giữa mt_wifi 25.12 và mt76 K6.18).",
    },
    "mtk_custom_uboot": {
        "badge": "Custom MTK U-Boot (112MB UBI)",
        "stock": "Chỉ dành cho máy ĐÃ nạp Hanwckf Custom MTK U-Boot mở rộng phân vùng UBI đơn (~112MB): giữ Reset khi bật nguồn mở MTK U-Boot Web (http://192.168.1.1) và chọn nạp tệp UBI gốc {stock_file} (TUYỆT ĐỐI KHÔNG nạp tệp sysupgrade.bin dạng tar vào MTK U-Boot Web!).",
        "upgrade": "Khi máy đã chạy OpenWrt cùng layout MTK U-Boot, vào LuCI → Sao lưu / Nạp Firmware chọn tệp {upg_file} (tắt Keep settings khi đổi 25.12 ↔ K6.18).",
    },
    "mtk_custom_uboot_initramfs": {
        "badge": "Custom MTK U-Boot · Initramfs → LuCI",
        "stock": "Chỉ dành cho máy ĐÃ nạp Custom MTK U-Boot mở rộng UBI: từ U-Boot TFTP / Web khởi động tệp tạm {stock_file} lên RAM (http://192.168.1.1), sau đó BẮT BUỘC vào LuCI nạp tiếp tệp {upg_file} để lưu vĩnh viễn vào NAND.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (tắt Keep settings khi đổi nhánh).",
    },
    "cpe_stock": {
        "badge": "Stock U-Boot Layout",
        "stock": "Dành cho máy giữ nguyên U-Boot & bảng phân vùng gốc nhà sản xuất: vào U-Boot Web Recovery (http://192.168.1.1) hoặc SSH/MTD trên ROM gốc nạp tệp {stock_file}.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn đúng tệp {upg_file} của bản Stock (không nạp nhầm tệp .itb của bản U-BootMod).",
    },
    "zyxel_nr7101": {
        "badge": "Zyxel Dual-Slot · PoE Outdoor 5G CPE",
        "stock": "Cấp nguồn PoE, kết nối cổng LAN PoE injector (đặt IP tĩnh để vào U-Boot TFTP hoặc giao diện nạp OEM/SSH của Zyxel NR7101) để khởi động tệp tạm {stock_file} lên RAM, sau đó vào LuCI (http://192.168.1.1) nạp tiếp tệp {upg_file} để ghi vào Flash.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (tắt Keep settings khi nâng cấp khác nhánh Kernel).",
    },
    "zbt_spinor_breed": {
        "badge": "Breed / U-Boot Web · SPI-NOR",
        "stock": "Rút nguồn, nhấn giữ Reset rồi cắm nguồn 5–8 giây (đặt IP tĩnh máy tính 192.168.1.2 → mở http://192.168.1.1 vào Breed / U-Boot Web) → mục Firmware Update chọn đúng tệp {upg_file} khớp dung lượng chip Flash trên bo mạch.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (khuyên tắt Keep settings trên máy SPI-NOR 16MB/32MB để giữ trống phân vùng /overlay).",
    },
    "xiaomi_ipq_dual_mtd": {
        "badge": "SSH xmir-patcher · Dual-UBI",
        "stock": "Mở SSH ROM gốc bằng xmir-patcher, kiểm tra 'cat /proc/mtd' và 'nvram get flag_boot_rootfs' để xác định phân vùng KHÔNG hoạt động (0 → nạp vào rootfs_1, 1 → nạp vào rootfs; tuyệt đối không ghi đè phân vùng đang chạy!). Dùng ubiformat nạp {stock_file} vào phân vùng phụ, đổi flag_boot_rootfs + nvram commit && reboot; khi lên OpenWrt thì vào LuCI nạp {upg_file}.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (bắt buộc tắt Keep settings khi chuyển sang hoặc rời bản Full-NSS 12.5).",
    },
    "xiaomi_wifi7_ubi": {
        "badge": "SSH xmir-patcher · QualcommBE Wi-Fi 7",
        "stock": "Mở SSH trên ROM gốc bằng xmir-patcher, kiểm tra 'cat /proc/mtd' & 'nvram get flag_boot_rootfs' để ubiformat tệp {stock_file} vào đúng phân vùng rootfs dự phòng (không ghi đè phân vùng đang chạy), đổi cờ nvram boot rồi reboot; sau khi vào OpenWrt hãy nạp tiếp {upg_file} qua LuCI.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (tắt Keep settings khi đổi nhánh).",
    },
    "xiaomi_filogic_stock": {
        "badge": "SSH xmir-patcher · Stock Layout",
        "stock": "Dành cho máy giữ U-Boot gốc Xiaomi: mở SSH bằng xmir-patcher, nạp tệp {stock_file} vào phân vùng firmware dự phòng theo flag_boot_rootfs rồi 'nvram commit && reboot'; ngay sau khi vào OpenWrt thì nạp tiếp {upg_file} qua LuCI để lưu chuẩn.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} của bản Stock (không nạp tệp -ubootmod/-mtkuboot nếu chưa thay U-Boot).",
    },
    "xiaomi_filogic_ubootmod": {
        "badge": "U-BootMod Layout (.itb)",
        "stock": "Chỉ dành cho máy ĐÃ chạy initramfs-recovery.itb và ghi bl31-uboot.fip chuyển sang U-BootMod OpenWrt: giữ Reset bật nguồn vào U-Boot Web/TFTP (192.168.1.1) hoặc từ Recovery RAM nạp tệp {upg_file}.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, nạp trực tiếp tệp {upg_file} (tắt Keep settings khi chuyển 25.12 mt_wifi ↔ K6.18 mt76).",
    },
    "xiaomi_mt7622_ax6s": {
        "badge": "Telnet / SSH xmir-patcher · MT7622 NAND",
        "stock": "Mở Telnet/SSH trên ROM gốc Xiaomi (xmir-patcher, bật 'nvram set ssh_en=1; nvram set uart_en=1; nvram set boot_wait=on; nvram commit'), chép tệp {stock_file} vào /tmp và chạy 'mtd -r write /tmp/{stock_file} firmware'; sau khi lên OpenWrt có thể nâng cấp qua LuCI bằng {upg_file}.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (tắt Keep settings khi nâng cấp khác nhánh).",
    },
    "xiaomi_mt7621_nand": {
        "badge": "SSH / pb-boot · NAND kernel1+rootfs0",
        "stock": "Mở SSH trên ROM gốc bằng xmir-patcher / OpenWrtInvasion, chép cặp tệp {stock_file} vào /tmp, chạy mtd write ghi lần lượt vào kernel1 & rootfs0, đặt 'nvram set flag_try_sys1_failed=1; nvram commit; reboot'.",
        "upgrade": "Khi máy đã chạy OpenWrt, vào LuCI → Hệ thống → Sao lưu / Nạp Firmware và chọn tệp {upg_file}.",
    },
    "xiaomi_mt7621_single_nand": {
        "badge": "SSH xmir-patcher · NAND Factory/Firmware",
        "stock": "Mở SSH trên ROM gốc bằng xmir-patcher, kiểm tra 'cat /proc/mtd', dùng ubiformat / mtd write nạp tệp {stock_file} vào phân vùng firmware dự phòng và đặt cờ nvram khởi động sang OpenWrt rồi reboot; sau đó vào LuCI nạp {upg_file} để chuẩn hóa.",
        "upgrade": "Khi máy đã chạy OpenWrt, vào LuCI → Hệ thống → Sao lưu / Nạp Firmware và chọn tệp {upg_file}.",
    },
    "xiaomi_mt7621_nor": {
        "badge": "OpenWrtInvasion / Breed · SPI-NOR",
        "stock": "Mở khóa SSH/Telnet qua OpenWrtInvasion hoặc vào Breed Web (giữ Reset bật nguồn → http://192.168.1.1), chọn Firmware Update và nạp tệp đơn {upg_file}.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (tắt Keep settings để bảo toàn dung lượng Flash 16MB).",
    },
    "linksys_e8450_ubi": {
        "badge": "UBI Installer v1.1.0+ (.itb)",
        "stock": "Bắt buộc chạy linksys_e8450-ubi-initramfs-recovery-installer.itb (>= v1.1.0) trên ROM gốc để định dạng NAND sang UBI trước; sau khi máy khởi động vào Recovery UBI mới nạp tệp {upg_file} trong LuCI.",
        "upgrade": "Trên máy đã chuyển UBI, vào LuCI → Hệ thống → Sao lưu / Nạp Firmware nạp trực tiếp tệp {upg_file}.",
    },
    "linksys_e8450_stock": {
        "badge": "Stock Belkin/Linksys Layout",
        "stock": "Dành cho máy giữ bảng phân vùng gốc Belkin/Linksys (chưa chạy UBI Installer): từ trang Firmware Update của hãng nạp {stock_file}, sau đó nâng cấp bằng {upg_file}.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (tuyệt đối không nạp tệp e8450-ubi).",
    },
    "linksys_dual_ab": {
        "badge": "Linksys OEM UI · Dual-Boot A/B",
        "stock": "Trong trang quản trị Linksys gốc (Connectivity → Manual Firmware Update), chọn nạp tệp {stock_file}. Ngay khi máy lên OpenWrt (192.168.1.1), hãy vào LuCI nạp thêm 1 lần tệp {upg_file} để đồng bộ cả 2 phân vùng A/B (tránh tự quay về ROM gốc khi mất điện 3 lần).",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (tắt Keep settings khi đổi giữa Non-NSS, Full-NSS 12.5 và Wi-Fi 7).",
    },
    "linksys_initramfs_ab": {
        "badge": "U-Boot TFTP Initramfs → Dual-Boot A/B",
        "stock": "Dòng máy này chưa có tệp Factory ký số cho Web UI gốc: khởi động tệp tạm {stock_file} qua U-Boot TFTP/Serial vào OpenWrt RAM (http://192.168.1.1), sau đó BẮT BUỘC vào LuCI nạp tệp {upg_file} (nên nạp 2 lượt để đồng bộ cả 2 phân vùng A/B).",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (tắt Keep settings khi đổi nhánh).",
    },
    "asus_restoration": {
        "badge": "ASUS Restoration / TFTP → LuCI",
        "stock": "Đưa máy vào Rescue Mode (giữ Reset khi bật nguồn tới khi đèn nguồn nháy chậm), dùng công cụ ASUS Firmware Restoration hoặc TFTP (IP tĩnh 192.168.1.2 → 192.168.1.1) nạp tệp {stock_file}. Nếu là tệp initramfs (boot RAM), ngay sau khi vào LuCI hãy nạp tiếp {upg_file} để lưu vĩnh viễn vào Flash.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (tắt Keep settings khi đổi 25.12 mt_wifi ↔ K6.18 mt76).",
    },
    "jdcloud_emmc_uboot": {
        "badge": "U-Boot Web Failsafe · Qualcomm eMMC",
        "stock": "Yêu cầu máy đã mở khóa U-Boot & nạp GPT chuẩn: giữ nút Joy/Reset khi cắm nguồn 5–8 giây đến khi đèn đổi màu, đặt IP tĩnh máy tính 192.168.1.2 → mở http://192.168.1.1 và nạp tệp {stock_file}.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (bắt buộc tắt Keep settings khi chuyển giữa Full-NSS 12.5, K6.18 và Wi-Fi 7 PPE).",
    },
    "jdcloud_filogic_emmc": {
        "badge": "MTK U-Boot Web / TFTP · Filogic eMMC",
        "stock": "Yêu cầu máy JDCloud Filogic (RE-CP-03) đã mở U-Boot eMMC: khởi động tệp tạm {stock_file} qua U-Boot Web / TFTP vào OpenWrt RAM (http://192.168.1.1), sau đó BẮT BUỘC vào LuCI nạp tiếp tệp {upg_file} để ghi cố định vào eMMC.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (tắt Keep settings khi đổi 25.12 mt_wifi ↔ K6.18 mt76).",
    },
    "glinet_factory_uboot": {
        "badge": "GL.iNet U-Boot Web · Factory",
        "stock": "Giữ nút Reset khi cắm nguồn tới khi đèn LED nháy 5 lần để mở U-Boot Web Failsafe (IP máy tính 192.168.1.2 → http://192.168.1.1), chọn nạp tệp {stock_file} rồi đợi máy tự khởi động lại.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (tắt Keep settings khi đổi từ ROM gốc GL.iNet sang Doanduy ROM).",
    },
    "glinet_initramfs_uboot": {
        "badge": "GL.iNet U-Boot Initramfs → LuCI",
        "stock": "Vào U-Boot Web Failsafe / TFTP (giữ Reset khi cắm nguồn → http://192.168.1.1) nạp tệp tạm {stock_file} để boot OpenWrt trên RAM; ngay khi vào được LuCI, BẮT BUỘC nạp tiếp tệp {upg_file} để lưu vĩnh viễn vào Flash.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (tắt Keep settings khi đổi từ ROM gốc GL.iNet).",
    },
    "glinet_direct_sysupgrade": {
        "badge": "GL.iNet UI / U-Boot Web · Sysupgrade",
        "stock": "Từ trang Local Upgrade của GL.iNet hoặc U-Boot Web Failsafe (giữ Reset khi cắm nguồn 5 nháy đèn → http://192.168.1.1), chọn nạp trực tiếp tệp {upg_file} (đã đính kèm GL metadata) và BẮT BUỘC tắt 'Keep settings'.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file}.",
    },
    "p2w_r619ac": {
        "badge": "U-Boot Web · NAND R619AC (G-Dock)",
        "stock": "Giữ Reset khi cấp nguồn để vào U-Boot Web (IP máy tính 192.168.1.2 → http://192.168.1.1), chọn nạp tệp {stock_file} đúng với bảng phân vùng MIBIB trên máy (64M hoặc 128M).",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file}.",
    },
    "bananapi_sdcard": {
        "badge": "DIP Boot Switch · SD Card → NAND/eMMC",
        "stock": "Dùng BalenaEtcher / Rufus ghi tệp ảnh thẻ nhớ {stock_file} ra thẻ MicroSD, gạt công tắc DIP Boot Switch trên mạch sang chế độ SD Boot để khởi động; từ bootmenu U-Boot có thể chọn cài sang SPI-NAND / eMMC.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} khớp với môi trường lưu trữ đang boot.",
    },
    "ruijie_rg_ma2820t_hybrid": {
        "badge": "Broadcom BCM6755 Hybrid · Windows 1-Click / WSL Repack Kit",
        "stock": "Do Broadcom BCM6755 dùng driver Wi-Fi 6 (wl.ko) từ kernel RGOS 4.1.52 gốc: (1) Chuẩn bị bản sao lưu mtd0-rootfs.raw (qua UART / CFE RAM-recovery initramfs-kernel.lz) hoặc đúng firmware gốc AP_RGOS 11.9(4) của RG-MA2820(T). (2) Tải và giải nén {stock_file}: trên Windows 11 kéo-thả tệp stock vào FLASH-WINDOWS-1CLICK.bat (hoặc trên Linux/WSL chạy './repack-from-stock.sh <stock_img>') để tự xuất *-web.bin (nạp từ RGOS Web UI / rg-eweb.py) và *-system.squashfs trong ~10 giây.",
        "upgrade": "Khi máy đã chạy hệ A/B Hybrid trên RG-MA2820(T), chép tệp {upg_file} mới xuất từ bộ Hybrid Kit vào /tmp trên router rồi chạy 'rg-ma2820-system-upgrade /tmp/<tên-tệp>-system.squashfs' (TUYỆT ĐỐI KHÔNG dùng sysupgrade -n; giữ nguyên phân vùng data MTD gốc để bảo toàn hiệu chuẩn Wi-Fi).",
        "cmd": "",
        "access": "LAN: Nhận IP DHCP từ mạng chính (hoặc Link-Local / mDNS · user: root · pass: root — hãy đổi mật khẩu ngay trước khi nối WAN)  |  Wi-Fi cài đặt lần đầu: RG-MA2820-Setup",
    },
    "ruijie_rg_ma2820t_ready": {
        "badge": "Broadcom BCM6755 Hybrid · Direct ROM .bin (263-LEB UBI)",
        "stock": "Từ giao diện RGOS 11.9(4) gốc (hoặc công cụ rg-eweb.py upload-flash), kiểm tra SHA256 và nạp thẳng tệp {stock_file} (factory-web.bin). Nếu nạp bằng CFE / ubiformat / mạch nạp, dùng bản *-mtd0-rootfs.bin (đủ 296 PEBs = 38,797,312 B, layout 263 LEBs). Giữ nguyên phân vùng data MTD gốc.",
        "upgrade": "Khi đã chạy hệ A/B Hybrid trên RG-MA2820(T), chép tệp {upg_file} (system.squashfs) vào /tmp và chạy rg-ma2820-system-upgrade để ghi vào phân vùng A/B dự phòng (TUYỆT ĐỐI KHÔNG dùng sysupgrade -n; lệnh sysupgrade chuẩn đã được khóa bảo vệ).",
        "cmd": "rg-ma2820-system-upgrade /tmp/{ssh_target}",
        "access": "LAN: Nhận IP DHCP từ mạng chính (hoặc Link-Local / mDNS · user: root · pass: root — hãy đổi mật khẩu ngay trước khi nối WAN)  |  Wi-Fi cài đặt lần đầu: RG-MA2820-Setup",
    },
    "econet_vgp_42x6v1_gpon": {
        "badge": "Airoha EN7523 GPON + Wi-Fi 6 AX3000 · RAM → Slot B (tclinux_slave)",
        "stock": "Từ U-Boot đã mở khóa (U-Boot 2026.01), khởi động thử trên RAM (KHÔNG chạm NAND, giữ nguyên ROM gốc Viettel ở Slot A mtd2 tclinux): chạy 'tftpboot 0x88000000 {stock_file}; bootm 0x88000000' (hoặc UART YMODEM 'loady 0x88000000'). Sau khi xác nhận LAN (lan1..lan4 = 192.168.1.1) & Wi-Fi 6 MT7916 hoạt động, chép tệp {upg_file} vào /tmp và chạy 'sysupgrade /tmp/{ssh_target}' để cài cố định vào Slot B (mtd3 tclinux_slave, /overlay tự gắn trên mtd7 data).",
        "upgrade": "Chép tệp {upg_file} (FIT kernel <= 0x3A0000, tổng <= 40 MiB) vào /tmp trên router rồi chạy 'sysupgrade /tmp/{ssh_target}' để ghi đè Slot B (mtd3 tclinux_slave). Phân vùng /overlay (mtd7 data) và ROM gốc Viettel (mtd2 tclinux) được giữ nguyên.",
        "cmd": "sysupgrade /tmp/{ssh_target}",
        "access": "LAN: 192.168.1.1 (lan1..lan4 trong br-lan · hostname: Viettel-42X6)  |  LuCI Tiếng Việt + omci-agent + gpon-test (mặc định mode 'listen', tắt TX laser)",
    },
    "zlt_x28_hybrid": {
        "badge": "5G CPE MT6890 Hybrid · OpenWrt 23.05.5 (QEMU PASS)",
        "stock": "ZLT X28 / X28 PRO (MediaTek MT6890) giữ kernel vendor 4.19.205 & modem 5G gốc: (1) Tải bộ {stock_file} (đã kiểm thử khởi động QEMU + gói x28-* khóa band 5G, SMS). (2) Dùng công cụ mralinp/x28-flasher kết hợp bản sao lưu của chính thiết bị để lắp ráp và nạp an toàn.",
        "upgrade": "Cập nhật bằng công cụ x28-flasher hoặc ảnh ký số mới sinh từ bộ Hybrid Kit ({upg_file}). Không tắt nguồn khi đang ghi slot A/B.",
        "cmd": "",
    },
    "kernel_only_bringup": {
        "badge": "Kernel FIT Bring-Up Only (Experimental)",
        "stock": "Thiết bị đang ở giai đoạn Bring-up Kernel FIT ({stock_file}) qua U-Boot / Fastboot RAM boot — chưa có ảnh sysupgrade ghi trực tiếp vào SPI-NOR/NAND.",
        "upgrade": "Chỉ dành cho nhà phát triển kiểm thử khởi động RAM ({stock_file}); không dùng sysupgrade.",
        "cmd": "",
    },
    "bananapi_initramfs": {
        "badge": "DIP Boot Switch · U-Boot Initramfs → LuCI",
        "stock": "Kiểm tra công tắc DIP Boot Switch trên mạch, nạp tệp tạm {stock_file} qua U-Boot TFTP/Menu để khởi động vào OpenWrt RAM (http://192.168.1.1), sau đó BẮT BUỘC vào LuCI nạp tiếp tệp {upg_file} để lưu vĩnh viễn.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file}.",
    },
    "ubnt_edgerouter": {
        "badge": "EdgeOS CLI / TFTP Initramfs → LuCI",
        "stock": "Từ SSH EdgeOS gốc ('add system image') hoặc U-Boot TFTP nạp tệp khởi động tạm {stock_file} để vào OpenWrt trên RAM (http://192.168.1.1), sau đó BẮT BUỘC vào LuCI nạp tiếp tệp {upg_file} để lưu cố định vào Flash.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file}.",
    },
    "ubnt_unifi_tftp": {
        "badge": "UniFi TFTP Recovery (192.168.1.20)",
        "stock": "Đưa thiết bị UniFi về TFTP Recovery (giữ Reset khi cấp nguồn PoE tới khi đèn nháy luân phiên, đặt IP tĩnh máy tính 192.168.1.25 → TFTP put {stock_file} tới 192.168.1.20), chờ máy tự ghi Flash và khởi động lại.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file}.",
    },
    "ubnt_unifi_ssh": {
        "badge": "UniFi Stock SSH / Serial U-Boot → LuCI",
        "stock": "Dòng UniFi MediaTek không nhận ảnh không ký số qua TFTP Recovery gốc: đăng nhập SSH trên UniFi OS gốc (hoặc qua U-Boot Serial TFTP) để ghi/khởi động tệp tạm {stock_file} vào RAM OpenWrt (http://192.168.1.1), sau đó BẮT BUỘC vào LuCI nạp tiếp {upg_file} để lưu vĩnh viễn.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file}.",
    },
    "rockchip_sbc": {
        "badge": "Thẻ TF / eMMC (BalenaEtcher / RKDevTool)",
        "stock": "Tải tệp {upg_file} (bản squashfs hỗ trợ Reset sạch cấu hình, bản ext4 dễ mở rộng ổ đĩa), dùng BalenaEtcher / Rufus ghi ra thẻ TF (hoặc RKDevTool chế độ Maskrom cho máy eMMC liền) rồi cấp nguồn khởi động.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, tải lên trực tiếp tệp nén .img.gz ({upg_file}) để nâng cấp ngay mà không cần giải nén.",
    },
    "x86_64": {
        "badge": "UEFI / Legacy BIOS · Disk Image",
        "stock": "Mainboard đời mới bật UEFI chọn tệp squashfs-combined-efi.img.gz; Legacy BIOS / máy ảo SeaBIOS chọn squashfs-combined.img.gz. Dùng BalenaEtcher / Rufus (DD mode) ghi lên SSD/NVMe/USB, hoặc gunzip + 'qm importdisk' trên Proxmox VE / ESXi.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, tải trực tiếp tệp {upg_file} đúng chuẩn đang khởi động (UEFI hoặc BIOS).",
    },
    "openwrt_one": {
        "badge": "Công Tắc NOR / NAND · USB Recovery (.itb)",
        "stock": "OpenWrt One có công tắc vật lý NOR / NAND ở mặt sau: bình thường luôn gạt sang NAND để chạy hệ điều hành chính. Khi cài mới hoặc cứu hộ (unbrick), chép tệp {stock_file} vào USB định dạng FAT32 cắm cổng USB-A, gạt công tắc sang NOR, giữ nút User phía trước rồi cấp nguồn để máy tự nạp vào NAND, sau đó gạt lại về NAND và nạp {upg_file} trong LuCI nếu cần đồng bộ.",
        "upgrade": "Khi máy đang chạy ở chế độ NAND trên OpenWrt: vào LuCI → Hệ thống → Sao lưu / Nạp Firmware và chọn tệp {upg_file} (tắt Keep settings khi đổi 25.12 mt_wifi ↔ K6.18 mt76).",
    },
    "filogic_emmc_gpt": {
        "badge": "eMMC GPT + BL2/FIP → Recovery (.itb)",
        "stock": "Bo mạch Filogic eMMC cần ghi bảng phân vùng GPT (gpt.bin), BL2 Preloader (preloader.bin vào boot0) và U-Boot FIP (bl31-uboot.fip) chuẩn OpenWrt (mục 'Tệp cứu hộ / U-Boot'), sau đó khởi động tệp tạm {stock_file} vào OpenWrt RAM (http://192.168.1.1) rồi BẮT BUỘC vào LuCI nạp tiếp tệp {upg_file} để lưu cố định vào eMMC.",
        "upgrade": "Khi máy eMMC đã chạy OpenWrt chuẩn GPT: vào LuCI → Hệ thống → Sao lưu / Nạp Firmware và chọn tệp {upg_file} (tắt Keep settings khi đổi 25.12 mt_wifi ↔ K6.18 mt76).",
    },
    "nand_ubi_ssh": {
        "badge": "SSH / UART ubiformat (.ubi) → LuCI",
        "stock": "Tệp {stock_file} là ảnh UBI thô dành cho chip NAND — TUYỆT ĐỐI KHÔNG tải trực tiếp vào trang Web Update gốc của hãng! Hãy mở khóa SSH/Telnet hoặc kết nối UART U-Boot trên máy gốc để ghi bằng lệnh ubiformat (hoặc khởi động ảnh initramfs qua TFTP lên RAM trước); ngay khi vào được OpenWrt (http://192.168.1.1), vào LuCI nạp tệp {upg_file} để chuẩn hóa.",
        "upgrade": "Khi máy đã chạy OpenWrt / ImmortalWrt: vào LuCI → Hệ thống → Sao lưu / Nạp Firmware và chọn tệp {upg_file} (tắt Keep settings khi đổi nhánh Kernel hoặc Full-NSS).",
    },
    "generic_factory_sysupgrade": {
        "badge": "Factory (Lần đầu) → Sysupgrade (LuCI)",
        "stock": "Khi máy đang ở firmware gốc của hãng hoặc chế độ U-Boot/TFTP Recovery: sử dụng tệp Factory ({stock_file}) để cài đặt OpenWrt lần đầu.",
        "upgrade": "Khi máy đã chạy OpenWrt / ImmortalWrt: vào LuCI → Hệ thống → Sao lưu / Nạp Firmware và chọn tệp {upg_file}.",
    },
    "generic_initramfs_sysupgrade": {
        "badge": "Initramfs (Boot RAM) → Sysupgrade (LuCI)",
        "stock": "Từ U-Boot TFTP / Web Recovery: nạp tệp tạm {stock_file} để khởi động OpenWrt trên RAM (http://192.168.1.1). Ngay sau khi vào được LuCI, BẮT BUỘC nạp tiếp tệp {upg_file} để lưu vĩnh viễn vào bộ nhớ Flash.",
        "upgrade": "Khi máy đã chạy OpenWrt / ImmortalWrt: vào LuCI → Hệ thống → Sao lưu / Nạp Firmware và chọn tệp {upg_file}.",
    },
    "generic_sysupgrade_only": {
        "badge": "U-Boot Recovery / LuCI Sysupgrade",
        "stock": "Yêu cầu máy đã mở khóa U-Boot / Breed (hoặc boot qua tệp Initramfs ở bản Thuần): truy cập trang nạp U-Boot Web / TFTP hoặc SSH nạp tệp {upg_file}.",
        "upgrade": "Trong LuCI → Hệ thống → Sao lưu / Nạp Firmware, chọn tệp {upg_file} (bỏ tích Keep settings khi đổi nhánh Kernel hoặc driver Wi-Fi).",
    },
}

_WIRED_ONLY_PREFIXES = (
    "ubnt_edgerouter",
    "tplink_er605",
    "tplink_tl-r",
    "mikrotik_rb750",
    "mikrotik_rb760",
    "glinet_gl-mt2500",
    "jdcloud_re-cs-07",
    "jdcloud_re-cs-08",
    "smartrg_sdg-9000",
    "clx_s20m",
    "bananapi_bpi-r64",
    "teltonika_rutm11",
    "gnubee_gb-pc",
)

COUNTERPART_LAYOUT_WARNINGS: dict[str, str] = {
    "zte_mf269": "Bản phân vùng OpenWrt mở rộng cho ZTE MF269: CHỈ dùng cho máy đã chia lại bảng phân vùng MIBIB/UBI lớn — máy giữ nguyên bảng phân vùng gốc ZTE BẮT BUỘC chọn mã zte_mf269-stock (nạp nhầm sẽ lỗi boot)!",
    "zte_mf269-stock": "Bản '-stock' dành riêng cho ZTE MF269 giữ nguyên bảng phân vùng gốc nhà sản xuất — nếu máy đã mod mở rộng phân vùng UBI OpenWrt thì chọn mã zte_mf269!",
    "cudy_p5": "Bản Stock Dual-Slot cho Cudy P5 5G giữ U-Boot & bảng phân vùng gốc — nếu máy đã nạp U-BootMod mở rộng 128MB UBI đơn thì BẮT BUỘC chọn mã cudy_p5-ubootmod!",
    "xiaomi_cr8806": "Bản Stock Dual-RootFS cho Xiaomi CR8806 / CR8808 / CR8809 / Redmi AX3000 giữ phân vùng gốc — nếu máy đã nạp U-Boot mở gộp single-rootfs 120MB thì chọn mã xiaomi_redmi-ax3000-ubootmod!",
    "cmcc_xr30-emmc": "Bản dành riêng cho CMCC XR30 / RAX3000Z phiên bản chip nhớ eMMC (yêu cầu GPT + BL2/FIP eMMC) — TUYỆT ĐỐI KHÔNG nạp nhầm cho bản chip SPI-NAND (cmcc_xr30-nand)!",
    "cmcc_xr30-nand": "Bản dành riêng cho CMCC XR30 / RAX3000Z phiên bản chip nhớ SPI-NAND (U-Boot mod) — TUYỆT ĐỐI KHÔNG nạp nhầm cho bản eMMC (cmcc_xr30-emmc)!",
    "acer_predator-w6x-stock": "Bản '-stock' dành cho Acer Predator Connect W6x giữ U-Boot & phân vùng gốc — máy đã nạp U-Boot mở OpenWrt phải chọn mã acer_predator-w6x-ubootmod!",
    "cmcc_a10-stock": "Bản '-stock' dành cho CMCC A10 giữ U-Boot & phân vùng gốc — máy đã chuyển U-BootMod OpenWrt phải chọn mã cmcc_a10-ubootmod!",
    "zyxel_ex5601-t0-stock": "Bản '-stock' dành cho Zyxel EX5601-T0 giữ U-Boot & phân vùng gốc — máy đã nạp U-BootMod OpenWrt phải chọn mã zyxel_ex5601-t0-ubootmod!",
    "huasifei_wh3000-emmc": "Bản dành riêng cho Huasifei WH3000 dùng bộ nhớ eMMC (yêu cầu GPT + BL2/FIP chuẩn eMMC) — kiểm tra đúng biến thể WH3000 tiêu chuẩn vs WH3000 Pro trước khi nạp!",
    "huasifei_wh3000-pro-emmc": "Bản dành riêng cho Huasifei WH3000 Pro phiên bản chip nhớ eMMC — TUYỆT ĐỐI KHÔNG nạp nhầm cho bản chip SPI-NAND (huasifei_wh3000-pro-nand)!",
    "huasifei_wh3000-pro-nand": "Bản dành riêng cho Huasifei WH3000 Pro phiên bản chip nhớ SPI-NAND — TUYỆT ĐỐI KHÔNG nạp nhầm cho bản eMMC (huasifei_wh3000-pro-emmc)!",
    "sl_3000-emmc": "Bản dành riêng cho bo mạch SL-3000 dùng bộ nhớ eMMC (yêu cầu GPT + BL2/FIP eMMC) — không nạp nhầm với bản SPI-NAND (sl_3000)!",
    "unielec_u7981-01-emmc": "Bản dành riêng cho UniElec U7981-01 phiên bản eMMC — TUYỆT ĐỐI KHÔNG nạp nhầm với bản SPI-NAND (unielec_u7981-01-nand)!",
    "unielec_u7981-01-nand": "Bản Stock SPI-NAND cho UniElec U7981-01 — không nạp nhầm với bản eMMC (-emmc) hoặc bản đã thay U-BootMod (-nand-ubootmod)!",
}


def _short_file_hint(fname: str, pid: str = "") -> str:
    if pid:
        low_f = fname.lower()
        needle = f"-{pid.lower()}-"
        idx = low_f.find(needle)
        if idx >= 0 and idx + len(needle) < len(fname):
            return fname[idx + len(needle):]
    m = re.search(
        r"((?:initramfs|squashfs|ext4|sdcard|combined-efi|combined|factory|firmware|sysupgrade|recovery|hybrid-kit|kernel1|kernel|rootfs0|rootfs|preloader|bl31-uboot)[^/]*)$",
        fname,
    )
    return m.group(1) if m else fname


def build_flash_and_warnings(
    pid: str,
    vendor: str,
    families: set[str],
    builds: list[dict],
    groups_out: list[dict],
    dev_id: str = "",
    official_itb: bool = False,
    all_known_pids: set[str] | None = None,
) -> tuple[dict, list[str]]:
    by_type_all: dict[str, list[str]] = {}
    has_pw_build = False
    modem_rev_tag = ""
    for b in builds:
        g = groups_out[b["g"]] if 0 <= b["g"] < len(groups_out) else {}
        if bool(g.get("passwall")):
            has_pw_build = True
        mv = str(g.get("modem_version") or "").strip()
        if mv and not modem_rev_tag:
            m_rev = re.search(r"(r\d+)", mv)
            modem_rev_tag = m_rev.group(1) if m_rev else f"v{mv}"
        for fname, ftype, _fsize, _fsha, *_rest in b.get("f") or []:
            by_type_all.setdefault(ftype, []).append(fname)
    if not modem_rev_tag:
        modem_rev_tag = "r216"

    def pick_hint(
        *ftypes: str,
        prefer_itb: bool = False,
        prefer_initramfs_factory: bool = False,
        fallback: str = "squashfs-sysupgrade.bin",
    ) -> str:
        for ft in ftypes:
            arr = by_type_all.get(ft)
            if arr:
                ranked = sorted(
                    arr,
                    key=lambda fn: (
                        0 if (prefer_initramfs_factory and ft == "factory" and "initramfs" in fn.lower()) else 1,
                        0 if (prefer_itb and fn.lower().endswith(".itb")) else 1,
                        0 if "squashfs" in fn.lower() else 1,
                        0 if (not prefer_initramfs_factory and "initramfs" not in fn.lower()) else 1,
                        fn,
                    ),
                )
                return _short_file_hint(ranked[0], pid)
        return fallback

    low_pid = pid.lower()
    wants_itb = (
        official_itb
        or ("ubootmod" in low_pid)
        or low_pid.endswith("-ubi")
        or pid in ("viettel_nr3053", "viettel_32x6", "jdcloud_re-cp-03", "openwrt_one")
        or low_pid.startswith("bananapi_")
    )
    upg_hint = pick_hint("sysupgrade", "combined-efi", "combined", "factory", prefer_itb=wants_itb, fallback="squashfs-sysupgrade.bin")
    stock_hint = pick_hint(
        "factory",
        "sdcard",
        "initramfs",
        "recovery",
        "sysupgrade",
        "combined-efi",
        prefer_itb=wants_itb,
        prefer_initramfs_factory=True,
        fallback=upg_hint,
    )
    has_split_nand = (
        dev_id != "x86_64_generic"
        and any("kernel1" in fn.lower() for fn in by_type_all.get("kernel", []))
        and any("rootfs0" in fn.lower() for fn in by_type_all.get("rootfs", []))
    )
    if has_split_nand:
        k1 = next(fn for fn in by_type_all["kernel"] if "kernel1" in fn.lower())
        r0 = next(fn for fn in by_type_all["rootfs"] if "rootfs0" in fn.lower())
        stock_hint = f"{_short_file_hint(k1, pid)} + {_short_file_hint(r0, pid)}"

    if dev_id == "x86_64_generic" or any(low_pid.startswith(px) for px in _WIRED_ONLY_PREFIXES):
        is_wifi = 0
    elif "rockchip" in families or low_pid.startswith(("bananapi_bpi-r3", "bananapi_bpi-r4")):
        is_wifi = 2
    else:
        is_wifi = 1

    has_initramfs_factory = any("initramfs" in fn.lower() for fn in by_type_all.get("factory", []))
    has_real_factory = (not has_initramfs_factory) and any(
        "initramfs" not in fn.lower() for fn in by_type_all.get("factory", [])
    )
    has_any_initramfs = bool(by_type_all.get("initramfs") or by_type_all.get("recovery")) or has_initramfs_factory

    profile = "generic_sysupgrade_only"
    critical = ""

    if pid == "sdmc_mt3053":
        profile = "viettel_nr3053_stock"
        critical = "Bản dành cho Viettel NR3053 giữ U-Boot GỐC (Stock Layout): tệp factory.ubi là ảnh khởi động tạm trên RAM — sau khi lên LuCI BẮT BUỘC nạp tiếp sysupgrade.bin! TUYỆT ĐỐI KHÔNG flash chéo với Viettel 32X6 (viettel_32x6)!"
    elif pid == "viettel_nr3053":
        profile = "viettel_nr3053_ubootmod"
        critical = "Bản FIT (.itb) CHỈ dành cho máy Viettel NR3053 ĐÃ thay U-BootMod OpenWrt — máy U-Boot gốc dùng mã sdmc_mt3053; TUYỆT ĐỐI KHÔNG flash chéo với Viettel 32X6!"
    elif pid == "viettel_32x6":
        profile = "viettel_32x6"
        critical = "Dành riêng cho Viettel H32X6 (yêu cầu đã nạp U-BootMod mở của 32X6) — khác bảng phân vùng, RAM/NAND, PHY 2.5G & GPIO với NR3053, TUYỆT ĐỐI KHÔNG flash chéo FIP hay ROM giữa 2 máy!"
    elif pid == "viettel_vap-120wd":
        profile = "generic_factory_sysupgrade" if has_real_factory else "generic_initramfs_sysupgrade"
        critical = "Viettel vAP-120WD (NAND 128MB, RAM 128MB, MT7621) chỉ phát hành bản Thuần (No-PassWall) để bảo toàn RAM tránh OOM; cài lần đầu bằng tệp Factory, không nạp thẳng tệp sysupgrade-tar vào NAND thô."
    elif pid == "openwrt_one":
        profile = "openwrt_one"
        critical = "OpenWrt One có công tắc gạt vật lý NOR / NAND phía sau máy: sử dụng hằng ngày luôn để ở NAND; chỉ gạt sang NOR khi cứu hộ qua USB FAT32 + giữ nút User!"
    elif pid in ("cmcc_xr30-emmc", "huasifei_wh3000-emmc", "huasifei_wh3000-pro-emmc", "sl_3000-emmc", "unielec_u7981-01-emmc"):
        profile = "filogic_emmc_gpt"
        stock_hint = pick_hint("recovery", "initramfs", "factory", prefer_itb=True, fallback=upg_hint)
        critical = COUNTERPART_LAYOUT_WARNINGS.get(pid, "")
    elif "-mtkuboot" in low_pid or pid == "wirelesstag_zx7981pd":
        profile = "mtk_custom_uboot" if has_real_factory else "mtk_custom_uboot_initramfs"
        sw_extra = " (hợp nhất hỗ trợ cả 2 lô Switch MT7531 & AN8855 RD03 V2)" if low_pid.startswith("xiaomi_mi-router-ax3000t") else ""
        critical = f"Biến thể Custom MTK U-Boot{sw_extra} (~112MB UBI đơn): BẮT BUỘC máy đã nạp trước Hanwckf Custom MTK U-Boot! Trong U-Boot Web chỉ nạp tệp Factory UBI, TUYỆT ĐỐI KHÔNG nạp tệp sysupgrade.bin (dạng tar)!"
    elif "ubootmod" in low_pid or (low_pid.endswith("-ubi") and pid != "linksys_e8450-ubi"):
        profile = "xiaomi_filogic_ubootmod" if low_pid.startswith(("xiaomi_", "redmi_")) else "cpe_ubootmod"
        sw_extra = " (bản hợp nhất hỗ trợ cả 2 lô chip Switch MT7531 & AN8855 RD03 V2)" if low_pid.startswith("xiaomi_mi-router-ax3000t") else ""
        critical = f"Biến thể U-BootMod / UBI{sw_extra} (.itb): BẮT BUỘC máy đã nạp Preloader + U-Boot mở (bl31-uboot.fip) của OpenWrt — TUYỆT ĐỐI KHÔNG nạp trực tiếp trên U-Boot gốc của hãng!"
    elif pid in ("zbtlink_zbt-wg3526-16m", "zbtlink_zbt-wg3526-32m"):
        variant_mb = "16MB (chip W25Q128)" if pid.endswith("-16m") else "32MB (chip W25Q256)"
        profile = "zbt_spinor_breed"
        critical = f"Bản này dành riêng cho ZBT-WG3526 Flash SPI-NOR {variant_mb} — kiểm tra đúng mã chip Flash trên mạch (16M vs 32M) trước khi nạp qua Breed/U-Boot! Máy có sẵn khe Mini-PCIe USB + SIM 4G/5G cấp nguồn 3.3V."
    elif low_pid.startswith("zbtlink_") and "legacy-x86" in families:
        profile = "zbt_spinor_breed"
        if "-16m" in low_pid or "-32m" in low_pid:
            critical = "Kiểm tra đúng dung lượng chip Flash SPI-NOR (16MB vs 32MB) của bo mạch ZBT trước khi nạp qua Breed/U-Boot."
    elif pid == "zyxel_nr7101":
        profile = "zyxel_nr7101"
        critical = "Zyxel NR7101 (CPE 5G ngoài trời cấp nguồn PoE, MT7621 Dual-Slot): khởi động qua ảnh Recovery/Initramfs trước rồi nạp Sysupgrade trong LuCI."
    elif pid == "ruijie_rg-ma2820t":
        paired_b = next(
            (
                b for b in builds
                if any(f[1] == "factory" and "initramfs" not in str(f[0]).lower() for f in (b.get("f") or []))
                and any(f[1] == "sysupgrade" and "recovery" not in str(f[0]).lower() for f in (b.get("f") or []))
            ),
            None,
        )
        if paired_b is not None:
            fac_file = next(str(f[0]) for f in (paired_b.get("f") or []) if f[1] == "factory" and "initramfs" not in str(f[0]).lower())
            upg_file = next(str(f[0]) for f in (paired_b.get("f") or []) if f[1] == "sysupgrade" and "recovery" not in str(f[0]).lower())
            profile = "ruijie_rg_ma2820t_ready"
            stock_hint = _short_file_hint(fac_file, pid) or "web.bin"
            upg_hint = _short_file_hint(upg_file, pid) or "system.squashfs"
            critical = "Đã đóng gói sẵn 2 bản ROM .bin nạp trực tiếp (chuẩn 263 LEBs / 296 PEBs = 37 MiB): (1) *-squashfs-factory-web.bin nạp thẳng từ Web UI AP_RGOS 11.9(4) gốc; (2) *-mtd0-rootfs.bin (38,797,312 B) nạp thẳng phân vùng mtd0 qua CFE / ubiformat / mạch nạp. CHỈ nạp cho RG-MA2820(T) — TUYỆT ĐỐI KHÔNG nạp lên RG-MA2820B R5.2.9 và giữ nguyên phân vùng data MTD gốc."
        else:
            profile = "ruijie_rg_ma2820t_hybrid"
            stock_hint = pick_hint("kit", fallback="hybrid-kit.tar.gz")
            upg_hint = "rg-ma2820t-*-system.squashfs"
            critical = "Bản Hybrid Broadcom BCM6755 (googlesky/RG-MA2820-OpenWrt-Community): CHỈ dùng stock donor AP_RGOS 11.9(4) đúng của RG-MA2820(T) để repack — TUYỆT ĐỐI KHÔNG dùng firmware RG-MA2820B R5.2.9 (lệch kích thước filestruct). Nên boot thử RAM trước và giữ cáp UART 3.3V khi chuyển đổi lần đầu."
    elif pid == "econet_vgp-42x6v1":
        profile = "econet_vgp_42x6v1_gpon"
        stock_hint = pick_hint("initramfs", fallback="initramfs-kernel.bin")
        upg_hint = pick_hint("sysupgrade", fallback="squashfs-sysupgrade.bin")
        critical = "Phần cứng EN7523 + EN7571 là 2.5G GPON (ITU-T G.984) / EPON — KHÔNG phải 10G XG-PON. Mặc định Laser TX ở chế độ 'listen' (tắt phát quang an toàn), tự đọc hiệu chuẩn từ phân vùng bob (0x6f00000) của chính máy. TUYỆT ĐỐI KHÔNG xóa/ghi đè mtd0/mtd1/mtd2 (tclinux gốc)/mtd8/mtd9 và bob; chạy 'gpon-test' để kiểm tra thu quang trước khi cân nhắc bật mode 'on'."
    elif pid == "zlt_x28":
        profile = "zlt_x28_hybrid"
        stock_hint = pick_hint("kit", "factory", "sysupgrade", fallback="hybrid-kit.tar.gz")
        upg_hint = pick_hint("kit", "sysupgrade", fallback="hybrid-kit.tar.gz")
        critical = "5G CPE ZLT X28 / X28 PRO (MT6890): gói Hybrid Kit KHÔNG chứa modem blob độc quyền; bắt buộc sao lưu gốc và dùng x28-flasher để lắp ráp."
    elif pid == "oppo_ckb01" or (
        by_type_all.get("kernel")
        and not any(by_type_all.get(k) for k in ("sysupgrade", "factory", "kit", "sdcard", "combined", "combined-efi"))
    ):
        profile = "kernel_only_bringup"
        stock_hint = pick_hint("kernel", "initramfs", fallback="fit-uImage.itb")
        upg_hint = stock_hint
        critical = f"Hồ sơ {pid} đang ở giai đoạn Kernel FIT Bring-up thử nghiệm — chưa có ảnh sysupgrade ghi trực tiếp vào bộ nhớ Flash."
    elif pid == "linksys_e8450-ubi":
        profile = "linksys_e8450_ubi"
        critical = "Bản UBI (.itb) BẮT BUỘC máy Linksys E8450 / Belkin RT3200 đã chạy UBI Installer (>= v1.1.0) trước — KHÔNG nạp trực tiếp từ firmware gốc của hãng!"
    elif pid == "linksys_e8450":
        profile = "linksys_e8450_stock"
        critical = "Bản Stock MTD dành cho máy Linksys E8450 / Belkin RT3200 CHƯA chuyển UBI — nếu máy đã chạy UBI Installer, hãy chọn mã linksys_e8450-ubi."
    elif low_pid.startswith("linksys_"):
        if has_real_factory:
            profile = "linksys_dual_ab"
            critical = "Router Linksys chạy 2 phân vùng Dual-Boot (A/B): sau khi nạp Factory từ ROM gốc, hãy nạp thêm 1 lần Sysupgrade trong LuCI để đồng bộ cả 2 phân vùng, tránh tự quay về ROM gốc sau 3 lần mất điện."
        else:
            profile = "linksys_initramfs_ab"
            critical = "Máy Linksys này dùng Dual-Boot (A/B) nhưng chưa có tệp Factory cho Web UI hãng: cần khởi động Initramfs từ U-Boot TFTP trước, sau đó nạp Sysupgrade trong LuCI để ghi cố định."
    elif pid == "p2w_r619ac-128m":
        profile = "p2w_r619ac"
        critical = "Bắt buộc máy P&W R619AC (G-Dock) ĐÃ mod bảng phân vùng MIBIB 128MiB + U-Boot mở — máy NAND 64MB hoặc MIBIB gốc phải chọn mã p2w_r619ac-64m!"
    elif pid == "p2w_r619ac-64m":
        profile = "p2w_r619ac"
        critical = "Bản R619AC 64M (chỉ có bản Thuần No-PassWall để giữ trống /overlay) dành cho máy NAND 64MB hoặc chưa mở rộng MIBIB 128MiB."
    elif pid == "xiaomi_redmi-router-ax6s":
        profile = "xiaomi_mt7622_ax6s"
        critical = "Redmi AX6S / Xiaomi AX3200 (MT7622 NAND): cần mở Telnet/SSH (ssh_en=1, uart_en=1, boot_wait=on) trên ROM gốc để ghi tệp Factory vào phân vùng 'firmware' trước."
    elif pid == "xiaomi_mi-router-3g":
        profile = "xiaomi_mt7621_nand"
        critical = "Dành riêng cho Xiaomi Mi Router 3G v1 (NAND 128MB, CÓ cổng USB 3.0 xanh) — KHÁC hoàn toàn Mi Router 3G v2 (SPI-NOR 16MB, không có cổng USB), tuyệt đối không nạp nhầm!"
    elif pid == "xiaomi_mi-router-3g-v2":
        profile = "xiaomi_mt7621_nor"
        critical = "Dành riêng cho Xiaomi Mi Router 3G v2 (SPI-NOR 16MB, KHÔNG có cổng USB) — không dùng cho bản 3G v1 có cổng USB 3.0!"
    elif pid in ("xiaomi_mi-router-4", "xiaomi_mi-router-ac2100", "xiaomi_redmi-router-ac2100"):
        profile = "xiaomi_mt7621_nand"
    elif pid in ("xiaomi_mi-router-3-pro", "xiaomi_mi-router-cr6606", "xiaomi_mi-router-cr6608", "xiaomi_mi-router-cr6609", "xiaomi_mi-router-cr660x"):
        profile = "xiaomi_mt7621_single_nand"
    elif low_pid.startswith("xiaomi_mi-router-4a"):
        profile = "xiaomi_mt7621_nor"
        critical = "Kiểm tra kỹ nhãn đáy máy Xiaomi 4A Gigabit v1 vs v2 (khác layout SPI-NOR) trước khi nạp!"
    elif pid == "redmi_ax5-jdcloud":
        profile = "jdcloud_emmc_uboot"
        critical = "Bản dành cho máy Redmi AX5 đã độ eMMC & U-Boot kiểu JDCloud — không nạp trên máy Redmi AX5 NAND nguyên bản!"
    elif low_pid.startswith(("xiaomi_be", "xiaomi_redmi-be")):
        profile = "xiaomi_wifi7_ubi"
        if pid in ("xiaomi_be7000", "xiaomi_be7000-pro"):
            critical = "Xiaomi BE7000 / BE7000 Pro chỉ phát hành bản Thuần (No-PassWall) do giới hạn phân vùng gốc SMEM 40 MiB; luôn ubiformat vào phân vùng rootfs KHÔNG hoạt động."
        else:
            critical = "Kiểm tra đúng phân vùng rootfs dự phòng qua 'nvram get flag_boot_rootfs' trước khi chạy ubiformat để tránh ghi đè phân vùng đang chạy."
    elif (
        pid in ("xiaomi_ax1800", "redmi_ax5", "xiaomi_ax3600", "xiaomi_ax6000", "xiaomi_ax9000", "redmi_ax6", "xiaomi_redmi-ax5400")
        or (low_pid.endswith("-stock") and low_pid.startswith(("xiaomi_ax", "redmi_ax")))
    ):
        profile = "xiaomi_ipq_dual_mtd"
        if low_pid.endswith("-stock"):
            if has_pw_build:
                critical = "Bản '-stock' dành cho máy giữ bảng phân vùng gốc chia đôi của Xiaomi; máy đã mở rộng gộp UBI lớn dùng mã không có hậu tố -stock."
            else:
                critical = "Bản '-stock' dành cho bảng phân vùng gốc chia đôi (~33MB/slot, chỉ có bản Thuần); máy đã mở rộng gộp UBI lớn dùng mã không có hậu tố -stock."
        elif pid in ("xiaomi_ax3600", "xiaomi_ax9000", "redmi_ax6"):
            critical = "Bản UBI mở rộng: kiểm tra máy đã dùng bảng phân vùng UBI lớn hay phân vùng gốc chia đôi (-stock), và kiểm tra 'flag_boot_rootfs' trước khi ubiformat!"
        else:
            critical = "Máy dùng Dual-UBI (rootfs / rootfs_1): kiểm tra 'nvram get flag_boot_rootfs' để ubiformat đúng phân vùng phụ, tuyệt đối không ghi đè phân vùng đang chạy."
    elif pid == "xiaomi_mi-router-ax3000t-v2":
        profile = "xiaomi_ipq_dual_mtd"
        critical = "Dành riêng cho Xiaomi AX3000T v2 chạy chip Qualcomm IPQ5018 (Dual-UBI) — KHÁC hoàn toàn AX3000T v1 MediaTek Filogic MT7981B (xiaomi_mi-router-ax3000t), tuyệt đối không flash chéo!"
    elif low_pid.startswith("xiaomi_mi-router-ax3000t"):
        profile = "xiaomi_filogic_stock"
        critical = "Bản Stock U-Boot gốc Xiaomi AX3000T hợp nhất (MediaTek MT7981B): tự động nhận diện và hỗ trợ CẢ 2 lô phần cứng chip Switch MT7531 lẫn AN8855 (RD03 V2)! Máy đã thay U-Boot mở phải chọn đúng mã -ubootmod hoặc -mtkuboot (lưu ý: bản AX3000T v2 chạy chip Qualcomm IPQ5018 là phần cứng khác)."
    elif low_pid.startswith(("xiaomi_", "redmi_")) and ("filogic-wed" in families or "filogic-k618" in families):
        profile = "xiaomi_filogic_stock"
        if "-stock" in low_pid:
            critical = "Bản Stock dành cho máy giữ U-Boot & phân vùng gốc Xiaomi (chưa chuyển U-BootMod / MTK U-Boot)."
    elif low_pid.startswith(("wirelesstag_zx7981pd", "cudy_tr3000", "qihoo_360t7", "openfi_", "huasifei_wh3000")):
        if low_pid.endswith("-stock"):
            profile = "cpe_stock" if has_real_factory else "generic_initramfs_sysupgrade"
            critical = "Bản '-stock' dành cho máy giữ nguyên U-Boot & bảng phân vùng gốc nhà sản xuất."
        elif has_real_factory:
            profile = "generic_factory_sysupgrade"
        elif has_any_initramfs:
            profile = "generic_initramfs_sysupgrade"
        else:
            profile = "generic_sysupgrade_only"
    elif low_pid.startswith("asus_"):
        profile = "asus_restoration"
    elif pid == "jdcloud_re-cp-03":
        profile = "jdcloud_filogic_emmc"
        critical = "JDCloud RE-CP-03 (Filogic MT7986 eMMC) cần mở khóa U-Boot trước khi khởi động Initramfs và nạp Sysupgrade vào eMMC."
    elif low_pid.startswith("jdcloud_"):
        profile = "jdcloud_emmc_uboot"
        critical = "Router JDCloud dùng eMMC cần mở khóa U-Boot trước khi nạp lần đầu (vào U-Boot Web 192.168.1.1 bằng cách giữ nút Joy/Reset khi cắm nguồn)."
    elif low_pid.startswith("glinet_"):
        if has_real_factory:
            profile = "glinet_factory_uboot"
        elif any("initramfs" in fn.lower() for fn in by_type_all.get("factory", [])):
            profile = "glinet_initramfs_uboot"
        else:
            profile = "glinet_direct_sysupgrade"
    elif low_pid.startswith("bananapi_"):
        if "sdcard" in by_type_all:
            profile = "bananapi_sdcard"
        else:
            profile = "bananapi_initramfs"
            stock_hint = pick_hint("initramfs", "recovery", "factory", prefer_itb=True, fallback=upg_hint)
        critical = "Kiểm tra đúng vị trí gạt công tắc DIP Boot Switch (SD / SPI-NAND / eMMC) trên bo mạch Banana Pi trước khi cấp nguồn và nạp firmware."
    elif low_pid.startswith("ubnt_edgerouter"):
        profile = "ubnt_edgerouter"
    elif low_pid.startswith("ubnt_unifi"):
        profile = "ubnt_unifi_tftp" if has_real_factory else "ubnt_unifi_ssh"
    elif "rockchip" in families:
        profile = "rockchip_sbc"
    elif dev_id == "x86_64_generic":
        profile = "x86_64"
    elif has_real_factory:
        profile = "generic_factory_sysupgrade"
    elif has_any_initramfs:
        profile = "generic_initramfs_sysupgrade"
    else:
        profile = "generic_sysupgrade_only"

    # Upgrade raw .ubi NAND stock boards (e.g. DL-WRX36, AW1000, MF269*, WAX214/218/620/630, RUTX50...) to dedicated SSH/UART ubiformat guide
    if profile in ("generic_factory_sysupgrade", "generic_initramfs_sysupgrade") and stock_hint.lower().endswith(".ubi"):
        profile = "nand_ubi_ssh"

    # Apply explicit & counterpart anti-brick layout warnings for Stock / NAND / eMMC pairs standing next to -ubootmod / -ubi / -mtkuboot variants
    if not critical and pid in COUNTERPART_LAYOUT_WARNINGS:
        critical = COUNTERPART_LAYOUT_WARNINGS[pid]
    if not critical and all_known_pids:
        alt_variants = [
            cand
            for suf in ("-ubootmod", "-ubi", "-mtkuboot", "-112m")
            for cand in (f"{pid}{suf}",)
            if cand in all_known_pids
        ]
        if not alt_variants and pid.endswith("-nand") and f"{pid[:-5]}-emmc" in all_known_pids:
            alt_variants.append(f"{pid[:-5]}-emmc")
        if alt_variants:
            alts_str = " / ".join(alt_variants)
            critical = (
                f"Bản Stock U-Boot / bảng phân vùng gốc nhà sản xuất cho {pid}: "
                f"CHỈ nạp trên máy giữ U-Boot gốc — nếu máy đã nạp U-Boot mở / chuyển layout UBI OpenWrt thì BẮT BUỘC chọn mã {alts_str}!"
            )

    # Universal alignment guard:
    # 1) Never leave a volatile initramfs/recovery {stock_file} on a profile that omits the mandatory {upg_file} follow-up!
    tpl_stock = FLASH_PROFILES[profile]["stock"]
    if "{stock_file}" in tpl_stock and ("initramfs" in stock_hint.lower() or "recovery" in stock_hint.lower()):
        if "{upg_file}" not in tpl_stock:
            profile = "generic_initramfs_sysupgrade"
            tpl_stock = FLASH_PROFILES[profile]["stock"]
    # 2) Ensure Step-1 file pill (flash.s) always matches the file actually referenced in Step-1 instructions!
    if profile == "x86_64":
        stock_hint = "squashfs-combined-efi.img.gz / squashfs-combined.img.gz"
    elif "{stock_file}" not in tpl_stock:
        stock_hint = upg_hint

    clean_only_stock = False
    if has_pw_build and "{stock_file}" in FLASH_PROFILES[profile]["stock"]:
        stock_parts = [p.strip().lower() for p in stock_hint.split("+") if p.strip()]
        if stock_parts:
            has_stock_in_clean = False
            has_stock_in_pw = False
            for b in builds:
                g = groups_out[b["g"]] if 0 <= b["g"] < len(groups_out) else {}
                b_fnames = [str(f[0]).lower() for f in (b.get("f") or [])]
                if all(any(fn.endswith(sp) for fn in b_fnames) for sp in stock_parts):
                    if bool(g.get("passwall")):
                        has_stock_in_pw = True
                    else:
                        has_stock_in_clean = True
            if has_stock_in_clean and not has_stock_in_pw:
                clean_only_stock = True

    w: list[str] = []
    if "filogic-wed" in families and "filogic-k618" in families:
        w.append("KHÔNG tích 'Keep settings' khi chuyển qua lại giữa bản 25.12 (mt_wifi + HNAT/WED, K6.12) và bản SNAPSHOT (mt76 + PPE, K6.18).")
    elif "qualcomm-nss" in families:
        w.append("KHÔNG tích 'Keep settings' khi chuyển giữa bản thường (Non-NSS) và bản tăng tốc phần cứng Full-NSS 12.5.")
    elif "wifi7" in families:
        w.append("KHÔNG tích 'Keep settings' khi chuyển từ firmware gốc sang bản QualcommBE Wi-Fi 7 (K6.18 PPE).")

    pcie_families = {"wifi7", "filogic-wed", "qualcomm-nss", "qualcomm-k618", "filogic-k618", "rockchip"}
    if (families & pcie_families) or dev_id == "x86_64_generic":
        w.append(
            f"Trình quay số DoanDuy {modem_rev_tag} (tự nhận diện lsusb): Hỗ trợ USB 4G/5G (MBIM/XMM/DHCP/ModemManager/QMI) + M.2 PCIe (Qualcomm MHI, MediaTek T7xx FM350 & Intel IOSM L860-GL)."
        )
    elif "legacy-x86" in families:
        w.append(
            f"Trình quay số DoanDuy {modem_rev_tag} (tự nhận diện lsusb): Hỗ trợ USB 4G/5G (MBIM/XMM/DHCP/ModemManager/QMI; lược bỏ kmod M.2 PCIe để bảo toàn Flash/RAM)."
        )

    note = ""
    if clean_only_stock and "{stock_file}" in FLASH_PROFILES[profile]["stock"]:
        note = "Tệp nạp lần đầu (Factory / Initramfs / SDCard) được đính kèm ở bản Thuần (No-PassWall); sau khi máy đã lên OpenWrt, bạn có thể nâng cấp sang bản PassWall 2 trực tiếp bằng tệp Sysupgrade."

    flash_obj: dict = {
        "p": profile,
        "s": stock_hint,
        "u": upg_hint,
        "w": is_wifi,
    }
    if critical:
        flash_obj["c"] = critical
    if note:
        flash_obj["n"] = note
    return flash_obj, w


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
        if tag in ("ota-manifest", "app-manifest", "toolchain-cache") or tag.startswith("ib-"):
            continue
        m = TAG_RE.fullmatch(tag)
        if not m:
            continue
        gkey = m.group(1)
        grouped.setdefault(gkey, []).append(rel)
    for gkey in grouped:
        grouped[gkey].sort(key=release_rank, reverse=True)
    return grouped


def _is_firmware_asset_name(name: str) -> bool:
    low = str(name or "").lower()
    if not low or ORPHAN_RAM_BL2_RE.search(low):
        return False
    return low.endswith((".bin", ".itb", ".ubi", ".img.gz", ".lz", ".uimage", ".chk", ".trx", "-hybrid-kit.tar.gz", ".squashfs"))


def _compute_release_baseline(counts: list[int]) -> int:
    """Estimate automated crawler/mirror baseline downloads per asset in a release."""
    clean = [max(0, int(c)) for c in counts]
    if not clean:
        return 0
    if len(clean) >= 4:
        freq = Counter(clean)
        # Most frequent count; break ties toward the smaller count so real downloads are never over-subtracted
        return min(freq.items(), key=lambda kv: (-kv[1], kv[0]))[0]
    return min(clean)


def _fetch_download_ledger(repo: str) -> dict:
    empty = {"v": 1, "updated_at": "", "tags": {}, "archived_totals": {}, "custom_stems": {}}
    url = f"https://github.com/{repo}/releases/download/ota-manifest/{REAL_DL_LEDGER_NAME}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Duydoan-Portal-Builder/4", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = json.loads(r.read().decode("utf-8", errors="replace"))
        if not isinstance(raw, dict):
            return empty
        tags_clean: dict[str, dict[str, int]] = {}
        for t, dm in (raw.get("tags") or {}).items():
            if isinstance(dm, dict):
                sub = {str(k): max(0, int(v)) for k, v in dm.items() if int(v or 0) > 0}
                if sub:
                    tags_clean[str(t)] = sub
        arch_clean = {
            str(k): max(0, int(v))
            for k, v in (raw.get("archived_totals") or {}).items()
            if int(v or 0) > 0
        }
        custom_clean: dict[str, dict] = {}
        for stem, ent in (raw.get("custom_stems") or {}).items():
            if isinstance(ent, dict) and ent.get("dev") and int(ent.get("dl") or 0) > 0:
                custom_clean[str(stem)] = {"dev": str(ent["dev"]), "dl": max(0, int(ent["dl"]))}
        return {
            "v": 1,
            "updated_at": str(raw.get("updated_at") or ""),
            "tags": tags_clean,
            "archived_totals": arch_clean,
            "custom_stems": custom_clean,
        }
    except Exception:
        return empty


def _fetch_relay_device_hits() -> dict[str, int]:
    try:
        req = urllib.request.Request(RELAY_STATS_URL, headers={"User-Agent": "Duydoan-Portal-Builder/4", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read().decode("utf-8", errors="replace"))
        if not isinstance(d, dict) or not d.get("ok"):
            return {}
        return {
            str(k): max(0, int(v))
            for k, v in (d.get("device_hits") or {}).items()
            if k and int(v or 0) > 0
        }
    except Exception:
        return {}


def _custom_asset_stem(name: str) -> str:
    s = str(name or "")
    for suf in (
        "-squashfs-sysupgrade.bin", "-squashfs-sysupgrade.itb", "-squashfs-sysupgrade.img.gz",
        "-sysupgrade.bin", "-sysupgrade.itb", "-sysupgrade.img.gz",
        "-squashfs-combined-efi.img.gz", "-squashfs-combined.img.gz",
        "-combined-efi.img.gz", "-combined.img.gz",
        "-squashfs-factory.bin", "-squashfs-factory.ubi", "-squashfs-factory-web.bin", "-mtd0-rootfs.bin", "-factory.bin", "-factory.ubi",
        "-initramfs-kernel.bin", "-initramfs-kernel.lz", "-initramfs.itb", "-initramfs.bin", "-initramfs.uimage",
        "-hybrid-kit.tar.gz", "-system.squashfs", "-recovery.squashfs",
        ".bin", ".itb", ".ubi", ".img.gz", ".lz", ".uimage", ".chk", ".trx",
    ):
        if s.lower().endswith(suf):
            s = s[:-len(suf)]
            break
    return re.sub(r"-(?:squashfs-)?(?:sysupgrade|combined-efi|combined|factory|initramfs(?:-kernel)?)$", "", s, flags=re.I)


def _fetch_custom_rom_stems(devices_map: dict[str, dict]) -> dict[str, tuple[str, int]]:
    """Fetch real human downloads from Duydoan-LuCI-Catalog custom-roms, deduped per build stem."""
    if not devices_map:
        return {}
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Duydoan-Portal-Builder/4"}
    tok = os.environ.get("GH_TOKEN", "").strip()
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{CUSTOM_ROMS_REPO}/releases/tags/custom-roms",
            headers=headers,
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            rel = json.loads(r.read().decode("utf-8", errors="replace"))
    except Exception:
        return {}

    pid_to_dev: dict[str, str] = {}
    for dev_key, d in devices_map.items():
        pid_to_dev[dev_key.lower()] = dev_key
        pid_to_dev[str(d.get("pid") or "").lower()] = dev_key
    # Known custom-builder profile aliases
    if "sdmc_mt3053" in devices_map:
        pid_to_dev.setdefault("viettel_nr3053", "sdmc_mt3053")
    for dk in devices_map:
        if dk.endswith("_zx7981pd") or dk == "wirelesstag_zx7981pd":
            pid_to_dev.setdefault("zx7981pd", dk)
    if "x86_64_generic" in devices_map:
        pid_to_dev["generic"] = "x86_64_generic"
    sorted_keys = sorted((k for k in pid_to_dev if len(k) >= 4), key=len, reverse=True)

    stem_best: dict[str, tuple[str, int]] = {}
    for a in (rel.get("assets") or []):
        name = str(a.get("name") or "")
        dl = max(0, int(a.get("download_count") or 0))
        if dl <= 0 or not _is_firmware_asset_name(name):
            continue
        low = name.lower()
        matched_dev = ""
        for cand in sorted_keys:
            if f"-{cand}-" in low or low.startswith(f"doanduy-custom-{cand}-") or low.startswith(f"doanduy-{cand}-"):
                matched_dev = pid_to_dev[cand]
                break
        if not matched_dev:
            continue
        stem = _custom_asset_stem(name)
        prev = stem_best.get(stem)
        if not prev or dl > prev[1]:
            stem_best[stem] = (matched_dev, dl)
    return stem_best


def _upload_download_ledger(repo: str, ledger: dict) -> None:
    if not isinstance(ledger, dict):
        return
    try:
        with tempfile.TemporaryDirectory(prefix="dd_dl_ledger_") as td:
            p = Path(td) / REAL_DL_LEDGER_NAME
            p.write_text(json.dumps(ledger, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
            res = subprocess.run(
                ["gh", "release", "upload", "ota-manifest", str(p), "--clobber", "--repo", repo],
                capture_output=True,
                text=True,
                timeout=45,
            )
            if res.returncode == 0:
                print(
                    f">> Updated ota-manifest/{REAL_DL_LEDGER_NAME} "
                    f"(active_tags={len(ledger.get('tags') or {})}, archived_devs={len(ledger.get('archived_totals') or {})}, custom_stems={len(ledger.get('custom_stems') or {})}).",
                    flush=True,
                )
            else:
                print(f">> [WARN] Could not upload {REAL_DL_LEDGER_NAME}: {res.stderr.strip()[:200]}", flush=True)
    except Exception as exc:
        print(f">> [WARN] Ledger upload skipped ({exc})", flush=True)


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

    ledger = _fetch_download_ledger(repo)
    relay_hits = _fetch_relay_device_hits()
    active_tag_dev_counts: dict[str, dict[str, int]] = {}
    all_active_tags: set[str] = set()

    groups_out: list[dict] = []
    devices_map: dict[str, dict] = {}
    total_files = 0
    local_soc_map = scan_local_target_socs(".")

    for g_idx, gkey in enumerate(ordered_keys):
        info = fetched[gkey]
        rel = info["rel"]
        rb = info["rollback_rel"]
        spec = canonical_group_spec(gkey)
        tag = str(rel.get("tag_name") or "")
        rb_tag = str(rb.get("tag_name") or "") if rb else ""
        if tag:
            all_active_tags.add(tag)
        if rb_tag:
            all_active_tags.add(rb_tag)
        tm = TAG_RE.fullmatch(tag)
        build_date = tm.group(2) if tm else ""
        assets_by_name = {
            k: v for k, v in info["assets_by_name"].items() if not ORPHAN_RAM_BL2_RE.search(k)
        }
        rb_dl_by_name = {
            str(a["name"]): max(0, int(a.get("download_count") or 0))
            for a in ((rb or {}).get("assets") or [])
            if isinstance(a, dict) and a.get("name")
        }
        # Denoise automated crawler/mirror baseline per release (current & rollback independently)
        cur_base = _compute_release_baseline([
            max(0, int(a.get("download_count") or 0))
            for aname, a in assets_by_name.items()
            if _is_firmware_asset_name(aname)
        ])
        rb_base = _compute_release_baseline([
            cnt for aname, cnt in rb_dl_by_name.items() if _is_firmware_asset_name(aname)
        ]) if rb_dl_by_name else 0

        sha_map = info["sha_map"]
        pdata = info["profiles_data"]
        profiles = pdata.get("profiles") or {}
        pdata_target = str(pdata.get("target") or "").strip()
        # hermes_rom_lab_verifier.py (--smoke-only) repeatedly downloads sorted(profiles.keys())[0]'s primary image
        first_pid = sorted(profiles.keys())[0] if profiles else ""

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
            "rollback_tag": rb_tag,
            "rollback_url": f"https://github.com/{repo}/releases/tag/{rb_tag}" if rb_tag else "",
            "rollback_date": (TAG_RE.fullmatch(rb_tag).group(2) if (rb_tag and TAG_RE.fullmatch(rb_tag)) else ""),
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
            raw_images = [im for im in (pinfo.get("images") or []) if isinstance(im, dict)]
            official_sysupgrade_itb = any(
                classify_file(str(im.get("name") or ""), str(im.get("type") or "")) == "sysupgrade"
                and str(im.get("name") or "").lower().endswith(".itb")
                for im in raw_images
            )
            official_sysupgrade_bin = any(
                classify_file(str(im.get("name") or ""), str(im.get("type") or "")) == "sysupgrade"
                and str(im.get("name") or "").lower().endswith(".bin")
                for im in raw_images
            )
            files_list: list[list] = []
            seen_names: set[str] = set()
            dev_cur_peak = 0
            dev_rb_peak = 0

            def _denoised_file_dl(fname_: str, ftype_: str, raw_cur_: int) -> int:
                nonlocal dev_cur_peak, dev_rb_peak
                is_ci_smoke = (pid == first_pid and ftype_ in CI_PRIMARY_IMAGE_TYPES)
                c_net = 0 if is_ci_smoke else max(0, max(0, int(raw_cur_)) - cur_base)
                r_raw = rb_dl_by_name.get(fname_, 0)
                r_net = 0 if (is_ci_smoke or not rb_dl_by_name) else max(0, r_raw - rb_base)
                if c_net > dev_cur_peak:
                    dev_cur_peak = c_net
                if r_net > dev_rb_peak:
                    dev_rb_peak = r_net
                return c_net + r_net

            for im in raw_images:
                fname = str(im.get("name") or "").strip()
                if (
                    not fname
                    or fname.lower().endswith((".manifest", ".buildinfo", ".json"))
                    or ORPHAN_RAM_BL2_RE.search(fname)
                    or fname not in assets_by_name
                    or fname in seen_names
                ):
                    continue
                seen_names.add(fname)
                ftype = classify_file(fname, str(im.get("type") or ""))
                fsize = int(assets_by_name[fname].get("size") or 0)
                fsha = sha_map.get(fname) or str(im.get("sha256") or "").lower()
                fdl = _denoised_file_dl(fname, ftype, int(assets_by_name[fname].get("download_count") or 0))
                files_list.append([fname, ftype, fsize, fsha, fdl])

            img_prefix = str(pinfo.get("image_prefix") or "").strip()
            if img_prefix:
                match_prefix = img_prefix + "-"
                for aname, aobj in sorted(assets_by_name.items()):
                    if (
                        aname in seen_names
                        or aname.lower().endswith((".manifest", ".buildinfo", ".json"))
                        or ORPHAN_RAM_BL2_RE.search(aname)
                        or not aname.startswith(match_prefix)
                        or (
                            official_sysupgrade_itb
                            and not official_sysupgrade_bin
                            and aname.lower().endswith("-sysupgrade.bin")
                        )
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
                    fdl = _denoised_file_dl(aname, ftype, int(aobj.get("download_count") or 0))
                    files_list.append([aname, ftype, fsize, fsha, fdl])

            if not files_list:
                continue

            if tag and dev_cur_peak > 0:
                tmap = active_tag_dev_counts.setdefault(tag, {})
                tmap[dev_key] = max(tmap.get(dev_key, 0), dev_cur_peak)
            if rb_tag and dev_rb_peak > 0:
                tmap = active_tag_dev_counts.setdefault(rb_tag, {})
                tmap[dev_key] = max(tmap.get(dev_key, 0), dev_rb_peak)

            files_list.sort(
                key=lambda f: (
                    FILE_TYPE_PRIORITY.get(f[1], 99),
                    0 if "squashfs" in f[0].lower() else 1,
                    f[0],
                )
            )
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
                    "targets": set(),
                    "group_keys": set(),
                    "prefer_itb": False,
                    "dl": 0,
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

            if pdata_target:
                devices_map[dev_key]["targets"].add(pdata_target)
            devices_map[dev_key]["group_keys"].add(gkey)
            if official_sysupgrade_itb and not official_sysupgrade_bin:
                devices_map[dev_key]["prefer_itb"] = True
            devices_map[dev_key]["families"].add(spec["family"])
            devices_map[dev_key]["builds"].append({
                "g": g_idx,
                "f": files_list,
            })

        groups_out[-1]["firmware_count"] = len(group_fw_files)

    # Update persistent real-user download ledger monotonically (preserves history across Auto-Clean rotations)
    ledger_tags = ledger.setdefault("tags", {})
    ledger_arch = ledger.setdefault("archived_totals", {})
    ledger_custom = ledger.setdefault("custom_stems", {})
    for t, dev_counts in active_tag_dev_counts.items():
        slot = ledger_tags.setdefault(t, {})
        for dk, cnt in dev_counts.items():
            if cnt > int(slot.get(dk) or 0):
                slot[dk] = cnt
    # Fold purged releases into archived_totals only when a healthy full set of releases is visible
    if len(grouped) >= 10:
        for old_tag in list(ledger_tags.keys()):
            if old_tag not in all_active_tags:
                for dk, cnt in (ledger_tags.pop(old_tag) or {}).items():
                    if int(cnt or 0) > 0:
                        ledger_arch[dk] = int(ledger_arch.get(dk) or 0) + int(cnt)
    # Merge denoised real downloads from Custom LuCI ROMs (1 build stem = 1 user max)
    for stem, (dk, cnt) in _fetch_custom_rom_stems(devices_map).items():
        prev = ledger_custom.get(stem)
        prev_cnt = int(prev.get("dl") or 0) if isinstance(prev, dict) else 0
        if cnt > prev_cnt:
            ledger_custom[stem] = {"dev": dk, "dl": cnt}
    ledger["updated_at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    fetched["_dl_ledger"] = ledger

    # Aggregate denoised persistent GitHub real-user count per device
    gh_real_by_dev: Counter = Counter()
    for dk, cnt in ledger_arch.items():
        if int(cnt or 0) > 0:
            gh_real_by_dev[dk] += int(cnt)
    for tmap in ledger_tags.values():
        for dk, cnt in (tmap or {}).items():
            if int(cnt or 0) > 0:
                gh_real_by_dev[dk] += int(cnt)
    for ent in ledger_custom.values():
        if isinstance(ent, dict) and ent.get("dev") and int(ent.get("dl") or 0) > 0:
            gh_real_by_dev[str(ent["dev"])] += int(ent["dl"])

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

    all_known_pids = {d["pid"] for d in devices_map.values()}
    devices_out: list[dict] = []
    for dev_key in sorted(
        devices_map.keys(),
        key=lambda k: (natural_sort_key(devices_map[k]["name"]), natural_sort_key(devices_map[k]["id"])),
    ):
        d = devices_map[dev_key]
        # Suppress duplicate K6.18 mainline builds per (device, passwall) only when real SDK HNAT/NSS files exist
        sdk_filogic_pw = {
            bool(groups_out[b["g"]]["passwall"])
            for b in d["builds"]
            if groups_out[b["g"]]["family"] == "filogic-wed" and b.get("f")
        }
        sdk_nss_pw = {
            bool(groups_out[b["g"]]["passwall"])
            for b in d["builds"]
            if groups_out[b["g"]]["family"] == "qualcomm-nss" and b.get("f")
        }
        if sdk_filogic_pw or sdk_nss_pw:
            kept = []
            for b in d["builds"]:
                grp = groups_out[b["g"]]
                bfam = grp["family"]
                bpw = bool(grp["passwall"])
                if bfam == "filogic-k618" and bpw in sdk_filogic_pw:
                    continue
                if bfam == "qualcomm-k618" and bpw in sdk_nss_pw:
                    continue
                kept.append(b)
            if kept:
                d["builds"] = kept
                d["families"] = {groups_out[b["g"]]["family"] for b in kept}
        fams = sorted(d["families"])
        d["builds"].sort(key=lambda b: b["g"])
        soc_str = resolve_device_soc(
            d["pid"],
            d["id"],
            d["targets"],
            d["group_keys"],
            d["supported"],
            d["titles"],
            local_soc_map,
        )
        flash_obj, warn_list = build_flash_and_warnings(
            d["pid"],
            d["vendor"],
            d["families"],
            d["builds"],
            groups_out,
            d["id"],
            official_itb=bool(d.get("prefer_itb")),
            all_known_pids=all_known_pids,
        )
        pdl = int(relay_hits.get(d["id"]) or 0)
        if d["pid"] and d["pid"] != d["id"]:
            pdl += int(relay_hits.get(d["pid"]) or 0)
        devices_out.append({
            "id": d["id"],
            "pid": d["pid"],
            "name": d["name"],
            "titles": d["titles"],
            "vendor": d["vendor"],
            "soc": soc_str,
            "supported": d["supported"],
            "aliases": d["aliases"],
            "families": fams,
            "flash": flash_obj,
            "warnings": warn_list,
            "dl": int(gh_real_by_dev.get(d["id"], 0)),
            "pdl": pdl,
            "builds": d["builds"],
        })

    return {
        "v": 5,
        "repo": repo,
        "portal_url": PORTAL_URL,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "expected_groups": len(GROUP_SPECS),
        "rebuilding": len(groups_out) < len(GROUP_SPECS),
        "flash_profiles": FLASH_PROFILES,
        "stats": {
            "devices": len(devices_out),
            "groups": len(groups_out),
            "variants": sum(len(d["builds"]) for d in devices_out),
            "files": sum(len(b["f"]) for d in devices_out for b in d["builds"]),
            "downloads": sum(max(int(d.get("dl") or 0), int(d.get("pdl") or 0)) for d in devices_out),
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

        raw_imgs = [im for im in (pinfo.get("images") or []) if isinstance(im, dict)]
        off_itb = any(
            classify_file(str(im.get("name") or ""), str(im.get("type") or "")) == "sysupgrade"
            and str(im.get("name") or "").lower().endswith(".itb")
            for im in raw_imgs
        )
        off_bin = any(
            classify_file(str(im.get("name") or ""), str(im.get("type") or "")) == "sysupgrade"
            and str(im.get("name") or "").lower().endswith(".bin")
            for im in raw_imgs
        )
        seen_f: set[str] = set()
        dl_items: list[tuple[str, str, str]] = []
        for im in raw_imgs:
            fname = str(im.get("name") or "").strip()
            if (
                not fname
                or fname.lower().endswith((".manifest", ".buildinfo", ".json"))
                or ORPHAN_RAM_BL2_RE.search(fname)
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
                    or ORPHAN_RAM_BL2_RE.search(aname)
                    or not aname.startswith(mp)
                    or (off_itb and not off_bin and aname.lower().endswith("-sysupgrade.bin"))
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
        primary_types = {"sysupgrade", "factory", "sdcard", "combined-efi", "combined"}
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

    # Update ota-manifest release title + clean directory body (NEVER touches its Duydoan-*.json/sig assets)
    chk_ota = subprocess.run(
        ["gh", "release", "view", "ota-manifest", "--repo", repo],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=30,
    )
    if chk_ota.returncode != 0:
        print(f">> Synced {updated} release(s); ota-manifest does not exist yet (skipped directory update).", flush=True)
        return
    if latest_meta and isinstance(latest_meta.get("_dl_ledger"), dict):
        _upload_download_ledger(repo, latest_meta["_dl_ledger"])
    ota_title = f"📌 [Mục Lục {len(GROUP_SPECS)} Nhóm ROM & OTA] Tìm Kiếm Thiết Bị + Bảng Tải Nhanh"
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

    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    data_path = data_dir / "devices.json"
    data_text = json.dumps(dataset, separators=(",", ":"), ensure_ascii=False)
    data_path.write_text(data_text + "\n", encoding="utf-8")
    dh = hashlib.sha256(data_text.encode("utf-8")).hexdigest()[:8]

    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    # Stamp content-hash cache-busters (?v=<sha10>-<data8>) onto app.js & advisor.js so CDN/browser cache always refreshes when devices.json changes
    idx_html = out_dir / "index.html"
    if idx_html.is_file():
        html_txt = idx_html.read_text(encoding="utf-8")
        css_f = out_dir / "styles.css"
        js_f = out_dir / "app.js"
        adv_f = out_dir / "advisor.js"
        if css_f.is_file():
            ch = hashlib.sha256(css_f.read_bytes()).hexdigest()[:10]
            html_txt = re.sub(r'href="styles\.css(?:\?v=[^"]*)?"', f'href="styles.css?v={ch}"', html_txt)
        if js_f.is_file():
            jh = hashlib.sha256(js_f.read_bytes()).hexdigest()[:10]
            html_txt = re.sub(r'src="app\.js(?:\?v=[^"]*)?"', f'src="app.js?v={jh}-{dh}"', html_txt)
        if adv_f.is_file():
            ah = hashlib.sha256(adv_f.read_bytes()).hexdigest()[:10]
            html_txt = re.sub(r'src="advisor\.js(?:\?v=[^"]*)?"', f'src="advisor.js?v={ah}-{dh}"', html_txt)
        idx_html.write_text(html_txt, encoding="utf-8")

    lb_html = out_dir / "luci-builder" / "index.html"
    if lb_html.is_file():
        lb_txt = lb_html.read_text(encoding="utf-8")
        lb_assets = [
            (r'href="builder\.css(?:\?v=[^"]*)?"', out_dir / "luci-builder" / "builder.css", 'href="builder.css?v={h}-{dh}"'),
            (r'src="tools\.js(?:\?v=[^"]*)?"', out_dir / "luci-builder" / "tools.js", 'src="tools.js?v={h}-{dh}"'),
            (r'src="\.\./advisor\.js(?:\?v=[^"]*)?"', out_dir / "advisor.js", 'src="../advisor.js?v={h}-{dh}"'),
            (r'src="builder\.js(?:\?v=[^"]*)?"', out_dir / "luci-builder" / "builder.js", 'src="builder.js?v={h}-{dh}"'),
            (r'src="\.\./i18n\.js(?:\?v=[^"]*)?"', out_dir / "i18n.js", 'src="../i18n.js?v={h}-{dh}"'),
        ]
        for pat, fpath, repl_fmt in lb_assets:
            if fpath.is_file():
                fh = hashlib.sha256(fpath.read_bytes()).hexdigest()[:10]
                lb_txt = re.sub(pat, repl_fmt.format(h=fh, dh=dh), lb_txt)
        lb_html.write_text(lb_txt, encoding="utf-8")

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
