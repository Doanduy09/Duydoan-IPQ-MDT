import hashlib
import itertools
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

    def test_exhaustive_module_matrix(self):
        mods = m.DOANDUY_OPTIONAL_MODULES
        checked = 0
        # 128 doanduy cases: "all" + 127 proper subsets
        dm_specs = ["all"] + [
            ",".join(sub) if sub else "mesh"
            for r in range(len(mods))
            for sub in itertools.combinations(mods, r)
        ]
        self.assertEqual(len(dm_specs), 128)
        for spec in dm_specs:
            p = choose(manager="doanduy", modules=spec)
            req, rban, hban = m.overlay(p)
            self.assertFalse(req & (rban | hban), f"doanduy conflict for {spec}")
            if spec == "all":
                self.assertIn(m.DM, req)
            else:
                want_wwan = bool(set(p["modules"]) & m.DOANDUY_WWAN_MODULES)
                self.assertEqual(m.DM_COMMON in req, want_wwan, f"DM_COMMON req mismatch for {spec}")
                self.assertEqual(m.DM_COMMON in hban, not want_wwan, f"DM_COMMON hban mismatch for {spec}")
            cfg = {f"CONFIG_PACKAGE_{pkg}=y" for pkg in req}
            m.verify_configured(p, cfg, req, rban, hban)
            checked += 1

        # 64 proto=mbim x non-dialer module subsets
        non_dialer = [x for x in mods if x != "dialer"]
        proto_specs = [
            ",".join(sub) if sub else "mesh"
            for r in range(len(non_dialer) + 1)
            for sub in itertools.combinations(non_dialer, r)
        ]
        self.assertEqual(len(proto_specs), 64)
        for spec in proto_specs:
            p = choose(manager="proto", protos="mbim", modules=spec)
            req, rban, hban = m.overlay(p)
            self.assertFalse(req & (rban | hban), f"proto conflict for {spec}")
            want_wwan = bool(set(p["modules"]) & m.DOANDUY_WWAN_MODULES)
            self.assertEqual(m.DM_COMMON in req, want_wwan, f"proto DM_COMMON req mismatch for {spec}")
            self.assertEqual(m.DM_COMMON in hban, not want_wwan, f"proto DM_COMMON hban mismatch for {spec}")
            self.assertEqual("atinout" in req, "rf" in p["modules"] or "sms" in p["modules"])
            self.assertEqual("sms-tool" in req, "sms" in p["modules"])
            cfg = {f"CONFIG_PACKAGE_{pkg}=y" for pkg in req}
            m.verify_configured(p, cfg, req, rban, hban)
            checked += 1

        # 16 none x non-WWAN module subsets
        non_wwan = [x for x in mods if x not in m.DOANDUY_WWAN_MODULES]
        none_specs = [
            ",".join(sub) if sub else "mesh"
            for r in range(len(non_wwan) + 1)
            for sub in itertools.combinations(non_wwan, r)
        ]
        self.assertEqual(len(none_specs), 16)
        for spec in none_specs:
            p = choose(manager="none", modules=spec)
            req, rban, hban = m.overlay(p)
            self.assertFalse(req & (rban | hban), f"none conflict for {spec}")
            self.assertIn(m.DM_COMMON, hban)
            self.assertNotIn(m.DM_COMMON, req)
            cfg = {f"CONFIG_PACKAGE_{pkg}=y" for pkg in req}
            m.verify_configured(p, cfg, req, rban, hban)
            checked += 1

        self.assertEqual(checked, 208)

        # Negative verify_configured checks
        p_dm_mod = choose(manager="doanduy", modules="mesh")
        req, rban, hban = m.overlay(p_dm_mod)
        with self.assertRaises(ValueError):
            m.verify_configured(p_dm_mod, {f"CONFIG_PACKAGE_{pkg}=y" for pkg in req | {m.DM}}, req, rban, hban)
        p_none = choose(manager="none", modules="mesh")
        req_n, rban_n, hban_n = m.overlay(p_none)
        with self.assertRaises(ValueError):
            m.verify_configured(p_none, {f"CONFIG_PACKAGE_{pkg}=y" for pkg in req_n | {m.DM_COMMON}}, req_n, rban_n, hban_n)

    def test_extra_packages_and_doanduy_mesh_strips_wwan(self):
        p_mesh = choose(manager="doanduy", modules="mesh")
        req, rban, hban = m.overlay(p_mesh)
        for bad in ("uqmi", "umbim", "atinout", "sms-tool", "kmod-wwan", "kmod-usb-net-qmi-wwan", m.DM_COMMON):
            self.assertIn(bad, hban, f"expected {bad} hard-excluded on doanduy mesh-only")
            self.assertNotIn(bad, req)
        # Non-dialer SMS+ATI (RF) in both doanduy and proto(ncm) modes keep all AT/SMS/modeswitch/serial kmods
        for mgr, pr in (("doanduy", ""), ("proto", "ncm")):
            p_nd = choose(manager=mgr, protos=pr, modules="mesh,sms,rf")
            req_nd, rban_nd, hban_nd = m.overlay(p_nd)
            self.assertFalse(req_nd & (rban_nd | hban_nd))
            for must in (m.DM_COMMON, "luci-app-doanduy-sms", "luci-app-doanduy-rf", "atinout", "sms-tool", "usb-modeswitch", "kmod-usb-serial-option", "kmod-usb-serial-wwan", "kmod-usb-acm"):
                self.assertIn(must, req_nd, f"missing {must} for {mgr}/{pr} mesh,sms,rf")
            self.assertNotIn("luci-app-doanduy-dialer", req_nd)
            self.assertIn("luci-app-doanduy-dialer", hban_nd)
        p_pkg = m.plan("filogic", "asus_tuf-ax6000", "none", modules="mesh", packages="luci-app-sqm,luci-app-wolplus")
        req_p, rban_p, hban_p = m.overlay(p_pkg)
        self.assertIn("luci-app-sqm", req_p)
        self.assertIn("luci-app-wolplus", req_p)
        with self.assertRaises(ValueError):
            m.overlay(m.plan("filogic", "asus_tuf-ax6000", "none", modules="mesh", packages="uqmi"))
        with self.assertRaises(ValueError):
            m.plan("filogic", "asus_tuf-ax6000", "none", modules="mesh", packages="bad;pkg")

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
