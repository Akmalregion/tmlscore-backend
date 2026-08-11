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


def test_spa_has_financial_profile_view():
    # Phase 2.2: the SPA exposes the GET /financial-profile aggregate as a view.
    resp = client.get("/")
    assert 'data-view="financial-profile"' in resp.text
    assert 'id="view-financial-profile"' in resp.text
    assert 'id="fp-score-snapshot"' in resp.text
    assert 'id="fp-income"' in resp.text
    assert 'id="fp-debt"' in resp.text
    assert 'id="fp-net-worth"' in resp.text
    assert 'id="fp-savings"' in resp.text
    assert 'id="fp-discipline"' in resp.text
    assert 'id="fp-depth"' in resp.text
    assert 'id="fp-islamic"' in resp.text
    js = client.get("/static/js/app.js")
    assert "async function loadFinancialProfile" in js.text
    assert "function renderFinancialProfile" in js.text
    assert "async function fpKvRows" in js.text or "function fpKvRows" in js.text


def test_spa_financial_profile_is_informational_not_offer():
    # Phase 2.2: the islamic-factors card must not present itself as a product.
    resp = client.get("/")
    assert "axborot uchun" in resp.text
    assert "mahsulot taklifi emas" in resp.text


def test_spa_score_view_has_ml_secondary_readout():
    # Phase 2.2: rule-v1 stays the primary score; ML is a secondary readout only.
    resp = client.get("/")
    assert 'id="score-ml-secondary"' in resp.text
    js = client.get("/static/js/app.js")
    assert "async function loadScoreMLSecondary" in js.text
    assert "function renderScoreMLSecondary" in js.text
    assert "ML qo'shimcha" in js.text


def test_spa_score_quicklinks_exist():
    # Phase 2.2: score view links to profile / health / recommendations views.
    resp = client.get("/")
    assert 'id="score-quicklinks"' in resp.text
    assert 'data-goto="financial-profile"' in resp.text
    assert 'data-goto="health"' in resp.text
    assert 'data-goto="recommendations"' in resp.text
    js = client.get("/static/js/app.js")
    assert "data-goto" in js.text
    assert "switchView(goto.dataset.goto)" in js.text



def test_spa_has_islamic_finance_view():
    # Phase 5: the Islamic Finance view wires the /islamic + /zakat APIs.
    resp = client.get("/")
    assert 'data-view="islamic"' in resp.text
    assert 'id="view-islamic"' in resp.text
    assert 'id="islamic-status"' in resp.text
    assert 'id="islamic-zakat-calc"' in resp.text
    assert 'id="islamic-zakat-annual"' in resp.text
    assert 'id="islamic-zakat-form"' in resp.text
    assert 'id="islamic-zakat-payments"' in resp.text
    assert 'id="islamic-products"' in resp.text
    assert 'id="murabaha-calculator"' in resp.text
    assert 'id="murabaha-form"' in resp.text
    assert 'id="murabaha-result"' in resp.text
    assert 'id="murabaha-save-box"' in resp.text
    assert 'id="ijara-calculator"' in resp.text
    assert 'id="ijara-form"' in resp.text
    assert 'id="ijara-result"' in resp.text
    assert 'id="ijara-save-box"' in resp.text
    assert 'id="islamic-contracts"' in resp.text


def test_static_js_has_islamic_logic():
    js = client.get("/static/js/app.js")
    assert "async function loadIslamic" in js.text
    assert "async function loadShariahStatus" in js.text
    assert "async function loadIslamicZakat" in js.text
    assert "async function loadIslamicZakatPayments" in js.text
    assert "async function loadIslamicProducts" in js.text
    assert "async function runMurabahaQuote" in js.text
    assert "async function runIjaraQuote" in js.text
    assert "async function saveMurabahaDraft" in js.text
    assert "async function saveIjaraDraft" in js.text
    assert "async function loadIslamicContracts" in js.text
    assert "async function submitZakatPayment" in js.text
    assert "islamic: loadIslamic" in js.text


def test_spa_islamic_murabaha_labels_profit_not_interest():
    # Phase 5: Murabaha markup is a disclosed "profit"/"ustama", never an
    # "interest rate" ("foiz stavkasi"). Riba-free framing is expected.
    resp = client.get("/")
    start = resp.text.index('id="murabaha-calculator"')
    end = resp.text.index('id="ijara-calculator"')
    murabaha = resp.text[start:end]
    assert "Ustama (profit)" in murabaha
    assert "foiz stavkasi" not in murabaha
    assert "interest rate" not in murabaha
    assert "Foizsiz (riba-free)" in murabaha


def test_spa_islamic_disclaimers_visible():
    # Phase 5: every calculator is illustrative — no approval/offer framing.
    resp = client.get("/")
    start = resp.text.index('id="view-islamic"')
    end = resp.text.index('id="view-recommendations"')
    islamic = resp.text[start:end]
    assert "ta'limiy" in islamic
    assert "bank tasdig'i (approval) emas" in islamic
    assert "tasdiqlangan kredit emas" in islamic
    assert "taklif (offer) emas" in islamic
    assert 'id="islamic-contracts"' in islamic


def test_spa_islamic_quicklink_from_profile():
    # Phase 2.2 card (fp-islamic) now links into the full Islamic view.
    resp = client.get("/")
    assert 'data-goto="islamic"' in resp.text


def test_static_js_score_forecast_has_disclaimer():
    # Phase 2.3: the light projection reuses /recommendations/score-forecast and
    # is explicitly labelled illustrative — never a guarantee. No fabricated
    # factor reasons appear next to it.
    resp = client.get("/")
    assert 'id="forecast-box"' in resp.text
    assert 'id="forecast-box-reco"' in resp.text
    js = client.get("/static/js/app.js")
    assert "async function loadForecast" in js.text
    assert "/recommendations/score-forecast" in js.text
    assert "taxminiy" in js.text
    assert "kafolat emas" in js.text


