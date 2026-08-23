"""Playwright-parity features added in v0.7.0: save_pdf, export/import_session,
block_requests, allow_downloads, hover_ref, drag_ref."""

import json
from unittest.mock import patch

import pytest

from browser_harness import helpers, snapshot


# --- save_pdf ---

def test_save_pdf_writes_decoded_bytes(tmp_path):
    pdf_path = str(tmp_path / "out.pdf")
    with patch("browser_harness.helpers.cdp",
               return_value={"data": "JVBERi0xLjQK"}):  # b"%PDF-1.4\n"
        out = helpers.save_pdf(pdf_path)
    assert out == pdf_path
    assert open(pdf_path, "rb").read() == b"%PDF-1.4\n"


def test_save_pdf_passes_options():
    seen = []

    def fake_cdp(method, **kw):
        seen.append((method, kw))
        return {"data": ""}

    with patch("browser_harness.helpers.cdp", side_effect=fake_cdp):
        helpers.save_pdf(landscape=True, print_background=False, scale=1.5)
    method, kw = seen[0]
    assert method == "Page.printToPDF"
    assert kw["landscape"] is True
    assert kw["printBackground"] is False
    assert kw["scale"] == 1.5


# --- export_session / import_session ---

def _patch_runtime_for_export(cookies):
    def fake_cdp(method, **kw):
        if method == "Network.getCookies":
            return {"cookies": cookies}
        return {}
    return fake_cdp


def test_export_session_shape(tmp_path):
    cookies = [{"name": "sid", "value": "abc", "domain": "example.com"}]
    evals = iter(['"https://example.com"',
                  '{"a": "1", "b": "2"}',   # localStorage
                  '{"c": "3"}'])            # sessionStorage
    with patch("browser_harness.helpers.cdp",
               side_effect=_patch_runtime_for_export(cookies)), \
         patch("browser_harness.helpers._runtime_evaluate",
               side_effect=lambda *a, **k: next(evals)):
        res = helpers.export_session(str(tmp_path / "state.json"))

    assert res["ok"] is True
    assert res["cookies"] == 1
    assert res["localStorage_keys"] == 2
    state = json.load(open(tmp_path / "state.json"))
    assert state["origin"] == "https://example.com"
    assert state["cookies"][0]["name"] == "sid"
    assert state["localStorage"]["b"] == "2"


def test_import_session_restores_and_reloads(tmp_path):
    state = {
        "origin": "https://example.com",
        "cookies": [{"name": "sid", "value": "abc"}],
        "localStorage": {"token": "t1"},
        "sessionStorage": {},
    }
    p = tmp_path / "state.json"
    p.write_text(json.dumps(state))
    calls = []
    evals = []

    def fake_cdp(method, **kw):
        calls.append((method, kw))
        return {}

    def fake_eval(expr, **kw):
        evals.append(expr)
        return "complete"

    with patch("browser_harness.helpers.cdp", side_effect=fake_cdp), \
         patch("browser_harness.helpers._runtime_evaluate", side_effect=fake_eval):
        res = helpers.import_session(str(p))

    methods = [m for m, _ in calls]
    assert res == {"ok": True, "cookies_restored": 1, "storage_stores": 1}
    assert "Network.setCookies" in methods
    assert "Page.reload" in methods
    # localStorage items must be set via evaluate before reload happens
    assert any("localStorage.setItem" in e for e in evals)


def test_import_session_without_cookies_skips_setCookies(tmp_path):
    p = tmp_path / "state.json"
    p.write_text(json.dumps({"origin": "x", "cookies": [],
                             "localStorage": {}, "sessionStorage": {}}))
    calls = []
    with patch("browser_harness.helpers.cdp",
               side_effect=lambda m, **kw: calls.append(m) or {}), \
         patch("browser_harness.helpers._runtime_evaluate", return_value="complete"):
        helpers.import_session(str(p), reload_page=False)
    assert "Network.setCookies" not in calls
    assert "Page.reload" not in calls


# --- block_requests ---

