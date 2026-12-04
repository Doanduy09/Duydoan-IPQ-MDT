#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
Pre-Build & Post-Publish GitHub CI Cleanup for Doanduy09/Duydoan-IPQ-MTK.
- --pre-build: Run at start of `plan` job before matrix builds start.
  Deletes old failed/cancelled runs (keeps max 1 recent success run), completed-run
  artifacts, orphan draft releases matching the rebuilt prefixes, legacy caches,
  and excess caches (>1 per active prefix), while protecting active in-progress runs.
- --post-publish --tag TAG: Run after a new release is published cleanly.
  Deletes older published releases (+ Git tags) of the exact same variant prefix,
  keeping KEEP_RELEASES newest (default: 1).
"""

import argparse
from datetime import datetime, timezone
import json
import os
import re
import subprocess
import sys

ACTIVE_STATUSES = {"in_progress", "queued", "pending", "waiting", "requested"}
FAILED_GRACE_HOURS = 6.0
ARTIFACT_GRACE_HOURS = 48.0
FALLBACK_ARTIFACT_GRACE_HOURS = 24.0
GENERATED_TAG_RE = re.compile(r"(.+-)\d{4}\.\d{2}\.\d{2}-\d{4}(?:-r\d+-a\d+)?")
RUN_IN_TAG_RE = re.compile(r"-r(\d+)-a\d+$")

ACTIVE_CACHE_PREFIXES = sorted(
    [
        "wrt-master-qualcomm-ipq60xx-",
        "wrt-master-qualcomm-ipq807x-",
        "wrt-master-mediatek-filogic-",
        "wrt-master-ramips-mt7621-",
        "wrt-master-x86-64-",
        "wrt-master-passwall-qualcomm-ipq60xx-",
        "wrt-master-passwall-qualcomm-ipq807x-",
        "wrt-master-passwall-mediatek-filogic-",
        "wrt-master-passwall-ramips-mt7621-",
        "wrt-master-passwall-x86-64-",
        "wrt612-qualcomm-nss-25.12-qualcomm-ipq60xx-",
        "wrt612-qualcomm-nss-25.12-qualcomm-ipq807x-",
        "wrt612-filogic-wed-25.12-mediatek-filogic-mt7981-",
        "wrt612-filogic-wed-25.12-mediatek-filogic-mt7986-",
        "wrt-rockchip-rockchip-armv8-",
    ],
    key=len,
    reverse=True,
)


def gh_json(args, timeout=60):
    out = subprocess.check_output(["gh", *args], text=True, timeout=timeout)
    return json.loads(out) if out.strip() else []


def gh_paginated(endpoint: str, key: str, timeout=60):
    raw = subprocess.check_output(["gh", "api", endpoint, "--paginate"], text=True, timeout=timeout).strip()
    if not raw:
        return []
    decoder = json.JSONDecoder()
    idx = 0
    items = []
    while idx < len(raw):
        while idx < len(raw) and raw[idx].isspace():
            idx += 1
        if idx >= len(raw):
            break
        obj, idx = decoder.raw_decode(raw, idx)
        items.extend(obj.get(key, []))
    return items


def get_active_run_ids(repo: str, cur_run_id: int) -> tuple[set[int], bool]:
    active = {cur_run_id} if cur_run_id > 0 else set()
    for status in ("in_progress", "queued", "waiting", "pending", "requested"):
        try:
            runs = gh_json(["run", "list", "--repo", repo, "--status", status, "--limit", "100", "--json", "databaseId"])
            for r in runs:
                active.add(int(r["databaseId"]))
        except Exception as exc:
            print(f"[WARN] active run lookup failed (status={status}): {exc}", flush=True)
            return active, False
    return active, True


def age_hours_utc(iso_ts: str, now_utc: datetime) -> float | None:
    if not iso_ts:
        return None
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        return (now_utc - dt).total_seconds() / 3600.0
    except Exception:
        return None


def purge_old_workflow_runs(
    repo: str,
    wf_name: str,
    cur_run_id: int,
    keep_success: int = 1,
    protected_run_ids: set[int] | None = None,
) -> None:
    if not wf_name:
        return
    try:
        runs = gh_json(
            ["run", "list", "--repo", repo, "--workflow", wf_name, "--limit", "100",
             "--json", "databaseId,status,conclusion,createdAt,updatedAt"]
        )
    except Exception as exc:
        print(f"[WARN] run list for {wf_name} failed: {exc}", flush=True)
        return

    now_utc = datetime.now(timezone.utc)
    protected = protected_run_ids or set()
    kept_success = 0
    deleted = 0
    for r in runs:
        rid = int(r["databaseId"])
        st = r.get("status", "")
        con = r.get("conclusion", "")
        if rid == cur_run_id or st in ACTIVE_STATUSES or rid in protected:
            continue
        if con == "success" and kept_success < keep_success:
            kept_success += 1
            continue
        if con in {"failure", "timed_out", "startup_failure"}:
            ref_ts = str(r.get("updatedAt") or r.get("createdAt") or "")
            age_h = age_hours_utc(ref_ts, now_utc)
            if age_h is None or age_h < FAILED_GRACE_HOURS:
                continue
        res = subprocess.run(["gh", "run", "delete", str(rid), "--repo", repo], capture_output=True, text=True)
        if res.returncode == 0:
            deleted += 1
    print(f">> [PRE-CLEAN] Purged {deleted} old run(s) for '{wf_name}' (kept {kept_success} recent success).", flush=True)


def is_run_completed(repo: str, run_id: int, cache: dict[int, bool]) -> bool:
    if run_id <= 0:
        return False
    if run_id in cache:
        return cache[run_id]
    try:
        info = gh_json(["api", f"repos/{repo}/actions/runs/{run_id}"])
        done = isinstance(info, dict) and info.get("status") == "completed"
    except Exception as exc:
        print(f"[WARN] run {run_id} status check failed (fail-closed): {exc}", flush=True)
        done = False
    cache[run_id] = done
    return done


def purge_completed_artifacts(repo: str, active_ids: set[int], run_cache: dict[int, bool]) -> tuple[set[int], bool]:
    try:
        artifacts = gh_paginated(f"repos/{repo}/actions/artifacts?per_page=100", "artifacts")
    except Exception as exc:
        print(f"[WARN] artifact list failed: {exc}", flush=True)
        return set(), False

    now_utc = datetime.now(timezone.utc)
    protected_runs: set[int] = set()
    deleted = 0
    for art in artifacts:
        if art.get("expired"):
            continue
        aid = art.get("id")
        aname = str(art.get("name") or "")
        wf_run_id = int((art.get("workflow_run") or {}).get("id") or 0)
        if not aid or wf_run_id <= 0 or wf_run_id in active_ids:
            if wf_run_id > 0:
                protected_runs.add(wf_run_id)
            continue
        grace_h = FALLBACK_ARTIFACT_GRACE_HOURS if aname.startswith("release-fallback-") else ARTIFACT_GRACE_HOURS
        age_h = age_hours_utc(str(art.get("created_at") or ""), now_utc)
        if age_h is None or age_h < grace_h:
            protected_runs.add(wf_run_id)
            continue
        if not is_run_completed(repo, wf_run_id, run_cache):
            protected_runs.add(wf_run_id)
            continue
        res = subprocess.run(["gh", "api", "-X", "DELETE", f"repos/{repo}/actions/artifacts/{aid}"], capture_output=True, text=True)
        if res.returncode == 0:
            deleted += 1
        else:
            protected_runs.add(wf_run_id)
    print(f">> [PRE-CLEAN] Purged {deleted} completed-run artifact(s) (protected {len(protected_runs)} run(s) with retained artifacts).", flush=True)
    return protected_runs, True


def purge_orphan_drafts(repo: str, tag_prefixes: list[str], active_ids: set[int], run_cache: dict[int, bool]) -> None:
    if not tag_prefixes:
        return
    try:
        releases = gh_json(["release", "list", "--repo", repo, "--limit", "200", "--json", "tagName,isDraft"])
    except Exception as exc:
        print(f"[WARN] release list for draft cleanup failed: {exc}", flush=True)
        return

    prefix_patterns = [re.compile(rf"^{re.escape(p)}-\d{{4}}\.\d{{2}}\.\d{{2}}-") for p in tag_prefixes]
    deleted = 0
    for rel in releases:
        if not rel.get("isDraft") or False:
            continue
        tag = rel.get("tagName", "")
        if not any(pat.match(tag) for pat in prefix_patterns):
            continue
        m = RUN_IN_TAG_RE.search(tag)
        if not m:
            continue
        owner_run_id = int(m.group(1))
        if owner_run_id in active_ids or not is_run_completed(repo, owner_run_id, run_cache):
            continue
        res = subprocess.run(
            ["gh", "release", "delete", tag, "--repo", repo, "--yes", "--cleanup-tag"],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0:
            deleted += 1
    print(f">> [PRE-CLEAN] Purged {deleted} orphan draft release(s).", flush=True)


def purge_superseded_caches(repo: str) -> None:
    try:
        caches = gh_json(
            ["cache", "list", "--repo", repo, "--sort", "created_at", "--order", "desc", "--limit", "100", "--json", "id,key,ref"]
        )
    except Exception as exc:
        print(f"[WARN] cache list failed: {exc}", flush=True)
        return

    kept = set()
    deleted = 0
    for c in caches:
        cid = str(c.get("id", ""))
        ckey = c.get("key", "")
        cref = c.get("ref", "")
        if not cid:
            continue
        is_obsolete_612 = ckey.startswith("wrt612-filogic-wed-25.12-mediatek-filogic-") and not (
            ckey.startswith("wrt612-filogic-wed-25.12-mediatek-filogic-mt7981-")
            or ckey.startswith("wrt612-filogic-wed-25.12-mediatek-filogic-mt7986-")
        )
        if ckey.startswith("ccache-25-") or ckey.startswith("wrt-x86-64-") or is_obsolete_612:
            if subprocess.run(["gh", "cache", "delete", cid, "--repo", repo], capture_output=True).returncode == 0:
                deleted += 1
            continue
        matched = next((p for p in ACTIVE_CACHE_PREFIXES if ckey.startswith(p)), None)
        if matched:
            scope_key = (cref, matched)
            if scope_key not in kept:
                kept.add(scope_key)
            elif subprocess.run(["gh", "cache", "delete", cid, "--repo", repo], capture_output=True).returncode == 0:
                deleted += 1
    print(f">> [PRE-CLEAN] Purged {deleted} stale/superseded cache(s); kept {len(kept)} active cache(s).", flush=True)


def purge_old_published_for_tag(repo: str, new_tag: str, keep_releases: int = 1) -> None:
    m = GENERATED_TAG_RE.fullmatch(new_tag)
    if not m:
        print(f">> [POST-PUBLISH] Tag '{new_tag}' does not match variant pattern; skipping auto-prune.", flush=True)
        return
    group_prefix = m.group(1)
    try:
        releases = gh_json(
            ["release", "list", "--repo", repo, "--limit", "200",
             "--json", "tagName,publishedAt,isDraft,isPrerelease"]
        )
    except Exception as exc:
        print(f"[WARN] release list for post-publish prune failed: {exc}", flush=True)
        return

    candidates = [
        r for r in releases
        if not r.get("isDraft")
        and r.get("publishedAt")
        and not r.get("isPrerelease")
        
        and (gm := GENERATED_TAG_RE.fullmatch(r.get("tagName", "")))
        and gm.group(1) == group_prefix
    ]
    candidates.sort(key=lambda r: r["publishedAt"], reverse=True)
    new_pub_at = next((r["publishedAt"] for r in candidates if r["tagName"] == new_tag), "")
    if not new_pub_at:
        print(f">> [POST-PUBLISH] Newly published tag '{new_tag}' not yet visible in listing; skipping prune (fail-closed).", flush=True)
        return

    keep = {new_tag}
    for r in candidates:
        if len(keep) >= max(1, keep_releases):
            break
        keep.add(r["tagName"])

    deleted = 0
    for r in candidates:
        tag = r["tagName"]
        if tag in keep:
            continue
        if new_pub_at and r["publishedAt"] >= new_pub_at:
            continue
        res = subprocess.run(
            ["gh", "release", "delete", tag, "--repo", repo, "--yes", "--cleanup-tag"],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0:
            print(f">> [POST-PUBLISH] Deleted superseded release & tag: {tag}", flush=True)
            deleted += 1
        else:
            print(f"[WARN] Could not delete superseded release {tag}: {res.stderr.strip()}", flush=True)
    if deleted == 0:
        print(f">> [POST-PUBLISH] No older releases to delete for '{group_prefix}'.", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--pre-build", action="store_true")
    group.add_argument("--post-publish", action="store_true")
    parser.add_argument("--tag", default="")
    args = parser.parse_args()

    repo = (os.environ.get("GH_REPO") or os.environ.get("GITHUB_REPOSITORY") or "").strip()
    if not repo:
        print("[WARN] Missing GH_REPO/GITHUB_REPOSITORY; skipping ci-clean.", flush=True)
        return 0

    if args.pre_build:
        cur_run_id = int(os.environ.get("CUR_RUN_ID") or os.environ.get("GITHUB_RUN_ID") or "0")
        wf_name = (os.environ.get("WF_NAME") or os.environ.get("GITHUB_WORKFLOW") or "").strip()
        matrix_raw = os.environ.get("MATRIX_JSON", "{}")
        try:
            prefixes = [str(item["tag_prefix"]) for item in json.loads(matrix_raw).get("include", []) if item.get("tag_prefix")]
        except Exception:
            prefixes = []
        active_ids, active_ok = get_active_run_ids(repo, cur_run_id)
        run_cache: dict[int, bool] = {}
        if active_ok:
            purge_orphan_drafts(repo, prefixes, active_ids, run_cache)
            protected_runs, art_ok = purge_completed_artifacts(repo, active_ids, run_cache)
            if art_ok:
                purge_old_workflow_runs(repo, wf_name, cur_run_id, keep_success=1, protected_run_ids=protected_runs)
            else:
                print(">> [PRE-CLEAN] Skipping run purge (fail-closed: artifact lookup failed).", flush=True)
        else:
            print(">> [PRE-CLEAN] Skipping run/artifact/draft purge (fail-closed: active run lookup failed).", flush=True)
        purge_superseded_caches(repo)
        return 0

    tag = (args.tag or os.environ.get("RELEASE_TAG") or "").strip()
    keep = int(os.environ.get("KEEP_RELEASES", "1"))
    if tag:
        purge_old_published_for_tag(repo, tag, keep_releases=keep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
