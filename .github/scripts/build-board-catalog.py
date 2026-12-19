#!/usr/bin/env python3
# [VERIFIED-GOLDEN: board-catalog-branch-passwall-fix | 2026-12-17 | DO NOT MODIFY UNLESS TARGETED]
"""Build unified searchable 560+ Board Catalog (ota-manifest/catalog.json + .sig) from the 26 published ota-manifest/*.json files."""
import base64
import datetime
import json
import os
import subprocess
import tempfile
from pathlib import Path


def gh(args, check=True):
    return subprocess.run(["gh", *args], text=True, capture_output=True, check=check)


def infer_group_meta(grp: str, data: dict) -> tuple[str, bool]:
    low = grp.lower()
    passwall = bool(data.get("passwall")) or ("-passwall" in low)
    branch = str(data.get("branch") or "").strip()
    if not branch:
        if low.startswith("duydoan-6.12-filogic-"):
            branch = "filogic-wed-25.12"
        elif low.startswith("duydoan-6.12-fullnss-"):
            branch = "qualcomm-nss-25.12"
        elif low.startswith("duydoan-wifi7-qualcommbe-"):
            branch = "qualcommbe-wifi7"
        elif "rockchip" in low:
            branch = "rockchip"
        elif low.startswith("duydoan-master-passwall-"):
            branch = "master-passwall"
        elif low.startswith("duydoan-master-"):
            branch = "master"
    return branch, passwall


def main() -> int:
    repo = os.environ.get("GH_REPO") or os.environ.get("GITHUB_REPOSITORY") or "Doanduy09/Duydoan-IPQ-MDT"
    seckey = os.environ.get("OTA_USIGN_SECKEY", "").strip()
    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        r = gh(["release", "download", "ota-manifest", "--repo", repo, "-p", "Duydoan-*.json", "-D", str(tdir)], check=False)
        if r.returncode != 0:
            print(f"[WARN] Could not download ota-manifest/*.json: {r.stderr.strip()}")
            return 0
        boards = []
        groups = []
        for jf in sorted(tdir.glob("Duydoan-*.json")):
            try:
                data = json.loads(jf.read_text(encoding="utf-8"))
            except Exception:
                continue
            grp = data.get("group") or jf.stem
            branch, passwall = infer_group_meta(grp, data)
            groups.append({
                "group": grp,
                "branch": branch,
                "passwall": passwall,
                "version": data.get("version", ""),
                "published_at": data.get("published_at", ""),
                "profile_count": len(data.get("profiles") or {}),
            })
            for pid, p in sorted((data.get("profiles") or {}).items()):
                boards.append({
                    "id": pid,
                    "supported": p.get("supported") or [pid],
                    "group": grp,
                    "branch": branch,
                    "passwall": passwall,
                    "version": data.get("version", ""),
                    "image": p.get("image", ""),
                    "size": int(p.get("size") or 0),
                    "sha256": p.get("sha256", ""),
                    "url": p.get("url", ""),
                })
        catalog = {
            "v": 1,
            "repo": repo,
            "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "group_count": len(groups),
            "board_entries": len(boards),
            "groups": groups,
            "boards": boards,
        }
        cat_p = tdir / "catalog.json"
        cat_p.write_text(json.dumps(catalog, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
        uploads = [str(cat_p)]
        if seckey:
            try:
                from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
                sec_lines = [ln.strip() for ln in seckey.splitlines() if ln.strip()]
                raw_sk = base64.b64decode(sec_lines[1])
                if len(raw_sk) == 104 and raw_sk[:2] == b"Ed":
                    sig = Ed25519PrivateKey.from_private_bytes(raw_sk[40:72]).sign(cat_p.read_bytes())
                    sig_b64 = base64.b64encode(b"Ed" + raw_sk[32:40] + sig).decode("ascii")
                    sig_p = tdir / "catalog.json.sig"
                    sig_p.write_text(f"untrusted comment: signed by DOANDUY OTA CI\n{sig_b64}\n", encoding="utf-8")
                    uploads.append(str(sig_p))
            except Exception as exc:
                print(f"[WARN] Could not sign catalog.json: {exc}")
        gh(["release", "upload", "ota-manifest", *uploads, "--clobber", "--repo", repo], check=True)
        print(f">> Published ota-manifest/catalog.json ({len(groups)} groups, {len(boards)} board entries, signed={len(uploads)==2})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
# [/VERIFIED-GOLDEN]
