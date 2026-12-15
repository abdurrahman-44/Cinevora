from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import catalog  # noqa: F401 - ensures catalog models are registered
from app.catalog.routes import router as catalog_router
from app.core.config import get_settings
from app.media.routes import router as media_router

settings = get_settings()

app = FastAPI(title="Cinevora API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.allowed_origins.split(",")],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Accept-Ranges", "Content-Range", "Content-Length"],
)
app.include_router(catalog_router, prefix="/api/v1")
app.include_router(media_router, prefix="/api/v1")


@app.get("/health", tags=["operations"])
def health() -> dict[str, str]:
    return {"status": "ok"}
