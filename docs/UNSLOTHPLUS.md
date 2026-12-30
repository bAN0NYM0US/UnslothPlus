# UnslothPlus fork — scope and sync

This repo (`bAN0NYM0US/UnslothPlus`, branch `unslothplus`) is the Unsloth+ home —
an independent (non-fork) repository migrated from the former
`bAN0NYM0US/unsloth` fork (pending deletion by the owner). It is the Unsloth+ test-build
tree: Unsloth Studio updated to the latest Strata engine, with Project Maya model
support dispatched through Strata shape engines, and the default llama.cpp engine
enhanced with Avalon (a llama.cpp fork with GPU/RAM expert caching for MoE models).
It tracks `unslothai/unsloth`
`main` via the sync workflow; the `main` branch of this fork is kept identical to
upstream so merges stay clean.

## What differs from upstream

- **Strata engine updated**: `Strata.version` 0.2.28 → 0.2.46 in
  `studio/backend/core/inference/engine_strata.py` (installer hash re-pinned;
  `UNSLOTHPLUS_STRATA_FEED` env override for a local feed file).
- **Managed Maya engine**: `engine_maya.py` rewritten — Maya is no longer
  attach-only. GLM-5.3/Flash and MiniMax-M3.1 packs are served through Strata's
  server (`serve/glm_kind.py` / `mm3_kind.py` in the Strata terminal) from the
  `maya` / `maya-mm3` shape components; the backend generates the run config
  (prepared pack beside the shards, or `UNSLOTHPLUS_GLM_PACK` /
  `UNSLOTHPLUS_MM3_PACK`). Text only: pictures, logprobs, logit_bias (MM3) and
  OpenAI-style penalties are refused with a 400 until translated.
- **Avalon-enhanced default engine**: when a bundled Avalon `llama-server` is
  present (`<studio root>/engines/avalon/`, or `UNSLOTHPLUS_AVALON_PATH`), the
  default GGUF/llama.cpp engine prefers it over the stock runtime; explicit
  custom-path pins (`LLAMA_SERVER_PATH`, `UNSLOTH_LLAMA_CPP_PATH`, the in-app
  custom folder) still win, and `UNSLOTHPLUS_DISABLE_AVALON=1` opts out. Avalon
  (upstream `freriadoc/Avalon`, monitored like Strata/Maya — no fork) keeps MoE
  experts in a GPU cache grown from free VRAM plus a RAM tier, with hosted-MoE
  CPU/GPU overlap and MTP speculation; it is built per-backend (ROCm/HIP here,
  Metal on macOS later). This repo only routes to it.
- **Creation engine (image/video) RDNA2 hardening**: MiniMax-H3 on RDNA2/Vulkan
  corrupts via ggml flash-attention (auto-probe is speed-only) and video VAE decode.
  For H3 models on Vulkan+RDNA2 (gfx103x) the backend now strips flash-attention
  requests and keeps the video VAE on CPU (`h3_rdna2_vulkan_safety`), in both the
  sd-cli and sd-server command builders; a post-generation mean/std black-frame
  check (`frame_health.py`) retries once with the same seed and safer flags when an
  output comes out black (also catches rare HIP blacks). sd.cpp pin refreshed to
  `master-982-0518b34-ufd67052`. Benchmarks: `benchmarks/minimax-h3-results.md`
  in the project tree (image: encoder-on-CPU + offload fastest; video: ship
  Q4_K_M protected quant on HIP — Q5_K_M corrupts stochastically on RDNA2).
- **Fork-local IQ1 types (64/65/66)**: the IQ1_M test pack's experts use
  IQ1_XS/IQ1_XXS (and the fork also defines IQ1_XXXS). Support lives in the Strata
  patch `.unslothplus/patches/strata-unslothplus.patch` (quant table, CPU/GPU
  kernels, grids), applied to upstream Strata by the engine monitor workflow —
  there is intentionally no Strata/Maya fork. This repo only routes to it (shape
  component `strata-q4-lite` 0.1.97, built locally/​by the monitor).
- **Pack-beside intake/launch** (terminal side, same patch): a prepared pack next
  to a qwen4exp trunk GGUF, and complete single-file qwen4exp GGUFs (pack prepared
  on the fly), launch as custom Qwen4 builds.
