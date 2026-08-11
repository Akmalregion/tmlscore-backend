"""TMLScore API entrypoint."""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from sqlalchemy import text

from app.api.categories import router as categories_router
from app.api.budgets import router as budgets_router
from app.api.cards import router as cards_router
from app.api.credit_scores import router as credit_scores_router
from app.api.dashboard import router as dashboard_router
from app.api.debts import router as debts_router
from app.api.disputes import router as disputes_router
from app.api.exports import router as exports_router
from app.api.financial_health import router as financial_health_router
from app.api.financial_profile import router as financial_profile_router
from app.api.financial_report import router as financial_report_router
from app.api.imports import router as imports_router
from app.api.islamic import router as islamic_router
from app.api.loans import router as loans_router
from app.api.ml import router as ml_router
from app.api.net_worth import router as net_worth_router
from app.api.profile import router as profile_router
from app.api.recommendations import router as recommendations_router
from app.api.savings import router as savings_router
from app.api.sms import router as sms_router
from app.api.transactions import router as transactions_router
from app.api.tools import router as tools_router
from app.api.users import router as users_router
from app.api.zakat import router as zakat_router
from app.auth.router import router as auth_router
from app.core.config import settings
from app.core.logging import setup_logging
from app.db.database import engine
from app.telegram_bot.main import start_bot, stop_bot

# Structured JSON logging must be configured before anything logs.
setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown events."""
    # Startup
    import asyncio
    asyncio.create_task(start_bot())
    yield
    # Shutdown
    await stop_bot()


# Interactive API docs are a developer convenience; public production hides
# them (and the OpenAPI schema) to shrink the attack surface. The SPA and all
# tests keep working because nothing depends on /docs at runtime.
_DOCS_ENABLED = settings.APP_ENV != "production"

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    debug=settings.DEBUG,
    lifespan=lifespan,
    docs_url="/docs" if _DOCS_ENABLED else None,
    redoc_url="/redoc" if _DOCS_ENABLED else None,
    openapi_url="/openapi.json" if _DOCS_ENABLED else None,
)

class NoCacheStaticMiddleware(BaseHTTPMiddleware):
    """Keep frontend assets fresh: browser must revalidate /static, /uploads and /.

    Without this, users could keep seeing stale CSS/JS after a deploy. Combined
    with ETag/Last-Modified this gives cheap 304s when nothing changed and
    instant propagation when files are updated.
    """

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        if path.startswith("/static/") or path.startswith("/uploads/") or path == "/":
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Set baseline security response headers on every response.

    - ``X-Content-Type-Options: nosniff`` — stop browsers MIME-sniffing
      responses (the biggest static-file attack class for a SPA).
    - ``X-Frame-Options: DENY`` — the app must never be embedded in a frame
      (clickjacking protection).
    - ``Referrer-Policy: strict-origin-when-cross-origin`` — keeps the URL
      path off cross-origin referrers while preserving same-origin referrers.
    - ``Strict-Transport-Security`` is only sent over HTTPS; in production we
      assume a TLS-terminating reverse proxy, so the header is applied there
      too (and never on plain-HTTP development servers).
    """

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if request.url.scheme == "https" or settings.APP_ENV == "production":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        return response


# CORS: allow only explicitly configured origins (frontend later).
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(NoCacheStaticMiddleware)
app.add_middleware(SecurityHeadersMiddleware)

# The profile router must be registered before the admin /users router so that
# /users/me is not captured by the /users/{user_id} path parameter.
app.include_router(profile_router)
app.include_router(users_router)
app.include_router(auth_router)
app.include_router(categories_router)
app.include_router(budgets_router)
app.include_router(cards_router)
app.include_router(transactions_router)
app.include_router(imports_router)
app.include_router(loans_router)
app.include_router(dashboard_router)
app.include_router(credit_scores_router)
app.include_router(recommendations_router)
app.include_router(debts_router)
app.include_router(disputes_router)
app.include_router(exports_router)
app.include_router(savings_router)
app.include_router(sms_router)
app.include_router(zakat_router)
app.include_router(islamic_router)
app.include_router(net_worth_router)
app.include_router(tools_router)
app.include_router(financial_health_router)
app.include_router(financial_profile_router)
app.include_router(financial_report_router)
app.include_router(ml_router)

# Serve uploaded files (avatars, CSV imports, ...) as static content.
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")

# Single-page web dashboard (login, score gauge, transactions, ML, ...).
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def home():
    """Serve the single-page dashboard."""
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/health")
def health(response: Response):
    """Health check endpoint; returns 503 when the database is unreachable."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as e:  # noqa: BLE001 - health probe must never raise
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable", "database": "disconnected", "error": str(e)}


@app.get("/meta")
def meta():
    """Public, auth-free metadata the SPA uses to adapt the UI.

    - ``app_env`` — 'development' | 'production'.
    - ``demo_mode`` — False hides the demo-account chips and the "demo" badge
      on public deployments.
    - ``collect_passport`` — False hides the passport field in registration
      (Phase 7 public-launch PII policy).
    - ``support_email`` — published support contact.
    - ``app_version`` — release version (matches the FastAPI ``version``).
    """
    return {
        "app_env": settings.APP_ENV,
        "demo_mode": settings.DEMO_MODE,
        "collect_passport": settings.COLLECT_PASSPORT,
        "support_email": settings.SUPPORT_EMAIL,
        "app_version": app.version,
    }


@app.get("/terms", include_in_schema=False)
def terms_page():
    """Draft public Terms of Service page (Phase 7 legal placeholder)."""
    return FileResponse(os.path.join(STATIC_DIR, "legal", "terms.html"))


@app.get("/privacy", include_in_schema=False)
def privacy_page():
    """Draft public Privacy Policy page (Phase 7 legal placeholder)."""
    return FileResponse(os.path.join(STATIC_DIR, "legal", "privacy.html"))

