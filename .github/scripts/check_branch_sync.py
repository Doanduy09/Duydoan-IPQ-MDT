#!/usr/bin/env python3
"""Verify inject-common-kmods.sh and ci-prepare.sh modem pin match across all 7 MDT branches."""
import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

BRANCHES = (
    "master",
    "master-passwall",
    "filogic-wed-25.12",
    "qualcomm-nss-25.12",
    "qualcommbe-wifi7",
    "rockchip",
    "zte-zwrt",
)
GUARD_PATH = ".github/scripts/inject-common-kmods.sh"
CI_PATH = "scripts/ci-prepare.sh"
VER_RE = re.compile(r'^DEFAULT_MODEM_VERSION="([^"]+)"', re.M)
SHA_RE = re.compile(r'^DEFAULT_MODEM_SHA="([^"]+)"', re.M)


def read_file(branch, relpath, repo_dir, local_root):
    if local_root:
        return (Path(local_root) / branch / relpath).read_bytes()
    for ref in (branch, f"origin/{branch}"):
        res = subprocess.run(
            ["git", "-C", str(repo_dir), "show", f"{ref}:{relpath}"],
            capture_output=True,
        )
        if res.returncode == 0:
            return res.stdout
    raise FileNotFoundError(f"Missing {relpath} on branch {branch}")


def inspect_branch(branch, repo_dir, local_root):
    guard = read_file(branch, GUARD_PATH, repo_dir, local_root)
    ci = read_file(branch, CI_PATH, repo_dir, local_root).decode("utf-8", errors="replace")
    ver_m = VER_RE.search(ci)
    sha_m = SHA_RE.search(ci)
    return (
        hashlib.sha256(guard).hexdigest(),
        ver_m.group(1) if ver_m else "<missing>",
        sha_m.group(1) if sha_m else "<missing>",
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo-dir", default=".")
    ap.add_argument("--local-root", default=None, help="Compare sibling worktrees under this directory")
    args = ap.parse_args()

    rows = []
    for br in BRANCHES:
        try:
            g_sha, m_ver, m_sha = inspect_branch(br, args.repo_dir, args.local_root)
        except Exception as exc:
            g_sha, m_ver, m_sha = f"<err:{exc}>", "<err>", "<err>"
        rows.append((br, g_sha, m_ver, m_sha))

    drift = len({r[1] for r in rows}) > 1 or len({r[2] for r in rows}) > 1 or len({r[3] for r in rows}) > 1
    bad = any(r[1].startswith("<") or r[2].startswith("<") or r[3].startswith("<") for r in rows)
    print(f"{'BRANCH':<20} {'INJECT_SHA256':<16} {'MODEM_VER':<12} {'MODEM_SHA':<12}")
    for br, g_sha, m_ver, m_sha in rows:
        print(f"{br:<20} {g_sha[:16]:<16} {m_ver:<12} {m_sha[:12]:<12}")
    if drift or bad:
        print("FAIL: branch sync drift detected", file=sys.stderr)
        return 1
    print("PASS: all 7 branches in sync")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
