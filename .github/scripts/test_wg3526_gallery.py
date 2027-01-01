import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "target/linux/ramips/image/compact-wg3526-gallery.py"


class GalleryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.gallery = self.root / "www/luci-static/resources/doanduy/routers"
        self.gallery.mkdir(parents=True)
        self.manifest = self.gallery / "manifest.json"

    def compact(self):
        return subprocess.run([sys.executable, SCRIPT, self.root], capture_output=True)

    def test_only_optional_art_is_removed(self):
        ids = ["mobile", "zbtlink_zbt_wg3526_16m", "other"]
        devices = [{"id": name, "asset": name + ".json"} for name in ids]
        for entry in devices:
            (self.gallery / entry["asset"]).write_text("{}")
        (self.gallery / "unrelated.json").touch()
        self.manifest.write_text(json.dumps({"devices": devices, "count": 3,
                                             "fallbacks": {"mobile5g": "mobile"}}))
        for _ in range(2):
            result = self.compact()
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(self.manifest.read_text())
            self.assertEqual(data["devices"], devices[:2])
            self.assertEqual(data["count"], 2)
            self.assertEqual(data["fallbacks"], {"mobile5g": "mobile"})
            self.assertEqual({p.name for p in self.gallery.iterdir()}, {
                "manifest.json", "mobile.json", "zbtlink_zbt_wg3526_16m.json", "unrelated.json"})

    def test_old_modem_without_gallery(self):
        self.assertEqual(self.compact().returncode, 0)
        self.assertFalse(self.manifest.exists())

    def test_reject_escaping_asset_before_deletion(self):
        outside = self.gallery.parent / "other.json"
        outside.touch()
        self.manifest.write_text(json.dumps({"fallbacks": {"mesh": "mesh"}, "devices": [
            {"id": "mesh", "asset": "mesh.json"}, {"id": "other", "asset": "../other.json"}]}))
        (self.gallery / "mesh.json").touch()
        self.assertNotEqual(self.compact().returncode, 0)
        self.assertTrue(outside.exists())
