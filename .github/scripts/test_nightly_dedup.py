"""Unit tests for nightly-orchestrator.yml Phase 0 dedup_gate."""
import datetime
import json
import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

WF = Path(__file__).resolve().parents[1] / "workflows/nightly-orchestrator.yml"
SRC = WF.read_text(encoding="utf-8")


def run_dedup(runs, self_id=200, ev="schedule", p2_ok=True):
    s = SRC.index("python3 - << 'PYDEDUP'")
    body = textwrap.dedent(SRC[SRC.index("\n", s) + 1 : SRC.index("\n          PYDEDUP")])
    with tempfile.NamedTemporaryFile("w+", delete=False, encoding="utf-8") as tf:
        out_path = tf.name
    try:
        orig_co = subprocess.check_output
        def fake_co(cmd, **kw):
            if "list" in cmd:
                return json.dumps(runs)
            return json.dumps({"jobs": [{"name": "Phase 2: build", "conclusion": "success" if p2_ok else "failure"}]})
        subprocess.check_output = fake_co
        old_env = dict(os.environ)
        os.environ.update({"EV_NAME": ev, "REPO": "test/repo", "SELF_RUN_ID": str(self_id), "GITHUB_OUTPUT": out_path})
        try:
            exec(compile(body, "PYDEDUP", "exec"), {})
        except SystemExit:
            pass
        finally:
            subprocess.check_output = orig_co
            os.environ.clear()
            os.environ.update(old_env)
        return Path(out_path).read_text(encoding="utf-8").strip()
    finally:
        if os.path.exists(out_path):
            os.unlink(out_path)


def make_run(rid, event, status, conclusion="", title="SMART", age_h=2):
    dt = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=age_h)
    return {"databaseId": rid, "event": event, "status": status, "conclusion": conclusion, "displayTitle": title, "createdAt": dt.isoformat()}


class TestDedupGate(unittest.TestCase):
    def test_active_manual_blocks_schedule(self):
        self.assertEqual(run_dedup([make_run(100, "workflow_dispatch", "in_progress")]), "should_run=false")

    def test_active_dry_run_allows_schedule(self):
        self.assertEqual(run_dedup([make_run(100, "workflow_dispatch", "in_progress", title="Nightly (DRY-RUN)")]), "should_run=true")

    def test_completed_manual_does_not_skip_nightly(self):
        self.assertEqual(run_dedup([make_run(100, "workflow_dispatch", "completed", "success")]), "should_run=true")

    def test_completed_schedule_p2_ok_blocks_duplicate(self):
        self.assertEqual(run_dedup([make_run(100, "schedule", "completed", "success")], p2_ok=True), "should_run=false")

    def test_active_schedule_lower_id_wins(self):
        self.assertEqual(run_dedup([make_run(100, "schedule", "in_progress")], self_id=200), "should_run=false")
        self.assertEqual(run_dedup([make_run(300, "schedule", "in_progress")], self_id=200), "should_run=true")


if __name__ == "__main__":
    unittest.main()
