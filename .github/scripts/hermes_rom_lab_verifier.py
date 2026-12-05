#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# [VERIFIED-GOLDEN: hermes-rom-lab-verifier | 2026-11-26 | DO NOT MODIFY UNLESS TARGETED]
"""
Hermes Debian VM Virtual Lab QA & ROM Flashability Verifier for OpenWrt (MTK Filogic & Qualcomm IPQ).
Automatically triggered after GitHub Actions firmware builds on `duyvip.phuongthuy.name.vn`.

Performs 4 Real Hardware/Emulation QA Gates in RAM (/dev/shm) without disk thrashing:
  Gate 1: All-Devices Release Audit (profiles.json vs uploaded assets + dual .bin/.itb check + .manifest offload/5G check).
  Gate 2: Real ROM Flashability & Bootloader Header Verification (SHA-256 match, U-Boot `dumpimage -l` FIT kernel/DTB/hash check, or OpenWrt `sysupgrade-tar` CONTROL/kernel/root + JSON metadata check).
  Gate 3: Real SquashFS RootFS Extraction (`unsquashfs`) + `luci-app-doanduy-modem` file/permission audit.
  Gate 4: ARM64 Virtual Lab Execution via `qemu-aarch64-static` (executes the compiled ROM's own aarch64 `/bin/busybox` & `/usr/bin/lua` on key scripts) + ARM64 Kernel `Image` header verification (`ARM\\x64` magic).
"""

import argparse
import bz2
import fcntl
import gzip
import hashlib
import html
import json
import lzma
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import zlib
from datetime import datetime, timezone


LOCK_PATH = "/var/lib/hermes-ci-sentinel/lab_verifier.lock"
REPORT_DIR = "/var/lib/hermes-ci-sentinel/lab_reports"


def run_cmd(cmd, timeout=120, retries=1):
    last = None
    for attempt in range(1, retries + 1):
        try:
            res = subprocess.run(cmd, text=True, capture_output=True, timeout=timeout)
            if res.returncode == 0:
                return res
            last = res
        except subprocess.TimeoutExpired as e:
            last = subprocess.CompletedProcess(cmd, 124, "", f"timeout after {timeout}s: {e}")
        if attempt < retries:
            time.sleep(attempt * 3)
    return last


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_sha256sums(path: str) -> dict:
    out = {}
    if not os.path.isfile(path):
        return out
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+)$", line)
            if not m:
                continue
            digest = m.group(1).lower()
            fname = m.group(2).lstrip("./")
            out[fname] = digest
    return out


def _decode_gh_json_stream(raw_txt: str) -> list:
    items = []
    dec = json.JSONDecoder()
    idx = 0
    s = (raw_txt or "").strip()
    while idx < len(s):
        while idx < len(s) and s[idx].isspace():
            idx += 1
        if idx >= len(s):
            break
        obj, idx = dec.raw_decode(s, idx)
        items.append(obj)
    return items


def fetch_run_job_attempts(repo: str, run_id: str, max_attempt: int) -> dict[str, int]:
    """Return {tag_prefix: producing_run_attempt} using attempt-specific jobs endpoints through max_attempt."""
    latest_exec: dict[str, tuple[int, str]] = {}
    for att in range(1, max_attempt + 1):
        res = run_cmd(
            ["gh", "api", f"repos/{repo}/actions/runs/{run_id}/attempts/{att}/jobs?per_page=100", "--paginate"],
            timeout=60,
            retries=4,
        )
        if res.returncode != 0:
            raise RuntimeError(f"gh api run jobs failed for run {run_id} attempt {att}: {res.stderr}")
        for page in _decode_gh_json_stream(res.stdout):
            jobs = page.get("jobs", []) if isinstance(page, dict) else []
            for job in jobs:
                name = str(job.get("name") or "")
                m = re.match(r"^Build\s+\[([A-Za-z0-9._-]+)\]", name)
                if not m:
                    continue
                job_att = int(job.get("run_attempt") or att)
                conc = str(job.get("conclusion") or "")
                prev = latest_exec.get(m.group(1))
                if prev is None or job_att >= prev[0]:
                    latest_exec[m.group(1)] = (job_att, conc)
    return {pref: att for pref, (att, conc) in latest_exec.items() if conc == "success"}


