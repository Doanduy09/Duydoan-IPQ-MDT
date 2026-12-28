#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# [VERIFIED-GOLDEN: parallel-fallback-release-publisher-v2 | 2026-12-20 | DO NOT MODIFY UNLESS TARGETED]
"""
Parallel GitHub Release Batch Publisher for multi-target workflows (cuts 18m -> ~2.5m):
  Phase A (Parallel, up to 4 tag workers x paced multi-thread asset uploaders): Download each staged
          fallback artifact zip via aria2c, extract, and upload/publish its distinct GitHub Release tag.
  Phase B (Serial, 1 worker): Atomically update the shared `ota-manifest` release, run post-publish
          superseded-release cleanup, and delete the consumed `release-fallback-*` artifact.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request


def download_and_extract(aid: str, aname: str, work_root: Path, repo: str, art_token: str) -> Path:
    target_dir = work_root / f"fb_{aid}"
    zip_path = work_root / f"fb_{aid}.zip"
    if target_dir.exists():
        shutil.rmtree(target_dir)
    zip_path.unlink(missing_ok=True)
    target_dir.mkdir(parents=True, exist_ok=True)

    dl_ok = False
    for _ in range(3):
        try:
            curl_res = subprocess.run(
                [
                    "curl",
                    "-fsS",
                    "--connect-timeout",
                    "15",
                    "--max-time",
                    "40",
                    "-o",
                    "/dev/null",
                    "-w",
                    "%{redirect_url}",
                    "-H",
                    f"Authorization: Bearer {art_token}",
                    "-H",
                    "Accept: application/vnd.github+json",
                    "-H",
                    "X-GitHub-Api-Version: 2022-11-28",
                    f"https://api.github.com/repos/{repo}/actions/artifacts/{aid}/zip",
                ],
                capture_output=True,
                text=True,
                timeout=45,
            )
            sas_url = (curl_res.stdout or "").strip()
            if curl_res.returncode != 0 or not sas_url:
                time.sleep(8)
                continue
        except subprocess.TimeoutExpired:
            time.sleep(8)
            continue
        zip_path.unlink(missing_ok=True)
        Path(f"{zip_path}.aria2").unlink(missing_ok=True)
        try:
            aria_rc = subprocess.run(
                [
                    "aria2c",
                    "-x",
                    "8",
                    "-s",
                    "8",
                    "-k",
                    "16M",
                    "--file-allocation=none",
                    "--max-tries=1",
                    "--timeout=60",
                    "--connect-timeout=20",
                    "--summary-interval=30",
                    "-d",
                    str(work_root),
                    "-o",
                    zip_path.name,
                    sas_url,
                ],
                timeout=600,
            ).returncode
        except subprocess.TimeoutExpired:
            aria_rc = -1
        if aria_rc == 0 and zip_path.is_file():
            dl_ok = True
            break
        time.sleep(8)

    if not dl_ok:
        raise RuntimeError(f"Failed downloading fallback artifact {aname} ({aid})")
    try:
        uz_rc = subprocess.run(["unzip", "-q", str(zip_path), "-d", str(target_dir)], timeout=300).returncode
    except subprocess.TimeoutExpired as exc:
        zip_path.unlink(missing_ok=True)
        raise RuntimeError(f"Timed out extracting fallback artifact {aname} ({aid})") from exc
    zip_path.unlink(missing_ok=True)
    if uz_rc != 0:
        raise RuntimeError(f"Failed extracting fallback artifact {aname} ({aid})")
    return target_dir


def publish_single_tag(
    row: tuple[str, str, str, str],
    work_root: Path,
    repo: str,
    art_token: str,
    publisher: str,
    active_tag_workers: int = 1,
) -> tuple[str, str, str, str, Path]:
    aid, aname, receipt_file, expected_tag = row
    target_dir = download_and_extract(aid, aname, work_root, repo, art_token)
    env = os.environ.copy()
    env["EXPECTED_PRODUCER_RECEIPT_FILE"] = receipt_file
    env["EXPECTED_RELEASE_TAG"] = expected_tag
    env["DOANDUY_SKIP_OTA_AND_CLEAN"] = "1"
    # Coordinate per-tag upload threads & start pacing so aggregate POST rate stays ~5.5-6.2 req/s (zero GitHub 403 secondary rate limits)
    if active_tag_workers >= 4:
        def_threads, def_interval = "2", "0.64"
    elif active_tag_workers == 3:
        def_threads, def_interval = "2", "0.48"
    elif active_tag_workers == 2:
        def_threads, def_interval = "3", "0.34"
    else:
        def_threads, def_interval = "4", "0.18"
    env.setdefault("DOANDUY_ASSET_UPLOAD_THREADS", def_threads)
    env.setdefault("DOANDUY_UPLOAD_INTERVAL", def_interval)
    raw_timeout = env.get("DOANDUY_TAG_PUBLISH_TIMEOUT", "3600")
    try:
        publish_timeout = int(raw_timeout)
    except ValueError as exc:
        raise ValueError(f"Invalid DOANDUY_TAG_PUBLISH_TIMEOUT={raw_timeout!r}: must be a positive integer") from exc
    if publish_timeout <= 0:
        raise ValueError(f"DOANDUY_TAG_PUBLISH_TIMEOUT must be positive, got {publish_timeout}")
    try:
        rc = subprocess.run([sys.executable, publisher, "--publish-fallback", str(target_dir)], env=env, timeout=publish_timeout).returncode
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Tag publish timed out after {publish_timeout}s for {aname} ({expected_tag})") from exc
    if rc != 0:
        raise RuntimeError(f"Tag publish failed for {aname} ({expected_tag}, rc={rc})")
    return aid, aname, receipt_file, expected_tag, target_dir


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: publish-fallback-batch.py <fallback_artifacts.tsv>", file=sys.stderr)
        return 1
    tsv_path = Path(sys.argv[1])
    if not tsv_path.is_file():
        return 0

    rows: list[tuple[str, str, str, str]] = []
    for raw in tsv_path.read_text(encoding="utf-8").splitlines():
        parts = raw.rstrip("\r\n").split("\t")
        if len(parts) >= 4 and parts[0].strip():
            rows.append((parts[0].strip(), parts[1].strip(), parts[2].strip(), parts[3].strip()))
    if not rows:
        return 0

    repo = os.environ["GITHUB_REPOSITORY"]
    art_token = os.environ.get("ART_TOKEN") or os.environ.get("FALLBACK_GITHUB_TOKEN") or os.environ["GH_TOKEN"]
    cur_tok = (os.environ.get("GH_TOKEN") or "").strip()
    if cur_tok and art_token and cur_tok != art_token:
        try:
            req = urllib.request.Request(
                f"https://api.github.com/repos/{repo}",
                headers={"Authorization": f"Bearer {cur_tok}", "Accept": "application/vnd.github+json", "User-Agent": "duydoan-publish-batch"},
            )
            with urllib.request.urlopen(req, timeout=15):
                pass
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                print("::warning::RELEASE_TOKEN invalid/expired; falling back to GITHUB_TOKEN", flush=True)
                os.environ["GH_TOKEN"] = art_token
                os.environ["GITHUB_TOKEN"] = art_token
        except Exception:
            pass
    work_root = Path(os.environ.get("DOANDUY_FB_WORK", "/mnt/fb_work"))
    work_root.mkdir(parents=True, exist_ok=True)
    scripts_dir = Path(__file__).resolve().parent
    publisher = str(scripts_dir / "publish-release.py")
    cleaner = str(scripts_dir / "ci-clean.py")
    max_workers = min(int(os.environ.get("DOANDUY_PUBLISH_WORKERS", "4")), len(rows))

    print(f">> [PARALLEL PUBLISH] Phase A: publishing {len(rows)} release tag(s) across {max_workers} worker(s)...", flush=True)
    succeeded: list[tuple[str, str, str, str, Path]] = []
    failed = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = {pool.submit(publish_single_tag, r, work_root, repo, art_token, publisher, max_workers): r for r in rows}
        for fut in as_completed(futs):
            aid, aname, _, expected_tag = futs[fut]
            try:
                res = fut.result()
                succeeded.append(res)
                print(f">> [PARALLEL PUBLISH] Phase A OK: {expected_tag} ({aname})", flush=True)
            except Exception as exc:
                failed += 1
                print(f"::error::[PARALLEL PUBLISH] Phase A failed for {aname} ({aid}): {exc}", file=sys.stderr, flush=True)
                shutil.rmtree(work_root / f"fb_{aid}", ignore_errors=True)

    # Preserve deterministic order for serial ota-manifest update & post-publish cleanup
    order_idx = {r[0]: i for i, r in enumerate(rows)}
    succeeded.sort(key=lambda x: order_idx.get(x[0], 0))

    print(f">> [PARALLEL PUBLISH] Phase B: serializing ota-manifest & post-publish cleanup for {len(succeeded)} release(s)...", flush=True)
    for aid, aname, receipt_file, expected_tag, target_dir in succeeded:
        env = os.environ.copy()
        env["EXPECTED_PRODUCER_RECEIPT_FILE"] = receipt_file
        env["EXPECTED_RELEASE_TAG"] = expected_tag
        env["DOANDUY_SKIP_POST_WORKFLOW_CLEAN"] = "1"
        env.pop("DOANDUY_SKIP_OTA_AND_CLEAN", None)
        try:
            rc = subprocess.run([sys.executable, publisher, "--publish-ota-and-clean", str(target_dir)], env=env, timeout=300).returncode
        except subprocess.TimeoutExpired:
            rc = -1
        shutil.rmtree(target_dir, ignore_errors=True)
        if rc == 0:
            art_env = os.environ.copy()
            art_env["GH_TOKEN"] = art_token
            try:
                subprocess.run(
                    ["gh", "api", "-X", "DELETE", f"repos/{repo}/actions/artifacts/{aid}"],
                    env=art_env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=45,
                )
            except subprocess.TimeoutExpired:
                print(f"[WARN] Timed out deleting consumed artifact {aname} ({aid}); non-fatal.", flush=True)
        else:
            failed += 1
            print(f"::error::[PARALLEL PUBLISH] Phase B ota-manifest failed for {expected_tag} ({aname})", file=sys.stderr, flush=True)

    if succeeded and os.path.isfile(cleaner):
        wf_clean_env = os.environ.copy()
        wf_clean_env["GH_TOKEN"] = art_token
        wf_clean_env["ART_TOKEN"] = art_token
        try:
            subprocess.run([sys.executable, cleaner, "--post-publish", "--workflow-only"], env=wf_clean_env, timeout=180)
        except subprocess.TimeoutExpired:
            print("[WARN] Post-batch workflow run/artifact cleanup timed out (non-fatal).", flush=True)

    return 1 if failed > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
# [/VERIFIED-GOLDEN]
