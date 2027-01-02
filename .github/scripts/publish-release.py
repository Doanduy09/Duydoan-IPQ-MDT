#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# [VERIFIED-GOLDEN: gh-release-batched-publisher-v27-parallel | 2026-12-20 | DO NOT MODIFY UNLESS TARGETED]
"""
Atomic & Secondary-Rate-Limit-Resilient Parallel GitHub Release Publisher for OpenWrt CI.
1. Filters only top-level regular files in FIRMWARE_DIR (skips u-boot-* dirs & release_notes.md).
2. Creates a draft pinned to the checked-out firmware source commit.
3. Uploads assets concurrently with token-bucket start pacing (~5.5-6.2 req/s aggregate) +
   Retry-After & exponential backoff on HTTP 403/422/429/5xx.
4. Publishes release (--draft=false) only after 100% of assets & SHA-256 digests match.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

BATCH_SIZE = 15
PACE_SECONDS = 0.0
DEFAULT_ASSET_UPLOAD_THREADS = 3
DEFAULT_UPLOAD_START_INTERVAL = 0.20
_REMOTE_MAP_LOCK = threading.Lock()
_UPLOAD_PACE_LOCK = threading.Lock()
_NEXT_UPLOAD_TS = 0.0
BACKOFF_SCHEDULE = [20, 45, 90, 150, 240]
SKIP_NAMES = {"release_notes.md", "release-fallback.json"}
ORPHAN_RAM_BL2_RE = re.compile(r"(?:^|[-_])ram-[a-z0-9_-]*-bl2\.bin$", re.I)
FALLBACK_META_NAME = "release-fallback.json"
FALLBACK_KEYS = (
    "GH_REPO",
    "RELEASE_TAG",
    "RELEASE_TITLE",
    "RELEASE_SOURCE_SHA",
    "RELEASE_BRANCH",
    "RELEASE_PASSWALL",
    "EXPECTED_BUILD_TARGET",
    "EXPECTED_BUILD_STACK",
    "REQUIRED_DEVICE_PROFILE",
    "REQUIRED_INITRAMFS_PROFILE",
    "REQUIRED_KERNEL_ONLY_PROFILE",
    "EXPECTED_MODEM_VERSION",
)
SOURCE_SHA_RE = re.compile(r"[0-9a-f]{40}")
SHA256_HEX_RE = re.compile(r"[0-9a-f]{64}")
TARGET_TAIL_RE = re.compile(r"((?:qualcommax-ipq50xx|qualcommax-ipq60xx|qualcommax-ipq807x|qualcommbe-ipq95xx|qualcommbe-ipq53xx|ipq40xx-generic|mediatek-filogic|mediatek-mt7622|x86-64|rockchip-armv8|ramips-mt7621|airoha-en7523|zte-zx279133|zte-zx279132).*)$")
KERNEL_ONLY_ALLOWLIST: dict[tuple[str, str], set[str]] = {
    ("qualcommax/ipq807x", "nss"): {"oppo_ckb01"},
}
VALID_BUILD_STACKS = {"filogic", "airoha_ppe", "legacy_sw", "lean", "lean_16m", "x86", "rockchip", "zte_npu", "wed", "mtk_hnat", "nss", "ppe"}
_TOKEN_PROBED = False


def probe_and_fallback_github_token(repo: str) -> None:
    """One-time startup health probe for RELEASE_TOKEN: cleanly fall back to GITHUB_TOKEN on HTTP 401/403."""
    global _TOKEN_PROBED
    if _TOKEN_PROBED:
        return
    _TOKEN_PROBED = True
    cur_tok = (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()
    fb_tok = (os.environ.get("FALLBACK_GITHUB_TOKEN") or os.environ.get("ART_TOKEN") or "").strip()
    if not cur_tok or not fb_tok or cur_tok == fb_tok:
        return

    def _check_token(tok: str) -> tuple[int, bool]:
        url = f"https://api.github.com/repos/{repo}" if repo else "https://api.github.com/rate_limit"
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": f"Bearer {tok}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "duydoan-publish-release",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                body = json.loads(resp.read().decode("utf-8", errors="replace") or "{}")
                perms = body.get("permissions") if isinstance(body, dict) else None
                can_push = True if not isinstance(perms, dict) else bool(perms.get("push", True))
                return int(resp.status), can_push
        except urllib.error.HTTPError as exc:
            return int(exc.code), False
        except Exception:
            return 0, True

    code, can_push = _check_token(cur_tok)
    if code in (401, 403) or (code == 200 and not can_push):
        fb_code, _ = _check_token(fb_tok)
        if fb_code == 200:
            print("::warning::RELEASE_TOKEN invalid/expired; falling back to GITHUB_TOKEN", flush=True)
            os.environ["GH_TOKEN"] = fb_tok
            os.environ["GITHUB_TOKEN"] = fb_tok
PPE_ATH12K_PROFILES = {
    "xiaomi_be7000",
    "xiaomi_be7000-pro",
    "xiaomi_be10000",
    "xiaomi_be10000-pro",
    "8devices_kiwi-dvk",
    "askey_sbe1v1k",
    "glinet_gl-be6500",
    "glinet_gl-be9300",
    "jdcloud_re-cs-06",
    "xiaomi_be6500",
}


def sha256_file_hex(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def read_squashfs_installed_packages(sysupg_tar_path: str) -> tuple[set[str], set[str]]:
    if not shutil.which("unsquashfs"):
        raise RuntimeError("[ROM GATE] unsquashfs is unavailable; refusing unverified SquashFS package inventory")
    with tempfile.TemporaryDirectory() as tmpd:
        root_img = os.path.join(tmpd, "root.squashfs")
        with open(sysupg_tar_path, "rb") as mf:
            magic4 = mf.read(4)
        if tarfile.is_tarfile(sysupg_tar_path):
            with tarfile.open(sysupg_tar_path, "r:*") as tf:
                root_member = next(
                    (m for m in tf.getmembers() if m.isfile() and os.path.basename(m.name) == "root"),
                    None,
                )
                if root_member is None:
                    raise RuntimeError(f"[ROM GATE] {os.path.basename(sysupg_tar_path)}: sysupgrade tar missing squashfs root member")
                src = tf.extractfile(root_member)
                if src is None:
                    raise RuntimeError(f"[ROM GATE] {os.path.basename(sysupg_tar_path)}: unreadable squashfs root member")
                with src, open(root_img, "wb") as dst:
                    shutil.copyfileobj(src, dst)
        else:
            import sys as _sys
            _sdir = os.path.dirname(os.path.abspath(__file__))
            if _sdir not in _sys.path:
                _sys.path.insert(0, _sdir)
            import hermes_rom_lab_verifier as _hrl
            extracted = False
            if magic4 == b"hsqs":
                shutil.copyfile(sysupg_tar_path, root_img)
                extracted = True
            elif magic4 == b"\xd0\x0d\xfe\xed":
                extracted = _hrl.extract_fit_squashfs(sysupg_tar_path, root_img)
            elif magic4 == b"UBI#":
                _kdummy = os.path.join(tmpd, "kernel.bin")
                _, extracted = _hrl.extract_ubi_volumes(sysupg_tar_path, _kdummy, root_img)
            elif magic4 == b"\x27\x05\x19\x56":
                extracted = _hrl.extract_legacy_uimage_squashfs(sysupg_tar_path, root_img)
            if not extracted or not os.path.isfile(root_img):
                raise RuntimeError(f"[ROM GATE] {os.path.basename(sysupg_tar_path)}: could not extract SquashFS rootfs (magic={magic4.hex()})")

        sq_out = subprocess.check_output(["unsquashfs", "-ls", root_img], text=True, stderr=subprocess.DEVNULL)
        sq_files = set()
        for raw_ln in sq_out.splitlines():
            ln = raw_ln.strip()
            if ln.startswith("squashfs-root/"):
                ln = ln[len("squashfs-root/"):]
            if ln:
                sq_files.add(ln)

        db_rel = None
        db_kind = None
        if "lib/apk/db/installed" in sq_files:
            db_rel, db_kind = "lib/apk/db/installed", "apk"
        elif "usr/lib/opkg/status" in sq_files:
            db_rel, db_kind = "usr/lib/opkg/status", "opkg"
        if not db_rel:
            raise RuntimeError(f"[ROM GATE] {os.path.basename(sysupg_tar_path)}: neither APK nor opkg installed DB found in SquashFS")

        pkg_dir = os.path.join(tmpd, "pkgdb")
        subprocess.run(
            ["unsquashfs", "-f", "-no-xattrs", "-d", pkg_dir, root_img, db_rel],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        db_path = os.path.join(pkg_dir, db_rel)
        if not os.path.isfile(db_path):
            raise RuntimeError(f"[ROM GATE] {os.path.basename(sysupg_tar_path)}: extracted package DB missing at {db_rel}")

        installed: set[str] = set()
        with open(db_path, "r", encoding="utf-8", errors="replace") as dbf:
            for ln in dbf:
                if db_kind == "apk" and ln.startswith("P:"):
                    pkg = ln[2:].strip()
                    if pkg:
                        installed.add(pkg)
                elif db_kind == "opkg" and ln.startswith("Package:"):
                    pkg = ln.split(":", 1)[1].strip()
                    if pkg:
                        installed.add(pkg)
        if not installed:
            raise RuntimeError(f"[ROM GATE] {os.path.basename(sysupg_tar_path)}: parsed 0 installed packages from {db_rel}")
        return installed, sq_files


def compute_doanduy_prefix(tag: str, has_pw: bool) -> str:
    t_low = tag.lower()
    pw_tag = "PassWall" if has_pw else "NoPassWall"
    if "6.12-fullnss" in t_low or "25.12-nss" in t_low or "qualcomm-nss" in t_low:
        ver_tag = "25.12-NSS"
    elif "6.12-filogic" in t_low or "25.12-wed" in t_low or "filogic-wed" in t_low or "hnat" in t_low:
        ver_tag = "25.12-HNAT-WED"
    elif "wifi7-qualcommbe" in t_low or "qualcommbe" in t_low:
        ver_tag = "WiFi7-QualcommBE-6.18"
    elif t_low.startswith("duydoan-zwrt-") or "zte-zx279" in t_low:
        ver_tag = "ZWRT-7.3"
    else:
        ver_tag = "Master-6.18"
    return f"Doanduy-{ver_tag}-{pw_tag}"


def _load_referenced_profile_images(fw_dir: str) -> set[str]:
    pp = os.path.join(fw_dir, "profiles.json")
    if not os.path.isfile(pp):
        return set()
    try:
        with open(pp, encoding="utf-8") as pf:
            pdata = json.load(pf)
        return {
            str(im.get("name") or "").strip()
            for p in (pdata.get("profiles") or {}).values()
            if isinstance(p, dict)
            for im in (p.get("images") or [])
            if isinstance(im, dict) and str(im.get("name") or "").strip()
        }
    except Exception:
        return set()


def normalize_firmware_filenames(fw_dir: str, tag: str, has_pw: bool) -> None:
    prefix = compute_doanduy_prefix(tag, has_pw)
    referenced_raw = _load_referenced_profile_images(fw_dir)
    rename_map = {}
    purged_tiny = set()
    for name in sorted(os.listdir(fw_dir)):
        if name in SKIP_NAMES or name in ("profiles.json", "sha256sums", "config.buildinfo", "feeds.buildinfo", "version.buildinfo"):
            continue
        full = os.path.join(fw_dir, name)
        if not os.path.isfile(full):
            continue
        if ORPHAN_RAM_BL2_RE.search(name) and name not in referenced_raw:
            print(f"  [SKIP-ORPHAN-BL2] Removed SoC-level orphan RAM preloader: {name}", flush=True)
            os.remove(full)
            continue
        if os.path.getsize(full) > 0 and is_corrupt_tiny_firmware(full):
            print(f"  [PURGE-TINY] Removed broken sub-4MB firmware file: {name} ({os.path.getsize(full)} bytes)", flush=True)
            os.remove(full)
            purged_tiny.add(name)
            continue
        m = TARGET_TAIL_RE.search(name)
        if m:
            new_name = f"{prefix}-{m.group(1)}"
        elif not name.startswith("Doanduy-") and re.search(r"\.(bin|itb|ubi|fip|manifest|img\.gz)$", name, re.I):
            new_name = f"{prefix}-{name}"
        else:
            continue
        if new_name != name:
            dst = os.path.join(fw_dir, new_name)
            if os.path.exists(dst):
                raise RuntimeError(f"Two firmware files normalize to the same name: {new_name}")
            os.rename(full, dst)
            rename_map[name] = new_name

    pp = os.path.join(fw_dir, "profiles.json")
    with open(pp, encoding="utf-8") as profiles_file:
        metadata = json.load(profiles_file)
    metadata["image_prefix"] = prefix
    if purged_tiny:
        empty_pids = []
        for pid, profile in metadata.get("profiles", {}).items():
            orig_imgs = profile.get("images", [])
            kept_imgs = [img for img in orig_imgs if img.get("name") not in purged_tiny]
            if len(kept_imgs) != len(orig_imgs):
                removed_names = [img.get("name") for img in orig_imgs if img.get("name") in purged_tiny]
                print(f"  [PURGE-TINY] Pruned {removed_names} from profiles.json[{pid}]", flush=True)
                profile["images"] = kept_imgs
            if not kept_imgs:
                empty_pids.append(pid)
        for pid in empty_pids:
            print(f"  [PURGE-TINY] Removed empty profile {pid} from profiles.json (0 valid images left)", flush=True)
            del metadata["profiles"][pid]
    for profile in metadata["profiles"].values():
        if "image_prefix" in profile:
            match = TARGET_TAIL_RE.search(profile["image_prefix"])
            if match:
                profile["image_prefix"] = f"{prefix}-{match.group(1)}"
        for image in profile["images"]:
            image["name"] = rename_map.get(image["name"], image["name"])
    with open(pp, "w", encoding="utf-8", newline="\n") as profiles_file:
        json.dump(metadata, profiles_file, indent=2)
        profiles_file.write("\n")
    print(f">> Normalized {len(rename_map)} firmware file(s) to prefix '{prefix}-*'.", flush=True)


def write_checksums(fw_dir: str, assets: list[str], expected: dict[str, str]) -> None:
    checksum_path = os.path.join(fw_dir, "sha256sums")
    with open(checksum_path, "w", encoding="utf-8", newline="\n") as checksums:
        for path in assets:
            digest = sha256_file_hex(path)
            name = os.path.basename(path)
            if name in expected and digest != expected[name]:
                raise RuntimeError(f"[ROM GATE] SHA-256 does not match profiles.json for {name}")
            checksums.write(f"{digest} *{name}\n")


CHECKSUM_LINE_RE = re.compile(r"^([0-9a-f]{64}) \*(.+)$")


def verify_prepared_checksums(
    checksum_path: str,
    assets: list[str],
    expected: dict[str, str],
) -> dict[str, tuple[int, str]]:
    prepared: dict[str, str] = {}
    with open(checksum_path, encoding="utf-8") as checksums:
        for raw_line in checksums:
            line = raw_line.rstrip("\r\n")
            if not line.strip():
                continue
            m = CHECKSUM_LINE_RE.fullmatch(line)
            if not m:
                raise RuntimeError(f"[ROM GATE] Malformed sha256sums line: {line!r}")
            digest, name = m.group(1), m.group(2)
            if name in prepared:
                raise RuntimeError(f"[ROM GATE] Duplicate sha256sums entry: {name}")
            prepared[name] = digest

    assets_by_name: dict[str, str] = {}
    for path in assets:
        name = os.path.basename(path)
        if name in assets_by_name:
            raise RuntimeError(f"[ROM GATE] Duplicate asset basename: {name}")
        assets_by_name[name] = path

    if set(prepared) != set(assets_by_name):
        raise RuntimeError("[ROM GATE] Asset set changed after checksum generation")

    verified_meta: dict[str, tuple[int, str]] = {
        os.path.basename(checksum_path): (os.path.getsize(checksum_path), sha256_file_hex(checksum_path))
    }
    for name, path in assets_by_name.items():
        actual = sha256_file_hex(path)
        if actual != prepared[name]:
            raise RuntimeError(
                f"[ROM GATE] Pre-upload SHA-256 mismatch for {name}: expected {prepared[name]}, got {actual}"
            )
        if name in expected and actual != expected[name]:
            raise RuntimeError(
                f"[ROM GATE] Pre-upload SHA-256 disagrees with profiles.json for {name}: expected {expected[name]}, got {actual}"
            )
        verified_meta[name] = (os.path.getsize(path), actual)
    return verified_meta


def verify_rom_release_gate(
    assets: list[str],
    has_pw: bool,
    prepare_only: bool = False,
    tag: str = "",
    expected_stack: str = "",
) -> dict[str, str]:
    files = {os.path.basename(path): path for path in assets}
    if "profiles.json" not in files:
        raise RuntimeError("[ROM GATE] Missing profiles.json")
    with open(files["profiles.json"], encoding="utf-8") as profiles_file:
        metadata = json.load(profiles_file)
    profiles = metadata.get("profiles")
    if not profiles:
        raise RuntimeError("[ROM GATE] No device profiles")
    target_name = metadata["target"]
    _raw_exp_target = os.environ.get("EXPECTED_BUILD_TARGET", "")
    expected_target = _raw_exp_target[len("bin/targets/"):] if _raw_exp_target.startswith("bin/targets/") else _raw_exp_target
    if expected_target and target_name != expected_target:
        raise RuntimeError(f"[ROM GATE] Expected target {expected_target}, got {target_name}")
    stack = (expected_stack or os.environ.get("EXPECTED_BUILD_STACK") or "").strip().lower()
    if stack not in VALID_BUILD_STACKS:
        raise RuntimeError(f"[ROM GATE] Missing or invalid EXPECTED_BUILD_STACK={stack!r} (allowed: {sorted(VALID_BUILD_STACKS)})")

    required_profiles = [p.strip() for p in os.environ.get("REQUIRED_DEVICE_PROFILE", "").split(",") if p.strip()]
    required_kernel_profiles = [p.strip() for p in os.environ.get("REQUIRED_KERNEL_ONLY_PROFILE", "").split(",") if p.strip()]
    if not required_profiles and not required_kernel_profiles:
        raise RuntimeError("[ROM GATE] Both REQUIRED_DEVICE_PROFILE and REQUIRED_KERNEL_ONLY_PROFILE are empty; refusing unguarded release")
    overlap_req = sorted(set(required_profiles) & set(required_kernel_profiles))
    if overlap_req:
        raise RuntimeError(f"[ROM GATE] Overlap between REQUIRED_DEVICE_PROFILE and REQUIRED_KERNEL_ONLY_PROFILE: {overlap_req}")
    for req_profile in required_profiles:
        profile = profiles.get(req_profile)
        if not profile:
            raise RuntimeError(f"[ROM GATE] Required profile missing from profiles.json: {req_profile}")
        img_types = {str(image.get("type") or "") for image in profile.get("images", [])}
        if target_name == "x86/64":
            if not ({"combined", "combined-efi"} <= img_types):
                raise RuntimeError(f"[ROM GATE] {req_profile}: x86/64 missing combined/combined-efi images (got {sorted(img_types)})")
        elif "sysupgrade" not in img_types:
            raise RuntimeError(f"[ROM GATE] {req_profile}: no exact type=='sysupgrade' image in profiles.json (got {sorted(img_types)})")

    allowed_kernel_only = KERNEL_ONLY_ALLOWLIST.get((target_name, stack), set())
    for req_k in required_kernel_profiles:
        if req_k not in allowed_kernel_only:
            raise RuntimeError(f"[ROM GATE] Profile {req_k!r} is NOT allowlisted as kernel-only for ({target_name}, {stack})")
        profile = profiles.get(req_k)
        if not profile:
            raise RuntimeError(f"[ROM GATE] Required kernel-only profile missing from profiles.json: {req_k}")
        images = [im for im in (profile.get("images") or []) if isinstance(im, dict)]
        if not images:
            raise RuntimeError(f"[ROM GATE] Kernel-only profile {req_k} has empty images list")
        img_types = {str(image.get("type") or "") for image in images}
        if "kernel" not in img_types:
            raise RuntimeError(f"[ROM GATE] {req_k}: kernel-only profile missing type=='kernel' image in profiles.json (got {sorted(img_types)})")
        for image in images:
            bname = str(image.get("name") or "")
            if not bname or "/" in bname or "\\" in bname or ".." in bname:
                raise RuntimeError(f"[ROM GATE] {req_k}: invalid image basename {bname!r}")
            if bname not in files or os.path.getsize(files[bname]) <= 0:
                raise RuntimeError(f"[ROM GATE] {req_k}: missing or empty kernel-only image {bname}")
            expected_sha = str(image.get("sha256") or "").strip().lower()
            if expected_sha:
                actual_sha = sha256_file_hex(files[bname])
                if actual_sha != expected_sha:
                    raise RuntimeError(f"[ROM GATE] {req_k}: SHA-256 mismatch for {bname}")

    required_initramfs = [p.strip() for p in os.environ.get("REQUIRED_INITRAMFS_PROFILE", "").split(",") if p.strip()]
    required_kernel_set = set(required_kernel_profiles)
    required_initramfs_set = set(required_initramfs)
    for req_init in required_initramfs:
        profile = profiles.get(req_init)
        if not profile:
            raise RuntimeError(f"[ROM GATE] Required initramfs profile missing from profiles.json: {req_init}")
        images = profile.get("images", [])
        img_types = {str(image.get("type") or "") for image in images if isinstance(image, dict)}
        has_initramfs = (
            bool({"initramfs", "initramfs-kernel"} & img_types)
            or any(
                str(image.get("filesystem") or "").strip().lower() == "initramfs"
                for image in images
                if isinstance(image, dict)
            )
        )
        if not has_initramfs:
            raise RuntimeError(f"[ROM GATE] {req_init}: no initramfs image in profiles.json (got {sorted(img_types)})")

    if target_name == "qualcommbe/ipq95xx":
        for smem40_id in ("xiaomi_be7000", "xiaomi_be7000-pro"):
            if not has_pw:
                be7k = profiles.get(smem40_id)
                if not be7k:
                    raise RuntimeError(f"[ROM GATE] qualcommbe/ipq95xx NoPassWall missing {smem40_id} profile")
                be7k_names = [img["name"] for img in (be7k.get("images") or [])]
                if not any(n.endswith(f"-{smem40_id}-squashfs-factory.ubi") and os.path.getsize(files.get(n, "")) > 0 for n in be7k_names if n in files):
                    raise RuntimeError(f"[ROM GATE] {smem40_id} NoPassWall missing non-empty factory.ubi")
                if not any(n.endswith(f"-{smem40_id}-squashfs-sysupgrade.bin") and os.path.getsize(files.get(n, "")) > 0 for n in be7k_names if n in files):
                    raise RuntimeError(f"[ROM GATE] {smem40_id} NoPassWall missing non-empty sysupgrade.bin")
            elif smem40_id in profiles:
                raise RuntimeError(f"[ROM GATE] qualcommbe/ipq95xx PassWall2 MUST exclude {smem40_id} (40 MiB SMEM overflow guard)")

    if target_name == "qualcommbe/ipq53xx":
        for smem40_id in ("xiaomi_be6500",):
            if not has_pw:
                be65 = profiles.get(smem40_id)
                if not be65:
                    raise RuntimeError(f"[ROM GATE] qualcommbe/ipq53xx NoPassWall missing {smem40_id} profile")
                be65_names = [img["name"] for img in (be65.get("images") or [])]
                if not any(n.endswith(f"-{smem40_id}-squashfs-factory.ubi") and os.path.getsize(files.get(n, "")) > 0 for n in be65_names if n in files):
                    raise RuntimeError(f"[ROM GATE] {smem40_id} NoPassWall missing non-empty factory.ubi")
                if not any(n.endswith(f"-{smem40_id}-squashfs-sysupgrade.bin") and os.path.getsize(files.get(n, "")) > 0 for n in be65_names if n in files):
                    raise RuntimeError(f"[ROM GATE] {smem40_id} NoPassWall missing non-empty sysupgrade.bin")
            elif smem40_id in profiles:
                raise RuntimeError(f"[ROM GATE] qualcommbe/ipq53xx PassWall2 MUST exclude {smem40_id} (40 MiB SMEM overflow guard)")

    # [VERIFIED-GOLDEN: wg3526-16m-32m-rom-gate | 2026-12-19 | DO NOT MODIFY UNLESS TARGETED]
    if target_name == "ramips/mt7621":
        for wg_id, max_bytes in (("zbtlink_zbt-wg3526-16m", 15552 * 1024), ("zbtlink_zbt-wg3526-32m", 32448 * 1024)):
            if not has_pw:
                wg_prof = profiles.get(wg_id)
                if not wg_prof:
                    raise RuntimeError(f"[ROM GATE] ramips/mt7621 NoPassWall missing {wg_id} profile")
                wg_sysupg = next(
                    (
                        files[img["name"]]
                        for img in (wg_prof.get("images") or [])
                        if img["name"] in files and img["name"].endswith(f"-{wg_id}-squashfs-sysupgrade.bin")
                    ),
                    None,
                )
                if not wg_sysupg or os.path.getsize(wg_sysupg) <= 0:
                    raise RuntimeError(f"[ROM GATE] {wg_id} NoPassWall missing non-empty squashfs-sysupgrade.bin")
                if os.path.getsize(wg_sysupg) > max_bytes:
                    raise RuntimeError(
                        f"[ROM GATE] {wg_id} sysupgrade.bin ({os.path.getsize(wg_sysupg)} B) exceeds safe overlay budget ({max_bytes} B)"
                    )
            elif wg_id in profiles:
                raise RuntimeError(f"[ROM GATE] ramips/mt7621 PassWall2 MUST exclude {wg_id} (16MB/32MB SPI-NOR overflow guard)")
    # [/VERIFIED-GOLDEN]

    expected_modem = os.environ.get("EXPECTED_MODEM_VERSION", "")
    target = target_name.replace("/", "-")
    manifests = {}
    for name, path in files.items():
        if name.endswith(".manifest"):
            with open(path, encoding="utf-8") as manifest:
                versions = dict(line.strip().split(" - ", 1) for line in manifest if " - " in line)
            actual_modem = versions.get("luci-app-doanduy-modem")
            norm_exp = re.sub(r"-r([0-9]+)$", r"-\1", expected_modem.strip())
            norm_act = re.sub(r"-r([0-9]+)$", r"-\1", (actual_modem or "").strip())
            if expected_modem and norm_act != norm_exp:
                raise RuntimeError(f"[ROM GATE] {name}: expected modem {expected_modem}, got {actual_modem or 'missing'}")
            manifests[name] = set(versions)
    if not manifests:
        raise RuntimeError("[ROM GATE] No package manifest")

    is_lean_16m = (
        stack == "lean_16m"
        or os.environ.get("DOANDUY_LEAN_16M") == "1"
        or os.environ.get("LEAN_16M") == "1"
    )
    required_pkgs = [
        "luci-app-doanduy-modem",
        "atinout",
        "usb-modeswitch",
        "coreutils-timeout",
        "flock",
        "zoneinfo-asia",
        "uqmi",
        "umbim",
        "kmod-usb-net",
        "kmod-usb-net-qmi-wwan",
        "kmod-usb-net-cdc-mbim",
        "kmod-usb-net-cdc-ncm",
        "kmod-usb-net-huawei-cdc-ncm",
        "kmod-usb-serial-option",
        "kmod-nft-offload",
        "kmod-nf-flow",
    ]
    if stack != "ppe":
        required_pkgs.extend(["bcp38", "luci-app-bcp38"])
    if stack not in {"lean", "lean_16m", "airoha_ppe", "legacy_sw"}:
        required_pkgs.extend([
            "usbutils",
            "kmod-wwan",
            "kmod-mhi-bus",
            "kmod-mhi-pci-generic",
            "kmod-mhi-net",
            "kmod-mhi-wwan-ctrl",
            "kmod-mhi-wwan-mbim",
            "kmod-mtk-t7xx",
            "kmod-usb-net-sierrawireless",
            "kmod-usb-serial-sierrawireless",
            "kmod-usb-serial-xr",
        ])
    forbidden_pkgs: set[str] = {"luci-app-turboacc"}
    if stack == "nss":
        required_pkgs.extend(["kmod-qca-nss-dp", "kmod-qca-nss-drv", "kmod-qca-nss-ecm", "kmod-qca-nss-crypto", "kmod-nss-ifb", "sqm-scripts-nss"])
        forbidden_pkgs.update({"kmod-qca-nss-drv-wifi-meshmgr", "bridger"})
    elif stack == "wed":
        required_pkgs.extend(["kmod-conninfra", "kmod-mt_wifi", "kmod-warp", "kmod-mediatek_hnat", "hnat-detect", "mtk-smp", "luci-app-turboacc-mtk", "mtwifi-cfg-ucode", "luci-app-mtwifi-cfg"])
        forbidden_pkgs.add("bridger")
    elif stack == "mtk_hnat":
        required_pkgs.extend(["kmod-mediatek_hnat", "hnat-detect", "mtkhnat_util", "mtk-smp", "luci-app-turboacc-mtk", "kmod-mt7996e"])
        forbidden_pkgs.add("bridger")
    elif stack in {"filogic", "lean", "lean_16m", "airoha_ppe", "legacy_sw"}:
        required_pkgs.extend(["bridger"])
    elif stack == "ppe":
        # Shared PPE target manifest requirement; per-profile wpad-mbedtls & kmod-ath12k are enforced against each SquashFS DB below.
        required_pkgs.extend(["kmod-qcom-ppe"])
        forbidden_pkgs.add("bridger")
    elif stack == "zte_npu":
        required_pkgs.extend(["kmod-nnp", "nnp-firmware", "zte-core"])
        forbidden_pkgs.add("bridger")

    legacy_package = re.compile(r"(?:qmodem(?:[-_][a-z0-9_.+-]*)?|luci-(?:app|i18n)-qmodem(?:[-_][a-z0-9_.+-]*)?|quectel[-_]cm(?:[-_][a-z0-9_.+-]*)?|modem[-_]scand|ubus[-_]at[-_]daemon|tom[-_]modem)", re.IGNORECASE)
    for name, packages in manifests.items():
        legacy = {package for package in packages if legacy_package.fullmatch(package)}
        if legacy:
            raise RuntimeError(f"[ROM GATE] {name} has legacy modem packages: {', '.join(sorted(legacy))}")
        missing = set(required_pkgs) - packages
        if missing:
            raise RuntimeError(f"[ROM GATE] {name} (stack={stack}) missing: {', '.join(sorted(missing))}")
        bad_forb = forbidden_pkgs & packages
        if bad_forb:
            raise RuntimeError(f"[ROM GATE] {name} (stack={stack}) has forbidden packages: {', '.join(sorted(bad_forb))}")
        if not ({"ip-tiny", "ip-full"} & packages):
            raise RuntimeError(f"[ROM GATE] {name} missing installed iproute2 provider (ip-tiny or ip-full required by Multi-WAN)")
        if has_pw:
            missing = {"luci-app-passwall2", "luci-i18n-passwall2-vi", "sing-box"} - packages
            if missing or "xray-core" in packages:
                raise RuntimeError(f"[ROM GATE] {name}: PassWall 2 package mismatch; missing {sorted(missing)}, xray-core={'xray-core' in packages}")
        elif {"luci-app-passwall", "luci-app-passwall2"} & packages:
            raise RuntimeError(f"[ROM GATE] {name}: unexpected PassWall in NoPassWall build")

    img_prefix = metadata["image_prefix"]
    manifest_prefix = img_prefix if img_prefix.endswith(f"-{target}") else f"{img_prefix}-{target}"
    expected_checksums = {}
    nss_audited = 0
    for profile_id, profile in profiles.items():
        manifest_name = f"{manifest_prefix}-{profile_id}.manifest"
        packages = manifests.get(manifest_name) or manifests.get(f"{manifest_prefix}.manifest")
        if packages is None:
            raise RuntimeError(f"[ROM GATE] {profile_id}: missing device or target manifest")
        images = profile.get("images") or []
        if not images:
            raise RuntimeError(f"[ROM GATE] {profile_id}: no firmware images")
        for image in images:
            name = image["name"]
            if name not in files:
                raise RuntimeError(f"[ROM GATE] {profile_id}: missing image {name}")
            if image.get("size") is not None and os.path.getsize(files[name]) != image["size"]:
                raise RuntimeError(f"[ROM GATE] {profile_id}: unexpected size for {name}")
            digest = image["sha256"]
            if expected_checksums.setdefault(name, digest) != digest:
                raise RuntimeError(f"[ROM GATE] Conflicting checksums in profiles.json for {name}")

        image_names = [image["name"] for image in images]
        if profile_id == "wirelesstag_zx7981pd-stock":
            if not any(n.endswith("-wirelesstag_zx7981pd-stock-squashfs-factory.bin") for n in image_names):
                raise RuntimeError("[ROM GATE] wirelesstag_zx7981pd-stock: missing factory.bin (possible check-size truncation)")
            if not any(n.endswith("-wirelesstag_zx7981pd-stock-squashfs-sysupgrade.bin") for n in image_names):
                raise RuntimeError("[ROM GATE] wirelesstag_zx7981pd-stock: missing sysupgrade.bin")
        elif profile_id == "p2w_r619ac-64m":
            for suf in ("-p2w_r619ac-64m-squashfs-factory.ubi", "-p2w_r619ac-64m-squashfs-factory.bin", "-p2w_r619ac-64m-squashfs-sysupgrade.bin"):
                if not any(n.endswith(suf) for n in image_names):
                    raise RuntimeError(f"[ROM GATE] p2w_r619ac-64m: missing required artifact {suf}")
        elif profile_id == "p2w_r619ac-128m":
            for suf in ("-p2w_r619ac-128m-squashfs-factory.ubi", "-p2w_r619ac-128m-squashfs-sysupgrade.bin"):
                if not any(n.endswith(suf) for n in image_names):
                    raise RuntimeError(f"[ROM GATE] p2w_r619ac-128m: missing required artifact {suf}")
        elif profile_id == "sdmc_mt3053":
            if not any(name.endswith("-sdmc_mt3053-squashfs-sysupgrade.bin") for name in image_names):
                raise RuntimeError("[ROM GATE] sdmc_mt3053: missing sysupgrade.bin")
            if not has_pw:
                factory = next((files[name] for name in image_names if name.endswith("-sdmc_mt3053-factory.ubi")), None)
                if not factory or not 14 * 1024**2 <= os.path.getsize(factory) <= 33.5 * 1024**2:
                    raise RuntimeError("[ROM GATE] sdmc_mt3053: factory.ubi missing or outside 14–33.5 MiB")

        sysupg_tar = next(
            (
                files[image["name"]]
                for image in images
                if image.get("type") == "sysupgrade"
                and image["name"].endswith(("-squashfs-sysupgrade.bin", "-squashfs-sysupgrade.itb", "-sysupgrade.itb"))
            ),
            None,
        )
        need_sq_audit = (
            profile_id not in required_kernel_set
            and profile_id not in required_initramfs_set
            and (
                profile_id == "jdcloud_re-cs-02"
                or stack == "ppe"
                or (stack == "nss" and (prepare_only or profile_id in {"jdcloud_re-cs-02", "xiaomi_ax3600"} or nss_audited == 0))
            )
        )
        if need_sq_audit:
            if not sysupg_tar:
                raise RuntimeError(f"[ROM GATE] {profile_id}: missing squashfs-sysupgrade.bin for real SquashFS package audit")
            installed_pkgs, sq_files = read_squashfs_installed_packages(sysupg_tar)
            if profile_id == "jdcloud_re-cs-02":
                missing_athena = {"athena-led", "luci-app-athena-led"} - installed_pkgs
                if missing_athena:
                    raise RuntimeError(f"[ROM GATE] jdcloud_re-cs-02: missing Athena LED packages in SquashFS DB: {sorted(missing_athena)}")
                has_bin = "usr/sbin/athena-led" in sq_files
                has_menu = "usr/share/luci/menu.d/luci-app-athena-led.json" in sq_files
                if not (has_bin and has_menu):
                    raise RuntimeError(f"[ROM GATE] jdcloud_re-cs-02: Athena LED files missing in SquashFS rootfs (bin={has_bin}, menu={has_menu})")
            if stack == "ppe":
                if profile_id == "jdcloud_re-cs-08":
                    if "kmod-qcom-ppe" not in installed_pkgs:
                        raise RuntimeError("[ROM GATE] jdcloud_re-cs-08: missing kmod-qcom-ppe in SquashFS DB")
                    forb_er2 = {"kmod-ath12k", "wpad-mbedtls", "wpad-basic-mbedtls"} & installed_pkgs
                    if forb_er2:
                        raise RuntimeError(f"[ROM GATE] jdcloud_re-cs-08: wired ER2 MUST NOT install {sorted(forb_er2)}")
                elif profile_id in PPE_ATH12K_PROFILES:
                    miss_ppe = {"kmod-ath12k", "kmod-qcom-ppe", "wpad-mbedtls"} - installed_pkgs
                    if miss_ppe:
                        raise RuntimeError(f"[ROM GATE] {profile_id}: missing Wi-Fi 7 PPE packages in SquashFS DB: {sorted(miss_ppe)}")
                elif profile_id == "linksys_ln6001":
                    miss_ln = {"kmod-qcom-ppe", "wpad-mbedtls"} - installed_pkgs
                    if miss_ln:
                        raise RuntimeError(f"[ROM GATE] linksys_ln6001: missing PPE packages in SquashFS DB: {sorted(miss_ln)}")
            if stack == "nss":
                if "kmod-qca-nss-drv-wifi-meshmgr" in installed_pkgs:
                    raise RuntimeError(f"[ROM GATE] {profile_id}: forbidden kmod-qca-nss-drv-wifi-meshmgr found in SquashFS DB")
                miss_nss = {"kmod-qca-nss-drv", "kmod-qca-nss-ecm"} - installed_pkgs
                if miss_nss:
                    raise RuntimeError(f"[ROM GATE] {profile_id}: missing NSS packages in SquashFS DB: {sorted(miss_nss)}")
                nss_audited += 1
    print(f">> [ROM GATE PASS] Verified {len(profiles)} profiles and {len(manifests)} manifests (stack={stack}).", flush=True)
    return expected_checksums


def run_gh(args, timeout=300):
    return subprocess.run(
        ["gh", *args],
        text=True,
        capture_output=True,
        timeout=timeout,
    )


def is_retryable(stderr_text: str) -> bool:
    s = (stderr_text or "").lower()
    non_retryable = (
        "resource not accessible by integration",
        "bad credentials",
        "http 401",
        "insufficient scopes",
    )
    if any(m in s for m in non_retryable):
        return False
    if "http 422" in s and "already_exists" in s:
        return True
    markers = (
        "secondary rate limit",
        "abuse detection",
        "rate limit",
        "http 403",
        "http 409",
        "http 429",
        "http 500",
        "http 502",
        "http 503",
        "http 504",
        "bad gateway",
        "service unavailable",
        "gateway timeout",
        "tls handshake timeout",
        "connection reset",
        "unexpected eof",
        "eof",
        "timed out",
        "stream error",
    )
    return any(m in s for m in markers)


def run_with_backoff(desc: str, args, timeout=300) -> None:
    max_attempts = len(BACKOFF_SCHEDULE) + 1
    for attempt in range(1, max_attempts + 1):
        try:
            res = run_gh(args, timeout=timeout)
        except subprocess.TimeoutExpired:
            res = None
            err = f"Timeout after {timeout}s"
        else:
            if res.returncode == 0:
                return
            err = (res.stderr or res.stdout or "").strip()

        if attempt < max_attempts and (res is None or is_retryable(err)):
            wait_s = BACKOFF_SCHEDULE[attempt - 1] + random.uniform(1.0, 6.0)
            print(
                f"[WARN] {desc} failed (attempt {attempt}/{max_attempts}): {err[:240]} "
                f"-> sleeping {wait_s:.1f}s before retry...",
                flush=True,
            )
            time.sleep(wait_s)
            continue

        raise RuntimeError(f"{desc} failed after {attempt} attempt(s): {err}")


def ensure_draft_release(repo: str, tag: str, title: str, notes_file: str, source_sha: str) -> tuple[int, bool]:
    """Ensure a draft release exists strictly at `source_sha`.
    Returns `(release_id, already_published)`. If the release is already published at `source_sha`,
    the caller verifies remote asset names, sizes, `uploaded` state, and SHA-256 digests before
    treating a retried fallback as complete.
    """
    view_args = ["release", "view", tag, "--repo", repo, "--json", "databaseId,isDraft,targetCommitish"]
    response = run_gh(view_args, timeout=60)
    existing_release = response.returncode == 0
    existing_id = 0
    already_published = False
    if existing_release:
        existing = json.loads(response.stdout)
        existing_id = int(existing.get("databaseId") or 0)
        existing_commitish = (existing.get("targetCommitish") or "").strip().lower()
        if existing_commitish != source_sha:
            raise RuntimeError(
                f"Release {tag} already exists at {existing_commitish or 'unknown'} (expected exact source_sha {source_sha})"
            )
        already_published = not bool(existing.get("isDraft"))
    elif "release not found" not in response.stderr.lower():
        raise RuntimeError(f"Could not check release {tag}: {response.stderr.strip()}")

    # GitHub ignores --target when the tag already exists.
    tag_response = run_gh(["api", f"repos/{repo}/git/ref/tags/{tag}"], timeout=60)
    if tag_response.returncode == 0:
        target = json.loads(tag_response.stdout)["object"]
        if target["type"] != "commit" or target["sha"].lower() != source_sha:
            raise RuntimeError(f"Tag {tag} already exists and does not point to {source_sha}")
    elif "HTTP 404" in tag_response.stderr:
        if already_published:
            raise RuntimeError(f"Published release {tag} is missing required Git tag ref pointing to {source_sha}")
    else:
        raise RuntimeError(f"Could not check tag {tag}: {tag_response.stderr.strip()}")
    if existing_release:
        return existing_id, already_published

    notes_args = ["--notes-file", notes_file] if os.path.isfile(notes_file) else ["--notes", title]
    create_args = ["release", "create", tag, "--repo", repo, "--draft", "--target", source_sha, "--title", title, *notes_args]
    max_attempts = len(BACKOFF_SCHEDULE) + 1
    resumed_id = 0
    for attempt in range(1, max_attempts + 1):
        verify_fallback_producer_fresh(repo)
        try:
            cres = run_gh(create_args, timeout=120)
        except subprocess.TimeoutExpired:
            cres = None
            cerr = "Timeout after 120s"
        else:
            if cres.returncode == 0:
                break
            cerr = (cres.stderr or cres.stdout or "").strip()
        reread = run_gh(view_args, timeout=60)
        if reread.returncode == 0:
            rmeta = json.loads(reread.stdout)
            rid = int(rmeta.get("databaseId") or 0)
            rcommit = (rmeta.get("targetCommitish") or "").strip().lower()
            ris_draft = bool(rmeta.get("isDraft"))
            rtag = run_gh(["api", f"repos/{repo}/git/ref/tags/{tag}"], timeout=60)
            rtag_ok = False
            if rtag.returncode == 0:
                rtag_data = json.loads(rtag.stdout)
                if isinstance(rtag_data, dict):
                    robj = rtag_data.get("object") or {}
                    rsha = (robj.get("sha") or "").lower()
                    if robj.get("type") == "tag" and rsha:
                        rt_deref = run_gh(["api", f"repos/{repo}/git/tags/{rsha}"], timeout=60)
                        if rt_deref.returncode == 0:
                            rsha = ((json.loads(rt_deref.stdout).get("object") or {}).get("sha") or "").lower()
                    rtag_ok = rsha == source_sha
            if rid > 0 and rcommit == source_sha and ris_draft and (rtag_ok or "HTTP 404" in rtag.stderr):
                resumed_id = rid
                break
            raise RuntimeError(f"Release {tag} appeared during create with unexpected state (id={rid}, draft={ris_draft}, sha={rcommit})")
        if attempt < max_attempts and (cres is None or is_retryable(cerr)):
            wait_s = BACKOFF_SCHEDULE[attempt - 1]
            print(f"[WARN] create draft release {tag} failed (attempt {attempt}/{max_attempts}): {cerr[:240]} -> sleeping {wait_s}s...", flush=True)
            time.sleep(wait_s)
            continue
        raise RuntimeError(f"create draft release {tag} failed after {attempt} attempt(s): {cerr}")
    if resumed_id > 0:
        return resumed_id, False
    created = run_gh(view_args, timeout=60)
    if created.returncode != 0:
        raise RuntimeError(f"Created draft release {tag} could not be verified: {created.stderr.strip()}")
    created_meta = json.loads(created.stdout)
    if (created_meta.get("targetCommitish") or "").strip().lower() != source_sha:
        raise RuntimeError(f"Created draft release {tag} target mismatch (expected {source_sha})")
    return int(created_meta.get("databaseId") or 0), False


MIN_FW_IMAGE_BYTES = 4 * 1024 * 1024
MIN_KERNEL_IMAGE_BYTES = 1 * 1024 * 1024
SPLIT_KERNEL_RE = re.compile(r"-squashfs-kernel\d*\.bin$", re.I)
FW_IMAGE_RE = re.compile(
    r"(?:-squashfs-[^/]+|-(?:factory|sysupgrade|initramfs[^/]*)\.(?:bin|itb|ubi|trx|img|img\.gz))$",
    re.I,
)


def is_corrupt_tiny_firmware(path: str) -> bool:
    name = os.path.basename(path)
    if SPLIT_KERNEL_RE.search(name):
        return os.path.getsize(path) < MIN_KERNEL_IMAGE_BYTES
    return bool(FW_IMAGE_RE.search(name)) and os.path.getsize(path) < MIN_FW_IMAGE_BYTES


def collect_assets(fw_dir: str):
    if not os.path.isdir(fw_dir):
        raise RuntimeError(f"FIRMWARE_DIR does not exist: {fw_dir}")

    referenced_imgs = _load_referenced_profile_images(fw_dir)
    meta_first = []
    fw_files = []
    for name in sorted(os.listdir(fw_dir)):
        if name in SKIP_NAMES or name == "sha256sums" or name.startswith(".") or name.endswith(".tmp"):
            continue
        full = os.path.join(fw_dir, name)
        # Skip u-boot-* subdirectories and symlinks to directories; keep regular files only
        if not os.path.isfile(full):
            continue
        if os.path.getsize(full) == 0:
            continue
        if ORPHAN_RAM_BL2_RE.search(name) and name not in referenced_imgs:
            print(f"  [SKIP-ORPHAN-BL2] Excluding SoC-level orphan RAM preloader from upload: {name}", flush=True)
            continue
        if is_corrupt_tiny_firmware(full):
            print(f"  [SKIP-TINY] Ignoring broken sub-4MB firmware file: {name} ({os.path.getsize(full)} bytes)", flush=True)
            continue
        if name == "profiles.json" or name.endswith(".manifest") or name.endswith(".buildinfo"):
            meta_first.append(full)
        else:
            fw_files.append(full)
    return meta_first + fw_files


def _fetch_remote_release_assets(repo: str, release_id: int) -> list[dict]:
    if release_id <= 0:
        raise RuntimeError("Missing numeric release_id for remote asset verification")
    max_attempts = len(BACKOFF_SCHEDULE) + 1
    res = None
    err = ""
    for attempt in range(1, max_attempts + 1):
        try:
            res = run_gh(["api", f"repos/{repo}/releases/{release_id}/assets?per_page=100", "--paginate"], timeout=90)
        except subprocess.TimeoutExpired:
            res = None
            err = "Timeout after 90s"
        else:
            if res.returncode == 0:
                raw = (res.stdout or "").strip()
                if not raw:
                    return []
                dec = json.JSONDecoder()
                idx = 0
                items: list[dict] = []
                while idx < len(raw):
                    while idx < len(raw) and raw[idx].isspace():
                        idx += 1
                    if idx >= len(raw):
                        break
                    obj, idx = dec.raw_decode(raw, idx)
                    if isinstance(obj, list):
                        items.extend(obj)
                return items
            err = (res.stderr or res.stdout or "").strip()
        if attempt < max_attempts and (res is None or is_retryable(err)):
            time.sleep(BACKOFF_SCHEDULE[attempt - 1])
            continue
        raise RuntimeError(f"Could not inspect remote release assets (id={release_id}): {err}")
    return []


def verify_remote_assets(
    repo: str,
    tag: str,
    release_id: int,
    expected_meta: dict[str, tuple[int, str]],
    allow_prune: bool = True,
) -> None:
    remote_assets = _fetch_remote_release_assets(repo, release_id)
    remote_by_name = {a["name"]: a for a in remote_assets if a.get("name")}
    expected_names = set(expected_meta)
    stale = sorted(set(remote_by_name) - expected_names)
    if stale:
        if not allow_prune:
            raise RuntimeError(f"[ROM GATE] Published release {tag} has unexpected asset(s): {', '.join(stale)}")
        for name in stale:
            print(f">> Pruning stale draft asset before publish: {name}", flush=True)
            aid = remote_by_name[name].get("id")
            if aid:
                run_with_backoff(
                    f"delete stale asset {name} (id={aid})",
                    ["api", "-X", "DELETE", f"repos/{repo}/releases/assets/{aid}"],
                    timeout=120,
                )
            else:
                run_with_backoff(
                    f"delete stale asset {name}",
                    ["release", "delete-asset", tag, name, "--repo", repo, "--yes"],
                    timeout=120,
                )
        remote_assets = _fetch_remote_release_assets(repo, release_id)
        remote_by_name = {a["name"]: a for a in remote_assets if a.get("name")}
        remaining_stale = sorted(set(remote_by_name) - expected_names)
        if remaining_stale:
            raise RuntimeError(f"[ROM GATE] Remote draft {tag} still has stale asset(s): {', '.join(remaining_stale)}")
    bad_state = [a["name"] for a in remote_assets if str(a.get("state") or "").lower() != "uploaded"]
    if bad_state:
        raise RuntimeError(f"[ROM GATE] Remote release {tag} has non-uploaded asset state: {', '.join(sorted(bad_state))}")
    missing = sorted(expected_names - set(remote_by_name))
    if missing:
        raise RuntimeError(f"[ROM GATE] Remote release {tag} missing expected asset(s): {', '.join(missing)}")
    size_mismatch = [n for n, (sz, _) in expected_meta.items() if int(remote_by_name[n].get("size", -1)) != sz]
    if size_mismatch:
        raise RuntimeError(f"[ROM GATE] Remote release {tag} asset size mismatch: {', '.join(sorted(size_mismatch))}")
    digest_mismatch = [
        n
        for n, (_, sha) in expected_meta.items()
        if str(remote_by_name[n].get("digest") or "").strip().lower() != f"sha256:{sha}"
    ]
    if digest_mismatch:
        raise RuntimeError(f"[ROM GATE] Remote release {tag} asset SHA-256 mismatch: {', '.join(sorted(digest_mismatch))}")


def _delete_remote_asset_by_id(repo: str, asset_id: int, fname: str) -> None:
    if asset_id <= 0:
        return
    res = run_gh(["api", "-X", "DELETE", f"repos/{repo}/releases/assets/{asset_id}"], timeout=90)
    if res.returncode != 0 and "http 404" not in (res.stderr or "").lower():
        run_with_backoff(
            f"delete conflicting asset {fname} (id={asset_id})",
            ["api", "-X", "DELETE", f"repos/{repo}/releases/assets/{asset_id}"],
            timeout=90,
        )


def _pace_upload_start(min_interval: float) -> None:
    global _NEXT_UPLOAD_TS
    if min_interval <= 0:
        return
    with _UPLOAD_PACE_LOCK:
        now = time.monotonic()
        wait = _NEXT_UPLOAD_TS - now
        _NEXT_UPLOAD_TS = max(now, _NEXT_UPLOAD_TS) + min_interval
    if wait > 0:
        time.sleep(wait)


def _parse_retry_after_seconds(hdr_text: str) -> float:
    for ln in (hdr_text or "").splitlines():
        k, sep, v = ln.partition(":")
        if sep and k.strip().lower() == "retry-after":
            val = v.strip()
            if val.isdigit():
                return min(float(val), 300.0)
    return 0.0


def _upload_single_asset_by_release_id(
    repo: str,
    release_id: int,
    filepath: str,
    expected_meta: dict[str, tuple[int, str]],
    remote_by_name: dict[str, dict],
    min_interval: float = 0.0,
) -> None:
    fname = os.path.basename(filepath)
    exp_size, exp_sha = expected_meta.get(fname, (os.path.getsize(filepath), ""))
    with _REMOTE_MAP_LOCK:
        existing = remote_by_name.get(fname)
    if existing:
        ex_state = str(existing.get("state") or "").lower()
        ex_size = int(existing.get("size", -1))
        ex_dig = str(existing.get("digest") or "").strip().lower()
        if ex_state == "uploaded" and ex_size == exp_size and (not exp_sha or ex_dig == f"sha256:{exp_sha}"):
            return
        _delete_remote_asset_by_id(repo, int(existing.get("id") or 0), fname)
        with _REMOTE_MAP_LOCK:
            remote_by_name.pop(fname, None)

    qname = urllib.parse.quote(fname, safe="")
    upload_url = f"https://uploads.github.com/repos/{repo}/{f'releases/{release_id}/assets'}?name={qname}"
    max_attempts = len(BACKOFF_SCHEDULE) + 1
    with tempfile.NamedTemporaryFile(prefix="gh_up_", suffix=".json", delete=False) as tf:
        resp_file = tf.name
    hdr_file = f"{resp_file}.hdr"
    try:
        for attempt in range(1, max_attempts + 1):
            token = (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()
            if not token:
                raise RuntimeError("Missing GH_TOKEN/GITHUB_TOKEN for direct release asset upload")
            _pace_upload_start(min_interval)
            try:
                cres = subprocess.run(
                    [
                        "curl",
                        "-sS",
                        "--connect-timeout",
                        "20",
                        "--max-time",
                        "300",
                        "-D",
                        hdr_file,
                        "-o",
                        resp_file,
                        "-w",
                        "%{http_code}",
                        "-X",
                        "POST",
                        "-K",
                        "-",
                        "-H",
                        "Accept: application/vnd.github+json",
                        "-H",
                        "X-GitHub-Api-Version: 2022-11-28",
                        "-H",
                        "Content-Type: application/octet-stream",
                        "--upload-file",
                        filepath,
                        upload_url,
                    ],
                    input=f'header = "Authorization: Bearer {token}"\n',
                    capture_output=True,
                    text=True,
                    timeout=320,
                )
                http_code = (cres.stdout or "").strip()
                body_txt = ""
                hdr_txt = ""
                if os.path.isfile(resp_file):
                    with open(resp_file, "r", encoding="utf-8", errors="replace") as rf:
                        body_txt = rf.read().strip()
                if os.path.isfile(hdr_file):
                    with open(hdr_file, "r", encoding="utf-8", errors="replace") as hf:
                        hdr_txt = hf.read()
            except subprocess.TimeoutExpired:
                cres = None
                http_code = "000"
                body_txt = "Timeout after 320s"
                hdr_txt = ""

            if cres is not None and cres.returncode == 0 and http_code in ("200", "201"):
                try:
                    asset_obj = json.loads(body_txt) if body_txt else {}
                except Exception:
                    asset_obj = {}
                state = str(asset_obj.get("state") or "").lower()
                if state == "uploaded":
                    with _REMOTE_MAP_LOCK:
                        remote_by_name[fname] = asset_obj
                    return
                bad_id = int(asset_obj.get("id") or 0)
                if bad_id > 0:
                    _delete_remote_asset_by_id(repo, bad_id, fname)
                err = f"HTTP {http_code} returned non-uploaded state={state!r}"
            else:
                stderr_part = (cres.stderr or "").strip() if cres is not None else ""
                err = f"HTTP {http_code} {stderr_part} {body_txt[:240]}".strip()

            if "422" in http_code or "already_exists" in body_txt.lower():
                fresh_assets = _fetch_remote_release_assets(repo, release_id)
                with _REMOTE_MAP_LOCK:
                    for a in fresh_assets:
                        if a.get("name"):
                            remote_by_name[str(a["name"])] = a
                    conflict = remote_by_name.pop(fname, None)
                if conflict:
                    _delete_remote_asset_by_id(repo, int(conflict.get("id") or 0), fname)

            if attempt < max_attempts and (
                cres is None
                or http_code in ("000", "408", "409", "422", "429", "500", "502", "503", "504")
                or is_retryable(err)
                or "non-uploaded state" in err
            ):
                ra_sec = _parse_retry_after_seconds(hdr_txt)
                base_wait = 3.0 if http_code == "422" else float(BACKOFF_SCHEDULE[attempt - 1])
                wait_s = max(base_wait, ra_sec) + random.uniform(0.5, 4.0)
                print(
                    f"[WARN] upload {fname} -> release_id={release_id} failed (attempt {attempt}/{max_attempts}): "
                    f"{err[:220]} -> sleeping {wait_s:.1f}s before retry...",
                    flush=True,
                )
                time.sleep(wait_s)
                continue
            raise RuntimeError(f"upload asset {fname} (release_id={release_id}) failed after {attempt} attempt(s): {err}")
    finally:
        for tmp_f in (resp_file, hdr_file):
            try:
                os.remove(tmp_f)
            except OSError:
                pass


def upload_batch(
    repo: str,
    tag: str,
    release_id: int,
    batch_paths,
    batch_idx: int,
    total_batches: int,
    expected_meta: dict[str, tuple[int, str]] | None = None,
    remote_by_name: dict[str, dict] | None = None,
) -> None:
    if release_id <= 0:
        desc = f"upload batch {batch_idx}/{total_batches} ({len(batch_paths)} files)"
        run_with_backoff(desc, ["release", "upload", tag, *batch_paths, "--clobber", "--repo", repo], timeout=600)
        return
    exp_map = expected_meta if expected_meta is not None else {}
    rem_map = remote_by_name if remote_by_name is not None else {}
    upload_threads = max(1, min(6, int(os.environ.get("DOANDUY_ASSET_UPLOAD_THREADS", str(DEFAULT_ASSET_UPLOAD_THREADS)))))
    min_interval = max(0.0, float(os.environ.get("DOANDUY_UPLOAD_INTERVAL", str(DEFAULT_UPLOAD_START_INTERVAL))))
    if upload_threads <= 1 or len(batch_paths) <= 1:
        for fp in batch_paths:
            _upload_single_asset_by_release_id(repo, release_id, fp, exp_map, rem_map, min_interval=min_interval)
        return

    done_cnt = 0
    total_files = len(batch_paths)
    with ThreadPoolExecutor(max_workers=min(upload_threads, total_files)) as pool:
        futs = {
            pool.submit(_upload_single_asset_by_release_id, repo, release_id, fp, exp_map, rem_map, min_interval): fp
            for fp in batch_paths
        }
        for fut in as_completed(futs):
            fut.result()
            done_cnt += 1
            if done_cnt == total_files or done_cnt % 40 == 0:
                print(f"   [{tag}] Uploaded {done_cnt}/{total_files} asset(s) to release_id={release_id}...", flush=True)


def resolve_notes_file(fw_dir: str, notes_file: str) -> str:
    if not os.path.isfile(notes_file):
        cand = os.path.join(fw_dir, os.path.basename(notes_file))
        if os.path.isfile(cand):
            return cand
    return notes_file


def stage_fallback() -> int:
    fw_dir = (os.environ.get("FIRMWARE_DIR") or os.environ.get("FIRMWARE") or "").strip()
    repo = (os.environ.get("GH_REPO") or os.environ.get("GITHUB_REPOSITORY") or "").strip()
    tag = (os.environ.get("RELEASE_TAG") or "").strip()
    source_sha = os.environ.get("RELEASE_SOURCE_SHA", "").strip().lower()
    passwall = os.environ.get("RELEASE_PASSWALL", "").strip().lower()
    if not repo or not tag or not fw_dir or not os.path.isdir(fw_dir) or not SOURCE_SHA_RE.fullmatch(source_sha) or passwall not in {"true", "false"}:
        raise RuntimeError("[FALLBACK] Incomplete metadata while staging fallback payload")

    notes_src = resolve_notes_file(fw_dir, (os.environ.get("RELEASE_NOTES_FILE") or "release_notes.md").strip())
    notes_dst = os.path.join(fw_dir, "release_notes.md")
    if os.path.isfile(notes_src):
        if os.path.abspath(notes_src) != os.path.abspath(notes_dst):
            import shutil
            shutil.copyfile(notes_src, notes_dst)
    elif not os.path.isfile(notes_dst):
        with open(notes_dst, "w", encoding="utf-8", newline="\n") as nf:
            nf.write((os.environ.get("RELEASE_TITLE") or tag).strip() + "\n")

    meta = {k: os.environ.get(k, "") for k in FALLBACK_KEYS}
    meta["GH_REPO"] = repo
    meta["RELEASE_TAG"] = tag
    meta["RELEASE_TITLE"] = (os.environ.get("RELEASE_TITLE") or tag).strip()
    meta["RELEASE_SOURCE_SHA"] = source_sha
    meta["RELEASE_PASSWALL"] = passwall
    expected_stack = (os.environ.get("EXPECTED_BUILD_STACK") or "").strip().lower()
    if expected_stack not in VALID_BUILD_STACKS:
        raise RuntimeError(f"[STAGE] Missing or invalid EXPECTED_BUILD_STACK={expected_stack!r}")
    meta["EXPECTED_BUILD_STACK"] = expected_stack
    meta_path = os.path.join(fw_dir, FALLBACK_META_NAME)
    with open(meta_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(meta, f, indent=2)
        f.write("\n")

    cs_path = os.path.join(fw_dir, "sha256sums")
    prof_path = os.path.join(fw_dir, "profiles.json")
    for req_f in (cs_path, prof_path, meta_path, notes_dst):
        if not os.path.isfile(req_f):
            raise RuntimeError(f"[STAGE] Missing required staged control file: {req_f}")
    tag_m = re.fullmatch(r"(.+)-\d{4}\.\d{2}\.\d{2}-\d{4}-r(\d+)-a(\d+)", tag)
    if not tag_m:
        raise RuntimeError(f"[STAGE] Malformed RELEASE_TAG for receipt: {tag!r}")
    release_branch = (os.environ.get("RELEASE_BRANCH") or "").strip()
    candidate_ref = (os.environ.get("CANDIDATE_REF") or "").strip()
    if candidate_ref:
        if not release_branch or not re.fullmatch(
            rf"refs/(?:sync-trials|device-trials|autofix|modem-trials)/{re.escape(release_branch)}/[A-Za-z0-9._-]+",
            candidate_ref,
        ):
            raise RuntimeError(f"[STAGE] Invalid CANDIDATE_REF {candidate_ref!r} for branch {release_branch!r}")
    receipt = {
        "v": 2,
        "repo": repo,
        "branch": release_branch,
        "source_sha": source_sha,
        "run_id": tag_m.group(2),
        "run_attempt": tag_m.group(3),
        "tag_prefix": tag_m.group(1),
        "tag": tag,
        "expected_stack": expected_stack,
        "sha256sums_sha256": sha256_file_hex(cs_path),
        "fallback_meta_sha256": sha256_file_hex(meta_path),
        "release_notes_sha256": sha256_file_hex(notes_dst),
        "profiles_sha256": sha256_file_hex(prof_path),
    }
    if candidate_ref:
        receipt["candidate_ref"] = candidate_ref
    print("TRUSTED_FALLBACK_RECEIPT=" + json.dumps(receipt, separators=(",", ":"), sort_keys=True), flush=True)
    print(f">> Staged fallback release payload for {tag} in {fw_dir}", flush=True)
    return 0


def load_fallback_env(fallback_dir: str) -> None:
    receipt_file = (os.environ.get("EXPECTED_PRODUCER_RECEIPT_FILE") or "").strip()
    expected_sha = (os.environ.get("EXPECTED_RELEASE_SOURCE_SHA") or "").strip().lower()
    if not receipt_file or not os.path.isfile(receipt_file):
        raise RuntimeError(f"[FALLBACK] Missing required EXPECTED_PRODUCER_RECEIPT_FILE: {receipt_file!r}")
    if not SOURCE_SHA_RE.fullmatch(expected_sha):
        raise RuntimeError(f"[FALLBACK] Missing or invalid EXPECTED_RELEASE_SOURCE_SHA: {expected_sha!r}")
    with open(receipt_file, encoding="utf-8") as rf:
        receipt = json.load(rf)
    if not isinstance(receipt, dict) or receipt.get("v") != 2:
        raise RuntimeError(f"[FALLBACK] Invalid producer receipt version in {receipt_file}")

    cs_path = os.path.join(fallback_dir, "sha256sums")
    meta_path = os.path.join(fallback_dir, FALLBACK_META_NAME)
    notes_path = os.path.join(fallback_dir, "release_notes.md")
    prof_path = os.path.join(fallback_dir, "profiles.json")
    for key, fpath in (
        ("sha256sums_sha256", cs_path),
        ("fallback_meta_sha256", meta_path),
        ("release_notes_sha256", notes_path),
        ("profiles_sha256", prof_path),
    ):
        want_hex = str(receipt.get(key) or "").strip().lower()
        if not SHA256_HEX_RE.fullmatch(want_hex):
            raise RuntimeError(f"[FALLBACK] Receipt missing valid {key}")
        if not os.path.isfile(fpath):
            raise RuntimeError(f"[FALLBACK] Missing staged control file: {fpath}")
        got_hex = sha256_file_hex(fpath)
        if got_hex != want_hex:
            raise RuntimeError(f"[FALLBACK] Control file digest mismatch for {os.path.basename(fpath)}: expected {want_hex}, got {got_hex}")

    with open(meta_path, encoding="utf-8") as f:
        meta = json.load(f)
    if not isinstance(meta, dict):
        raise RuntimeError(f"[FALLBACK] Invalid metadata object in {meta_path}")
    expected_repo = (os.environ.get("GITHUB_REPOSITORY") or "").strip()
    meta_repo = str(meta.get("GH_REPO", "")).strip()
    rec_repo = str(receipt.get("repo", "")).strip()
    if not meta_repo or rec_repo.lower() != meta_repo.lower() or (expected_repo and meta_repo.lower() != expected_repo.lower()):
        raise RuntimeError(f"[FALLBACK] GH_REPO mismatch: receipt={rec_repo!r}, metadata={meta_repo!r}, workflow={expected_repo!r}")
    meta_sha = str(meta.get("RELEASE_SOURCE_SHA", "")).strip().lower()
    rec_sha = str(receipt.get("source_sha", "")).strip().lower()
    if meta_sha != expected_sha or rec_sha != expected_sha:
        raise RuntimeError(f"[FALLBACK] RELEASE_SOURCE_SHA mismatch: receipt={rec_sha!r}, metadata={meta_sha!r}, workflow={expected_sha!r}")

    meta_tag = str(meta.get("RELEASE_TAG", "")).strip()
    rec_tag = str(receipt.get("tag", "")).strip()
    expected_tag = (os.environ.get("EXPECTED_RELEASE_TAG") or "").strip()
    if not meta_tag or meta_tag != rec_tag or (expected_tag and meta_tag != expected_tag):
        raise RuntimeError(f"[FALLBACK] RELEASE_TAG mismatch: receipt={rec_tag!r}, metadata={meta_tag!r}, workflow={expected_tag!r}")
    meta_branch = str(meta.get("RELEASE_BRANCH", "")).strip()
    rec_branch = str(receipt.get("branch", "")).strip()
    if meta_branch != rec_branch:
        raise RuntimeError(f"[FALLBACK] RELEASE_BRANCH mismatch: receipt={rec_branch!r}, metadata={meta_branch!r}")
    meta_stack = str(meta.get("EXPECTED_BUILD_STACK", "")).strip().lower()
    rec_stack = str(receipt.get("expected_stack", "")).strip().lower()
    if meta_stack not in VALID_BUILD_STACKS or meta_stack != rec_stack:
        raise RuntimeError(f"[FALLBACK] EXPECTED_BUILD_STACK mismatch: receipt={rec_stack!r}, metadata={meta_stack!r}")

    expected_run_id = (os.environ.get("EXPECTED_FALLBACK_RUN_ID") or "").strip()
    expected_attempt = (os.environ.get("EXPECTED_FALLBACK_ATTEMPT") or "").strip()
    expected_prefix = (os.environ.get("EXPECTED_FALLBACK_PREFIX") or "").strip()
    if expected_prefix:
        pm = re.fullmatch(r"(.+)-\d{4}\.\d{2}\.\d{2}-\d{4}-r(\d+)-a(\d+)", meta_tag)
        if not pm or pm.group(1) != expected_prefix or str(receipt.get("tag_prefix", "")) != expected_prefix:
            raise RuntimeError(f"[FALLBACK] RELEASE_TAG {meta_tag!r} prefix disagrees with expected {expected_prefix!r}")
    if expected_run_id:
        rm = re.search(r"-r(\d+)-a(\d+)$", meta_tag)
        if not rm or rm.group(1) != expected_run_id or str(receipt.get("run_id", "")) != expected_run_id:
            raise RuntimeError(f"[FALLBACK] RELEASE_TAG {meta_tag!r} does not match producing run ID {expected_run_id}")
        if expected_attempt and (rm.group(2) != expected_attempt or str(receipt.get("run_attempt", "")) != expected_attempt):
            raise RuntimeError(f"[FALLBACK] RELEASE_TAG {meta_tag!r} attempt disagrees with artifact attempt {expected_attempt}")
        if not meta_branch or not SOURCE_SHA_RE.fullmatch(meta_sha):
            raise RuntimeError("[FALLBACK] Missing RELEASE_BRANCH or valid RELEASE_SOURCE_SHA in fallback metadata")
        cand_ref = (os.environ.get("EXPECTED_CANDIDATE_REF") or "").strip()
        if cand_ref:
            if not re.fullmatch(rf"refs/(?:sync-trials|device-trials|autofix|modem-trials)/{re.escape(meta_branch)}/[A-Za-z0-9._-]+", cand_ref):
                raise RuntimeError(f"[FALLBACK] Invalid EXPECTED_CANDIDATE_REF {cand_ref!r} for branch {meta_branch!r}")
            ref_api = f"repos/{meta_repo}/git/ref/{cand_ref.removeprefix('refs/')}"
            ref_res = run_gh(["api", ref_api], timeout=60)
            if ref_res.returncode != 0:
                raise RuntimeError(f"[FALLBACK] Could not verify candidate ref {cand_ref}: {ref_res.stderr.strip()}")
            ref_sha = str((json.loads(ref_res.stdout).get("object") or {}).get("sha") or "").strip().lower()
            if ref_sha != meta_sha:
                raise RuntimeError(f"[FALLBACK] Candidate ref {cand_ref} points to {ref_sha!r}, expected {meta_sha!r}")
        else:
            cmp_res = run_gh(["api", f"repos/{meta_repo}/compare/{meta_sha}...{meta_branch}"], timeout=60)
            if cmp_res.returncode != 0:
                raise RuntimeError(f"[FALLBACK] Could not verify {meta_sha} on {meta_branch}: {cmp_res.stderr.strip()}")
            cmp_status = json.loads(cmp_res.stdout).get("status", "")
            if cmp_status not in {"identical", "ahead"}:
                raise RuntimeError(f"[FALLBACK] Commit {meta_sha} is not on branch {meta_branch} (compare status={cmp_status!r})")
        run_branch = (os.environ.get("EXPECTED_FALLBACK_RUN_BRANCH") or "").strip()
        run_sha = (os.environ.get("EXPECTED_FALLBACK_RUN_SHA") or "").strip().lower()
        if run_branch and run_branch == meta_branch and SOURCE_SHA_RE.fullmatch(run_sha) and meta_sha != run_sha:
            raise RuntimeError(f"[FALLBACK] Same-branch run {expected_run_id} head_sha={run_sha} disagrees with metadata {meta_sha}")
    for k in FALLBACK_KEYS:
        os.environ[k] = str(meta.get(k, ""))
    os.environ["FIRMWARE_DIR"] = fallback_dir
    os.environ["RELEASE_NOTES_FILE"] = notes_path


def verify_published_release(repo: str, tag: str, release_id: int, source_sha: str) -> None:
    verify_delays = (2, 4, 8, 12, 20)
    post_tag = None
    last_err = ""
    for attempt in range(len(verify_delays) + 1):
        try:
            post_tag = run_gh(["api", f"repos/{repo}/git/ref/tags/{tag}"], timeout=60)
        except subprocess.TimeoutExpired:
            post_tag = None
            last_err = "Timeout after 60s"
        else:
            if post_tag.returncode == 0:
                break
            last_err = (post_tag.stderr or post_tag.stdout or "").strip()
            if "http 404" not in last_err.lower() and not is_retryable(last_err):
                raise RuntimeError(f"Release tag ref check failed for {tag}: {last_err}")
        if attempt < len(verify_delays):
            wait_s = verify_delays[attempt]
            print(f"[WARN] verify tag ref {tag} transient ({last_err[:160]}) -> retry in {wait_s}s...", flush=True)
            time.sleep(wait_s)
    if post_tag is None or post_tag.returncode != 0:
        raise RuntimeError(f"Release tag ref check failed for {tag}: {last_err}")
    post_tag_obj = json.loads(post_tag.stdout)["object"]
    if post_tag_obj["type"] != "commit" or post_tag_obj["sha"].lower() != source_sha:
        raise RuntimeError(f"Release tag {tag} does not point to {source_sha}")

    post_rel = None
    post_rel_obj = None
    last_err = ""
    for attempt in range(len(verify_delays) + 1):
        try:
            post_rel = run_gh(["api", f"repos/{repo}/releases/{release_id}"], timeout=60)
        except subprocess.TimeoutExpired:
            post_rel = None
            last_err = "Timeout after 60s"
        else:
            if post_rel.returncode == 0:
                post_rel_obj = json.loads(post_rel.stdout)
                if post_rel_obj.get("draft") is False:
                    break
                last_err = f"draft={post_rel_obj.get('draft')!r} (waiting for publish propagation)"
            else:
                last_err = (post_rel.stderr or post_rel.stdout or "").strip()
                if "http 404" not in last_err.lower() and not is_retryable(last_err):
                    raise RuntimeError(f"Release state verification failed for id={release_id}: {last_err}")
        if attempt < len(verify_delays):
            wait_s = verify_delays[attempt]
            print(f"[WARN] verify release id={release_id} transient ({last_err[:160]}) -> retry in {wait_s}s...", flush=True)
            time.sleep(wait_s)
    if post_rel is None or post_rel.returncode != 0 or post_rel_obj is None:
        raise RuntimeError(f"Release state verification failed for id={release_id}: {last_err}")
    if (
        post_rel_obj.get("draft") is not False
        or post_rel_obj.get("tag_name") != tag
        or (post_rel_obj.get("target_commitish") or "").strip().lower() != source_sha
    ):
        raise RuntimeError(f"Release state mismatch for {tag} (id={release_id})")


def _fetch_run_state(repo: str, run_id: str, env: dict) -> tuple[str, int]:
    run_res = subprocess.run(
        ["gh", "api", f"repos/{repo}/actions/runs/{run_id}"],
        capture_output=True, text=True, timeout=60, env=env,
    )
    if run_res.returncode != 0:
        raise RuntimeError(f"[FALLBACK] Could not refresh producing run {run_id}: {run_res.stderr.strip()}")
    run_obj = json.loads(run_res.stdout)
    return str(run_obj.get("status") or ""), int(run_obj.get("run_attempt") or 0)


def verify_fallback_producer_fresh(repo: str) -> None:
    """For manual fallback recovery, re-verify producing run is completed and artifact matches newest Build [prefix] execution (before & after job scan)."""
    run_id = (os.environ.get("EXPECTED_FALLBACK_RUN_ID") or "").strip()
    exp_att_s = (os.environ.get("EXPECTED_FALLBACK_ATTEMPT") or "").strip()
    exp_pref = (os.environ.get("EXPECTED_FALLBACK_PREFIX") or "").strip()
    if not (run_id and exp_att_s and exp_pref):
        return
    exp_att = int(exp_att_s)
    env = os.environ.copy()
    if env.get("ART_TOKEN"):
        env["GH_TOKEN"] = env["ART_TOKEN"]

    status_before, latest_att_before = _fetch_run_state(repo, run_id, env)
    if status_before != "completed" or latest_att_before < exp_att:
        raise RuntimeError(
            f"[FALLBACK] Refusing release mutation for run {run_id}: status={status_before!r} latest_attempt={latest_att_before} (expected completed & >= {exp_att})"
        )

    best = None
    for att in range(1, latest_att_before + 1):
        jres = subprocess.run(
            ["gh", "api", "--paginate", f"repos/{repo}/actions/runs/{run_id}/attempts/{att}/jobs?per_page=100"],
            capture_output=True, text=True, timeout=60, env=env,
        )
        if jres.returncode != 0:
            raise RuntimeError(f"[FALLBACK] Could not refresh attempt {att} jobs for run {run_id}: {jres.stderr.strip()}")
        dec, idx, s = json.JSONDecoder(), 0, jres.stdout.strip()
        while idx < len(s):
            while idx < len(s) and s[idx].isspace():
                idx += 1
            if idx >= len(s):
                break
            page, idx = dec.raw_decode(s, idx)
            for job in (page.get("jobs", []) if isinstance(page, dict) else []):
                m = re.match(r"^Build\s+\[([A-Za-z0-9._-]+)\]", str(job.get("name") or ""))
                if m and m.group(1) == exp_pref:
                    jatt = int(job.get("run_attempt") or att)
                    conc = str(job.get("conclusion") or "")
                    if best is None or jatt >= best[0]:
                        best = (jatt, conc)
    if best is None or best[1] != "success" or best[0] != exp_att:
        raise RuntimeError(
            f"[FALLBACK] Artifact for Build [{exp_pref}] attempt {exp_att} superseded or not successful (newest={best!r})"
        )

    status_after, latest_att_after = _fetch_run_state(repo, run_id, env)
    if status_after != "completed" or latest_att_after != latest_att_before:
        raise RuntimeError(
            f"[FALLBACK] Producing run {run_id} changed during job scan: status={status_after!r} attempt={latest_att_after} (was {latest_att_before})"
        )


def _create_tag_ref_pinned(repo: str, tag: str, source_sha: str) -> None:
    """Create refs/tags/{tag} -> source_sha while re-verifying producer freshness before every retry."""
    max_attempts = len(BACKOFF_SCHEDULE) + 1
    for attempt in range(1, max_attempts + 1):
        verify_fallback_producer_fresh(repo)
        try:
            res = run_gh(
                ["api", "-X", "POST", f"repos/{repo}/git/refs", "-f", f"ref=refs/tags/{tag}", "-f", f"sha={source_sha}"],
                timeout=60,
            )
        except subprocess.TimeoutExpired:
            res = None
            err = "Timeout after 60s"
        else:
            if res.returncode == 0:
                return
            err = (res.stderr or res.stdout or "").strip()
            if "reference already exists" in err.lower():
                chk = run_gh(["api", f"repos/{repo}/git/ref/tags/{tag}"], timeout=60)
                if chk.returncode == 0:
                    t_obj = json.loads(chk.stdout)["object"]
                    if t_obj["type"] == "commit" and t_obj["sha"].lower() == source_sha:
                        return
                raise RuntimeError(f"Tag {tag} already exists and does not point to {source_sha}")
        if attempt < max_attempts and (res is None or is_retryable(err)):
            wait_s = BACKOFF_SCHEDULE[attempt - 1]
            print(f"[WARN] create git tag ref {tag} failed (attempt {attempt}/{max_attempts}): {err[:240]} -> sleeping {wait_s}s...", flush=True)
            time.sleep(wait_s)
            continue
        raise RuntimeError(f"create git tag ref {tag} failed after {attempt} attempt(s): {err}")


def publish_draft_pinned(repo: str, tag: str, release_id: int, source_sha: str) -> None:
    """Publish a draft release by numeric release_id while re-verifying producer state & tag ref before every retry."""
    max_attempts = len(BACKOFF_SCHEDULE) + 1
    for attempt in range(1, max_attempts + 1):
        verify_fallback_producer_fresh(repo)
        pre_tag = run_gh(["api", f"repos/{repo}/git/ref/tags/{tag}"], timeout=60)
        if pre_tag.returncode == 0:
            t_obj = json.loads(pre_tag.stdout)["object"]
            if t_obj["type"] != "commit" or t_obj["sha"].lower() != source_sha:
                raise RuntimeError(f"Tag {tag} drifted before publish attempt {attempt} (expected {source_sha})")
        elif "HTTP 404" in pre_tag.stderr:
            _create_tag_ref_pinned(repo, tag, source_sha)
        else:
            raise RuntimeError(f"Could not verify tag {tag} before publish: {pre_tag.stderr.strip()}")

        verify_fallback_producer_fresh(repo)
        try:
            res = run_gh(
                ["api", "-X", "PATCH", f"repos/{repo}/releases/{release_id}", "-F", "draft=false"],
                timeout=120,
            )
        except subprocess.TimeoutExpired:
            res = None
            err = "Timeout after 120s"
        else:
            if res.returncode == 0:
                return
            err = (res.stderr or res.stdout or "").strip()

        if attempt < max_attempts and (res is None or is_retryable(err)):
            wait_s = BACKOFF_SCHEDULE[attempt - 1]
            print(f"[WARN] publish release {tag} (id={release_id}) failed (attempt {attempt}/{max_attempts}): {err[:240]} -> sleeping {wait_s}s...", flush=True)
            time.sleep(wait_s)
            continue
        raise RuntimeError(f"publish release {tag} (id={release_id}) failed after {attempt} attempt(s): {err}")



OTA_TYPE_PRIORITY = {
    "sysupgrade": 0,
    "nand-sysupgrade": 1,
    "combined-efi": 2,
    "combined": 3,
}


def pick_ota_image(
    images: list[dict],
    expected_meta: dict[str, tuple[int, str]],
    allowed_types: set[str] | None = None,
) -> tuple[str, int, str] | None:
    best: tuple[tuple[int, int, int, str], str, int, str] | None = None
    for im in images:
        if not isinstance(im, dict):
            continue
        itype = str(im.get("type") or "").strip().lower()
        name = str(im.get("name") or "").strip()
        if itype not in OTA_TYPE_PRIORITY or (allowed_types is not None and itype not in allowed_types):
            continue
        if not name or name not in expected_meta:
            continue
        fs_rank = 0 if str(im.get("filesystem") or "").strip().lower() == "squashfs" else 1
        ext_rank = 0 if name.endswith(".itb") else (1 if name.endswith(".bin") else (2 if name.endswith(".img.gz") else 3))
        size_b, sha_hex = expected_meta[name]
        rank = (OTA_TYPE_PRIORITY[itype], fs_rank, ext_rank, name)
        if best is None or rank < best[0]:
            best = (rank, name, int(size_b), sha_hex)
    if best is None:
        return None
    return best[1], best[2], best[3]


def build_ota_manifest(
    repo: str,
    tag: str,
    source_sha: str,
    fw_dir: str,
    expected_meta: dict[str, tuple[int, str]],
) -> tuple[str, dict] | None:
    tm = re.fullmatch(r"(.+?)-(\d{4}\.\d{2}\.\d{2}-\d{4}(?:-r\d+-a\d+)?)", tag)
    if not tm:
        return None
    ota_group, ota_version = tm.group(1), tm.group(2)
    profiles_path = os.path.join(fw_dir, "profiles.json")
    if not os.path.isfile(profiles_path):
        return None
    with open(profiles_path, "r", encoding="utf-8") as pf:
        pdata = json.load(pf)
    profiles_out: dict[str, dict] = {}
    dl_base = f"https://github.com/{repo}/releases/download/{tag}/"
    kernel_only_skip = {
        p.strip() for p in os.environ.get("REQUIRED_KERNEL_ONLY_PROFILE", "").split(",") if p.strip()
    }
    for pid, pinfo in sorted((pdata.get("profiles") or {}).items()):
        if not isinstance(pinfo, dict) or pid in kernel_only_skip:
            continue
        imgs = pinfo.get("images") or []
        picked = pick_ota_image(imgs, expected_meta)
        if not picked:
            continue
        img_name, img_size, img_sha = picked
        sup = pinfo.get("supported_devices") or [pid.replace("_", ",")]
        entry: dict = {
            "supported": [str(s) for s in sup if s],
            "image": img_name,
            "sha256": img_sha,
            "size": img_size,
            "url": f"{dl_base}{img_name}",
        }
        picked_efi = pick_ota_image(imgs, expected_meta, allowed_types={"combined-efi"})
        picked_bios = pick_ota_image(imgs, expected_meta, allowed_types={"combined"})
        if picked_efi and picked_bios:
            entry["image_efi"] = picked_efi[0]
            entry["sha256_efi"] = picked_efi[2]
            entry["size_efi"] = picked_efi[1]
            entry["url_efi"] = f"{dl_base}{picked_efi[0]}"
            entry["image_bios"] = picked_bios[0]
            entry["sha256_bios"] = picked_bios[2]
            entry["size_bios"] = picked_bios[1]
            entry["url_bios"] = f"{dl_base}{picked_bios[0]}"
        profiles_out[pid] = entry
    return ota_group, {
        "v": 1,
        "group": ota_group,
        "version": ota_version,
        "source_sha": source_sha,
        "tag": tag,
        "profiles": profiles_out,
    }


def _ota_ver_tuple(ver: str) -> tuple[str, int, int]:
    d = re.sub(r"-r\d+.*$", "", str(ver or ""))
    d_digits = re.sub(r"[^0-9]", "", d).rjust(16, "0")
    rm = re.search(r"-r(\d+)", str(ver or ""))
    am = re.search(r"-a(\d+)$", str(ver or ""))
    return (d_digits, int(rm.group(1)) if rm else 0, int(am.group(1)) if am else 0)


def _clean_changelog_line(text: str) -> str:
    s = re.sub(r"[\x00-\x1f\x7f]+", " ", str(text or "")).strip()
    s = re.sub(r"\s*\[skip ci\]\s*", " ", s, flags=re.IGNORECASE).strip()
    return (s[:137] + "...") if len(s) > 140 else s


def collect_ota_changelog(
    repo: str,
    prev_sha: str,
    source_sha: str,
    prev_changelog: list[str] | None = None,
) -> list[str]:
    prev_s = (prev_sha or "").strip().lower()
    src_s = (source_sha or "").strip().lower()
    if prev_s and prev_s == src_s and prev_changelog:
        return [c for c in (_clean_changelog_line(x) for x in prev_changelog) if c][:8]

    subjects: list[str] = []
    if re.fullmatch(r"[0-9a-f]{40}", prev_s) and re.fullmatch(r"[0-9a-f]{40}", src_s) and prev_s != src_s:
        res = run_gh(["api", f"repos/{repo}/compare/{prev_s}...{src_s}"], timeout=45)
        if res.returncode == 0 and res.stdout.strip():
            try:
                cdata = json.loads(res.stdout)
                commits = list(reversed(cdata.get("commits") or []))
                for c in commits:
                    msg = ((c.get("commit") or {}).get("message") or "").splitlines()
                    parents = c.get("parents") or []
                    if len(parents) <= 1 and msg and msg[0].strip():
                        subjects.append(msg[0])
                if not subjects:
                    for c in commits:
                        msg = ((c.get("commit") or {}).get("message") or "").splitlines()
                        if msg and msg[0].strip():
                            subjects.append(msg[0])
            except Exception:
                subjects = []

    if not subjects and re.fullmatch(r"[0-9a-f]{40}", src_s):
        res = run_gh(["api", f"repos/{repo}/commits?sha={src_s}&per_page=10"], timeout=45)
        if res.returncode == 0 and res.stdout.strip():
            try:
                arr = json.loads(res.stdout)
                if isinstance(arr, list):
                    for c in arr:
                        msg = ((c.get("commit") or {}).get("message") or "").splitlines()
                        parents = c.get("parents") or []
                        if len(parents) <= 1 and msg and msg[0].strip():
                            subjects.append(msg[0])
                    if not subjects:
                        for c in arr:
                            msg = ((c.get("commit") or {}).get("message") or "").splitlines()
                            if msg and msg[0].strip():
                                subjects.append(msg[0])
            except Exception:
                subjects = []

    out: list[str] = []
    seen: set[str] = set()
    for subj in subjects:
        cl = _clean_changelog_line(subj)
        if not cl or cl in seen:
            continue
        seen.add(cl)
        out.append(cl)
        if len(out) >= 8:
            break
    return out


def publish_ota_manifest(
    repo: str,
    tag: str,
    source_sha: str,
    fw_dir: str,
    expected_meta: dict[str, tuple[int, str]],
) -> None:
    built = build_ota_manifest(repo, tag, source_sha, fw_dir, expected_meta)
    if not built:
        print(f"[WARN] Could not build OTA manifest for tag={tag}", flush=True)
        return
    ota_group, manifest = built
    if not manifest.get("profiles"):
        print(f"[WARN] OTA manifest for {ota_group} has 0 profiles; skipping upload.", flush=True)
        return

    with tempfile.TemporaryDirectory() as tmpd:
        chk = run_gh(["release", "view", "ota-manifest", "--repo", repo], timeout=45)
        prev_sha = ""
        prev_changelog: list[str] = []
        if chk.returncode == 0:
            cur_mf_p = os.path.join(tmpd, "cur_remote.json")
            dl_cur = run_gh(
                ["release", "download", "ota-manifest", "--repo", repo, "-p", f"{ota_group}.json", "-O", cur_mf_p, "--clobber"],
                timeout=45,
            )
            if dl_cur.returncode == 0 and os.path.isfile(cur_mf_p):
                try:
                    with open(cur_mf_p, "r", encoding="utf-8") as cf:
                        cur_obj = json.load(cf)
                    cur_ver = str(cur_obj.get("version") or "")
                    prev_sha = str(cur_obj.get("source_sha") or "")
                    if isinstance(cur_obj.get("changelog"), list):
                        prev_changelog = [str(x) for x in cur_obj["changelog"]]
                    if cur_ver and _ota_ver_tuple(cur_ver) > _ota_ver_tuple(manifest["version"]):
                        print(
                            f">> [OTA SKIP] Remote ota-manifest/{ota_group}.json is newer ({cur_ver} > {manifest['version']}); refusing downgrade overwrite.",
                            flush=True,
                        )
                        return
                except Exception as exc:
                    print(f"[WARN] Could not parse existing remote manifest {ota_group}.json ({exc}); proceeding.", flush=True)

        manifest["published_at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        manifest["changelog"] = collect_ota_changelog(repo, prev_sha, source_sha, prev_changelog)

        mpath = os.path.join(tmpd, f"{ota_group}.json")
        with open(mpath, "w", encoding="utf-8", newline="\n") as mf:
            json.dump(manifest, mf, separators=(",", ":"), ensure_ascii=False)
            mf.write("\n")

        upload_paths = [mpath]
        seckey = os.environ.get("OTA_USIGN_SECKEY", "").strip()
        if seckey:
            try:
                import base64 as _b64
                from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey as _Ed25519
                sec_lines = [ln.strip() for ln in seckey.splitlines() if ln.strip()]
                raw_sk = _b64.b64decode(sec_lines[1])
                if len(raw_sk) == 104 and raw_sk[:2] == b"Ed":
                    sig_bytes = _Ed25519.from_private_bytes(raw_sk[40:72]).sign(open(mpath, "rb").read())
                    sig_b64 = _b64.b64encode(b"Ed" + raw_sk[32:40] + sig_bytes).decode("ascii")
                    sig_path = mpath + ".sig"
                    with open(sig_path, "w", encoding="utf-8", newline="\n") as sf:
                        sf.write(f"untrusted comment: signed by DOANDUY OTA CI\n{sig_b64}\n")
                    upload_paths.append(sig_path)
            except Exception as exc:
                print(f"[WARN] Could not sign OTA manifest {ota_group}.json with usign ({exc})", flush=True)

        if chk.returncode != 0:
            crt = run_gh(
                [
                    "release", "create", "ota-manifest",
                    "--repo", repo,
                    "--title", "DOANDUY ROM OTA Manifests",
                    "--notes", "Rolling per-group OTA JSON manifests + Ed25519 usign signatures for Duydoan-IPQ-MDT routers.",
                    "--target", source_sha,
                ],
                timeout=60,
            )
            if crt.returncode != 0:
                chk2 = run_gh(["release", "view", "ota-manifest", "--repo", repo], timeout=45)
                if chk2.returncode != 0:
                    raise RuntimeError(f"Failed creating rolling ota-manifest release: {crt.stderr.strip()}")

        run_with_backoff(
            f"upload OTA manifest {ota_group}.json",
            ["release", "upload", "ota-manifest", *upload_paths, "--clobber", "--repo", repo],
            timeout=120,
        )
        print(
            f">> Published OTA manifest ota-manifest/{ota_group}.json ({len(manifest['profiles'])} profiles, version={manifest['version']}, signed={len(upload_paths) == 2}).",
            flush=True,
        )


def main() -> int:
    argv = sys.argv[1:]
    if argv == ["--stage-fallback"]:
        return stage_fallback()
    _pre_repo = (os.environ.get("GH_REPO") or os.environ.get("GITHUB_REPOSITORY") or "").strip()
    if argv[:1] != ["--prepare"]:
        probe_and_fallback_github_token(_pre_repo)
    ota_and_clean_only = False
    if len(argv) == 2 and argv[0] == "--publish-fallback":
        load_fallback_env(argv[1])
        probe_and_fallback_github_token((os.environ.get("GH_REPO") or os.environ.get("GITHUB_REPOSITORY") or "").strip())
        argv = []
    elif len(argv) == 2 and argv[0] == "--publish-ota-and-clean":
        load_fallback_env(argv[1])
        probe_and_fallback_github_token((os.environ.get("GH_REPO") or os.environ.get("GITHUB_REPOSITORY") or "").strip())
        ota_and_clean_only = True
        argv = []

    repo = (os.environ.get("GH_REPO") or os.environ.get("GITHUB_REPOSITORY") or "").strip()
    tag = (os.environ.get("RELEASE_TAG") or "").strip()
    title = (os.environ.get("RELEASE_TITLE") or tag).strip()
    notes_file = (os.environ.get("RELEASE_NOTES_FILE") or "release_notes.md").strip()
    fw_dir = (os.environ.get("FIRMWARE_DIR") or os.environ.get("FIRMWARE") or "").strip()

    source_sha = os.environ.get("RELEASE_SOURCE_SHA", "").strip().lower()
    passwall = os.environ.get("RELEASE_PASSWALL", "").strip().lower()
    legacy_workflow = not source_sha and not passwall and not argv
    if legacy_workflow:
        # Scheduled builds use the default branch workflow during a rolling update.
        source_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        passwall = "true" if "passwall" in tag.lower() and "nopasswall" not in tag.lower() else "false"

    if not repo or not tag or not fw_dir or not SOURCE_SHA_RE.fullmatch(source_sha) or passwall not in {"true", "false"}:
        print(
            "[ERR] Expected GH_REPO, RELEASE_TAG, FIRMWARE_DIR, RELEASE_SOURCE_SHA and RELEASE_PASSWALL.",
            file=sys.stderr,
        )
        return 1

    notes_file = resolve_notes_file(fw_dir, notes_file)

    prepare_only = argv == ["--prepare"]
    if argv and not prepare_only:
        raise RuntimeError("Usage: publish-release.py [--prepare | --stage-fallback | --publish-fallback DIR]")
    has_pw = passwall == "true"
    if prepare_only or legacy_workflow:
        normalize_firmware_filenames(fw_dir, tag, has_pw)
        modem_sha = os.environ.get("EMBEDDED_MODEM_SHA", "")
        modem_version = os.environ.get("EXPECTED_MODEM_VERSION", "")
        if modem_sha or modem_version:
            if not SOURCE_SHA_RE.fullmatch(modem_sha) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+-r[0-9]+", modem_version):
                raise RuntimeError("[ROM GATE] Incomplete modem provenance")
            with open(os.path.join(fw_dir, "modem-source.json"), "w", encoding="utf-8", newline="\n") as record:
                json.dump({"firmware_commit": source_sha, "modem_commit": modem_sha,
                           "modem_version": modem_version}, record, indent=2)
                record.write("\n")
    # The publishing job also verifies the asset set immediately before touching GitHub.
    assets = collect_assets(fw_dir)
    checksum_path = os.path.join(fw_dir, "sha256sums")
    if ota_and_clean_only:
        expected_remote_meta = verify_prepared_checksums(checksum_path, assets, {})
        publish_ota_manifest(repo, tag, source_sha, fw_dir, expected_remote_meta)
        cleaner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ci-clean.py")
        if os.path.isfile(cleaner):
            res = subprocess.run([sys.executable, cleaner, "--post-publish", "--tag", tag], env=os.environ.copy())
            if res.returncode != 0:
                print(f"[WARN] Post-publish cleanup exited {res.returncode} (non-fatal)", flush=True)
        return 0
    expected_stack = (os.environ.get("EXPECTED_BUILD_STACK") or "").strip()
    expected_checksums = verify_rom_release_gate(
        assets, has_pw, prepare_only=prepare_only, tag=tag, expected_stack=expected_stack
    )
    if prepare_only or legacy_workflow:
        write_checksums(fw_dir, assets, expected_checksums)
    if prepare_only:
        cs_digest = sha256_file_hex(checksum_path)
        print(f"TRUSTED_SHA256SUMS_DIGEST={cs_digest} RELEASE_TAG={tag}", flush=True)
        if output_path := os.environ.get("GITHUB_OUTPUT"):
            with open(output_path, "a", encoding="utf-8", newline="\n") as output:
                output.write("asset_paths<<ASSET_PATHS\n")
                output.writelines(f"{path}\n" for path in [checksum_path, *assets])
                output.write("ASSET_PATHS\n")
        return 0
    expected_remote_meta = verify_prepared_checksums(checksum_path, assets, expected_checksums)
    assets.insert(0, checksum_path)

    upload_threads = max(1, min(6, int(os.environ.get("DOANDUY_ASSET_UPLOAD_THREADS", str(DEFAULT_ASSET_UPLOAD_THREADS)))))
    print(
        f">> Publishing release {tag} on {repo}: {len(assets)} files ({upload_threads} parallel upload thread(s)).",
        flush=True,
    )

    verify_fallback_producer_fresh(repo)
    release_id, already_published = ensure_draft_release(repo, tag, title, notes_file, source_sha)
    if already_published:
        verify_remote_assets(repo, tag, release_id, expected_remote_meta, allow_prune=False)
        verify_published_release(repo, tag, release_id, source_sha)
        print(f">> Release {tag} (id={release_id}) is already published with 100% matching tag, assets & SHA-256 digests; skipping re-upload.", flush=True)
    else:
        existing_remote_by_name = {
            str(a["name"]): a
            for a in _fetch_remote_release_assets(repo, release_id)
            if a.get("name")
        }
        if release_id > 0:
            upload_batch(
                repo,
                tag,
                release_id,
                assets,
                1,
                1,
                expected_meta=expected_remote_meta,
                remote_by_name=existing_remote_by_name,
            )
        else:
            total_batches = (len(assets) + BATCH_SIZE - 1) // BATCH_SIZE
            for idx in range(total_batches):
                batch = assets[idx * BATCH_SIZE : (idx + 1) * BATCH_SIZE]
                upload_batch(repo, tag, release_id, batch, idx + 1, total_batches)

        verify_remote_assets(repo, tag, release_id, expected_remote_meta, allow_prune=True)
        publish_draft_pinned(repo, tag, release_id, source_sha)
        verify_published_release(repo, tag, release_id, source_sha)
        print(f">> Successfully published {tag} (id={release_id}, {len(assets)} assets verified)!", flush=True)

    if os.environ.get("DOANDUY_SKIP_OTA_AND_CLEAN") == "1":
        return 0

    publish_ota_manifest(repo, tag, source_sha, fw_dir, expected_remote_meta)

    cleaner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ci-clean.py")
    if os.path.isfile(cleaner):
        res = subprocess.run([sys.executable, cleaner, "--post-publish", "--tag", tag], env=os.environ.copy())
        if res.returncode != 0:
            print(f"[WARN] Post-publish cleanup exited {res.returncode} (non-fatal)", flush=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
# [/VERIFIED-GOLDEN]
