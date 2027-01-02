import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

import modem_source as m


def choose(target="ipq807x", profile="xiaomi_ax3600", manager="doanduy",
           driver="auto", pw="false", mode="defconfig_only"):
    return m.plan(target=target, profile=profile, manager=manager,
                  driver=driver, passwall=pw, mode=mode)


class ModemTests(unittest.TestCase):
    def test_modes(self):
        branches = set()
        for target in m.SEEDS:
            for manager in ["doanduy", "none"]:
                p = choose(target, manager=manager)
                branches.add(p["branch"])
                if p["branch"] == "master":
                    branches.add(choose(target, pw="true")["branch"])
                req, rootfs_excluded, hard_excluded = m.overlay(p)
                ban = rootfs_excluded | hard_excluded
                self.assertFalse(req & ban)
                self.assertEqual(m.DM in req, manager == "doanduy")
                self.assertTrue(m.BASE_LEGACY_CONFLICTS <= hard_excluded)
        self.assertEqual(branches, set(m.REVISIONS))

    def test_invalid(self):
        for args in [dict(profile="../x"), dict(profile="-f"), dict(profile="foo;id"),
                     dict(target="x"), dict(manager="qmodem"), dict(manager="both"),
                     dict(mode="publish"), dict(driver="nss"), dict(driver="generic"),
                     dict(pw="true")]:
            with self.assertRaises(ValueError):
                choose(**args)

    def test_artifact(self):
        p = choose(manager="none")
        with tempfile.TemporaryDirectory() as tmp:
            old = os.getcwd()
            folder = Path(tmp)/"source"
            folder.mkdir()
            os.chdir(folder)
            try:
                root = Path("bin/targets/qualcommax/ipq807x")
                root.mkdir(parents=True)
                (root/"fw.bin").write_bytes(b"test")
                image = dict(name="fw.bin", type="sysupgrade", sha256=hashlib.sha256(b"test").hexdigest())
                (root/"profiles.json").write_text(json.dumps({"profiles": {p["profile"]: {"images":[image]}}}))
                manifest = root/"fw.manifest"
                names = m.packages(p)[0]
                manifest.write_text("\n".join(names | {m.DM}))
                with self.assertRaises(ValueError):
                    m.collect(p)
                manifest.write_text("\n".join(names))
                m.collect(p)
                self.assertTrue(Path("../result/SHA256SUMS").is_file())
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
