"""SellerPilot AI FastAPI application."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import settings
from .logging_config import configure_logging
from .middleware import SecurityMiddleware
from .routers import (
    advanced,
    agents,
    analytics,
    auth,
    automation,
    billing,
    competitors,
    decisions,
    dropshipping,
    enterprise,
    health,
    integrations,
    inventory,
    launch,
    listings,
    notifications,
    orders,
    organizations,
    permissions,
    products,
    profit,
    reports,
    research,
    stores,
    suppliers,
    support,
    webhooks,
)

configure_logging(settings.log_level)

DEFAULT_SECRET_KEY = "change-me-to-a-long-random-secret"
DEFAULT_TOKEN_ENCRYPTION_KEY = "change-me-to-a-32-byte-base64-key"


def require_production_secrets(cfg=settings) -> None:
    """Refuse to run in production on the placeholder secrets.

    The defaults in config.py are public strings from this repository.
    With the default SECRET_KEY anyone can forge JWTs and OAuth state
    signatures; with the default token key, stored marketplace tokens
    cannot be encrypted. Production must set both from the environment.
    Development and test runs are unaffected.
    """
    if not cfg.is_production:
        return
    if cfg.secret_key == DEFAULT_SECRET_KEY:
        raise RuntimeError(
            "SECRET_KEY is still the placeholder value. Set a long random "
            "SECRET_KEY before running with APP_ENV=production."
        )
    if cfg.token_encryption_key == DEFAULT_TOKEN_ENCRYPTION_KEY:
        raise RuntimeError(
            "TOKEN_ENCRYPTION_KEY is still the placeholder value. Set a real "
            "32-byte base64 key before running with APP_ENV=production."
        )


require_production_secrets()

app = FastAPI(title="SellerPilot AI", version="1.5.0", docs_url="/docs", redoc_url="/redoc")

app.add_middleware(SecurityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.app_url, "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Correlation-Id"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(organizations.router)
app.include_router(stores.router)
app.include_router(integrations.router)
app.include_router(webhooks.router)
app.include_router(suppliers.router)
app.include_router(products.router)
app.include_router(research.router)
app.include_router(profit.router)
app.include_router(inventory.router)
app.include_router(agents.router)
app.include_router(decisions.router)
app.include_router(permissions.router)
app.include_router(automation.router)
app.include_router(listings.router)
app.include_router(orders.router)
app.include_router(support.router)
app.include_router(competitors.router)
app.include_router(billing.router)
app.include_router(notifications.router)
app.include_router(reports.router)
app.include_router(analytics.router)
app.include_router(launch.router)
app.include_router(advanced.router)
app.include_router(dropshipping.router)
app.include_router(enterprise.router)


def _error_body(code: str, message: str, details: dict | None = None) -> dict:
    return {"error": {"code": code, "message": message, "details": details or {}}}


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    code = {
        401: "unauthorized",
        403: "forbidden",
        404: "not_found",
        409: "conflict",
        429: "rate_limited",
    }.get(exc.status_code, "internal_error")
    return JSONResponse(status_code=exc.status_code, content=_error_body(code, str(exc.detail)))


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    details = {}
    for error in exc.errors():
        field = ".".join(str(part) for part in error.get("loc", []) if part != "body")
        details[field or "request"] = error.get("msg", "Invalid value.")
    return JSONResponse(status_code=422, content=_error_body("validation_error", "Input failed validation.", details))


@app.get("/")
def root():
    return {"data": {"name": "SellerPilot AI", "version": "1.5.0"}}
