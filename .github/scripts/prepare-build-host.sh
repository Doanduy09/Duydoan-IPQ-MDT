#!/usr/bin/env bash
# [VERIFIED-GOLDEN: part2-prepare-build-host | 2026-12-20 | DO NOT MODIFY UNLESS TARGETED]
# SPDX-License-Identifier: MIT
# Strip Mainland China slow/blocked mirrors across all branches (projectsmirrors.json & download.pl),
# reuse GitHub runner Go, LLVM/BPF, and skip Host Python PGO to cut OpenWrt build time.
set -euo pipefail

# Idempotently sanitize tarball mirrors in scripts/projectsmirrors.json AND scripts/download.pl (LEDE/25.12/master).
python3 - << 'PYMIRROR'
import json, os, re, shutil, subprocess, sys

BAD_MIRROR_RE = re.compile(
    r"https?://(?:[^/\"'\s]+\.)?(?:aliyun\.com|aliyuncs\.com|tencent\.com|myqcloud\.com|huaweicloud\.com|163\.com|sohu\.com|cooluc\.com|ghproxy\.com|gh-proxy\.com|ghp\.ci|gitee\.com|coding\.net|openwrt\.ai|[a-z0-9-]+\.cn)(?=[/\"'\s]|$)",
    re.I,
)

mf = "scripts/projectsmirrors.json"
if os.path.isfile(mf):
    with open(mf, "r", encoding="utf-8") as f:
        data = json.load(f)
    changed = False
    for k, v in list(data.items()):
        if isinstance(v, list):
            filtered = [u for u in v if not BAD_MIRROR_RE.search(str(u))]
            if filtered and filtered != v:
                data[k] = filtered
                changed = True
    if changed:
        with open(mf, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, indent="\t")
            f.write("\n")
        print(f"Mirror guard: stripped China mirrors from {mf}")

dl_pl = "scripts/download.pl"
if os.path.isfile(dl_pl):
    with open(dl_pl, "r", encoding="utf-8") as f:
        orig = f.read()
    if BAD_MIRROR_RE.search(orig):
        FALLBACK_BY_TAG = {
            "@GNU": '"https://ftp.gnu.org/gnu/$1"',
            "@KERNEL": '"https://cdn.kernel.org/pub/$dir"',
            "@DEBIAN": '"https://ftp.debian.org/debian/$1"',
            "@APACHE": '"https://archive.apache.org/dist/$1"',
            "@GNOME": '"https://download.gnome.org/sources/$1"',
            "@SAVANNAH": '"https://download.savannah.nongnu.org/releases/$1"',
            "@SF": '"https://downloads.sourceforge.net/$1"',
        }
        out_lines = []
        cur_tag = ""
        cur_indent = "\t\t"
        tag_kept = 0
        tag_stripped = 0

        def flush_fallback_if_empty():
            global tag_kept, tag_stripped
            if cur_tag and tag_stripped > 0 and tag_kept == 0 and cur_tag in FALLBACK_BY_TAG:
                out_lines.append(f"{cur_indent}push @mirrors, {FALLBACK_BY_TAG[cur_tag]};\n")
            tag_kept = 0
            tag_stripped = 0

        in_kernel_foreach = False
        tag_re = re.compile(r"\\@(GNU|KERNEL|DEBIAN|APACHE|GNOME|SAVANNAH|SF)\b")
        push_re = re.compile(r"^([ \t]*)push\s+\@mirrors\s*,.*;\s*(?:#.*)?$")
        for ln in orig.splitlines(keepends=True):
            exp_ln = ln.expandtabs(8)
            lead_spaces = len(exp_ln) - len(exp_ln.lstrip(" "))
            if cur_tag == "@KERNEL" and in_kernel_foreach and re.match(r"^\s*}\s*$", ln) and lead_spaces <= 16:
                flush_fallback_if_empty()
                in_kernel_foreach = False
            elif lead_spaces <= 8 and (re.match(r"^\s*}\s*els(?:if|e)\b", ln) or (cur_tag and re.match(r"^\s*}\s*$", ln))):
                flush_fallback_if_empty()
                cur_tag = ""
                in_kernel_foreach = False
            m_tag = tag_re.search(ln)
            if m_tag:
                cur_tag = "@" + m_tag.group(1)
                in_kernel_foreach = False
            if cur_tag == "@KERNEL" and re.search(r"\bforeach\s+my\s+\$dir\b", ln):
                in_kernel_foreach = True
            m_push = push_re.match(ln)
            if m_push:
                cur_indent = m_push.group(1)
                if BAD_MIRROR_RE.search(ln):
                    tag_stripped += 1
                    continue
                tag_kept += 1
            out_lines.append(ln)
        flush_fallback_if_empty()
        patched = "".join(out_lines)
        if patched != orig:
            bak = dl_pl + ".bak"
            shutil.copyfile(dl_pl, bak)
            with open(dl_pl, "w", encoding="utf-8", newline="\n") as f:
                f.write(patched)
            if shutil.which("perl"):
                chk = subprocess.run(["perl", "-c", dl_pl], capture_output=True, text=True)
                if chk.returncode != 0:
                    shutil.move(bak, dl_pl)
                    print(f"::error::perl -c failed after patching {dl_pl}: {chk.stderr}", file=sys.stderr)
                    sys.exit(1)
            if os.path.exists(bak):
                os.remove(bak)
            print(f"Mirror guard: stripped China mirrors from {dl_pl}")
