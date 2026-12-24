import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import modem_source as m


def choose(target="ipq807x", profile="xiaomi_ax3600", manager="qmodem",
           driver="auto", pw="false", mode="defconfig_only"):
    return m.plan(target, profile, manager, driver, pw, mode)


class ModemTests(unittest.TestCase):
    def test_modes(self):
        branches = set()
        for target in m.SEEDS:
            for manager in ["doanduy", "none", "qmodem"]:
                p = choose(target, manager=manager)
                branches.add(p["branch"])
                if p["branch"] == "master":
                    branches.add(choose(target, pw="true")["branch"])
                req, ban = m.overlay(p)
                self.assertFalse(req & ban)
                self.assertEqual(m.DM in req, manager == "doanduy")
                self.assertEqual(m.NEXT <= req, manager == "qmodem")
                self.assertEqual(m.NSS <= req, manager == "qmodem" and target == "ipq807x")
        self.assertEqual(branches, set(m.REVISIONS))

    def test_invalid(self):
        for args in [dict(profile="../x"), dict(profile="-f"), dict(profile="foo;id"),
                     dict(target="x"), dict(manager="both"), dict(mode="publish"),
                     dict(manager="none", driver="generic"), dict(pw="true")]:
            with self.assertRaises(ValueError):
                choose(**args)
        for target in set(m.SEEDS)-{"ipq807x"}:
            with self.assertRaises(ValueError):
                choose(target, driver="nss")

    def test_driver(self):
        self.assertEqual(choose("ipq60xx", "jdcloud_re-cs-02")["driver"], "vendor-usb")
        self.assertEqual(choose("ipq60xx", "other")["driver"], "generic")
        req, ban = m.overlay(choose("ipq60xx", "jdcloud_re-cs-02"))
        self.assertIn("kmod-qmi_wwan_q", req)
        self.assertIn("qmodem_INCLUDE_ADD_PCI_SUPPORT", ban)
        self.assertTrue(m.NSS <= ban)

    def test_ecm(self):
        with tempfile.TemporaryDirectory() as temp, patch("modem_source.Path", return_value=Path(temp)/"Makefile"):
            f = Path(temp)/"Makefile"
            f.write_text("ifneq ($(CONFIG_PACKAGE_kmod-qmi_wwan_q),)\nECM_MAKE_OPTS+=ECM_INTERFACE_RAWIP_ENABLE=n\nendif\n")
            m.patch_ecm()
            self.assertIn("CONFIG_PACKAGE_kmod-qmi_wwan_q_nss", f.read_text())
            with self.assertRaises(ValueError):
                m.patch_ecm()

    def test_artifact(self):
        p = choose()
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
