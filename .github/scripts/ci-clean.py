#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
Pre-Build & Post-Publish GitHub CI Cleanup for Doanduy09/Duydoan-IPQ-MDT.
- --pre-build: Run at start of `plan` job before matrix builds start.
  Deletes old failed/cancelled runs (keeps max 1 recent success run), completed-run
  artifacts, orphan draft releases matching the rebuilt prefixes, legacy caches,
  and excess caches (>1 per active prefix), while protecting active in-progress runs.
- --post-publish --tag TAG: Run after a new release is published cleanly.
  Deletes older published releases (+ Git tags) of the exact same variant prefix,
  keeping KEEP_RELEASES newest (default: 2).
"""

import argparse
from datetime import datetime, timezone
import json
import os
import re
import subprocess
import sys

ACTIVE_STATUSES = {"in_progress", "queued", "pending", "waiting", "requested"}
FAILED_GRACE_HOURS = 168.0
ARTIFACT_GRACE_HOURS = 1.0
DIAG_ARTIFACT_GRACE_HOURS = 168.0
DIAG_ARTIFACT_PREFIXES = ("sync-trial-", "trial-", "build-failure-")
GENERATED_TAG_RE = re.compile(r"(.+-)\d{4}\.\d{2}\.\d{2}-\d{4}(?:-r\d+-a\d+)?")

ACTIVE_CACHE_PREFIXES = sorted(
    [
        "ccache-v2-master-mediatek-filogic-",
        "ccache-v2-master-mediatek-mt7622-",
        "ccache-v2-master-qualcommax-ipq50xx-",
        "ccache-v2-master-ramips-mt7621-",
        "ccache-v2-master-ipq40xx-generic-",
        "ccache-v2-master-x86-64-",
        "ccache-v2-master-passwall-mediatek-filogic-",
        "ccache-v2-master-passwall-mediatek-mt7622-",
        "ccache-v2-master-passwall-qualcommax-ipq50xx-",
        "ccache-v2-master-passwall-ramips-mt7621-",
        "ccache-v2-master-passwall-ipq40xx-generic-",
        "ccache-v2-master-passwall-x86-64-",
        "ccache-v2-filogic-wed-25.12-mediatek-filogic-mt7981-pw0-",
        "ccache-v2-filogic-wed-25.12-mediatek-filogic-mt7981-pw1-",
        "ccache-v2-filogic-wed-25.12-mediatek-filogic-mt7986-pw0-",
        "ccache-v2-filogic-wed-25.12-mediatek-filogic-mt7986-pw1-",
        "ccache-v2-qualcomm-nss-25.12-qualcomm-ipq60xx-pw0-",
        "ccache-v2-qualcomm-nss-25.12-qualcomm-ipq60xx-pw1-",
        "ccache-v2-qualcomm-nss-25.12-qualcomm-ipq807x-pw0-",
        "ccache-v2-qualcomm-nss-25.12-qualcomm-ipq807x-pw1-",
        "ccache-v2-qualcommbe-wifi7-qualcommbe-ipq95xx-pw0-",
        "ccache-v2-qualcommbe-wifi7-qualcommbe-ipq95xx-pw1-",
        "ccache-v2-qualcommbe-wifi7-qualcommbe-ipq53xx-pw0-",
        "ccache-v2-qualcommbe-wifi7-qualcommbe-ipq53xx-pw1-",
        "ccache-v2-rockchip-rockchip-armv8-pw0-",
        "ccache-v2-rockchip-rockchip-armv8-pw1-",
        "dl-v2-shared-",
        "wrt-master-mediatek-filogic-",
        "wrt-master-mediatek-mt7622-",
        "wrt-master-qualcommax-ipq50xx-",
        "wrt-master-ramips-mt7621-",
        "wrt-master-ipq40xx-generic-",
        "wrt-master-x86-64-",
        "wrt-master-passwall-mediatek-filogic-",
        "wrt-master-passwall-mediatek-mt7622-",
        "wrt-master-passwall-qualcommax-ipq50xx-",
        "wrt-master-passwall-ramips-mt7621-",
        "wrt-master-passwall-ipq40xx-generic-",
        "wrt-master-passwall-x86-64-",
        "wrt612-qualcomm-nss-25.12-qualcomm-ipq60xx-",
        "wrt612-qualcomm-nss-25.12-qualcomm-ipq807x-",
        "wrt612-filogic-wed-25.12-mediatek-filogic-mt7981-",
        "wrt612-filogic-wed-25.12-mediatek-filogic-mt7986-",
        "wrt-rockchip-rockchip-armv8-",
        "wrt618-qualcommbe-wifi7-qualcommbe-ipq95xx-",
        "wrt618-qualcommbe-wifi7-qualcommbe-ipq53xx-",
    ],
    key=len,
    reverse=True,
)


def _gh_env_for_cmd(cmd_args) -> dict[str, str]:
    env = os.environ.copy()
    joined = " ".join(str(x) for x in cmd_args)
    if (len(cmd_args) >= 2 and str(cmd_args[1]) == "run") or "/actions/" in joined:
        art_tok = env.get("ART_TOKEN", "").strip()
        if art_tok:
            env["GH_TOKEN"] = art_tok
    return env


def gh_json(args, timeout=60):
    cmd = ["gh", *args]
    out = subprocess.check_output(cmd, text=True, timeout=timeout, env=_gh_env_for_cmd(cmd))
    return json.loads(out) if out.strip() else []


def gh_paginated(endpoint: str, key: str, timeout=60):
    cmd = ["gh", "api", endpoint, "--paginate"]
    raw = subprocess.check_output(cmd, text=True, timeout=timeout, env=_gh_env_for_cmd(cmd)).strip()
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


def get_active_run_ids(repo: str, cur_run_id: int) -> tuple[set[int], bool, bool]:
    active = {cur_run_id} if cur_run_id > 0 else set()
    fallback_pub_active = False
    for status in ("in_progress", "queued", "waiting", "pending", "requested"):
        try:
            runs = gh_json(["run", "list", "--repo", repo, "--status", status, "--limit", "100", "--json", "databaseId,workflowName"])
            for r in runs:
                active.add(int(r["databaseId"]))
                wf_n = str(r.get("workflowName") or "")
                if "Publish Pending Fallback" in wf_n:
                    fallback_pub_active = True
        except Exception as exc:
            print(f"[WARN] active run lookup failed (status={status}): {exc}", flush=True)
            return active, False, True
    return active, True, fallback_pub_active


def age_hours_utc(iso_ts: str, now_utc: datetime) -> float | None:
    if not iso_ts:
        return None
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        return (now_utc - dt).total_seconds() / 3600.0
    except Exception:
        return None


def safe_delete_run(repo: str, run_id: int) -> bool:
    """Re-verify run completion & absence of unexpired release-fallback-* artifacts immediately before deletion."""
    try:
        info = gh_json(["api", f"repos/{repo}/actions/runs/{run_id}"])
        if not isinstance(info, dict) or info.get("status") != "completed":
            print(f">> [PRE-CLEAN] Skip delete run {run_id}: status is not completed", flush=True)
            return False
        run_arts = gh_paginated(f"repos/{repo}/actions/runs/{run_id}/artifacts?per_page=100", "artifacts")
        for art in run_arts:
            if not art.get("expired") and str(art.get("name") or "").startswith("release-fallback-"):
                print(
                    f">> [PRE-CLEAN] Skip delete run {run_id}: unexpired fallback artifact '{art.get('name')}'",
                    flush=True,
                )
                return False
    except Exception as exc:
        print(f">> [PRE-CLEAN] Skip delete run {run_id} (fail-closed recheck error): {exc}", flush=True)
        return False
    del_cmd = ["gh", "run", "delete", str(run_id), "--repo", repo]
    res = subprocess.run(del_cmd, capture_output=True, text=True, env=_gh_env_for_cmd(del_cmd))
    return res.returncode == 0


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
        if con in {"failure", "cancelled", "startup_failure", "timed_out"}:
            ref_ts = str(r.get("updatedAt") or r.get("createdAt") or "")
            age_h = age_hours_utc(ref_ts, now_utc)
            if age_h is None or age_h < FAILED_GRACE_HOURS:
                continue
        if safe_delete_run(repo, rid):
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


def get_superseded_workflow_run_ids(repo: str, wf_name: str, cur_run_id: int) -> set[int]:
    if not wf_name:
        return set()
    try:
        runs = gh_json(
            ["run", "list", "--repo", repo, "--workflow", wf_name, "--limit", "100",
             "--json", "databaseId,status"]
        )
    except Exception:
        return set()
    return {
        int(r["databaseId"])
        for r in runs
        if int(r["databaseId"]) != cur_run_id and r.get("status") == "completed"
    }


def _get_published_max_rid_by_prefix(repo: str) -> dict[str, int]:
    max_by_pref: dict[str, int] = {}
    try:
        rels = gh_json(["release", "list", "--repo", repo, "--limit", "200", "--json", "tagName,isDraft,isPrerelease"])
    except Exception:
        return max_by_pref
    for r in rels:
        if r.get("isDraft") or r.get("isPrerelease"):
            continue
        tag = str(r.get("tagName") or "")
        if tag in {"ota-manifest", "app-manifest", "toolchain-cache"}:
            continue
        gm = GENERATED_TAG_RE.fullmatch(tag)
        rm = RUN_ATTEMPT_IN_TAG_RE.search(tag)
        if gm and rm:
            pref = gm.group(1)
            rid = int(rm.group(1))
            if rid > max_by_pref.get(pref, 0):
                max_by_pref[pref] = rid
    return max_by_pref


def _fallback_artifact_is_superseded(aname: str, wr_id: int, max_by_pref: dict[str, int], superseded: set[int]) -> bool:
    # Name format: release-fallback-<prefix>r<run_id>-a<attempt> (never blanket-supersede unrelated targets in subset runs)
    m = re.match(r"^release-fallback-(.+)-r(\d+)-a\d+$", aname)
    if m:
        pref = m.group(1) + "-"
        art_rid = int(m.group(2))
        if max_by_pref.get(pref, 0) > art_rid:
            return True
    return False


def purge_completed_artifacts(
    repo: str,
    active_ids: set[int],
    run_cache: dict[int, bool],
    fallback_pub_active: bool = False,
    superseded_run_ids: set[int] | None = None,
) -> tuple[set[int], bool]:
    try:
        artifacts = gh_paginated(f"repos/{repo}/actions/artifacts?per_page=100", "artifacts")
    except Exception as exc:
        print(f"[WARN] artifact list failed: {exc}", flush=True)
        return set(), False

    now_utc = datetime.now(timezone.utc)
    superseded = superseded_run_ids or set()
    max_by_pref = _get_published_max_rid_by_prefix(repo)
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
        age_h = age_hours_utc(str(art.get("created_at") or ""), now_utc)
        if aname.startswith("release-fallback-"):
            is_sup = _fallback_artifact_is_superseded(aname, wf_run_id, max_by_pref, superseded)
            if not is_sup and (age_h is None or age_h < 24.0):
                protected_runs.add(wf_run_id)
                continue
        elif aname.startswith(DIAG_ARTIFACT_PREFIXES):
            if age_h is None or age_h < DIAG_ARTIFACT_GRACE_HOURS:
                protected_runs.add(wf_run_id)
                continue
        elif wf_run_id not in superseded:
            if age_h is None or age_h < ARTIFACT_GRACE_HOURS:
                protected_runs.add(wf_run_id)
                continue
        if not is_run_completed(repo, wf_run_id, run_cache):
            protected_runs.add(wf_run_id)
            continue
        del_art_cmd = ["gh", "api", "-X", "DELETE", f"repos/{repo}/actions/artifacts/{aid}"]
        res = subprocess.run(del_art_cmd, capture_output=True, text=True, env=_gh_env_for_cmd(del_art_cmd))
        if res.returncode == 0:
            deleted += 1
        else:
            protected_runs.add(wf_run_id)
    print(f">> [PRE-CLEAN] Purged {deleted} completed-run artifact(s) (protected {len(protected_runs)} run(s) with retained artifacts).", flush=True)
    return protected_runs, True


RETIRED_CACHE_PREFIXES = (
    "ccache-25-",
    "wrt-x86-64-",
    "wrt-master-qualcomm-ipq60xx-",
    "wrt-master-qualcomm-ipq807x-",
    "wrt-master-passwall-qualcomm-ipq60xx-",
    "wrt-master-passwall-qualcomm-ipq807x-",
)


def _gh_cache_delete_safe(repo: str, cid: str) -> bool:
    try:
        return subprocess.run(
            ["gh", "cache", "delete", cid, "--repo", repo],
            capture_output=True,
            timeout=45,
        ).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def purge_superseded_caches(repo: str) -> None:
    try:
        caches = gh_paginated(f"repos/{repo}/actions/caches?per_page=100", "actions_caches")
    except Exception as exc:
        print(f"[WARN] cache list failed: {exc}", flush=True)
        return

    default_ref = f"refs/heads/{os.environ.get('DEFAULT_BRANCH', 'master').strip() or 'master'}"
    caches.sort(key=lambda c: str(c.get("created_at") or ""), reverse=True)
    newest_default_v2_ts: dict[str, str] = {}
    has_default_dl = False
    for c in caches:
        ckey = str(c.get("key") or "")
        cref = str(c.get("ref") or "")
        cts = str(c.get("created_at") or "")
        if cref != default_ref:
            continue
        matched = next((p for p in ACTIVE_CACHE_PREFIXES if ckey.startswith(p)), None)
        if matched == "dl-v2-shared-":
            has_default_dl = True
        elif matched and matched.startswith("ccache-v2-") and matched not in newest_default_v2_ts:
            newest_default_v2_ts[matched] = cts

    kept = set()
    dl_default_kept = 0
    dl_other_kept = 0
    deleted = 0
    for c in caches:
        cid = str(c.get("id", ""))
        ckey = c.get("key", "")
        cref = c.get("ref", "")
        cts = str(c.get("created_at") or "")
        if not cid:
            continue
        is_obsolete_612 = ckey.startswith("wrt612-filogic-wed-25.12-mediatek-filogic-") and not (
            ckey.startswith("wrt612-filogic-wed-25.12-mediatek-filogic-mt7981-")
            or ckey.startswith("wrt612-filogic-wed-25.12-mediatek-filogic-mt7986-")
        )
        if any(ckey.startswith(rp) for rp in RETIRED_CACHE_PREFIXES) or is_obsolete_612:
            if _gh_cache_delete_safe(repo, cid):
                deleted += 1
            continue
        matched = next((p for p in ACTIVE_CACHE_PREFIXES if ckey.startswith(p)), None)
        if matched:
            if matched == "dl-v2-shared-":
                if cref == default_ref and dl_default_kept < (1 if dl_other_kept > 0 else 2):
                    dl_default_kept += 1
                    kept.add((f"dl-def-{dl_default_kept}", matched))
                    continue
                if cref != default_ref and dl_other_kept < (1 if has_default_dl else 2) and (dl_default_kept + dl_other_kept) < 2:
                    dl_other_kept += 1
                    kept.add((f"dl-oth-{dl_other_kept}", matched))
                    continue
                if _gh_cache_delete_safe(repo, cid):
                    deleted += 1
                continue
            scope_key = (cref, matched)
            def_ts = newest_default_v2_ts.get(matched, "")
            if scope_key not in kept and (cref == default_ref or not matched.startswith("ccache-v2-") or not def_ts or cts > def_ts):
                kept.add(scope_key)
            elif _gh_cache_delete_safe(repo, cid):
                deleted += 1
    print(f">> [PRE-CLEAN] Purged {deleted} stale/superseded cache(s); kept {len(kept)} active cache(s).", flush=True)


RUN_ATTEMPT_IN_TAG_RE = re.compile(r"-r(\d+)(?:-a(\d+))?$")


def release_rank(rel: dict) -> tuple[int, int, str]:
    m = RUN_ATTEMPT_IN_TAG_RE.search(str(rel.get("tagName") or ""))
    return (
        int(m.group(1)) if m else 0,
        int(m.group(2)) if (m and m.group(2)) else 0,
        str(rel.get("publishedAt") or ""),
    )


def purge_old_published_for_tag(repo: str, new_tag: str, keep_releases: int = 2) -> None:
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
    candidates.sort(key=release_rank, reverse=True)
    new_rel = next((r for r in candidates if r["tagName"] == new_tag), None)
    if not new_rel:
        print(f">> [POST-PUBLISH] Newly published tag '{new_tag}' not yet visible in listing; skipping prune (fail-closed).", flush=True)
        return
    new_rank = release_rank(new_rel)

    keep = {new_tag}
    for r in candidates:
        if len(keep) >= max(1, keep_releases):
            break
        keep.add(r["tagName"])

    active_ids, active_ok, _ = get_active_run_ids(repo, 0)
    if not active_ok:
        print(f">> [POST-PUBLISH] Skipping superseded release prune for '{group_prefix}' (fail-closed: active run lookup failed).", flush=True)
        return
    now_utc = datetime.now(timezone.utc)

    deleted = 0
    for r in candidates:
        tag = r["tagName"]
        if tag in keep:
            continue
        if release_rank(r) >= new_rank:
            continue
        rm = RUN_ATTEMPT_IN_TAG_RE.search(tag)
        if not rm:
            print(f">> [POST-PUBLISH] Keeping release {tag} (missing producer run ID in tag).", flush=True)
            continue
        if int(rm.group(1)) in active_ids:
            print(f">> [POST-PUBLISH] Keeping release {tag} (producing run {rm.group(1)} still active / awaiting audit).", flush=True)
            continue
        prod_res = subprocess.run(
            ["gh", "api", f"repos/{repo}/actions/runs/{rm.group(1)}", "--jq", ".status"],
            capture_output=True, text=True, timeout=30,
        )
        prod_st = (prod_res.stdout or "").strip()
        if prod_res.returncode == 0:
            if prod_st != "completed":
                print(f">> [POST-PUBLISH] Keeping release {tag} (producer run {rm.group(1)} status={prod_st!r} != 'completed').", flush=True)
                continue
        elif "HTTP 404" not in (prod_res.stderr or ""):
            print(f">> [POST-PUBLISH] Keeping release {tag} (fail-closed: producer run {rm.group(1)} lookup failed).", flush=True)
            continue
        # Immediate prune on superseded published releases ("build mới là xóa cái củ")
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
        active_ids, active_ok, fallback_pub_active = get_active_run_ids(repo, cur_run_id)
        run_cache: dict[int, bool] = {}
        if active_ok:
            superseded_ids = get_superseded_workflow_run_ids(repo, wf_name, cur_run_id)
            protected_runs, art_ok = purge_completed_artifacts(
                repo, active_ids, run_cache, fallback_pub_active=fallback_pub_active, superseded_run_ids=superseded_ids
            )
            if art_ok:
                # Draft deletion is coordinated exclusively by Auto-Clean.yml under the shared duydoan-release-mutation lock
                purge_old_workflow_runs(repo, wf_name, cur_run_id, keep_success=1, protected_run_ids=protected_runs)
            else:
                print(">> [PRE-CLEAN] Skipping run purge (fail-closed: artifact lookup failed).", flush=True)
        else:
            print(">> [PRE-CLEAN] Skipping run/artifact/draft purge (fail-closed: active run lookup failed).", flush=True)
        purge_superseded_caches(repo)
        return 0

    tag = (args.tag or os.environ.get("RELEASE_TAG") or "").strip()
    keep = int(os.environ.get("KEEP_RELEASES", "2"))
    if tag:
        purge_old_published_for_tag(repo, tag, keep_releases=keep)
    cur_run_id = int(os.environ.get("CUR_RUN_ID") or os.environ.get("GITHUB_RUN_ID") or "0")
    wf_name = (os.environ.get("WF_NAME") or os.environ.get("GITHUB_WORKFLOW") or "").strip()
    if wf_name:
        active_ids, active_ok, fallback_pub_active = get_active_run_ids(repo, cur_run_id)
        if active_ok:
            run_cache: dict[int, bool] = {}
            superseded_ids = get_superseded_workflow_run_ids(repo, wf_name, cur_run_id)
            protected_runs, art_ok = purge_completed_artifacts(
                repo, active_ids, run_cache, fallback_pub_active=fallback_pub_active, superseded_run_ids=superseded_ids
            )
            if art_ok:
                # Keep 1 completed success run alongside in-progress cur_run_id (total 2, matching Auto-Clean.yml and protecting subset runs)
                purge_old_workflow_runs(repo, wf_name, cur_run_id, keep_success=1, protected_run_ids=protected_runs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
