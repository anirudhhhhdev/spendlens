import asyncio
import logging
import time
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import auth
from .config import get_settings
from .db import close_client, ensure_indexes, get_db, outage
from .pipeline.ocr import ocr_status, tesseract_version
from .ratelimit import client_ip
from .routers import budgets, categories, expenses, imports, insights, receipts, recurring
from .security import current_user, is_admin, optional_user
from .services.classifier import get_model

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("spendlens")


# Process state shown by the health check.
STATE = {"indexes_ready": False}
INDEX_RETRY_SECONDS = 5.0


async def _ensure_indexes_until_done():
    """Create the MongoDB indexes, retrying in the background (5 s, 10 s ... up to 2 min) instead of
    failing startup: a sleeping or briefly unreachable Atlas must not keep the API from booting."""
    delay = INDEX_RETRY_SECONDS
    while True:
        try:
            await ensure_indexes()
            STATE["indexes_ready"] = True
            return
        except Exception as e:  # unreachable database, auth error, ...
            log.warning("database not ready (%s); retrying in %.0fs", outage(e) or type(e).__name__, delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 120)


async def _cleanup_loop():
    """Delete unsaved scans. Runs once right at startup (a free instance may sleep before an hour
    passes), then hourly while the server is awake."""
    while True:
        with suppress(Exception):
            await receipts.cleanup_orphans()
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    STATE["indexes_ready"] = False
    tasks = [asyncio.create_task(_cleanup_loop())]
    try:  # normal case: indexes are ready before the first request
        await asyncio.wait_for(ensure_indexes(), timeout=10)
        STATE["indexes_ready"] = True
    except Exception as e:  # database unreachable: start anyway, report "degraded", keep retrying
        log.warning("database not ready at startup (%s); serving in degraded mode", outage(e) or type(e).__name__)
        tasks.append(asyncio.create_task(_ensure_indexes_until_done()))
    get_model()          # load the classifier once (degrades, never crashes)
    tesseract_version()  # probe (and cache) Tesseract once
    yield
    for t in tasks:
        t.cancel()
    await close_client()


settings = get_settings()
app = FastAPI(title=settings.app_name, lifespan=lifespan,
              description="Receipt scanning, expense categorisation and spending insights. "
                          "Models are documented at GET /api/model.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=False,  # the app sends a bearer token, never cookies (B10)
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition"],
)


@app.middleware("http")
async def access_log(request: Request, call_next):
    """One line per API request: method, path, status, duration. No bodies, no headers, no query strings: they hold
    searches and shop names. Uvicorn's own access log would print them, so the Dockerfile turns it off."""
    t = time.perf_counter()
    response = await call_next(request)
    if request.url.path.startswith("/api/") and request.url.path != "/api/health":
        log.info("%s %s %s %.0fms", request.method, request.url.path, response.status_code,
                 (time.perf_counter() - t) * 1000)
    return response


# consistent error body everywhere: {"detail": <str | list>, "status": <int>}
@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, exc: HTTPException):
    return JSONResponse({"detail": exc.detail, "status": exc.status_code}, status_code=exc.status_code,
                        headers=getattr(exc, "headers", None))


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    detail = [{"loc": [str(p) for p in e["loc"]], "msg": e["msg"]} for e in exc.errors()]
    return JSONResponse({"detail": detail, "status": 422}, status_code=422)


@app.exception_handler(PyMongoError)
async def database_error(request: Request, exc: PyMongoError):
    """A database that is away or refuses the login is a 503 on every path, also on those without a session."""
    why = outage(exc)
    if why is None:
        return await unhandled(request, exc)
    log.error("database not available: %s", why)
    return JSONResponse({"detail": "The database is not reachable right now. Try again in a minute.", "status": 503},
                        status_code=503, headers={"Retry-After": "30"})


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("unhandled error: %s", type(exc).__name__)
    return JSONResponse({"detail": "Something went wrong on our side", "status": 500}, status_code=500)


for r in (auth.router, receipts.router, expenses.router, imports.router, budgets.router, insights.router, categories.router,
          categories.model_router, recurring.router):
    app.include_router(r)


async def _db_reachable() -> bool:
    try:
        await asyncio.wait_for(get_db().command("ping"), timeout=3)
        return True
    except Exception:
        return False


@app.get("/api/health")
async def health(request: Request, user: dict | None = Depends(optional_user)):
    """Public: only {"status": "ok" | "degraded"}, always HTTP 200 so a database outage does not make
    Render restart a healthy server. Details (no secrets) in development or for an admin."""
    db_ok = await _db_reachable()
    model = get_model()
    ocr = ocr_status()
    degraded = [n for n, ok in (("database", db_ok), ("indexes", STATE["indexes_ready"]), ("ocr", ocr["available"]),
                                ("category_model", model.ready)) if not ok]
    body = {"status": "degraded" if degraded else "ok"}
    if settings.env.lower() != "production" or is_admin(user):
        body |= {"degraded": degraded, "db": "connected" if db_ok else "unreachable",
                 "ocr": {"available": ocr["available"], "version": ocr["version"]},
                 "model": {"status": model.status, "version": (model.bundle or {}).get("version")},
                 # to check TRUSTED_PROXY_HOPS after a deploy (A5): what arrived and what was used
                 "client_ip": client_ip(request), "forwarded_for": request.headers.get("x-forwarded-for")}
    return body


@app.get("/api/status")
async def status(_: dict = Depends(current_user)):
    """What the signed-in app needs to know about the server (the scan page hides OCR when it is off)."""
    return {"ocr_available": ocr_status()["available"]}
