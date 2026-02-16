from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import logging

from pixelvault.exceptions import PixelVaultError
from .routes_search import router as search_router
from .routes_index import router as index_router
from .routes_sources import router as sources_router
from .routes_settings import router as settings_router

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("pixelvault.api")

app = FastAPI(
    title="PixelVault API",
    description="AI-powered Photo Search Engine",
    version="0.1.0"
)

# CORS
origins = [
    "http://localhost:3000", # Dev frontend
    "http://127.0.0.1:3000",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Exception Handlers
@app.exception_handler(PixelVaultError)
async def pixelvault_exception_handler(request: Request, exc: PixelVaultError):
    return JSONResponse(
        status_code=500,
        content={"error": "pixelvault_error", "message": str(exc)},
    )

# Mount Routers
app.include_router(search_router, prefix="/api", tags=["Search"])
app.include_router(index_router, prefix="/api", tags=["Index"])
app.include_router(sources_router, prefix="/api", tags=["Sources"])
app.include_router(settings_router, prefix="/api", tags=["Settings"])
from .routes_auth import router as auth_router
app.include_router(auth_router, prefix="/api", tags=["Auth"])
from .routes_picker import router as picker_router
app.include_router(picker_router, prefix="/api", tags=["Photos Picker"])



# Mount Static Files for UI
from fastapi.staticfiles import StaticFiles
import os

# Ensure UI dir exists or use relative path
ui_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "ui")
if os.path.exists(ui_dir):
    app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")
else:
    logger.warning(f"UI directory not found at {ui_dir}")