PYMIRROR

if [ "${1:-}" = "--mirrors-only" ]; then
	exit 0
fi

GO_ROOT=$(go env GOROOT)
test -x "$GO_ROOT/bin/go"

# Use the runner's Go to bootstrap OpenWrt's pinned host Go compiler.
sed -i '/^CONFIG_GOLANG_BUILD_BOOTSTRAP=/d; /^# CONFIG_GOLANG_BUILD_BOOTSTRAP is not set$/d; /^CONFIG_GOLANG_EXTERNAL_BOOTSTRAP_ROOT=/d' .config
printf '# CONFIG_GOLANG_BUILD_BOOTSTRAP is not set\nCONFIG_GOLANG_EXTERNAL_BOOTSTRAP_ROOT="%s"\n' "$GO_ROOT" >> .config

# Host Python PGO is unnecessary overhead on CI runners; only patch when present.
PYTHON_MAKEFILE=feeds/packages/lang/python/python3/Makefile
if [ -f "$PYTHON_MAKEFILE" ] && grep -q -- '--enable-optimizations' "$PYTHON_MAKEFILE"; then
	sed -i '/^HOST_CONFIGURE_ARGS[[:space:]]*+=/,/^$/s/--enable-optimizations/--disable-optimizations/' "$PYTHON_MAKEFILE"
	echo "Host Python PGO: disabled in $PYTHON_MAKEFILE"
else
	echo "Host Python PGO: not applicable or already disabled"
fi

# Use runner LLVM for BPF toolchain instead of compiling LLVM from source (~50 min saved).
LLVM_ROOT=$(llvm-config --prefix)
for tool in clang llc opt llvm-dis llvm-strip; do
	test -x "$LLVM_ROOT/bin/$tool"
done

LLVM_SMOKE="${RUNNER_TEMP:-/tmp}/wrt-bpf-smoke"
mkdir -p "$LLVM_SMOKE"
printf 'int wrt_bpf_smoke(void) { return 0; }\n' > "$LLVM_SMOKE/smoke.c"
"$LLVM_ROOT/bin/clang" --target=bpfel -O2 -emit-llvm -c \
	"$LLVM_SMOKE/smoke.c" -o "$LLVM_SMOKE/smoke.bc"
"$LLVM_ROOT/bin/opt" -O2 -mtriple=bpfel \
	< "$LLVM_SMOKE/smoke.bc" > "$LLVM_SMOKE/smoke.opt"
"$LLVM_ROOT/bin/llvm-dis" \
	< "$LLVM_SMOKE/smoke.opt" > "$LLVM_SMOKE/smoke.S"
"$LLVM_ROOT/bin/llc" -march=bpfel -mcpu=v3 -filetype=obj \
	-o "$LLVM_SMOKE/smoke.o" < "$LLVM_SMOKE/smoke.S"
"$LLVM_ROOT/bin/llvm-strip" --strip-debug "$LLVM_SMOKE/smoke.o"

# Unlock DEVEL so make defconfig honors CCACHE and BPF_TOOLCHAIN_HOST on all targets
sed -i '/^CONFIG_DEVEL=/d; /^# CONFIG_DEVEL is not set$/d; /^CONFIG_USE_LLVM_BUILD=/d; /^# CONFIG_USE_LLVM_BUILD is not set$/d; /^CONFIG_BPF_TOOLCHAIN_/d; /^# CONFIG_BPF_TOOLCHAIN_.* is not set$/d' .config
printf 'CONFIG_DEVEL=y\nCONFIG_BPF_TOOLCHAIN_HOST=y\nCONFIG_BPF_TOOLCHAIN_HOST_PATH="%s"\n' "$LLVM_ROOT" >> .config

