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
            ("zwrt" in t_low or "zte-zx279" in t_low) and ("zwrt" in b_low or "zte" in b_low)
        ) or (
            ("wifi7" in t_low or "qualcommbe" in t_low) and ("wifi7" in b_low or "qualcommbe" in b_low)
        ) or (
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


MAX_DECOMPRESSED_BYTES = 640 * 1024 * 1024


def stream_decompress_img_gz(gz_path: str, dst_path: str, max_bytes: int = MAX_DECOMPRESSED_BYTES) -> int:
    """Stream-decompress .img.gz directly to disk with bounded 1 MiB output chunks, EOF validation, and hard size cap."""
    decomp = zlib.decompressobj(16 + zlib.MAX_WBITS)
    chunk_cap = 1024 * 1024
    total = 0
    with open(gz_path, "rb") as src, open(dst_path, "wb") as dst:
        while not decomp.eof:
            chunk = src.read(chunk_cap)
            if not chunk:
                break
            pending = chunk
            while pending and not decomp.eof:
                step_cap = min(chunk_cap, max_bytes - total + 1)
                out = decomp.decompress(pending, step_cap)
                if out:
                    total += len(out)
                    if total > max_bytes:
                        raise RuntimeError(f"Decompressed disk image exceeds hard cap ({max_bytes} bytes)")
                    dst.write(out)
                pending = decomp.unconsumed_tail
        if not decomp.eof:
            raise RuntimeError("Truncated or corrupt gzip stream (missing EOF trailer)")
        while True:
            tail = decomp.flush(chunk_cap)
            if not tail:
                break
            total += len(tail)
            if total > max_bytes:
                raise RuntimeError(f"Decompressed disk image exceeds hard cap ({max_bytes} bytes)")
            dst.write(tail)
    return total


def _copy_file_slice(src_path: str, start_b: int, length_b: int, dst_path: str) -> None:
    rem = length_b
    with open(src_path, "rb") as sf, open(dst_path, "wb") as df:
        sf.seek(start_b)
        while rem > 0:
            buf = sf.read(min(1024 * 1024, rem))
            if not buf:
                break
            df.write(buf)
            rem -= len(buf)


def extract_disk_partitions(disk_path: str, work: str, out_kernel: str, out_sqsh: str) -> tuple[bool, bool]:
    """Parse GPT/MBR from disk file on disk (zero full-image RAM reads) and extract boot kernel + exact rootfs SquashFS."""
    disk_size = os.path.getsize(disk_path)
    part_slices: list[tuple[int, int]] = []
    with open(disk_path, "rb") as df:
        hdr = df.read(1024)
        if len(hdr) >= 1024 and hdr[512:520] == b"EFI PART":
            part_lba, num_parts, ent_size = struct.unpack_from("<QII", hdr, 512 + 72)
            if ent_size >= 128 and num_parts <= 128:
                base_off = part_lba * 512
                df.seek(base_off)
                tbl = df.read(num_parts * ent_size)
                for i in range(num_parts):
                    off = i * ent_size
                    if off + 56 > len(tbl):
                        break
                    if tbl[off : off + 16] == b"\x00" * 16:
                        continue
                    first_lba, last_lba = struct.unpack_from("<QQ", tbl, off + 32)
                    if last_lba >= first_lba and (last_lba + 1) * 512 <= disk_size:
                        part_slices.append((first_lba * 512, (last_lba + 1) * 512))
        elif len(hdr) >= 512 and hdr[510:512] == b"\x55\xaa":
            for i in range(4):
                off = 446 + i * 16
                ptype = hdr[off + 4]
                lba_start, lba_count = struct.unpack_from("<II", hdr, off + 8)
                if ptype in (0, 0xEE) or lba_count == 0:
                    continue
                start_b = lba_start * 512
                end_b = (lba_start + lba_count) * 512
                if end_b <= disk_size:
                    part_slices.append((start_b, end_b))

    if not part_slices:
        return False, False

    debugfs_bin = shutil.which("debugfs") or ("/usr/sbin/debugfs" if os.path.isfile("/usr/sbin/debugfs") else None)
    sevenz_bin = shutil.which("7z")
    kernel_candidates = ("kernel.img", "boot/vmlinuz", "vmlinuz", "Image")
    kern_ok = False
    sqsh_ok = False

    for idx, (start_b, end_b) in enumerate(part_slices[:4]):
        plen = end_b - start_b
        if idx >= 1 and not sqsh_ok:
            with open(disk_path, "rb") as df:
                df.seek(start_b)
                magic4 = df.read(4)
            if magic4 == b"hsqs":
                _copy_file_slice(disk_path, start_b, plen, out_sqsh)
                sqsh_ok = True
                continue
        if not kern_ok and plen <= 128 * 1024 * 1024:
            part_img = os.path.join(work, f"boot_part_{idx}.img")
            try:
                _copy_file_slice(disk_path, start_b, plen, part_img)
                if debugfs_bin:
                    for kname in kernel_candidates:
                        if os.path.exists(out_kernel):
                            os.remove(out_kernel)
                        run_cmd([debugfs_bin, "-R", f"dump /{kname} {out_kernel}", part_img], timeout=30)
                        if validate_kernel_file(out_kernel, work):
                            kern_ok = True
                            break
                if not kern_ok and sevenz_bin:
                    for kname in kernel_candidates:
                        if os.path.exists(out_kernel):
                            os.remove(out_kernel)
                        try:
                            p = subprocess.run([sevenz_bin, "e", "-so", part_img, kname], capture_output=True, timeout=30)
                        except subprocess.TimeoutExpired:
                            continue
                        if p.returncode == 0 and len(p.stdout) > 512 * 1024:
                            with open(out_kernel, "wb") as kf:
                                kf.write(p.stdout)
                            if validate_kernel_file(out_kernel, work):
                                kern_ok = True
                                break
            finally:
                if os.path.exists(part_img):
                    os.remove(part_img)

    if not kern_ok and os.path.exists(out_kernel):
        os.remove(out_kernel)
    return kern_ok, sqsh_ok


def extract_fit_squashfs(fit_path: str, out_sqsh: str) -> bool:
    """Locate SquashFS strictly via FIT FDT subimage metadata or exact external-data end boundary (no blind substring scan)."""
    with open(fit_path, "rb") as ff:
        fit_bytes = ff.read()
    parsed = _parse_fdt_tree(fit_bytes)
    if parsed is None:
        return False
    root, totalsize = parsed
    images_node = root["children"].get("images")
    if not images_node:
        return False

    max_end = totalsize
    for iname, inode in images_node["children"].items():
        ip = inode["props"]
        itype = _fdt_raw_str(ip, "type") or ""
        blob = None
        if "data-position" in ip and "data-size" in ip and len(ip["data-position"]) == 4 and len(ip["data-size"]) == 4:
            dpos = struct.unpack_from(">I", ip["data-position"], 0)[0]
            dsize = struct.unpack_from(">I", ip["data-size"], 0)[0]
            if dpos >= totalsize and dpos + dsize <= len(fit_bytes):
                max_end = max(max_end, dpos + dsize)
                if itype == "filesystem" or iname.startswith("rootfs"):
                    blob = fit_bytes[dpos : dpos + dsize]
        elif "data-offset" in ip and "data-size" in ip and len(ip["data-offset"]) == 4 and len(ip["data-size"]) == 4:
            doff = struct.unpack_from(">I", ip["data-offset"], 0)[0]
            dsize = struct.unpack_from(">I", ip["data-size"], 0)[0]
            dpos = ((totalsize + 3) & ~3) + doff
            if dpos + dsize <= len(fit_bytes):
                max_end = max(max_end, dpos + dsize)
                if itype == "filesystem" or iname.startswith("rootfs"):
                    blob = fit_bytes[dpos : dpos + dsize]
        elif "data" in ip and (itype == "filesystem" or iname.startswith("rootfs")):
            blob = ip["data"]
        if blob is not None and blob[:4] == b"hsqs":
            with open(out_sqsh, "wb") as sf:
                sf.write(blob)
            return True

    # Also allow OpenWrt pad-rootfs immediately after the FIT end (aligned to 4B / 4KiB / 64KiB / 128KiB)
    for align in (1, 4, 4096, 65536, 131072):
        off = (max_end + align - 1) & ~(align - 1) if align > 1 else max_end
        if off + 4 <= len(fit_bytes) and fit_bytes[off : off + 4] == b"hsqs":
            with open(out_sqsh, "wb") as sf:
                sf.write(fit_bytes[off:])
            return True
    return False


def extract_ubi_volumes(ubi_path: str, out_kernel: str, out_sqsh: str) -> tuple[bool, bool]:
    """Strictly parse UBI EC/VID headers (CRC-32 verified) & volume table (0x7FFFEFFF) to reconstruct kernel & rootfs."""
    sz = os.path.getsize(ubi_path)
    if sz < 131072:
        return False, False
    with open(ubi_path, "rb") as uf:
        hdr0 = uf.read(64)
        if len(hdr0) != 64 or hdr0[:4] != b"UBI#" or hdr0[4] != 1:
            return False, False
        ec_crc0 = struct.unpack_from(">I", hdr0, 60)[0]
        if ((~zlib.crc32(hdr0[:60])) & 0xFFFFFFFF) != ec_crc0:
            return False, False
        # Detect PEB stride from next valid EC header (128 KiB, 256 KiB, 512 KiB, or 64 KiB)
        peb_size = None
        for cand in (131072, 262144, 524288, 65536):
            if cand + 64 <= sz:
                uf.seek(cand)
                h = uf.read(64)
                if len(h) == 64 and h[:4] == b"UBI#" and h[4] == 1 and ((~zlib.crc32(h[:60])) & 0xFFFFFFFF) == struct.unpack_from(">I", h, 60)[0]:
                    peb_size = cand
                    break
        if peb_size is None:
            return False, False

        vol_names: dict[int, str] = {}
        vol_lebs: dict[int, dict[int, bytes]] = {}
        for peb_off in range(0, sz - 64 + 1, peb_size):
            uf.seek(peb_off)
            ec = uf.read(64)
            if len(ec) != 64 or ec[:4] != b"UBI#" or ec[4] != 1:
                continue
            if ((~zlib.crc32(ec[:60])) & 0xFFFFFFFF) != struct.unpack_from(">I", ec, 60)[0]:
                return False, False
            vid_off, data_off = struct.unpack_from(">II", ec, 16)
            if vid_off < 64 or data_off <= vid_off or peb_off + data_off > sz:
                continue
            uf.seek(peb_off + vid_off)
            vid = uf.read(64)
            if len(vid) != 64 or vid[:4] != b"UBI!" or vid[4] != 1:
                continue
            if ((~zlib.crc32(vid[:60])) & 0xFFFFFFFF) != struct.unpack_from(">I", vid, 60)[0]:
                return False, False
            vol_id, lnum = struct.unpack_from(">II", vid, 8)
            data_size = struct.unpack_from(">I", vid, 20)[0]
            leb_max = peb_size - data_off
            uf.seek(peb_off + data_off)
            payload = uf.read(data_size if (0 < data_size <= leb_max) else leb_max)
            if vol_id == 0x7FFFEFFF and not vol_names:
                # UBI layout volume table: 172-byte records
                for rec_idx in range(min(128, len(payload) // 172)):
                    rec = payload[rec_idx * 172 : (rec_idx + 1) * 172]
                    res_pebs = struct.unpack_from(">I", rec, 0)[0]
                    name_len = struct.unpack_from(">H", rec, 14)[0]
                    if res_pebs > 0 and 0 < name_len <= 127:
                        vname = rec[16 : 16 + name_len].decode("ascii", errors="ignore")
                        vol_names[rec_idx] = vname
            elif vol_id < 0x7FFF0000:
                vol_lebs.setdefault(vol_id, {})[lnum] = payload

    kern_ok = False
    sqsh_ok = False
    for vid, vname in vol_names.items():
        lebs = vol_lebs.get(vid)
        if not lebs:
            continue
        blob = b"".join(lebs[i] for i in sorted(lebs))
        if vname == "kernel" and len(blob) >= 512 * 1024:
            with open(out_kernel, "wb") as kf:
                kf.write(blob)
            kern_ok = True
        elif vname == "rootfs" and blob[:4] == b"hsqs":
            with open(out_sqsh, "wb") as sf:
                sf.write(blob)
            sqsh_ok = True
    return kern_ok, sqsh_ok


def extract_legacy_uimage_squashfs(rom_path: str, out_sqsh: str) -> bool:
    """Validate legacy uImage CRC & locate SquashFS strictly at header+ih_size (or aligned eraseblock boundary)."""
    with open(rom_path, "rb") as rf:
        rom_bytes = rf.read()
    if not validate_legacy_uimage(rom_bytes):
        return False
    ih_size = struct.unpack_from(">I", rom_bytes, 12)[0]
    base = 64 + ih_size
    for align in (1, 4, 4096, 65536, 131072):
        off = (base + align - 1) & ~(align - 1) if align > 1 else base
        if off + 4 <= len(rom_bytes) and rom_bytes[off : off + 4] == b"hsqs":
            with open(out_sqsh, "wb") as sf:
                sf.write(rom_bytes[off:])
            return True
    return False


def _pick_primary_image(profile_id: str, profile: dict, target_name: str, asset_map: dict[str, int]) -> dict | None:
    images = profile.get("images") or []
    if target_name == "x86/64":
        # Prefer SquashFS .img.gz before ranking EFI over BIOS (ImmortalWrt lists .vmdk before squashfs .img.gz!)
        for want in ("combined-efi", "combined"):
            for im in images:
                name = str(im.get("name") or "")
                if (
                    im.get("type") == want
                    and im.get("filesystem") == "squashfs"
                    and name.endswith(".img.gz")
                    and name in asset_map
                ):
                    return im
        for want in ("combined-efi", "combined"):
            for im in images:
                name = str(im.get("name") or "")
                if im.get("type") == want and name.endswith(".img.gz") and name in asset_map:
                    return im
    for im in images:
        if im.get("type") == "sysupgrade" and im.get("name") in asset_map:
            return im
    for im in images:
        if im.get("type") == "factory" and im.get("name") in asset_map:
            return im
    return None


def verify_single_release(
    repo: str,
    tag: str,
    smoke_only: bool = False,
    receipt_path: str = "",
    local_dir: str = "",
) -> dict:
    t0 = time.time()
    base_dir = "/mnt/hermes_lab_tmp" if (os.path.isdir("/mnt") and os.access("/mnt", os.W_OK)) else tempfile.gettempdir()
    os.makedirs(base_dir, exist_ok=True)
    work = tempfile.mkdtemp(prefix=f"hermes_lab_{re.sub(r'[^A-Za-z0-9_.-]', '_', tag)}_", dir=base_dir)
    result = {
        "tag": tag,
        "mode": "smoke" if smoke_only else "full",
        "ok": True,
        "full_verified": False,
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
        if local_dir:
            if not os.path.isdir(local_dir):
                result["ok"] = False
                result["errors"].append(f"Local firmware dir missing: {local_dir}")
                return result
            asset_map = {
                fn: os.path.getsize(os.path.join(local_dir, fn))
                for fn in os.listdir(local_dir)
                if os.path.isfile(os.path.join(local_dir, fn))
            }
            for fn in list(asset_map):
                if fn in ("profiles.json", "sha256sums") or fn.endswith(".manifest"):
                    shutil.copyfile(os.path.join(local_dir, fn), os.path.join(work, fn))
        else:
            v_res = run_cmd(["gh", "api", f"repos/{repo}/releases/tags/{tag}"], timeout=45, retries=4)
            if v_res.returncode != 0:
                result["ok"] = False
                result["errors"].append(f"Không đọc được release {tag}: {v_res.stderr.strip()}")
                return result
            rel_info = json.loads(v_res.stdout)
            assets = rel_info.get("assets") or []
            asset_map = {a["name"]: int(a.get("size") or 0) for a in assets if a.get("name")}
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
                for pat in ("profiles.json", "sha256sums", "*.manifest"):
                    run_cmd(["gh", "release", "download", tag, "--repo", repo, "-p", pat, "-D", work], timeout=60, retries=3)

        result["total_assets"] = len(asset_map)
        cs_file = os.path.join(work, "sha256sums")
        prof_path = os.path.join(work, "profiles.json")

        if receipt_path:
            with open(receipt_path, encoding="utf-8") as rf:
                rec = json.load(rf)
            if not os.path.isfile(cs_file) or sha256_file(cs_file).lower() != str(rec.get("sha256sums_sha256", "")).lower():
                result["ok"] = False
                result["errors"].append("sha256sums digest disagrees with producer receipt!")
                return result
            if not os.path.isfile(prof_path) or sha256_file(prof_path).lower() != str(rec.get("profiles_sha256", "")).lower():
                result["ok"] = False
                result["errors"].append("profiles.json digest disagrees with producer receipt!")
                return result

        sha_map = parse_sha256sums(cs_file)
        if not sha_map:
            result["ok"] = False
            result["errors"].append("Không tìm thấy hoặc rỗng tệp sha256sums!")
            return result

        if not os.path.isfile(prof_path):
            result["ok"] = False
            result["errors"].append("Không tìm thấy profiles.json")
            return result
        with open(prof_path, "r", encoding="utf-8") as f:
            pdata = json.load(f)
        target_name = str(pdata.get("target") or "")
        profiles = pdata.get("profiles") or {}
        result["total_profiles"] = len(profiles)
        if not profiles:
            result["ok"] = False
            result["errors"].append("profiles.json rỗng (0 thiết bị)")
            return result

        # Gate 1B: .manifest sha256sums & per-profile package audit (never mask missing package via cross-device union)
        manifests = sorted(os.path.join(work, fn) for fn in os.listdir(work) if fn.endswith(".manifest"))
        mf_by_name: dict[str, set[str]] = {}
        mf_pkgs = set()
        for mp in manifests:
            mname = os.path.basename(mp)
            exp_msha = sha_map.get(mname)
            if not exp_msha:
                result["ok"] = False
                result["errors"].append(f"{mname}: manifest thiếu khỏi sha256sums!")
                return result
            if sha256_file(mp).lower() != exp_msha.lower():
                result["ok"] = False
                result["errors"].append(f"{mname}: sha256 manifest không khớp sha256sums!")
                return result
            pkgs_here: set[str] = set()
            with open(mp, "r", encoding="utf-8", errors="replace") as f:
                for ln in f:
                    pkg, _, ver = ln.partition(" - ")
                    pkg = pkg.strip()
                    if pkg:
                        pkgs_here.add(pkg)
                        mf_pkgs.add(pkg)
                        if pkg == "kernel":
                            m = re.match(r"(\d+\.\d+\.\d+)", ver.strip())
                            if m:
                                result["kernel"] = m.group(1)
            mf_by_name[mname] = pkgs_here

        target_slug = target_name.replace("/", "-")
        shared_mf = [mn for mn in mf_by_name if not any(f"-{pid}." in mn or mn.startswith(f"{pid}.") for pid in profiles)]
        per_profile_missing = []
        if not manifests:
            result["ok"] = False
            result["errors"].append("Không tìm thấy tệp .manifest trong release!")
        else:
            for pid in sorted(profiles):
                pm = [mn for mn in mf_by_name if f"-{pid}." in mn or mn.startswith(f"{pid}.")]
                cand_mfs = pm if pm else ([mn for mn in shared_mf if target_slug in mn] or shared_mf)
                if not cand_mfs:
                    per_profile_missing.append(f"{pid} (no manifest)")
                elif not any("luci-app-doanduy-modem" in mf_by_name[mn] for mn in cand_mfs):
                    per_profile_missing.append(f"{pid} ({', '.join(cand_mfs)})")
            for mn, pset in sorted(mf_by_name.items()):
                if "luci-app-doanduy-modem" not in pset:
                    per_profile_missing.append(f"{mn} (manifest missing pkg)")

        result["has_modem_app"] = bool(manifests) and not per_profile_missing
        result["passwall"] = ("luci-app-passwall" in mf_pkgs) or ("luci-app-passwall2" in mf_pkgs)
        for k in ("kmod-qca-nss-drv", "kmod-qca-nss-ecm", "kmod-qcom-ppe", "kmod-mediatek_hnat", "kmod-mt_wifi", "kmod-warp", "bridger"):
            if k in mf_pkgs:
                result["offload"].append(k)
        for wk in ("kmod-usb-net-qmi-wwan", "kmod-usb-net-cdc-mbim", "kmod-mtk-t7xx", "kmod-mhi-net", "atinout"):
            if wk in mf_pkgs:
                result["wwan_kmods"].append(wk)
        if manifests and per_profile_missing:
            result["ok"] = False
            result["errors"].append(f"Thiếu gói luci-app-doanduy-modem trong manifest của: {', '.join(per_profile_missing[:6])}")

        # Gate 2..4: Verify EVERY profile's primary image (or first profile only in --smoke-only mode)
        profile_items = sorted(profiles.items())
        if smoke_only:
            profile_items = profile_items[:1]

        all_sha_ok = True
        all_flash_ok = True
        all_sqsh_ok = True
        all_kern_ok = True
        qemu_done = False

        for pid, pinfo in profile_items:
            primary_im = _pick_primary_image(pid, pinfo, target_name, asset_map)
            if not primary_im:
                result["missing_profiles"].append(pid)
                result["ok"] = False
                result["errors"].append(f"{pid}: thiếu ảnh primary trong release assets")
                continue

            sample_name = primary_im["name"]
            if not result["rom_sample"]:
                result["rom_sample"] = sample_name

            pwork = tempfile.mkdtemp(prefix=f"prof_{re.sub(r'[^A-Za-z0-9_.-]', '_', pid)}_", dir=work)
            try:
                if local_dir:
                    rom_path = os.path.join(local_dir, sample_name)
                else:
                    dl_rom = run_cmd(
                        ["gh", "release", "download", tag, "--repo", repo, "-p", sample_name, "-D", pwork],
                        timeout=180,
                        retries=3,
                    )
                    rom_path = os.path.join(pwork, sample_name)
                    if dl_rom.returncode != 0 or not os.path.isfile(rom_path):
                        result["ok"] = False
                        all_sha_ok = False
                        result["errors"].append(f"{pid}: tải {sample_name} thất bại")
                        continue

                exp_size = primary_im.get("size")
                if exp_size is not None and os.path.getsize(rom_path) != int(exp_size):
                    result["ok"] = False
                    all_sha_ok = False
                    result["errors"].append(f"{pid}: sai kích thước {sample_name}")
                    continue

                actual_sha = sha256_file(rom_path).lower()
                exp_sha_sum = (sha_map.get(sample_name) or "").lower()
                exp_sha_prof = str(primary_im.get("sha256") or "").lower()
                if not exp_sha_sum or actual_sha != exp_sha_sum or (exp_sha_prof and actual_sha != exp_sha_prof):
                    result["ok"] = False
                    all_sha_ok = False
                    result["errors"].append(f"{pid}: lệch SHA-256 trên {sample_name}!")
                    continue

                sqsh_path = os.path.join(pwork, "rootfs.sqsh")
                kernel_raw_path = os.path.join(pwork, "kernel.bin")
                p_flash_ok = False
                p_kern_ok = False
                p_fmt = ""

                if sample_name.endswith(".img.gz"):
                    disk_img = os.path.join(pwork, "disk.img")
                    stream_decompress_img_gz(rom_path, disk_img)
                    dk_ok, ds_ok = extract_disk_partitions(disk_img, pwork, kernel_raw_path, sqsh_path)
                    if os.path.exists(disk_img):
                        os.remove(disk_img)
                    if dk_ok and ds_ok:
                        p_fmt = "GPT/MBR Disk Image (.img.gz)"
                        p_flash_ok = True
                        p_kern_ok = True
                    else:
                        result["errors"].append(f"{pid}: disk image GPT/MBR thiếu kernel ({dk_ok}) hoặc rootfs SquashFS ({ds_ok})")
                else:
                    with open(rom_path, "rb") as rf:
                        magic4 = rf.read(4)
                    if magic4 == b"\xd0\x0d\xfe\xed":
                        di = run_cmd(["dumpimage", "-l", rom_path], timeout=30)
                        if di.returncode == 0 and "Kernel Image" in di.stdout and "Flat Device Tree" in di.stdout:
                            p_fmt = "FIT (.itb/.bin U-Boot + Sysupgrade)"
                            p_flash_ok = True
                            p_kern_ok = extract_and_validate_fit_kernel(rom_path, di.stdout, pwork, kernel_raw_path)
                            extract_fit_squashfs(rom_path, sqsh_path)
                        else:
                            result["errors"].append(f"{pid}: FIT header lỗi (dumpimage -l)")
                    elif magic4 == b"UBI#":
                        uk_ok, us_ok = extract_ubi_volumes(rom_path, kernel_raw_path, sqsh_path)
                        if uk_ok and us_ok and validate_kernel_file(kernel_raw_path, pwork):
                            p_fmt = "UBI Image (CRC-verified EC/VID)"
                            p_flash_ok = True
                            p_kern_ok = True
                        else:
                            result["errors"].append(f"{pid}: UBI volume reconstruction/kernel validation failed (k={uk_ok}, r={us_ok})")
                    elif tarfile.is_tarfile(rom_path):
                        with tarfile.open(rom_path, "r:*") as tf:
                            names = tf.getnames()
                            has_ctrl = any(n.endswith("/CONTROL") for n in names)
                            root_members = [m for m in tf.getmembers() if m.isfile() and os.path.basename(m.name) == "root" and m.size > 1024 * 1024]
                            kern_members = [m for m in tf.getmembers() if m.isfile() and os.path.basename(m.name) == "kernel" and m.size > 512 * 1024]
                            if has_ctrl and root_members and kern_members:
                                p_fmt = "Sysupgrade TAR (CONTROL + kernel + root)"
                                p_flash_ok = True
                                with tf.extractfile(root_members[0]) as src, open(sqsh_path, "wb") as dst:
                                    shutil.copyfileobj(src, dst)
                                with tf.extractfile(kern_members[0]) as src, open(kernel_raw_path, "wb") as dst:
                                    shutil.copyfileobj(src, dst)
                                p_kern_ok = validate_kernel_file(kernel_raw_path, pwork)
                            else:
                                result["errors"].append(f"{pid}: sysupgrade-tar thiếu CONTROL/kernel/root")
                    elif magic4 == b"\x27\x05\x19\x56":
                        if extract_legacy_uimage_squashfs(rom_path, sqsh_path):
                            p_fmt = "Legacy uImage + SquashFS"
                            p_flash_ok = True
                            p_kern_ok = True
                        else:
                            result["errors"].append(f"{pid}: legacy uImage CRC hoặc ranh giới SquashFS lỗi")
                    else:
                        result["errors"].append(f"{pid}: không nhận diện được định dạng ROM (magic={magic4.hex()})")

                if not result["flash_format"] and p_fmt:
                    result["flash_format"] = p_fmt
                if not p_flash_ok:
                    all_flash_ok = False
                    result["ok"] = False
                if not p_kern_ok:
                    all_kern_ok = False
                    result["ok"] = False

                # Gate 3: Strict SquashFS superblock + required files check
                p_sq_ok = False
                if os.path.isfile(sqsh_path):
                    with open(sqsh_path, "rb") as sf:
                        sq_magic = sf.read(4)
                    sq_info = run_cmd(["unsquashfs", "-s", sqsh_path], timeout=30)
                    ls_res = run_cmd(["unsquashfs", "-ls", sqsh_path], timeout=30)
                    if sq_magic == b"hsqs" and sq_info.returncode == 0 and ls_res.returncode == 0:
                        sq_entries = {
                            (ln.strip()[len("squashfs-root/"):] if ln.strip().startswith("squashfs-root/") else ln.strip())
                            for ln in ls_res.stdout.splitlines()
                            if ln.strip()
                        }
                        req_files = [
                            "bin/busybox",
                            "lib/netifd/proto/duydoan5g.sh",
                            "usr/bin/duydoan5g_dialer.sh",
                            "usr/bin/read_pcie_sms.lua",
                            "usr/bin/daily_vip_renew.sh",
                            "etc/uci-defaults/99-luci-app-doanduy-modem",
                            "etc/doanduy_ota",
                        ]
                        if pid == "jdcloud_re-cs-02":
                            req_files.extend(["usr/sbin/athena-led", "usr/share/luci/menu.d/luci-app-athena-led.json"])
                        missing_rf = [rf for rf in req_files if rf not in sq_entries]
                        if not missing_rf:
                            p_sq_ok = True
                        else:
                            result["errors"].append(f"{pid}: SquashFS thiếu file cốt lõi: {missing_rf}")

                        # Gate 4A: Run QEMU target busybox + lua syntax audit on first valid profile
                        if p_sq_ok and not qemu_done:
                            sqroot = os.path.join(pwork, "sqroot")
                            run_cmd(
                                [
                                    "unsquashfs", "-f", "-no-xattrs", "-d", sqroot, sqsh_path,
                                    "bin", "sbin", "lib", "usr/bin", "usr/sbin", "usr/lib",
                                    "usr/libexec", "etc/uci-defaults", "etc/init.d",
                                ],
                                timeout=60,
                            )
                            bb_bin = os.path.join(sqroot, "bin/busybox")
                            qemu_prefix = None
                            if os.path.exists(bb_bin):
                                with open(bb_bin, "rb") as bbf:
                                    elf_hdr = bbf.read(20)
                                if len(elf_hdr) >= 20 and elf_hdr[:4] == b"\x7fELF":
                                    e_data = elf_hdr[5]
                                    e_machine = int.from_bytes(elf_hdr[18:20], "little" if e_data == 1 else "big")
                                    if e_machine == 183:
                                        q = shutil.which("qemu-aarch64-static")
                                        qemu_prefix = [q, "-L", sqroot] if q else None
                                    elif e_machine == 40:
                                        q = shutil.which("qemu-arm-static")
                                        qemu_prefix = [q, "-L", sqroot] if q else None
                                    elif e_machine == 8:
                                        q = shutil.which("qemu-mipsel-static" if e_data == 1 else "qemu-mips-static")
                                        qemu_prefix = [q, "-L", sqroot] if q else None
                                    elif e_machine == 62:
                                        q = shutil.which("qemu-x86_64-static")
                                        if q:
                                            qemu_prefix = [q, "-L", sqroot]
                                        elif os.uname().machine in ("x86_64", "amd64"):
                                            ld_musl = os.path.join(sqroot, "lib/ld-musl-x86_64.so.1")
                                            if os.path.exists(ld_musl):
                                                qemu_prefix = [ld_musl, "--library-path", f"{sqroot}/lib:{sqroot}/usr/lib"]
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
                                            result["errors"].append(f"{pid}: lỗi cú pháp sh trong {os.path.basename(sc)}: {chk.stderr.strip()}")
                                lua_bin = os.path.join(sqroot, "usr/bin/lua")
                                sms_lua = os.path.join(sqroot, "usr/bin/read_pcie_sms.lua")
                                if os.path.exists(lua_bin) and os.path.isfile(sms_lua):
                                    lchk = run_cmd([*qemu_prefix, lua_bin, "-e", f"assert(loadfile({sms_lua!r}))"], timeout=20)
                                    if lchk.returncode != 0:
                                        qemu_ok = False
                                        result["errors"].append(f"{pid}: lỗi Lua trên read_pcie_sms.lua: {lchk.stderr.strip()}")
                                result["qemu_aarch64_ok"] = qemu_ok
                                qemu_done = True
                                if not qemu_ok:
                                    result["ok"] = False
                            else:
                                result["ok"] = False
                                result["errors"].append(f"{pid}: thiếu QEMU user-mode emulator phù hợp kiến trúc!")
                    else:
                        result["errors"].append(f"{pid}: SquashFS hỏng (unsquashfs -s/-ls lỗi)")
                else:
                    result["errors"].append(f"{pid}: không trích xuất được SquashFS hợp lệ")

                if not p_sq_ok:
                    all_sqsh_ok = False
                    result["ok"] = False
                if p_flash_ok and p_kern_ok and p_sq_ok:
                    result["verified_profiles"] += 1
            finally:
                shutil.rmtree(pwork, ignore_errors=True)

        result["sha256_ok"] = all_sha_ok and result["verified_profiles"] > 0
        result["flash_ok"] = all_flash_ok and result["verified_profiles"] > 0
        result["squashfs_ok"] = all_sqsh_ok and result["verified_profiles"] > 0
        result["kernel_image_ok"] = all_kern_ok and result["verified_profiles"] > 0
        if not smoke_only and result["verified_profiles"] != result["total_profiles"]:
            result["ok"] = False
        result["full_verified"] = (not smoke_only) and result["ok"]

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
    ap.add_argument("--repo", default="Doanduy09/Duydoan-IPQ-MDT")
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
    ap.add_argument("--smoke-only", action="store_true")
    ap.add_argument("--receipt-file", default="")
    ap.add_argument("--local-dir", default="")
    args = ap.parse_args()

    os.makedirs(os.path.dirname(LOCK_PATH), exist_ok=True)
    os.makedirs(REPORT_DIR, exist_ok=True)

    with open(LOCK_PATH, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        passed_jobs = [j.strip() for j in args.passed_jobs.split("||") if j.strip()]
        if args.local_dir:
            tags = [args.tag[0] if args.tag else os.path.basename(os.path.abspath(args.local_dir))]
        else:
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
        results = [
            verify_single_release(
                args.repo, t, smoke_only=args.smoke_only, receipt_path=args.receipt_file, local_dir=args.local_dir
            )
            for t in tags
        ]

        stamp = args.run_id or datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out_prefix = "smoke_lab_" if args.smoke_only else "lab_"
        out_json = os.path.join(REPORT_DIR, f"{out_prefix}{stamp}.json")
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump({"repo": args.repo, "run_id": args.run_id, "mode": "smoke" if args.smoke_only else "full", "results": results}, f, ensure_ascii=False, indent=2)

        tg_block = format_telegram_section(results)
        print(tg_block)

        if args.send_telegram:
            tok = os.environ.get("TG_BOT_TOKEN", "").strip()
            cid = os.environ.get("TG_CHAT_ID", "").strip()
            if tok and cid:
                header = (
                    "🧪 <b>PHÒNG LAB MÁY ẢO DEBIAN (SMOKE ONLY — NOT FULL VERIFICATION)</b>\n━━━━━━━━━━━━━━━━━━━"
                    if args.smoke_only
                    else "🧪 <b>PHÒNG LAB MÁY ẢO DEBIAN — KIỂM ĐỊNH TOÀN BỘ ROM</b>\n━━━━━━━━━━━━━━━━━━━"
                )
                msg = f"{header}{tg_block}"
                if len(msg) > 3900:
                    safe_lines = []
                    total_len = 0
                    suffix = "\n<i>…(rút gọn do giới hạn 4096 ký tự Telegram)</i>"
                    limit = 3900 - len(suffix)
                    for ln in msg.splitlines():
                        add = len(ln) + (1 if safe_lines else 0)
                        if total_len + add > limit:
                            break
                        safe_lines.append(ln)
                        total_len += add
                    msg = "\n".join(safe_lines) + suffix
                tg_res = run_cmd(
                    [
                        "curl", "-4", "-sS", "--fail-with-body", "--retry", "2", "-m", "15",
                        "-X", "POST", f"https://api.telegram.org/bot{tok}/sendMessage",
                        "--data-urlencode", f"chat_id={cid}",
                        "--data-urlencode", "parse_mode=HTML",
                        "--data-urlencode", "disable_web_page_preview=true",
                        "--data-urlencode", f"text={msg}",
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
