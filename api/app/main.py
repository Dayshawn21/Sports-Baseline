import logging
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.core.error_tracking import FAILED_STATUS_CODES, sentry_options
from app.core.http_cache import cache_control_for
from app.core.production_settings import is_production, validate_production_settings
from app.core.rate_limits import client_key, rule_for_path
from app.db.pool import engine
from app.ml.registry import ModelRegistry
from app.rate_limit import retry_after_seconds
from app.routers import tennis, props, admin, nfl, nba, nhl, soccer, ask
from app.security import require_api_key

MODELS_DIR = Path(__file__).parent.parent / "models"


def configure_app_logging() -> None:
    """Uvicorn configures only its own loggers, so without this every INFO line
    from `app.*` (Ask Lineform's cost line among them) is dropped. Ingest CLIs
    never import this module and keep their own basicConfig."""
    app_log = logging.getLogger("app")
    app_log.setLevel(logging.INFO)
    if not app_log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s - %(message)s"))
        app_log.addHandler(handler)


configure_app_logging()
logger = logging.getLogger(__name__)


def configure_error_tracking() -> None:
    options = sentry_options(settings.sentry_dsn, settings.api_env, settings.render_git_commit)
    if options is None:
        logger.info("Error tracking off: SENTRY_DSN is not set")
        return
    # Imported only when enabled, so a deploy without a DSN pays no memory for the SDK.
    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration
    from sentry_sdk.utils import BadDsn, Dsn

    try:
        project_id = Dsn(options["dsn"]).project_id
    except BadDsn:
        # Monitoring is optional, so a typo in the dashboard must not stop the API.
        logger.error("Error tracking off: SENTRY_DSN is not a valid DSN")
        return

    codes = set(FAILED_STATUS_CODES)
    sentry_sdk.init(
        **options,
        integrations=[
            StarletteIntegration(failed_request_status_codes=codes),
            FastApiIntegration(failed_request_status_codes=codes),
        ],
    )
    logger.info(
        "Error tracking on: Sentry project %s, environment %s, release %s",
        project_id, options["environment"], options.get("release", "none"),
    )


configure_error_tracking()


@asynccontextmanager
async def lifespan(app: FastAPI):
    problems = validate_production_settings(
        settings.api_env, settings.admin_api_key, settings.cors_origins,
        settings.ask_enabled, settings.anthropic_api_key,
    )
    if problems:
        raise RuntimeError("Refusing to start in production: " + "; ".join(problems))
    # Startup — load ML models once
    app.state.registry = ModelRegistry(MODELS_DIR)
    yield
    # Shutdown
    await engine.dispose()


app = FastAPI(title=settings.api_title, lifespan=lifespan)


# Registered before CORS so CORS wraps it: a 429 still carries the CORS headers
# the browser needs to read it.
@app.middleware("http")
async def rate_limit(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    rule = rule_for_path(request.url.path, settings.rate_limit_default, settings.rate_limit_heavy)
    if rule is not None:
        client = client_key(request.headers, request.client.host if request.client else None)
        retry_after = retry_after_seconds(client, rule)
        if retry_after is not None:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Try again shortly."},
                headers={"Retry-After": str(retry_after)},
            )
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if is_production(settings.api_env):
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.middleware("http")
async def public_cache(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    value = cache_control_for(request.method, request.url.path, response.status_code, request.headers)
    if value is not None:
        response.headers.setdefault("Cache-Control", value)
        # CORS adds this only when the request has an Origin. A copy cached from one
        # without it has no CORS headers, so a cache must not hand it to the web.
        if "origin" not in response.headers.get("Vary", "").lower():
            response.headers.add_vary_header("Origin")
    return response


# Outermost, so 429s and CORS responses are compressed too. Level 4, not the
# default 9: on the 15 MB NFL slate, 9 cost about 4x the CPU for 26% fewer
# bytes, and Render gives the API half a core. Starlette leaves
# text/event-stream (Ask Lineform) uncompressed. The http middlewares above
# stream every body, so GZip's minimum_size never applies and small bodies
# are compressed too; that costs a few bytes, not CPU worth measuring.
app.add_middleware(GZipMiddleware, compresslevel=4)


app.include_router(tennis.router, prefix="/tennis", tags=["tennis"])
app.include_router(props.router, prefix="/tennis/props", tags=["props"])
app.include_router(
    admin.router, prefix="/admin", tags=["admin"], dependencies=[Depends(require_api_key)]
)
app.include_router(nfl.router, prefix="/nfl", tags=["nfl"])
app.include_router(nba.router, prefix="/nba", tags=["nba"])
app.include_router(nhl.router, prefix="/nhl", tags=["nhl"])
app.include_router(soccer.router, prefix="/soccer", tags=["soccer"])
app.include_router(ask.router, prefix="/ask", tags=["ask"])


@app.get("/health")
async def health():
    return {"status": "ok", "env": settings.api_env}
