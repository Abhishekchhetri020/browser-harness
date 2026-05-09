"""Append-only NDJSON audit log for security-sensitive harness calls.

Best-effort: never raises; failures are silently dropped so auditing can't break
the harness. Lives at ~/.browser-harness/audit.log."""
import json, os, time
from pathlib import Path

LOG_DIR = Path.home() / ".browser-harness"
LOG_PATH = LOG_DIR / "audit.log"


def audit(event, **fields):
    """Append one NDJSON line to ~/.browser-harness/audit.log."""
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        rec = {"ts": time.time(), "event": event, "pid": os.getpid(),
               "bu_name": os.environ.get("BU_NAME", "default"), **fields}
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, default=str) + "\n")
    except Exception:
        pass
