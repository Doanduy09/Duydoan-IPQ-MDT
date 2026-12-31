#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# [VERIFIED-GOLDEN: ci-3tier-toolchain-ccache-dl-helper-v2 | 2026-12-20 | DO NOT MODIFY UNLESS TARGETED]
"""
3-Tier OpenWrt/ImmortalWrt CI Cache Manager for Doanduy09/Duydoan-IPQ-MDT:
  Tier 1 (0 GB Actions Cache quota): Base staging_dir/{host,toolchain-*} packed as
         content-addressed .tar.zst on internal prerelease tag `toolchain-cache`,
         validated via live cmake + cross-gcc compile smoke test before activation.
  Tier 2 (~3.5-4.5 GB / 10 GB quota): Pure .ccache keyed strictly on compiler/ABI
         inputs (never invalidated by feeds.lock or board .config edits) with
         CCACHE_COMPILERCHECK=content.
  Tier 3 (~0.5 GB / 10 GB quota): Shared small-tarball (<25 MiB) dl/ cache protecting
         against midnight upstream git/mirror flakiness without bloating cache quota.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

TOOLCHAIN_RELEASE_TAG = "toolchain-cache"
TOOLCHAIN_ASSET_RE = re.compile(r"^toolchain-([a-z0-9_.-]+)-([0-9a-f]{20})\.tar\.zst$")

# Exact (git HEAD:tools, git HEAD:toolchain) provenance map for the 6 precompiled v1 archives built on 2026-12-20.
# Ensures 0-minute zero-rebuild migration today while guaranteeing automatic invalidation if tools/ or toolchain/ ever changes.
VERIFIED_V1_LEGACY_TOOLCHAINS: dict[str, tuple[str, str]] = {
    "toolchain-mediatek-filogic-0c5b01b2a67a77118ccc.tar.zst": (
        "7f1429dd1f6d3283b615a4f2869037dcf8ab0035",
        "d7f9307fd62286b45f9ad1d6da85c4790b5b9c4c",
    ),
    "toolchain-qualcommax-ipq60xx-1c0fe367332d06af40fc.tar.zst": (
        "7f1429dd1f6d3283b615a4f2869037dcf8ab0035",
        "ef4104412deb3b794aad392b3484fc252d772f9b",
    ),
    "toolchain-qualcommax-ipq807x-7577090e85f3fb025842.tar.zst": (
        "7f1429dd1f6d3283b615a4f2869037dcf8ab0035",
        "ef4104412deb3b794aad392b3484fc252d772f9b",
    ),
    "toolchain-qualcommbe-ipq53xx-a7e43d053d986b285f6c.tar.zst": (
        "98d26d790b8173dd07f33d5d1cd51dd393f11ead",
        "6b100c638f760693805f81ff72638db6c80ab8f8",
    ),
    "toolchain-qualcommbe-ipq95xx-bcf5951758296f35781c.tar.zst": (
        "98d26d790b8173dd07f33d5d1cd51dd393f11ead",
        "6b100c638f760693805f81ff72638db6c80ab8f8",
    ),
    "toolchain-rockchip-armv8-a37ce7f79c80d8bc6ca7.tar.zst": (
        "af9c4396f92d2e40288e0491989021688feba184",
        "75057d828da0be2c8e05dc1908bdc484a9f54bfb",
    ),
}
DL_EXCLUDE_PREFIXES = (
    "linux-",
    "gcc-",
    "llvm-",
    "clang-",
    "rust-",
    "rustc-",
    "cargo-",
    "go1.",
    "golang-",
    "linux-firmware-",
    "node-v",
    "cmake-",
)

CCACHE_ACTIVE_PREFIXES = (
    "ccache-v2-master-mediatek-filogic-",
    "ccache-v2-master-mediatek-mt7622-",
    "ccache-v2-master-qualcommax-ipq50xx-",
    "ccache-v2-master-ramips-mt7621-",
    "ccache-v2-master-ipq40xx-generic-",
    "ccache-v2-master-x86-64-",
    "ccache-v2-master-airoha-en7523-",
    "ccache-v2-master-passwall-mediatek-filogic-",
    "ccache-v2-master-passwall-mediatek-mt7622-",
    "ccache-v2-master-passwall-qualcommax-ipq50xx-",
    "ccache-v2-master-passwall-ramips-mt7621-",
    "ccache-v2-master-passwall-ipq40xx-generic-",
    "ccache-v2-master-passwall-x86-64-",
    "ccache-v2-filogic-wed-25.12-mediatek-filogic-mt7981-",
    "ccache-v2-filogic-wed-25.12-mediatek-filogic-mt7986-",
    "ccache-v2-filogic-wed-25.12-mediatek-filogic-mt7987-",
    "ccache-v2-qualcomm-nss-25.12-qualcomm-ipq50xx-",
    "ccache-v2-qualcomm-nss-25.12-qualcomm-ipq60xx-",
    "ccache-v2-qualcomm-nss-25.12-qualcomm-ipq807x-",
    "ccache-v2-qualcommbe-wifi7-qualcommbe-ipq95xx-",
    "ccache-v2-qualcommbe-wifi7-qualcommbe-ipq53xx-",
    "ccache-v2-rockchip-rockchip-armv8-",
    "ccache-v2-zte-zwrt-zte-zx279133-",
    "ccache-v2-zte-zwrt-zte-zx279132-",
    "dl-v2-shared-",
)

# Map each legacy monolithic wrt* prefix to the unified ccache-v2-* prefix that supersedes it.
LEGACY_TO_V2_MAP = {
    "wrt-master-mediatek-filogic-": ("ccache-v2-master-mediatek-filogic-",),
    "wrt-master-mediatek-mt7622-": ("ccache-v2-master-mediatek-mt7622-",),
    "wrt-master-qualcommax-ipq50xx-": ("ccache-v2-master-qualcommax-ipq50xx-",),
    "wrt-master-ramips-mt7621-": ("ccache-v2-master-ramips-mt7621-",),
    "wrt-master-ipq40xx-generic-": ("ccache-v2-master-ipq40xx-generic-",),
    "wrt-master-x86-64-": ("ccache-v2-master-x86-64-",),
    "wrt-master-passwall-mediatek-filogic-": ("ccache-v2-master-passwall-mediatek-filogic-",),
    "wrt-master-passwall-mediatek-mt7622-": ("ccache-v2-master-passwall-mediatek-mt7622-",),
    "wrt-master-passwall-qualcommax-ipq50xx-": ("ccache-v2-master-passwall-qualcommax-ipq50xx-",),
    "wrt-master-passwall-ramips-mt7621-": ("ccache-v2-master-passwall-ramips-mt7621-",),
    "wrt-master-passwall-ipq40xx-generic-": ("ccache-v2-master-passwall-ipq40xx-generic-",),
    "wrt-master-passwall-x86-64-": ("ccache-v2-master-passwall-x86-64-",),
    "wrt612-filogic-wed-25.12-mediatek-filogic-mt7981-": ("ccache-v2-filogic-wed-25.12-mediatek-filogic-mt7981-",),
    "wrt612-filogic-wed-25.12-mediatek-filogic-mt7986-": ("ccache-v2-filogic-wed-25.12-mediatek-filogic-mt7986-",),
    "wrt612-filogic-wed-25.12-mediatek-filogic-mt7987-": ("ccache-v2-filogic-wed-25.12-mediatek-filogic-mt7987-",),
    "wrt612-qualcomm-nss-25.12-qualcomm-ipq60xx-": ("ccache-v2-qualcomm-nss-25.12-qualcomm-ipq60xx-",),
    "wrt612-qualcomm-nss-25.12-qualcomm-ipq807x-": ("ccache-v2-qualcomm-nss-25.12-qualcomm-ipq807x-",),
    "wrt618-qualcommbe-wifi7-qualcommbe-ipq95xx-": ("ccache-v2-qualcommbe-wifi7-qualcommbe-ipq95xx-",),
    "wrt618-qualcommbe-wifi7-qualcommbe-ipq53xx-": ("ccache-v2-qualcommbe-wifi7-qualcommbe-ipq53xx-",),
    "wrt-rockchip-rockchip-armv8-": ("ccache-v2-rockchip-rockchip-armv8-",),
}


def run_out(cmd: list[str], cwd: str | None = None, env: dict | None = None, timeout: int = 120) -> str:
    return subprocess.check_output(cmd, cwd=cwd, env=env, text=True, timeout=timeout).strip()


def write_gh_output(pairs: dict[str, str]) -> None:
    out_p = os.environ.get("GITHUB_OUTPUT", "")
    if out_p:
        with open(out_p, "a", encoding="utf-8", newline="\n") as f:
            for k, v in pairs.items():
                f.write(f"{k}={v}\n")


def write_gh_summary(line: str) -> None:
    sum_p = os.environ.get("GITHUB_STEP_SUMMARY", "")
    if sum_p:
        with open(sum_p, "a", encoding="utf-8", newline="\n") as f:
            f.write(line.rstrip("\n") + "\n")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def gh_delete_safe(endpoint: str, env: dict | None = None, timeout: int = 45) -> bool:
    try:
        res = subprocess.run(
            ["gh", "api", "-X", "DELETE", endpoint],
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return res.returncode == 0
    except subprocess.TimeoutExpired:
        return False


def list_release_assets(repo: str, release_id: int, env: dict | None = None) -> list[dict]:
    return [
        a
        for a in gh_paginated(repo, f"repos/{repo}/releases/{release_id}/assets?per_page=100", None, env=env)
        if isinstance(a, dict)
    ]


def gh_paginated(repo: str, endpoint: str, key: str | None, env: dict | None = None) -> list:
    try:
        res = subprocess.run(
            ["gh", "api", "--paginate", endpoint],
            capture_output=True,
            text=True,
            env=env,
            timeout=90,
        )
    except subprocess.TimeoutExpired:
        return []
    if res.returncode != 0 or not res.stdout.strip():
        return []
    dec, idx, s, items = json.JSONDecoder(), 0, res.stdout.strip(), []
    while idx < len(s):
        while idx < len(s) and s[idx].isspace():
            idx += 1
        if idx >= len(s):
            break
        obj, idx = dec.raw_decode(s, idx)
        if isinstance(obj, list):
            items.extend(obj)
        elif isinstance(obj, dict) and key:
            items.extend(obj.get(key, []))
    return items


def cmd_compute_keys(args: argparse.Namespace) -> int:
    tree_inputs = run_out(
        ["git", "ls-tree", "HEAD", "--", "Makefile", "rules.mk", "tools", "toolchain", "include"]
    )
    host_gcc = run_out(["gcc", "-dumpfullversion"])
    abi_digest = hashlib.sha256(
        f"v2\n{platform.machine()}\n{host_gcc}\n{tree_inputs}".encode("utf-8")
    ).hexdigest()[:12]

    branch = args.branch.strip()
    mid = args.matrix_id.strip()
    pw_bool = str(args.passwall).strip().lower() in ("true", "1", "yes")
    run_id = os.environ.get("GITHUB_RUN_ID", "local")
    run_att = os.environ.get("GITHUB_RUN_ATTEMPT", "1")

    fam_prefix = f"ccache-v2-{branch}-{mid}-"
    abi_prefix = f"{fam_prefix}{abi_digest}-"
    legacy_pw1_prefix = f"{fam_prefix}pw1-{abi_digest}-"
    legacy_pw0_prefix = f"{fam_prefix}pw0-{abi_digest}-"
    if branch in ("master", "master-passwall"):
        sib_branch = "master" if branch == "master-passwall" else "master-passwall"
        sibling_prefix = f"ccache-v2-{sib_branch}-{mid}-{abi_digest}-"
    else:
        sibling_prefix = legacy_pw1_prefix if pw_bool else legacy_pw0_prefix

    ccache_key = f"{abi_prefix}r{run_id}-a{run_att}"
    dl_prefix = "dl-v2-shared-"
    dl_branch_prefix = f"{dl_prefix}{branch}-"
    dl_key = f"{dl_branch_prefix}{mid}-r{run_id}-a{run_att}"

    out = {
        "ccache_key": ccache_key,
        "ccache_abi_prefix": abi_prefix,
        "ccache_family_prefix": fam_prefix,
        "ccache_sibling_prefix": sibling_prefix,
        "ccache_legacy_pw1_prefix": legacy_pw1_prefix,
        "ccache_legacy_pw0_prefix": legacy_pw0_prefix,
        "dl_key": dl_key,
        "dl_branch_prefix": dl_branch_prefix,
        "dl_prefix": dl_prefix,
    }
    write_gh_output(out)
    print(f">> [CACHE KEYS] ccache_key={ccache_key} (pw1_fb={legacy_pw1_prefix}) | dl_key={dl_key}", flush=True)
    return 0


def _parse_os_release_id() -> str:
    if not os.path.isfile("/etc/os-release"):
        return platform.system().lower()
    kv: dict[str, str] = {}
    for ln in Path("/etc/os-release").read_text(encoding="utf-8", errors="replace").splitlines():
        k, sep, v = ln.partition("=")
        if sep:
            kv[k.strip()] = v.strip().strip('"').strip("'")
    os_id = kv.get("ID", "linux").lower()
    os_ver = kv.get("VERSION_ID", "").lower()
    return f"{os_id}-{os_ver}".strip("-")


def query_openwrt_toolchain_spec() -> dict[str, str]:
    clean_env = {k: v for k, v in os.environ.items() if k != "GH_TOKEN"}
    vals = subprocess.check_output(
        [
            "make",
            "--no-print-directory",
            "-s",
            "DOANDUY_TOOLS_STAMP=$(tools/stamp-compile)",
            "DOANDUY_TC_STAMP=$(toolchain/stamp-compile)",
            "val.BOARD",
            "val.SUBTARGET",
            "val.TOOLCHAIN_DIR_NAME",
            "val.TARGET_CROSS",
            "val.TARGET_CFLAGS",
            "val.DOANDUY_TOOLS_STAMP",
            "val.DOANDUY_TC_STAMP",
        ],
        env=clean_env,
        text=True,
        timeout=180,
    ).splitlines()
    if len(vals) != 7:
        raise RuntimeError(f"Unexpected make val.* output ({len(vals)} lines): {vals!r}")
    board, subtarget, tc_dir, cross, target_cflags, tools_stamp, tc_stamp = [v.strip() for v in vals]

    config_txt = Path(".config").read_text(encoding="utf-8", errors="replace")
    series = re.findall(r"^CONFIG_LINUX_(\d+_\d+)=y$", config_txt, re.M)
    linux_series = series[0].replace("_", ".") if len(series) == 1 else "unknown"

    # Hash strictly base toolchain/host-tool inputs (never scripts/ or target/linux/<board>/ router profiles/patches)
    paths = [
        "Makefile",
        "rules.mk",
        "config",
        "include/",
        "tools",
        "toolchain",
    ]
    existing_paths = [p for p in paths if os.path.exists(p.rstrip("/"))]
    trees = run_out(["git", "ls-tree", "HEAD", "--", *existing_paths]).splitlines()
    if linux_series != "unknown":
        suffix = "-" + linux_series
        trees = [t for t in trees if not re.search(r"-\d+\.\d+$", t) or t.endswith(suffix)]

    grep_targets = [p for p in ("rules.mk", "tools", "toolchain") if os.path.exists(p)]
    sym_out = run_out(["git", "grep", "-hoE", "CONFIG_[a-zA-Z0-9_-]+", "HEAD", "--", *grep_targets])
    symbols = set(sym_out.splitlines())
    options = sorted(
        ln
        for ln in config_txt.splitlines()
        if (
            ln.partition("=")[0] in symbols
            or ln.startswith(("CONFIG_LINUX_", "CONFIG_BPF_", "CONFIG_USE_LLVM_", "CONFIG_USE_RUST_"))
        )
    )

    staging_real = os.path.realpath("staging_dir")
    host_fp = [
        "v2",
        os.getcwd(),
        staging_real,
        platform.machine(),
        _parse_os_release_id(),
        run_out(["gcc", "-dumpfullversion"]),
        run_out(["getconf", "GNU_LIBC_VERSION"]),
    ]
    tools_stamp_name = os.path.basename(tools_stamp)
    tc_stamp_name = os.path.basename(tc_stamp)
    tc_slug = re.sub(r"[^a-z0-9_.-]+", "-", tc_dir.lower()).strip("-")
    k_slug = f"k{linux_series}" if linux_series != "unknown" else "kany"
    tools_tree_sha = run_out(["git", "rev-parse", "HEAD:tools"]) if os.path.exists("tools") else ""
    tc_tree_sha = run_out(["git", "rev-parse", "HEAD:toolchain"]) if os.path.exists("toolchain") else ""
    core_payload = [host_fp, trees, linux_series, tc_dir, cross, target_cflags]
    core10 = hashlib.sha256(json.dumps(core_payload, sort_keys=True).encode("utf-8")).hexdigest()[:10]
    full_payload = [core_payload, tools_stamp_name, tc_stamp_name, options]
    full10 = hashlib.sha256(json.dumps(full_payload, sort_keys=True).encode("utf-8")).hexdigest()[:10]
    digest = f"{core10}{full10}"
    asset_name = f"toolchain-{k_slug}-{tc_slug}-{digest}.tar.zst"
    return {
        "board": board,
        "subtarget": subtarget,
        "target": f"{board}_{subtarget}",
        "linux_series": linux_series,
        "tc_slug": tc_slug,
        "core10": core10,
        "tools_tree_sha": tools_tree_sha,
        "tc_tree_sha": tc_tree_sha,
        "toolchain_dir": tc_dir,
        "cross": cross,
        "tools_stamp": tools_stamp,
        "tools_stamp_name": tools_stamp_name,
        "toolchain_stamp": tc_stamp,
        "toolchain_stamp_name": tc_stamp_name,
        "staging_real": staging_real,
        "asset_name": asset_name,
        "digest": digest,
    }


def _try_synthesize_superset_tools_stamp(stamp_dir: Path, wanted_name: str) -> bool:
    """Synthesize `.tools_compile_<bits>` only when an extracted archive holds a strict superset of enabled host tools."""
    m_want = re.fullmatch(r"\.tools_compile_([yn]+)(.*)", wanted_name)
    if not m_want or not stamp_dir.is_dir():
        return False
    want_bits, want_suffix = m_want.group(1), m_want.group(2)
    if not any(stamp_dir.glob(".*_installed")):
        return False
    for cand in stamp_dir.glob(".tools_compile_*"):
        m_cand = re.fullmatch(r"\.tools_compile_([yn]+)(.*)", cand.name)
        if not m_cand:
            continue
        cand_bits, cand_suffix = m_cand.group(1), m_cand.group(2)
        if len(cand_bits) == len(want_bits) and cand_suffix == want_suffix:
            if all(cb == "y" for cb, wb in zip(cand_bits, want_bits) if wb == "y"):
                (stamp_dir / wanted_name).write_text("", encoding="utf-8")
                return True
    return False


def verify_extracted_toolchain(tmp_dir: Path, spec: dict[str, str]) -> None:
    host_dir = tmp_dir / "host"
    tc_dir = tmp_dir / spec["toolchain_dir"]
    tools_stamp_p = host_dir / "stamp" / spec["tools_stamp_name"]
    tc_stamp_p = tc_dir / "stamp" / spec["toolchain_stamp_name"]
    gcc_final_p = tc_dir / "stamp" / ".gcc_final_installed"
    flock_p = host_dir / "bin" / "flock"
    cross_gcc = tc_dir / "bin" / (spec["cross"] + "gcc")

    if not tools_stamp_p.is_file():
        _try_synthesize_superset_tools_stamp(host_dir / "stamp", spec["tools_stamp_name"])

    for req in (tools_stamp_p, tc_stamp_p, gcc_final_p, flock_p, cross_gcc):
        if not req.is_file():
            raise RuntimeError(f"Toolchain archive missing required file: {req}")

    want_series = spec.get("linux_series", "unknown")
    if want_series and want_series != "unknown":
        ver_h = next(
            (p for p in (tc_dir / "include" / "linux" / "version.h", tc_dir / "usr" / "include" / "linux" / "version.h") if p.is_file()),
            None,
        )
        if ver_h is None:
            raise RuntimeError(f"Toolchain archive missing linux/version.h under {tc_dir}")
        m_ver = re.search(r"#define\s+LINUX_VERSION_CODE\s+(\d+)", ver_h.read_text(encoding="utf-8", errors="replace"))
        if not m_ver:
            raise RuntimeError(f"Could not parse LINUX_VERSION_CODE in {ver_h}")
        vcode = int(m_ver.group(1))
        got_series = f"{vcode >> 16}.{(vcode >> 8) & 0xff}"
        if got_series != want_series:
            raise RuntimeError(f"Toolchain kernel headers {got_series} mismatch expected {want_series}")

    cmake_p = host_dir / "bin" / "cmake"
    if cmake_p.is_file():
        subprocess.run([str(cmake_p), "--version"], check=True, stdout=subprocess.DEVNULL, timeout=15)

    test_bin = tmp_dir / "smoke_test_bin"
    smoke_c = b'#include <stdio.h>\nint main(void) { return puts("ok") < 0; }\n'
    tc_env = {k: v for k, v in os.environ.items() if k != "GH_TOKEN"}
    tc_env["STAGING_DIR"] = str(tc_dir.resolve())
    subprocess.run(
        [str(cross_gcc), "-x", "c", "-", "-o", str(test_bin)],
        input=smoke_c,
        check=True,
        env=tc_env,
        timeout=30,
    )
    if not test_bin.is_file() or test_bin.stat().st_size <= 0:
        raise RuntimeError("Cross-compiler smoke test produced empty binary")
    test_bin.unlink(missing_ok=True)


def _select_toolchain_candidates(rel_assets: list[dict], spec: dict[str, str]) -> list[dict]:
    uploaded = [a for a in rel_assets if a.get("state") == "uploaded" and a.get("name")]
    exact_name = spec["asset_name"]
    exact = [a for a in uploaded if a["name"] == exact_name]

    k_slug = f"k{spec['linux_series']}" if spec.get("linux_series", "unknown") != "unknown" else "kany"
    # Only reuse v2 superset-tools archives sharing the exact 10-hex core_payload hash (identical Makefile/include/tools/toolchain Git trees)
    core10 = spec.get("core10", "")
    core_v2_prefix = f"toolchain-{k_slug}-{spec['tc_slug']}-{core10}" if core10 else ""
    legacy_exact_prefix = f"toolchain-{spec['board']}-{spec['subtarget']}-"
    legacy_board_prefix = f"toolchain-{spec['board']}-"
    cur_trees = (spec.get("tools_tree_sha", ""), spec.get("tc_tree_sha", ""))

    def _sort_newest(items: list[dict]) -> list[dict]:
        return sorted(items, key=lambda x: str(x.get("updated_at") or x.get("created_at") or ""), reverse=True)

    fallbacks: list[dict] = []
    seen_ids: set[int] = {int(a["id"]) for a in exact if a.get("id")}
    if core_v2_prefix:
        for cand in _sort_newest([a for a in uploaded if str(a["name"]).startswith(core_v2_prefix)]):
            cid = int(cand.get("id") or 0)
            if cid and cid not in seen_ids:
                seen_ids.add(cid)
                fallbacks.append(cand)
    for pref in (legacy_exact_prefix, legacy_board_prefix):
        for cand in _sort_newest([a for a in uploaded if str(a["name"]).startswith(pref)]):
            cname = str(cand["name"])
            # Legacy v1 archives are eligible ONLY while tools/ & toolchain/ Git tree SHAs match their verified build provenance
            if cname not in VERIFIED_V1_LEGACY_TOOLCHAINS:
                continue
            if cur_trees != ("", "") and VERIFIED_V1_LEGACY_TOOLCHAINS[cname] != cur_trees:
                continue
            cid = int(cand.get("id") or 0)
            if cid and cid not in seen_ids:
                seen_ids.add(cid)
                fallbacks.append(cand)
    return (exact + fallbacks)[:3]


def cmd_restore_toolchain(args: argparse.Namespace) -> int:
    repo = (args.repo or os.environ.get("GITHUB_REPOSITORY") or "").strip()
    spec = query_openwrt_toolchain_spec()
    asset_name = spec["asset_name"]
    staging_real = Path(spec["staging_real"])
    staging_real.mkdir(parents=True, exist_ok=True)

    print(
        f">> [TOOLCHAIN CACHE] Target={spec['target']} Kernel={spec['linux_series']} Toolchain={spec['toolchain_dir']} Asset={asset_name}",
        flush=True,
    )
    hit = False
    msg = f"Toolchain cache miss (`{asset_name}`) — will compile & stage cleanly."
    gh_env = os.environ.copy()

    if repo:
        try:
            rel_res = subprocess.run(
                ["gh", "api", f"repos/{repo}/releases/tags/{TOOLCHAIN_RELEASE_TAG}"],
                capture_output=True,
                text=True,
                env=gh_env,
                timeout=30,
            )
            if rel_res.returncode == 0 and rel_res.stdout.strip():
                rel = json.loads(rel_res.stdout)
                rel_assets = list_release_assets(repo, int(rel["id"]), env=gh_env) if rel.get("id") else (rel.get("assets") or [])
                candidates = _select_toolchain_candidates(rel_assets, spec)
                for match in candidates:
                    cand_name = str(match["name"])
                    is_exact = cand_name == asset_name
                    try:
                        t0 = time.monotonic()
                        Path("tmp").mkdir(parents=True, exist_ok=True)
                        tmp_build = Path("tmp/.build")
                        tmp_build.write_text("1\n", encoding="utf-8")

                        with tempfile.TemporaryDirectory(dir=str(staging_real)) as td:
                            tmp_p = Path(td)
                            arc_p = tmp_p / cand_name
                            asset_url = f"repos/{repo}/releases/assets/{match['id']}"
                            with arc_p.open("wb") as out_f:
                                subprocess.run(
                                    ["gh", "api", "-H", "Accept: application/octet-stream", asset_url],
                                    stdout=out_f,
                                    env=gh_env,
                                    check=True,
                                    timeout=300,
                                )
                            exp_digest = str(match.get("digest") or "")
                            if exp_digest.startswith("sha256:"):
                                got_hex = sha256_file(arc_p)
                                if f"sha256:{got_hex}" != exp_digest.lower():
                                    raise RuntimeError(f"SHA-256 mismatch on {cand_name}: got {got_hex}, expected {exp_digest}")
                            subprocess.run(
                                ["tar", "--zstd", "--no-same-owner", "-xf", str(arc_p), "-C", str(tmp_p), "host", spec["toolchain_dir"]],
                                check=True,
                                timeout=180,
                            )
                            arc_p.unlink(missing_ok=True)
                            verify_extracted_toolchain(tmp_p, spec)

                            # Strict monotonic mtimes: source/.config < tmp/.build < sub-stamps/.prereq-build < aggregate stamps <= wall clock
                            src_mtimes = [
                                Path(p).stat().st_mtime
                                for p in (".config", "Makefile", "rules.mk", "tools/Makefile", "toolchain/Makefile")
                                if Path(p).exists()
                            ]
                            base_mtime = max(src_mtimes) if src_mtimes else 0.0
                            if time.time() < base_mtime + 1.5:
                                time.sleep(max(0.0, (base_mtime + 1.5) - time.time()))
                            now_ts = time.time()
                            build_ts = max(base_mtime + 0.5, now_ts - 1.0)
                            mid_ts = max(build_ts + 0.2, now_ts - 0.3)
                            os.utime(tmp_build, (build_ts, build_ts))
                            prereq_p = tmp_p / "host" / ".prereq-build"
                            prereq_p.touch(exist_ok=True)
                            for sub in ("host/stamp", f"{spec['toolchain_dir']}/stamp"):
                                sp_dir = tmp_p / sub
                                if sp_dir.is_dir():
                                    for root, _, files in os.walk(sp_dir):
                                        for fn in files:
                                            os.utime(os.path.join(root, fn), (mid_ts, mid_ts))
                            for marker in (prereq_p, tmp_p / "host" / ".prepared", tmp_p / spec["toolchain_dir"] / "info.mk"):
                                if marker.exists():
                                    os.utime(marker, (mid_ts, mid_ts))
                            for top_stamp in (
                                tmp_p / "host" / "stamp" / spec["tools_stamp_name"],
                                tmp_p / spec["toolchain_dir"] / "stamp" / spec["toolchain_stamp_name"],
                            ):
                                if top_stamp.exists():
                                    os.utime(top_stamp, (now_ts, now_ts))

                            for dname in ("host", spec["toolchain_dir"]):
                                dst = staging_real / dname
                                if dst.exists():
                                    dst.rename(tmp_p / f"old-{dname}")
                                (tmp_p / dname).rename(dst)

                        elapsed = time.monotonic() - t0
                        hit = True
                        mode_note = "exact" if is_exact else "ABI+KHeaders-verified compatible"
                        msg = (
                            f"Restored {mode_note} precompiled toolchain `{cand_name}` in {elapsed:.1f}s "
                            f"(K{spec['linux_series']} + cmake + `{spec['cross']}gcc` smoke-tested)."
                        )
                        break
                    except Exception as cand_exc:
                        print(f">> [TOOLCHAIN CACHE] Candidate {cand_name} skipped: {cand_exc}", flush=True)
        except Exception as exc:
            print(f"::warning::[TOOLCHAIN CACHE] Restore fallback to source build ({exc})", flush=True)

    print(f">> [TOOLCHAIN CACHE] {msg}", flush=True)
    write_gh_summary(f"- **Toolchain Cache**: {msg}")
    spec_file = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "doanduy_toolchain_spec.json"
    spec["hit"] = hit
    spec_file.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    write_gh_output(
        {
            "toolchain_hit": "true" if hit else "false",
            "toolchain_asset": asset_name,
            "toolchain_dir": spec["toolchain_dir"],
            "toolchain_stamp": spec["toolchain_stamp"],
            "toolchain_spec_file": str(spec_file),
        }
    )
    return 0


def cmd_build_and_stage_toolchain(args: argparse.Namespace) -> int:
    spec_p = Path(args.spec_file or (Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "doanduy_toolchain_spec.json"))
    spec = json.loads(spec_p.read_text(encoding="utf-8"))
    if spec.get("hit"):
        print(">> [TOOLCHAIN STAGE] Already hit precompiled toolchain; skipping stage.", flush=True)
        write_gh_output({"staged": "false"})
        return 0

    tc_stamp = spec["toolchain_stamp"]
    tc_dir = spec["toolchain_dir"]
    staging_real = Path(spec["staging_real"])
    asset_name = spec["asset_name"]
    stage_dir = Path(args.stage_dir)
    stage_dir.mkdir(parents=True, exist_ok=True)

    nproc = os.cpu_count() or 4
    load_cap = nproc + 2
    print(f">> [TOOLCHAIN BUILD] Compiling base host tools & cross-toolchain ({tc_stamp}) with -j{nproc} -l{load_cap}...", flush=True)
    clean_env = {k: v for k, v in os.environ.items() if k != "GH_TOKEN"}
    rc = subprocess.run(["make", f"-j{nproc}", f"-l{load_cap}", tc_stamp], env=clean_env).returncode
    if rc != 0:
        print("::warning::Parallel toolchain compile failed; retrying make -j1 V=s...", flush=True)
        subprocess.run(["make", "-j1", "V=s", tc_stamp], env=clean_env, check=True)

    verify_extracted_toolchain(staging_real, spec)
    out_arc = stage_dir / asset_name
    tmp_arc = stage_dir / f".tmp-{asset_name}"
    tmp_arc.unlink(missing_ok=True)
    subprocess.run(
        ["tar", "-I", "zstd -T0 -3", "-cf", str(tmp_arc), "-C", str(staging_real), "host", tc_dir],
        check=True,
        timeout=600,
    )
    sz = tmp_arc.stat().st_size
    if sz <= 1024 * 1024 or sz >= 2147483648:
        tmp_arc.unlink(missing_ok=True)
        print(f"::warning::Toolchain archive size {sz} out of GitHub 2 GiB release asset bounds; skipping stage.", flush=True)
        write_gh_output({"staged": "false"})
        return 0

    tmp_arc.rename(out_arc)
    digest = sha256_file(out_arc)
    (stage_dir / f"{asset_name}.sha256").write_text(f"{digest}  {asset_name}\n", encoding="utf-8")
    print(f">> [TOOLCHAIN STAGE] Staged {asset_name} ({sz / (1024*1024):.1f} MiB, sha256={digest[:16]}...).", flush=True)
    write_gh_output({"staged": "true", "staged_asset": str(out_arc)})
    return 0


VENDOR_TARBALL_MAX_BYTES = 65 * 1024 * 1024


def iter_eligible_dl_entries(dl_dir: Path, max_file_bytes: int) -> list[tuple[float, int, Path]]:
    if not dl_dir.is_dir():
        return []
    candidates: list[tuple[float, int, Path]] = []
    for entry in dl_dir.iterdir():
        if not entry.is_file() or entry.is_symlink():
            continue
        name = entry.name
        if name.endswith((".tmp", ".dl", ".aria2", ".part", ".lock", ".hash")):
            continue
        if name.startswith(DL_EXCLUDE_PREFIXES):
            continue
        st = entry.stat()
        limit_bytes = max(max_file_bytes, VENDOR_TARBALL_MAX_BYTES) if "-vendor.tar." in name else max_file_bytes
        if st.st_size < 1024 or st.st_size > limit_bytes:
            continue
        candidates.append((st.st_mtime, st.st_size, entry))
    return candidates


def cmd_count_eligible_dl(args: argparse.Namespace) -> int:
    max_file_bytes = int(args.max_file_mb * 1024 * 1024)
    print(len(iter_eligible_dl_entries(Path(args.dl_dir), max_file_bytes)))
    return 0


def cmd_prepare_dl_stage(args: argparse.Namespace) -> int:
    dl_dir = Path(args.dl_dir)
    stage_dir = Path(args.stage_dir)
    max_file_bytes = int(args.max_file_mb * 1024 * 1024)
    max_total_bytes = int(args.max_total_mb * 1024 * 1024)

    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    stage_dir.mkdir(parents=True, exist_ok=True)
    candidates = iter_eligible_dl_entries(dl_dir, max_file_bytes)
    if not candidates:
        return 0

    candidates.sort(key=lambda x: x[0], reverse=True)
    total = 0
    kept = 0
    for _, sz, src in candidates:
        if total + sz > max_total_bytes:
            continue
        dst = stage_dir / src.name
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)
        total += sz
        kept += 1
    print(f">> [DL CACHE STAGE] Staged {kept} small/git source archive(s) ({total / (1024*1024):.1f} MiB <= {args.max_total_mb} MiB).", flush=True)
    return 0


def cmd_restore_dl_stage(args: argparse.Namespace) -> int:
    stage_dir = Path(args.stage_dir)
    dl_dir = Path(args.dl_dir)
    dl_dir.mkdir(parents=True, exist_ok=True)
    if not stage_dir.is_dir():
        return 0
    restored = 0
    for entry in stage_dir.iterdir():
        if not entry.is_file():
            continue
        dst = dl_dir / entry.name
        if dst.exists():
            continue
        try:
            os.link(entry, dst)
        except OSError:
            shutil.copy2(entry, dst)
        restored += 1
    print(f">> [DL CACHE RESTORE] Hydrated {restored} cached source archive(s) into {dl_dir}.", flush=True)
    return 0


def ensure_toolchain_release(repo: str, pub_env: dict) -> dict:
    res = subprocess.run(
        ["gh", "api", f"repos/{repo}/releases/tags/{TOOLCHAIN_RELEASE_TAG}"],
        capture_output=True,
        text=True,
        env=pub_env,
        timeout=45,
    )
    if res.returncode == 0 and res.stdout.strip():
        return json.loads(res.stdout)

    crt = subprocess.run(
        [
            "gh",
            "release",
            "create",
            TOOLCHAIN_RELEASE_TAG,
            "--repo",
            repo,
            "--target",
            os.environ.get("DEFAULT_BRANCH", "master"),
            "--prerelease",
            "--title",
            "DOANDUY Internal CI Toolchain Cache",
            "--notes",
            "Rolling precompiled OpenWrt/ImmortalWrt host+cross-toolchain archives (.tar.zst) for zero-quota GitHub Actions CI.",
        ],
        capture_output=True,
        text=True,
        env=pub_env,
        timeout=60,
    )
    res2 = subprocess.run(
        ["gh", "api", f"repos/{repo}/releases/tags/{TOOLCHAIN_RELEASE_TAG}"],
        capture_output=True,
        text=True,
        env=pub_env,
        timeout=45,
    )
    if res2.returncode != 0 or not res2.stdout.strip():
        raise RuntimeError(f"Failed creating/fetching {TOOLCHAIN_RELEASE_TAG}: {crt.stderr.strip()}")
    return json.loads(res2.stdout)


def cmd_rollover(args: argparse.Namespace) -> int:
    repo = (args.repo or os.environ.get("GH_REPO") or os.environ.get("GITHUB_REPOSITORY") or "").strip()
    run_id = str(args.run_id or os.environ.get("GITHUB_RUN_ID") or "").strip()
    if not repo:
        return 0

    art_env = os.environ.copy()
    fb_tok = (art_env.get("ART_TOKEN") or art_env.get("FALLBACK_GITHUB_TOKEN") or "").strip()
    if fb_tok:
        art_env["GH_TOKEN"] = fb_tok
    pub_env = os.environ.copy()
    rel_tok = (pub_env.get("REL_TOKEN") or pub_env.get("GH_TOKEN") or "").strip()
    if rel_tok and fb_tok and rel_tok != fb_tok:
        try:
            req = urllib.request.Request(
                f"https://api.github.com/repos/{repo}",
                headers={"Authorization": f"Bearer {rel_tok}", "Accept": "application/vnd.github+json", "User-Agent": "duydoan-cache-helper"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                rdata = json.loads(resp.read().decode("utf-8", errors="ignore") or "{}")
                if not bool((rdata.get("permissions") or {}).get("push")):
                    print("::warning::RELEASE_TOKEN lacks push permission; falling back to GITHUB_TOKEN", flush=True)
                    rel_tok = fb_tok
                    pub_env["REL_TOKEN"] = fb_tok
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                print("::warning::RELEASE_TOKEN invalid/expired; falling back to GITHUB_TOKEN", flush=True)
                rel_tok = fb_tok
                pub_env["REL_TOKEN"] = fb_tok
        except Exception:
            pass
    if rel_tok:
        pub_env["GH_TOKEN"] = rel_tok

    # 1) Publish any newly staged toolchain-stage-*-r<run_id>-* artifacts to `toolchain-cache` prerelease
    if run_id and run_id.isdigit():
        arts = gh_paginated(repo, f"repos/{repo}/actions/runs/{run_id}/artifacts?per_page=100", "artifacts", env=art_env)
        tc_arts = [
            a
            for a in arts
            if not a.get("expired") and str(a.get("name") or "").startswith("toolchain-stage-")
        ]
        if tc_arts:
            rel = ensure_toolchain_release(repo, pub_env)
            rel_assets = list_release_assets(repo, int(rel["id"]), env=pub_env) if rel.get("id") else (rel.get("assets") or [])
            existing_names = {str(a.get("name") or "") for a in rel_assets if a.get("state") == "uploaded"}
            with tempfile.TemporaryDirectory() as td:
                tdir = Path(td)
                for art in tc_arts:
                    aid = art["id"]
                    aname = art["name"]
                    adir = tdir / f"art_{aid}"
                    adir.mkdir(parents=True, exist_ok=True)
                    dl_rc = subprocess.run(
                        ["gh", "run", "download", run_id, "--repo", repo, "-n", aname, "-D", str(adir)],
                        env=art_env,
                        capture_output=True,
                        text=True,
                        timeout=300,
                    )
                    if dl_rc.returncode != 0:
                        print(f"[WARN] Could not download {aname}: {dl_rc.stderr.strip()}", flush=True)
                        continue
                    ok_art = True
                    for zst in sorted(adir.glob("toolchain-*.tar.zst")):
                        if not TOOLCHAIN_ASSET_RE.fullmatch(zst.name):
                            print(f"[WARN] Skipping malformed toolchain filename: {zst.name}", flush=True)
                            continue
                        sha_p = adir / f"{zst.name}.sha256"
                        if sha_p.is_file():
                            exp = sha_p.read_text(encoding="utf-8").split()[0].strip().lower()
                            if sha256_file(zst) != exp:
                                print(f"[WARN] Checksum mismatch in staged toolchain {zst.name}; skipping.", flush=True)
                                ok_art = False
                                continue
                        if zst.name in existing_names:
                            print(f">> [TOOLCHAIN PUBLISH] {zst.name} already on {TOOLCHAIN_RELEASE_TAG}; skipping duplicate upload.", flush=True)
                            continue
                        up = subprocess.run(
                            ["gh", "release", "upload", TOOLCHAIN_RELEASE_TAG, str(zst), "--repo", repo],
                            env=pub_env,
                            capture_output=True,
                            text=True,
                            timeout=300,
                        )
                        if up.returncode == 0 or "already_exists" in (up.stderr or "").lower():
                            existing_names.add(zst.name)
                            print(f">> [TOOLCHAIN PUBLISH] Uploaded {zst.name} to {TOOLCHAIN_RELEASE_TAG}.", flush=True)
                        else:
                            print(f"[WARN] Failed uploading {zst.name}: {up.stderr.strip()}", flush=True)
                            ok_art = False
                    if ok_art:
                        gh_delete_safe(f"repos/{repo}/actions/artifacts/{aid}", env=art_env, timeout=30)

            # Prune older toolchain assets per <board>-<subtarget>, keeping newest 6 per target across K6.12/K6.18 branches
            rel_after = ensure_toolchain_release(repo, pub_env)
            assets_after = list_release_assets(repo, int(rel_after["id"]), env=pub_env) if rel_after.get("id") else (rel_after.get("assets") or [])
            by_target: dict[str, list[dict]] = {}
            for a in assets_after:
                m = TOOLCHAIN_ASSET_RE.fullmatch(str(a.get("name") or ""))
                if m:
                    by_target.setdefault(m.group(1), []).append(a)
            for tgt, alist in by_target.items():
                alist.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
                for old_a in alist[6:]:
                    print(f">> [TOOLCHAIN PRUNE] Deleting superseded asset {old_a['name']} ({tgt})", flush=True)
                    gh_delete_safe(f"repos/{repo}/releases/assets/{old_a['id']}", env=pub_env, timeout=45)

    # 2) Prune superseded GitHub Actions caches safely respecting per-branch ref isolation (< 10 GB budget)
    default_ref = f"refs/heads/{os.environ.get('DEFAULT_BRANCH', 'master').strip() or 'master'}"
    caches = gh_paginated(repo, f"repos/{repo}/actions/caches?per_page=100", "actions_caches", env=art_env)
    caches.sort(key=lambda c: str(c.get("created_at") or ""), reverse=True)
    sorted_v2 = sorted(CCACHE_ACTIVE_PREFIXES, key=len, reverse=True)
    sorted_legacy = sorted(LEGACY_TO_V2_MAP.keys(), key=len, reverse=True)

    def _is_pw_split_key(prefix: str, key: str) -> bool:
        return prefix != "dl-v2-shared-" and bool(re.match(rf"^{re.escape(prefix)}pw[01]-", key))

    has_unified_by_scope: set[tuple[str, str]] = set()
    newest_default_v2_ts: dict[str, str] = {}
    for c in caches:
        ckey = str(c.get("key") or "")
        cref = str(c.get("ref") or "")
        cts = str(c.get("created_at") or "")
        m_v2 = next((p for p in sorted_v2 if ckey.startswith(p)), None)
        if m_v2:
            if not _is_pw_split_key(m_v2, ckey):
                has_unified_by_scope.add((cref, m_v2))
            if cref == default_ref and m_v2 != "dl-v2-shared-" and m_v2 not in newest_default_v2_ts:
                newest_default_v2_ts[m_v2] = cts

    # When a scope does not yet have a unified ccache-v2-{branch}-{mid}-{digest} entry,
    # prefer keeping its newest pw1 split cache ahead of pw0 so the first unified run warms from the PassWall superset.
    def _rollover_rank(c: dict) -> tuple[int, str]:
        ckey = str(c.get("key") or "")
        cts = str(c.get("created_at") or "")
        m_v2 = next((p for p in sorted_v2 if ckey.startswith(p)), None)
        if m_v2 and _is_pw_split_key(m_v2, ckey):
            tier = 1 if ckey.startswith(f"{m_v2}pw1-") else 0
        else:
            tier = 2
        return (tier, cts)

    caches.sort(key=_rollover_rank, reverse=True)
    kept: set[tuple[str, str]] = set()
    deleted = 0
    for c in caches:
        cid = str(c.get("id") or "")
        ckey = str(c.get("key") or "")
        cref = str(c.get("ref") or "")
        cts = str(c.get("created_at") or "")
        if not cid:
            continue
        m_v2 = next((p for p in sorted_v2 if ckey.startswith(p)), None)
        if m_v2:
            scope = (cref, m_v2)
            if m_v2 == "dl-v2-shared-":
                # Keep 1 newest dl-v2-shared cache per branch ref so non-default branches never evict each other
                if scope not in kept:
                    kept.add(scope)
                    continue
            else:
                is_split = _is_pw_split_key(m_v2, ckey)
                def_ts = newest_default_v2_ts.get(m_v2, "")
                # Once a unified cache exists on scope, retire all older unified & pw0/pw1 split caches;
                # before a unified cache exists, preserve the best existing split cache (preferring pw1).
                if scope not in kept and (not is_split or scope not in has_unified_by_scope):
                    if cref == default_ref or not def_ts or cts > def_ts:
                        kept.add(scope)
                        continue
            if gh_delete_safe(f"repos/{repo}/actions/caches/{cid}", env=art_env, timeout=45):
                deleted += 1
                print(f"Deleted superseded v2 cache: {ckey} [{cref}] (id={cid})", flush=True)
            continue

        m_leg = next((p for p in sorted_legacy if ckey.startswith(p)), None)
        is_raw_v1 = ("-v2-" not in ckey) and ckey.startswith(("dl-shared-", "ccache-wrt-", "ccache-25-", "wrt-", "wrt612-", "wrt618-"))
        if m_leg or is_raw_v1:
            if gh_delete_safe(f"repos/{repo}/actions/caches/{cid}", env=art_env, timeout=45):
                deleted += 1
                print(f"Retired legacy v1 cache: {ckey} [{cref}] (id={cid})", flush=True)
            continue
    print(f">> [CACHE ROLLOVER] Deleted {deleted} superseded/retired cache(s); kept {len(kept)} active cache(s).", flush=True)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="DOANDUY 3-Tier OpenWrt CI Cache Helper")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_keys = sub.add_parser("compute-keys")
    p_keys.add_argument("--branch", required=True)
    p_keys.add_argument("--matrix-id", required=True)
    p_keys.add_argument("--passwall", default="false")
    p_keys.set_defaults(func=cmd_compute_keys)

    p_rt = sub.add_parser("restore-toolchain")
    p_rt.add_argument("--repo", default="")
    p_rt.set_defaults(func=cmd_restore_toolchain)

    p_bs = sub.add_parser("build-and-stage-toolchain")
    p_bs.add_argument("--stage-dir", required=True)
    p_bs.add_argument("--spec-file", default="")
    p_bs.set_defaults(func=cmd_build_and_stage_toolchain)

    p_cdl = sub.add_parser("count-eligible-dl")
    p_cdl.add_argument("--dl-dir", required=True)
    p_cdl.add_argument("--max-file-mb", type=int, default=25)
    p_cdl.set_defaults(func=cmd_count_eligible_dl)

    p_pdl = sub.add_parser("prepare-dl-stage")
    p_pdl.add_argument("--dl-dir", required=True)
    p_pdl.add_argument("--stage-dir", required=True)
    p_pdl.add_argument("--max-file-mb", type=int, default=25)
    p_pdl.add_argument("--max-total-mb", type=int, default=380)
    p_pdl.set_defaults(func=cmd_prepare_dl_stage)

    p_rdl = sub.add_parser("restore-dl-stage")
    p_rdl.add_argument("--stage-dir", required=True)
    p_rdl.add_argument("--dl-dir", required=True)
    p_rdl.set_defaults(func=cmd_restore_dl_stage)

    p_ro = sub.add_parser("rollover")
    p_ro.add_argument("--repo", default="")
    p_ro.add_argument("--run-id", default="")
    p_ro.set_defaults(func=cmd_rollover)
    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
# [/VERIFIED-GOLDEN]
