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
    "master": "c45c497a424f88f101895c9497a90858fbfbea7b",
    "master-passwall": "0f0d5775f3f6a3dbfd2a416cfd6ecf8b6bfcc9a8",
    "qualcomm-nss-25.12": "1b1df1dc03bf7ef3e9dec670e1420655b814f0c2",
    "filogic-wed-25.12": "d68a2506cd4f8fdffa344a6ae7b17dfbcb07e01f",
    "qualcommbe-wifi7": "66e0fd0bf987cf00410f9465e19b4ba40c92206a",
    "rockchip": "fbdeccb2b7127a362504502fcd94fed51ab1cc1f",
}
SEEDS = {
    "ipq807x": ("qualcomm-nss-25.12", "qualcomm_ipq807x_nss", "qualcommax_ipq807x"),
    "ipq60xx": ("qualcomm-nss-25.12", "qualcomm_ipq60xx_nss", "qualcommax_ipq60xx"),
    "mt7981": ("filogic-wed-25.12", "mediatek_filogic_mt7981_wed", "mediatek_filogic"),
    "mt7986": ("filogic-wed-25.12", "mediatek_filogic_mt7986_wed", "mediatek_filogic"),
    "ipq53xx": ("qualcommbe-wifi7", "qualcommbe_ipq53xx_all", "qualcommbe_ipq53xx"),
    "ipq95xx": ("qualcommbe-wifi7", "qualcommbe_ipq95xx_all", "qualcommbe_ipq95xx"),
    "armv8": ("rockchip", "rockchip_armv8_all", "rockchip_armv8"),
    "filogic": ("master", "mediatek_filogic_all", "mediatek_filogic"),
    "mt7622": ("master", "mediatek_mt7622", "mediatek_mt7622"),
    "ipq50xx": ("master", "qualcommax_ipq50xx", "qualcommax_ipq50xx"),
    "ipq40xx": ("master", "ipq40xx_generic", "ipq40xx_generic"),
    "mt7621": ("master", "ramips_mt7621", "ramips_mt7621"),
    "x86": ("master", "x86_64", "x86_64"),
}
QM = "cf4185da37e4b4c55d91508b359baaccb0ed8a86"
DM = "luci-app-doanduy-modem"
NEXT = {"qmodem", "luci-app-qmodem-next", "modem_scan", "ubus-at-daemon"}
NSS = {"kmod-qmi_wwan_q_nss", "kmod-pcie_mhi_nss", "kmod-rmnet-nss"}
GENERIC = {"kmod-usb-net-qmi-wwan", "kmod-mhi-pci-generic"}
CFG = Path(".config")
GUARD = ".github/scripts/inject-common-kmods.sh"


def plan(target, profile, manager, driver, passwall, mode):
    if target not in SEEDS or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,99}", profile):
        raise ValueError("Invalid target or device profile")
    if manager not in ("doanduy", "qmodem", "none") or mode not in ("defconfig_only", "build"):
        raise ValueError("Unknown manager or action")
    branch, seed, board = SEEDS[target]
    if passwall not in ("true", "false") or (passwall == "true" and branch != "master"):
        raise ValueError("PassWall selection requires a master target")
    if passwall == "true":
        branch = "master-passwall"
    if manager != "qmodem":
        if driver != "auto":
            raise ValueError("Driver selection requires QModem")
        driver = "base"
    else:
        if driver == "auto":
            driver = ("nss" if target == "ipq807x" else
                      "vendor-usb" if (target, profile) == ("ipq60xx", "jdcloud_re-cs-02") else "generic")
        if driver not in ("generic", "vendor-usb", "nss") or (driver == "nss" and target != "ipq807x"):
            raise ValueError("NSS modem drivers require IPQ807x")
    return dict(target=target, profile=profile, manager=manager, driver=driver, mode=mode,
                branch=branch, revision=REVISIONS[branch], seed=seed, board=board)


def packages(p):
    required, excluded = set(), {"luci-app-qmodem", "modemmanager", "luci-proto-modemmanager"}
    if p["branch"] == "master-passwall":
        required.update(["luci-app-passwall2", "luci-i18n-passwall2-vi", "sing-box"])
        excluded.add("xray-core")
    if p["branch"] == "qualcomm-nss-25.12":
        required.update("kmod-qca-nss-dp kmod-qca-nss-drv kmod-qca-nss-ecm kmod-qca-nss-drv-pppoe kmod-qca-nss-drv-bridge-mgr kmod-qca-nss-drv-vlan-mgr".split())
    (required if p["manager"] == "doanduy" else excluded).add(DM)
    (required if p["manager"] == "qmodem" else excluded).update(NEXT)
    driver = p["driver"]
    (required if driver == "nss" else excluded).update(NSS)
    if driver in ("vendor-usb", "nss"):
        excluded.update(GENERIC | {"uqmi", "luci-proto-qmi", "kmod-mhi-net",
                                  "kmod-mhi-wwan-ctrl", "kmod-mhi-wwan-mbim"})
    if driver == "vendor-usb":
        required.add("kmod-qmi_wwan_q")
    else:
        excluded.add("kmod-qmi_wwan_q")
    excluded.add("kmod-pcie_mhi")
    if driver == "generic":
        required.add("kmod-usb-net-qmi-wwan")
    if driver != "base":
        excluded.add("sms-tool")
    return required, excluded


