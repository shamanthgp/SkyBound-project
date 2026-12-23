"""SkyBound FastAPI entry point.

Run locally with:
    uvicorn main:app --reload
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import STATIC_DIR, settings
from app.db import close_pool, ensure_db, ping_db
from app.routes import alerts, auth, bookings, flights


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    for warning in settings.startup_warnings():
        print(f"[WARNING] {warning}")
    try:
        ensure_db()
        engine = "PostgreSQL" if settings.IS_POSTGRES else f"SQLite ({settings.SQLITE_PATH})"
        print(f"[STARTUP] SkyBound v{settings.APP_VERSION} ready using {engine}")
    except Exception as exc:
        # Avoid crash-looping if a cloud database is waking up; retried lazily on first request
        print(f"[DB INIT ERROR] {exc}")
    yield
    close_pool()


app = FastAPI(
    title=f"{settings.APP_NAME} API",
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/api/docs" if not settings.IS_PROD else None,
    redoc_url=None,
)

# Restrict CORS to explicit origins when configured (same-origin works automatically without CORS)
if settings.CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )


# Security & caching headers middleware
_CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com data:",
    "img-src 'self' data:",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if not request.url.path.startswith("/api/docs"):
        response.headers.setdefault("Content-Security-Policy", _CSP)
    if settings.IS_PROD:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )

    path = request.url.path
    if path.startswith("/images/"):
        response.headers.setdefault("Cache-Control", "public, max-age=86400")
    elif path.startswith(("/css/", "/js/")):
        response.headers.setdefault("Cache-Control", "no-cache")
    elif path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    elif path == "/" or "." not in path.rsplit("/", 1)[-1]:
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


# Health endpoints (for Render, Railway, Fly, Docker, Kubernetes probes)
@app.get("/health", tags=["health"])
async def health(db: int = 0) -> JSONResponse:
    if db:
        ok, info = ping_db()
        status_code = 200 if ok else 503
        return JSONResponse(
            status_code=status_code,
            content={"status": "ok" if ok else "degraded", "database": info, "version": settings.APP_VERSION},
        )
    return JSONResponse(content={"status": "ok", "version": settings.APP_VERSION})


@app.get("/api/health", tags=["health"])
async def api_health() -> JSONResponse:
    ok, info = ping_db()
    return JSONResponse(
        status_code=200 if ok else 503,
        content={"status": "ok" if ok else "degraded", "database": info, "version": settings.APP_VERSION},
    )


# Register API routers
app.include_router(auth.router)
app.include_router(flights.router)
app.include_router(bookings.router)
app.include_router(alerts.router)

# Static assets mounted under clean prefixes
app.mount("/css", StaticFiles(directory=str(STATIC_DIR / "css")), name="css")
app.mount("/js", StaticFiles(directory=str(STATIC_DIR / "js")), name="js")
app.mount("/images", StaticFiles(directory=str(STATIC_DIR / "images")), name="images")


@app.get("/manifest.webmanifest", include_in_schema=False)
def webmanifest() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "manifest.webmanifest"), media_type="application/manifest+json")


@app.get("/favicon.svg", include_in_schema=False)
def favicon() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "favicon.svg"), media_type="image/svg+xml")


# SPA catch-all: return index.html for client-side routes, JSON 404 for unknown /api/* paths
@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found.")
    return FileResponse(str(STATIC_DIR / "index.html"))


if __name__ == "__main__":
    import os
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=not settings.IS_PROD)