def test_spa_has_contract_governance_banner_and_filter():
    # Phase 5: the contracts card shows the simulated-governance banner and the
    # admin status filter; the disclaimers must never suggest real funding.
    resp = client.get("/")
    assert 'id="governance-banner"' in resp.text
    assert 'id="contracts-admin-filter"' in resp.text
    assert "bank qarori" in resp.text
    assert "fatvo" in resp.text
    assert "moliyalashtirish (funding) emas" in resp.text
    assert "Tasdiqlangan (sim)" in resp.text
    assert "Rad etilgan" in resp.text


def test_static_js_has_governance_actions_and_status_labels():
    # Phase 5: JS hooks for the status machine + admin review + audit history.
    js = client.get("/static/js/app.js")
    assert "CONTRACT_STATUS_META" in js.text
    assert "function renderIslamicContractRow" in js.text
    assert "async function submitContract" in js.text
    assert "async function cancelContract" in js.text
    assert "async function adminTransitionContract" in js.text
    assert "async function loadContractHistory" in js.text
    assert "/islamic/admin/contracts" in js.text
    assert "/islamic/contracts/${id}/submit" in js.text
    assert "/islamic/contracts/${id}/cancel" in js.text
    assert "/islamic/admin/contracts/${id}/transition" in js.text
    assert "data-contract-admin" in js.text
    assert "data-contract-history" in js.text
    assert "approved_sim" in js.text
    assert "under_review" in js.text
    # Rejection requires a note in the UI too.
    assert "Rad etish uchun izoh majburiy" in js.text


def test_spa_has_closed_beta_banner():
    # Phase 6: global dismissible closed-beta banner with a dismiss button.
    resp = client.get("/")
    assert 'id="beta-banner"' in resp.text
    assert 'id="beta-banner-dismiss"' in resp.text
    assert 'class="beta-banner"' in resp.text


def test_spa_closed_beta_banner_unifies_disclaimers():
    # Phase 6: the banner carries every existing "informational, not approval"
    # disclaimer so a new user sees them on every screen, not just deep pages.
    resp = client.get("/")
    start = resp.text.index('id="beta-banner"')
    end = resp.text.index('id="beta-banner-dismiss"')
    banner = resp.text[start:end]
    assert "litsenziyali kredit byuro balli emas" in banner
    assert "bank tasdig'i emas" in banner
    assert "approved_sim" in banner
    assert "ta'limiy" in banner


def test_spa_has_closed_beta_auth_disclaimers():
    # Phase 6: auth screen shows the demo-account note + beta note up front.
    resp = client.get("/")
    assert 'class="demo-hint-note"' in resp.text
    assert 'class="beta-note"' in resp.text
    assert "closed beta" in resp.text.lower()


def test_spa_has_onboarding_checklist_card():
    # Phase 6: fresh users get a short "next steps" card on the dashboard.
    resp = client.get("/")
    assert 'id="onboarding-card"' in resp.text
    assert 'class="card onboarding-card hidden"' in resp.text
    assert 'data-goto="transactions"' in resp.text
    assert 'data-goto="score"' in resp.text


def test_spa_has_score_empty_state():
    # Phase 6: before the first calculation the score hero explains the next step.
    resp = client.get("/")
    assert 'id="score-empty"' in resp.text
    assert "Ballni yangilash" in resp.text


def test_static_js_has_closed_beta_wiring():
    # Phase 6 JS hooks: banner dismissal (localStorage), onboarding show/hide,
    # score empty-state toggle, and delegated [data-goto] for dynamic buttons.
    js = client.get("/static/js/app.js")
    assert "BETA_BANNER_LS" in js.text
    assert "localStorage.setItem" in js.text
    assert "function maybeShowOnboarding" in js.text
    assert "function setScoreEmpty" in js.text
    assert "e.target.closest('[data-goto]')" in js.text
    # Empty-state CTAs added for fresh users.
    assert "birinchi tranzaksiyani qo'shing" in js.text
    assert "Ball hali hisoblanmagan" in js.text


def test_spa_has_phase7_public_launch_ui():
    # Phase 7: the demo hint + passport field get ids so /meta can hide them,
    # the auth footer carries the legal links + support contact, and the
    # cache-busting version was bumped.
    resp = client.get("/")
    assert 'id="demo-hint"' in resp.text
    assert 'id="passport-field"' in resp.text
    assert 'id="passport-input"' in resp.text
    assert 'id="auth-support-email"' in resp.text
    assert 'href="/terms"' in resp.text
    assert 'href="/privacy"' in resp.text
    assert 'class="auth-legal"' in resp.text
    assert "static/css/style.css?v=10" in resp.text
    assert "static/js/app.js?v=10" in resp.text


def test_spa_passport_field_is_optional_when_hidden():
    # Hiding the passport field must never block form submission: the input is
    # no longer `required`.
    resp = client.get("/")
    assert 'name="passport_number" placeholder="AA1234567"' in resp.text
    assert 'name="passport_number" placeholder="AA1234567" required' not in resp.text


def test_static_js_has_phase7_meta_wiring():
    # Phase 7 JS hooks: /meta is loaded on DOMContentLoaded and drives the demo
    # chips / passport field / beta banner visibility.
    js = client.get("/static/js/app.js")
    assert "const META" in js.text
    assert "async function loadMeta" in js.text
    assert "function applyMetaUi" in js.text
    assert "loadMeta();" in js.text
    assert "META.collect_passport" in js.text
    assert "META.demo_mode" in js.text
    assert "auth-support-email" in js.text
    assert "passport-field" in js.text
    assert "demo-hint" in js.text