- **Updates come from this repo**: `unsloth studio update` defaults to installing
  from the local checkout when run from one (VCS/local installs also skip the
  PyPI version check in `utils/update_status.py`). UnslothPlus-source trees skip
  the PyPI check entirely (`unslothplus_source`), the AppImage refuses PyPI
  self-update in its CLI guard, and the desktop updater endpoint in
  `tauri.conf.json` points at `bAN0NYM0US/UnslothPlus` releases (signing key is
  still upstream's, so desktop auto-apply stays inert until we mint our own).
  The desktop updater workflows publish to `github.repository` — i.e. here.

## Branding

User-facing strings say **Unsloth+** ("Unsloth+ Studio", "Unsloth+ UI Backend",
page title, i18n product names). Internal identifiers deliberately keep the
`unsloth` name — the Python package, `unsloth_cli`, `UNSLOTH_*` env vars and
`~/.unsloth` paths are functional contracts (imports, data dirs) and renaming
them would break installs and existing user data.

## Platforms: Linux and macOS only

Windows installers/scripts (`*.ps1`, `*.bat`), Windows-only tests, Tauri Windows
assets and Windows CI jobs are removed. Some Windows code paths remain as inert
branches/shims in the backend (they never execute on Linux/macOS and removing them
blind would risk the supported platforms); the Strata engine entry now refuses
non-Linux/macOS systems. Re-running `.unslothplus/resync.py` after an upstream
merge re-applies the purge to newly added Windows files.

## Keeping in sync with upstream

`.github/workflows/sync-upstream.yml` (daily cron + manual dispatch) merges
`upstream/main` into `unslothplus`, re-applies branding/purge via
`.unslothplus/resync.py`, smoke-compiles the patched files, and pushes.
GitHub disables scheduled workflows in forks by default — enable Actions in the
fork once. If upstream changes the patched engine files semantically and the

## Versioning (X.Y.Z)

`.unslothplus/version.txt` holds the UnslothPlus version; the three components
are independent counters (no resets), bumped by
`.unslothplus/bump_version.py <x|y|z>`:

- **X** — Unsloth (`unslothai/unsloth`) upstream updates; bumped automatically
  by `sync-upstream.yml` whenever a merge actually brings new upstream commits.
- **Y** — Avalon / Strata / Maya upstream updates; bumped automatically by
  `monitor-engines.yml` whenever a rebuild happens.
- **Z** — UnslothPlus fixes/features; bump manually before committing:
  `python3 .unslothplus/bump_version.py z` and include `version.txt`.

Launch build v1.3.1: v1.0.0 latest Unsloth, v1.1.0 Strata update, v1.2.0 Maya
hybrid, v1.2.1 Usage tracker, v1.3.1 Avalon engine.

## Engine monitor (Strata/Maya/Avalon upstream)

`.github/workflows/monitor-engines.yml` watches `Niko1221/Strata`,
`mw00/project-maya` and `freriadoc/Avalon` against
`.unslothplus/upstream-pins.txt` (every 6 hours). When any moves it rebuilds
the engines from upstream + the patch (ROCm dev container, rx6000/RDNA archs),
packages the `strata-q4-lite` component, Maya binaries and Avalon's
`llama-server` as a workflow artifact and release bundle, refreshes the patch
and pins, bumps Y, and pushes that commit here. A patch that no longer applies
fails the workflow loudly —
refresh `.unslothplus/patches/strata-unslothplus.patch` by hand (apply upstream
changes to a Strata checkout, `git diff > patch`) and push. If upstream changes the patched engine files semantically and the
merge conflicts, the workflow fails; resolve locally:

```sh
git fetch upstream
git merge upstream/main        # resolve conflicts in engine_strata.py / engine_maya.py
python3 .unslothplus/resync.py
python3 -m py_compile studio/backend/core/inference/engine_strata.py \
                      studio/backend/core/inference/engine_maya.py
git push origin unslothplus
```

## Test build (AppImage)

Built outside this repo (UnslothPlus project): the patched backend + hybrid
Strata env (terminal 0.1.96, release components, locally built engines incl.
`strata-q4-lite` 0.1.97 with IQ1_XS/XXS support, Maya shape components) packaged
as an AppImage that extracts side-by-side and launches with
`UNSLOTH_STUDIO_HOME` pointing at its own tree. The installed Unsloth is never
modified by it.
