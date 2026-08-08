"""End-to-end tests for the Step 9 ML module (require live PostgreSQL).

These tests exercise /ml: admin-only training that registers a versioned model
in ``ml_models``, the model registry, per-user risk predictions stored in
``ai_predictions``, prediction history, and auth/ownership isolation. They use
an in-memory rate-limit store and skip when PostgreSQL is not reachable.
"""

import uuid
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from app.auth.security import hash_password
from app.ai.train import default_model_type
from app.core.rate_limit import MemoryRateLimitStore, rate_limiter
from app.db.database import SessionLocal
from app.main import app
from app.models.ml_model import MLModel
from app.models.transaction import Transaction
from app.models.user import User

PASSWORD = "SecurePass123!"


@pytest.fixture(scope="session", autouse=True)
def _require_db():
    """Skip the whole module when PostgreSQL is unavailable."""
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - the point is to detect DB absence
        pytest.skip("PostgreSQL is not reachable", allow_module_level=True)


@pytest.fixture(autouse=True)
def _hermetic_rate_limits():
    """Fresh in-memory rate-limit store for every test (no Redis needed)."""
    original = rate_limiter.store
    rate_limiter.store = MemoryRateLimitStore()
    yield
    rate_limiter.store = original


@pytest.fixture()
def client():
    return TestClient(app)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _unique_email() -> str:
    return f"ml.{uuid.uuid4().hex[:12]}@test.io"


def _user_payload(email: str) -> dict:
    return {
        "first_name": "ML",
        "last_name": "Pipeline",
        "email": email,
        "phone": "+998901234567",
        "birth_date": "1995-05-10",
        "passport_number": f"ML{uuid.uuid4().hex[:8].upper()}",
        "monthly_income": 5_000_000,
        "employment_status": "employed",
        "password": PASSWORD,
    }


def _register(client, email=None):
    email = email or _unique_email()
    resp = client.post("/auth/register", json=_user_payload(email))
    assert resp.status_code == 201, resp.text
    return email, resp.json()


def _login(client, email: str) -> str:
    resp = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _months_back(months: int) -> datetime:
    """Return a datetime on the 15th of the month ``months`` months ago.

    The current month (``months == 0``) is capped at today so the integration
    tests never write future-dated transactions into the live database — those
    would sort above newly added transactions and scramble the "recent
    transactions" list in the UI.
    """
    now = datetime.now()
    index = now.month - 1 - months
    year = now.year + index // 12
    month = index % 12 + 1
    day = min(now.day, 15) if months == 0 else 15
    return now.replace(
        year=year, month=month, day=day, hour=12, minute=0, second=0, microsecond=0
    )


def _create_user_in_db(email=None) -> int:
    """Create a fresh (no-history) user directly in the database."""
    with SessionLocal() as session:
        user = User(
            first_name="ML",
            last_name="Seed",
            email=email or _unique_email(),
            phone="+998901234567",
            birth_date=date(1995, 5, 10),
            passport_number=f"ML{uuid.uuid4().hex[:8].upper()}",
            monthly_income=5_000_000,
            employment_status="employed",
            hashed_password=hash_password(PASSWORD),
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        return user.id


def _seed_good_user(income: int = 5_000_000, expense: int = 1_000_000) -> int:
    """Create a user with 6 months of disciplined income -> low risk (>=720)."""
    user_id = _create_user_in_db()
    with SessionLocal() as session:
        for months_back in (5, 4, 3, 2, 1, 0):
            when = _months_back(months_back)
            session.add(
                Transaction(
                    user_id=user_id,
                    amount=income,
                    transaction_type="income",
                    transaction_date=when,
                )
            )
            session.add(
                Transaction(
                    user_id=user_id,
                    amount=expense,
                    transaction_type="expense",
                    transaction_date=when,
                )
            )
        session.commit()
    return user_id


def _clear_ml_state():
    """Wipe predictions and the model registry so tests are deterministic."""
    with SessionLocal() as session:
        session.execute(text("DELETE FROM ai_predictions"))
        session.execute(text("DELETE FROM ml_models"))
        session.commit()


def _registered_models_count() -> int:
    with SessionLocal() as session:
        return session.scalar(select(func.count()).select_from(MLModel)) or 0


def _promote_admin(email: str):
    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.email == email))
        user.role = "admin"
        session.commit()


def _ensure_model(client):
    """Make sure at least one model is registered (train on demand)."""
    if _registered_models_count() == 0:
        for _ in range(5):
            _seed_good_user()
        for _ in range(7):
            _create_user_in_db()
        admin_email, _ = _register(client)
        _promote_admin(admin_email)
        resp = client.post("/ml/train", headers=_headers(_login(client, admin_email)))
        assert resp.status_code == 201, resp.text


# ---------------------------------------------------------------------------
# Training, registry, prediction flow
# ---------------------------------------------------------------------------


def test_predict_before_any_model_returns_409(client):
    _clear_ml_state()
    email, _ = _register(client)
    token = _login(client, email)

    resp = client.post("/ml/predict", headers=_headers(token))
    assert resp.status_code == 409
    assert "ml/train" in resp.json()["detail"]


