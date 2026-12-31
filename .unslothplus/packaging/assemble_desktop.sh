#!/usr/bin/env bash
# Assemble the UnslothPlus Desktop AppImage: tauri GUI + our patched backend.
# Usage: assemble_desktop.sh [STUDIO_APPIMAGE] [BACKEND_APPIMAGE]
set -eu

UP=/home/ghost/OpenCode/UnslothPlus
STUDIO_IMG="${1:-$UP/unsloth/studio/src-tauri/target/release/bundle/appimage/UnslothPlus_1.5.8_amd64.AppImage}"
BACKEND_IMG="${2:-$UP/UnslothPlus-x86_64.AppImage}"
OUT="$UP/UnslothPlus-Desktop-x86_64.AppImage"
WORK="$UP/.desktop-assembly"

test -f "$STUDIO_IMG" || { echo "missing studio AppImage: $STUDIO_IMG" >&2; exit 1; }
test -f "$BACKEND_IMG" || { echo "missing backend AppImage: $BACKEND_IMG" >&2; exit 1; }

rm -rf "$WORK"
mkdir -p "$WORK/gui" "$WORK/backend"

# 1) Extract both AppImages.
(cd "$WORK/gui" && "$STUDIO_IMG" --appimage-extract >/dev/null 2>&1)
(cd "$WORK/backend" && "$BACKEND_IMG" --appimage-extract >/dev/null 2>&1)
GDIR="$WORK/gui/squashfs-root"
BDIR="$WORK/backend/squashfs-root"
test -f "$GDIR/usr/bin/unsloth-studio" || { ls "$GDIR" >&2; echo "no gui binary" >&2; exit 1; }
test -f "$BDIR/payload.tar.zst" || { echo "no backend payload" >&2; exit 1; }

# 2) Ship the backend payload inside the desktop image.
mkdir -p "$GDIR/usr/share/unslothplus"
cp "$BDIR/payload.tar.zst" "$GDIR/usr/share/unslothplus/payload.tar.zst"

# 3) Wrapper AppRun: launch GUI; ensure our backend root + pointer file.
cat > "$GDIR/AppRun" <<'EOF'
#!/bin/sh
# UnslothPlus Desktop wrapper: launches the GUI and points the desktop's
# studio-home pointer at our bundled patched backend (isolated, reversible).
set -eu

HERE="$(cd "$(dirname "$0")" && pwd -P)"
PAYLOAD="$HERE/usr/share/unslothplus/payload.tar.zst"
VERSION="1.5.8"
INSTALL_ROOT="${XDG_DATA_HOME:-$HOME/.local/share}/UnslothPlus"
BACKEND_DIR="$INSTALL_ROOT/backend-$VERSION"
VENV="$BACKEND_DIR/studio-home/unsloth_studio"
POINTER="$HOME/.unsloth/desktop_studio_home"

if [ ! -f "$VENV/pyvenv.cfg" ]; then
  echo "[UnslothPlus Desktop] First run: extracting the backend (one-off)..."
  TMP="$(mktemp -d)"
  tar --zstd -xpf "$PAYLOAD" -C "$TMP"
  mkdir -p "$BACKEND_DIR"
  rm -rf "$BACKEND_DIR/studio-home" "$BACKEND_DIR/python313"
  mv "$TMP/studio-home" "$BACKEND_DIR/studio-home"
  mv "$TMP/python313" "$BACKEND_DIR/python313"
  rm -rf "$TMP"
  ln -sfn "$BACKEND_DIR/python313/bin/python3.13" "$VENV/bin/python"
  sed -i "s|^home = .*|home = $BACKEND_DIR/python313/bin|" "$VENV/pyvenv.cfg"
  grep -rlI "__UNSLOTHPLUS_VENV__" "$VENV/bin" 2>/dev/null | while read -r f; do
    sed -i "s|__UNSLOTHPLUS_VENV__|$VENV|g" "$f"
  done
fi

# Pointer bookkeeping: set ours, restore whatever was there on exit.
PREV=""
if [ -f "$POINTER" ]; then PREV="$(cat "$POINTER" 2>/dev/null || true)"; fi
WAS_PRESENT=0
[ -f "$POINTER" ] && WAS_PRESENT=1
mkdir -p "$(dirname "$POINTER")"
printf %s "$BACKEND_DIR/studio-home" > "$POINTER"
export UNSLOTH_DESKTOP_CHOSEN_STUDIO_HOME=1
export UNSLOTHPLUS_DESKTOP_BACKEND="$BACKEND_DIR/studio-home"

restore() {
  if [ "$WAS_PRESENT" = "1" ]; then printf %s "$PREV" > "$POINTER"
  else rm -f "$POINTER"; fi
}
trap restore EXIT INT TERM

# Engines: point our backend tree at the bundled hybrid engines.
mkdir -p "$BACKEND_DIR/studio-home/engines"

# Chain into the stock AppRun (WebKit/GTK env + hooks) as a child, so the
# pointer is restored when the app exits.
"$HERE/AppRun.wrapped" "$@"
restore
EOF
chmod +x "$GDIR/AppRun"

# 4) Repack with the AppImage runtime (same runtime the studio AppImage used).
RT="$BDIR/runtime-x86_64"  # backend AppImage ships its runtime? No: backend AppImage used the runtime at build time; keep our stored copy.
RT_STORE="$UP/appimage/runtime-x86_64"
[ -f "$RT_STORE" ] || { echo "missing runtime $RT_STORE" >&2; exit 1; }
rm -f "$WORK/UnslothPlus.sqfs" "$OUT"
mksquashfs "$GDIR" "$WORK/UnslothPlus.sqfs" -noappend -comp xz -processors 16 -quiet
cat "$RT_STORE" "$WORK/UnslothPlus.sqfs" > "$OUT"
chmod +x "$OUT"
ls -lh "$OUT"
echo "DESKTOP_ASSEMBLED=$OUT"
