# SPDX-License-Identifier: GPL-2.0-only
"""Limit optional Mesh artwork on the WG3526 16M per-device rootfs."""
import json
import re
import sys
from pathlib import Path


def compact(root):
    gallery = root / "www/luci-static/resources/doanduy/routers"
    manifest = gallery / "manifest.json"
    if gallery.resolve() != gallery or manifest.is_symlink():
        raise ValueError("unexpected symlink in Mesh gallery path")
    if not manifest.exists():  # Older modem packages have no gallery.
        return

    data = json.loads(manifest.read_text(encoding="utf-8"))
    fallbacks = set(data["fallbacks"].values())
    keep = fallbacks | {"zbtlink_zbt_wg3526_16m"}
    retained = []
    remove = set()
    for device in data["devices"]:
        name = device["asset"]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+\.json", name) or name == manifest.name:
            raise ValueError("invalid Mesh asset name")
        if device["id"] in keep:
            if not (gallery / name).is_file() or (gallery / name).is_symlink():
                raise ValueError("missing Mesh fallback or board artwork")
            retained.append(device)
        else:
            remove.add(name)
    if not retained or not fallbacks.issubset({d["id"] for d in retained}):
        raise ValueError("incomplete Mesh fallback list")

    data.update(devices=retained, count=len(retained))
    manifest.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
    for name in sorted(remove - {d["asset"] for d in retained}):
        (gallery / name).unlink()


if __name__ == "__main__":
    compact(Path(sys.argv[1]).resolve(strict=True))
