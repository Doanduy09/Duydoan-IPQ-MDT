#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
Deterministic Release Stager & profiles.json Normalizer for Isolated Expansion Workflows.
Copies built firmware images, computes SHA-256 checksums, normalizes or synthesizes
OpenWrt-schema profiles.json across openonu-*, immortalwrt-*, and openwrt-* prefixes,
and fails closed if zero firmware images or zero profiles are produced.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import re
import shutil
import sys

SKIP_SUFFIXES = (".manifest", ".buildinfo", ".json", ".txt", ".sig", ".asc", ".ipk")
SKIP_NAMES = {"profiles.json", "sha256sums", "SHA256SUMS", "SHA256SUMS.txt", "release_notes.md"}
VALID_EXTS = (
    ".bin",
    ".itb",
    ".ubi",
    ".img.gz",
    ".img",
    ".uimage",
    ".lz",
    ".chk",
    ".trx",
    ".squashfs",
    "-hybrid-kit.tar.gz",
)
EXTRA_ALLOWED_EXTS = (".apk", ".bin", ".itb", ".ubi", ".uimage", ".lz", ".chk", ".trx", ".squashfs", ".tar.gz")
def make_prefix_re(target: str) -> re.Pattern[str]:
    t_slug = re.escape(target.replace("/", "-"))
    return re.compile(
        rf"^(?:openonu|immortalwrt|openwrt|duydoan|zwrt)-{t_slug}-([a-z0-9][a-z0-9._-]+?)-(?:squashfs-|ext4-|ubifs-)?(?:sysupgrade|factory|initramfs|recovery|combined|kernel|rootfs|hybrid-kit|tclinux|tcboot|u-boot)",
        re.I,
    )


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def is_firmware_file(name: str, extra: bool = False) -> bool:
    low = name.lower()
    if name in SKIP_NAMES or any(low.endswith(s) for s in SKIP_SUFFIXES):
        return False
    exts = EXTRA_ALLOWED_EXTS if extra else VALID_EXTS
    return any(low.endswith(e) for e in exts)


def classify_type(name: str) -> str:
    low = name.lower()
    if "hybrid-kit" in low:
        return "kit"
    if "initramfs" in low:
        return "initramfs"
    if "sysupgrade" in low:
        return "sysupgrade"
    if "combined-efi" in low:
        return "combined-efi"
    if "combined" in low:
        return "combined"
    if "recovery" in low:
        return "recovery"
    if "tcboot" in low or "u-boot" in low or "uboot" in low:
        return "uboot"
    if "tclinux" in low or "factory" in low or low.endswith((".chk", ".trx")):
        return "factory"
    if "rootfs" in low:
        return "rootfs"
    if "kernel" in low:
        return "kernel"
    return "other"


