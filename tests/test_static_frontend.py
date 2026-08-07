"""Tests for the single-page dashboard served by the FastAPI app.

These are pure-request tests: the root endpoint and the /static assets do not
touch PostgreSQL, Redis or any rate-limit store, so they run anywhere.
"""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_serves_the_spa_html():
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "TMLScore" in resp.text
    assert 'id="view-auth"' in resp.text
    assert 'id="view-shell"' in resp.text


def test_static_css_is_served():
    resp = client.get("/static/css/style.css")
    assert resp.status_code == 200
    assert "text/css" in resp.headers["content-type"]
    assert ".auth-wrap" in resp.text


def test_static_js_is_served():
    resp = client.get("/static/js/app.js")
    assert resp.status_code == 200
    assert resp.text.startswith("/* ============ TMLScore")
    assert "loadDashboard" in resp.text
    assert "switchView" in resp.text
