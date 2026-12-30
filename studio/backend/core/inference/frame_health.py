# SPDX-License-Identifier: AGPL-3.0-only
# Copyright 2026-present the Unsloth AI Inc. team. All rights reserved.
# UnslothPlus: cheap post-generation blank-frame detector for MiniMax-H3.
#
# On RDNA2 the H3 diffusion kernels (Vulkan generic FA/VAE paths and, rarely,
# HIP too) intermittently produce pure-black outputs that still exit 0. A
# mean/std check on one frame catches those so the caller can retry once with
# the same seed. Anything unreadable returns None (never blocks a result).

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Genuine night/dark scenes sit well above this; corrupt blacks measure ~0/0.
_MAX_MEAN = 4.0
_MAX_STDDEV = 4.0


def _image_is_blank(path: Path) -> Optional[bool]:
    try:
        from PIL import Image, ImageStat
    except Exception:  # noqa: BLE001 -- detector is best-effort only
        return None
    try:
        with Image.open(path) as img:
            stat = ImageStat.Stat(img.convert("L"))
            mean = float(stat.mean[0])
            stddev = float(stat.stddev[0])
    except Exception:  # noqa: BLE001
        logger.debug("frame_health: could not read %s", path, exc_info=True)
        return None
    return mean <= _MAX_MEAN and stddev <= _MAX_STDDEV


def _video_midframe(video_path: Path) -> Optional[Path]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    seek = 0.5
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            proc = subprocess.run(
                [ffprobe, "-v", "error", "-show_entries", "format=duration",
                 "-of", "json", str(video_path)],
                capture_output=True, text=True, timeout=20, check=False,
            )
            duration = float(json.loads(proc.stdout or "{}").get("format", {}).get("duration") or 0)
            if duration > 0:
                seek = max(0.0, duration / 2.0)
        except Exception:  # noqa: BLE001 -- fall back to the fixed offset
            pass
    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    tmp.close()
    try:
        proc = subprocess.run(
            [ffmpeg, "-y", "-v", "error", "-ss", f"{seek:.3f}", "-i", str(video_path),
             "-frames:v", "1", tmp.name],
            capture_output=True, timeout=60, check=False,
        )
        return Path(tmp.name) if proc.returncode == 0 else None
    except Exception:  # noqa: BLE001
        return None


def output_is_blank(path: str | Path, *, video: bool = False) -> Optional[bool]:
    """True/False when measurable, None when it cannot be judged."""
    p = Path(path)
    if not p.is_file():
        return None
    if not video:
        return _image_is_blank(p)
    frame = _video_midframe(p)
    if frame is None:
        return None
    try:
        return _image_is_blank(frame)
    finally:
        try:
            frame.unlink(missing_ok=True)
        except OSError:
            pass
