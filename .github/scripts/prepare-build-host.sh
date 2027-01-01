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

# kiddin9/op-packages 40c91b98 imports a retired Open-Box release. Pin only
# that recipe after the optional import, before defconfig scans packages.
ob_mk=package/kiddin9-luci/luci-app-open-box/Makefile
if [ -f "$ob_mk" ] && grep -Fxq 'PKG_VERSION:=0.1.521' "$ob_mk"; then
	python3 - "$ob_mk" <<'PYOPENBOX'
import hashlib
from pathlib import Path
import sys

path = Path(sys.argv[1])
if path.resolve() != Path.cwd() / path:
    raise SystemExit("Refusing to modify a symlinked Open-Box recipe")
source = path.read_bytes()
if hashlib.sha256(source).hexdigest() != 'abdc5fe19d1592debc9ab939f93736e37f2811b08cc99f5f3614f2ca49fcd24f':
    raise SystemExit("Unexpected Open-Box 0.1.521 recipe; review download pins")

# SHA256 of the versioned liandu2024/Open-Box v0.1.534 release assets.
pins = '''OPENBOX_SHA_open-box-v0.1.534-linux-arm64.tar.gz:=0e10b36256c532273ec353c2c2679ff329332dafa385644c134daab5cd58072e
OPENBOX_SHA_open-box-v0.1.534-linux-arm64-app.tar.gz:=286e6889ebc922b307a9160a9e55a5d81714e249932c3588d7e0e65b0ab41f09
OPENBOX_SHA_open-box-v0.1.534-linux-arm64-geo.tar.gz:=eea760410c22ac60729cd074f5d107c2ab9f903274fbba0447ecaf3b63f173a4
OPENBOX_SHA_open-box-v0.1.534-linux-arm64-kernel.tar.gz:=dbe6ebeafcc4a8727db50fd93e52d5f3d58917a3409e85fae499ab5a14cac955
OPENBOX_SHA_open-box-v0.1.534-linux-arm64-kernel-mihomo.tar.gz:=79da75c101d67f9b144d0c4682a6b83cfe0bd6894745f7bc4b73ad7659df9106
OPENBOX_SHA_open-box-v0.1.534-linux-x64.tar.gz:=9ed20760cd4e936a37df3e5b6ef0cd9570450f65ae8077742166e3613f1df89a
OPENBOX_SHA_open-box-v0.1.534-linux-x64-app.tar.gz:=436cd385f07a18c24f060c8213374c38cd1d054195f7d7f3ed2683dedeec5774
OPENBOX_SHA_open-box-v0.1.534-linux-x64-geo.tar.gz:=b0b6d385a8124ca3f80d9fda8d9a3c17adf3a5c814f35bb99d876ebe4c9e01df
OPENBOX_SHA_open-box-v0.1.534-linux-x64-kernel.tar.gz:=2b5e49330d1776584fc3b1e0dbf2eda1433571e23b39a70ec9b24cbf70218d02
OPENBOX_SHA_open-box-v0.1.534-linux-x64-kernel-mihomo.tar.gz:=a18de78943925b5fa7878de1256646a60c5b378200200ccc212a0656858d8e16
PKG_HASH:=$(OPENBOX_SHA_$(PKG_SOURCE))'''
recipe = source.decode().replace('PKG_VERSION:=0.1.521', 'PKG_VERSION:=0.1.534')
recipe = recipe.replace('PKG_HASH:=skip', pins)
# Defer each component's FILE lookup until make eval parses its Download block.
recipe = recipe.replace('      HASH:=skip', '      HASH:=$$(OPENBOX_SHA_$$(FILE))')
path.write_text(recipe, encoding='utf-8')
print('>> [IB] Pinned Open-Box v0.1.534 with SHA256 for arm64 and x64')
PYOPENBOX
fi