def overlay(p):
    required, excluded = packages(p)
    if p["manager"] == "qmodem":
        driver = p["driver"]
        required.add("qmodem_INCLUDE_"+driver.split("-")[0]+"-qmi-wwan")
        if driver == "nss":
            required.update(["qmodem_INCLUDE_ADD_PCI_SUPPORT", "qmodem_NSS_MHI_PCIe_DRIVER"])
        elif driver == "generic" and p["target"] in ("ipq807x", "ipq60xx"):
            required.update(["qmodem_INCLUDE_ADD_PCI_SUPPORT", "qmodem_GENERIC_MHI_PCIe_DRIVER", "kmod-mhi-pci-generic"])
        else:
            excluded.add("qmodem_INCLUDE_ADD_PCI_SUPPORT")
    if p["branch"] == "master-passwall":
        required.update(["luci-app-passwall2_Basic_Core_SingBox", "luci-app-passwall2_Nftables_Transparent_Proxy"])
        excluded.update(["luci-app-passwall2_Basic_Core_All", "luci-app-passwall2_Basic_Core_Xray"])
    return required, excluded


def patch_ecm():
    path = Path("feeds/nss_packages/qca-nss-ecm/Makefile")
    text = path.read_text()
    old = "ifneq ($(CONFIG_PACKAGE_kmod-qmi_wwan_q),)\nECM_MAKE_OPTS+=ECM_INTERFACE_RAWIP_ENABLE=n\nendif"
    if text.count(old) != 1 or text.count("ECM_INTERFACE_RAWIP_ENABLE") != 1:
        raise ValueError("Unknown ECM recipe")
    flags = ("$(CONFIG_PACKAGE_kmod-usb-net-qmi-wwan-quectel-nss) "
             "$(CONFIG_PACKAGE_kmod-qmi_wwan_q_nss) $(CONFIG_PACKAGE_kmod-pcie_mhi_nss)")
    text = text.replace(old, "ifneq ($(filter y m,"+flags+"),)\nECM_MAKE_OPTS+=ECM_INTERFACE_RAWIP_ENABLE=y\nelse\n"+old+"\nendif")
    path.write_text(text)


def run(*args):
    subprocess.run(args, check=True)


def configure(p):
    if p["manager"] == "qmodem":
        Path("feeds.conf").write_text(Path("feeds.conf.default").read_text() +
                                     "\nsrc-git qmodem https://github.com/FUjr/QModem.git^"+QM+"\n")
        run("./scripts/feeds", "update", "qmodem")
        if subprocess.check_output(["git", "-C", "feeds/qmodem", "rev-parse", "HEAD"], text=True).strip() != QM:
            raise ValueError("Unpinned QModem feed")
        run("./scripts/feeds", "install", "-a", "-p", "qmodem")
    if p["driver"] == "nss":
        patch_ecm()
    seed = Path(p["seed"]+".config").read_text()
    board, profile = p["board"], p["profile"]
    device = "CONFIG_TARGET_"+board+"_DEVICE_"+profile
    specific = re.findall(r"^CONFIG_TARGET_(?:DEVICE_)?"+board+r"_DEVICE_([^=]+)=y$", seed, re.M)
    if specific and profile not in specific and "CONFIG_TARGET_ALL_PROFILES=y" not in seed:
        raise ValueError("Profile outside selected seed")
    lines = [s for s in seed.splitlines() if not s.startswith(("CONFIG_TARGET_MULTI_PROFILE=", "CONFIG_TARGET_ALL_PROFILES=",
             "CONFIG_TARGET_PER_DEVICE_ROOTFS=", "CONFIG_TARGET_DEVICE_", "CONFIG_TARGET_"+board+"_DEVICE_"))]
    CFG.write_text("\n".join(lines+[device+"=y"])+"\n")
    run("bash", GUARD, ".config", "--skip-flash-guard")
    if p["mode"] == "build":
        run("bash", ".github/scripts/prepare-build-host.sh")
    required, excluded = overlay(p)
    lines = [s for s in CFG.read_text().splitlines() if s.removeprefix("# ").split("=")[0].split(" ")[0]
             not in {"CONFIG_PACKAGE_"+name for name in required | excluded}]
    lines += ["CONFIG_PACKAGE_"+x+"=y" for x in sorted(required)]
    lines += ["# CONFIG_PACKAGE_"+x+" is not set" for x in sorted(excluded)]
    CFG.write_text("\n".join(lines)+"\n")
    run("make", "defconfig")
    run("bash", GUARD, ".config", "--flash-guard-only")
    run("make", "defconfig")
    cfg = set(CFG.read_text().splitlines())
    if device+"=y" not in cfg or "CONFIG_TARGET_MULTI_PROFILE=y" in cfg:
        raise ValueError("Profile was dropped or changed")
    check_packages(required, excluded, {s[15:-2] for s in cfg if s.startswith("CONFIG_PACKAGE_") and s.endswith("=y")},
                   {s[15:-2] for s in cfg if s.startswith("CONFIG_PACKAGE_") and s.endswith(("=y", "=m"))})
    if p["driver"] == "nss" and not {"CONFIG_NSS_DRV_RMNET_ENABLE=y", "CONFIG_NSS_DRV_C2C_ENABLE=y"} <= cfg:
        raise ValueError("Missing NSS modem acceleration options")
    print("Validated", p, flush=True)


def check_packages(required, excluded, installed, selected):
    missing, conflicts = required-installed, excluded & selected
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
        check_packages(*packages(p), installed, installed)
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
    (out/"build.json").write_text(json.dumps(dict(p, hardware_verified=False, qmodem=QM if p["manager"]=="qmodem" else None), indent=2))


if __name__ == "__main__":
    p = plan(**json.loads(os.environ["SETTINGS"]))
    if sys.argv[1] == "plan":
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            print("revision="+p["revision"], file=f)
        print(p)
    else:
        {"configure": configure, "collect": collect}[sys.argv[1]](p)
