from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import catalog  # noqa: F401 - ensures catalog models are registered
from app.catalog.routes import router as catalog_router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(title="Cinevora API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.allowed_origins.split(",")],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(catalog_router, prefix="/api/v1")


@app.get("/health", tags=["operations"])
def health() -> dict[str, str]:
    return {"status": "ok"}