def parse_fallback_profiles(items: list[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for raw in items:
        parts = raw.split(":", 2)
        if len(parts) != 3:
            raise ValueError(f"Invalid --fallback-profile (want pid:Vendor:Model): {raw!r}")
        pid, vendor, model = (p.strip() for p in parts)
        if not pid:
            raise ValueError(f"Empty pid in --fallback-profile: {raw!r}")
        out[pid] = {"vendor": vendor, "model": model}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin-dir", required=False, default="", help="OpenWrt bin/targets/<t>/<s> directory")
    ap.add_argument("--stage-dir", required=True, help="Output staging directory")
    ap.add_argument("--target", required=True, help="Target/subtarget string, e.g. airoha/an7581")
    ap.add_argument("--source-sha", required=True, help="Source commit SHA")
    ap.add_argument("--version-number", default="", help="Optional version number override")
    ap.add_argument("--extra-file", action="append", default=[], help="Extra artifact path to include")
    ap.add_argument("--extra-profile", default="", help="Associate --extra-file assets with this profile ID")
    ap.add_argument(
        "--fallback-profile",
        action="append",
        default=[],
        help="pid:Vendor:Model fallback metadata when profiles.json lacks a device",
    )
    ap.add_argument("--min-images", type=int, default=1, help="Fail closed if fewer firmware images staged")
    ap.add_argument("--asset-prefix", default="", help="Optional Doanduy-* prefix to normalize staged image filenames")
    args = ap.parse_args(argv)

    stage = pathlib.Path(args.stage_dir)
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)

    fallbacks = parse_fallback_profiles(args.fallback_profile)
    existing_data: dict = {}

    if args.bin_dir:
        bdir = pathlib.Path(args.bin_dir)
        if not bdir.is_dir():
            print(f"ERROR: --bin-dir does not exist: {bdir}", file=sys.stderr)
            return 1
        pjson = bdir / "profiles.json"
        if pjson.is_file():
            try:
                existing_data = json.loads(pjson.read_text(encoding="utf-8"))
            except Exception as exc:
                print(f"WARN: failed reading {pjson}: {exc}; synthesizing profiles.json", file=sys.stderr)
        for p in sorted(bdir.iterdir()):
            if p.is_file() and is_firmware_file(p.name, extra=False):
                shutil.copy2(p, stage / p.name)

    extra_names: set[str] = set()
    for ef in args.extra_file:
        ep = pathlib.Path(ef)
        if not ep.is_file():
            print(f"ERROR: --extra-file does not exist: {ep}", file=sys.stderr)
            return 1
        if is_firmware_file(ep.name, extra=True):
            shutil.copy2(ep, stage / ep.name)
            extra_names.add(ep.name)

    rename_map: dict[str, str] = {}
    if args.asset_prefix:
        apfx = args.asset_prefix.strip().rstrip("-")
        for p in sorted(stage.iterdir()):
            if not p.is_file() or p.name in SKIP_NAMES or p.name.startswith("Doanduy-"):
                continue
            new_name = f"{apfx}-{p.name}"
            dst = stage / new_name
            if dst.exists():
                print(f"ERROR: asset prefix collision: {new_name}", file=sys.stderr)
                return 1
            p.rename(dst)
            rename_map[p.name] = new_name
    staged_files = sorted(p for p in stage.iterdir() if p.is_file() and p.name not in SKIP_NAMES)
    if len(staged_files) < args.min_images:
        print(f"ERROR: staged only {len(staged_files)} image(s), required >= {args.min_images}", file=sys.stderr)
        return 1

    sha_map: dict[str, str] = {}
    sum_lines: list[str] = []
    for p in staged_files:
        d = sha256_file(p)
        sha_map[p.name] = d
        sum_lines.append(f"{d} *{p.name}")

    # Normalize existing profiles from OpenWrt JSON overview (filter strictly to staged files)
    profiles: dict[str, dict] = {}
    for pid, pinfo in (existing_data.get("profiles") or {}).items():
        if not isinstance(pinfo, dict):
            continue
        imgs = []
        seen = set()
        for im in pinfo.get("images") or []:
            if not isinstance(im, dict):
                continue
            raw_nm = str(im.get("name") or "").strip()
            nm = rename_map.get(raw_nm, raw_nm)
            if nm in sha_map and nm not in seen:
                seen.add(nm)
                imgs.append({
                    "name": nm,
                    "type": str(im.get("type") or classify_type(nm)),
                    "sha256": sha_map[nm],
                })
        raw_prefix = str(pinfo.get("image_prefix") or "").strip()
        prefix = f"{args.asset_prefix.strip().rstrip('-')}-{raw_prefix}" if (args.asset_prefix and raw_prefix and not raw_prefix.startswith("Doanduy-")) else raw_prefix
        if prefix:
            for nm in sorted(sha_map):
                if nm not in seen and nm.startswith(prefix + "-") and not nm.lower().endswith(".apk"):
                    seen.add(nm)
                    imgs.append({"name": nm, "type": classify_type(nm), "sha256": sha_map[nm]})
        if imgs:
            profiles[pid] = {
                "image_prefix": prefix or f"openwrt-{args.target.replace('/', '-')}-{pid}",
                "supported_devices": list(pinfo.get("supported_devices") or [pid.replace("_", ",")]),
                "titles": list(pinfo.get("titles") or []),
                "images": imgs,
            }

    # Ensure fallback profiles & unmatched staged firmware files are attached
    assigned: set[str] = {im["name"] for p in profiles.values() for im in p.get("images") or []}
    for pid, meta in fallbacks.items():
        matched = [
            nm
            for nm in sorted(sha_map)
            if nm not in assigned and (f"-{pid}-" in nm or f"-{pid}." in nm or nm.startswith(f"{pid}-"))
        ]
        if matched or (args.extra_profile == pid and extra_names):
            entry = profiles.setdefault(
                pid,
                {
                    "image_prefix": f"openwrt-{args.target.replace('/', '-')}-{pid}",
                    "supported_devices": [pid.replace("_", ",")],
                    "titles": [{"vendor": meta["vendor"], "model": meta["model"]}],
                    "images": [],
                },
            )
            have = {im["name"] for im in entry["images"]}
            for nm in matched:
                if nm not in have:
                    entry["images"].append({"name": nm, "type": classify_type(nm), "sha256": sha_map[nm]})
                    assigned.add(nm)
                    have.add(nm)

    # Match remaining non-.apk firmware files by filename pattern (e.g. openonu-*, tcboot.bin, tclinux.bin)
    prefix_re = make_prefix_re(args.target)
    unmatched = [nm for nm in sorted(sha_map) if nm not in assigned and not nm.lower().endswith(".apk")]
    for nm in unmatched:
        if args.extra_profile and (nm in extra_names or len(profiles) == 0 or len(fallbacks) == 1):
            pid = args.extra_profile
        else:
            m = prefix_re.match(nm)
            pid = m.group(1) if m else (next(iter(profiles)) if len(profiles) == 1 else "")
        if not pid:
            continue
        meta = fallbacks.get(pid, {})
        entry = profiles.setdefault(
            pid,
            {
                "image_prefix": nm.split(f"-{pid}-", 1)[0] + f"-{pid}" if f"-{pid}-" in nm else f"openwrt-{args.target.replace('/', '-')}-{pid}",
                "supported_devices": [pid.replace("_", ",")],
                "titles": [{"vendor": meta["vendor"], "model": meta["model"]}] if meta else [],
                "images": [],
            },
        )
        if not any(im["name"] == nm for im in entry["images"]):
            entry["images"].append({"name": nm, "type": classify_type(nm), "sha256": sha_map[nm]})
            assigned.add(nm)

    # Ensure every profile has at least one title
    for pid, entry in profiles.items():
        if not entry.get("titles"):
            meta = fallbacks.get(pid)
            if meta:
                entry["titles"] = [{"vendor": meta["vendor"], "model": meta["model"]}]
            else:
                parts = pid.split("_", 1)
                entry["titles"] = [{"vendor": parts[0].upper(), "model": (parts[1] if len(parts) > 1 else pid)}]

    if not profiles:
        print(f"ERROR: synthesized 0 profiles from {len(staged_files)} staged files!", file=sys.stderr)
        return 1

    out_json = {
        "metadata_version": 1,
        "source_date_epoch": int(datetime.datetime.now(datetime.timezone.utc).timestamp()),
        "target": args.target,
        "version_code": str(existing_data.get("version_code") or f"duydoan-{args.source_sha[:8]}"),
        "version_number": args.version_number or str(existing_data.get("version_number") or "custom"),
        "source_commit": args.source_sha,
        "profiles": profiles,
    }
    (stage / "sha256sums").write_text("\n".join(sum_lines) + "\n", encoding="utf-8", newline="\n")
    (stage / "profiles.json").write_text(json.dumps(out_json, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f">> Staged {len(staged_files)} files across {len(profiles)} profile(s) for {args.target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