def test_train_and_registry_require_admin(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    assert client.post("/ml/train", headers=headers).status_code == 403
    assert client.get("/ml/models", headers=headers).status_code == 403
    assert client.get("/ml/models/ml-v1", headers=headers).status_code == 403


def test_train_registers_version_and_predictions_flow(client):
    _clear_ml_state()
    for _ in range(5):
        _seed_good_user()
    for _ in range(7):
        _create_user_in_db()

    admin_email, _ = _register(client)
    _promote_admin(admin_email)
    admin_token = _login(client, admin_email)

    # --- train ---
    resp = client.post("/ml/train", headers=_headers(admin_token))
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["version"] == "ml-v1"
    assert data["model_type"] == default_model_type()
    assert data["training_rows"] >= 12
    assert len(data["features"]) == 13
    assert 0.0 <= data["metrics"]["accuracy"] <= 1.0
    assert data["metrics"]["feature_importances"]

    # --- registry ---
    models = client.get("/ml/models", headers=_headers(admin_token))
    assert models.status_code == 200
    assert models.json()[0]["version"] == "ml-v1"

    one = client.get("/ml/models/ml-v1", headers=_headers(admin_token))
    assert one.status_code == 200
    assert one.json()["model_type"] == default_model_type()
    assert (
        client.get("/ml/models/ml-v99", headers=_headers(admin_token)).status_code
        == 404
    )

    # --- user prediction ---
    user_email, _ = _register(client)
    user_token = _login(client, user_email)
    pred = client.post("/ml/predict", headers=_headers(user_token))
    assert pred.status_code == 201, pred.text
    pred_data = pred.json()
    assert pred_data["prediction"] in {"good", "attention"}
    assert 0.0 <= pred_data["confidence"] <= 100.0
    assert pred_data["model_version"] == "ml-v1"

    # --- history ---
    history = client.get("/ml/predictions", headers=_headers(user_token))
    assert history.status_code == 200
    history_data = history.json()
    assert history_data["total"] >= 1
    pred_id = history_data["items"][0]["id"]

    one_pred = client.get(f"/ml/predictions/{pred_id}", headers=_headers(user_token))
    assert one_pred.status_code == 200
    assert one_pred.json()["id"] == pred_id


def test_train_with_explicit_model_type(client):
    pytest.importorskip("xgboost")
    _clear_ml_state()
    for _ in range(5):
        _seed_good_user()
    for _ in range(7):
        _create_user_in_db()

    admin_email, _ = _register(client)
    _promote_admin(admin_email)
    admin_token = _login(client, admin_email)

    resp = client.post(
        "/ml/train?model_type=xgboost", headers=_headers(admin_token)
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["version"] == "ml-v1"
    assert data["model_type"] == "xgboost"

    # Unknown backends are rejected by FastAPI query validation (422).
    assert (
        client.post(
            "/ml/train?model_type=random_forest", headers=_headers(admin_token)
        ).status_code
        == 422
    )


def test_single_class_training_error_maps_to_400(client, monkeypatch):
    """TrainingError (e.g. only one risk class in the data) must yield a clean
    400, not an unhandled 500."""
    from app.ai.train import TrainingError

    import app.api.ml as ml_api

    email, _ = _register(client)
    _promote_admin(email)
    admin_token = _login(client, email)

    def _boom(db, *, model_type=None):
        raise TrainingError("only one risk class present in the training data")

    monkeypatch.setattr(ml_api, "run_training", _boom)
    resp = client.post("/ml/train", headers=_headers(admin_token))
    assert resp.status_code == 400
    assert "risk class" in resp.json()["detail"]


def test_predictions_are_ownership_scoped(client):
    _ensure_model(client)

    email1, _ = _register(client)
    token1 = _login(client, email1)
    resp = client.post("/ml/predict", headers=_headers(token1))
    assert resp.status_code == 201, resp.text
    pred_id = resp.json()["id"]

    email2, _ = _register(client)
    token2 = _login(client, email2)

    listing = client.get("/ml/predictions", headers=_headers(token2)).json()
    assert listing["total"] == 0
    assert listing["items"] == []

    assert (
        client.get(f"/ml/predictions/{pred_id}", headers=_headers(token2)).status_code
        == 404
    )

    # The owner can still see it.
    assert (
        client.get(f"/ml/predictions/{pred_id}", headers=_headers(token1)).status_code
        == 200
    )


def test_scorecard_lr_training_points_and_drift(client):
    """scorecard_lr training, per-feature points, and the PSI drift endpoint."""
    _clear_ml_state()
    for _ in range(5):
        _seed_good_user()
    for _ in range(7):
        _create_user_in_db()

    admin_email, _ = _register(client)
    _promote_admin(admin_email)
    admin_token = _login(client, admin_email)

    resp = client.post(
        "/ml/train?model_type=scorecard_lr", headers=_headers(admin_token)
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["model_type"] == "scorecard_lr"
    assert data["metrics"]["ks"] is not None
    assert data["metrics"]["iv"]
    assert data["metrics"]["collinearity"]
    assert data["metrics"]["score_distribution"]["props"]
    assert data["metrics"]["scorecard"]["scale"]["score_min"] == 300.0

    # The prediction response carries the additive “why this score” breakdown.
    user_email, _ = _register(client)
    user_token = _login(client, user_email)
    pred = client.post("/ml/predict", headers=_headers(user_token))
    assert pred.status_code == 201, pred.text
    points = pred.json().get("scorecard_points")
    assert points is not None
    assert "constant" in points
    assert points["items"]
    assert 300.0 <= points["score"] <= 850.0

    # Drift compares the live population against the training baseline.
    drift = client.get("/ml/drift", headers=_headers(admin_token))
    assert drift.status_code == 200, drift.text
    drift_data = drift.json()
    assert drift_data["version"] == data["version"]
    assert drift_data["status"] in {"good", "monitor", "action"}
    assert drift_data["psi"] >= 0.0
    assert drift_data["bins"]

