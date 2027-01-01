import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

import modem_source as m


def choose(target="ipq807x", profile="xiaomi_ax3600", manager="doanduy",
           protos="", driver="auto", pw="false", mode="defconfig_only", modules="all"):
    return m.plan(
        target=target,
        profile=profile,
        manager=manager,
        protos=protos,
        driver=driver,
        passwall=pw,
        mode=mode,
        modules=modules,
    )


class ModemTests(unittest.TestCase):
    def test_modes(self):
        branches = set()
        for target in m.SEEDS:
            for manager in ["doanduy", "none"]:
                p = choose(target, manager=manager)
                branches.add(p["branch"])
                if p["branch"] == "master":
                    branches.add(choose(target, pw="true")["branch"])
                req, rban, hban = m.overlay(p)
                ban = rban | hban
                self.assertFalse(req & ban)
                self.assertEqual(m.DM in req, manager == "doanduy")
                self.assertTrue(m.BASE_LEGACY_CONFLICTS <= ban)
        self.assertEqual(branches, set(m.REVISIONS))

    def test_modules_validation(self):
        p_full = choose(manager="doanduy", modules="all")
        self.assertEqual(p_full["modules"], "all")
        p_mesh = choose(manager="none", modules="mesh")
        self.assertEqual(p_mesh["modules"], ())
        p_proto = choose(manager="proto", protos="modemmanager", modules="all")
        self.assertNotIn("dialer", p_proto["modules"])
        self.assertIn("sms", p_proto["modules"])
        p_none = choose(manager="none", modules="all")
        self.assertNotIn("dialer", p_none["modules"])
        self.assertNotIn("sms", p_none["modules"])
        self.assertIn("mwan", p_none["modules"])
        req_dm_mesh, _, hban_dm_mesh = m.overlay(choose(manager="doanduy", modules="mesh"))
        self.assertIn(m.DM_MESH, req_dm_mesh)
        self.assertIn(m.DM, hban_dm_mesh)
        req_pm, _, hban_pm = m.overlay(choose(manager="proto", protos="mbim", modules="mesh,mwan"))
        self.assertIn(m.DM_MESH, req_pm)
        self.assertIn("luci-app-doanduy-mwan", req_pm)
        self.assertIn("luci-app-doanduy-dialer", hban_pm)
        req_nm, _, hban_nm = m.overlay(choose(manager="none", modules="mesh"))
        self.assertIn(m.DM_MESH, req_nm)
        self.assertIn("luci-app-doanduy-sms", hban_nm)
        for bad in [
            dict(manager="proto", protos="modemmanager", modules="dialer"),
            dict(manager="none", modules="sms"),
            dict(manager="none", modules="rf"),
            dict(manager="none", modules="dialer"),
            dict(manager="doanduy", modules="unknown_mod"),
        ]:
            with self.assertRaises(ValueError):
                choose(**bad)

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
            folder = Path(tmp) / "source"
            folder.mkdir()
            os.chdir(folder)
            try:
                root = Path("bin/targets/qualcommax/ipq807x")
                root.mkdir(parents=True)
                (root / "fw.bin").write_bytes(b"test")
                image = dict(name="fw.bin", type="sysupgrade", sha256=hashlib.sha256(b"test").hexdigest())
                (root / "profiles.json").write_text(json.dumps({"profiles": {p["profile"]: {"images": [image]}}}))
                manifest = root / "fw.manifest"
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
