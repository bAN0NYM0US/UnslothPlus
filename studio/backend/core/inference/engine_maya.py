# SPDX-License-Identifier: AGPL-3.0-only
# Copyright 2026-present the Unsloth AI Inc. team. All rights reserved.
# UnslothPlus hybrid: Project Maya is a managed engine here. Studio does not build Maya from
# source; the Maya shape engines (maya, maya-mm3, ...) ride in the Strata env's component
# folder (components/shapes/<shape>/, packaged by UnslothPlus) and Strata serve drives them
# over the shared --serve protocol (serve/glm_kind.py, serve/mm3_kind.py in the Terminal).
# Upstream Unsloth recognised Maya only as an externally-run server ("attach"); this managed
# form is the UnslothPlus change.

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from .engine_specs import Command, Launch, ServerEngine, register

# engine_strata is imported lazily inside the methods: engine_specs imports this module at its
# end, and engine_strata imports engine_specs at its top, so a top-level import here can see a
# partially initialized engine_strata when it happens to be imported first.

_ARCH_FAMILY = {"glm5-next": "glm", "minimax-m3": "mm3"}
_PACK_ENV = {"glm": "UNSLOTHPLUS_GLM_PACK", "mm3": "UNSLOTHPLUS_MM3_PACK"}
_PACK_HINT = {
    "glm": "prepare its pack with Project Maya's tools (tools/iq_pack.py for GLM-5.3-Flash, "
           "tools/strata/glm_dsa_pack.py for GLM-5.3) beside the shards, or set "
           "UNSLOTHPLUS_GLM_PACK to the pack folder",
    "mm3": "prepare its pack with Project Maya's tools (tools/iq_pack.py) beside the shards, "
           "or set UNSLOTHPLUS_MM3_PACK to the pack folder",
}


def _strata_env() -> Path:
    from .engine_install import installed

    info = installed("strata")
    if info is None:
        raise RuntimeError("Install Strata (the UnslothPlus hybrid env) before loading a Maya model.")
    return Path(info["path"])