def find_matching_releases(repo: str, run_started_iso: str, branch: str, passed_jobs: list, explicit_tags: list, latest_per_platform: bool, run_id: str = "", run_attempt: str = ""):
    res = run_cmd(
        ["gh", "api", f"repos/{repo}/releases?per_page=100", "--paginate"],
        timeout=60,
        retries=4,
    )
    if res.returncode != 0:
        raise RuntimeError(f"gh api releases failed: {res.stderr}")
    raw_rels = []
    for obj in _decode_gh_json_stream(res.stdout):
        if isinstance(obj, list):
            raw_rels.extend(obj)
    releases = [
        {
            "tagName": r.get("tag_name", ""),
            "name": r.get("name", ""),
            "createdAt": r.get("created_at", ""),
            "isDraft": bool(r.get("draft", False)),
        }
        for r in raw_rels
        if not r.get("draft")
    ]

    if run_id:
        if not run_attempt or not str(run_attempt).isdigit() or int(run_attempt) < 1:
            raise RuntimeError("Run-scoped verification (--run-id) requires positive integer --run-attempt")
        max_att = int(run_attempt)
        job_attempts = fetch_run_job_attempts(repo, str(run_id), max_att)
        if not job_attempts:
            return []
        run_tag_re = re.compile(rf"^(.+)-\d{{4}}\.\d{{2}}\.\d{{2}}-\d{{4}}-r{re.escape(str(run_id))}-a(\d+)$")
        scoped = []
        for r in releases:
            tname = r.get("tagName", "")
            m = run_tag_re.fullmatch(tname)
            if not m:
                continue
            var_pref, tag_att = m.group(1), int(m.group(2))
            if var_pref in job_attempts and tag_att == job_attempts[var_pref]:
                scoped.append(tname)
        if explicit_tags:
            wanted = set(explicit_tags)
            return [t for t in scoped if t in wanted]
        return scoped

    if explicit_tags:
        wanted = set(explicit_tags)
        return [r["tagName"] for r in releases if r.get("tagName") in wanted]

    if latest_per_platform:
        seen_prefix = set()
        picked = []
        for r in releases:
            tag = r.get("tagName", "")
            prefix = re.sub(r"-\d{4}\.\d{2}\.\d{2}-\d{4}(?:-r\d+-a\d+)?$", "", tag)
            if prefix not in seen_prefix:
                seen_prefix.add(prefix)
                picked.append(tag)
        return picked

    run_dt = None
    if run_started_iso:
        try:
            run_dt = datetime.fromisoformat(run_started_iso.replace("Z", "+00:00"))
        except Exception:
            run_dt = None

    matched = []
    for r in releases:
        tag = r.get("tagName", "")
        cat = r.get("createdAt", "")
        if run_dt and cat:
            try:
                rdt = datetime.fromisoformat(cat.replace("Z", "+00:00"))
                if rdt < run_dt:
                    continue
            except Exception:
                pass
        matched.append(tag)

    if matched:
        return matched

    # Fallback: match latest release for branch/job keywords
    b_low = (branch or "").lower()
    for r in releases:
        tag = r.get("tagName", "")
        t_low = tag.lower()
        if ("rockchip" in t_low and b_low == "rockchip") or (
            "master-passwall" in t_low and "rockchip" not in t_low and b_low == "master-passwall"
        ) or (
            "duydoan-master-" in t_low and "passwall" not in t_low and "rockchip" not in t_low and b_low == "master"
        ) or ("6.12" in t_low and ("25.12" in b_low or any("6.12" in j.lower() for j in passed_jobs))):
            matched.append(tag)
            if len(matched) >= max(1, len(passed_jobs)):
                break
    return matched


def is_valid_raw_kernel_header(khdr: bytes) -> bool:
    """Validate executable raw kernel headers (excludes bare FDT/DTB and unverified uImage magic)."""
    return bool(
        (len(khdr) >= 0x40 and khdr[0x38:0x3C] == b"ARM\x64")
        or (len(khdr) >= 0x28 and khdr[0x24:0x28] == b"\x18\x28\x6f\x01")
        or (len(khdr) >= 0x206 and khdr[0x202:0x206] == b"HdrS")
        or khdr[:4] == b"\x7fELF"
    )


def _validate_mips_lzma_loader(raw: bytes) -> bool:
    """Validate OpenWrt MT7621/MIPS raw lzma-loader payload and decompress its embedded LZMA kernel to EOF."""
    if len(raw) < 512 * 1024 or b"OpenWrt kernel loader for MIPS" not in raw[:32768]:
        return False
    scan_limit = min(len(raw) - 16, 32768)
    for off in range(0, scan_limit, 4):
        prop = raw[off]
        if prop >= 225:
            continue
        dict_sz = struct.unpack_from("<I", raw, off + 1)[0]
        if dict_sz < 0x10000 or dict_sz > 0x4000000 or (dict_sz & (dict_sz - 1)) != 0:
            continue
        try:
            decomp = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
            dec = decomp.decompress(raw[off:])
            if not decomp.eof:
                continue
        except Exception:
            continue
        if len(dec) >= 1024 * 1024 and (is_valid_raw_kernel_header(dec[:1024]) or b"Linux version " in dec):
            return True
    return False


def validate_legacy_uimage(data: bytes) -> bool:
    """Verify legacy U-Boot uImage header CRC, declared length, payload CRC, strict decompression, and kernel payload."""
    if len(data) < 64 or data[:4] != b"\x27\x05\x19\x56":
        return False
    _magic, hcrc, _time, size, _load, _ep, dcrc, _os, ih_arch, ih_type, ih_comp = struct.unpack_from(">IIIIIIIBBBB", data, 0)
    if ih_type != 2 or size <= 0 or 64 + size > len(data):
        return False
    hdr_zeroed = data[:4] + b"\x00\x00\x00\x00" + data[8:64]
    if (zlib.crc32(hdr_zeroed) & 0xFFFFFFFF) != hcrc:
        return False
    payload = data[64 : 64 + size]
    if (zlib.crc32(payload) & 0xFFFFFFFF) != dcrc:
        return False
    try:
        if ih_comp == 0:
            raw = payload
        elif ih_comp == 1:
            if payload[:2] != b"\x1f\x8b":
                return False
            raw = gzip.decompress(payload)
        elif ih_comp == 2:
            if payload[:3] != b"BZh":
                return False
            raw = bz2.decompress(payload)
        elif ih_comp == 3:
            raw = lzma.decompress(payload, format=lzma.FORMAT_ALONE)
        else:
            return False
    except Exception:
        return False
    if len(raw) >= 512 * 1024 and is_valid_raw_kernel_header(raw[:1024]):
        return True
    if ih_arch == 5:  # IH_ARCH_MIPS
        if ih_comp == 0:
            return _validate_mips_lzma_loader(raw)
        return len(raw) >= 1024 * 1024 and b"Linux version " in raw
    return False


