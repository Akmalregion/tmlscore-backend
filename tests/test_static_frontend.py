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


def test_spa_has_csv_import_ui():
    resp = client.get("/")
    assert "id=\"csv-import-card\"" in resp.text
    assert "id=\"csv-file-input\"" in resp.text
    assert "id=\"btn-csv-upload\"" in resp.text
    assert "id=\"csv-import-history\"" in resp.text


def test_spa_has_net_worth_stat():
    resp = client.get("/")
    assert "id=\"stat-nw\"" in resp.text


def test_static_js_has_csv_import_logic():
    resp = client.get("/static/js/app.js")
    assert "async function uploadCsv" in resp.text
    assert "async function loadCsvImportHistory" in resp.text


def test_static_js_has_single_loadsms():
    resp = client.get("/static/js/app.js")
    # Phase 1 fix: the duplicate empty loadSMS definitions were collapsed.
    assert resp.text.count("async function loadSMS") == 1


def test_spa_has_financial_health_view():
    resp = client.get("/")
    assert 'id="view-health"' in resp.text
    assert 'id="health-overall"' in resp.text
    assert 'id="health-pillars"' in resp.text
    assert 'data-view="health"' in resp.text
    js = client.get("/static/js/app.js")
    assert "async function loadHealth" in js.text
    assert "renderHealthPillars" in js.text


def test_spa_has_score_explainability_ui():
    resp = client.get("/")
    assert 'id="score-summary"' in resp.text
    assert 'id="score-checklist"' in resp.text
    assert 'id="score-ranking"' in resp.text
    assert 'id="history-list"' in resp.text
    js = client.get("/static/js/app.js")
    assert "renderScoreChecklist" in js.text
    assert "renderScoreRanking" in js.text
    assert "renderScoreSummary" in js.text
    assert "renderScoreHistory" in js.text


def test_spa_score_bands_use_850_max():
    # The score is 300-850 (FICO-like); the old 900 band header must be gone.
    resp = client.get("/")
    assert "300 – 850" in resp.text
    assert "300 – 900" not in resp.text


def test_static_js_recent_transactions_newest_at_end():
    # Phase 3 fix: "So'nggi tranzaksiyalar" shows transactions oldest -> newest so
    # the most recent one appears at the END of the list (bank-statement style).
    # The API still returns newest-first; the chronological helper reverses it
    # before rendering, and the fix applies to both the dashboard mini-card and
    # the full transactions view.
    js = client.get("/static/js/app.js")
    assert "const txnChronological" in js.text
    assert "renderMiniTransactions(txnChronological" in js.text
    assert "renderTransactions(txnChronological" in js.text