def _inspect(selected: Path) -> dict:
    """Strata's own intake plan for the files (the hybrid Terminal recognises the Maya archs)."""
    from utils.native_path_leases import redact_native_paths

    from .engine_strata import _cli, _homes

    env_path = _strata_env()
    env = {**_homes(env_path), "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run(
        [*_cli(env_path), "models", "import", "--plan", "--output", "json", "--", str(selected)],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    if done.returncode:
        detail = redact_native_paths((done.stderr or "").strip())[-1200:]
        raise ValueError(detail or "Strata could not inspect the selected Maya model files.")
    try:
        plan = json.loads(done.stdout)
    except ValueError:
        raise ValueError("Strata could not inspect the selected Maya model files.")
    return plan if isinstance(plan, dict) else {}


def _pack_for(selected: Path, family: str) -> Path | None:
    override = (os.environ.get(_PACK_ENV[family]) or "").strip()
    if override:
        pack = Path(override).expanduser().absolute()
        return pack if pack.is_dir() else None
    folder = selected if selected.is_dir() else selected.parent
    for cand in (folder / "pack", folder / "glm-pack", folder):
        if (cand / "index.txt").is_file() or (cand / "native_experts.txt").is_file():
            return cand
    return None


def _family_and_pack(selected: Path) -> tuple[str, Path]:
    plan = _inspect(selected)
    arch = str((plan.get("metadata") or {}).get("architecture") or "")
    family = _ARCH_FAMILY.get(arch)
    if family is None:
        raise ValueError(
            "The Project Maya engine (UnslothPlus) serves GLM-5.3/GLM-5.3-Flash (glm5-next) and "
            f"MiniMax-M3.1-Flash (minimax-m3) packs; this model's architecture is {arch or 'unknown'}. "
            "Load it with the Strata engine instead."
        )
    pack = _pack_for(selected, family)
    if pack is None:
        raise ValueError(f"No prepared pack found for this {family} model: {_PACK_HINT[family]}.")
    return family, pack


class Maya(ServerEngine):
    id = "maya"
    name = "Project Maya"
    version = "1.2.45"
    managed = True
    formats = ("gguf", "exl3")
    systems = ("Linux", "Windows")
    gpu_platforms = ("cuda", "rocm")
    exact_token_count = True
    sets_device_mask = True
    picks_context = True
    stop_timeout = 60.0
    fingerprint = ("/health", lambda body: body.get("service") == "strata")
    prompt_progress = True

    def install(self, env_path, run, progress):
        # The Maya engines ride in the Strata env's shape components (pre-seeded by the
        # UnslothPlus installer); there is nothing to download or build here.
        progress("installing", "Installing Project Maya (bundled shape engines)")
        Path(env_path, "bin").mkdir(parents=True, exist_ok=True)

    def check_model(self, model_dir, config) -> None:
        if model_dir is None:
            return
        selected = Path(getattr(config, "gguf_file", None) or model_dir).expanduser().absolute()
        _family_and_pack(selected)

    def command(self, launch: Launch) -> Command:
        from .engine_install import gpu_platform
        from .engine_strata import _cli, _homes

        strata_env = _strata_env()
        family, pack = _family_and_pack(Path(launch.model_path))
        ctx = int(launch.context or 32768)
        if family == "glm":
            arch = "glm5-next"
            args = ["--glm-pack", str(pack), "--max-context", str(ctx),
                    "--expert-cache", "auto", "--prefill", "auto", "--kv", "int8"]
        else:
            arch = "minimax-m3"
            args = ["--pack", str(pack), "--max-context", str(ctx), "--kv-cache", "int8"]
        cfg = {
            "exe": f"component:strata-{family}",
            "arch": arch,
            "args": args,
            "cwd": str(pack.parent),
            "backend": gpu_platform(),
            "model_name": launch.served_name,
            "tokenizer": str(pack / "tokenizer"),
            "gpu": [int(g) for g in launch.gpu_ids],
        }
        cfg_path = Path(launch.workdir) / "maya-strata-config.json"
        cfg_path.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
        env = {**_homes(strata_env), "STRATA_API_KEY": launch.key, "PYTHONIOENCODING": "utf-8"}
        return Command(
            [
                *[str(c) for c in _cli(strata_env)],
                "serve",
                "--engine", "strata",
                "--config", str(cfg_path),
                "--host", "127.0.0.1",
                "--port", str(launch.port),
                "--gpu", ",".join(str(g) for g in launch.gpu_ids),
            ],
            env=env,
            cwd=str(launch.workdir),
        )

    def ready(self, health, get) -> bool:
        return (
            isinstance(health, dict) and health.get("status") == "ok" and bool(health.get("loaded"))
        )

    def served_context(self, health, get) -> int:
        context = health.get("max_context") if isinstance(health, dict) else None
        return context if type(context) is int and context > 0 else 0

    def count_tokens(self, post, model, body) -> int:
        from .engine_strata import _count_message

        messages = body.get("messages")
        if messages is None:
            messages = [{"role": "user", "content": body.get("prompt", "")}]
        system = "\n\n".join(
            m["content"]
            for m in messages
            if m.get("role") == "system" and isinstance(m.get("content"), str)
        )
        request = {
            "model": model,
            "messages": [_count_message(m) for m in messages if m.get("role") != "system"],
        }
        template = body.get("chat_template_kwargs") or {}
        if template.get("enable_thinking") is False:
            request["thinking"] = {"type": "disabled"}
        elif effort := template.get("reasoning_effort") or body.get("reasoning_effort"):
            request["output_config"] = {"effort": effort}
        elif template.get("enable_thinking"):
            request["thinking"] = {"type": "enabled"}
        if system:
            request["system"] = system
        if body.get("tools"):
            request["tools"] = [
                {
                    "name": tool["function"].get("name"),
                    "description": tool["function"].get("description", ""),
                    "input_schema": tool["function"].get("parameters") or {"type": "object"},
                }
                for tool in body["tools"]
                if isinstance(tool, dict) and isinstance(tool.get("function"), dict)
            ]
        return int(post("/v1/messages/count_tokens", request)["input_tokens"])


register(Maya())
