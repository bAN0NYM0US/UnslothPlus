# Release packages

Build version is X.Y.Z in `../version.txt` (X = Unsloth upstream,
Y = Avalon/Strata/Maya, Z = UnslothPlus features/fixes).

| Format | Target | Built where |
| --- | --- | --- |
| AppImage (`UnslothPlus-x86_64.AppImage`) | any Linux x86_64 | here (`build_appimage.sh`) |
| `.deb` | Debian / Ubuntu | here, via `nfpm.yaml` (`nfpm package -p deb`) |
| `.rpm` | Fedora / RHEL-family | here, via `nfpm.yaml` (`nfpm package -p rpm`) |
| Arch (`PKGBUILD`) | Arch Linux | `makepkg` on Arch (the PKGBUILD is generated here; first build should be smoke-tested on an Arch machine/VM) |
| macOS `.dmg`/`.pkg` | macOS (Apple Silicon) | **must build on macOS** — a GitHub `macos-14` runner or a real Mac. The Avalon Metal engine also builds there. Signing/notarization needs an Apple Developer certificate; unsigned builds run with Gatekeeper friction. |

The deb/rpm/Arch packages install the AppImage payload itself (to `/opt`
or `/usr/lib`) plus a small `/usr/bin/unslothplus` launcher — one artifact,
every distro. Runtime deps (fuse mounts for AppImage) are declared in the
package metadata.
