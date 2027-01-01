import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

import modem_source as m


def choose(target="ipq807x", profile="xiaomi_ax3600", manager="doanduy",
           protos="", driver="auto", pw="false", mode="defconfig_only"):
    return m.plan(target=target, profile=profile, manager=manager,
                  protos=protos, driver=driver, passwall=pw, mode=mode)


def cfg_lines(installed, modular=()):
    return ({f"CONFIG_PACKAGE_{x}=y" for x in installed}
            | {f"CONFIG_PACKAGE_{x}=m" for x in modular})


class ModemTests(unittest.TestCase):
    def test_modes(self):
        branches = set()
        for target in m.SEEDS:
            for manager in ["doanduy", "none"]:
                p = choose(target, manager=manager)
                branches.add(p["branch"])
                if p["branch"] == "master":
                    branches.add(choose(target, pw="true")["branch"])
                req, rexc, hexc = m.overlay(p)
                self.assertFalse(req & (rexc | hexc))
                self.assertEqual(m.DM in req, manager == "doanduy")
                self.assertTrue(m.BASE_LEGACY_CONFLICTS <= hexc)
                self.assertTrue(m.ALT_MODEM_CONFLICTS <= rexc)
                if manager == "doanduy":
                    self.assertFalse(m.ALT_MODEM_CONFLICTS & hexc)
                else:
                    self.assertTrue(m.WWAN_NONE_HARD_EXCLUDE <= hexc)
                    self.assertTrue(m.WWAN_NONE_HARD_EXCLUDE <= rexc)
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
        names = m.packages(p)[0]
        with self.assertRaises(ValueError):
            self._collect_manifest(p, names | {m.DM})
        self._collect_manifest(p, names)

    def _collect_manifest(self, p, manifest_pkgs):
        with tempfile.TemporaryDirectory() as tmp:
            old = os.getcwd()
            folder = Path(tmp)/"source"
            folder.mkdir()
            os.chdir(folder)
            try:
                root = Path("bin/targets").joinpath(*p["board"].split("_", 1))
                root.mkdir(parents=True)
                (root/"fw.bin").write_bytes(b"test")
                image = dict(name="fw.bin", type="sysupgrade", sha256=hashlib.sha256(b"test").hexdigest())
                (root/"profiles.json").write_text(json.dumps({"profiles": {p["profile"]: {"images": [image]}}}))
                (root/"fw.manifest").write_text("\n".join(sorted(manifest_pkgs))+"\n")
                m.collect(p)
                self.assertTrue(Path("../result/SHA256SUMS").is_file())
            finally:
                os.chdir(old)

    def test_proto_jdcloud_mixed_xmm_chat(self):
        p = choose("ipq60xx", "jdcloud_re-cs-02", manager="proto", protos="mbim,modemmanager,xmm")
        self.assertEqual(p["protos"], ["mbim", "modemmanager", "xmm"])
        req, rexc, hexc = m.overlay(p)
        m.verify_configured(p, cfg_lines(req | {"chat"}), req, rexc, hexc)
        self._collect_manifest(p, req | {"chat"})
        self.assertIn("comgt", req)
        self.assertIn("chat", req)
        self.assertNotIn("chat", rexc | hexc)

    def test_proto_comgt_requires_chat_positive(self):
        for protos in ("xmm", "ncm", "3g", "mbim,ncm", "xmm,qmi", "all"):
            p = choose("ipq60xx", "jdcloud_re-cs-02", manager="proto", protos=protos)
            req, rexc, hexc = m.overlay(p)
            self.assertTrue({"comgt", "chat"} <= req, protos)
            self.assertFalse({"comgt", "chat"} & (rexc | hexc), protos)
            m.verify_configured(p, cfg_lines(req), req, rexc, hexc)
            self._collect_manifest(p, req)
        p_usb = choose("mt7621", "xiaomi_mi-router-4a-gigabit", manager="proto", protos="ncm,xmm")
        req_u, rexc_u, hexc_u = m.overlay(p_usb)
        self.assertTrue({"comgt", "chat"} <= req_u)
        self.assertNotIn("kmod-wwan", req_u)
        m.verify_configured(p_usb, cfg_lines(req_u), req_u, rexc_u, hexc_u)
        self._collect_manifest(p_usb, req_u)

    def test_proto_comgt_negative_missing_or_modular_chat(self):
        for protos in ("xmm", "ncm", "mbim,modemmanager,xmm", "mbim,ncm", "3g"):
            p = choose("ipq60xx", "jdcloud_re-cs-02", manager="proto", protos=protos)
            req, rexc, hexc = m.overlay(p)
            with self.assertRaises(ValueError, msg=protos):
                m.verify_configured(p, cfg_lines(req - {"chat"}), req, rexc, hexc)
            with self.assertRaises(ValueError, msg=protos):
                m.verify_configured(p, cfg_lines(req - {"chat"}, modular={"chat"}), req, rexc, hexc)
            with self.assertRaises(ValueError, msg=protos):
                self._collect_manifest(p, req - {"chat"})

    def test_non_comgt_exclusions_and_gates_intact(self):
        for protos in ("mbim", "modemmanager", "qmi", "mbim,modemmanager", "mbim,modemmanager,qmi"):
            p = choose("ipq60xx", "jdcloud_re-cs-02", manager="proto", protos=protos)
            req, rexc, hexc = m.overlay(p)
            self.assertFalse({"comgt", "chat"} & req, protos)
            self.assertTrue({"comgt", "chat"} <= rexc, protos)
            self.assertTrue(((m.ALL_LUCI_PROTOS - req) | {m.DM, "luci-i18n-doanduy-modem-vi"}) <= hexc, protos)
            m.verify_configured(p, cfg_lines(req), req, rexc, hexc)
            self._collect_manifest(p, req)
            with self.assertRaises(ValueError, msg=protos):
                m.verify_configured(p, cfg_lines(req | {"chat"}), req, rexc, hexc)
            with self.assertRaises(ValueError, msg=protos):
                self._collect_manifest(p, req | {"chat"})
            with self.assertRaises(ValueError, msg=protos):
                m.verify_configured(p, cfg_lines(req, modular={"luci-proto-xmm"}), req, rexc, hexc)
            with self.assertRaises(ValueError, msg=protos):
                m.verify_configured(p, cfg_lines(req, modular={m.DM}), req, rexc, hexc)
        p_none = choose("ipq60xx", "jdcloud_re-cs-02", manager="none")
        req_n, rexc_n, hexc_n = m.overlay(p_none)
        m.verify_configured(p_none, cfg_lines(req_n), req_n, rexc_n, hexc_n)
        with self.assertRaises(ValueError):
            m.verify_configured(p_none, cfg_lines(req_n, modular={"chat"}), req_n, rexc_n, hexc_n)
        p_dd = choose("ipq60xx", "jdcloud_re-cs-02", manager="doanduy")
        req_d, rexc_d, hexc_d = m.overlay(p_dd)
        m.verify_configured(p_dd, cfg_lines(req_d, modular=m.ALT_MODEM_CONFLICTS), req_d, rexc_d, hexc_d)
        with self.assertRaises(ValueError):
            m.verify_configured(p_dd, cfg_lines(req_d | {"xmm-modem"}), req_d, rexc_d, hexc_d)
        with self.assertRaises(ValueError):
            m.verify_configured(p_dd, cfg_lines(req_d, modular={"qmodem"}), req_d, rexc_d, hexc_d)


if __name__ == "__main__":
    unittest.main()
