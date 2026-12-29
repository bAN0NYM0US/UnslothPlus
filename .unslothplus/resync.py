#!/usr/bin/env python3
"""UnslothPlus fork resync: re-apply the fork's branding + Windows purge after merging upstream.

Idempotent. Run after `git merge upstream/main` (the sync workflow does this in CI):
  python3 .unslothplus/resync.py

What it re-applies:
  * user-facing rebrand: "Unsloth Studio" -> "Unsloth+ Studio", "Unsloth UI Backend" ->
    "Unsloth+ UI Backend", <title>Unsloth</title> -> Unsloth+, i18n product names. Internal
    identifiers (the `unsloth` package, `unsloth_cli`, UNSLOTH_* env vars, ~/.unsloth paths)
    are functional and deliberately unchanged.
  * Windows purge: deletes *.ps1/*.bat, Windows-only test files, Tauri Windows assets, and
    strips windows jobs from CI workflows (Linux/macOS only fork).

It does NOT rewrite code logic: if upstream changed engine_strata.py/engine_maya.py semantics,
resolve the merge conflicts by hand (see docs/UNSLOTHPLUS.md).
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "node_modules", "dist", "__pycache__", ".unslothplus"}
TEXT_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".html", ".json", ".md", ".yml", ".yaml", ".toml", ".sh", ".txt", ".jinja", ".jinja2"}


def rebrand() -> int:
    import re
    changed = 0
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix not in TEXT_SUFFIXES:
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        orig = text
        text = text.replace("Unsloth UI Backend", "Unsloth+ UI Backend")
        text = text.replace("Unsloth Studio", "Unsloth+ Studio")
        if path.name == "index.html":
            text = text.replace("<title>Unsloth</title>", "<title>Unsloth+</title>")
        if "/locales/" in str(path):
            text = re.sub(r'(\b(?:product|studioLabel|unsloth):\s*)"Unsloth"', r'\1"Unsloth+"', text)
        if text != orig:
            path.write_text(text, encoding="utf-8")
            changed += 1
    print(f"rebrand: {changed} files")
    return changed


def git_ls(pred):
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    return [p for p in out if pred(p)]


def git_rm(paths):
    if paths:
        subprocess.run(["git", "rm", "-qf", "--ignore-unmatch", "-r", "--", *paths], cwd=ROOT, check=True)
        print(f"purge: removed {len(paths)} files")


def purge_files():
    git_rm(git_ls(lambda p: p.endswith((".ps1", ".bat"))))
    for d in ("scripts/windows_sac_probe", "studio/src-tauri/windows", "tests/studio_setup_ps1"):
        if (ROOT / d).exists():
            git_rm(git_ls(lambda p, d=d: p == d or p.startswith(d + "/")))
    git_rm(git_ls(lambda p: p in (
        "studio/src-tauri/tauri.windows.conf.json",
        "studio/src-tauri/src/windows_error_boxes.rs",
        "studio/src-tauri/src/windows_job.rs",
    )))
    git_rm(git_ls(lambda p: ("tests/" in p or p.startswith("tests/")) and "windows" in p.lower()
                   and p.endswith(".py") and "windows_console_stub" not in p))


def is_win(x) -> bool:
    return "windows" in str(x).lower()


def strip_workflows():
    try:
        import yaml
    except ImportError:
        print("purge: pyyaml missing, skipping workflow strip (pip install pyyaml)")
        return
    wf = ROOT / ".github/workflows"
    deleted = stripped = 0
    for f in sorted(wf.glob("*.yml")):
        try:
            doc = yaml.safe_load(f.read_text())
        except Exception:
            continue
        if not isinstance(doc, dict) or not isinstance(doc.get("jobs"), dict):
            continue
        jobs = doc["jobs"]
        dropped = set()
        for name, job in list(jobs.items()):
            if not isinstance(job, dict):
                continue
            ro = job.get("runs-on")
            strat = job.get("strategy") or {}
            matrix = strat.get("matrix") or {}
            drop = is_win(ro) if ro is not None else False
            if isinstance(matrix, dict):
                for key in ("os", "runner", "platform", "label"):
                    v = matrix.get(key)
                    if isinstance(v, list) and v:
                        new = [x for x in v if not is_win(x)]
                        if len(new) != len(v):
                            matrix[key] = new
                            if not new:
                                drop = True
                inc = matrix.get("include")
                if isinstance(inc, list) and inc:
                    new = [e for e in inc if not (isinstance(e, dict) and any(is_win(e.get(k, "")) for k in ("os", "runner", "platform", "label")))]
                    if len(new) != len(inc):
                        matrix["include"] = new
                        if not new and not any(isinstance(matrix.get(k), list) and matrix[k] for k in ("os", "runner", "platform", "label")):
                            drop = True
            if drop:
                dropped.add(name)
        grew = True
        while grew:
            grew = False
            for name, job in list(jobs.items()):
                if name in dropped or not isinstance(job, dict):
                    continue
                needs = job.get("needs")
                lst = [needs] if isinstance(needs, str) else list(needs or [])
                if any(d in dropped for d in lst):
                    dropped.add(name)
                    grew = True
        if not dropped and all(not isinstance(j, dict) or not ((j.get("strategy") or {}).get("matrix")) for j in jobs.values()):
            continue
        # write back only if something was dropped or a matrix changed: cheap check via dropped set + re-dump compare is
        # complex; dump when dropped non-empty, otherwise leave the file untouched.
        if not dropped:
            # matrix-only strips were applied above in-memory; persist them by dumping when any matrix lost entries:
            # detect by re-reading: simplest is to always dump files whose text contains a windows runner/matrix entry.
            if not any(is_win(x) for x in f.read_text().splitlines() if "runs-on" in x or "windows-" in x):
                continue
        for name in dropped:
            jobs.pop(name, None)
        for job in jobs.values():
            if isinstance(job, dict) and "needs" in job:
                n = job["needs"]
                lst = [n] if isinstance(n, str) else list(n)
                lst = [x for x in lst if x not in dropped]
                if lst:
                    job["needs"] = lst[0] if len(lst) == 1 and isinstance(n, str) else lst
                else:
                    del job["needs"]
        if not jobs:
            subprocess.run(["git", "rm", "-qf", "--", str(f.relative_to(ROOT))], cwd=ROOT, check=True)
            deleted += 1
            continue
        text = yaml.safe_dump(doc, sort_keys=False, default_flow_style=False, width=10**9)
        text = text.replace("\ntrue:", "\non:", 1)
        if text.startswith("true:"):
            text = "on:" + text[len("true:"):]
        f.write_text(text)
        stripped += 1
    print(f"purge: workflows stripped {stripped}, deleted {deleted}")


if __name__ == "__main__":
    rebrand()
    purge_files()
    strip_workflows()
    print("RESYNC DONE")
