"""Changecubed feedback hub API."""
import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy import select, true

from .config import get_settings
from .db import SessionLocal
from .models import App
from . import monitor
from .routers import admin, auth, backups, checklist, public, server
from .security import origin_allowed

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
settings = get_settings()
app = FastAPI(title="Changecubed feedback hub", docs_url=None if settings.app_env == "production" else "/docs",
              redoc_url=None, openapi_url=None if settings.app_env == "production" else "/openapi.json")

CORS_HEADERS = {"Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type, X-User-Token", "Access-Control-Max-Age": "600",
                "Vary": "Origin"}
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def _app_for(path: str) -> App | None:
    parts = path.split("/")          # ["", "v1", "apps", slug, ...]
    if len(parts) < 4:
        return None
    with SessionLocal() as db:
        return db.scalar(select(App).where(App.slug == parts[3], App.active == true()))


@app.middleware("http")
async def guard(request: Request, call_next):
    path, origin = request.url.path, request.headers.get("origin")
    if path.startswith("/v1/apps/"):
        # Widget calls come from each app's own site: allow only the origins listed for that app.
        allowed = bool(origin) and (a := _app_for(path)) is not None and origin_allowed(a, origin)
        if request.method == "OPTIONS":
            if not allowed:
                return Response(status_code=403)
            return Response(status_code=204, headers={**CORS_HEADERS, "Access-Control-Allow-Origin": origin})
        response = await call_next(request)
        if allowed:
            response.headers.update({**CORS_HEADERS, "Access-Control-Allow-Origin": origin})
    elif path.startswith("/api/"):
        # Dashboard calls come only from the dashboard itself (through its own proxy). Refuse a changing request
        # that another site's page sent with the person's cookie.
        if request.method in UNSAFE and origin and origin.rstrip("/") != settings.frontend_origin.rstrip("/"):
            return JSONResponse({"detail": "Request refused."}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
    else:
        response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


app.include_router(public.router)
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(checklist.router)
app.include_router(server.router)
app.include_router(backups.router)


@app.on_event("startup")
def _start_monitor():
    monitor.start()


@app.on_event("shutdown")
def _stop_monitor():
    monitor.stop()


@app.get("/health")
def health():
    return {"ok": True}


BRAND_DIR = Path(__file__).resolve().parent.parent / "brand"


@app.get("/v1/brand")
def brand():
    """The standard Changecubed footer every app shows (guideline 12). Public; edited in the dashboard's Settings."""
    from datetime import datetime

    from . import settings_store
    with SessionLocal() as db:
        g = lambda k: settings_store.get(db, k)  # noqa: E731
        return JSONResponse({
            "copyright": g("footer_copyright").replace("{year}", str(datetime.now().year)),
            "email": g("footer_email"), "site_url": g("footer_site_url"), "store_url": g("footer_store_url"),
            # relative: the widget resolves them against the hub address it was given (works behind any proxy)
            "logo_url": "/brand/logo-on-dark.svg", "logo_light_url": "/brand/logo-on-light.svg",
        }, headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=300"})


@app.get("/brand/{name}")
def brand_file(name: str):
    if name not in ("logo-on-dark.svg", "logo-on-light.svg"):
        return Response(status_code=404)
    return FileResponse(BRAND_DIR / name, media_type="image/svg+xml",
                        headers={"Cache-Control": "public, max-age=86400", "Access-Control-Allow-Origin": "*"})


@app.get("/widget.js")
def widget():
    f = Path(settings.widget_file)
    if not f.is_file():
        return Response("/* widget not deployed yet */", media_type="application/javascript", status_code=404)
    return FileResponse(f, media_type="application/javascript", headers={"Cache-Control": "public, max-age=300",
                                                                          "Access-Control-Allow-Origin": "*"})
