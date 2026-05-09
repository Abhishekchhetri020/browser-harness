"""Real-browser integration tests for the v0.4.x primitives.

Hermes flagged set_select and wait_for_load(auto_handle_dialogs) as
"theatrical" because the unit tests mock the JS payload. These tests use
an actual headless Chromium to exercise the real behavior.

Skipped by default — opt in with BH_INTEGRATION=1. Spawns a fresh
Chromium per session via launch_browser, so they don't touch any real
user profile.
"""
import json
import os
import socket
import time
import urllib.request
from pathlib import Path

import pytest

from browser_harness import _browsers


pytestmark = pytest.mark.skipif(
    os.environ.get("BH_INTEGRATION") != "1",
    reason="integration tests opt-in via BH_INTEGRATION=1",
)


@pytest.fixture(scope="session")
def headless_chromium():
    """Spawn a fresh headless Chromium for the whole test session."""
    detected = _browsers.detect_browsers()
    chrome = detected.get("chrome")
    if not chrome or not chrome["installed"]:
        pytest.skip("no Chrome/Chromium binary installed for integration tests")

    info = _browsers.launch_browser("chrome", headless=True, fresh_profile=True)
    ready = _browsers.verify_browser_ready(info["cdp_url"], timeout=15)
    if not ready["ready"]:
        _browsers.kill_browser(info["pid"], force=True)
        pytest.skip(f"Chromium did not respond within 15s")

    yield info
    _browsers.kill_browser(info["pid"], force=True)


@pytest.fixture
def harness_session(headless_chromium, monkeypatch):
    """Each test gets BU_NAME/BU_CDP_URL pointing at the session Chromium."""
    monkeypatch.setenv("BU_NAME", "integration_test")
    monkeypatch.setenv("BU_CDP_URL", headless_chromium["cdp_url"])
    return headless_chromium


def _serve_html_fixture(html: str, port: int):
    """Tiny HTTP fixture server. Returns (server, url)."""
    import http.server, threading
    served = {"html": html}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(served["html"].encode())
        def log_message(self, *a): pass

    server = http.server.HTTPServer(("127.0.0.1", port), H)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server, f"http://127.0.0.1:{port}/"


def _free_port_for_fixture():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# --- Real wait_for_load(auto_handle_dialogs) test against a real confirm() ---

CONFIRM_HTML = """
<!doctype html>
<title>confirm-test</title>
<body>
<div id="status">waiting</div>
<script>
  // Trigger a confirm() shortly after load. document.readyState becomes
  // "complete" but the dialog blocks the JS thread — exactly the condition
  // wait_for_load(auto_handle_dialogs="accept") is designed to handle.
  setTimeout(() => {
    const ans = confirm("integration test — accept me");
    document.getElementById("status").textContent = ans ? "ACCEPTED" : "CANCELED";
  }, 200);
</script>
</body>
"""


def test_wait_for_load_auto_handle_dialogs_accepts_real_confirm(harness_session):
    """Real-browser proof that auto_handle_dialogs=accept dismisses a real
    JS confirm() and the status div reads ACCEPTED."""
    port = _free_port_for_fixture()
    server, url = _serve_html_fixture(CONFIRM_HTML, port)
    try:
        # We need to drive the harness through the CLI since the fixture
        # spawned its own daemon. Use subprocess with env.
        import subprocess
        result = subprocess.run(
            ["browser-harness", "-c",
             "import time, os; "
             "os.environ['BH_ALLOW_SENSITIVE_JS']='1'; "
             f"new_tab({url!r}); "
             "wait_for_load(timeout=8, auto_handle_dialogs='accept'); "
             "time.sleep(0.5); "
             "print(js('document.getElementById(\\'status\\').textContent'))"],
            env={**os.environ},
            capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"
        assert "ACCEPTED" in result.stdout
    finally:
        server.shutdown()


# --- Real set_select test against a real select2 widget ---

SELECT2_HTML = """
<!doctype html>
<html><head>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/select2@4.1.0/dist/css/select2.min.css">
<script src="https://cdn.jsdelivr.net/npm/jquery@3.7.1/dist/jquery.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/select2@4.1.0/dist/js/select2.min.js"></script>
</head><body>
<select id="sel">
  <option value="">-- pick --</option>
  <option value="1">Alpha</option>
  <option value="2">Beta</option>
  <option value="3">Gamma</option>
</select>
<div id="readout">unset</div>
<script>
  $(document).ready(function() {
    $('#sel').select2();
    $('#sel').on('change', function() {
      const txt = $(this).find('option:selected').text();
      document.getElementById('readout').textContent = 'select2-saw:' + txt;
    });
  });
</script>
</body></html>
"""


def test_set_select_drives_real_select2_widget(harness_session):
    """Real select2 widget — verify set_select fires both the underlying
    <select> change AND the visible widget update."""
    port = _free_port_for_fixture()
    server, url = _serve_html_fixture(SELECT2_HTML, port)
    try:
        import subprocess
        result = subprocess.run(
            ["browser-harness", "-c",
             "import time, os; "
             "os.environ['BH_ALLOW_SENSITIVE_JS']='1'; "
             f"new_tab({url!r}); "
             "wait_for_load(timeout=8); "
             "time.sleep(2.0); "  # let select2 init fully
             "out = set_select('#sel', label='Beta'); "
             "print('SET:', out); "
             "time.sleep(0.5); "
             "print('READOUT:', js('document.getElementById(\\'readout\\').textContent'))"],
            env={**os.environ}, capture_output=True, text=True, timeout=45,
        )
        assert result.returncode == 0, f"stderr: {result.stderr[:500]}"
        # Both signals must fire: the widget recognized the change, AND
        # the visible state matches selectedText
        assert "select2-saw:Beta" in result.stdout
        assert "'widget': 'select2'" in result.stdout
        assert "'visibleText': 'Beta'" in result.stdout
    finally:
        server.shutdown()
