#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# [VERIFIED-GOLDEN: gh-release-batched-publisher-passwall2 | 2026-11-27 | DO NOT MODIFY UNLESS TARGETED]
"""
Atomic & Secondary-Rate-Limit-Resilient GitHub Release Publisher for OpenWrt CI.
1. Filters only top-level regular files in FIRMWARE_DIR (skips u-boot-* dirs & release_notes.md).
2. Creates a draft pinned to the checked-out firmware source commit.
3. Uploads assets in paced batches (15 files/batch, 1.5s pacing) with exponential backoff
   on GitHub secondary rate limits (HTTP 403/429/5xx) and per-file fallback.
4. Publishes release (--draft=false) only after 100% of assets succeed.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import time

BATCH_SIZE = 15
PACE_SECONDS = 1.5
BACKOFF_SCHEDULE = [20, 45, 90, 150, 240]
SKIP_NAMES = {"release_notes.md", "release-fallback.json"}
FALLBACK_META_NAME = "release-fallback.json"
FALLBACK_KEYS = ("GH_REPO", "RELEASE_TAG", "RELEASE_TITLE", "RELEASE_SOURCE_SHA", "RELEASE_BRANCH", "RELEASE_PASSWALL", "EXPECTED_BUILD_TARGET", "REQUIRED_DEVICE_PROFILE", "EXPECTED_MODEM_VERSION")
SOURCE_SHA_RE = re.compile(r"[0-9a-f]{40}")
TARGET_TAIL_RE = re.compile(r"((?:qualcommax-ipq60xx|qualcommax-ipq807x|mediatek-filogic|x86-64|rockchip-armv8|ramips-mt7621).*)$")


def compute_doanduy_prefix(tag: str, has_pw: bool) -> str:
    t_low = tag.lower()
    pw_tag = "PassWall" if has_pw else "NoPassWall"
    if "24.10" in t_low or "immortalwrt-24" in t_low:
        ver_tag = "24.10"
    elif "6.12-fullnss" in t_low or "25.12-nss" in t_low or "qualcomm-nss" in t_low:
        ver_tag = "25.12-NSS"
    elif "6.12-filogic" in t_low or "25.12-wed" in t_low or "filogic-wed" in t_low or "hnat" in t_low:
        ver_tag = "25.12-HNAT-WED"
    else:
        ver_tag = "Master-6.18"
    return f"Doanduy-{ver_tag}-{pw_tag}"


def normalize_firmware_filenames(fw_dir: str, tag: str, has_pw: bool) -> None:
    prefix = compute_doanduy_prefix(tag, has_pw)
    rename_map = {}
    for name in sorted(os.listdir(fw_dir)):
        if name in SKIP_NAMES or name in ("profiles.json", "sha256sums", "config.buildinfo", "feeds.buildinfo", "version.buildinfo"):
            continue
        full = os.path.join(fw_dir, name)
        if not os.path.isfile(full):
            continue
        if os.path.getsize(full) > 0 and is_corrupt_tiny_firmware(full):
            print(f"  [PURGE-TINY] Removed broken sub-4MB firmware file: {name} ({os.path.getsize(full)} bytes)", flush=True)
            os.remove(full)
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
            with open(path, "rb") as asset:
                digest = hashlib.file_digest(asset, "sha256").hexdigest()
            name = os.path.basename(path)
            if name in expected and digest != expected[name]:
                raise RuntimeError(f"[ROM GATE] SHA-256 does not match profiles.json for {name}")
            checksums.write(f"{digest} *{name}\n")


CHECKSUM_LINE_RE = re.compile(r"^([0-9a-f]{64}) \*(.+)$")


def verify_prepared_checksums(checksum_path: str, assets: list[str], expected: dict[str, str]) -> None:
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

    for name, path in assets_by_name.items():
        with open(path, "rb") as asset:
            actual = hashlib.file_digest(asset, "sha256").hexdigest()
        if actual != prepared[name]:
            raise RuntimeError(
                f"[ROM GATE] Pre-upload SHA-256 mismatch for {name}: expected {prepared[name]}, got {actual}"
            )
        if name in expected and actual != expected[name]:
            raise RuntimeError(
                f"[ROM GATE] Pre-upload SHA-256 disagrees with profiles.json for {name}: expected {expected[name]}, got {actual}"
            )


def verify_rom_release_gate(assets: list[str], has_pw: bool) -> dict[str, str]:
    files = {os.path.basename(path): path for path in assets}
    if "profiles.json" not in files:
        raise RuntimeError("[ROM GATE] Missing profiles.json")
    with open(files["profiles.json"], encoding="utf-8") as profiles_file:
        metadata = json.load(profiles_file)
    profiles = metadata.get("profiles")
    if not profiles:
        raise RuntimeError("[ROM GATE] No device profiles")
    target_name = metadata["target"]
    expected_target = os.environ.get("EXPECTED_BUILD_TARGET", "").removeprefix("bin/targets/")
    if expected_target and target_name != expected_target:
        raise RuntimeError(f"[ROM GATE] Expected target {expected_target}, got {target_name}")
    required_profiles = [p.strip() for p in os.environ.get("REQUIRED_DEVICE_PROFILE", "").split(",") if p.strip()]
    for req_profile in required_profiles:
        profile = profiles.get(req_profile) or {}
        if not any("sysupgrade" in image["type"] for image in profile.get("images", [])):
            raise RuntimeError(f"[ROM GATE] {req_profile}: no sysupgrade image in profiles.json")
    expected_modem = os.environ.get("EXPECTED_MODEM_VERSION", "")
    target = target_name.replace("/", "-")
    manifests = {}
    for name, path in files.items():
        if name.endswith(".manifest"):
            with open(path, encoding="utf-8") as manifest:
                versions = dict(line.strip().split(" - ", 1) for line in manifest if " - " in line)
            actual_modem = versions.get("luci-app-doanduy-modem")
            if expected_modem and actual_modem != expected_modem:
                raise RuntimeError(f"[ROM GATE] {name}: expected modem {expected_modem}, got {actual_modem or 'missing'}")
            manifests[name] = set(versions)
    if not manifests:
        raise RuntimeError("[ROM GATE] No package manifest")

    required_pkgs = [
        "luci-app-doanduy-modem",
        "atinout",
        "usbutils",
        "usb-modeswitch",
        "coreutils-timeout",
        "flock",
        "zoneinfo-asia",
        "uqmi",
        "umbim",
        "kmod-usb-net-qmi-wwan",
        "kmod-usb-net-cdc-mbim",
        "kmod-usb-serial-option",
    ]
    if target != "ramips-mt7621":
        required_pkgs.extend([
            "kmod-wwan",
            "kmod-mhi-bus",
            "kmod-mhi-pci-generic",
            "kmod-mhi-net",
            "kmod-mhi-wwan-ctrl",
            "kmod-mhi-wwan-mbim",
        ])
    legacy_package = re.compile(r"(?:qmodem(?:[-_][a-z0-9_.+-]*)?|luci-(?:app|i18n)-qmodem(?:[-_][a-z0-9_.+-]*)?|quectel[-_]cm(?:[-_][a-z0-9_.+-]*)?|modem[-_]scand|ubus[-_]at[-_]daemon|tom[-_]modem)", re.IGNORECASE)
    for name, packages in manifests.items():
        legacy = {package for package in packages if legacy_package.fullmatch(package)}
        if legacy:
            raise RuntimeError(f"[ROM GATE] {name} has legacy modem packages: {', '.join(sorted(legacy))}")
        missing = set(required_pkgs) - packages
        if missing:
            raise RuntimeError(f"[ROM GATE] {name} missing: {', '.join(sorted(missing))}")
        if has_pw:
            missing = {"luci-app-passwall2", "luci-i18n-passwall2-vi", "sing-box"} - packages
            if missing or "xray-core" in packages:
                raise RuntimeError(f"[ROM GATE] {name}: PassWall 2 package mismatch; missing {sorted(missing)}, xray-core={'xray-core' in packages}")
        elif {"luci-app-passwall", "luci-app-passwall2"} & packages:
            raise RuntimeError(f"[ROM GATE] {name}: unexpected PassWall in NoPassWall build")

    manifest_prefix = f"{metadata['image_prefix']}-{target}"
    expected_checksums = {}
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
        if profile_id == "sdmc_mt3053":
            image_names = [image["name"] for image in images]
            if not any(name.endswith("-sdmc_mt3053-squashfs-sysupgrade.bin") for name in image_names):
                raise RuntimeError("[ROM GATE] sdmc_mt3053: missing sysupgrade.bin")
            if not has_pw:
                factory = next((files[name] for name in image_names if name.endswith("-sdmc_mt3053-factory.ubi")), None)
                if not factory or not 14 * 1024**2 <= os.path.getsize(factory) <= 33.5 * 1024**2:
                    raise RuntimeError("[ROM GATE] sdmc_mt3053: factory.ubi missing or outside 14–33.5 MiB")
        if profile_id == "jdcloud_re-cs-02" and {"athena-led", "luci-app-athena-led"} - packages:
            raise RuntimeError("[ROM GATE] jdcloud_re-cs-02: missing Athena LED packages")
    print(f">> [ROM GATE PASS] Verified {len(profiles)} profiles and {len(manifests)} manifests.", flush=True)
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
    markers = (
        "secondary rate limit",
        "abuse detection",
        "rate limit",
        "http 403",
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
            wait_s = BACKOFF_SCHEDULE[attempt - 1]
            print(
                f"[WARN] {desc} failed (attempt {attempt}/{max_attempts}): {err[:240]} "
                f"-> sleeping {wait_s}s before retry...",
                flush=True,
            )
            time.sleep(wait_s)
            continue

        raise RuntimeError(f"{desc} failed after {attempt} attempt(s): {err}")


def resolve_branch_head_sha(repo: str, branch: str) -> str:
    if not branch:
        return ""
    res = run_gh(["api", f"repos/{repo}/git/ref/heads/{branch}"], timeout=60)
    if res.returncode != 0:
        return ""
    try:
        sha = json.loads(res.stdout)["object"]["sha"].strip().lower()
    except Exception:
        return ""
    return sha if SOURCE_SHA_RE.fullmatch(sha) else ""


def ensure_draft_release(repo: str, tag: str, title: str, notes_file: str, source_sha: str, branch: str = "") -> None:
    allowed_shas = {source_sha}
    branch_head_sha = resolve_branch_head_sha(repo, branch) if branch else ""
    if branch_head_sha:
        allowed_shas.add(branch_head_sha)
    default_head_sha = (os.environ.get("GITHUB_SHA") or "").strip().lower()
    if SOURCE_SHA_RE.fullmatch(default_head_sha):
        allowed_shas.add(default_head_sha)

    view_args = ["release", "view", tag, "--repo", repo, "--json", "isDraft,targetCommitish"]
    response = run_gh(view_args, timeout=60)
    existing_draft = response.returncode == 0
    if existing_draft:
        existing = json.loads(response.stdout)
        if not existing["isDraft"] or existing["targetCommitish"].lower() not in allowed_shas:
            raise RuntimeError(f"Release {tag} already exists and is not a draft for {source_sha}")
    elif "release not found" not in response.stderr.lower():
        raise RuntimeError(f"Could not check release {tag}: {response.stderr.strip()}")

    # GitHub ignores --target when the tag already exists.
    tag_response = run_gh(["api", f"repos/{repo}/git/ref/tags/{tag}"], timeout=60)
    if tag_response.returncode == 0:
        target = json.loads(tag_response.stdout)["object"]
        if target["type"] != "commit" or target["sha"].lower() not in allowed_shas:
            raise RuntimeError(f"Tag {tag} already exists and does not point to {source_sha}")
    elif "HTTP 404" not in tag_response.stderr:
        raise RuntimeError(f"Could not check tag {tag}: {tag_response.stderr.strip()}")
    if existing_draft:
        return

    notes_args = ["--notes-file", notes_file] if os.path.isfile(notes_file) else ["--notes", title]
    candidates = [source_sha]
    if branch_head_sha and branch_head_sha not in candidates:
        candidates.append(branch_head_sha)
    if default_head_sha and SOURCE_SHA_RE.fullmatch(default_head_sha) and default_head_sha not in candidates:
        candidates.append(default_head_sha)

    for idx, target_sha in enumerate(candidates):
        create_args = ["release", "create", tag, "--repo", repo, "--draft", "--target", target_sha, "--title", title, *notes_args]
        try:
            run_with_backoff(f"create draft release {tag}", create_args, timeout=120)
            if target_sha != source_sha:
                print(
                    f"[WARN] Draft release {tag} targeted {target_sha[:12]} instead of older source_sha {source_sha[:12]} "
                    f"(GitHub workflows:write guard on commit predating workflow edits; built provenance preserved in release_notes.md & modem-source.json).",
                    flush=True,
                )
            return
        except RuntimeError as exc:
            if "resource not accessible by integration" in str(exc).lower() and idx + 1 < len(candidates):
                print(
                    f"[WARN] create draft release {tag} targeting {target_sha[:12]} hit GitHub workflows:write 403; "
                    f"retrying with {candidates[idx + 1][:12]}...",
                    flush=True,
                )
                continue
            raise


MIN_FW_IMAGE_BYTES = 4 * 1024 * 1024
MIN_KERNEL_IMAGE_BYTES = 1 * 1024 * 1024
SPLIT_KERNEL_RE = re.compile(r"-squashfs-kernel\d*\.bin$", re.I)
FW_IMAGE_RE = re.compile(
    r"(?:-squashfs-[^/]+|-(?:factory|sysupgrade|initramfs[^/]*)\.(?:bin|itb|ubi|trx|img))$",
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
        if is_corrupt_tiny_firmware(full):
            print(f"  [SKIP-TINY] Ignoring broken sub-4MB firmware file: {name} ({os.path.getsize(full)} bytes)", flush=True)
            continue
        if name == "profiles.json" or name.endswith(".manifest") or name.endswith(".buildinfo"):
            meta_first.append(full)
        else:
            fw_files.append(full)
    return meta_first + fw_files


def _fetch_remote_draft_assets(repo: str, tag: str) -> list[dict]:
    max_attempts = len(BACKOFF_SCHEDULE) + 1
    res = None
    err = ""
    for attempt in range(1, max_attempts + 1):
        try:
            res = run_gh(["release", "view", tag, "--repo", repo, "--json", "assets"], timeout=60)
        except subprocess.TimeoutExpired:
            res = None
            err = "Timeout after 60s"
        else:
            if res.returncode == 0:
                return json.loads(res.stdout).get("assets", [])
            err = (res.stderr or res.stdout or "").strip()
        if attempt < max_attempts and (res is None or is_retryable(err)):
            time.sleep(BACKOFF_SCHEDULE[attempt - 1])
            continue
        raise RuntimeError(f"Could not inspect remote draft assets for {tag}: {err}")
    return []


def reconcile_draft_assets(repo: str, tag: str, expected_sizes: dict[str, int]) -> None:
    remote_assets = _fetch_remote_draft_assets(repo, tag)
    remote_map = {a["name"]: int(a.get("size", -1)) for a in remote_assets}
    expected_names = set(expected_sizes)
    stale = sorted(set(remote_map) - expected_names)
    for name in stale:
        print(f">> Pruning stale draft asset before publish: {name}", flush=True)
        run_with_backoff(
            f"delete stale asset {name}",
            ["release", "delete-asset", tag, name, "--repo", repo, "--yes"],
            timeout=120,
        )
    if stale:
        remote_assets = _fetch_remote_draft_assets(repo, tag)
        remote_map = {a["name"]: int(a.get("size", -1)) for a in remote_assets}
        remaining_stale = sorted(set(remote_map) - expected_names)
        if remaining_stale:
            raise RuntimeError(f"[ROM GATE] Remote draft {tag} still has stale asset(s): {', '.join(remaining_stale)}")
    bad_state = [a["name"] for a in remote_assets if a.get("state") and str(a.get("state")).lower() != "uploaded"]
    if bad_state:
        raise RuntimeError(f"[ROM GATE] Remote draft {tag} has incomplete asset state: {', '.join(sorted(bad_state))}")
    missing = sorted(expected_names - set(remote_map))
    if missing:
        raise RuntimeError(f"[ROM GATE] Remote draft {tag} missing expected asset(s): {', '.join(missing)}")
    size_mismatch = [n for n, sz in expected_sizes.items() if remote_map.get(n) != sz]
    if size_mismatch:
        raise RuntimeError(f"[ROM GATE] Remote draft {tag} asset size mismatch: {', '.join(sorted(size_mismatch))}")


def upload_batch(repo: str, tag: str, batch_paths, batch_idx: int, total_batches: int) -> None:
    desc = f"upload batch {batch_idx}/{total_batches} ({len(batch_paths)} files)"
    args = ["release", "upload", tag, *batch_paths, "--clobber", "--repo", repo]
    try:
        run_with_backoff(desc, args, timeout=600)
    except RuntimeError as batch_err:
        if len(batch_paths) == 1:
            raise
        print(
            f"[WARN] {desc} encountered error ({batch_err}); falling back to single-file upload...",
            flush=True,
        )
        for fp in batch_paths:
            fname = os.path.basename(fp)
            run_with_backoff(
                f"upload single asset {fname}",
                ["release", "upload", tag, fp, "--clobber", "--repo", repo],
                timeout=300,
            )
            time.sleep(1.0)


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
    with open(os.path.join(fw_dir, FALLBACK_META_NAME), "w", encoding="utf-8", newline="\n") as f:
        json.dump(meta, f, indent=2)
        f.write("\n")
    print(f">> Staged fallback release payload for {tag} in {fw_dir}", flush=True)
    return 0


def load_fallback_env(fallback_dir: str) -> None:
    meta_path = os.path.join(fallback_dir, FALLBACK_META_NAME)
    if not os.path.isfile(meta_path):
        raise RuntimeError(f"[FALLBACK] Missing {meta_path}")
    with open(meta_path, encoding="utf-8") as f:
        meta = json.load(f)
    if not isinstance(meta, dict):
        raise RuntimeError(f"[FALLBACK] Invalid metadata object in {meta_path}")
    expected_repo = (os.environ.get("GITHUB_REPOSITORY") or "").strip()
    meta_repo = str(meta.get("GH_REPO", "")).strip()
    if expected_repo and meta_repo.lower() != expected_repo.lower():
        raise RuntimeError(f"[FALLBACK] GH_REPO mismatch: metadata={meta_repo!r}, workflow={expected_repo!r}")
    expected_sha = (os.environ.get("EXPECTED_RELEASE_SOURCE_SHA") or "").strip().lower()
    meta_sha = str(meta.get("RELEASE_SOURCE_SHA", "")).strip().lower()
    if expected_sha and meta_sha != expected_sha:
        raise RuntimeError(f"[FALLBACK] RELEASE_SOURCE_SHA mismatch: metadata={meta_sha!r}, workflow={expected_sha!r}")
    for k in FALLBACK_KEYS:
        os.environ[k] = str(meta.get(k, ""))
    os.environ["FIRMWARE_DIR"] = fallback_dir
    os.environ["RELEASE_NOTES_FILE"] = os.path.join(fallback_dir, "release_notes.md")


def main() -> int:
    argv = sys.argv[1:]
    if argv == ["--stage-fallback"]:
        return stage_fallback()
    if len(argv) == 2 and argv[0] == "--publish-fallback":
        load_fallback_env(argv[1])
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
    expected_checksums = verify_rom_release_gate(assets, has_pw)
    checksum_path = os.path.join(fw_dir, "sha256sums")
    if prepare_only or legacy_workflow:
        write_checksums(fw_dir, assets, expected_checksums)
    if prepare_only:
        if output_path := os.environ.get("GITHUB_OUTPUT"):
            with open(output_path, "a", encoding="utf-8", newline="\n") as output:
                output.write("asset_paths<<ASSET_PATHS\n")
                output.writelines(f"{path}\n" for path in [checksum_path, *assets])
                output.write("ASSET_PATHS\n")
        return 0
    verify_prepared_checksums(checksum_path, assets, expected_checksums)
    assets.insert(0, checksum_path)

    total_batches = (len(assets) + BATCH_SIZE - 1) // BATCH_SIZE
    print(
        f">> Publishing release {tag} on {repo}: {len(assets)} files across {total_batches} batch(es).",
        flush=True,
    )

    branch = os.environ.get("RELEASE_BRANCH", "").strip()
    ensure_draft_release(repo, tag, title, notes_file, source_sha, branch)

    for idx in range(total_batches):
        batch = assets[idx * BATCH_SIZE : (idx + 1) * BATCH_SIZE]
        print(
            f">> Uploading batch {idx + 1}/{total_batches} ({len(batch)} files)...",
            flush=True,
        )
        upload_batch(repo, tag, batch, idx + 1, total_batches)
        if idx + 1 < total_batches:
            time.sleep(PACE_SECONDS)

    reconcile_draft_assets(repo, tag, {os.path.basename(p): os.path.getsize(p) for p in assets})
    run_with_backoff(
        f"publish release {tag}",
        ["release", "edit", tag, "--repo", repo, "--draft=false"],
        timeout=120,
    )
    print(f">> Successfully published {tag} ({len(assets)} assets)!", flush=True)

    cleaner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ci-clean.py")
    if os.path.isfile(cleaner):
        res = subprocess.run([sys.executable, cleaner, "--post-publish", "--tag", tag], env=os.environ.copy())
        if res.returncode != 0:
            print(f"[WARN] Post-publish cleanup exited {res.returncode} (non-fatal)", flush=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
# [/VERIFIED-GOLDEN]