def test_block_requests_enables_network_and_sets_urls():
    calls = []
    with patch("browser_harness.helpers.cdp",
               side_effect=lambda m, **kw: calls.append((m, kw)) or {}):
        res = helpers.block_requests(["*doubleclick.net*", "*analytics*"])
    assert res == {"ok": True, "blocked_patterns": ["*doubleclick.net*", "*analytics*"]}
    assert ("Network.enable", {}) in calls
    assert ("Network.setBlockedURLs",
            {"urls": ["*doubleclick.net*", "*analytics*"]}) in calls


def test_block_requests_empty_clears():
    calls = []
    with patch("browser_harness.helpers.cdp",
               side_effect=lambda m, **kw: calls.append(kw) or {}):
        helpers.block_requests([])
    assert calls[-1] == {"urls": []}


# --- allow_downloads ---

def test_allow_downloads_creates_dir_and_sets_behavior(tmp_path):
    target = tmp_path / "dl"
    calls = []
    with patch("browser_harness.helpers.cdp",
               side_effect=lambda m, **kw: calls.append((m, kw)) or {}):
        out = helpers.allow_downloads(str(target))
    assert out == str(target.resolve())
    assert target.exists()
    method, kw = calls[0]
    assert method == "Browser.setDownloadBehavior"
    assert kw["behavior"] == "allow"
    assert kw["downloadPath"] == str(target.resolve())


# --- hover_ref / drag_ref ---

def _fake_cdp_for_refs(coords=(100, 80)):
    def fake_cdp(method, **kw):
        if method == "DOM.resolveNode":
            return {"object": {"objectId": "obj1"}}
        if method == "Runtime.callFunctionOn":
            return {"result": {"value": {"x": coords[0], "y": coords[1]}}}
        return {}
    return fake_cdp


def test_hover_ref_dispatches_mouse_moved_at_center():
    with patch("browser_harness.snapshot.H.cdp",
               side_effect=_fake_cdp_for_refs()), \
         patch("browser_harness.snapshot._resolve_ref_to_object_id",
               return_value="obj1"):
        res = snapshot.hover_ref("r42")
    assert res == {"ok": True, "hovered": "r42", "x": 100, "y": 80}


def test_hover_ref_stale_ref_errors():
    with patch("browser_harness.snapshot._resolve_ref_to_object_id",
               return_value=None):
        res = snapshot.hover_ref("r999")
    assert res["ok"] is False
    assert "stale" in res["error"]


def test_drag_ref_full_mouse_sequence():
    seqs = [
        {"result": {"value": {"x": 10, "y": 10}}},   # source center
        {"result": {"value": {"x": 50, "y": 60}}},   # target center
    ]
    events = []

    def fake_cdp(method, **kw):
        if method == "Runtime.callFunctionOn":
            return seqs.pop(0)
        if method == "Input.dispatchMouseEvent":
            events.append((kw["type"], kw["x"], kw["y"]))
        return {}

    with patch("browser_harness.snapshot.H.cdp", side_effect=fake_cdp), \
         patch("browser_harness.snapshot._resolve_ref_to_object_id",
               return_value="obj"):
        res = snapshot.drag_ref("rA", "rB", steps=4)

    assert res == {"ok": True, "from": [10, 10], "to": [50, 60]}
    types = [e[0] for e in events]
    assert types[0] == "mouseMoved"
    assert types[1] == "mousePressed"
    assert types[-1] == "mouseReleased"
    moved = [(x, y) for t, x, y in events if t == "mouseMoved"][1:]
    assert len(moved) == 4
    assert moved[-1] == (50, 60)


def test_drag_ref_requires_target_or_coords():
    with patch("browser_harness.snapshot._resolve_ref_to_object_id",
               return_value="obj"), \
         patch("browser_harness.snapshot.H.cdp", return_value={
             "result": {"value": {"x": 1, "y": 1}}}):
        res = snapshot.drag_ref("rA")
    assert res["ok"] is False
    assert "target_ref or x+y" in res["error"]
