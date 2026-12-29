#!/usr/bin/env python3
"""Package a locally built strata binary as a q4_lite shape component.

Usage (env): BUILT_BINARY, RELEASE_DIR (extracted release component with libs),
DEST_DIR, VERSION (default 0.1.97). Copies the release tree, swaps the binary,
sets RUNPATH $ORIGIN, regenerates the manifest. Used by monitor-engines.yml.
"""
import hashlib, json, os, shutil, subprocess
from pathlib import Path

BUILT = Path(os.environ["BUILT_BINARY"])
SRC = Path(os.environ["RELEASE_DIR"])
DEST = Path(os.environ["DEST_DIR"])
VERSION = os.environ.get("VERSION", "0.1.97")
PATCHELF = os.environ.get("PATCHELF", "patchelf")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


if DEST.exists():
    shutil.rmtree(DEST)
shutil.copytree(SRC, DEST, symlinks=False)
shutil.copy2(BUILT, DEST / "strata")
subprocess.run([PATCHELF, "--set-rpath", "$ORIGIN", str(DEST / "strata")], check=True)

manifest = json.loads((SRC / "engine-component.json").read_text())
manifest["version"] = VERSION
manifest["build_id"] = f"{VERSION}-monitor-build"
manifest["notes"] = "Built by the UnslothPlus monitor from upstream Strata + .unslothplus/patches/strata-unslothplus.patch (q4_lite geometry, rx6000 archs)."
manifest["signature"] = None
bj = DEST / "BUILD.json"
if bj.is_file():
    b = json.loads(bj.read_text())
    b["version"] = VERSION
    b["source"] = "monitor-build"
    bj.write_text(json.dumps(b, indent=1) + "\n")

files = []
for f in sorted(p for p in DEST.rglob("*") if p.is_file() and p.name != "engine-component.json"):
    files.append({"path": f.relative_to(DEST).as_posix(), "sha256": sha256(f), "bytes": f.stat().st_size})
manifest["files"] = files
(DEST / "engine-component.json").write_text(json.dumps(manifest, indent=1) + "\n")
print(f"packaged {DEST}: {len(files)} files")