def _parse_fdt_tree(blob: bytes) -> tuple[dict, int] | None:
    """Minimal exact U-Boot/libfdt binary parser returning (root_node_dict, totalsize). Preserves all raw property bytes verbatim."""
    if len(blob) < 40 or blob[:4] != b"\xd0\x0d\xfe\xed":
        return None
    magic, totalsize, off_dt_struct, off_dt_strings, _off_rsv, _ver, _lcv, _cpu, size_strings, size_struct = struct.unpack_from(">10I", blob, 0)
    if magic != 0xD00DFEED or totalsize < 40 or totalsize > len(blob):
        return None
    if off_dt_struct + size_struct > totalsize or off_dt_strings + size_strings > totalsize:
        return None

    def read_cstr(buf: bytes, pos: int, limit: int) -> tuple[str, int] | None:
        end = buf.find(b"\x00", pos, limit)
        if end < 0:
            return None
        return buf[pos:end].decode("utf-8", errors="surrogateescape"), end + 1

    struct_end = off_dt_struct + size_struct
    strings_end = off_dt_strings + size_strings
    pos = off_dt_struct
    stack: list[dict] = []
    root: dict | None = None
    saw_end = False

    while pos + 4 <= struct_end:
        token = struct.unpack_from(">I", blob, pos)[0]
        pos += 4
        if token == 1:  # FDT_BEGIN_NODE
            res = read_cstr(blob, pos, struct_end)
            if res is None:
                return None
            name, pos = res
            pos = (pos + 3) & ~3
            node = {"props": {}, "children": {}}
            if stack:
                if name in stack[-1]["children"]:
                    return None
                stack[-1]["children"][name] = node
            else:
                if root is not None or name != "":
                    return None
                root = node
            stack.append(node)
        elif token == 2:  # FDT_END_NODE
            if not stack:
                return None
            stack.pop()
        elif token == 3:  # FDT_PROP
            if not stack or stack[-1]["children"] or pos + 8 > struct_end:
                return None
            plen, nameoff = struct.unpack_from(">II", blob, pos)
            pos += 8
            if pos + plen > struct_end:
                return None
            pdata = blob[pos : pos + plen]
            pos = (pos + plen + 3) & ~3
            nres = read_cstr(blob, off_dt_strings + nameoff, strings_end)
            if nres is None or nres[0] in stack[-1]["props"]:
                return None
            stack[-1]["props"][nres[0]] = pdata
        elif token == 4:  # FDT_NOP
            continue
        elif token == 9:  # FDT_END
            if stack or pos != struct_end:
                return None
            saw_end = True
            break
        else:
            return None

    if not saw_end or root is None or stack:
        return None
    return root, totalsize


def _fdt_raw_str(props: dict, key: str) -> str | None:
    """Decode an exact NUL-terminated FDT string property WITHOUT trimming whitespace."""
    raw = props.get(key)
    if not raw or not raw.endswith(b"\x00"):
        return None
    val = raw[:-1]
    if b"\x00" in val:
        return None
    try:
        return val.decode("ascii")
    except UnicodeDecodeError:
        return None


def extract_and_validate_fit_kernel(fit_path: str, dumpimage_out: str, work: str, out_kernel_path: str | None = None) -> bool:
    """Parse raw FIT FDT directly (verbatim U-Boot semantics), verify exact hashes & declared compression, and validate kernel payload."""
    with open(fit_path, "rb") as ff:
        fit_bytes = ff.read()
    parsed = _parse_fdt_tree(fit_bytes)
    if parsed is None:
        return False
    root, totalsize = parsed

    configs_node = root["children"].get("configurations")
    images_node = root["children"].get("images")
    if not configs_node or not images_node:
        return False

    default_cfg = _fdt_raw_str(configs_node["props"], "default")
    if not default_cfg:
        return False
    cfg_node = configs_node["children"].get(default_cfg)
    if not cfg_node:
        return False

    kname = _fdt_raw_str(cfg_node["props"], "kernel")
    if not kname:
        return False
    knode = images_node["children"].get(kname)
    if not knode:
        return False

    kprops = knode["props"]
    if _fdt_raw_str(kprops, "type") != "kernel":
        return False
    comp = _fdt_raw_str(kprops, "compression") if "compression" in kprops else "none"
    if comp is None:
        return False
    arch = _fdt_raw_str(kprops, "arch") or ""

    # Validate width of every present external descriptor before applying U-Boot precedence (data-position -> data-offset -> data)
    for dkey in ("data-position", "data-offset", "data-size"):
        if dkey in kprops and len(kprops[dkey]) != 4:
            return False
    if "data-position" in kprops:
        if "data-size" not in kprops:
            return False
        dpos = struct.unpack_from(">I", kprops["data-position"], 0)[0]
        dsize = struct.unpack_from(">I", kprops["data-size"], 0)[0]
        if dpos < totalsize or dsize <= 0 or dpos + dsize > len(fit_bytes):
            return False
        stored_bytes = fit_bytes[dpos : dpos + dsize]
    elif "data-offset" in kprops:
        if "data-size" not in kprops:
            return False
        doff = struct.unpack_from(">I", kprops["data-offset"], 0)[0]
        dsize = struct.unpack_from(">I", kprops["data-size"], 0)[0]
        dpos = ((totalsize + 3) & ~3) + doff
        if dsize <= 0 or dpos + dsize > len(fit_bytes):
            return False
        stored_bytes = fit_bytes[dpos : dpos + dsize]
    elif "data" in kprops:
        if "data-size" in kprops:
            return False
        stored_bytes = kprops["data"]
    else:
        return False

    # Verify EVERY child hash* subnode verbatim against U-Boot's exact case-sensitive allowlist
    for cname, cnode in knode["children"].items():
        if not cname.startswith("hash"):
            continue
        algo = _fdt_raw_str(cnode["props"], "algo")
        expected_val = cnode["props"].get("value")
        if algo is None or not expected_val:
            return False
        if algo == "crc32":
            actual_val = struct.pack(">I", zlib.crc32(stored_bytes) & 0xFFFFFFFF)
        elif algo in ("md5", "sha1", "sha256", "sha384", "sha512"):
            actual_val = hashlib.new(algo, stored_bytes).digest()
        else:
            return False
        if actual_val != expected_val:
            return False

    try:
        if comp == "lzma":
            raw = lzma.decompress(stored_bytes, format=lzma.FORMAT_ALONE)
        elif comp == "gzip":
            if stored_bytes[:2] != b"\x1f\x8b":
                return False
            raw = gzip.decompress(stored_bytes)
        elif comp == "bzip2":
            if stored_bytes[:3] != b"BZh":
                return False
            raw = bz2.decompress(stored_bytes)
        elif comp == "none":
            raw = stored_bytes
        else:
            return False
    except Exception:
        return False

    ok = (len(raw) >= 512 * 1024 and is_valid_raw_kernel_header(raw[:1024])) or (
        arch in ("mips", "mips64") and len(raw) >= 1024 * 1024 and b"Linux version " in raw
    )
    if ok and out_kernel_path:
        with open(out_kernel_path, "wb") as kf:
            kf.write(raw)
    return ok


