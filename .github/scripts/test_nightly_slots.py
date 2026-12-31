"""Replay the nightly controller against synthetic GitHub Actions snapshots."""
from pathlib import Path
from textwrap import dedent
import unittest

workflow = Path(__file__).resolve().parents[1] / "workflows/nightly-orchestrator.yml"
source = workflow.read_text(encoding="utf-8")


def section(start, end):
    offset = source.index("          " + start)
    return dedent(source[offset:source.index("          " + end, offset)])


class Slots(unittest.TestCase):
    def count(self, jobs, queued=(), running=(), tracked=None, fail=None):
        def pages(url, key):
            state = url.split("status=")[1].split("&")[0]
            if state == fail:
                return None
            return [{"id": i, "path": ".github/workflows/build-master.yml@master"}
                    for i in (queued if state == "queued" else running)]

        env = dict(REPO="test", SELF_RUN_ID=99, SELF_WORKFLOW_ID=0,
                   gh_paginated_list=pages, gh_api_json=lambda url: {"status": "in_progress"},
                   gh_paginated_jobs=lambda i: [{"status": s} for s in jobs[i]])
        exec(section("FULL_QUEUE =", "EXPECTED_RELEASE_GROUPS ="), env)
        exec(section("def is_self_orchestrator_run", "def is_non_firmware_path"), env)
        return env["count_effective_child_jobs"](tracked or {})

    def test_capacity(self):
        jobs = {1: ["in_progress"] * 13, 2: ["queued"] * 4}
        self.assertEqual(self.count(jobs, [2], [1, 99]), (0, 17, 0))

    def test_plan_and_expansion(self):
        for jobs, cost in [([], 6), (["in_progress"], 6), (["completed", "queued"], 1)]:
            self.assertEqual(self.count({1: jobs}, [1], [1]), (0, cost, 0))

    def test_tracked_cost_wins(self):
        self.assertEqual(self.count({1: []}, [1], [1], {1: 4}), (1, 4, 0))

    def test_blocked(self):
        self.assertEqual(self.count({1: ["pending"], 2: ["waiting"]}, [1, 2]), (0, 0, 0))

    def test_api_failure(self):
        for state in ("queued", "in_progress"):
            self.assertEqual(self.count({}, tracked={1: 4}, fail=state), (1, 99, 1))


if __name__ == "__main__":
    unittest.main()
