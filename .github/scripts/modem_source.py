"""Single-device MDT experiments. Production feeds and release gates are untouched."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

# Pinned because branch-specific package selections and feed locks change together.
REVISIONS = {
    "master": "876d8c76098b312117880457c1c125b0b8ea1701",
    "master-passwall": "1f71ce96edf175ef2cfbffdd88faa1c7c96f16a3",
    "qualcomm-nss-25.12": "53de67e2554bb351fff736a6547750e40f2d7549",
    "filogic-wed-25.12": "226180b93dff45df2e7991aac24ecc9500b268b7",
    "qualcommbe-wifi7": "5a89f88e7359c48d2becfc0f20c46fe8592e08eb",
    "rockchip": "79e1faa2825845e278c392d7bb72b46db447482a",
    "zte-zwrt": "c8872cb82e0e5a8b3213e39acf3dd7c279c03b39",
}
SEEDS = {
    "ipq807x": ("qualcomm-nss-25.12", "qualcomm_ipq807x_nss", "qualcommax_ipq807x"),
    "ipq60xx": ("qualcomm-nss-25.12", "qualcomm_ipq60xx_nss", "qualcommax_ipq60xx"),
    "mt7981": ("filogic-wed-25.12", "mediatek_filogic_mt7981_wed", "mediatek_filogic"),
    "mt7986": ("filogic-wed-25.12", "mediatek_filogic_mt7986_wed", "mediatek_filogic"),
    "mt7987": ("filogic-wed-25.12", "mediatek_filogic_mt7987_hnat", "mediatek_filogic"),
    "ipq53xx": ("qualcommbe-wifi7", "qualcommbe_ipq53xx_all", "qualcommbe_ipq53xx"),
    "ipq95xx": ("qualcommbe-wifi7", "qualcommbe_ipq95xx_all", "qualcommbe_ipq95xx"),
    "armv8": ("rockchip", "rockchip_armv8_all", "rockchip_armv8"),
    "en7523": ("master", "airoha_en7523", "airoha_en7523"),
    "zx279133": ("zte-zwrt", "zte_zx279133_all", "zte_zx279133"),
    "zx279132": ("zte-zwrt", "zte_zx279132_all", "zte_zx279132"),
    "filogic": ("master", "mediatek_filogic_all", "mediatek_filogic"),
    "mt7622": ("master", "mediatek_mt7622", "mediatek_mt7622"),
    "ipq50xx": ("master", "qualcommax_ipq50xx", "qualcommax_ipq50xx"),
    "ipq40xx": ("master", "ipq40xx_generic", "ipq40xx_generic"),
    "mt7621": ("master", "ramips_mt7621", "ramips_mt7621"),
    "x86": ("master", "x86_64", "x86_64"),
}
DM = "luci-app-doanduy-modem"
DM_MESH = "luci-app-doanduy-mesh"
DM_COMMON = "doanduy-modem-common"
DOANDUY_OPTIONAL_MODULES = ("mwan", "dialer", "sms", "rf", "adshield", "smarthome", "sentinel")
DOANDUY_WWAN_MODULES = frozenset(("dialer", "sms", "rf"))
BASE_LEGACY_CONFLICTS = {"luci-app-qmodem", "qmodem", "luci-app-qmodem-next", "modem_scan", "ubus-at-daemon"}
ALT_MODEM_CONFLICTS = {"modemmanager", "luci-proto-modemmanager", "xmm-modem", "luci-proto-xmm"}
ALL_LUCI_PROTOS = frozenset((
    "luci-proto-qmi", "luci-proto-mbim", "luci-proto-ncm",
    "luci-proto-3g", "luci-proto-modemmanager", "luci-proto-xmm",
))
ALL_CELLULAR_FRONTENDS = frozenset((
    DM, "luci-i18n-doanduy-modem-vi",
    "uqmi", "umbim", "atinout", "sms-tool", "picocom",
    "comgt", "comgt-ncm", "comgt-directip", "chat", "wwan",
    "adb", "adb-enablemodem", "modemmanager", "xmm-modem",
)) | ALL_LUCI_PROTOS
MODEM_PROTO_NAMES = ("3g", "mbim", "modemmanager", "ncm", "qmi", "xmm")
MODEM_PROTO_PACKAGES = {
    "mbim": ("umbim", "luci-proto-mbim", "wwan", "usb-modeswitch", "kmod-usb-net-cdc-mbim", "kmod-usb-wdm", "kmod-usb-serial-option", "kmod-usb-serial-wwan"),
    "modemmanager": ("modemmanager", "luci-proto-modemmanager", "usb-modeswitch", "kmod-usb-net-qmi-wwan", "kmod-usb-net-cdc-mbim", "kmod-usb-net-cdc-ncm", "kmod-usb-wdm", "kmod-usb-acm", "kmod-usb-serial-option", "kmod-usb-serial-wwan", "kmod-usb-serial-qualcomm"),
    "xmm": ("xmm-modem", "luci-proto-xmm", "comgt", "chat", "usb-modeswitch", "kmod-usb-acm", "kmod-usb-serial-option", "kmod-usb-net-cdc-ncm", "kmod-usb-net-rndis"),
    "qmi": ("uqmi", "luci-proto-qmi", "wwan", "usb-modeswitch", "kmod-usb-net-qmi-wwan", "kmod-usb-wdm", "kmod-usb-serial-option", "kmod-usb-serial-wwan", "kmod-usb-serial-qualcomm"),
    "ncm": ("comgt", "comgt-ncm", "chat", "luci-proto-ncm", "wwan", "usb-modeswitch", "kmod-usb-net-cdc-ncm", "kmod-usb-net-huawei-cdc-ncm", "kmod-usb-wdm", "kmod-usb-acm", "kmod-usb-serial-option", "kmod-usb-serial-wwan"),
    "3g": ("comgt", "chat", "luci-proto-3g", "wwan", "usb-modeswitch", "kmod-ppp", "kmod-usb-serial-option", "kmod-usb-serial-wwan", "kmod-usb-serial-qualcomm", "kmod-usb-acm"),
}
PCIE_WWAN_TARGETS = {"ipq807x", "ipq60xx", "ipq50xx", "ipq53xx", "ipq95xx", "mt7981", "mt7986", "filogic", "mt7622", "armv8", "x86"}
PCIE_WWAN_KMODS = {
    "mbim": ("kmod-wwan", "kmod-mhi-bus", "kmod-mhi-pci-generic", "kmod-mhi-net", "kmod-mhi-wwan-ctrl", "kmod-mhi-wwan-mbim", "kmod-mtk-t7xx", "kmod-iosm"),
    "modemmanager": ("kmod-wwan", "kmod-mhi-bus", "kmod-mhi-pci-generic", "kmod-mhi-net", "kmod-mhi-wwan-ctrl", "kmod-mhi-wwan-mbim", "kmod-mtk-t7xx", "kmod-iosm", "kmod-qrtr", "kmod-qrtr-mhi", "kmod-qrtr-tun", "kmod-qrtr-smd", "kmod-rmnet"),
    "xmm": ("kmod-wwan", "kmod-iosm", "kmod-mtk-t7xx"),
    "qmi": ("kmod-wwan", "kmod-mhi-bus", "kmod-mhi-pci-generic", "kmod-mhi-net", "kmod-mhi-wwan-ctrl", "kmod-mhi-wwan-mbim", "kmod-mtk-t7xx", "kmod-qrtr", "kmod-qrtr-mhi", "kmod-qrtr-tun", "kmod-qrtr-smd", "kmod-rmnet"),
    "ncm": (),
    "3g": (),
}
WWAN_NONE_HARD_EXCLUDE = frozenset((
    DM, "luci-i18n-doanduy-modem-vi",
    "uqmi", "umbim", "atinout", "sms-tool", "picocom",
    "comgt", "comgt-ncm", "comgt-directip", "chat", "wwan",
    "usb-modeswitch", "adb", "adb-enablemodem",
    "modemmanager", "xmm-modem",
    "luci-proto-qmi", "luci-proto-mbim", "luci-proto-ncm",
    "luci-proto-3g", "luci-proto-modemmanager", "luci-proto-xmm",
    "kmod-wwan", "kmod-mhi-bus", "kmod-mhi-pci-generic", "kmod-mhi-net",
    "kmod-mhi-wwan-ctrl", "kmod-mhi-wwan-mbim", "kmod-mtk-t7xx", "kmod-iosm",
    "kmod-qrtr", "kmod-qrtr-mhi", "kmod-qrtr-tun", "kmod-qrtr-smd", "kmod-rmnet",
    "kmod-usb-net-qmi-wwan", "kmod-usb-net-cdc-mbim", "kmod-usb-net-huawei-cdc-ncm",
    "kmod-usb-net-sierrawireless", "kmod-usb-net-hso", "kmod-usb-net-kalmia",
    "kmod-usb-serial-option", "kmod-usb-serial-wwan", "kmod-usb-serial-qualcomm",
    "kmod-usb-serial-sierrawireless",
))
CFG = Path(".config")
GUARD = ".github/scripts/inject-common-kmods.sh"


def normalize_protos(manager, protos=""):
    if manager != "proto":
        return []
    raw = [x.strip().lower() for x in re.split(r"[\s,]+", str(protos or "")) if x.strip()]
    if not raw:
        raise ValueError("manager=proto requires at least one protocol (3g,mbim,modemmanager,ncm,qmi,xmm or all)")
    if "all" in raw:
        return list(MODEM_PROTO_NAMES)
    bad = sorted({x for x in raw if x not in MODEM_PROTO_NAMES})
    if bad:
        raise ValueError(f"Unknown modem protocol(s): {bad}")
    return sorted(set(raw))


def plan(target, profile, manager, protos="", driver="auto", passwall="false", mode="defconfig_only", modules="all", packages=""):
    if target not in SEEDS or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,99}", profile):
        raise ValueError("Invalid target or device profile")
    if manager not in ("doanduy", "proto", "none") or mode not in ("defconfig_only", "build"):
        raise ValueError("Unknown manager or action")
    sel_protos = normalize_protos(manager, protos)
    if isinstance(modules, (list, tuple, set)):
        if len(modules) == 0:
            raw_mods = ["mesh"]
        else:
            raw_mods = [str(x).strip().lower() for x in modules if str(x).strip()]
    else:
        raw_mods = [x.strip().lower() for x in re.split(r"[\s,]+", str(modules or "all")) if x.strip()]
    if not raw_mods or raw_mods == ["all"]:
        if manager == "doanduy":
            sel_mods = "all"
        elif manager == "proto":
            sel_mods = tuple(m for m in DOANDUY_OPTIONAL_MODULES if m != "dialer")
        else:
            sel_mods = tuple(m for m in DOANDUY_OPTIONAL_MODULES if m not in DOANDUY_WWAN_MODULES)
    elif raw_mods in (["mesh"], ["none"]):
        sel_mods = ()
    else:
        bad_m = sorted(set(raw_mods) - (set(DOANDUY_OPTIONAL_MODULES) | {"mesh"}))
        if bad_m:
            raise ValueError(f"Unknown DoanDuy module(s): {bad_m}")
        sel_mods = tuple(m for m in DOANDUY_OPTIONAL_MODULES if m in raw_mods)
    if sel_mods != "all":
        if manager == "proto" and "dialer" in sel_mods:
            raise ValueError("Cannot select 'dialer' scenario together with manager='proto'.")
        if manager == "none" and (set(sel_mods) & DOANDUY_WWAN_MODULES):
            raise ValueError(f"Cannot select WWAN scenario(s) {sorted(set(sel_mods) & DOANDUY_WWAN_MODULES)} with manager='none'.")
    branch, seed, board = SEEDS[target]
    if passwall not in ("true", "false") or (passwall == "true" and branch != "master"):
        raise ValueError("PassWall selection requires a master target")
    if passwall == "true":
        branch = "master-passwall"
    if driver not in ("", "auto", "base"):
        raise ValueError("Custom modem driver selection has been removed")
    if isinstance(packages, (list, tuple, set)):
        raw_pkgs = [str(x).strip() for x in packages if str(x).strip()]
    else:
        raw_pkgs = [x.strip() for x in re.split(r"[\s,]+", str(packages or "")) if x.strip()]
    bad_p = [x for x in raw_pkgs if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,99}", x)]
    if bad_p:
        raise ValueError(f"Invalid extra package name(s): {bad_p}")
    extra_pkgs = sorted(set(raw_pkgs))
    modem_key = manager if manager != "proto" else "proto-" + "-".join(sel_protos)
    return dict(target=target, profile=profile, manager=manager, protos=sel_protos, modules=sel_mods,
                extra_packages=extra_pkgs, modem_key=modem_key,
                driver="base", mode=mode, branch=branch, revision=REVISIONS[branch], seed=seed, board=board)


def packages(p):
    required = set()
    hard_excluded = set(BASE_LEGACY_CONFLICTS) | {"kmod-qmi_wwan_q", "kmod-pcie_mhi"}
    rootfs_excluded = set(ALT_MODEM_CONFLICTS)
    if p["branch"] == "master-passwall":
        required.update(["luci-app-passwall2", "luci-i18n-passwall2-vi", "sing-box"])
        hard_excluded.add("xray-core")
    if p["branch"] == "qualcomm-nss-25.12":
        required.update("kmod-qca-nss-dp kmod-qca-nss-drv kmod-qca-nss-ecm kmod-qca-nss-drv-pppoe kmod-qca-nss-drv-bridge-mgr kmod-qca-nss-drv-vlan-mgr".split())
    if p["manager"] == "doanduy" and p.get("modules", "all") == "all":
        required.add(DM)
    else:
        all_opt_pkgs = {f"luci-app-doanduy-{m}" for m in DOANDUY_OPTIONAL_MODULES}
        if p.get("modules", "all") == "all":
            if p["manager"] == "proto":
                want_mods = tuple(m for m in DOANDUY_OPTIONAL_MODULES if m != "dialer")
            else:
                want_mods = tuple(m for m in DOANDUY_OPTIONAL_MODULES if m not in DOANDUY_WWAN_MODULES)
        else:
            want_mods = tuple(p["modules"])
        want_mod_pkgs = {f"luci-app-doanduy-{m}" for m in want_mods}
        if set(want_mods) & DOANDUY_WWAN_MODULES:
            required.add(DM_COMMON)
        else:
            hard_excluded.add(DM_COMMON)
        if p["manager"] == "doanduy":
            required.update({DM_MESH} | want_mod_pkgs)
            if not (set(want_mods) & DOANDUY_WWAN_MODULES):
                hard_excluded.update((WWAN_NONE_HARD_EXCLUDE | (all_opt_pkgs - want_mod_pkgs)) - required)
                rootfs_excluded.update(WWAN_NONE_HARD_EXCLUDE - required)
            else:
                if set(want_mods) & {"sms", "rf"}:
                    required.update({"atinout", "usb-modeswitch", "kmod-usb-serial-option", "kmod-usb-serial-wwan", "kmod-usb-acm"})
                    if p["target"] in PCIE_WWAN_TARGETS:
                        required.update({"kmod-wwan", "kmod-mhi-bus", "kmod-mhi-pci-generic", "kmod-mhi-wwan-ctrl", "kmod-mtk-t7xx", "kmod-iosm"})
                if "sms" in want_mods:
                    required.add("sms-tool")
                hard_excluded.update(({DM} | (all_opt_pkgs - want_mod_pkgs)) - required)
        elif p["manager"] == "proto":
            for pr in p["protos"]:
                required.update(MODEM_PROTO_PACKAGES[pr])
                if p["target"] in PCIE_WWAN_TARGETS:
                    required.update(PCIE_WWAN_KMODS[pr])
            if set(want_mods) & {"sms", "rf"}:
                required.update({"atinout", "usb-modeswitch", "kmod-usb-serial-option", "kmod-usb-serial-wwan", "kmod-usb-acm"})
                if p["target"] in PCIE_WWAN_TARGETS:
                    required.update({"kmod-wwan", "kmod-mhi-bus", "kmod-mhi-pci-generic", "kmod-mhi-wwan-ctrl", "kmod-mtk-t7xx", "kmod-iosm"})
            if "sms" in want_mods:
                required.add("sms-tool")
            required.update({DM_MESH} | want_mod_pkgs)
            hard_excluded.update(({DM, "luci-i18n-doanduy-modem-vi", "luci-app-doanduy-dialer"} | ALL_LUCI_PROTOS | (all_opt_pkgs - want_mod_pkgs)) - required)
            rootfs_excluded = set(ALL_CELLULAR_FRONTENDS) - required
        else:
            required.update({DM_MESH} | want_mod_pkgs)
            hard_excluded.update(WWAN_NONE_HARD_EXCLUDE | (all_opt_pkgs - want_mod_pkgs))
            rootfs_excluded.update(WWAN_NONE_HARD_EXCLUDE)
    extra_pkgs = set(p.get("extra_packages") or ())
    if extra_pkgs:
        bad_conflict = sorted(extra_pkgs & (hard_excluded | rootfs_excluded))
        if bad_conflict:
            raise ValueError(f"Requested extra package(s) conflict with selected modem mode: {bad_conflict}")
        required.update(extra_pkgs)
    return required, rootfs_excluded, hard_excluded


def overlay(p):
    required, rootfs_excluded, hard_excluded = packages(p)
    if p["branch"] == "master-passwall":
        required.update(["luci-app-passwall2_Basic_Core_SingBox", "luci-app-passwall2_Nftables_Transparent_Proxy"])
        hard_excluded.update(["luci-app-passwall2_Basic_Core_All", "luci-app-passwall2_Basic_Core_Xray"])
    return required, rootfs_excluded, hard_excluded


def run(*args):
    subprocess.run(args, check=True)


def configure(p):
    seed = Path(p["seed"]+".config").read_text()
    board, profile = p["board"], p["profile"]
    device = "CONFIG_TARGET_"+board+"_DEVICE_"+profile
    specific = re.findall(r"^CONFIG_TARGET_(?:DEVICE_)?"+board+r"_DEVICE_([^=]+)=y$", seed, re.M)
    if specific and profile not in specific and "CONFIG_TARGET_ALL_PROFILES=y" not in seed:
        raise ValueError("Profile outside selected seed")
    lines = [s for s in seed.splitlines() if not s.startswith(("CONFIG_TARGET_MULTI_PROFILE=", "CONFIG_TARGET_ALL_PROFILES=",
             "CONFIG_TARGET_PER_DEVICE_ROOTFS=", "CONFIG_TARGET_DEVICE_", "CONFIG_TARGET_"+board+"_DEVICE_"))]
    CFG.write_text("\n".join(lines+[device+"=y"])+"\n")
    guard_flags = ["--skip-flash-guard"]
    strip_wwan_doanduy = (
        p["manager"] == "doanduy"
        and p.get("modules", "all") != "all"
        and not (set(p.get("modules") or ()) & DOANDUY_WWAN_MODULES)
    )
    if p["manager"] == "none" or strip_wwan_doanduy:
        guard_flags.append("--strip-wwan")
    elif p["manager"] == "proto":
        guard_flags.append("--allow-alt-modem")
    run("bash", GUARD, ".config", *guard_flags)
    if p["mode"] == "build":
        run("bash", ".github/scripts/prepare-build-host.sh")
    required, rootfs_excluded, hard_excluded = overlay(p)
    drop_keys = {"CONFIG_PACKAGE_"+name for name in required | rootfs_excluded | hard_excluded}
    lines = [s for s in CFG.read_text().splitlines() if s.removeprefix("# ").split("=")[0].split(" ")[0] not in drop_keys]
    lines += ["CONFIG_PACKAGE_"+x+"=y" for x in sorted(required)]
    lines += ["# CONFIG_PACKAGE_"+x+" is not set" for x in sorted(hard_excluded | rootfs_excluded)]
    CFG.write_text("\n".join(lines)+"\n")
    run("make", "defconfig")
    run("bash", GUARD, ".config", "--flash-guard-only")
    run("make", "defconfig")
    cfg = set(CFG.read_text().splitlines())
    if device+"=y" not in cfg or "CONFIG_TARGET_MULTI_PROFILE=y" in cfg:
        raise ValueError("Profile was dropped or changed")
    verify_configured(p, cfg, required, rootfs_excluded, hard_excluded)
    print("Validated", p, flush=True)


def verify_configured(p, cfg_lines, required, rootfs_excluded, hard_excluded):
    installed = {s[15:-2] for s in cfg_lines if s.startswith("CONFIG_PACKAGE_") and s.endswith("=y")}
    selected = {s[15:-2] for s in cfg_lines if s.startswith("CONFIG_PACKAGE_") and s.endswith(("=y", "=m"))}
    check_packages(required, rootfs_excluded, hard_excluded, installed, selected)
    if p["manager"] == "doanduy":
        if p.get("modules", "all") == "all":
            if DM not in installed:
                raise RuntimeError(f"manager=doanduy missing {DM}=y after defconfig")
        elif DM_MESH not in installed or DM in selected:
            raise RuntimeError(f"manager=doanduy modular check failed: mesh_ok={DM_MESH in installed} dm_leaked={DM in selected}")
    elif p["manager"] == "proto":
        if DM in selected:
            raise RuntimeError(f"manager=proto leaked {DM} after defconfig")
        req_chk = set()
        for pr in p["protos"]:
            req_chk.update(MODEM_PROTO_PACKAGES[pr])
            if p["target"] in PCIE_WWAN_TARGETS and pr in ("mbim", "modemmanager", "xmm", "qmi"):
                req_chk.add("kmod-wwan")
        missing_p = sorted(req_chk - installed)
        leaked_p = sorted((ALL_LUCI_PROTOS - required) & installed)
        if missing_p or leaked_p:
            raise RuntimeError(f"manager=proto check failed: missing={missing_p} leaked_protos={leaked_p}")
    else:
        leaked_n = sorted((ALL_CELLULAR_FRONTENDS | {"usb-modeswitch", DM_COMMON}) & selected)
        if leaked_n:
            raise RuntimeError(f"manager=none leaked WWAN packages after defconfig: {leaked_n}")


def check_packages(required, rootfs_excluded, hard_excluded, installed, selected):
    missing = required - installed
    conflicts = (rootfs_excluded & installed) | (hard_excluded & selected)
    if missing or conflicts:
        raise ValueError(f"Missing {sorted(missing)}, conflicting {sorted(conflicts)}")


def collect(p):
    folder = Path("bin/targets").joinpath(*p["board"].split("_", 1))
    profiles = json.loads((folder/"profiles.json").read_text())["profiles"]
    if set(profiles) != {p["profile"]}:
        raise ValueError("Unexpected firmware profile")
    manifests = list(folder.glob("*.manifest"))
    if not manifests:
        raise ValueError("Missing manifest")
    for manifest in manifests:
        installed = {line.split()[0] for line in manifest.read_text().splitlines() if line.strip()}
        req, rexc, hexc = packages(p)
        check_packages(req, rexc, hexc, installed, installed)
    out = Path("../result")
    out.mkdir()
    sums = []
    for image in profiles[p["profile"]]["images"]:
        if image["type"] not in ("sysupgrade", "combined", "combined-efi"):
            continue
        name = image["name"]
        if Path(name).name != name:
            raise ValueError("Unexpected filename")
        src = folder/name
        with src.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        if not src.stat().st_size or digest != image["sha256"]:
            raise ValueError("Image hash mismatch")
        shutil.copyfile(src, out/name)
        sums.append(digest+"  "+name)
    if not sums:
        raise ValueError("No validated upgrade image")
    for file in manifests:
        shutil.copyfile(file, out/file.name)
    (out/"SHA256SUMS").write_text("\n".join(sums)+"\n")
    (out/"build.json").write_text(json.dumps(dict(p, hardware_verified=False, qmodem=None), indent=2))


if __name__ == "__main__":
    p = plan(**json.loads(os.environ["SETTINGS"]))
    if sys.argv[1] == "plan":
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            print("revision="+p["revision"], file=f)
            print("modem_key="+p["modem_key"], file=f)
        print(p)
    else:
        {"configure": configure, "collect": collect}[sys.argv[1]](p)