REPORT_DIR="${GITHUB_WORKSPACE:-$PWD}/build-reports"
mkdir -p "$REPORT_DIR"
{
	"$GO_ROOT/bin/go" version
	printf 'Go bootstrap root: %s\n' "$GO_ROOT"
	printf 'BPF LLVM prefix: %s\n' "$LLVM_ROOT"
	"$LLVM_ROOT/bin/clang" --version
} | tee "$REPORT_DIR/host-toolchains.txt"
# [/VERIFIED-GOLDEN]

# The kiddin9 snapshot (40c91b98) still points to the removed Open-Box v0.1.521.
# Run after the optional package import and before defconfig scans the recipe.
ob_mk=package/kiddin9-luci/luci-app-open-box/Makefile
if [ -f "$ob_mk" ] && grep -Fxq 'PKG_VERSION:=0.1.521' "$ob_mk"; then
    python3 - "$ob_mk" <<'PYOPENBOX'
from pathlib import Path
import sys

path = Path(sys.argv[1])
if path.resolve() != Path.cwd() / path:
    raise SystemExit("Refusing to patch a symlinked Open-Box recipe")
recipe = path.read_text(encoding="utf-8")
pins = """OPENBOX_SHA_open-box-v0.1.533-linux-arm64-app.tar.gz:=7e89d487928acf62b41fb5695799abb5df9bd051999860543a30f39e59551256
OPENBOX_SHA_open-box-v0.1.533-linux-arm64-geo.tar.gz:=7bda5aca788275c15715eede825ffbf28b491c497a7ae932a90c845d957c0f7e
OPENBOX_SHA_open-box-v0.1.533-linux-arm64-kernel-mihomo.tar.gz:=9e4280f9a12cdd8d3481d171ec4cb9a82f4b76fa1910b724ec21076e04cc07aa
OPENBOX_SHA_open-box-v0.1.533-linux-arm64-kernel.tar.gz:=0f9ea4a7c69ef0e88eac2d3b10cab73661dd06892b8a4fd3ce1dca617766a7f3
OPENBOX_SHA_open-box-v0.1.533-linux-arm64.tar.gz:=25f18788af7a64b811e1d0644daa785756f629271a0c86a7f8091476bcc341b5
OPENBOX_SHA_open-box-v0.1.533-linux-x64-app.tar.gz:=73d3f3325ca243d90d3dc4b0d23cdee770171e85686808bf6c2505ab7962dcf5
OPENBOX_SHA_open-box-v0.1.533-linux-x64-geo.tar.gz:=118ef503c0079df25e5ea5dc05810b1d9f9e7a67a1ec17b00eb722427fbc6ecb
OPENBOX_SHA_open-box-v0.1.533-linux-x64-kernel-mihomo.tar.gz:=4ee84b74391bcd48e45d3c0e7a7fa48439b5aa8c4daffba2ef81ec75d125b90b
OPENBOX_SHA_open-box-v0.1.533-linux-x64-kernel.tar.gz:=1b7e39fa831c781fbef8461ee5d2046bb1c769dfe25541a2bc8dd43093609256
OPENBOX_SHA_open-box-v0.1.533-linux-x64.tar.gz:=7ee690ab0f8bcf390f49bf1d7c9869b44f1253ac344c334be35f8caa83fec2af
PKG_HASH:=$(OPENBOX_SHA_$(PKG_SOURCE))"""
if recipe.count("PKG_HASH:=skip") != 1 or recipe.count("      HASH:=skip") != 3:
    raise SystemExit("Unexpected Open-Box recipe; review download pins")
recipe = recipe.replace("PKG_VERSION:=0.1.521\n", "PKG_VERSION:=0.1.533\n")
recipe = recipe.replace("PKG_HASH:=skip", pins)
# Download definitions go through make eval: defer FILE until the block is parsed.
recipe = recipe.replace("      HASH:=skip", "      HASH:=$$(OPENBOX_SHA_$$(FILE))")
path.write_text(recipe, encoding="utf-8")
print(">> [IB] Pinned Open-Box v0.1.533 with SHA256 for x64 and arm64")
PYOPENBOX
fi