def validate_kernel_file(kpath: str, work: str) -> bool:
    """Validate a raw kernel binary, legacy uImage (with CRCs), OR FIT image boot-config kernel payload."""
    if not os.path.isfile(kpath) or os.path.getsize(kpath) < 512 * 1024:
        return False
    with open(kpath, "rb") as kf:
        khdr = kf.read(1024)
    if khdr[:4] == b"\x27\x05\x19\x56":
        with open(kpath, "rb") as kf:
            return validate_legacy_uimage(kf.read())
    if khdr[:4] == b"\xd0\x0d\xfe\xed":
        di = run_cmd(["dumpimage", "-l", kpath], timeout=30)
        if di.returncode != 0:
            return False
        return extract_and_validate_fit_kernel(kpath, di.stdout, work)
    return is_valid_raw_kernel_header(khdr)


def extract_boot_partition_kernel(rom_bytes: bytes, work: str, out_kernel: str) -> bool:
    """Parse GPT or MBR partition tables from disk images (Rockchip/x86) and extract a validated boot-partition kernel."""
    part_slices: list[tuple[int, int]] = []
    if len(rom_bytes) >= 1024 and rom_bytes[512:520] == b"EFI PART":
        part_lba, num_parts, ent_size = struct.unpack_from("<QII", rom_bytes, 512 + 72)
        if ent_size >= 128 and num_parts <= 128:
            base_off = part_lba * 512
            for i in range(num_parts):
                off = base_off + i * ent_size
                if off + 56 > len(rom_bytes):
                    break
                ptype_guid = rom_bytes[off : off + 16]
                if ptype_guid == b"\x00" * 16:
                    continue
                first_lba, last_lba = struct.unpack_from("<QQ", rom_bytes, off + 32)
                if last_lba >= first_lba and (last_lba + 1) * 512 <= len(rom_bytes):
                    part_slices.append((first_lba * 512, (last_lba + 1) * 512))
    elif len(rom_bytes) >= 512 and rom_bytes[510:512] == b"\x55\xaa":
        for i in range(4):
            off = 446 + i * 16
            ptype = rom_bytes[off + 4]
            lba_start, lba_count = struct.unpack_from("<II", rom_bytes, off + 8)
            if ptype in (0, 0xEE) or lba_count == 0:
                continue
            start_b = lba_start * 512
            end_b = (lba_start + lba_count) * 512
            if end_b <= len(rom_bytes):
                part_slices.append((start_b, end_b))

    if not part_slices:
        return False

    debugfs_bin = shutil.which("debugfs") or ("/usr/sbin/debugfs" if os.path.isfile("/usr/sbin/debugfs") else None)
    sevenz_bin = shutil.which("7z")
    kernel_candidates = ("kernel.img", "boot/vmlinuz", "vmlinuz", "Image")

    for idx, (start_b, end_b) in enumerate(part_slices[:4]):
        if end_b - start_b > 128 * 1024 * 1024:
            continue
        part_img = os.path.join(work, f"boot_part_{idx}.img")
        with open(part_img, "wb") as pf:
            pf.write(rom_bytes[start_b:end_b])
        if debugfs_bin:
            for kname in kernel_candidates:
                if os.path.exists(out_kernel):
                    os.remove(out_kernel)
                run_cmd([debugfs_bin, "-R", f"dump /{kname} {out_kernel}", part_img], timeout=30)
                if validate_kernel_file(out_kernel, work):
                    return True
        if sevenz_bin:
            for kname in kernel_candidates:
                if os.path.exists(out_kernel):
                    os.remove(out_kernel)
                p = subprocess.run([sevenz_bin, "e", "-so", part_img, kname], capture_output=True, timeout=30)
                if p.returncode == 0 and len(p.stdout) > 512 * 1024:
                    with open(out_kernel, "wb") as kf:
                        kf.write(p.stdout)
                    if validate_kernel_file(out_kernel, work):
                        return True
    if os.path.exists(out_kernel):
        os.remove(out_kernel)
    return False


