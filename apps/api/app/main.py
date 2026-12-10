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
    auth,
    health,
    integrations,
    inventory,
    organizations,
    products,
    profit,
    research,
    stores,
    suppliers,
    webhooks,
)

configure_logging(settings.log_level)

app = FastAPI(title="SellerPilot AI", version="0.9.0", docs_url="/docs", redoc_url="/redoc")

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
    return {"data": {"name": "SellerPilot AI", "version": "0.9.0"}}
