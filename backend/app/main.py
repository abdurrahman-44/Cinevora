from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import catalog  # noqa: F401 - ensures catalog models are registered
from app.accounts.library import router as library_router
from app.accounts.profiles import router as profiles_router
from app.accounts.routes import router as accounts_router
from app.administration.routes import ensure_open
from app.administration.routes import public as site_router
from app.administration.routes import router as admin_router
from app.catalog.routes import router as catalog_router
from app.catalog.search_routes import router as search_router
from app.catalog.series_routes import admin as catalog_admin_router
from app.catalog.series_routes import episodes as episodes_router
from app.catalog.series_routes import public as series_router
from app.core.config import get_settings
from app.creators.routes import admin as creator_admin_router
from app.creators.routes import router as creator_router
from app.discovery.routes import private as ratings_router
from app.discovery.routes import public as discovery_router
from app.media import jobs as media_jobs  # noqa: F401
from app.media.routes import router as media_router
from app.parties.routes import router as party_router
from app.subtitles.routes import admin as subtitle_admin_router
from app.subtitles.routes import public as subtitle_router
from app.subtitles.routes import studio as subtitle_studio_router

settings = get_settings()

app = FastAPI(title="Cinevora API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.allowed_origins.split(",")],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Accept-Ranges", "Content-Range", "Content-Length"],
)
public_catalog = [Depends(ensure_open)]
app.include_router(catalog_router, prefix="/api/v1", dependencies=public_catalog)
app.include_router(series_router, prefix="/api/v1", dependencies=public_catalog)
app.include_router(episodes_router, prefix="/api/v1", dependencies=public_catalog)
app.include_router(catalog_admin_router, prefix="/api/v1")
app.include_router(search_router, prefix="/api/v1", dependencies=public_catalog)
app.include_router(media_router, prefix="/api/v1", dependencies=public_catalog)
app.include_router(accounts_router, prefix="/api/v1")
app.include_router(profiles_router, prefix="/api/v1")
app.include_router(library_router, prefix="/api/v1")
app.include_router(discovery_router, prefix="/api/v1", dependencies=public_catalog)
app.include_router(ratings_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(site_router, prefix="/api/v1")
app.include_router(creator_router, prefix="/api/v1")
app.include_router(creator_admin_router, prefix="/api/v1")
app.include_router(party_router, prefix="/api/v1")
app.include_router(subtitle_router, prefix="/api/v1")
app.include_router(subtitle_admin_router, prefix="/api/v1")
app.include_router(subtitle_studio_router, prefix="/api/v1")


@app.exception_handler(RequestValidationError)
async def validation_error(_request, error: RequestValidationError):
    # Validation responses must never echo passwords, PINs, or reset tokens.
    details = [{key: item[key] for key in ("loc", "msg", "type")} for item in error.errors()]
    return JSONResponse(status_code=422, content={"detail": details})


@app.middleware("http")
async def account_cache_headers(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/api/v1/auth", "/api/v1/profiles", "/api/v1/admin", "/api/v1/creators")):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/health", tags=["operations"])
def health() -> dict[str, str]:
    return {"status": "ok"}