def verify_single_release(repo: str, tag: str) -> dict:
    t0 = time.time()
    shm_base = "/dev/shm" if os.path.isdir("/dev/shm") else tempfile.gettempdir()
    work = tempfile.mkdtemp(prefix=f"hermes_lab_{re.sub(r'[^A-Za-z0-9_.-]', '_', tag)}_", dir=shm_base)
    result = {
        "tag": tag,
        "ok": True,
        "kernel": "unknown",
        "total_profiles": 0,
        "verified_profiles": 0,
        "missing_profiles": [],
        "total_assets": 0,
        "offload": [],
        "has_modem_app": False,
        "wwan_kmods": [],
        "passwall": False,
        "rom_sample": "",
        "sha256_ok": False,
        "flash_format": "",
        "flash_ok": False,
        "squashfs_ok": False,
        "qemu_aarch64_ok": False,
        "kernel_image_ok": False,
        "errors": [],
        "elapsed_s": 0.0,
    }

    try:
        v_res = run_cmd(["gh", "api", f"repos/{repo}/releases/tags/{tag}"], timeout=45, retries=4)
        if v_res.returncode != 0:
            result["ok"] = False
            result["errors"].append(f"Không đọc được release {tag}: {v_res.stderr.strip()}")
            return result

        rel_info = json.loads(v_res.stdout)
        assets = rel_info.get("assets") or []
        asset_map = {a["name"]: int(a.get("size") or 0) for a in assets if a.get("name")}
        result["total_assets"] = len(asset_map)

        # Download metadata files
        dl_meta = run_cmd(
            [
                "gh", "release", "download", tag, "--repo", repo,
                "-p", "profiles.json", "-p", "sha256sums", "-p", "*.manifest",
                "-D", work,
            ],
            timeout=90,
            retries=3,
        )
        if dl_meta.returncode != 0:
            # Try individual downloads if one pattern is absent
            for pat in ("profiles.json", "sha256sums", "*.manifest"):
                run_cmd(["gh", "release", "download", tag, "--repo", repo, "-p", pat, "-D", work], timeout=60, retries=3)

        sha_map = parse_sha256sums(os.path.join(work, "sha256sums"))

        # Gate 1A: profiles.json all-devices completeness
        prof_path = os.path.join(work, "profiles.json")
        if os.path.isfile(prof_path):
            with open(prof_path, "r", encoding="utf-8") as f:
                pdata = json.load(f)
            profiles = pdata.get("profiles") or {}
            result["total_profiles"] = len(profiles)
            for pid, pinfo in sorted(profiles.items()):
                imgs = [im.get("name", "") for im in (pinfo.get("images") or []) if im.get("name")]
                present = [im for im in imgs if asset_map.get(im, 0) > 65536]
                if not present and imgs:
                    # Fallback match by profile slug in asset names
                    present = [an for an in asset_map if pid in an and asset_map[an] > 65536]
                if present:
                    result["verified_profiles"] += 1
                else:
                    result["missing_profiles"].append(pid)
            if result["missing_profiles"]:
                result["ok"] = False
                result["errors"].append(f"Thiếu ROM của {len(result['missing_profiles'])} model: {', '.join(result['missing_profiles'][:5])}")
        else:
            result["ok"] = False
            result["errors"].append("Không tìm thấy profiles.json")

        # Gate 1B: .manifest package & kernel audit
        manifests = [os.path.join(work, fn) for fn in os.listdir(work) if fn.endswith(".manifest")]
        mf_pkgs = set()
        for mp in manifests:
            with open(mp, "r", encoding="utf-8", errors="replace") as f:
                for ln in f:
                    pkg, _, ver = ln.partition(" - ")
                    pkg = pkg.strip()
                    if pkg:
                        mf_pkgs.add(pkg)
                        if pkg == "kernel":
                            m = re.match(r"(\d+\.\d+\.\d+)", ver.strip())
                            if m:
                                result["kernel"] = m.group(1)

        result["has_modem_app"] = "luci-app-doanduy-modem" in mf_pkgs
        result["passwall"] = ("luci-app-passwall" in mf_pkgs) or ("luci-app-passwall2" in mf_pkgs)
        for k in ("kmod-qca-nss-drv", "kmod-qca-nss-ecm", "kmod-qcom-ppe", "kmod-mediatek_hnat", "kmod-mt_wifi", "kmod-warp", "bridger"):
            if k in mf_pkgs:
                result["offload"].append(k)
        for wk in ("kmod-usb-net-qmi-wwan", "kmod-usb-net-cdc-mbim", "kmod-mtk-t7xx", "kmod-mhi-net", "atinout"):
            if wk in mf_pkgs:
                result["wwan_kmods"].append(wk)

        if not manifests:
            result["ok"] = False
            result["errors"].append("Không tìm thấy tệp .manifest trong release!")
        elif not result["has_modem_app"]:
            result["ok"] = False
            result["errors"].append("Thiếu gói luci-app-doanduy-modem trong manifest!")

        # Gate 2: Download 1 representative sysupgrade ROM (.itb preferred on Filogic, else .bin / .img.gz)
        candidates = [
            n for n in sorted(asset_map)
            if (
                "squashfs-sysupgrade.itb" in n
                or "squashfs-sysupgrade.bin" in n
                or "squashfs-nand-sysupgrade.bin" in n
                or "squashfs-sysupgrade.img.gz" in n
                or "squashfs-combined-efi.img.gz" in n
            ) and asset_map[n] > 4 * 1024 * 1024
        ]
        if not candidates:
            candidates = [
                n for n in sorted(asset_map)
                if ("sysupgrade.itb" in n or "sysupgrade.bin" in n or "sysupgrade.img.gz" in n or n.endswith(".ubi")) and asset_map[n] > 4 * 1024 * 1024
            ]
        if not candidates:
            result["ok"] = False
            result["errors"].append("Không tìm thấy file ROM sysupgrade nào để nạp thử!")
            return result

        # Prefer squashfs-sysupgrade.itb if available so FIT + SquashFS + Kernel Image are all tested
        itb_cands = [c for c in candidates if c.endswith(".itb")]
        sample_name = itb_cands[0] if itb_cands else candidates[0]
        result["rom_sample"] = sample_name

        dl_rom = run_cmd(
            ["gh", "release", "download", tag, "--repo", repo, "-p", sample_name, "-D", work],
            timeout=180,
            retries=3,
        )
        rom_path = os.path.join(work, sample_name)
        if dl_rom.returncode != 0 or not os.path.isfile(rom_path):
            result["ok"] = False
            result["errors"].append(f"Tải ROM mẫu {sample_name} thất bại")
            return result

        # Verify SHA-256
        actual_sha = sha256_file(rom_path)
        expected_sha = sha_map.get(sample_name)
        if expected_sha:
            result["sha256_ok"] = (actual_sha.lower() == expected_sha.lower())
            if not result["sha256_ok"]:
                result["ok"] = False
                result["errors"].append(f"Lệch SHA-256 trên {sample_name}!")
        elif sha_map:
            result["sha256_ok"] = False
            result["ok"] = False
            result["errors"].append(f"Thiếu mã SHA-256 cho {sample_name} trong sha256sums!")
        else:
            result["sha256_ok"] = False
            result["ok"] = False
            result["errors"].append("Không tìm thấy tệp sha256sums trong release!")

        if sample_name.endswith(".img.gz"):
            with open(rom_path, "rb") as rf:
                # Stream-tolerant gzip decompression ignores appended fwtool metadata bytes after gzip EOF
                rom_bytes = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(rf.read())
        else:
            with open(rom_path, "rb") as rf:
                rom_bytes = rf.read()

        # Check FIT vs sysupgrade-tar vs raw kernel+squashfs
        sqsh_path = os.path.join(work, "rootfs.sqsh")
        kernel_raw_path = os.path.join(work, "kernel.bin")

        if rom_bytes[:4] == b"\xd0\x0d\xfe\xed":
            # FIT Image (.itb or FIT-based .bin)
            di = run_cmd(["dumpimage", "-l", rom_path], timeout=30)
            if di.returncode == 0 and "Kernel Image" in di.stdout and "Flat Device Tree" in di.stdout:
                result["flash_format"] = "FIT (.itb/.bin U-Boot + Sysupgrade)"
                result["flash_ok"] = True
                if extract_and_validate_fit_kernel(rom_path, di.stdout, work, kernel_raw_path):
                    result["kernel_image_ok"] = True
            else:
                result["ok"] = False
                result["errors"].append("FIT header lỗi khi kiểm tra bằng dumpimage -l")
        elif tarfile.is_tarfile(rom_path):
            with tarfile.open(rom_path, "r:*") as tf:
                names = tf.getnames()
                has_ctrl = any(n.endswith("/CONTROL") for n in names)
                root_members = [m for m in tf.getmembers() if m.name.endswith("/root") and m.size > 1024 * 1024]
                kern_members = [m for m in tf.getmembers() if m.name.endswith("/kernel") and m.size > 512 * 1024]
                if has_ctrl and root_members and kern_members:
                    result["flash_format"] = "Sysupgrade TAR (CONTROL + kernel + root)"
                    result["flash_ok"] = True
                    with tf.extractfile(root_members[0]) as src, open(sqsh_path, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    with tf.extractfile(kern_members[0]) as src, open(kernel_raw_path, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                else:
                    result["ok"] = False
                    result["errors"].append(f"Cấu trúc sysupgrade-tar thiếu thành phần: {names[:5]}")
        else:
            # Raw append-kernel + squashfs + fwtool metadata
            has_meta = b'"metadata_version"' in rom_bytes[-8192:]
            hsqs_pos = rom_bytes.find(b"hsqs")
            if hsqs_pos > 0 or has_meta:
                result["flash_format"] = "Raw Sysupgrade + fwtool Metadata"
                result["flash_ok"] = True
            else:
                result["ok"] = False
                result["errors"].append("Định dạng ROM không nhận diện được FIT/TAR/SquashFS")

        # Carve SquashFS if not already extracted from tar
        if not os.path.isfile(sqsh_path):
            hsqs_idx = rom_bytes.find(b"hsqs")
            if hsqs_idx >= 0:
                with open(sqsh_path, "wb") as sf:
                    sf.write(rom_bytes[hsqs_idx:])

        # Gate 3: Extract SquashFS & audit real router filesystem
        if os.path.isfile(sqsh_path):
            sq_info = run_cmd(["unsquashfs", "-s", sqsh_path], timeout=30)
            sqroot = os.path.join(work, "sqroot")
            run_cmd(
                [
                    "unsquashfs", "-f", "-d", sqroot, sqsh_path,
                    "bin", "sbin", "lib", "usr/bin", "usr/sbin", "usr/lib",
                    "usr/libexec", "etc/uci-defaults", "etc/init.d", "www/luci-static/resources/view/modem",
                ],
                timeout=60,
            )
            req_files = [
                "bin/busybox",
                "lib/netifd/proto/duydoan5g.sh",
                "usr/bin/duydoan5g_dialer.sh",
                "usr/bin/read_pcie_sms.lua",
                "usr/bin/daily_vip_renew.sh",
                "etc/uci-defaults/99-luci-app-doanduy-modem",
            ]
            missing_rf = [rf for rf in req_files if not os.path.exists(os.path.join(sqroot, rf))]
            if not missing_rf:
                result["squashfs_ok"] = True
            else:
                result["ok"] = False
                result["errors"].append(f"RootFS SquashFS thiếu file cốt lõi: {missing_rf}")

            # Gate 4A: Execute real target binaries inside extracted ROM via matching QEMU user-mode emulator
            bb_bin = os.path.join(sqroot, "bin/busybox")
            qemu_prefix = None
            if os.path.exists(bb_bin):
                with open(bb_bin, "rb") as bbf:
                    elf_hdr = bbf.read(20)
                if len(elf_hdr) >= 20 and elf_hdr[:4] == b"\x7fELF":
                    e_data = elf_hdr[5]
                    endian = "<" if e_data == 1 else ">"
                    e_machine = int.from_bytes(elf_hdr[18:20], "little" if endian == "<" else "big")
                    if e_machine == 183:  # EM_AARCH64
                        q = shutil.which("qemu-aarch64-static")
                        qemu_prefix = [q, "-L", sqroot] if q else None
                    elif e_machine == 40:  # EM_ARM (ARMv7 ipq40xx)
                        q = shutil.which("qemu-arm-static")
                        qemu_prefix = [q, "-L", sqroot] if q else None
                    elif e_machine == 8:  # EM_MIPS
                        q = shutil.which("qemu-mipsel-static" if e_data == 1 else "qemu-mips-static")
                        qemu_prefix = [q, "-L", sqroot] if q else None
                    elif e_machine == 62:  # EM_X86_64
                        q = shutil.which("qemu-x86_64-static")
                        qemu_prefix = [q, "-L", sqroot] if q else None
            if qemu_prefix is not None and os.path.exists(bb_bin):
                scripts_to_check = [
                    os.path.join(sqroot, "lib/netifd/proto/duydoan5g.sh"),
                    os.path.join(sqroot, "usr/bin/duydoan5g_dialer.sh"),
                    os.path.join(sqroot, "usr/bin/daily_vip_renew.sh"),
                    os.path.join(sqroot, "etc/uci-defaults/99-luci-app-doanduy-modem"),
                ]
                qemu_ok = True
                for sc in scripts_to_check:
                    if os.path.isfile(sc):
                        chk = run_cmd([*qemu_prefix, bb_bin, "sh", "-n", sc], timeout=20)
                        if chk.returncode != 0:
                            qemu_ok = False
                            result["errors"].append(f"Lỗi cú pháp sh trong {os.path.basename(sc)}: {chk.stderr.strip()}")
                lua_bin = os.path.join(sqroot, "usr/bin/lua")
                sms_lua = os.path.join(sqroot, "usr/bin/read_pcie_sms.lua")
                if os.path.exists(lua_bin) and os.path.isfile(sms_lua):
                    lchk = run_cmd([*qemu_prefix, lua_bin, "-e", f"assert(loadfile({sms_lua!r}))"], timeout=20)
                    if lchk.returncode != 0:
                        qemu_ok = False
                        result["errors"].append(f"Lỗi Lua trên read_pcie_sms.lua: {lchk.stderr.strip()}")
                result["qemu_aarch64_ok"] = qemu_ok
                if not qemu_ok:
                    result["ok"] = False
            else:
                result["ok"] = False
                result["errors"].append("Thiếu trình giả lập QEMU phù hợp kiến trúc để kiểm định busybox/lua!")
        else:
            result["ok"] = False
            result["errors"].append("Không trích xuất được phân vùng SquashFS từ ROM mẫu!")

        # Gate 4B: Extract boot-partition kernel for MBR/GPT disk images (Rockchip/x86) if not already extracted
        if not os.path.isfile(kernel_raw_path) and sample_name.endswith(".img.gz"):
            extract_boot_partition_kernel(rom_bytes, work, kernel_raw_path)

        # Strict kernel payload verification (FIT must unpack & validate its configured kernel image; no bare FDT/magic fallback)
        if not result["kernel_image_ok"] and os.path.isfile(kernel_raw_path):
            if validate_kernel_file(kernel_raw_path, work):
                result["kernel_image_ok"] = True
            else:
                result["ok"] = False
                result["errors"].append("Header kernel đã giải nén không khớp chuẩn ARM64/ARM32/x86/uImage/ELF!")
        elif not result["kernel_image_ok"] and result["flash_ok"] and rom_bytes[:4] == b"\x27\x05\x19\x56":
            if validate_legacy_uimage(rom_bytes):
                result["kernel_image_ok"] = True
            else:
                result["ok"] = False
                result["errors"].append("Legacy uImage không qua được kiểm tra CRC/kích thước/payload kernel!")
        if not result["kernel_image_ok"]:
            result["ok"] = False
            result["errors"].append("Không xác thực được ảnh kernel trong ROM mẫu!")

    except Exception as e:
        result["ok"] = False
        result["errors"].append(f"Exception: {e}")
    finally:
        result["elapsed_s"] = round(time.time() - t0, 1)
        shutil.rmtree(work, ignore_errors=True)

    return result


def format_telegram_section(results: list) -> str:
    if not results:
        return "\n🧪 <b>Phòng Lab Máy Ảo:</b> Không phát hiện Release mới trong lượt chạy này."

    lines = ["\n🧪 <b>BÁO CÁO PHÒNG LAB MÁY ẢO DEBIAN (QEMU ARM64 &amp; FLASH QA):</b>"]
    for r in results:
        icon = "✅" if r["ok"] else "❌"
        tag = html.escape(r["tag"])
        prof_txt = f"{r['verified_profiles']}/{r['total_profiles']} thiết bị" if r["total_profiles"] else f"{r['total_assets']} files"
        offload_txt = ", ".join(r["offload"]) if r["offload"] else "Standard"
        pw_txt = "Có PassWall" if r["passwall"] else "Thuần"
        sha_txt = "OK" if r["sha256_ok"] else "LỖI"
        fl_txt = f"OK ({html.escape(r['flash_format'])})" if r["flash_ok"] else "LỖI"
        sq_txt = "OK" if r["squashfs_ok"] else "LỖI"
        qm_txt = "OK (QEMU busybox+lua)" if r["qemu_aarch64_ok"] else "LỖI"
        kn_txt = f"Linux {html.escape(r['kernel'])}" + (" (Kernel OK)" if r["kernel_image_ok"] else " (Chưa xác thực)")
        lines.append(
            f"{icon} <b><code>{tag}</code></b> ({r['elapsed_s']}s)\n"
            f"  • <b>Thiết bị &amp; SHA256:</b> {prof_txt} | SHA256: {sha_txt} | {pw_txt}\n"
            f"  • <b>Nạp ROM (Flashability):</b> {fl_txt}\n"
            f"  • <b>Kernel &amp; Offload:</b> {kn_txt} | <code>{html.escape(offload_txt)}</code>\n"
            f"  • <b>RootFS &amp; QEMU Lab:</b> SquashFS {sq_txt} | QEMU {qm_txt} | Modem5G: {'OK' if r['has_modem_app'] else 'THIẾU'}"
        )
        for err in r["errors"][:3]:
            lines.append(f"  ⚠️ <i>{html.escape(err)}</i>")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Hermes Debian VM Virtual Lab ROM Verifier")
    ap.add_argument("--repo", default="Doanduy09/Duydoan-IPQ-MTK")
    ap.add_argument("--run-id", default="")
    ap.add_argument("--run-attempt", default="")
    ap.add_argument("--expected-count", type=int, default=0)
    ap.add_argument("--expected-prefixes", default="")
    ap.add_argument("--branch", default="")
    ap.add_argument("--run-started-at", default="")
    ap.add_argument("--passed-jobs", default="")
    ap.add_argument("--tag", action="append", default=[])
    ap.add_argument("--latest-all", action="store_true")
    ap.add_argument("--send-telegram", action="store_true")
    args = ap.parse_args()

    os.makedirs(os.path.dirname(LOCK_PATH), exist_ok=True)
    os.makedirs(REPORT_DIR, exist_ok=True)

    with open(LOCK_PATH, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        passed_jobs = [j.strip() for j in args.passed_jobs.split("||") if j.strip()]
        tags = find_matching_releases(
            args.repo,
            args.run_started_at,
            args.branch,
            passed_jobs,
            args.tag,
            args.latest_all,
            args.run_id,
            args.run_attempt,
        )
        results = [verify_single_release(args.repo, t) for t in tags]

        stamp = args.run_id or datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out_json = os.path.join(REPORT_DIR, f"lab_{stamp}.json")
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump({"repo": args.repo, "run_id": args.run_id, "results": results}, f, ensure_ascii=False, indent=2)

        tg_block = format_telegram_section(results)
        print(tg_block)

        if args.send_telegram:
            tok = os.environ.get("TG_BOT_TOKEN", "").strip()
            cid = os.environ.get("TG_CHAT_ID", "").strip()
            if tok and cid:
                header = "🧪 <b>PHÒNG LAB MÁY ẢO DEBIAN — KIỂM ĐỊNH TOÀN BỘ ROM</b>\n━━━━━━━━━━━━━━━━━━━"
                msg = f"{header}{tg_block}"
                tg_res = run_cmd(
                    [
                        "curl", "-4", "-sS", "--fail-with-body", "--retry", "2", "-m", "15",
                        "-X", "POST", f"https://api.telegram.org/bot{tok}/sendMessage",
                        "--data-urlencode", f"chat_id={cid}",
                        "--data-urlencode", "parse_mode=HTML",
                        "--data-urlencode", "disable_web_page_preview=true",
                        "--data-urlencode", f"text={msg[:3900]}",
                    ],
                    timeout=25,
                )
                try:
                    tg_ok = tg_res.returncode == 0 and bool(json.loads(tg_res.stdout or "{}").get("ok"))
                except Exception:
                    tg_ok = False
                if not tg_ok:
                    print(f"[WARN] Telegram send failed: rc={tg_res.returncode} body={(tg_res.stdout or tg_res.stderr)[:200]}", file=sys.stderr, flush=True)

        def parse_variant_prefix(tag_str: str) -> str:
            m_var = re.fullmatch(r"(.+)-\d{4}\.\d{2}\.\d{2}-\d{4}(?:-r\d+-a\d+)?", tag_str)
            return m_var.group(1) if m_var else tag_str

        expected_prefixes = [p.strip() for p in args.expected_prefixes.split(",") if p.strip()]
        verified_variants = {
            parse_variant_prefix(r["tag"])
            for r in results
            if r["ok"] and r["kernel_image_ok"]
        }
        expected_min = max(args.expected_count, len(passed_jobs) if args.run_id else 0, len(set(expected_prefixes)))
        count_ok = bool(results) and (expected_min == 0 or len(verified_variants) >= expected_min)
        prefixes_ok = all(pref in verified_variants for pref in expected_prefixes)
        return 0 if (count_ok and prefixes_ok and all(r["ok"] and r["kernel_image_ok"] for r in results)) else 2


if __name__ == "__main__":
    sys.exit(main())
# [/VERIFIED-GOLDEN]
