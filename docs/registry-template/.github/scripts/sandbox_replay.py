"""CI sandbox replay: spawns a fresh headless Chromium, replays each PR'd
skill against it, fails if any step diverges.

Reads skill dir paths (skills/<host>/<intent>/) on stdin. For each:
  1. Stage the skill into a temp BH_AGENT_WORKSPACE
  2. Stage the trace.json into a temp BH_LEARN_DIR
  3. Spawn fresh Chromium via launch_browser (fresh_profile, headless)
  4. BU_NAME + BU_CDP_URL point at the spawned Chromium
  5. browser-harness ensures the daemon is attached
  6. replay_skill(host, intent) — must return ok=True
  7. Tear down

Local-only mode is enforced via BH_LOCAL_ONLY=1 (set in the workflow env)
so a malicious skill PR can't exfiltrate via http_get. The fresh Chromium
also has zero auth state — skills that need login will fail-closed.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

from browser_harness import _browsers


def replay_one(skill_dir: pathlib.Path) -> bool:
    parts = skill_dir.parts
    if len(parts) < 3:
        print(f"::error::unexpected skill dir shape: {skill_dir}")
        return False
    host, intent = parts[1], parts[2]
    print(f"\n=== sandbox-replay {host}/{intent} ===")

    skill_py = skill_dir / "skill.py"
    trace_json = skill_dir / "trace.json"
    if not skill_py.is_file():
        print(f"::error::missing {skill_py}")
        return False
    if not trace_json.is_file():
        print(f"::warning::no trace.json — skipping replay for {host}/{intent}")
        return True   # static-checks already validated; nothing to replay

    # Stage to temp dirs
    ws = pathlib.Path(tempfile.mkdtemp(prefix="bh-sandbox-ws-"))
    learn = pathlib.Path(tempfile.mkdtemp(prefix="bh-sandbox-learn-"))
    sd = ws / "domain-skills" / host
    ld = learn / host
    sd.mkdir(parents=True)
    ld.mkdir(parents=True)
    shutil.copy(skill_py, sd / f"{intent}.py")
    shutil.copy(trace_json, ld / f"{intent}.json")

    # Spawn headless Chromium
    info = _browsers.launch_browser("chromium", headless=True, fresh_profile=True)
    print(f"  spawned {info['name']} pid={info['pid']} port={info['port']}")
    ready = _browsers.verify_browser_ready(info["cdp_url"], timeout=15)
    if not ready["ready"]:
        print("::error::Chromium did not respond on /json/version within 15s")
        _browsers.kill_browser(info["pid"], force=True)
        return False
    print(f"  Chromium ready: {ready['browser']} (took {ready['elapsed']}s)")

    env = {
        **os.environ,
        "BU_NAME": f"sandbox-{host}-{intent}",
        "BU_CDP_URL": info["cdp_url"],
        "BH_LEARN_DIR": str(learn),
        "BH_AGENT_WORKSPACE": str(ws),
        "BH_LOCAL_ONLY": "1",
    }
    cmd = [
        "browser-harness", "-c",
        "import sys; from browser_harness.helpers import replay_skill; "
        f"r = replay_skill({host!r}, {intent!r}); "
        "print(r); "
        "sys.exit(0 if r['ok'] else 1)",
    ]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)
    print(proc.stdout)
    if proc.returncode != 0:
        print(f"::error::replay failed for {host}/{intent}")
        if proc.stderr:
            print(f"  stderr: {proc.stderr[:500]}")
        ok = False
    else:
        print(f"  replay ok")
        ok = True

    _browsers.kill_browser(info["pid"], force=True)
    shutil.rmtree(ws, ignore_errors=True)
    shutil.rmtree(learn, ignore_errors=True)
    return ok


def main() -> int:
    dirs = [pathlib.Path(line.strip()) for line in sys.stdin if line.strip()]
    if not dirs:
        print("no skill dirs piped in")
        return 0
    failures = 0
    for d in dirs:
        if not replay_one(d):
            failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
